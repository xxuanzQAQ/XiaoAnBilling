"""平台动作调用：优先走 OneBotUID 已建立的连接，兼容旧的 ``Bot.call_action`` 通道。"""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ActionResult:
    """平台动作的统一回执，字段与核心的 Bot 动作结果保持一致。"""

    ok: bool
    data: Any = None
    message: str = ""
    retcode: int = 0


def find_onebot_api(bot_self_id: str = "") -> Any | None:
    """OneBotUID 里对应账号的协议端连接；插件没装或没连上时返回 None。"""
    try:
        from gsuid_core.plugins.OneBotUID.runtime import current_runtime
    except ImportError:
        return None
    try:
        return current_runtime().find_api(bot_self_id)
    except Exception:
        return None


async def call_action(
    action: str,
    params: dict[str, object],
    *,
    bot_self_id: str = "",
    bot: Any = None,
    bot_id: str = "",
    target_type: str = "group",
    target_id: str | None = None,
    timeout: float = 10.0,
    legacy_action: str = "",
    legacy_params: dict[str, object] | None = None,
) -> ActionResult:
    """调一次平台动作。

    先试 OneBotUID 的 WS 连接，直接调 ``action``（OneBot v11 接口名）；
    找不到连接时退回核心的 ``Bot.call_action``，用 ``legacy_action`` 与
    ``legacy_params`` 适配其它适配器的命名。
    """
    api = find_onebot_api(bot_self_id)
    if api is not None:
        resp = await api.call(action, params, timeout)
        if resp is None:
            return ActionResult(False, message="连接不可用或等待响应超时")
        retcode = resp.get("retcode")
        if isinstance(retcode, int) and retcode not in (0, 1):
            message = str(resp.get("wording") or resp.get("message") or "协议端返回失败")
            return ActionResult(False, retcode=retcode, message=message)
        return ActionResult(
            True,
            data=resp.get("data"),
            retcode=retcode if isinstance(retcode, int) else 0,
        )

    call = getattr(bot, "call_action", None) if bot is not None else None
    if call is None:
        return ActionResult(False, message="未找到 OneBotUID 连接，且当前核心没有平台动作通道")

    result = await call(
        legacy_action or action,
        legacy_params if legacy_params is not None else params,
        target_type=target_type,
        target_id=target_id,
        bot_id=bot_id,
        bot_self_id=bot_self_id,
        timeout=timeout,
    )
    return ActionResult(
        bool(getattr(result, "ok", False)),
        data=getattr(result, "data", None),
        message=str(getattr(result, "message", "") or ""),
        retcode=int(getattr(result, "retcode", 0) or 0),
    )
