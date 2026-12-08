"""机器人被邀请进群时的自动准入。

适配器把 ``request.group.invite`` 也上报成 ``meta-group_join_request``，
``sub_type=invite``；这里按群授权记录决定同意或拒绝：

- 不计费 BOT：直接同意；
- 群在有效授权期内：同意；
- 无授权或已过期：拒绝，并带上原因。
"""

from __future__ import annotations

import time

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event

from .xiaoan_group import get_diff_days, normalize_paid_bot_id, resolve_paid_group_record
from .xiaoan_store import Subscription, get_groups
from .xiaoan_botmap import BotTarget, remember, get_target
from .xiaoan_config import get_bool, get_data_dir, get_server_dir, get_ignored_bots
from .xiaoan_platform import call_action
from .xiaoan_directory import remember_group

sv_invite = SV("小岸入群审批", pm=6, priority=1, area="ALL")

_SEEN_TTL_SECONDS = 6 * 3600
_seen: dict[str, float] = {}


def decide_invite(
    groups: list[Subscription],
    group_id: str,
    bot_uin: str,
    ignored_bots: list[str],
) -> tuple[bool, str]:
    """纯决策函数，方便单测。返回 (是否同意, 拒绝理由/策略说明)。"""
    normalized_bot = normalize_paid_bot_id(bot_uin)
    if normalized_bot and normalized_bot in set(ignored_bots):
        return True, "不计费 BOT"

    resolved = resolve_paid_group_record(groups, group_id, bot_uin)
    if resolved is None:
        return False, "本群未购买或未绑定机器人服务"
    days = get_diff_days(resolved.record.expire_time)
    if days < 0:
        return False, f"本群服务已于 {resolved.record.expire_time} 到期"
    return True, f"授权有效期至 {resolved.record.expire_time}"


def _prune_seen(now: float) -> None:
    for flag, ts in list(_seen.items()):
        if now - ts > _SEEN_TTL_SECONDS:
            _seen.pop(flag, None)


def _target_for(ev: Event) -> BotTarget | None:
    target = get_target(str(ev.group_id or ""))
    if target is not None:
        return target
    if not ev.group_id:
        return None
    return BotTarget(
        ws_bot_id=ev.WS_BOT_ID or ev.bot_id,
        bot_id=ev.real_bot_id or ev.bot_id,
        bot_self_id=ev.bot_self_id,
    )


@sv_invite.on_meta("group_join_request")
async def xiaoan_invite_approval(bot: Bot, ev: Event) -> None:
    data = ev.meta_event_data
    sub_type = data["sub_type"] if "sub_type" in data and isinstance(data["sub_type"], str) else ""
    if sub_type != "invite":
        return
    if not get_bool("auto_accept_invites", True):
        return

    flag = data["flag"] if "flag" in data and isinstance(data["flag"], str) else ""
    group_id = data["group_id"] if "group_id" in data and isinstance(data["group_id"], str) else str(ev.group_id or "")
    if not flag or not group_id:
        logger.warning("[XiaoAnBilling] 入群邀请缺少 flag/group_id，跳过")
        return

    now = time.time()
    _prune_seen(now)
    if flag in _seen:
        return
    _seen[flag] = now

    bot_uin = data["bot_uin"] if "bot_uin" in data and isinstance(data["bot_uin"], str) else ev.bot_self_id
    groups = await get_groups(get_server_dir(), get_data_dir(), force=True)
    approve, policy = decide_invite(groups, group_id, bot_uin, get_ignored_bots())
    if not approve and bot_uin != ev.bot_self_id:
        # QQBot 上报的 bot_uin 是真实账号，bot_self_id 是 appid；别名映射可能只认其中一个。
        approve, policy = decide_invite(groups, group_id, ev.bot_self_id, get_ignored_bots())

    reason = "" if approve else policy
    ok, error = await _handle_invite(bot, ev, flag, approve, reason)
    action = "同意" if approve else "拒绝"
    if ok:
        logger.info(f"[XiaoAnBilling] 已{action}入群邀请 group={group_id} bot={bot_uin} policy={policy}")
        if approve:
            await remember(ev)
            group_name = data["group_name"] if "group_name" in data and isinstance(data["group_name"], str) else ""
            target = _target_for(ev)
            if target is not None:
                remember_group(group_id, group_name, target)
    else:
        logger.warning(
            f"[XiaoAnBilling] {action}入群邀请失败 group={group_id} bot={bot_uin} "
            f"error={error} policy={policy}"
        )


async def _handle_invite(
    bot: Bot,
    ev: Event,
    flag: str,
    approve: bool,
    reason: str,
) -> tuple[bool, str]:
    """同意/拒绝一条进群邀请，返回 (是否成功, 失败原因)。

    走 ``xiaoan_platform``：优先 OneBotUID 的 WS 连接直调 ``set_group_add_request``，
    没有连接时退回 ``Bot.call_action("group_handle_request")``。
    """
    params: dict[str, object] = {"flag": flag, "sub_type": "invite", "approve": approve}
    if reason:
        params["reason"] = reason

    result = await call_action(
        "set_group_add_request",
        params,
        bot=bot,
        bot_id=ev.bot_id,
        bot_self_id=ev.bot_self_id,
        target_type="group",
        target_id=str(ev.group_id or ""),
        timeout=12.0,
        legacy_action="group_handle_request",
        legacy_params={"flag": flag, "approve": approve, "reason": reason, "sub_type": "invite"},
    )
    if result.ok:
        return True, ""
    return False, result.message or "平台拒绝处理入群邀请"
