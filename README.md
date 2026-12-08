# XiaoAnBilling · 小岸付费管理

将 Yunzai 版「小岸全能管家 / 付费管理系统」迁移到 GsCore 的插件。功能、文案、
状态卡片/查询卡片/列表卡片 HTML+CSS 均按原插件复刻，并接入 GsCore 的 AI 工具、
知识库与 Skill。

## 功能

- 领养记录增删改查：新增、续费（换档不折算已有天数）、修改、删除、搜索、列表卡片
- 状态卡片：档位、到期日、剩余/逾期天数、服务进度、Bot/服务器 CPU、内存、运行时长
- QQBot 群 openid ↔ 数字主群映射（`group_aliases`）
- 不计费 BOT 列表：自动清理与临期提醒跳过
- `auto_leave_exempt`：网站标记豁免的群不自动退群
- 每天 02:00 自动退群清理（先拉取 Bot 全量群列表，再告别并 `group_leave`）
- `#机器人群列表` / AI 工具 `list_bot_joined_groups`：实时 `get_group_list`
  汇总所有在线 Bot 账号实际加入的群（按群号去重，非账本记录数）
- 每天 12:00 临期提醒（剩余 0–3 天）
- 机器人被邀请进群时按授权有效期自动同意/拒绝
- 群名优先取实时 `get_group_info`，状态卡不再回退成群号
- 批量补偿 / 扣除 / 调整
- `#清理无效群聊` → 60 秒内 `#确认清理` 两步确认
- AI：`to_ai` 自动注册命令工具 + 两个只读查询工具 + 知识库 + `xiaoan-billing` Skill

## 安装与启用

插件目录：`gsuid_core/plugins/XiaoAnBilling/`。重启 GsCore 或在 Web 控制台重载插件。

首次加载后：

1. 打开 Web 控制台 → 插件配置 → `XiaoAnBilling`。
2. 确认「付费网站目录」指向包含 `data/xiaoan_payments.sqlite` 的 xiaoan-server，
   默认 `/sd/root_data/xiaoan-server`。
3. 渲染默认 `auto`：先调 Karin puppeteer 服务，再回退内置 Playwright。
   若外置服务地址/Token 不同，改 `render_service_url` / `render_service_token`。
4. `auto_accept_invites` 默认开启：机器人被邀请进群时按授权有效期自动同意/拒绝。
5. 适配器 `ws-plugin` 的 `request-config.yaml` 需要 `groupInvite: true`，
   否则邀请事件不会上报给 Core。

## 数据源

优先级：

1. 环境变量 `XIAOAN_BILLING_DATA_DIR`
2. 配置项 `data_dir`
3. 环境变量 `XIAOAN_SERVER_DIR` / 配置项 `server_dir`
4. 网站 `.env` 的 `DATA_DIR`
5. `{server_dir}/data`
6. 插件数据目录 `data/XiaoAnBilling`

读取 `subscriptions` + `group_aliases`；写入使用 `BEGIN IMMEDIATE`、WAL、
`busy_timeout=15000`，并同步旧 JSON 快照 `group_manager_data_by_group.json`。
与网站、Yunzai 机器人共用同一份权威账本。

## 命令

命令前缀 `#` 与原插件一致，必须保留。

| 命令 | 说明 |
| --- | --- |
| `#新增领养 群号-天数-档位-QQ` | 新增授权 |
| `#续费领养 群号-天数-[新档位]` | 续费/换档 |
| `#修改领养 群号-[天数]-[档位]-[QQ]` | 修改 |
| `#删除领养 群号` | 删除账本记录（不退群） |
| `#所有领养信息 [过期\|all]` | 列表卡片 |
| `#查找领养 关键词` | 模糊查找 |
| `#全体补偿/扣除/调整 天数` | 批量调整 |
| `#清理过期领养` | 删除过期记录 |
| `#预览清理群聊` | 只预览退群名单 |
| `#机器人群列表` | 实时拉取所有在线 Bot 账号实际加入的群 |
| `#清理无效群聊` → `#确认清理` | 两步确认退群 |
| `#添加/删除不计费BOT QQ` | 维护忽略列表 |
| `#不计费BOT列表` | 查看忽略列表 |
| `#绑定/删除/查看付费群映射` | openid 映射 |
| `#触发临期提醒` | 立即发送提醒 |
| `ww小岸状态` | 当前群状态卡片（所有人） |
| `ww领养小岸` / `ww续费` | 领养指引（所有人） |
| `#小岸帮助` | 帮助 |

主人命令 `pm=0`；查询/指引 `pm=6`。

## AI

- 除 `#触发临期提醒` 这类会真实群发的操作外，主人命令都带 `to_ai`，
  在 AI 中可直接调用，工具名即函数名（`xiaoan_add_group`、`xiaoan_renew_group` 等）。
- 额外只读工具：
  - `check_paid_group_authorization(group_id, bot_id="")`
  - `list_expiring_paid_groups(days=3)`
  - `list_bot_joined_groups(keyword="", limit=50)`：实时群列表，回答「机器人加了多少个群」
- 知识库：8 篇知识点（概览、命令、续费规则、映射、定时任务、工具清单、实时群列表、数据源）。
- Skill：`XiaoAnBilling/skills/xiaoan-billing/SKILL.md`，随插件注册。
- 权限：AI 调用同样走 SV 的 `pm=0` / `pm=6` 校验。

示例：

> 查一下群 908346275 的小岸授权  
> 给群 908346275 续费 30 天高级版  
> 列出 3 天内到期的领养群

## 定时任务

- `XiaoAnBilling_AutoClean`：每天 `cleanup_hour`（默认 2 点）
- `XiaoAnBilling_ExpiringReminder`：每天 `reminder_hour`（默认 12 点）

可在配置中分别关闭。修改时间后重载插件生效。

## 与原插件的差异 / 适配要求

1. **全量群列表**：清理、临期提醒和 `#机器人群列表` 会调用适配器平台动作
   `get_group_list`，拉取每个在线 Bot 账号当前加入的全部群，并缓存到
   `data/XiaoAnBilling/group_directory.json`。适配器（`ws-plugin`）需要实现
   `get_group_list` / `get_group_info` 平台动作。
   - 一条连接挂多个 QQ 账号（如 `uin: all`）时：新版适配器在 `bot_self_id`
     为空时返回全部账号（回执带 `bots` 字段）；旧适配器则回退到逐个已知账号查询。
   - 目录按「连接 + 账号」分别合并，一个账号拉取失败不会清空其他账号的缓存。
   - 旧适配器（没有 `get_group_list`）会退回事件里见过的群，此时 AI 工具会
     明确标注「缓存 / 不是实时结果」。
   - 更新 `ws-plugin` 后需重启 Yunzai（`#重启`）才会加载聚合逻辑；重启后
     在群里发 `#机器人群列表` 核对总数。
2. **入群邀请自动审批**：适配器把 `request.group.invite` 也上报为
   `meta-group_join_request`（`sub_type=invite`），插件通过 `on_meta` 接管：
   群在授权有效期内自动同意，无授权/已过期自动拒绝，不计费 BOT 直接同意。
   配置项 `auto_accept_invites` 可关闭。
3. **群名**：状态卡优先调用 `get_group_info` 获取实时群名，失败再用群目录缓存，
   最后回退群号。
4. **合并转发指引**：`ww领养小岸` 以单条文字发送，内容与原插件一致；不保证
   所有适配器都支持 forward 节点。
5. **字体**：原 CSS 的 `fonts.loli.net` 不可达，已内嵌 Oswald / JetBrains Mono
   woff2；中文回退系统 `Noto Sans CJK SC`。

## 验证

```bash
cd gsuid_core/plugins/XiaoAnBilling
python -m ruff check .
python -m ruff format --check .
```

单元测试覆盖档位归一化、JavaScript 舍入与续费/换档（不再折算）逻辑：

```bash
python -m unittest discover -s tests -v
```

渲染冒烟：

```bash
python tests/render_smoke.py   # 生成 /tmp/xiaoan_*.png
```

## 安全

- 写库前请备份 `xiaoan_payments.sqlite`（含 `-wal`/`-shm`）。
- 退群不可恢复；先 `#预览清理群聊`，确认后再 `#清理无效群聊` → `#确认清理`。
- 群目录现在覆盖所有在线 Bot 账号，自动清理也会看到全部群；首次升级后建议先
  `#预览清理群聊` 核对名单，再决定是否保留 `auto_cleanup`。
- 自动清理默认开启；如担心误退，先在配置中关闭 `auto_cleanup`。
