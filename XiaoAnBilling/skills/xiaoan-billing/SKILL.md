---
name: xiaoan-billing
description: 管理和查询小岸付费群领养授权（XiaoAnBilling）。当用户询问群授权/到期/续费/新增/删除领养、批量补偿扣除、付费群 openid 映射、不计费 BOT、自动清理、临期提醒，或询问机器人当前加了多少个群/群列表时使用。
---

# 小岸付费管理（XiaoAnBilling）

## 何时使用

用户提到「小岸」「领养」「付费群」「群授权」「到期/续费」「付费群映射」「不计费 BOT」「自动清理」「临期提醒」时。
用户问「机器人现在加了多少个群」「机器人都在哪些群」「能获取到多少个群聊」时。**注意：这是实时的
机器人加群数，不是账本里的领养记录数，必须用 `list_bot_joined_groups`。**

## 先查后改

1. 先调用 `check_paid_group_authorization(group_id, bot_id?)` 查当前记录。
2. 不确定主群号时，调用 `xiaoan_search_group(text=关键词)`；它支持数字群号和 openid 模糊匹配。
3. 修改前向用户复述：群号、当前档位、到期日、将要执行的动作。
4. 删除、批量调整、退群清理属于破坏性操作；必须得到主人明确确认。

## 常用流程

### 新增领养

调用 `xiaoan_add_group(text="群号-天数-档位-QQ")`，例如：

```
xiaoan_add_group(text="908346275-30-高级版-123456789")
```

档位只接受 `普通版`/`高级版`（或 normal/p/15、advanced/vip/a/20）。成功后回报群号、档位、到期时间。

### 续费/换档

调用 `xiaoan_renew_group(text="群号-天数-新档位")`：

```
xiaoan_renew_group(text="908346275-30-高级版")
```

规则：同档位从 max(到期日, 今天) 顺延；换档只改档位，已有剩余天数原样保留（不按价格折算），
新购天数照常顺延，收费按当前定价结算。

### 查询/列表

- 单群：`check_paid_group_authorization(group_id="908346275")`
- 近期到期：`list_expiring_paid_groups(days=3)`
- 图片列表：`xiaoan_list_groups(text="")`；`text="过期"` 看过期群。
- 当前群状态：`xiaoan_group_status(text="")`。
- **机器人实际加群数/群列表**：`list_bot_joined_groups(keyword="", limit=50)`。
  它实时调用 `get_group_list`，汇总所有在线 Bot 账号并按群号去重；`limit=0` 只看统计。

  ⚠️ `xiaoan_list_groups` 返回的是**账本里的领养记录数**（含已过期、已退群），
  `xiaoan_dry_run_cleanup` 只统计有 Bot 上下文的计费实例，二者都不是机器人加群数。
  用户问「加了多少个群」时不要用它们回答。

### 修改/删除

```
xiaoan_update_group(text="908346275-30-高级版-123456789")
xiaoan_delete_group(text="908346275")   # 只删账本，不退群
```

### 批量调整

```
xiaoan_adjust_compensate(text="3")
xiaoan_adjust_deduct(text="3")
xiaoan_adjust_set(text="-3")
```

只影响到期日合法的记录，不改档位。执行前说明影响群数量。

### 付费群 openid 映射

QQBot 官方机器人的群 ID 常是 openid。绑定后与数字主群共享授权：

```
xiaoan_bind_alias(text="908346275 3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B")
xiaoan_show_alias(text="3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B")
xiaoan_remove_alias(text="3E5D8A1F7B2C9E4D6A1B3C5D7E9F2A1B")
```

裸 openid 对任意官机生效；`BOT账号:openid` 前缀或末尾 BOT 账号只对该 BOT 生效。
一个 openid 只能绑定一个主群；迁移要先删旧映射。

### 不计费 BOT

```
xiaoan_add_ignored_bot(text="3889538044")
xiaoan_remove_ignored_bot(text="3889538044")
xiaoan_list_ignored_bots(text="")
```

不计费 BOT 下的群会被自动清理/临期提醒跳过。

### 清理（危险）

1. `xiaoan_dry_run_cleanup(text="")` 只预览名单。
2. 让主人确认名单。
3. 用户命令走 `#清理无效群聊` → 60 秒内 `#确认清理`；AI 工具不提供直接退群。

自动清理每天 02:00，临期提醒每天 12:00（可在插件配置改时间/关闭）。
清理前会通过 `get_group_list` 拉取每个在线 Bot **账号**当前所在全部群，并缓存到
`group_directory.json`；一条连接挂多个账号时会分别拉取/合并，不再只统计一个账号。
升级后自动清理能看到的群会变多，首次请先用 `xiaoan_dry_run_cleanup` 预览名单。

### 入群邀请自动审批

机器人被邀请进群时，适配器上报 `meta-group_join_request`（`sub_type=invite`），插件自动判断：

- 群在有效授权期内 → 自动同意；
- 无授权 / 已过期 → 自动拒绝并带原因；
- 该 Bot 在「不计费 BOT」列表 → 直接同意。

可在插件配置 `auto_accept_invites` 关闭。群名优先用 `get_group_list` /
`get_group_info`，拿不到才回退群号。

## 权限与数据

- 除 `ww小岸状态`/`ww领养小岸` 外，所有工具与命令仅主人（pm=0）。
- 账本是网站共享的 SQLite（subscriptions + group_aliases），不要直接改库文件。
- 返回 `❌ 权限不足` 时不要绕过；请主人操作。
- 图片卡片渲染失败时插件会发文字；不要把渲染失败当成操作失败。

## 回答风格

用中文、简短列点。操作成功回报「群号 / 档位 / 到期时间 / 剩余天数」；失败原样转述插件错误，
不要猜测原因或重复调用破坏性工具。
