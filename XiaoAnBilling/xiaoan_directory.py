"""Bot 当前所在群的实时目录。

适配器的 ``get_group_list`` 平台动作（OneBot/NapCat 的群列表接口）会返回 Bot
当前加入的全部群；这里按「连接 × Bot 账号」分别拉取并缓存成
``group_directory.json``，供自动清理、临期提醒、状态卡群名和 AI 群列表查询使用。

一个连接（``ws_bot_id``）下可能挂着多个 QQ 账号（``bot_self_id``，例如
ws-plugin 的 ``uin: all``）。因此不能只问一次就覆盖整条连接：要么由适配器返回
全部账号（回执带 ``bots`` 字段），要么逐个账号查询后按账号合并。
"""

from __future__ import annotations

import json
import asyncio
from typing import Any
from dataclasses import dataclass

from gsuid_core.bot import Bot
from gsuid_core.gss import gss
from gsuid_core.logger import logger

from .xiaoan_paths import GROUP_DIRECTORY_PATH
from .xiaoan_botmap import BotTarget, load_targets
from .xiaoan_platform import call_action


@dataclass(frozen=True, slots=True)
class GroupEntry:
    target: BotTarget
    group_name: str = ""


@dataclass(frozen=True, slots=True)
class BotGroupList:
    """一次针对某个 Bot 账号（或一轮全部账号）的群列表回执。"""

    ws_bot_id: str
    bot_id: str
    bot_self_id: str
    groups: tuple[tuple[str, str], ...] = ()
    error: str = ""
    aggregate: bool = False
    # 适配器上报的该账号群数（共享群会同时计入多个账号）；None 时用 len(groups)。
    group_count: int | None = None

    @property
    def ok(self) -> bool:
        return not self.error

    @property
    def count(self) -> int:
        return self.group_count if self.group_count is not None else len(self.groups)


@dataclass(frozen=True, slots=True)
class GroupDirectoryReport:
    """群目录刷新结果。``groups`` 是刷新后的全量快照（群号 -> 群名）。"""

    bots: tuple[BotGroupList, ...] = ()
    groups: tuple[tuple[str, str], ...] = ()
    refreshed: bool = False

    @property
    def total_groups(self) -> int:
        return len(self.groups)

    @property
    def ok_bots(self) -> tuple[BotGroupList, ...]:
        return tuple(item for item in self.bots if item.ok)

    @property
    def failed_bots(self) -> tuple[BotGroupList, ...]:
        return tuple(item for item in self.bots if not item.ok)


_directory: dict[str, GroupEntry] | None = None
_refresh_lock: asyncio.Lock | None = None


def _parse_entries(raw: object) -> dict[str, GroupEntry]:
    result: dict[str, GroupEntry] = {}
    if not isinstance(raw, dict):
        return result
    groups = raw["groups"] if "groups" in raw and isinstance(raw["groups"], dict) else raw
    for group_id, entry in groups.items():
        if not isinstance(group_id, str) or not isinstance(entry, dict):
            continue
        ws_bot_id = entry["ws_bot_id"] if "ws_bot_id" in entry else ""
        bot_id = entry["bot_id"] if "bot_id" in entry else ""
        bot_self_id = entry["bot_self_id"] if "bot_self_id" in entry else ""
        if not isinstance(ws_bot_id, str) or not isinstance(bot_id, str) or not isinstance(bot_self_id, str):
            continue
        if not group_id or not ws_bot_id or not bot_id:
            continue
        group_name = entry["group_name"] if "group_name" in entry and isinstance(entry["group_name"], str) else ""
        result[group_id] = GroupEntry(
            target=BotTarget(ws_bot_id=ws_bot_id, bot_id=bot_id, bot_self_id=bot_self_id),
            group_name=group_name,
        )
    return result


def load_directory() -> dict[str, GroupEntry]:
    global _directory
    if _directory is not None:
        return _directory
    try:
        raw: object = json.loads(GROUP_DIRECTORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _directory = {}
        return _directory
    _directory = _parse_entries(raw)
    return _directory


def _snapshot() -> dict[str, Any]:
    entries = load_directory()
    return {
        "groups": {
            group_id: {
                "ws_bot_id": entry.target.ws_bot_id,
                "bot_id": entry.target.bot_id,
                "bot_self_id": entry.target.bot_self_id,
                "group_name": entry.group_name,
            }
            for group_id, entry in entries.items()
        }
    }


def _write_directory() -> None:
    payload = json.dumps(_snapshot(), ensure_ascii=False, indent=2)
    tmp = GROUP_DIRECTORY_PATH.with_name(f"{GROUP_DIRECTORY_PATH.name}.tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(GROUP_DIRECTORY_PATH)


def directory_targets() -> dict[str, BotTarget]:
    return {group_id: entry.target for group_id, entry in load_directory().items()}


def get_group_name(group_id: str) -> str:
    entry = load_directory().get(group_id)
    if entry is not None and entry.group_name and entry.group_name != "1":
        return entry.group_name
    return ""


def remember_group(
    group_id: str,
    group_name: str = "",
    target: BotTarget | None = None,
) -> None:
    """记住一个群的 Bot 上下文/群名；只更新内存，下一次 refresh 落盘。"""
    if not group_id:
        return
    entries = load_directory()
    entry = entries.get(group_id)
    if target is None and entry is not None:
        target = entry.target
    if target is None:
        return
    clean_name = group_name.strip()
    if clean_name == "1":
        clean_name = ""
    new_entry = GroupEntry(target=target, group_name=clean_name or (entry.group_name if entry else ""))
    if entries.get(group_id) != new_entry:
        entries[group_id] = new_entry


def forget_group(group_id: str) -> None:
    entries = load_directory()
    if entries.pop(group_id, None) is not None:
        _write_directory()


# CoreGroup 是历史消息记账，可能包含 Bot 已经退出的群，绝不能用它生成清理名单。
# 它只在拿不到实时群名时做兜底显示。
async def _core_group_name(group_id: str) -> str:
    try:
        from gsuid_core.utils.database.models import CoreGroup

        group = await CoreGroup.base_select_data(group_id=group_id)
        if group is not None and group.group_name and group.group_name != "1":
            return str(group.group_name)
    except Exception:
        return ""
    return ""


async def resolve_group_name(bot: Bot, group_id: str) -> str:
    """优先用实时 get_group_info，其次目录缓存，最后 CoreGroup。"""
    cached = get_group_name(group_id)
    if cached:
        return cached
    result = await call_action(
        "get_group_info",
        {"group_id": group_id},
        bot=bot,
        bot_id=bot.bot_id,
        bot_self_id=bot.bot_self_id,
        target_type="group",
        target_id=group_id,
        timeout=8.0,
    )
    if result.ok:
        payload = result.data if isinstance(result.data, dict) else {}
        raw_name = payload.get("group_name", "")
        group_name = raw_name.strip() if isinstance(raw_name, str) else ""
        if group_name and group_name != "1":
            target = BotTarget(
                ws_bot_id=bot.ev.WS_BOT_ID or bot.ev.bot_id,
                bot_id=bot.ev.real_bot_id or bot.ev.bot_id,
                bot_self_id=bot.ev.bot_self_id,
            )
            remember_group(group_id, group_name, target)
            return group_name
    return await _core_group_name(group_id)


def _lock() -> asyncio.Lock:
    global _refresh_lock
    if _refresh_lock is None:
        _refresh_lock = asyncio.Lock()
    return _refresh_lock


def parse_group_list_payload(
    data: object,
) -> tuple[list[tuple[str, str, str]], list[tuple[str, int, str]] | None]:
    """解析群列表回执。

    返回 ``(groups, bots)``：

    - ``groups``：``(群号, 群名, bot_self_id)`` 列表；单账号回执里没有
      ``bot_self_id`` 时回退到顶层的 ``bot_self_id``。
    - ``bots``：适配器返回了 ``bots`` 字段时为
      ``[(bot_self_id, group_count, bot_id)]``，说明这是「全部账号」的聚合回执；
      旧适配器为 ``None``。
    """
    if not isinstance(data, dict):
        return [], None
    raw_groups = data["groups"] if "groups" in data else None
    if not isinstance(raw_groups, list):
        return [], None
    raw_self_id = data["bot_self_id"] if "bot_self_id" in data else ""
    fallback_self_id = raw_self_id if isinstance(raw_self_id, str) else ""

    groups: list[tuple[str, str, str]] = []
    for item in raw_groups:
        if not isinstance(item, dict):
            continue
        group_id = item["group_id"] if "group_id" in item else ""
        if not isinstance(group_id, str) or not group_id:
            continue
        group_name = item["group_name"] if "group_name" in item and isinstance(item["group_name"], str) else ""
        bot_self_id = item["bot_self_id"] if "bot_self_id" in item and isinstance(item["bot_self_id"], str) else ""
        groups.append((group_id, group_name, bot_self_id or fallback_self_id))

    bots: list[tuple[str, int, str]] | None = None
    raw_bots = data["bots"] if "bots" in data else None
    if isinstance(raw_bots, list):
        bots = []
        for item in raw_bots:
            if not isinstance(item, dict):
                continue
            bot_self_id = item["bot_self_id"] if "bot_self_id" in item else ""
            if not isinstance(bot_self_id, str) or not bot_self_id:
                continue
            raw_count = item["group_count"] if "group_count" in item else 0
            raw_bot_id = item["bot_id"] if "bot_id" in item else ""
            bots.append(
                (
                    bot_self_id,
                    raw_count if isinstance(raw_count, int) else 0,
                    raw_bot_id if isinstance(raw_bot_id, str) else "",
                )
            )
    return groups, bots


def _onebot_group_list(items: list[object], bot_self_id: str) -> list[tuple[str, str, str]]:
    """把 OneBot ``get_group_list`` 的数组结果转成 ``(群号, 群名, bot_self_id)``。"""
    groups: list[tuple[str, str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        group_id = str(item.get("group_id") or "")
        if not group_id:
            continue
        raw_name = item.get("group_name")
        groups.append((group_id, raw_name.strip() if isinstance(raw_name, str) else "", bot_self_id))
    return groups


def _known_accounts(
    ws_bot_id: str,
    targets: dict[str, BotTarget],
    entries: dict[str, GroupEntry],
) -> dict[str, BotTarget]:
    """收集某条连接下已知的 Bot 账号（bot_self_id -> target）。"""
    known: dict[str, BotTarget] = {}
    for target in targets.values():
        if target.ws_bot_id == ws_bot_id and target.bot_self_id:
            known.setdefault(target.bot_self_id, target)
    for entry in entries.values():
        if entry.target.ws_bot_id == ws_bot_id and entry.target.bot_self_id:
            known.setdefault(entry.target.bot_self_id, entry.target)
    return known


def _resolve_bot_id(
    ws_bot_id: str,
    bot_self_id: str,
    known: dict[str, BotTarget],
    fallback: str,
) -> str:
    target = known.get(bot_self_id)
    if target is not None and target.bot_id:
        return target.bot_id
    return fallback


def _cached_groups(
    entries: dict[str, GroupEntry],
    ws_bot_id: str,
    bot_self_id: str,
) -> tuple[tuple[str, str], ...]:
    return tuple(
        (group_id, entry.group_name)
        for group_id, entry in entries.items()
        if entry.target.ws_bot_id == ws_bot_id and entry.target.bot_self_id == bot_self_id
    )


async def _call_group_list(
    bot: Any,
    bot_id: str,
    bot_self_id: str,
    timeout: float,
) -> tuple[list[tuple[str, str, str]], list[tuple[str, int, str]] | None, str, str]:
    result = await call_action(
        "get_group_list",
        {},
        bot=bot,
        bot_id=bot_id,
        bot_self_id=bot_self_id,
        target_type="group",
        target_id=None,
        timeout=timeout,
    )
    if not result.ok:
        return [], None, bot_self_id, result.message or "平台未返回结果"

    if isinstance(result.data, list):
        # OneBot 的 get_group_list 直接返回群数组，没有聚合回执与账号字段
        return _onebot_group_list(result.data, bot_self_id), None, bot_self_id, ""

    groups, bots = parse_group_list_payload(result.data)
    raw_self_id = result.data["bot_self_id"] if isinstance(result.data, dict) and "bot_self_id" in result.data else ""
    resolved_self_id = raw_self_id if isinstance(raw_self_id, str) else ""
    return groups, bots, resolved_self_id or bot_self_id, ""


async def _fetch_account(
    ws_bot_id: str,
    bot: Any,
    known: dict[str, BotTarget],
    fallback_bot_id: str,
    bot_self_id: str,
    entries: dict[str, GroupEntry],
) -> BotGroupList:
    bot_id = _resolve_bot_id(ws_bot_id, bot_self_id, known, fallback_bot_id)
    groups, _, _resolved_self_id, error = await _call_group_list(bot, bot_id, bot_self_id, timeout=10.0)
    if error:
        cached = _cached_groups(entries, ws_bot_id, bot_self_id)
        return BotGroupList(
            ws_bot_id=ws_bot_id,
            bot_id=bot_id,
            bot_self_id=bot_self_id,
            groups=cached,
            error=error,
        )
    return BotGroupList(
        ws_bot_id=ws_bot_id,
        bot_id=bot_id,
        bot_self_id=bot_self_id,
        groups=tuple((group_id, group_name) for group_id, group_name, _ in groups),
    )


async def _fetch_connection(
    ws_bot_id: str,
    bot: Any,
    targets: dict[str, BotTarget],
    entries: dict[str, GroupEntry],
) -> list[BotGroupList]:
    """拉取一条连接下所有账号的群列表。

    优先要求适配器返回聚合结果（``bot_self_id`` 留空，回执带 ``bots``）；
    旧适配器则退回逐个已知账号查询。任何一层失败都不影响另一层。
    """
    known = _known_accounts(ws_bot_id, targets, entries)
    fallback_bot_id = next((target.bot_id for target in known.values() if target.bot_id), ws_bot_id)

    groups, bots, resolved_self_id, error = await _call_group_list(bot, fallback_bot_id, "", timeout=30.0)
    if bots and not error:
        counts = {bot_self_id: (group_count, item_bot_id) for bot_self_id, group_count, item_bot_id in bots}
        per_account: dict[str, list[tuple[str, str]]] = {item: [] for item in counts}
        for group_id, group_name, bot_self_id in groups:
            per_account.setdefault(bot_self_id, []).append((group_id, group_name))
        results: list[BotGroupList] = []
        for bot_self_id in sorted(set(counts) | set(per_account)):
            account_groups = per_account.get(bot_self_id, ())
            group_count, account_bot_id = counts.get(bot_self_id, (len(account_groups), ""))
            results.append(
                BotGroupList(
                    ws_bot_id=ws_bot_id,
                    bot_id=account_bot_id or _resolve_bot_id(ws_bot_id, bot_self_id, known, fallback_bot_id),
                    bot_self_id=bot_self_id,
                    groups=tuple(account_groups),
                    aggregate=True,
                    group_count=group_count,
                )
            )
        return results

    if known:
        semaphore = asyncio.Semaphore(6)

        async def _one(bot_self_id: str) -> BotGroupList:
            async with semaphore:
                return await _fetch_account(
                    ws_bot_id,
                    bot,
                    known,
                    fallback_bot_id,
                    bot_self_id,
                    entries,
                )

        return list(await asyncio.gather(*(_one(bot_self_id) for bot_self_id in sorted(known))))

    if error:
        logger.info(f"[XiaoAnBilling] 获取群列表失败 ws={ws_bot_id}: {error}")
        return [
            BotGroupList(
                ws_bot_id=ws_bot_id,
                bot_id=fallback_bot_id,
                bot_self_id=resolved_self_id,
                error=error,
            )
        ]
    return [
        BotGroupList(
            ws_bot_id=ws_bot_id,
            bot_id=fallback_bot_id,
            bot_self_id=resolved_self_id,
            groups=tuple((group_id, group_name) for group_id, group_name, _ in groups),
        )
    ]


def merge_directory(
    entries: dict[str, GroupEntry],
    results: list[BotGroupList],
) -> dict[str, GroupEntry]:
    """把本轮拉取结果合并进旧目录。

    成功的账号/整条连接整体替换旧条目；失败的账号保留旧缓存，避免一次网络
    抖动把清理名单清空。聚合回执按整条连接替换，单账号回执只替换该账号。
    """
    merged = dict(entries)
    aggregate_ws = {item.ws_bot_id for item in results if item.ok and item.aggregate}
    account_keys = {(item.ws_bot_id, item.bot_self_id) for item in results if item.ok and not item.aggregate}
    if aggregate_ws:
        merged = {group_id: entry for group_id, entry in merged.items() if entry.target.ws_bot_id not in aggregate_ws}
    if account_keys:
        merged = {
            group_id: entry
            for group_id, entry in merged.items()
            if (entry.target.ws_bot_id, entry.target.bot_self_id) not in account_keys
        }

    for item in results:
        if not item.ok:
            continue
        for group_id, group_name in item.groups:
            clean_name = group_name.strip() if group_name.strip() != "1" else ""
            previous = entries.get(group_id)
            merged[group_id] = GroupEntry(
                target=BotTarget(
                    ws_bot_id=item.ws_bot_id,
                    bot_id=item.bot_id,
                    bot_self_id=item.bot_self_id,
                ),
                group_name=clean_name or (previous.group_name if previous is not None else ""),
            )
    return merged


async def refresh_group_directory() -> GroupDirectoryReport:
    """向每个在线连接/账号拉取一次全量群列表，并返回刷新报告。"""
    global _directory
    async with _lock():
        targets = load_targets()
        entries = load_directory()
        active = [(ws_bot_id, bot) for ws_bot_id, bot in list(gss.active_bot.items()) if bot.bot is not None]
        if not active:
            logger.info("[XiaoAnBilling] 群目录刷新跳过：没有在线 Bot")
            return GroupDirectoryReport(bots=(), groups=_entry_pairs(entries), refreshed=False)

        results: list[BotGroupList] = []
        for ws_bot_id, bot in active:
            try:
                results.extend(await _fetch_connection(ws_bot_id, bot, targets, entries))
            except Exception as exc:  # 单条连接异常不能拖垮整次刷新
                logger.warning(f"[XiaoAnBilling] 刷新群列表异常 ws={ws_bot_id}: {type(exc).__name__}: {exc}")
                results.append(
                    BotGroupList(
                        ws_bot_id=ws_bot_id,
                        bot_id=ws_bot_id,
                        bot_self_id="",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )

        if not any(item.ok for item in results):
            return GroupDirectoryReport(bots=tuple(results), groups=_entry_pairs(entries), refreshed=False)

        merged = merge_directory(entries, results)
        _directory = merged
        await asyncio.to_thread(_write_directory)
        account_count = len({(item.ws_bot_id, item.bot_self_id) for item in results if item.ok})
        logger.info(
            f"[XiaoAnBilling] 群目录已刷新：{account_count} 个 Bot 账号，{len(merged)} 个群，"
            f"失败 {len([item for item in results if not item.ok])} 个"
        )
        return GroupDirectoryReport(
            bots=tuple(results),
            groups=_entry_pairs(merged),
            refreshed=True,
        )


def _entry_pairs(entries: dict[str, GroupEntry]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((group_id, entry.group_name) for group_id, entry in entries.items()))


def format_group_directory_report(
    report: GroupDirectoryReport,
    keyword: str = "",
    limit: int = 50,
) -> str:
    """把刷新报告格式化成给人/AI 看的文本。"""
    pattern = keyword.strip().lower()
    groups = [
        (group_id, group_name)
        for group_id, group_name in report.groups
        if not pattern or pattern in group_id.lower() or pattern in group_name.lower()
    ]
    ok_bots = report.ok_bots
    failed_bots = report.failed_bots
    lines: list[str] = []

    if report.refreshed:
        lines.append("🤖 机器人当前所在群（实时 get_group_list）")
        lines.append(f"在线 Bot 账号：{len(report.bots)} 个（成功 {len(ok_bots)}，失败 {len(failed_bots)}）")
        lines.append(f"群聊总数：{report.total_groups} 个（所有账号按群号去重）")
        if any(item.aggregate for item in ok_bots):
            lines.append("数据来源：适配器返回的全部账号聚合结果。")
        elif ok_bots:
            lines.append("数据来源：逐个账号调用 get_group_list（适配器未返回聚合结果，从未出现过的账号可能未统计）。")
        if failed_bots:
            lines.append("⚠️ 有账号拉取失败，失败账号的群数沿用上次缓存，总数可能不准。")
    else:
        lines.append("⚠️ 实时群列表拉取失败，以下为最近一次缓存的群目录（不是实时结果）")
        lines.append(f"缓存群聊：{report.total_groups} 个")

    if not report.bots:
        lines.append("当前没有在线的 Bot，无法实时拉取群列表。")

    if ok_bots:
        lines.append("")
        lines.append("各账号群数：")
        for item in ok_bots[:20]:
            lines.append(f"- {item.bot_self_id or item.ws_bot_id}：{item.count} 个")
        if len(ok_bots) > 20:
            lines.append(f"……另有 {len(ok_bots) - 20} 个账号未展开")

    if failed_bots:
        lines.append("")
        lines.append("拉取失败的账号：")
        for item in failed_bots[:5]:
            suffix = f"，缓存 {len(item.groups)} 个群" if item.groups else ""
            lines.append(f"- {item.bot_self_id or item.ws_bot_id}：{item.error}{suffix}")
        if len(failed_bots) > 5:
            lines.append(f"……另有 {len(failed_bots) - 5} 个失败账号未展开")

    if pattern and not groups:
        lines.append("")
        lines.append(f"没有匹配「{keyword.strip()}」的群。")
    elif pattern and groups and limit <= 0:
        lines.append("")
        lines.append(f"匹配「{keyword.strip()}」的群：{len(groups)} 个。")
    elif groups and limit > 0:
        shown = min(limit, len(groups))
        lines.append("")
        lines.append(f"群列表（匹配 {len(groups)} 个，显示前 {shown} 个）：")
        for index, (group_id, group_name) in enumerate(groups[:shown], start=1):
            suffix = f" · {group_name}" if group_name else ""
            lines.append(f"{index}. {group_id}{suffix}")
        if len(groups) > shown:
            lines.append(f"……还有 {len(groups) - shown} 个未展开")
    return "\n".join(lines)
