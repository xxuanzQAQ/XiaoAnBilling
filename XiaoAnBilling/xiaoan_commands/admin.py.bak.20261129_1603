"""主人侧命令：领养增删改续、批量调整、清理、BOT/映射配置。"""

from __future__ import annotations

import time
from datetime import date, timedelta

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .common import reply, ai_text, prepare, send_card
from ..xiaoan_group import (
    PaidAlias,
    now_string,
    same_openid,
    get_diff_days,
    has_ai_service,
    format_owner_qq,
    calculate_renewal,
    display_bot_label,
    shift_expire_date,
    normalize_tier_name,
    normalize_paid_alias,
    normalize_paid_bot_id,
    normalize_paid_group_id,
    resolve_paid_group_record,
    extract_bot_id_from_group_id,
)
from ..xiaoan_pricing import (
    known_tiers,
    available_tiers,
    normalize_tier,
)
from ..xiaoan_store import Subscription, get_groups, save_groups
from ..xiaoan_config import save_config, get_data_dir, get_server_dir, get_ignored_bots
from ..xiaoan_render import (
    build_list_html,
    build_search_html,
)
from ..xiaoan_billing import split_args, find_record, sort_by_days, parse_add_input, split_active_expired
from ..xiaoan_reminder import (
    CleanupCandidate,
    build_cleanup_plan,
    format_cleanup_report,
    send_expiring_reminders,
    execute_leave_candidates,
)
from ..xiaoan_directory import refresh_group_directory, format_group_directory_report

sv_admin = SV("小岸付费管理", pm=0, priority=5, area="ALL")

_CONFIRM_TTL = 60.0
_confirmations: dict[str, tuple[float, list[CleanupCandidate]]] = {}


async def _load() -> list[Subscription]:
    # 账本由付费网站与 Yunzai 插件共用，写操作前强制读最新值，避免覆盖网站刚写入的记录。
    return await get_groups(get_server_dir(), get_data_dir(), force=True)


async def _save(groups: list[Subscription]) -> None:
    await save_groups(get_server_dir(), get_data_dir(), groups)


def _format_error() -> str:
    return "格式不对哦主人！格式：#新增领养 群号-天数-档位-QQ"


@sv_admin.on_command(
    ("#新增领养",),
    prefix=False,
    to_ai="""
新增一个群的付费领养授权。仅主人可用。

Args:
    text: 参数，格式为「群号-天数-档位-QQ」，例如 "908346275-30-高级版-123456789"。
        档位可选 普通版/高级版（也接受 normal/p/15、advanced/vip/a/20）。
""",
)
async def xiaoan_add_group(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    parsed = parse_add_input(ev.text)
    if parsed is None:
        await reply(bot, _format_error())
        return
    group, days, tier, owner_qq = parsed
    if tier not in available_tiers():
        await reply(
            bot,
            f"档位 [{tier}] 现在不可用呀，可选：{'、'.join(available_tiers())}",
        )
        return

    groups = await _load()
    if find_record(groups, group) is not None:
        await reply(bot, f"群 {group} 已经领养过小岸啦！")
        return

    expire_time = (date.today() + timedelta(days=days)).strftime("%Y-%m-%d")
    groups.append(
        Subscription(
            group=group,
            tier=tier,
            owner_qq=owner_qq,
            add_time=now_string(),
            expire_time=expire_time,
        )
    )
    await _save(groups)
    await reply(
        bot,
        "好耶！小岸被成功领养啦！\n"
        f"群号: {group} ({tier})\n"
        f"到期时间: {expire_time}\n"
        f"还可以陪伴大家 {days} 天哦~\n"
        "有问题记得加售后群: 1040687058",
    )


@sv_admin.on_command(
    ("#续费领养",),
    prefix=False,
    to_ai="""
给已领养的群续费，可在续费时切换档位。仅主人可用。

Args:
    text: 参数，格式为「群号-天数」或「群号-天数-新档位」，例如 "908346275-30-高级版"。
        同档位从原到期日顺延；换档只改档位，已有剩余天数原样保留（不折算），新购天数照常顺延。
""",
)
async def xiaoan_renew_group(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    args = split_args(ev.text)
    if len(args) < 2:
        await reply(bot, "格式不对哦主人！格式：#续费领养 群号-天数-新档位(可选)")
        return

    group_id = args[0]
    groups = await _load()
    info = find_record(groups, group_id)
    if info is None:
        await reply(bot, f"呜呜找不到群 {group_id} 的记录。")
        return

    days_text: str
    new_tier_text: str
    if len(args) == 2:
        days_text = args[1]
        new_tier_text = info.tier
    elif args[1].lstrip("-").isdigit():
        days_text = args[1]
        new_tier_text = args[2]
    else:
        days_text = args[2]
        new_tier_text = args[1]

    new_tier = normalize_tier_name(new_tier_text) or normalize_tier(new_tier_text)
    if not days_text.lstrip("-").isdigit():
        await reply(bot, f"天数不对劲！[{days_text}] 不是有效数字。")
        return
    if new_tier not in available_tiers():
        await reply(
            bot,
            f"档位 [{new_tier}] 现在不可用呀，可选：{'、'.join(available_tiers())}",
        )
        return

    days = int(days_text)
    old_tier = normalize_tier_name(info.tier) or normalize_tier(info.tier)
    if old_tier not in known_tiers():
        await reply(
            bot,
            f"当前群档位 [{info.tier or '未配置'}] 异常，请先修正档位后再续费。",
        )
        return

    renewal = calculate_renewal(info.expire_time, old_tier, new_tier, days)
    message = f"投喂成功！小岸又能吃饱饱啦~\n群号: {group_id}\n"
    if renewal.tier_changed:
        message += f"档位变更: {old_tier} -> {new_tier}\n"
        if renewal.remaining_days > 0:
            message += f"原剩余 {renewal.remaining_days} 天原样保留（不折算）\n"
        else:
            message += "原授权已过期，从今天重新计算\n"

    info.tier = new_tier
    info.expire_time = renewal.expire_time
    await _save(groups)
    message += (
        f"新到期时间: {info.expire_time}\n"
        f"小岸还能陪伴大家 {get_diff_days(info.expire_time)} 天哦~\n"
        "有问题记得戳售后群: 1040687058"
    )
    await reply(bot, message)


@sv_admin.on_command(
    ("#修改领养",),
    prefix=False,
    to_ai="""
修改群领养的天数/档位/领养人。仅主人可用。

Args:
    text: 参数，格式为「群号-天数-档位-QQ」；可只改天数（群号-天数）、
        只改档位（群号-档位）或只改领养人（群号-30-档位-QQ）。
""",
)
async def xiaoan_update_group(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    args = split_args(ev.text)
    if not args:
        await reply(bot, "格式：#修改领养 群号-天数-档位-QQ")
        return

    groups = await _load()
    target = find_record(groups, args[0])
    if target is None:
        await reply(bot, "没找到这个群哦。")
        return

    group_id = args[0]
    value_a = args[1] if len(args) > 1 else ""
    value_b = args[2] if len(args) > 2 else ""
    owner_qq = args[3] if len(args) > 3 else ""
    change_note = ""

    if value_a and value_b:
        if value_a.lstrip("-").isdigit():
            next_tier = normalize_tier_name(value_b) or normalize_tier(value_b)
            if next_tier not in available_tiers():
                await reply(
                    bot,
                    f"档位 [{value_b}] 现在不可用呀，可选：{'、'.join(available_tiers())}",
                )
                return
            target.expire_time = (date.today() + timedelta(days=int(value_a))).strftime("%Y-%m-%d")
            target.tier = next_tier
        elif value_b.lstrip("-").isdigit():
            next_tier = normalize_tier_name(value_a) or normalize_tier(value_a)
            if next_tier not in available_tiers():
                await reply(
                    bot,
                    f"档位 [{value_a}] 现在不可用呀，可选：{'、'.join(available_tiers())}",
                )
                return
            target.expire_time = (date.today() + timedelta(days=int(value_b))).strftime("%Y-%m-%d")
            target.tier = next_tier
    elif value_a:
        if value_a.lstrip("-").isdigit():
            target.expire_time = (date.today() + timedelta(days=int(value_a))).strftime("%Y-%m-%d")
        else:
            old_tier = normalize_tier_name(target.tier) or normalize_tier(target.tier)
            new_tier = normalize_tier_name(value_a) or normalize_tier(value_a)
            if new_tier not in available_tiers():
                await reply(
                    bot,
                    f"档位 [{value_a}] 现在不可用呀，可选：{'、'.join(available_tiers())}",
                )
                return
            if old_tier not in known_tiers():
                await reply(
                    bot,
                    f"当前群档位 [{target.tier or '未配置'}] 异常，请先修正后再转换。",
                )
                return
            renewal = calculate_renewal(target.expire_time, old_tier, new_tier, 0)
            target.tier = new_tier
            target.expire_time = renewal.expire_time
            if renewal.tier_changed:
                change_note = (
                    f"\n档位变更：{old_tier} -> {new_tier}\n"
                    f"原剩余 {max(renewal.remaining_days, 0)} 天原样保留（不折算）。"
                )

    if target.tier and normalize_tier(target.tier) not in known_tiers():
        await reply(
            bot,
            f"档位 [{target.tier}] 不存在呀，可选：{'、'.join(available_tiers())}",
        )
        return
    if owner_qq:
        target.owner_qq = owner_qq

    await _save(groups)
    await reply(
        bot,
        "修改完成！\n"
        f"群号：{group_id}\n"
        f"档位：{target.tier}\n"
        f"剩余陪伴 {get_diff_days(target.expire_time)} 天。{change_note}",
    )


@sv_admin.on_command(
    ("#删除领养",),
    prefix=False,
    to_ai="""
删除某个群的领养记录（只删账本，不退群）。仅主人可用。

Args:
    text: 要删除的数字群号，例如 "908346275"。
""",
)
async def xiaoan_delete_group(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    target = ev.text.strip()
    if not target:
        await reply(bot, "请输入要删除的群号哦主人~ 例如：#删除领养 123456")
        return
    groups = await _load()
    for index, group in enumerate(groups):
        if group.group == target:
            groups.pop(index)
            await _save(groups)
            await reply(bot, f"已经成功把群 {target} 的记录删掉啦！小岸自由了~")
            return
    await reply(bot, "呜呜...账本里没有这个群的记录呢。")


@sv_admin.on_command(
    ("#清理过期领养",),
    prefix=False,
    to_ai="""
从账本删除所有已过期记录（不会退群）。仅主人可用。

Args:
    text: 无需参数。
""",
)
async def xiaoan_clean_expired(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    groups = await _load()
    before = len(groups)
    groups = [group for group in groups if get_diff_days(group.expire_time) >= 0]
    await _save(groups)
    await reply(bot, f"大扫除完成！从账本里清理了 {before - len(groups)} 个过期记录。")


@sv_admin.on_command(
    ("#所有领养信息",),
    prefix=False,
    to_ai="""
查看领养群列表图片卡片（默认有效群，可选过期群）。仅主人可用。
注意：这里统计的是账本里的领养记录（含已过期、已退群），不是机器人实际加入的群；
用户问「机器人加了多少个群」时用 list_bot_joined_groups，不要用本工具的数字。

Args:
    text: 留空查看有效群；填 "过期" 或 "all" 查看已过期群。
""",
)
async def xiaoan_list_groups(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    groups = await _load()
    if not groups:
        await reply(bot, "目前账本空空如也，小岸好无聊~")
        return

    show_expired = "过期" in ev.text or "all" in ev.text
    active, expired = split_active_expired(groups)
    target_list = sort_by_days(expired if show_expired else active)
    if not target_list:
        await reply(bot, "好耶！没有过期的记录。" if show_expired else "呜呜，当前没有正在运行的有效群组。")
        return

    html = build_list_html(
        target_list,
        len(active),
        len(expired),
        len(groups),
        "过期群组列表" if show_expired else "有效陪伴列表",
    )
    if await send_card(bot, html, "xiao_an_list"):
        ai_text(
            f"{'过期群组' if show_expired else '有效群组'}列表已生成图片："
            f"有效 {len(active)} 个，过期 {len(expired)} 个，共 {len(groups)} 个。"
        )
    else:
        await reply(bot, "图片生成失败，小岸画图出错了")


@sv_admin.on_command(
    ("#机器人群列表", "#机器人所在群"),
    prefix=False,
)
async def xiaoan_bot_group_list(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    await reply(bot, "滴滴滴...小岸正在向所有在线 Bot 拉取实时群列表，请稍等哦~")
    report = await refresh_group_directory()
    await reply(bot, format_group_directory_report(report, limit=30))


@sv_admin.on_command(
    ("#查找领养",),
    prefix=False,
    to_ai="""
按群号/QQBot 群 openid 模糊查找领养记录，返回详情或列表图片。仅主人可用。

Args:
    text: 查找关键词，例如 "9083" 或一段 QQBot 群 openid。
""",
)
async def xiaoan_search_group(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    keyword = ev.text.strip()
    if not keyword:
        await reply(bot, "请输入要查找的群号哦主人~ 例如：#查找领养 123456")
        return

    groups = await _load()
    results = [
        group
        for group in groups
        if keyword in group.group
        or any(keyword in alias.group_id or keyword in display_bot_label(alias.bot) for alias in group.aliases)
    ]
    if not results:
        await reply(bot, f'呜呜...账本里找不到包含 "{keyword}" 的群聊记录呢。')
        return

    if len(results) == 1:
        group = results[0]
        days = get_diff_days(group.expire_time)
        if await send_card(bot, build_search_html(group, days), "xiao_an_search"):
            ai_text(
                f"群 {group.group}：档位 {group.tier}，到期 {group.expire_time}，"
                f"剩余 {days} 天，领养人 {format_owner_qq(group.owner_qq) or '未配置'}。"
            )
        else:
            await reply(
                bot,
                "查询结果：\n"
                f"群号: {group.group}\n"
                f"档位: {group.tier}\n"
                f"领养人: {format_owner_qq(group.owner_qq) or '未配置'}\n"
                f"到期时间: {group.expire_time}\n"
                f"AI 服务: {'已开启' if has_ai_service(group.tier) else '普通版不包含'}\n"
                f"状态: {f'逾期 {abs(days)} 天' if days < 0 else f'剩余 {days} 天'}",
            )
        return

    results = sort_by_days(results)
    active_count = sum(1 for group in results if get_diff_days(group.expire_time) >= 0)
    html = build_list_html(
        results,
        active_count,
        len(results) - active_count,
        len(results),
        f"查找结果：{keyword}",
    )
    if await send_card(bot, html, "xiao_an_search"):
        ai_text(
            f"找到 {len(results)} 条匹配「{keyword}」的记录："
            f"有效 {active_count} 个，过期 {len(results) - active_count} 个，已生成列表图片。"
        )
    else:
        await reply(bot, f"找到 {len(results)} 条匹配记录，但图片渲染失败了呜呜~")


async def _bulk_adjust(bot: Bot, ev: Event, action: str) -> None:
    await prepare(ev)
    text = ev.text.strip()
    if not text or not text.lstrip("-").isdigit():
        await reply(bot, "格式不对哦，请带上天数，比如：#全体补偿 3 或者 #全体扣除 3")
        return
    days = int(text)
    if action == "扣除":
        days = -abs(days)
    elif action == "补偿":
        days = abs(days)

    groups = await _load()
    count = 0
    for group in groups:
        shifted = shift_expire_date(group.expire_time, days)
        if shifted is not None:
            group.expire_time = shifted
            count += 1
    await _save(groups)
    action_word = "增加了" if days >= 0 else "减少了"
    await reply(
        bot,
        f"魔法施放成功！\n小岸给 {count} 个群 {action_word} {abs(days)} 天的陪伴时间。",
    )


@sv_admin.on_command(
    ("#全体补偿",),
    prefix=False,
    to_ai="""
给所有有效领养群统一延长天数。仅主人可用。

Args:
    text: 正整数天数，例如 "3"。
""",
)
async def xiaoan_adjust_compensate(bot: Bot, ev: Event) -> None:
    await _bulk_adjust(bot, ev, "补偿")


@sv_admin.on_command(
    ("#全体扣除",),
    prefix=False,
    to_ai="""
给所有有效领养群统一扣除天数。仅主人可用。

Args:
    text: 正整数天数，例如 "3"。
""",
)
async def xiaoan_adjust_deduct(bot: Bot, ev: Event) -> None:
    await _bulk_adjust(bot, ev, "扣除")


@sv_admin.on_command(
    ("#全体调整",),
    prefix=False,
    to_ai="""
给所有领养群统一增减天数（正数加、负数减）。仅主人可用。

Args:
    text: 带符号整数天数，例如 "3" 或 "-3"。
""",
)
async def xiaoan_adjust_set(bot: Bot, ev: Event) -> None:
    await _bulk_adjust(bot, ev, "调整")


@sv_admin.on_command(
    ("#预览清理群聊",),
    prefix=False,
    to_ai="""
预览自动清理名单：检查有 Bot 上下文的计费群，列出无授权/已过期、应退群的群（只预览不退群）。仅主人可用。
注意：报告里的「扫描了 N 个计费群实例」不是机器人加群总数；问「机器人加了多少个群」用 list_bot_joined_groups。

Args:
    text: 无需参数。
""",
)
async def xiaoan_dry_run_cleanup(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    await reply(bot, "滴滴滴...小岸正在全量扫描所有Bot及群聊状态，请主人稍等哦~")
    report = await refresh_group_directory()
    groups = await _load()
    plan = build_cleanup_plan(groups)
    if report.refreshed:
        detail = (
            f"实时群列表：{report.total_groups} 个群 / {len(report.ok_bots)} 个 Bot 账号"
            "（与上面的计费实例数不是同一个数）"
        )
    else:
        detail = f"缓存群列表：{report.total_groups} 个群（实时拉取失败，不是实时数）"
    await reply(bot, format_cleanup_report(plan, preview=True, extra=detail))


@sv_admin.on_command(
    ("#清理无效群聊",),
    prefix=False,
)
async def xiaoan_request_cleanup(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    await refresh_group_directory()
    groups = await _load()
    plan = build_cleanup_plan(groups)
    if not plan.to_leave:
        await reply(bot, "太棒啦！没有需要清理的群~")
        return
    _confirmations[str(ev.user_id)] = (time.monotonic(), plan.to_leave)
    await reply(
        bot,
        f"主人注意啦：小岸即将离开 {len(plan.to_leave)} 个不合规的群聊！请在 60 秒内发送 #确认清理",
    )


@sv_admin.on_command(
    ("#确认清理",),
    prefix=False,
)
async def xiaoan_confirm_cleanup(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    user_id = str(ev.user_id)
    pending = _confirmations.pop(user_id, None)
    if pending is None or time.monotonic() - pending[0] > _CONFIRM_TTL:
        await reply(bot, "哎呀，确认任务过期啦，请重新请求哦。")
        return
    success, failures = await execute_leave_candidates(pending[1])
    message = "清理完毕，小岸大扫除完成啦！"
    if failures:
        message += f"\n成功 {success} 个，失败 {len(failures)} 个："
        message += "\n" + "\n".join(failures[:10])
    await reply(bot, message)


@sv_admin.on_command(
    ("#添加不计费BOT", "#加入不计费BOT", "#添加收费忽略BOT", "#加入收费忽略BOT"),
    prefix=False,
    to_ai="""
把某个 Bot 加入不计费列表，自动清理会跳过该 Bot。仅主人可用。

Args:
    text: Bot 的 QQ 号，例如 "3889538044"。
""",
)
async def xiaoan_add_ignored_bot(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    bot_uin = "".join(ch for ch in ev.text if ch.isdigit())
    if not bot_uin or not (5 <= len(bot_uin) <= 12):
        await reply(bot, "请输入正确的 Bot QQ，例如：#添加不计费BOT 123456")
        return
    ignored = get_ignored_bots()
    if bot_uin not in ignored:
        ignored.append(bot_uin)
        save_config("ignored_bots", ignored)
    await reply(
        bot,
        f"已加入不计费 BOT 列表。\nBot：{bot_uin}\n该 Bot 不参与收费清理和付费授权校验。",
    )


@sv_admin.on_command(
    (
        "#删除不计费BOT",
        "#移除不计费BOT",
        "#取消不计费BOT",
        "#删除收费忽略BOT",
        "#移除收费忽略BOT",
        "#取消收费忽略BOT",
    ),
    prefix=False,
    to_ai="""
把某个 Bot 移出不计费列表。仅主人可用。

Args:
    text: Bot 的 QQ 号，例如 "3889538044"。
""",
)
async def xiaoan_remove_ignored_bot(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    bot_uin = "".join(ch for ch in ev.text if ch.isdigit())
    if not bot_uin or not (5 <= len(bot_uin) <= 12):
        await reply(bot, "请输入正确的 Bot QQ，例如：#删除不计费BOT 123456")
        return
    ignored = get_ignored_bots()
    before = len(ignored)
    ignored = [item for item in ignored if item != bot_uin]
    save_config("ignored_bots", ignored)
    if before == len(ignored):
        await reply(bot, f"Bot {bot_uin} 不在不计费列表中。")
    else:
        await reply(bot, f"已移除不计费 BOT：{bot_uin}")


@sv_admin.on_command(
    ("#不计费BOT列表", "#收费忽略BOT列表"),
    prefix=False,
    to_ai="""
查看不计费 Bot 列表。仅主人可用。

Args:
    text: 无需参数。
""",
)
async def xiaoan_list_ignored_bots(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    ignored = get_ignored_bots()
    if not ignored:
        await reply(bot, "当前没有配置不计费 BOT。")
        return
    lines = [
        f"不计费 BOT 列表（{len(ignored)} 个）",
        "说明：这些 Bot 不参与收费清理和进群付费校验。",
        "━━━━━━━━━━━━━━",
    ]
    lines.extend(f"{index}. {bot_uin}" for index, bot_uin in enumerate(ignored, start=1))
    await reply(bot, "\n".join(lines))


@sv_admin.on_command(
    ("#绑定付费群映射", "#添加付费群映射"),
    prefix=False,
    to_ai="""
把 QQBot 群 openid 绑定到某个付费主群。仅主人可用。

Args:
    text: 参数，格式为「OneBot数字群号 QQBot群ID [BOT账号]」，
        例如 "908346275 3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B"。
""",
)
async def xiaoan_bind_alias(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    parts = [part for part in ev.text.split() if part]
    canonical_input = parts[0] if parts else ""
    alias_input = parts[1] if len(parts) > 1 else ""
    bot_input = parts[2] if len(parts) > 2 else ""
    canonical_group_id = normalize_paid_group_id(canonical_input)

    if not canonical_group_id.isdigit() or not alias_input:
        await reply(
            bot,
            "格式：#绑定付费群映射 OneBot数字群号 QQBot群ID [BOT账号]\n"
            "例如（只认群 openid，任何官机都生效）："
            "#绑定付费群映射 908346275 3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B\n"
            "例如（指定机器人账号）："
            "#绑定付费群映射 908346275 3E5D8A1F... 3889538044\n"
            "也可以整段写「机器人账号:openid」，此时账号前缀仅作记录，末尾不填 BOT 账号。",
        )
        return

    embedded_bot = extract_bot_id_from_group_id(alias_input)
    explicit_bot = normalize_paid_bot_id(bot_input)
    if embedded_bot and explicit_bot and embedded_bot != explicit_bot:
        await reply(
            bot,
            f"QQBot群ID 中的 BOT {embedded_bot} 与命令末尾的 BOT {explicit_bot} 不一致。",
        )
        return

    alias = normalize_paid_alias(alias_input, embedded_bot or explicit_bot)
    if alias is None or not alias.group_id:
        await reply(bot, "群 ID 解析失败，请检查输入。")
        return

    groups = await _load()
    target = find_record(groups, canonical_group_id)
    if target is None:
        await reply(bot, f"付费账本中找不到数字群 {canonical_group_id}，请先新增领养。")
        return

    for record in groups:
        for existing in record.aliases:
            if not same_openid(existing, alias):
                continue
            if record.group == canonical_group_id:
                await reply(
                    bot,
                    "该映射已经存在。\n"
                    f"付费主群：{canonical_group_id}\n"
                    f"BOT：{display_bot_label(existing.bot)}\n"
                    f"QQBot群ID：{existing.group_id}",
                )
                return
            await reply(
                bot,
                "绑定失败：该 QQBot 群 ID 已绑定其他付费群。\n"
                f"当前付费主群：{record.group}\n"
                f"BOT：{display_bot_label(existing.bot)}\n"
                f"QQBot群ID：{existing.group_id}\n"
                "如需迁移，请先删除旧映射。",
            )
            return

    target.aliases.append(alias)
    await _save(groups)
    billing_ignored = bool(alias.bot) and alias.bot in get_ignored_bots()
    if alias.bot:
        tail = (
            f"提醒：BOT {alias.bot} 目前在不计费列表中，映射已生效，但移出不计费列表后才会按群拦截。"
            if billing_ignored
            else "该 QQBot 群现在与付费主群共享档位和到期时间。"
        )
    else:
        tail = "未指定机器人账号：任何官机只要在这个群里，都会按本付费主群的档位和到期时间放行。"
    await reply(
        bot,
        "付费群映射绑定成功。\n"
        f"付费主群：{canonical_group_id}\n"
        f"BOT：{display_bot_label(alias.bot)}\n"
        f"QQBot群ID：{alias.group_id}\n"
        f"到期时间：{target.expire_time}\n"
        f"{tail}",
    )


@sv_admin.on_command(
    ("#删除付费群映射", "#移除付费群映射"),
    prefix=False,
    to_ai="""
删除一条 QQBot 群 openid 到付费主群的映射。仅主人可用。

Args:
    text: 参数，格式为「QQBot群ID [BOT账号]」，例如
        "3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B"。
""",
)
async def xiaoan_remove_alias(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    parts = [part for part in ev.text.split() if part]
    group_input = parts[0] if parts else ""
    bot_input = parts[1] if len(parts) > 1 else ""
    if not group_input:
        await reply(
            bot,
            "格式：#删除付费群映射 QQBot群ID [BOT账号]\n"
            "只填群 openid 即可删除对应映射（会自动匹配带「机器人账号:」前缀的记录）。",
        )
        return

    requested_bot = normalize_paid_bot_id(bot_input) or extract_bot_id_from_group_id(group_input)
    requested = normalize_paid_alias(group_input, requested_bot)
    if requested is None or not requested.group_id:
        await reply(bot, "群 ID 解析失败，请检查输入。")
        return

    groups = await _load()
    matches: list[tuple[Subscription, PaidAlias]] = []
    for record in groups:
        for alias in record.aliases:
            if requested_bot and alias.bot and alias.bot != requested_bot:
                continue
            if not same_openid(alias, requested):
                continue
            matches.append((record, alias))

    if not matches:
        await reply(bot, "没有找到这条付费群映射。")
        return
    if len(matches) > 1 and not requested_bot:
        await reply(bot, "该群 ID 在多个 BOT 下存在，请在命令末尾加上 BOT 账号。")
        return

    record, alias = matches[0]
    record.aliases = [item for item in record.aliases if not same_openid(item, alias)]
    await _save(groups)

    lines = [
        f"该群 ID 匹配到 {len(matches)} 条映射，已删除第一条。" if len(matches) > 1 else "",
        "付费群映射已删除。",
        f"付费主群：{record.group}",
        f"BOT：{display_bot_label(alias.bot)}",
        f"QQBot群ID：{alias.group_id}",
    ]
    await reply(bot, "\n".join(line for line in lines if line))


@sv_admin.on_command(
    ("#查看付费群映射", "#付费群映射列表"),
    prefix=False,
    to_ai="""
查看付费群映射；不带参数列出全部，带参数查询单个群。仅主人可用。

Args:
    text: 留空列出全部；或填「QQBot群ID/数字群号 [BOT账号]」查询。
""",
)
async def xiaoan_show_alias(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    parts = [part for part in ev.text.split() if part]
    group_input = parts[0] if parts else ""
    bot_input = parts[1] if len(parts) > 1 else ""
    groups = await _load()

    if not group_input:
        mapped = [(record, record.aliases) for record in groups if record.aliases]
        if not mapped:
            await reply(bot, "当前没有付费群 ID 映射。")
            return
        total = sum(len(aliases) for _, aliases in mapped)
        lines = [f"付费群映射：{len(mapped)} 个主群 / {total} 条映射", "━━━━━━━━"]
        for record, aliases in mapped[:50]:
            lines.append(f"{record.group} · {record.expire_time} · {len(aliases)} 条")
            for alias in aliases:
                lines.append(f"  BOT {display_bot_label(alias.bot)}：{alias.group_id}")
        if len(mapped) > 50:
            lines.append(f"还有 {len(mapped) - 50} 个主群未展开，请按数字群号查询。")
        await reply(bot, "\n".join(lines))
        return

    canonical = find_record(groups, group_input)
    requested_bot = normalize_paid_bot_id(bot_input) or extract_bot_id_from_group_id(group_input)
    query_alias = normalize_paid_alias(group_input, "")
    if query_alias is None:
        await reply(bot, "群 ID 解析失败，请检查输入。")
        return
    if canonical is not None:
        resolved_group = canonical
        canonical_group_id = canonical.group
    else:
        resolved = resolve_paid_group_record(groups, group_input, requested_bot)
        if resolved is None and not requested_bot:
            candidates = [
                record for record in groups if any(same_openid(alias, query_alias) for alias in record.aliases)
            ]
            unique: list[Subscription] = []
            for record in candidates:
                if all(record is not item for item in unique):
                    unique.append(record)
            if len(unique) > 1:
                await reply(bot, "该群 ID 对应多个 BOT，请在命令末尾加上 BOT 账号。")
                return
            if len(unique) == 1:
                resolved_group = unique[0]
                canonical_group_id = unique[0].group
            else:
                await reply(bot, "未找到对应的付费主群或 QQBot 群映射。")
                return
        elif resolved is None:
            await reply(bot, "未找到对应的付费主群或 QQBot 群映射。")
            return
        else:
            resolved_group = resolved.record
            canonical_group_id = resolved.canonical_group_id

    aliases = resolved_group.aliases
    lines = [
        f"付费主群：{canonical_group_id}",
        f"档位：{resolved_group.tier}",
        f"到期时间：{resolved_group.expire_time}",
        f"QQBot 映射：{len(aliases)} 条",
    ]
    lines.extend(
        f"{index}. BOT {display_bot_label(alias.bot)}\n   {alias.group_id}"
        for index, alias in enumerate(aliases, start=1)
    )
    await reply(bot, "\n".join(lines))


@sv_admin.on_command(
    ("#触发临期提醒", "#测试临期提醒"),
    prefix=False,
)
async def xiaoan_trigger_reminder(bot: Bot, ev: Event) -> None:
    await prepare(ev)
    await reply(bot, "小岸开始执行全网临期提醒扫描...\n(注意：小岸现在会真实地给快过期的群发消息哦)")
    sent, skipped = await send_expiring_reminders()
    await reply(bot, f"所有群的临期提醒发完啦！发送 {sent} 个，跳过 {skipped} 个。")
