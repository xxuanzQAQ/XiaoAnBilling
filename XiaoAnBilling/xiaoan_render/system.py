"""采集状态卡片 SERVER 区域需要的 CPU / 内存 / 运行时长。"""

from __future__ import annotations

import time
import asyncio
from pathlib import Path

from gsuid_core.models import Event

from .cards import ServerInfo
from ..xiaoan_config import get_bot_display_name

_PROCESS_START = time.time()


def format_uptime(seconds: float) -> str:
    if seconds <= 0:
        return "刚刚启动"
    total = int(seconds)
    days = total // 86400
    hours = (total % 86400) // 3600
    minutes = (total % 3600) // 60
    text = ""
    if days > 0:
        text += f"{days}天"
    if hours > 0:
        text += f"{hours}小时"
    return f"{text}{minutes}分"


def _read_meminfo() -> tuple[int, int] | None:
    try:
        raw = Path("/proc/meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    total_kb = 0
    free_kb = 0
    for line in raw.splitlines():
        key, _, rest = line.partition(":")
        if key == "MemTotal":
            total_kb = int(rest.strip().split()[0])
        elif key == "MemFree":
            free_kb = int(rest.strip().split()[0])
    if total_kb <= 0:
        return None
    return total_kb * 1024, free_kb * 1024


def _read_uptime() -> float | None:
    try:
        raw = Path("/proc/uptime").read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        return float(raw.split()[0])
    except (IndexError, ValueError):
        return None


async def collect_server_info(ev: Event) -> ServerInfo:
    mem_text = "--"
    mem_pct = 0
    meminfo = _read_meminfo()
    if meminfo is not None:
        total_bytes, free_bytes = meminfo
        used_bytes = total_bytes - free_bytes
        used_gb = used_bytes / 1024 / 1024 / 1024
        total_gb = total_bytes / 1024 / 1024 / 1024
        mem_pct = round((used_bytes / total_bytes) * 100)
        mem_text = f"{used_gb:.1f} GB / {total_gb:.1f} GB"

    sys_uptime = "--"
    uptime = _read_uptime()
    if uptime is not None:
        sys_uptime = format_uptime(uptime)

    cpu_start = time.process_time()
    await asyncio.sleep(0.3)
    cpu_delta = max(0.0, time.process_time() - cpu_start)
    cpu_pct = min(100, round((cpu_delta / 0.3) * 100))

    bot_qq = str(ev.bot_self_id or "")
    bot_runtime = format_uptime(time.time() - _PROCESS_START)
    return ServerInfo(
        bot_name=get_bot_display_name(),
        bot_qq=bot_qq or "--",
        bot_runtime=bot_runtime,
        sys_uptime=sys_uptime,
        cpu_text=f"{cpu_pct}%",
        cpu_pct=cpu_pct,
        mem_text=mem_text,
        mem_pct=mem_pct,
    )


def group_avatar_url(group_id: str) -> str:
    return f"https://p.qlogo.cn/gh/{group_id}/{group_id}/100"
