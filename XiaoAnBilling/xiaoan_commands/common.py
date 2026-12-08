"""命令层公共工具：回复、AI 回传、图片渲染。"""

from __future__ import annotations

from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.utils.image.convert import convert_img

from ..xiaoan_botmap import remember
from ..xiaoan_config import (
    get_render_engine,
    get_render_service_url,
    get_render_service_token,
)
from ..xiaoan_render import render_html


def ai_text(text: str) -> None:
    # AI 关闭时不加载 pydantic_ai 重栈；打开时该导入在首次调用前已完成。
    from gsuid_core.ai_core.trigger_bridge import ai_return

    ai_return(text)


async def reply(bot: Bot, text: str) -> None:
    # to_ai 桥接会在 mock bot.send 层收集文本；这里再 ai_return 会重复回传。
    await bot.send(text)


async def prepare(ev: Event) -> None:
    await remember(ev)


async def render_card(html: str, prefix: str) -> str | None:
    image = await render_html(
        html,
        get_render_engine(),
        get_render_service_url(),
        get_render_service_token(),
        prefix,
    )
    if image is None:
        return None
    return await convert_img(image)


async def send_card(bot: Bot, html: str, prefix: str) -> bool:
    card = await render_card(html, prefix)
    if card is None:
        return False
    await bot.send(card)
    return True
