"""付费群 ID / 档位 / 到期时间的纯逻辑。

本模块不依赖 gsuid_core，方便单测和渲染层复用。语义与 Yunzai 版
``model/xiaoan-paid-group.mjs``、``付费管理系统.js`` 保持一致。
"""

from __future__ import annotations

import re
import math
from typing import Mapping, Protocol, Sequence
from datetime import date, datetime, timedelta
from dataclasses import dataclass

PRICE_CONFIG: dict[str, int] = {
    "普通版": 15,
    "高级版": 20,
}

TIER_ALIAS: dict[str, str] = {
    "普通": "普通版",
    "普通版": "普通版",
    "15": "普通版",
    "15元": "普通版",
    "normal": "普通版",
    "p": "普通版",
    "高级": "高级版",
    "高级版": "高级版",
    "20": "高级版",
    "20元": "高级版",
    "advanced": "高级版",
    "vip": "高级版",
    "a": "高级版",
}

ANY_PAID_BOT_LABEL = "任意官机"

_BOT_PREFIX_RE = re.compile(r"^(\d{5,20}):")


def js_round(value: float) -> int:
    """JavaScript Math.round：0.5 向上取整，而不是 Python 的银行家舍入。"""
    return math.floor(value + 0.5)


def normalize_tier_name(tier: str) -> str:
    key = str(tier or "").strip().lower()
    return TIER_ALIAS.get(key, "")


def has_ai_service(tier: str) -> bool:
    return normalize_tier_name(tier) == "高级版"


def format_owner_qq(value: str) -> str:
    """领养人 QQ 的展示值：非 5-12 位数字一律视为未配置。

    旧版 AstrBot 插件把没填的领养人写成 ``123`` / ``13`` / ``153`` 这类占位值，
    直接在卡片上显示会让人误以为是真的领养人，这里统一过滤掉。
    """
    text = str(value or "").strip()
    return text if text.isdigit() and 5 <= len(text) <= 12 else ""


def normalize_bot_uin(value: str) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def normalize_paid_group_id(value: str) -> str:
    return str(value or "").strip()


def normalize_paid_bot_id(value: str) -> str:
    return normalize_bot_uin(value)


def display_bot_label(bot: str) -> str:
    return bot or ANY_PAID_BOT_LABEL


@dataclass(frozen=True, slots=True)
class PaidAlias:
    """QQBot 群 openid 到 OneBot 数字群号的映射。"""

    bot: str
    group_id: str


class PaidRecord(Protocol):
    """账本记录需要暴露的字段；``Subscription`` 与测试替身都满足。"""

    group: str
    tier: str
    owner_qq: str
    add_time: str
    expire_time: str
    auto_leave_exempt: bool
    last_alert_date: str
    aliases: list[PaidAlias]


@dataclass(frozen=True, slots=True)
class ResolvedPaidRecord:
    record: PaidRecord
    canonical_group_id: str
    raw_group_id: str
    bot_id: str
    matched_by: str
    alias: PaidAlias | None


def extract_bot_id_from_group_id(group_id: str) -> str:
    matched = _BOT_PREFIX_RE.match(normalize_paid_group_id(group_id))
    return matched.group(1) if matched else ""


def normalize_paid_alias(
    group_id: str,
    bot: str = "",
) -> PaidAlias | None:
    raw_group_id = normalize_paid_group_id(group_id)
    if not raw_group_id:
        return None
    normalized_bot = normalize_paid_bot_id(bot) or extract_bot_id_from_group_id(raw_group_id)
    return PaidAlias(bot=normalized_bot, group_id=raw_group_id)


def get_paid_group_id_candidates(group_id: str, bot_id: str = "") -> set[str]:
    raw_group_id = normalize_paid_group_id(group_id)
    normalized_bot_id = normalize_paid_bot_id(bot_id) or extract_bot_id_from_group_id(raw_group_id)
    candidates: set[str] = set()
    if not raw_group_id:
        return candidates

    candidates.add(raw_group_id)
    matched = _BOT_PREFIX_RE.match(raw_group_id)
    if matched:
        if not normalized_bot_id or matched.group(1) == normalized_bot_id:
            candidates.add(raw_group_id[matched.end() :])
    elif normalized_bot_id:
        candidates.add(f"{normalized_bot_id}:{raw_group_id}")
    return candidates


def paid_alias_matches(alias: PaidAlias, group_id: str, bot_id: str = "") -> bool:
    normalized_bot_id = normalize_paid_bot_id(bot_id) or extract_bot_id_from_group_id(group_id)
    if alias.bot and (not normalized_bot_id or alias.bot != normalized_bot_id):
        return False
    return alias.group_id in get_paid_group_id_candidates(group_id, normalized_bot_id)


def normalize_alias_or_none(alias: str | PaidAlias, fallback_bot: str = "") -> PaidAlias | None:
    if isinstance(alias, PaidAlias):
        source_group_id = alias.group_id
        source_bot = alias.bot
    else:
        source_group_id = alias
        source_bot = ""
    group_id = normalize_paid_group_id(source_group_id)
    bot = (
        normalize_paid_bot_id(source_bot)
        or extract_bot_id_from_group_id(group_id)
        or normalize_paid_bot_id(fallback_bot)
    )
    return normalize_paid_alias(group_id, bot)


def strip_bot_prefix(value: str) -> str:
    return _BOT_PREFIX_RE.sub("", normalize_paid_group_id(value), count=1)


def same_openid(alias_a: str | PaidAlias, alias_b: str | PaidAlias) -> bool:
    normalized_a = normalize_alias_or_none(alias_a)
    normalized_b = normalize_alias_or_none(alias_b)
    if normalized_a is None or normalized_b is None:
        return False
    candidates_a = get_paid_group_id_candidates(normalized_a.group_id, normalized_a.bot)
    if normalized_a.bot:
        candidates_a.add(strip_bot_prefix(normalized_a.group_id))
    return bool(candidates_a & get_paid_group_id_candidates(normalized_b.group_id, normalized_b.bot))


def resolve_paid_group_record(
    groups: Sequence[PaidRecord],
    group_id: str,
    bot_id: str = "",
) -> ResolvedPaidRecord | None:
    """在账本中按「数字群号优先、QQBot openid 映射兜底」解析记录。"""
    raw_group_id = normalize_paid_group_id(group_id)
    normalized_bot_id = normalize_paid_bot_id(bot_id) or extract_bot_id_from_group_id(raw_group_id)
    if not raw_group_id:
        return None

    for record in groups:
        record_group = normalize_paid_group_id(record.group)
        if record_group == raw_group_id:
            return ResolvedPaidRecord(
                record=record,
                canonical_group_id=record_group,
                raw_group_id=raw_group_id,
                bot_id=normalized_bot_id,
                matched_by="canonical",
                alias=None,
            )

    for record in groups:
        for alias in record.aliases:
            if not isinstance(alias, PaidAlias):
                continue
            if not paid_alias_matches(alias, raw_group_id, normalized_bot_id):
                continue
            return ResolvedPaidRecord(
                record=record,
                canonical_group_id=normalize_paid_group_id(record.group),
                raw_group_id=raw_group_id,
                bot_id=normalized_bot_id,
                matched_by="alias",
                alias=alias,
            )
    return None


def get_diff_days(expire_date: str) -> int:
    """今天到到期日的整天数；空/非法日期按严重过期处理。"""
    if not expire_date:
        return -9999
    try:
        expire = datetime.strptime(str(expire_date).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return -9999
    return (expire - date.today()).days


@dataclass(frozen=True, slots=True)
class RenewalResult:
    expire_time: str
    converted_days: int
    tier_changed: bool
    remaining_days: int


def calculate_renewal(
    expire_time: str,
    old_tier: str,
    new_tier: str,
    days: int,
    prices: Mapping[str, float] | None = None,
) -> RenewalResult:
    """续费只顺延天数：换档不再按价格折算已有剩余天数。

    - 同档位续费：从 max(原到期日, 今天) 往后加天数；
    - 换档续费：档位直接改成新档位，原剩余天数原样保留，新购天数照常顺延，
      收费按当前定价（``prices`` / 定价文件）结算。

    ``prices`` 参数仅为兼容旧调用方保留，不再参与天数计算。
    """
    today = date.today()
    tier_changed = old_tier != new_tier

    base = today
    if expire_time:
        try:
            current = datetime.strptime(str(expire_time).strip()[:10], "%Y-%m-%d").date()
        except ValueError:
            current = today
        if current >= today:
            base = current

    return RenewalResult(
        expire_time=(base + timedelta(days=days)).strftime("%Y-%m-%d"),
        converted_days=0,
        tier_changed=tier_changed,
        remaining_days=get_diff_days(expire_time),
    )


def shift_expire_date(expire_time: str, days: int) -> str | None:
    try:
        current = datetime.strptime(str(expire_time).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (current + timedelta(days=days)).strftime("%Y-%m-%d")


def today_string() -> str:
    return date.today().strftime("%Y-%m-%d")


def now_string() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
