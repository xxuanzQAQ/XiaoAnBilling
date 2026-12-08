"""XiaoAnBilling 知识库文本。"""

from __future__ import annotations

from gsuid_core.ai_core.models import KnowledgePoint

PLUGIN = "XiaoAnBilling"


def knowledge_points() -> list[KnowledgePoint]:
    return [
        KnowledgePoint(
            id="xiaoan_billing_overview",
            plugin=PLUGIN,
            title="小岸付费管理：是什么、档位与权限",
            entity="小岸付费管理",
            tags=["小岸", "付费管理", "领养", "群授权", "续费", "入群审批", "XiaoAnBilling"],
            content=(
                "小岸付费管理（XiaoAnBilling）用于管理 QQ 群的小岸机器人领养授权。\n"
                "档位：普通版、高级版（单价以付费网站管理面板的「定价」页为准，默认 15 / 20 元，"
                "改价后插件同步生效）；只有高级版包含 AI 服务。\n"
                "每个群有一条授权记录：群号(group)、档位(tier)、领养人(owner_qq)、"
                "登记时间(add_time)、到期时间(expire_time)、备注/别名。\n"
                "账本与付费网站、Yunzai 版机器人共用同一份 SQLite"
                "（xiaoan_payments.sqlite 的 subscriptions / group_aliases 表）。\n"
                "机器人被邀请进群时，插件按该群授权有效期自动同意/拒绝（配置 auto_accept_invites）。\n"
                "权限：新增/续费/修改/删除/批量调整/清理/映射/BOT 配置仅主人（pm=0）可用；"
                "ww小岸状态、ww领养小岸、ww续费 所有群友可用。\n"
                "查询授权优先用 check_paid_group_authorization 工具，不要直接读数据库文件。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_commands",
            plugin=PLUGIN,
            title="小岸付费管理：主人命令与参数",
            entity="小岸付费管理",
            tags=["小岸", "命令", "领养", "续费", "清理", "映射"],
            content=(
                "主人命令（# 为字面前缀，与原插件一致）：\n"
                "#新增领养 群号-天数-档位-QQ，例：#新增领养 908346275-30-高级版-123456\n"
                "#续费领养 群号-天数-[新档位]，例：#续费领养 908346275-30-高级版\n"
                "#修改领养 群号-[天数]-[档位]-[QQ]\n"
                "#删除领养 群号（只删账本，不退群）\n"
                "#所有领养信息 [过期|all]（图片卡片；默认有效群）\n"
                "#查找领养 关键词（群号/openid 模糊匹配）\n"
                "#全体补偿 天数 / #全体扣除 天数 / #全体调整 带符号天数\n"
                "#清理过期领养（从账本删除过期记录，不退群）\n"
                "#预览清理群聊 → #清理无效群聊 → 60 秒内 #确认清理\n"
                "#机器人群列表（实时拉取所有在线 Bot 账号实际加入的群）\n"
                "#添加不计费BOT QQ / #删除不计费BOT QQ / #不计费BOT列表\n"
                "#绑定付费群映射 数字群号 openid [BOT账号]\n"
                "#删除付费群映射 openid [BOT账号] / #查看付费群映射 [群号|openid]\n"
                "#触发临期提醒（真实给 0-3 天的群发消息）\n"
                "群友命令：ww小岸状态、ww领养小岸、ww续费。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_renewal",
            plugin=PLUGIN,
            title="小岸付费管理：续费与换档规则",
            entity="小岸付费管理",
            tags=["小岸", "续费", "换档", "到期", "档位"],
            content=(
                "续费规则：\n"
                "1. 同档位续费：从 max(原到期日, 今天) 往后加天数；已过期则从今天重新算。\n"
                "2. 换档续费：档位直接改成新档位，已有剩余天数**原样保留、不按价格折算**，"
                "新购天数照常顺延；收费按当前定价结算。\n"
                "3. 原授权已过期时，从今天开始加新购天数。\n"
                "4. 修改命令只改档位（#修改领养 群号-档位）时只换档，天数不变。\n"
                "5. 到期日按自然日计算；剩余天数 = 到期日 - 今天。0 天表示今天到期，"
                "负数表示已逾期。\n"
                "6. 批量补偿/扣除/调整只影响到期日合法的记录，不改档位。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_alias",
            plugin=PLUGIN,
            title="小岸付费管理：数字群号与 QQBot 群 openid 映射",
            entity="付费群映射",
            tags=["小岸", "QQBot", "openid", "群映射", "别名"],
            content=(
                "一条付费授权以 OneBot 数字群号为主键（canonical group）。QQBot/官方机器人在"
                "不同 BOT 下看到的群 ID 可能是 openid 或「BOT账号:openid」。\n"
                "用 #绑定付费群映射 数字群号 openid [BOT账号] 建立映射后，"
                "该 openid 群与主群共享档位和到期时间。\n"
                "不带 BOT 账号的裸 openid 对任意官机生效；带「账号:」前缀或末尾 BOT 账号时只对该 BOT 生效。\n"
                "一个 openid 只能绑定一个主群；需要迁移先删除旧映射。\n"
                "查询时优先传数字主群号；只知道 openid 时也可作为 group_id 传给查询工具，"
                "必要时再传 bot_id 消歧。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_schedule",
            plugin=PLUGIN,
            title="小岸付费管理：自动清理、临期提醒与入群审批",
            entity="小岸付费管理",
            tags=["小岸", "自动清理", "退群", "临期提醒", "定时任务", "入群审批", "群名"],
            content=(
                "定时任务（时区 Asia/Shanghai，可在插件配置改时间/开关）：\n"
                "1. 每天 02:00 自动清理：先通过适配器 get_group_list 拉取每个在线 Bot 账号当前所在"
                "全部群（group_directory.json，多账号分别拉取/合并），再对「无付费授权」或「授权已过期」的群先发告别语，"
                "调用平台 group_leave 退群；auto_leave_exempt=True 的群保留；不计费 BOT 下的群跳过。\n"
                "2. 每天 12:00 临期提醒：给剩余 0-3 天的群发续费提醒（0 天用紧急文案）；"
                "auto_leave_exempt 只影响退群，不影响提醒。\n"
                "3. 机器人被邀请进群（sub_type=invite）：适配器上报 meta-group_join_request，"
                "插件 on_meta 按群授权有效期自动同意；无授权/已过期自动拒绝；不计费 BOT 直接同意。"
                "可在配置 auto_accept_invites 关闭自动审批。\n"
                "4. 群名：get_group_list/get_group_info 平台动作返回 group_name，状态卡优先使用实时群名，"
                "取不到时回退群号。群目录按「连接 + Bot 账号」分别缓存，"
                "一个账号拉取失败不会清空其他账号。\n"
                "清理是危险操作：用户命令需要 #预览清理群聊 → #清理无效群聊 → #确认清理 两步确认；"
                "AI 不要主动执行退群，除非主人明确要求并已确认名单。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_ai_tools",
            plugin=PLUGIN,
            title="小岸付费管理：AI 工具清单与调用建议",
            entity="小岸付费管理",
            tags=["小岸", "AI工具", "to_ai", "tool", "调用"],
            content=(
                "可用工具（均要求主人权限，除群状态/指引外）：\n"
                "- check_paid_group_authorization(group_id, bot_id?)：纯文本查询授权，优先使用。\n"
                "- list_expiring_paid_groups(days=3)：列出 N 天内到期/已过期群。\n"
                "- list_bot_joined_groups(keyword?, limit?)：实时拉取机器人所有在线账号"
                "当前实际加入的 QQ 群总数和列表（问「加了多少个群」时用这个）。\n"
                "- xiaoan_add_group(text='群号-天数-档位-QQ')\n"
                "- xiaoan_renew_group(text='群号-天数-新档位')\n"
                "- xiaoan_update_group(text='群号-天数-档位-QQ')\n"
                "- xiaoan_delete_group(text='群号')\n"
                "- xiaoan_list_groups(text=''|'过期')\n"
                "- xiaoan_search_group(text='关键词')\n"
                "- xiaoan_adjust_compensate/adjust_deduct/adjust_set(text='天数')\n"
                "- xiaoan_clean_expired(text='')\n"
                "- xiaoan_dry_run_cleanup(text='')：只预览清理名单。\n"
                "- xiaoan_bind_alias(text='数字群号 openid [BOT账号]')\n"
                "- xiaoan_remove_alias(text='openid [BOT账号]')\n"
                "- xiaoan_show_alias(text=''|'群号|openid')\n"
                "- xiaoan_add_ignored_bot/xiaoan_remove_ignored_bot(text='BotQQ')\n"
                "- xiaoan_list_ignored_bots(text='')\n"
                "- xiaoan_group_status(text='')：当前群图片状态卡片。\n"
                "- xiaoan_inquiry(text='')：领养/续费指引。\n"
                "调用前先确认用户给的群号和天数；删除、批量调整、清理类操作要先复述影响范围。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_bot_groups",
            plugin=PLUGIN,
            title="小岸付费管理：机器人当前所在群（实时群列表）",
            entity="机器人当前所在群",
            tags=[
                "群列表",
                "机器人群聊数量",
                "加了多少个群",
                "群总数",
                "get_group_list",
                "机器人在哪些群",
            ],
            content=(
                "问「机器人现在加了多少个群」「列出机器人加入的群」「能获取到多少个群聊」时，"
                "必须调用 list_bot_joined_groups 工具（主人命令是 #机器人群列表）。\n"
                "它实时向所有在线 Bot 账号调用适配器平台动作 get_group_list"
                "（OneBot/NapCat 的群列表接口），按群号去重汇总，并给出每个账号的群数。\n"
                "一个重要前提：一条连接下可能挂着多个 QQ 账号（bot_self_id）。"
                "插件会优先要求适配器返回全部账号的聚合结果，旧适配器则逐个已知账号查询，"
                "不同账号的缓存互不覆盖；只有单个账号能查询时，报告里的账号数会写明。\n"
                "不要拿这些数字冒充机器人加群数：\n"
                "- xiaoan_list_groups / #所有领养信息 是账本里的领养记录数（含过期、已退群）；\n"
                "- xiaoan_dry_run_cleanup 只统计有 Bot 上下文的计费实例；\n"
                "- CoreGroup / 群目录缓存是历史消息或缓存，不等于实时群列表。\n"
                "实时拉取失败时工具会明确写出失败账号和「缓存」字样；"
                "此时只能回答缓存数，并说明不是实时结果，不能编造一个准确数字。"
            ),
        ),
        KnowledgePoint(
            id="xiaoan_billing_data",
            plugin=PLUGIN,
            title="小岸付费管理：数据源与配置",
            entity="XiaoAnBilling",
            tags=["XiaoAnBilling", "配置", "SQLite", "数据源"],
            content=(
                "数据源解析顺序：环境变量 XIAOAN_BILLING_DATA_DIR → 插件配置 data_dir → "
                "环境变量 XIAOAN_SERVER_DIR/配置 server_dir → 网站 .env 的 DATA_DIR → "
                "{server_dir}/data → 插件 data/XiaoAnBilling。\n"
                "默认网站目录：/root/xiaoan-server；数据库：data/xiaoan_payments.sqlite；"
                "档位定价：data/xiaoan_pricing.json（与网站管理面板「定价」页共用，插件按 mtime 自动重读）。\n"
                "写入使用 BEGIN IMMEDIATE + WAL + busy_timeout，并同步旧 JSON 快照"
                " group_manager_data_by_group.json；不要手工并发写库。\n"
                "插件配置项：server_dir、data_dir、ignored_bots、auto_accept_invites、render_engine、"
                "render_service_url/token、auto_cleanup/cleanup_hour、"
                "expiring_reminder/reminder_hour、bot_display_name。\n"
                "适配器 ws-plugin 的 request-config.yaml 需 groupInvite: true，邀请事件才会进 Core。\n"
                "渲染：auto 先调 Karin puppeteer 服务再回退内置 Playwright；都失败则发文字。"
            ),
        ),
    ]


def aliases() -> list[tuple[str, list[str]]]:
    return [
        ("小岸付费管理", ["小岸管家", "付费管理系统", "小岸付费", "领养小岸", "续费小岸"]),
        ("付费群映射", ["QQBot群映射", "openid映射", "群ID映射"]),
    ]
