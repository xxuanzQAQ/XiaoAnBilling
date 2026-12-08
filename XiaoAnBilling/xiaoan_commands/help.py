"""插件帮助命令。"""

from __future__ import annotations

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .common import reply
from ..xiaoan_store import describe_current_source
from ..xiaoan_config import get_data_dir, get_server_dir

sv_help = SV("小岸付费帮助", pm=6, priority=5, area="ALL")

HELP_TEXT = """小岸付费管理（XiaoAnBilling）
━━━━━━━━━━━━━━
【群友】
ww小岸状态 —— 查看本群授权卡片
ww领养小岸 / ww续费 —— 领养/续费指引

【主人】
#新增领养 群号-天数-档位-QQ
#续费领养 群号-天数-[新档位]
#修改领养 群号-[天数]-[档位]-[QQ]
#删除领养 群号
#所有领养信息 [过期|all]
#查找领养 关键词
#全体补偿 天数 / #全体扣除 天数 / #全体调整 天数
#清理过期领养
#预览清理群聊 → #清理无效群聊 → #确认清理（60 秒内）
#机器人群列表 —— 实时拉取机器人实际加入的全部群
#添加/删除不计费BOT QQ
#绑定/删除/查看付费群映射
#触发临期提醒
#小岸帮助

【AI】主人可以直接说：
「查一下群 908346275 的小岸授权」
「给群 908346275 续费 30 天高级版」
「列出 3 天内到期的领养群」
「机器人现在加了多少个群」
AI 工具与主人命令共用同一套账本和权限。
━━━━━━━━━━━━━━
数据源：{source}
配置：Web 控制台 → 插件配置 → XiaoAnBilling
提示：自动清理会先拉取所有在线 Bot 账号当前所在全部群；被邀请进群时自动按授权有效期审批。
"""


@sv_help.on_fullmatch(
    ("#小岸帮助", "小岸帮助", "ww小岸帮助"),
    prefix=False,
)
async def xiaoan_help(bot: Bot, ev: Event) -> None:
    source = describe_current_source(get_server_dir(), get_data_dir())
    await reply(bot, HELP_TEXT.format(source=source))
