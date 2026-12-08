"""配置读取入口；每次调用都读最新值，热更新配置立即生效。"""

from __future__ import annotations

from gsuid_core.utils.plugins_config.models import (
    GsIntConfig,
    GsStrConfig,
    GsBoolConfig,
    GsListStrConfig,
)
from gsuid_core.utils.plugins_config.gs_config import StringConfig

from ..xiaoan_group import normalize_bot_uin
from ..xiaoan_paths import CONFIG_PATH
from .config_default import CONFIG_DEFAULT

CONFIG = StringConfig("XiaoAnBilling", CONFIG_PATH, CONFIG_DEFAULT)

_RENDER_ENGINES = {"auto", "playwright", "service", "text"}


def get_str(key: str, default: str = "") -> str:
    item = CONFIG.get_config(key)
    return item.data if isinstance(item, GsStrConfig) else default


def get_bool(key: str, default: bool = False) -> bool:
    item = CONFIG.get_config(key)
    return item.data if isinstance(item, GsBoolConfig) else default


def get_int(key: str, default: int = 0) -> int:
    item = CONFIG.get_config(key)
    return item.data if isinstance(item, GsIntConfig) else default


def get_server_dir() -> str:
    return get_str("server_dir", "").strip()


def get_data_dir() -> str:
    return get_str("data_dir", "").strip()


def get_ignored_bots() -> list[str]:
    item = CONFIG.get_config("ignored_bots")
    if not isinstance(item, GsListStrConfig):
        return []
    return [uin for value in item.data if (uin := normalize_bot_uin(value))]


def get_render_engine() -> str:
    engine = get_str("render_engine", "auto").strip().lower()
    return engine if engine in _RENDER_ENGINES else "auto"


def get_render_service_url() -> str:
    return get_str("render_service_url", "").strip()


def get_render_service_token() -> str:
    return get_str("render_service_token", "").strip()


def get_bot_display_name() -> str:
    return get_str("bot_display_name", "小岸").strip() or "小岸"


def save_config(key: str, value: str | list[str] | bool | int | float) -> None:
    CONFIG.set_config(key, value)
