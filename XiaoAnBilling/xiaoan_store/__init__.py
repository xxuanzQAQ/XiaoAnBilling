"""账本读写门面：异步 + 进程内短缓存 + 整份写回。"""

from __future__ import annotations

import copy
import time
import asyncio
from typing import Sequence

from .models import Subscription
from .source import (
    SourceTarget,
    resolve_source,
    read_subscriptions,
    write_subscriptions,
    describe_source_text,
)
from ..xiaoan_paths import DATA_PATH

CACHE_TTL_SECONDS = 1.5

_cache_key: str = ""
_cache_at: float = 0.0
_cache_groups: list[Subscription] | None = None
_lock = asyncio.Lock()


def get_target(server_dir: str, data_dir: str) -> SourceTarget:
    return resolve_source(server_dir, data_dir, DATA_PATH)


def describe_current_source(server_dir: str, data_dir: str) -> str:
    return describe_source_text(get_target(server_dir, data_dir))


def _clone(groups: Sequence[Subscription]) -> list[Subscription]:
    # deepcopy 保留 extra 里的嵌套 JSON，避免调用方原地改到缓存。
    return copy.deepcopy(list(groups))


async def get_groups(server_dir: str, data_dir: str, *, force: bool = False) -> list[Subscription]:
    global _cache_key, _cache_at, _cache_groups

    target = get_target(server_dir, data_dir)
    key = str(target.db_path)
    now = time.monotonic()
    if not force and _cache_groups is not None and _cache_key == key and now - _cache_at <= CACHE_TTL_SECONDS:
        return _clone(_cache_groups)

    async with _lock:
        now = time.monotonic()
        if not force and _cache_groups is not None and _cache_key == key and now - _cache_at <= CACHE_TTL_SECONDS:
            return _clone(_cache_groups)
        groups = await asyncio.to_thread(read_subscriptions, target)
        _cache_key = key
        _cache_groups = groups
        _cache_at = time.monotonic()
        return _clone(groups)


async def save_groups(server_dir: str, data_dir: str, groups: Sequence[Subscription]) -> None:
    global _cache_key, _cache_at, _cache_groups

    target = get_target(server_dir, data_dir)
    async with _lock:
        previous = _cache_groups if _cache_groups is not None and _cache_key == str(target.db_path) else None
        previous_ids = {group.group for group in previous} if previous is not None else None
        await asyncio.to_thread(write_subscriptions, target, list(groups), previous_ids)
        _cache_key = str(target.db_path)
        _cache_groups = _clone(groups)
        _cache_at = time.monotonic()


async def invalidate() -> None:
    global _cache_at, _cache_groups
    async with _lock:
        _cache_groups = None
        _cache_at = 0.0


async def get_group_map(server_dir: str, data_dir: str) -> dict[str, Subscription]:
    groups = await get_groups(server_dir, data_dir)
    return {group.group: group for group in groups}


__all__ = [
    "CACHE_TTL_SECONDS",
    "Subscription",
    "describe_current_source",
    "get_group_map",
    "get_groups",
    "get_target",
    "invalidate",
    "save_groups",
]
