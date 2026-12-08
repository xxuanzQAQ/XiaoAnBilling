"""命令参数解析与账本通用操作。"""

from __future__ import annotations

import re
from typing import Sequence

from .xiaoan_group import (
    PaidAlias,
    PaidRecord,
    format_owner_qq,
    get_diff_days,
    has_ai_service,
    paid_alias_matches,
    normalize_tier_name,
)
from .xiaoan_pricing import available_tiers, normalize_tier
from .xiaoan_store import Subscription


def split_args(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[- ]+", text.strip()) if part.strip()]


def parse_add_input(text: str) -> tuple[str, int, str, str] | None:
    args = split_args(text)
    if len(args) < 4:
        return None
    group, value_a, value_b, owner_qq = args[0], args[1], args[2], args[3]
    if not group or not owner_qq:
        return None
    if value_a.lstrip("-").isdigit():
        days_text, tier_text = value_a, value_b
    else:
        days_text, tier_text = value_b, value_a
    if not days_text.lstrip("-").isdigit():
        return None
    tier = normalize_tier_name(tier_text) or normalize_tier(tier_text)
    if not tier:
        return None
    return group, int(days_text), tier, owner_qq


def find_record(groups: Sequence[Subscription], group_id: str) -> Subscription | None:
    for group in groups:
        if group.group == group_id:
            return group
    return None


def find_alias_owner(
    groups: Sequence[Subscription],
    alias: PaidAlias,
) -> tuple[Subscription | None, PaidAlias | None]:
    for group in groups:
        for existing in group.aliases:
            if paid_alias_matches(existing, alias.group_id, alias.bot):
                return group, existing
    return None, None


def sort_by_days(groups: Sequence[Subscription]) -> list[Subscription]:
    return sorted(groups, key=lambda group: get_diff_days(group.expire_time))


def split_active_expired(groups: Sequence[Subscription]) -> tuple[list[Subscription], list[Subscription]]:
    active: list[Subscription] = []
    expired: list[Subscription] = []
    for group in groups:
        if get_diff_days(group.expire_time) >= 0:
            active.append(group)
        else:
            expired.append(group)
    return active, expired


def tier_keys_text() -> str:
    return "、".join(available_tiers())


def ai_status_text(tier: str) -> str:
    return "已开启" if has_ai_service(tier) else "普通版不包含"


def card_days_text(days: int) -> str:
    return f"逾期 {abs(days)} 天" if days < 0 else f"剩余 {days} 天"


def record_line(group: PaidRecord, index: int) -> str:
    days = get_diff_days(group.expire_time)
    return (
        f"{index}. {group.group} · {group.tier} · {card_days_text(days)}\n"
        f"   领养人: {format_owner_qq(group.owner_qq) or '未配置'} · 到期: {group.expire_time}"
    )
