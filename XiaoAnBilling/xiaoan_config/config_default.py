"""插件配置默认值。"""

from gsuid_core.utils.plugins_config.models import (
    GsDivider,
    GsIntConfig,
    GsStrConfig,
    GsBoolConfig,
    GsListStrConfig,
)

CONFIG_DEFAULT = {
    "data_source": GsDivider("数据源", "", data="数据源"),
    "server_dir": GsStrConfig(
        "付费网站目录",
        "包含 data/xiaoan_payments.sqlite 的 xiaoan-server 目录；留空则只读插件本地账本",
        "/sd/root_data/xiaoan-server",
    ),
    "data_dir": GsStrConfig(
        "数据目录覆盖",
        "直接指定存放 xiaoan_payments.sqlite 的目录，优先级高于付费网站目录",
        "",
    ),
    "ignored_bots": GsListStrConfig(
        "不计费 BOT",
        "自动清理/入群审批时跳过这些 Bot 账号（每行一个 QQ 号）",
        [],
    ),
    "invite": GsDivider("入群审批", "", data="入群审批"),
    "auto_accept_invites": GsBoolConfig(
        "自动审批入群邀请",
        "机器人被邀请进群时：群在有效授权期内自动同意；无授权/已过期自动拒绝",
        True,
    ),
    "render": GsDivider("渲染", "", data="渲染"),
    "render_engine": GsStrConfig(
        "渲染引擎",
        "auto=先 Karin 渲染服务后内置 Playwright；playwright=只用内置；service=只用外置；text=不渲染",
        "auto",
        options=["auto", "playwright", "service", "text"],
    ),
    "render_service_url": GsStrConfig(
        "Karin 渲染服务地址",
        "兼容 Yunzai/Karin 的 puppeteer 渲染接口",
        "http://127.0.0.1:7005/puppeteer",
    ),
    "render_service_token": GsStrConfig(
        "Karin 渲染服务 Token",
        "对应 authorization 请求头；无鉴权时留空",
        "123456",
    ),
    "schedule": GsDivider("定时任务", "", data="定时任务"),
    "auto_cleanup": GsBoolConfig(
        "每日自动清理",
        "每天在指定时间让到期/无授权群聊退群（先拉取 Bot 当前所在全部群）",
        True,
    ),
    "cleanup_hour": GsIntConfig(
        "自动清理时间",
        "24 小时制整点",
        2,
        max_value=23,
        options=[0, 1, 2, 3, 4, 5, 6, 23],
    ),
    "expiring_reminder": GsBoolConfig(
        "每日临期提醒",
        "每天在指定时间向剩余 0-3 天的群发送续费提醒",
        True,
    ),
    "reminder_hour": GsIntConfig(
        "临期提醒时间",
        "24 小时制整点",
        12,
        max_value=23,
        options=[8, 9, 10, 11, 12, 13, 14, 18, 20],
    ),
    "display": GsDivider("展示", "", data="展示"),
    "bot_display_name": GsStrConfig(
        "Bot 昵称",
        "状态卡片 SERVER 区域显示的 Bot 昵称",
        "小岸",
    ),
}
