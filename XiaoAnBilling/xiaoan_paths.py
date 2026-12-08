"""插件运行时路径常量。"""

from __future__ import annotations

from pathlib import Path

from gsuid_core.data_store import get_res_path

DATA_PATH: Path = get_res_path("XiaoAnBilling")
CACHE_PATH: Path = DATA_PATH / "cache"
CONFIG_PATH: Path = DATA_PATH / "config.json"
GROUP_BOT_MAP_PATH: Path = DATA_PATH / "group_bots.json"
GROUP_DIRECTORY_PATH: Path = DATA_PATH / "group_directory.json"
FONT_PATH: Path = Path(__file__).parent / "resources" / "fonts"

for _path in (DATA_PATH, CACHE_PATH):
    _path.mkdir(parents=True, exist_ok=True)
