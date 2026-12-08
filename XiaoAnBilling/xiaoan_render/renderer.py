"""HTML → PNG：优先外置 Karin puppeteer 服务，失败后回退内置 Playwright。"""

from __future__ import annotations

import json
import uuid
import base64
import asyncio
from pathlib import Path

import aiohttp

from ..xiaoan_paths import CACHE_PATH


def _decode_service_payload(text: str) -> bytes | None:
    raw = text.strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            parsed: object = json.loads(raw)
        except ValueError:
            return None
        if isinstance(parsed, dict):
            data = parsed.get("data")
            if isinstance(data, str) and data:
                raw = data
            else:
                return None
    if raw.startswith("base64://"):
        raw = raw[len("base64://") :]
    try:
        return base64.b64decode(raw, validate=False)
    except ValueError:
        return None


async def _render_via_service(
    html_path: Path,
    url: str,
    token: str,
) -> bytes | None:
    if not url:
        return None
    payload = {
        "file": html_path.as_uri(),
        "selector": "body",
        "type": "png",
        "quality": 100,
        "encoding": "base64",
        "pageGotoParams": {"waitUntil": "domcontentloaded"},
    }
    headers = {"Content-Type": "application/json"}
    if token:
        headers["authorization"] = token
    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status != 200:
                    return None
                text = await response.text()
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return None
    return _decode_service_payload(text)


async def _render_via_playwright(html_path: Path) -> bytes | None:
    try:
        from playwright.async_api import Error as PlaywrightError, async_playwright
    except ImportError:
        return None

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                args=["--no-sandbox", "--disable-dev-shm-usage", "--font-render-hinting=none"]
            )
            try:
                page = await browser.new_page(
                    viewport={"width": 700, "height": 800},
                    device_scale_factor=2,
                )
                await page.goto(html_path.as_uri(), wait_until="load", timeout=15000)
                await page.evaluate(
                    """async () => {
                        try { await document.fonts.ready; } catch (e) {}
                        await Promise.all(Array.from(document.images).map((img) => {
                            if (img.complete) return null;
                            return new Promise((resolve) => {
                                img.addEventListener('load', resolve, { once: true });
                                img.addEventListener('error', resolve, { once: true });
                                setTimeout(resolve, 2500);
                            });
                        }));
                    }"""
                )
                return await page.screenshot(type="png", full_page=True)
            finally:
                await browser.close()
    except (PlaywrightError, OSError, asyncio.TimeoutError):
        return None


async def render_html(
    html: str,
    engine: str,
    service_url: str,
    service_token: str,
    prefix: str = "xiao_an_card",
) -> bytes | None:
    """渲染失败返回 None，由调用方降级为文字。"""
    if engine == "text":
        return None

    CACHE_PATH.mkdir(parents=True, exist_ok=True)
    html_path = CACHE_PATH / f"{prefix}_{uuid.uuid4().hex}.html"
    try:
        html_path.write_text(html, encoding="utf-8")
    except OSError:
        return None

    try:
        if engine in ("auto", "service"):
            image = await _render_via_service(
                html_path,
                service_url,
                service_token,
            )
            if image is not None:
                return image
            if engine == "service":
                return None
        return await _render_via_playwright(html_path)
    finally:
        try:
            html_path.unlink(missing_ok=True)
        except OSError:
            pass
