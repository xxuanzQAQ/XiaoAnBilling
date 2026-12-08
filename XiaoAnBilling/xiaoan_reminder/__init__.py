"""定时任务：凌晨自动退群 + 中午临期提醒。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from gsuid_core.aps import scheduler
from gsuid_core.logger import logger

from ..xiaoan_group import (
    PaidRecord,
    get_diff_days,
    normalize_paid_group_id,
    resolve_paid_group_record,
)
from ..xiaoan_store import Subscription, get_groups
from ..xiaoan_botmap import forget, leave_group, send_to_group, bot_target_uin, load_all_targets
from ..xiaoan_config import (
    get_int,
    get_bool,
    get_data_dir,
    get_server_dir,
    get_ignored_bots,
)
from ..xiaoan_directory import refresh_group_directory


@dataclass(frozen=True, slots=True)
class CleanupCandidate:
    group_id: str
    bot_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class CleanupPlan:
    to_leave: list[CleanupCandidate]
    total: int
    keep: int
    ignored_bots: int
    ignored_groups: int


def build_cleanup_plan(groups: list[Subscription]) -> CleanupPlan:
    ignored = set(get_ignored_bots())
    to_leave: list[CleanupCandidate] = []
    total = 0
    keep = 0
    ignored_bots = 0
    ignored_groups = 0

    for group_id, target in load_all_targets().items():
        target_bot = bot_target_uin(target)
        if target_bot and target_bot in ignored:
            ignored_bots += 1
            ignored_groups += 1
            continue
        resolved = resolve_paid_group_record(groups, group_id, target_bot)
        if resolved is None:
            total += 1
            to_leave.append(
                CleanupCandidate(group_id=group_id, bot_id=target_bot or target.bot_self_id, reason="不在白名单中哦")
            )
            continue
        record = resolved.record
        bot_id = target_bot or resolved.bot_id
        total += 1
        if record.auto_leave_exempt:
            keep += 1
            continue
        if get_diff_days(record.expire_time) < 0:
            to_leave.append(
                CleanupCandidate(
                    group_id=group_id,
                    bot_id=bot_id,
                    reason=f"服务时间已经到了 ({record.expire_time})",
                )
            )
        else:
            keep += 1

    return CleanupPlan(
        to_leave=to_leave,
        total=total,
        keep=keep,
        ignored_bots=ignored_bots,
        ignored_groups=ignored_groups,
    )


def format_cleanup_report(plan: CleanupPlan, preview: bool, extra: str = "") -> str:
    msg = (
        "全量检查报告\n"
        f"一共扫描了 {plan.total} 个计费群实例\n"
        f"合规留存: {plan.keep} 个\n"
        f"不计费BOT: {plan.ignored_bots} 个\n"
        f"待离开的群: {len(plan.to_leave)} 个\n"
    )
    if extra:
        msg += f"{extra}\n"
    if preview and plan.to_leave:
        msg += "\n--- 违规/过期详情 (前 30 个) ---\n"
        for index, item in enumerate(plan.to_leave[:30], start=1):
            msg += f"{index}. [Bot:{item.bot_id or '未知'}] 群{item.group_id}\n   原因: {item.reason}\n"
        msg += "\n确认没有问题的话请发送 #确认清理 哦~"
    return msg


FAREWELL_TEXT = (
    "呜呜...大家再见啦，小岸的服务到期/未授权，要暂时离开大家了~\n"
    "期待主人们再次接小岸回家！\n"
    "续费请联系+v:Spread00\n"
    "交流请加售后群: 1040687058"
)


async def execute_leave_candidates(candidates: list[CleanupCandidate]) -> tuple[int, list[str]]:
    success = 0
    failures: list[str] = []
    latest = await get_groups(get_server_dir(), get_data_dir(), force=True)
    ignored = set(get_ignored_bots())
    for item in candidates:
        if item.bot_id and item.bot_id in ignored:
            continue
        resolved = resolve_paid_group_record(latest, item.group_id, item.bot_id)
        if resolved is not None:
            if resolved.record.auto_leave_exempt:
                continue
            if get_diff_days(resolved.record.expire_time) >= 0:
                continue
        await send_to_group(item.group_id, FAREWELL_TEXT)
        await asyncio.sleep(1.5)
        ok, message = await leave_group(item.group_id)
        if ok:
            success += 1
            await forget(item.group_id)
        else:
            failures.append(f"{item.group_id}: {message}")
        await asyncio.sleep(1.0)
    return success, failures


async def perform_automatic_cleanup() -> None:
    server_dir = get_server_dir()
    data_dir = get_data_dir()
    await refresh_group_directory()
    groups = await get_groups(server_dir, data_dir, force=True)
    plan = build_cleanup_plan(groups)
    if not plan.to_leave:
        logger.info("[XiaoAnBilling] 自动清理：没有需要退出的群")
        return
    success, failures = await execute_leave_candidates(plan.to_leave)
    logger.info(f"[XiaoAnBilling] 自动清理完成：成功 {success} 个，失败 {len(failures)} 个")
    for failure in failures:
        logger.warning(f"[XiaoAnBilling] 自动清理失败 {failure}")


def reminder_text(group: PaidRecord, days: int) -> str:
    if days == 0:
        return (
            "【小岸紧急提醒】\n"
            "呜呜...本群的小岸陪伴时间今天就要结束了！\n"
            f"到期时间：{group.expire_time}\n"
            "如果没有及时投喂，小岸明天就要被迫离开大家了哦~\n"
            "续费/交流售后群：1040687058"
        )
    return (
        "【小岸温馨提醒】\n"
        f"滴滴滴！本群的小岸陪伴时间还有 {days} 天就要到期啦~\n"
        f"到期时间：{group.expire_time}\n"
        "为了小岸能一直陪伴大家，请管理员及时联系主人续费哦！\n"
        "续费/交流售后群：1040687058"
    )


async def send_expiring_reminders() -> tuple[int, int]:
    await refresh_group_directory()
    groups = await get_groups(get_server_dir(), get_data_dir(), force=True)
    ignored = set(get_ignored_bots())
    targets = load_all_targets()
    sent = 0
    skipped = 0
    for group in groups:
        group_id = normalize_paid_group_id(group.group)
        if not group_id:
            continue
        target = targets.get(group_id)
        if target is not None:
            ignored_uin = bot_target_uin(target)
            if ignored_uin and ignored_uin in ignored:
                continue
        days = get_diff_days(group.expire_time)
        if days < 0 or days > 3:
            continue
        ok = await send_to_group(group_id, reminder_text(group, days))
        if ok:
            sent += 1
        else:
            skipped += 1
        await asyncio.sleep(2)
    return sent, skipped


async def perform_expiring_reminder() -> None:
    sent, skipped = await send_expiring_reminders()
    logger.info(f"[XiaoAnBilling] 临期提醒完成：发送 {sent} 个，跳过 {skipped} 个")


def _register_jobs() -> None:
    cleanup_hour = get_int("cleanup_hour", 2)
    reminder_hour = get_int("reminder_hour", 12)
    jobs = [
        (
            "XiaoAnBilling_AutoClean",
            perform_automatic_cleanup,
            cleanup_hour,
            get_bool("auto_cleanup", True),
        ),
        (
            "XiaoAnBilling_ExpiringReminder",
            perform_expiring_reminder,
            reminder_hour,
            get_bool("expiring_reminder", True),
        ),
    ]
    for job_id, func, hour, enabled in jobs:
        if not enabled:
            if scheduler.get_job(job_id) is not None:
                scheduler.remove_job(job_id)
            continue
        scheduler.add_job(
            func,
            "cron",
            hour=hour,
            minute=0,
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
    logger.info(f"[XiaoAnBilling] 定时任务已注册：自动清理 {cleanup_hour}:00，临期提醒 {reminder_hour}:00")


_register_jobs()
