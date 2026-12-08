"""渲染冒烟测试：生成三张卡片到 /tmp，检查尺寸与非空像素。

python tests/render_smoke.py
"""

from __future__ import annotations

import sys
import asyncio
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from PIL import Image  # noqa: E402

from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_group import get_diff_days  # noqa: E402
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_render import (  # noqa: E402
    ServerInfo,
    render_html,
    build_list_html,
    build_search_html,
    build_status_html,
)
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_store.models import Subscription  # noqa: E402


def _sample() -> Subscription:
    return Subscription(
        group="1006720434",
        tier="高级版",
        owner_qq="123456789",
        add_time="2026-02-12 16:14:56",
        expire_time="2027-04-02",
    )


async def main() -> None:
    group = _sample()
    days = get_diff_days(group.expire_time)
    info = ServerInfo(
        bot_name="小岸",
        bot_qq="3889538044",
        bot_runtime="3天2小时5分",
        sys_uptime="12天3小时",
        cpu_text="7%",
        cpu_pct=7,
        mem_text="1.2 GB / 3.8 GB",
        mem_pct=32,
    )
    cards = {
        "status": build_status_html(
            group,
            days,
            "1006720434",
            "1006720434",
            "https://p.qlogo.cn/gh/1006720434/1006720434/100",
            info,
        ),
        "search": build_search_html(group, days),
        "list": build_list_html([group], 1, 0, 1, "有效陪伴列表"),
    }
    for name, html in cards.items():
        image = await render_html(html, "playwright", "", "", f"xiaoan_smoke_{name}")
        if image is None:
            raise SystemExit(f"{name}: 渲染失败（Playwright 是否安装？）")
        parsed = Image.open(BytesIO(image))
        extrema = parsed.convert("RGB").getextrema()
        target = Path(f"/tmp/xiaoan_{name}.png")
        await asyncio.to_thread(target.write_bytes, image)
        print(f"{name}: {parsed.size} {parsed.mode} -> {target} extrema={extrema}")


if __name__ == "__main__":
    asyncio.run(main())
