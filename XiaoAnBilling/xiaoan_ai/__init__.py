"""AI 工具、知识库与 Skill 注册。"""

from __future__ import annotations

from pathlib import Path

from gsuid_core.models import Event
from gsuid_core.ai_core.register import ai_alias, ai_skill, ai_tools, ai_entity

from .knowledge import aliases, knowledge_points
from ..xiaoan_group import (
    get_diff_days,
    has_ai_service,
    display_bot_label,
    format_owner_qq,
    resolve_paid_group_record,
)
from ..xiaoan_store import get_groups
from ..xiaoan_config import get_data_dir, get_server_dir
from ..xiaoan_billing import sort_by_days
from ..xiaoan_directory import refresh_group_directory, format_group_directory_report


def _check_master(ev: Event) -> tuple[bool, str]:
    if ev.user_pm == 0:
        return True, ""
    return False, "❌ 小岸付费管理仅主人可用。"


@ai_tools(category="common", check_func=_check_master)
async def check_paid_group_authorization(group_id: str, bot_id: str = "") -> str:
    """
    查询一个 QQ 群的付费领养授权（档位、到期时间、剩余天数、AI 服务、映射）。

    Args:
        group_id: OneBot 数字群号或 QQBot 群 openid，例如 "908346275"。
        bot_id: 可选，BOT 的 QQ 号，用于 openid 在多个官机下重名时消歧。
    """
    groups = await get_groups(get_server_dir(), get_data_dir())
    resolved = resolve_paid_group_record(groups, group_id, bot_id)
    if resolved is None:
        return f"未找到群 {group_id} 的付费领养记录。可让主人先用 #新增领养 登记。"

    record = resolved.record
    days = get_diff_days(record.expire_time)
    if days < 0:
        status = f"已过期 {abs(days)} 天"
    elif days <= 3:
        status = "临期"
    else:
        status = "正常"
    remaining_text = f"已过期 {abs(days)} 天" if days < 0 else f"{days} 天（{status}）"

    alias_lines = [f"  - BOT {display_bot_label(alias.bot)}：{alias.group_id}" for alias in record.aliases]
    mapping = ""
    if resolved.matched_by == "alias":
        mapping = f"\n通过映射命中付费主群：{resolved.canonical_group_id}"
    if alias_lines:
        mapping += "\nQQBot 映射:\n" + "\n".join(alias_lines)
    elif resolved.matched_by == "canonical":
        mapping += "\nQQBot 映射: 无"

    return (
        f"【付费领养授权】群 {record.group}\n"
        f"档位：{record.tier}\n"
        f"到期时间：{record.expire_time}\n"
        f"剩余：{remaining_text}\n"
        f"AI 服务：{'已开启' if has_ai_service(record.tier) else '普通版不包含'}\n"
        f"领养人：{format_owner_qq(record.owner_qq) or '未配置'}\n"
        f"登记时间：{record.add_time or '系统补录'}"
        f"{mapping}"
    )


@ai_tools(category="common", check_func=_check_master)
async def list_expiring_paid_groups(days: int = 3) -> str:
    """
    列出即将到期或已经过期的领养群，便于主人决定续费/清理。

    Args:
        days: 预警窗口天数，默认 3；传 0 只看今天到期和已过期。
    """
    groups = await get_groups(get_server_dir(), get_data_dir())
    window = max(0, days)
    targets = [group for group in groups if get_diff_days(group.expire_time) <= window]
    targets = sort_by_days(targets)
    if not targets:
        return f"当前没有 {window} 天内到期或已过期的领养群。"

    lines = [f"{window} 天内到期/已过期：{len(targets)} 个"]
    for index, group in enumerate(targets[:50], start=1):
        current = get_diff_days(group.expire_time)
        state = f"逾期 {abs(current)} 天" if current < 0 else f"剩余 {current} 天"
        lines.append(f"{index}. {group.group} · {group.tier} · {state} · 到期 {group.expire_time}")
    if len(targets) > 50:
        lines.append(f"……还有 {len(targets) - 50} 个未展开。")
    return "\n".join(lines)


@ai_tools(
    category="common",
    check_func=_check_master,
    timeout=120.0,
    capability_domain="小岸付费管理",
    covers=[
        "机器人当前实际加入的QQ群总数",
        "所有Bot账号所在的群列表",
        "实时调用群列表接口的数量",
        "机器人群聊数量",
    ],
    aliases=["小岸·机器人群列表", "小岸·机器人加群数"],
)
async def list_bot_joined_groups(keyword: str = "", limit: int = 50) -> str:
    """
    查询机器人（所有在线 Bot 账号）当前实际加入的 QQ 群：群聊总数、每个账号的群数、群列表。

    实时调用适配器的 get_group_list 平台动作（OneBot/NapCat 的群列表接口），
    按群号去重汇总。它查询的是「机器人实际在哪些群」，不是账本里有多少条领养记录。
    用户问「机器人现在加了多少个群」「列出机器人加入的所有群」时必须用这个工具。

    Args:
        keyword: 可选，按群号或群名过滤，例如 "原神" 或 "908346275"。
        limit: 最多列出的群数量，默认 50；传 0 表示只返回统计、不列群。
    """
    report = await refresh_group_directory()
    return format_group_directory_report(report, keyword=keyword, limit=max(0, limit))


for _point in knowledge_points():
    ai_entity(_point)

for _name, _aliases in aliases():
    ai_alias(_name, _aliases, scope="XiaoAnBilling")

ai_skill(Path(__file__).resolve().parent.parent / "skills")
