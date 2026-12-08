"""XiaoAnBilling 插件入口。"""

# ruff: noqa: E402, F401, I001

from gsuid_core.sv import Plugins

Plugins(
    name="XiaoAnBilling",
    force_prefix=[],
    disable_force_prefix=True,
    allow_empty_prefix=True,
    alias=["小岸付费管理", "付费管理系统", "小岸管家"],
)

# 导入顺序即注册顺序：AI 知识/工具 → 命令 → 定时任务。
from . import xiaoan_ai  # noqa: E402,F401
from . import xiaoan_invite  # noqa: E402,F401
from . import xiaoan_commands  # noqa: E402,F401
from . import xiaoan_reminder  # noqa: E402,F401
