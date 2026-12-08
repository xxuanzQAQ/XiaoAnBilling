"""普通用户命令：群状态查询、领养/续费指引。"""

from __future__ import annotations

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .common import reply, ai_text, prepare, send_card
from ..xiaoan_group import get_diff_days, format_owner_qq, has_ai_service, resolve_paid_group_record
from ..xiaoan_store import get_groups
from ..xiaoan_config import get_data_dir, get_server_dir
from ..xiaoan_render import (
    group_avatar_url,
    build_status_html,
    collect_server_info,
)
from ..xiaoan_directory import resolve_group_name

sv_user = SV("小岸付费查询", pm=6, priority=5, area="ALL")

INQUIRY_TEXT = (
    "🏠 领养/续费小岸指引\n"
    "━━━━━━━━━━━━━━\n"
    "想要一直和小岸贴贴吗？\n\n"
    "📌 领养流程：\n"
    "1. 新用户：前往付费网站选择支付方式(支付宝或者爱发电)→支付后用获取的兑换码在网站"
    "绑定群聊和QQ号→进入审核群选择任意一只小岸邀请进群→加入售后群\n"
    "2. 老用户：前往付费网站选择支付方式(支付宝或者爱发电)→支付后用获取的兑换码在网站绑定群聊和QQ号 即可\n"
    "3. 交流群：1101178525\n"
    "4. 审核群:1107095894\n\n"
    "5. 付费网站:https://pay.xiaoan.site\n\n"
    "遇到问题欢迎加售后群: 1040687058 哦~"
)


@sv_user.on_fullmatch(
    ("ww小岸状态",),
    prefix=False,
    to_ai="""
查询当前群的小岸领养状态（档位、到期时间、剩余天数、AI 服务），返回图片卡片。
无需参数，在目标群内调用即可。
""",
)
async def xiaoan_group_status(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    if not ev.group_id:
        await reply(bot, "笨蛋主人，查询状态要在群聊里面问我哦~")
        return

    group_id = str(ev.group_id)
    groups = await get_groups(get_server_dir(), get_data_dir())
    resolved = resolve_paid_group_record(groups, group_id, ev.bot_self_id)
    if resolved is None:
        await reply(bot, "呜呜...本群还没有领养小岸呢，快去加售后群 1040687058 找主人接我回家吧！")
        return

    group = resolved.record
    days = get_diff_days(group.expire_time)
    canonical_group_id = resolved.canonical_group_id or group_id
    # 优先实时群资料/目录缓存，拿不到时与原插件一致回退群号。
    group_name = await resolve_group_name(bot, group_id) or group_id
    server_info = await collect_server_info(ev)
    html = build_status_html(
        group,
        days,
        group_name,
        canonical_group_id,
        group_avatar_url(canonical_group_id),
        server_info,
    )
    if await send_card(bot, html, "xiao_an_status"):
        mapping_text = f"\n付费主群: {resolved.canonical_group_id}" if resolved.matched_by == "alias" else ""
        ai_text(
            f"群 {canonical_group_id}：档位 {group.tier}，到期 {group.expire_time}，"
            f"剩余 {days} 天，领养人 {format_owner_qq(group.owner_qq) or '未配置'}{mapping_text}。"
        )
        return

    mapping_text = f"\n付费主群: {resolved.canonical_group_id}" if resolved.matched_by == "alias" else ""
    await reply(
        bot,
        "小岸当前状态\n"
        f"到期时间: {group.expire_time}\n"
        f"还能陪伴: {days} 天\n"
        f"领养档位: {group.tier}\n"
        f"AI 服务: {'已开启' if has_ai_service(group.tier) else '普通版不包含'}"
        f"{mapping_text}\n\n"
        "续费请联系+v: Spread00\n"
        "有问题戳售后群: 1040687058 哦~",
    )


@sv_user.on_fullmatch(
    ("ww领养小岸", "ww续费"),
    prefix=False,
    to_ai="""
查看领养/续费小岸的流程指引（付费网站、兑换码、审核群、售后群）。
无需参数。
""",
)
async def xiaoan_inquiry(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    await reply(bot, INQUIRY_TEXT)
