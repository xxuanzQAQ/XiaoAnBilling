"""记住每个群最近一次交互的 Bot，供定时提醒 / 自动退群使用。

事件里的 Bot 上下文最准确；群目录（``xiaoan_directory``）通过适配器的
``get_group_list`` 平台动作补齐 Bot 当前所在但还没发过消息的群。
"""

from __future__ import annotations

import json
import asyncio
from dataclasses import dataclass

from gsuid_core.bot import _Bot
from gsuid_core.gss import gss
from gsuid_core.models import Event

from .xiaoan_paths import GROUP_BOT_MAP_PATH
from .xiaoan_platform import call_action


@dataclass(frozen=True, slots=True)
class BotTarget:
    ws_bot_id: str
    bot_id: str
    bot_self_id: str


_targets: dict[str, BotTarget] | None = None


def _parse_entries(raw: object) -> dict[str, BotTarget]:
    result: dict[str, BotTarget] = {}
    if not isinstance(raw, dict):
        return result
    for group_id, entry in raw.items():
        if not isinstance(group_id, str) or not isinstance(entry, dict):
            continue
        ws_bot_id = entry.get("ws_bot_id")
        bot_id = entry.get("bot_id")
        bot_self_id = entry.get("bot_self_id")
        if not isinstance(ws_bot_id, str) or not isinstance(bot_id, str) or not isinstance(bot_self_id, str):
            continue
        result[group_id] = BotTarget(ws_bot_id=ws_bot_id, bot_id=bot_id, bot_self_id=bot_self_id)
    return result


def load_targets() -> dict[str, BotTarget]:
    global _targets
    if _targets is not None:
        return _targets
    try:
        raw: object = json.loads(GROUP_BOT_MAP_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _targets = {}
        return _targets
    _targets = _parse_entries(raw)
    return _targets


def _write_targets(targets: dict[str, BotTarget]) -> None:
    payload = {
        group_id: {
            "ws_bot_id": target.ws_bot_id,
            "bot_id": target.bot_id,
            "bot_self_id": target.bot_self_id,
        }
        for group_id, target in targets.items()
    }
    tmp = GROUP_BOT_MAP_PATH.with_name(f"{GROUP_BOT_MAP_PATH.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(GROUP_BOT_MAP_PATH)


async def remember(ev: Event) -> None:
    group_id = str(ev.group_id or "")
    if not group_id:
        return
    ws_bot_id = ev.WS_BOT_ID or ev.bot_id
    target = BotTarget(
        ws_bot_id=ws_bot_id,
        bot_id=ev.real_bot_id or ev.bot_id,
        bot_self_id=ev.bot_self_id,
    )
    targets = load_targets()
    if targets.get(group_id) == target:
        return
    targets[group_id] = target
    await asyncio.to_thread(_write_targets, targets)


async def forget(group_id: str) -> None:
    targets = load_targets()
    if group_id in targets:
        targets.pop(group_id, None)
        await asyncio.to_thread(_write_targets, targets)
    from .xiaoan_directory import forget_group

    await asyncio.to_thread(forget_group, group_id)


def load_all_targets() -> dict[str, BotTarget]:
    """事件记录优先；群目录补齐没有发过消息的群。"""
    targets = dict(load_targets())
    try:
        from .xiaoan_directory import directory_targets

        for group_id, target in directory_targets().items():
            targets.setdefault(group_id, target)
    except Exception:
        pass
    return targets


def get_target(group_id: str) -> BotTarget | None:
    target = load_targets().get(group_id)
    if target is not None:
        return target
    from .xiaoan_directory import directory_targets

    return directory_targets().get(group_id)


def bot_target_uin(target: BotTarget) -> str:
    """Bot 账号对应的 QQ 号。

    目录里的 ``bot_id`` 是适配器/连接 ID（如 ``onebot``），真正的 QQ 号在
    ``bot_self_id``。老数据可能把 QQ 号写在 ``bot_id`` 里，这里一并兼容。
    """
    for value in (target.bot_self_id, target.bot_id):
        digits = "".join(ch for ch in str(value or "") if ch.isdigit())
        if digits:
            return digits
    return ""


def known_groups() -> list[str]:
    return list(load_all_targets().keys())


def _live_bot(target: BotTarget) -> _Bot | None:
    bot = gss.active_bot.get(target.ws_bot_id)
    if bot is not None:
        return bot
    bot = gss.active_bot.get(target.bot_id)
    if bot is not None:
        return bot
    if len(gss.active_bot) == 1:
        return next(iter(gss.active_bot.values()))
    return None


async def send_to_group(group_id: str, message: str) -> bool:
    target = get_target(group_id)
    if target is None:
        return False
    bot = _live_bot(target)
    if bot is None:
        return False
    await bot.target_send(
        message,
        "group",
        group_id,
        target.bot_id,
        target.bot_self_id,
    )
    return True


async def leave_group(group_id: str) -> tuple[bool, str]:
    target = get_target(group_id)
    if target is None:
        return False, "没有该群的 Bot 上下文"
    bot = _live_bot(target)
    if bot is None:
        return False, "Bot 不在线"
    result = await call_action(
        "set_group_leave",
        {"group_id": group_id, "is_dismiss": False},
        bot=bot,
        bot_id=target.bot_id,
        bot_self_id=target.bot_self_id,
        target_type="group",
        target_id=group_id,
        timeout=10.0,
        legacy_action="group_leave",
        legacy_params={"dissolve": False},
    )
    if result.ok:
        await forget(group_id)
        return True, "已退群"
    return False, result.message or "平台拒绝退群"
