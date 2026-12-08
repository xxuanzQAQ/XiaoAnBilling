"""与付费网站共享的档位定价：``{数据目录}/xiaoan_pricing.json``。

网站管理面板可以改价、上下架、删除档位；插件这边的档位校验和跨档位折算
都从这里取价，避免网站按新价算、插件按旧价算导致天数对不上。

文件不存在（或读不出来）时回退到插件历史默认值：普通版 15、高级版 20。
"""

from __future__ import annotations

import json
from typing import Any
from pathlib import Path
from dataclasses import dataclass

PRICING_FILE_NAME = "xiaoan_pricing.json"

# 没有共享定价文件时的兜底，与插件历史行为保持一致。
DEFAULT_PRICES: dict[str, float] = {
    "普通版": 15,
    "高级版": 20,
}


@dataclass(frozen=True, slots=True)
class PricingItem:
    tier: str
    label: str
    price: float
    unit_months: int
    yearly_price: float | None
    enabled: bool
    deleted: bool


_cache_key: tuple[str, float, int] | None = None
_cache_items: tuple[PricingItem, ...] = ()


def _pricing_path() -> Path | None:
    """按数据源解析顺序，找到与账本同一个目录下的定价文件。"""
    try:
        from .xiaoan_config import get_data_dir, get_server_dir
        from .xiaoan_paths import DATA_PATH
        from .xiaoan_store.source import resolve_source

        target = resolve_source(get_server_dir(), get_data_dir(), DATA_PATH)
    except Exception:
        return None
    return target.directory / PRICING_FILE_NAME


def _fallback_items() -> tuple[PricingItem, ...]:
    return tuple(
        PricingItem(
            tier=tier,
            label=tier,
            price=float(price),
            unit_months=1,
            yearly_price=None,
            enabled=True,
            deleted=False,
        )
        for tier, price in DEFAULT_PRICES.items()
    )


def _to_positive_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number <= 0:  # NaN / 非正数
        return None
    return number


def _parse_item(raw: dict[str, Any]) -> PricingItem | None:
    tier = raw["tier"] if "tier" in raw else None
    if not isinstance(tier, str) or not tier.strip():
        return None
    price = _to_positive_float(raw["price"] if "price" in raw else None)
    if price is None:
        return None
    try:
        unit_months = int(raw["unitMonths"] if "unitMonths" in raw else 0)
    except (TypeError, ValueError):
        return None
    # 插件只结算按月计费的档位；一次性「定制版」是注册资格，不参与群授权折算。
    if unit_months <= 0:
        return None
    label = raw["label"] if "label" in raw else None
    yearly = _to_positive_float(raw["yearlyPrice"] if "yearlyPrice" in raw else None)
    return PricingItem(
        tier=tier.strip(),
        label=label.strip() if isinstance(label, str) and label.strip() else tier.strip(),
        price=price,
        unit_months=unit_months,
        yearly_price=yearly,
        enabled=bool(raw["enabled"]) if "enabled" in raw else True,
        deleted=bool(raw["deleted"]) if "deleted" in raw else False,
    )


def _read_file(path: Path) -> tuple[PricingItem, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["items"] if isinstance(raw, dict) and "items" in raw else None
    if not isinstance(items, list):
        return ()
    parsed: list[PricingItem] = []
    seen: set[str] = set()
    for entry in items:
        if not isinstance(entry, dict):
            continue
        item = _parse_item(entry)
        if item is None or item.tier in seen:
            continue
        seen.add(item.tier)
        parsed.append(item)
    return tuple(parsed)


def items() -> tuple[PricingItem, ...]:
    """当前定价（含已删除档位）；文件缺失时回退默认 15/20。"""
    global _cache_key, _cache_items

    path = _pricing_path()
    if path is None:
        return _fallback_items()
    try:
        stat = path.stat()
    except OSError:
        return _fallback_items()

    key = (str(path), stat.st_mtime, stat.st_size)
    if _cache_key == key:
        return _cache_items
    try:
        parsed = _read_file(path)
    except (OSError, ValueError):
        parsed = ()

    seen = {item.tier for item in parsed}
    merged = list(parsed)
    merged.extend(item for item in _fallback_items() if item.tier not in seen)

    _cache_key = key
    _cache_items = tuple(merged)
    return _cache_items


def price_map() -> dict[str, float]:
    """档位 -> 单价；含已删除档位，历史群续费折算仍然可用。"""
    return {item.tier: item.price for item in items()}


def known_tiers() -> tuple[str, ...]:
    return tuple(item.tier for item in items())


def available_tiers() -> tuple[str, ...]:
    """可新增/换档的档位（未删除）；全被删掉时回退为全部已知档位。"""
    active = tuple(item.tier for item in items() if not item.deleted)
    return active or known_tiers()


def find_tier(tier: str) -> PricingItem | None:
    key = str(tier or "").strip().lower()
    if not key:
        return None
    for item in items():
        if item.tier.lower() == key:
            return item
    for item in items():
        if item.label.lower() == key:
            return item
    return None


def normalize_tier(value: str) -> str:
    """按档位名 / 显示名 / 单价文字（15、15元）解析到档位 key。"""
    item = find_tier(value)
    if item is not None:
        return item.tier
    text = str(value or "").strip()
    for suffix in ("元", "块钱", "块"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
            break
    try:
        number = float(text)
    except (TypeError, ValueError):
        return ""
    for item in items():
        if abs(item.price - number) < 0.001:
            return item.tier
    return ""


def price_of(tier: str) -> float:
    item = find_tier(tier)
    return item.price if item is not None else 0.0


def format_price(price: float) -> str:
    return f"{price:g}"
