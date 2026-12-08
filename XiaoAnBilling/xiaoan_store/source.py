"""付费网站 SQLite 数据源适配（与 Yunzai 版共用同一份权威账本）。

数据目录解析顺序（与 ``xiaoan-billing-source.mjs`` 对齐）：

1. 环境变量 ``XIAOAN_BILLING_DATA_DIR``
2. 插件配置里的数据目录覆盖
3. 环境变量 ``XIAOAN_SERVER_DIR`` / 配置里的付费网站目录
4. 网站 ``.env`` 中的 ``DATA_DIR``
5. ``{server_dir}/data``
6. 插件自己的 ``data/XiaoAnBilling``（网站目录不存在时兜底）

读写使用 ``subscriptions`` + ``group_aliases`` 两张表；同时维护网站兼容的
``group_manager_data_by_group.json`` 快照。所有函数都是同步的，调用方用
``asyncio.to_thread`` 包一层，避免阻塞事件循环。
"""

from __future__ import annotations

import os
import json
import sqlite3
from typing import Sequence
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import dataclass

from .models import JsonValue, Subscription
from ..xiaoan_group import PaidAlias, normalize_paid_alias

DB_FILE_NAME = "xiaoan_payments.sqlite"
LEGACY_JSON_NAME = "group_manager_data_by_group.json"

_SUBSCRIPTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS subscriptions (
    group_id TEXT PRIMARY KEY,
    tier TEXT NOT NULL,
    owner_qq TEXT NOT NULL DEFAULT '',
    add_time TEXT NOT NULL DEFAULT '',
    expire_date TEXT NOT NULL,
    auto_leave_exempt INTEGER NOT NULL DEFAULT 0,
    last_alert_date TEXT NOT NULL DEFAULT '',
    extra_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT ''
)
"""

_ALIASES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS group_aliases (
    bot_id TEXT NOT NULL DEFAULT '',
    group_alias TEXT NOT NULL,
    canonical_group_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(bot_id, group_alias),
    FOREIGN KEY(canonical_group_id) REFERENCES subscriptions(group_id)
        ON DELETE CASCADE
)
"""


@dataclass(frozen=True, slots=True)
class SourceTarget:
    directory: Path
    db_path: Path
    ready: bool
    sqlite_available: bool


def _env_data_dir() -> Path | None:
    value = os.getenv("XIAOAN_BILLING_DATA_DIR", "").strip()
    return Path(value).expanduser() if value else None


def _server_dir_from_env() -> Path | None:
    value = os.getenv("XIAOAN_SERVER_DIR", "").strip()
    return Path(value).expanduser() if value else None


def read_env_data_dir(server_dir: Path) -> Path | None:
    env_path = server_dir / ".env"
    try:
        raw = env_path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in raw.splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
            continue
        key, _, value = trimmed.partition("=")
        if key.strip() != "DATA_DIR":
            continue
        cleaned = value.strip().strip("'\"")
        if not cleaned:
            return None
        path = Path(cleaned).expanduser()
        return path if path.is_absolute() else (server_dir / path)
    return None


def candidate_dirs(server_dir: str, data_dir: str, fallback_dir: Path) -> list[Path]:
    candidates: list[Path] = []
    seen: set[str] = set()

    def add(path: Path | None) -> None:
        if path is None:
            return
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path.absolute()
        key = str(resolved)
        if key in seen:
            return
        seen.add(key)
        candidates.append(resolved)

    add(_env_data_dir())
    if data_dir.strip():
        add(Path(data_dir.strip()).expanduser())
    env_server = _server_dir_from_env()
    if env_server is not None:
        add(read_env_data_dir(env_server))
        add(env_server / "data")
    configured_server = Path(server_dir.strip()).expanduser() if server_dir.strip() else None
    if configured_server is not None:
        add(read_env_data_dir(configured_server))
        add(configured_server / "data")
    add(fallback_dir)
    return candidates


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _db_ready(db_path: Path) -> bool:
    if not db_path.is_file():
        return False
    try:
        with sqlite3.connect(str(db_path), timeout=5.0) as conn:
            return _table_exists(conn, "subscriptions")
    except sqlite3.Error:
        return False


def _has_legacy_json(directory: Path) -> bool:
    return (directory / LEGACY_JSON_NAME).is_file()


def resolve_source(server_dir: str, data_dir: str, fallback_dir: Path) -> SourceTarget:
    candidates = candidate_dirs(server_dir, data_dir, fallback_dir)
    chosen = candidates[-1]
    ready = False

    for directory in candidates:
        db_path = directory / DB_FILE_NAME
        if _db_ready(db_path):
            return SourceTarget(directory=directory, db_path=db_path, ready=True, sqlite_available=True)

    for directory in candidates:
        if _has_legacy_json(directory):
            chosen = directory
            break
    else:
        chosen = candidates[0] if candidates else fallback_dir

    db_path = chosen / DB_FILE_NAME
    return SourceTarget(
        directory=chosen,
        db_path=db_path,
        ready=ready,
        sqlite_available=sqlite3.sqlite_version != "",
    )


def _json_object(raw: str) -> dict[str, JsonValue]:
    try:
        loaded: object = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    result: dict[str, JsonValue] = {}
    for key, value in loaded.items():
        if isinstance(key, str) and _is_json_value(value):
            result[key] = value
    return result


def _is_json_value(value: object) -> bool:
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, list):
        return all(_is_json_value(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _is_json_value(item) for key, item in value.items())
    return False


def _aliases_from_extra(data: dict[str, JsonValue]) -> list[PaidAlias]:
    raw = data["aliases"] if "aliases" in data else []
    if not isinstance(raw, list):
        return []
    result: list[PaidAlias] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        group_id = item["groupId"] if "groupId" in item else ""
        bot = item["bot"] if "bot" in item else ""
        if not isinstance(group_id, str):
            continue
        alias = normalize_paid_alias(group_id, bot if isinstance(bot, str) else "")
        if alias is not None:
            result.append(alias)
    return result


def _dedupe_aliases(aliases: Sequence[PaidAlias]) -> list[PaidAlias]:
    result: list[PaidAlias] = []
    seen: set[tuple[str, str]] = set()
    for alias in aliases:
        key = (alias.bot, alias.group_id)
        if key in seen:
            continue
        seen.add(key)
        result.append(alias)
    return result


def _read_legacy_json(directory: Path) -> list[Subscription]:
    path = directory / LEGACY_JSON_NAME
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    result: list[Subscription] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        data: dict[str, JsonValue] = {}
        for key, value in item.items():
            if isinstance(key, str) and _is_json_value(value):
                data[key] = value
        result.append(Subscription.from_legacy_dict(data))
    return result


def read_subscriptions(target: SourceTarget) -> list[Subscription]:
    """读取权威账本；数据库文件不存在或尚未建表时回退到旧 JSON 快照。"""
    if not target.db_path.is_file():
        return _read_legacy_json(target.directory)

    conn = sqlite3.connect(str(target.db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row

    try:
        if not _table_exists(conn, "subscriptions"):
            return _read_legacy_json(target.directory)

        rows = conn.execute(
            "SELECT group_id, tier, owner_qq, add_time, expire_date, "
            "auto_leave_exempt, last_alert_date, extra_json FROM subscriptions "
            "ORDER BY group_id"
        ).fetchall()
        alias_rows: list[sqlite3.Row] = []
        if _table_exists(conn, "group_aliases"):
            alias_rows = conn.execute("SELECT bot_id, group_alias, canonical_group_id FROM group_aliases").fetchall()

        aliases_by_group: dict[str, list[PaidAlias]] = {}
        for row in alias_rows:
            canonical = str(row["canonical_group_id"] or "")
            alias = normalize_paid_alias(str(row["group_alias"] or ""), str(row["bot_id"] or ""))
            if canonical and alias is not None:
                aliases_by_group.setdefault(canonical, []).append(alias)

        groups: list[Subscription] = []
        for row in rows:
            extra = _json_object(str(row["extra_json"] or "{}"))
            sub = Subscription(
                group=str(row["group_id"] or ""),
                tier=str(row["tier"] or ""),
                owner_qq=str(row["owner_qq"] or ""),
                add_time=str(row["add_time"] or ""),
                expire_time=str(row["expire_date"] or ""),
                auto_leave_exempt=bool(row["auto_leave_exempt"]),
                last_alert_date=str(row["last_alert_date"] or ""),
                aliases=_dedupe_aliases(
                    [*_aliases_from_extra(extra), *aliases_by_group.get(str(row["group_id"] or ""), [])]
                ),
                extra={key: value for key, value in extra.items() if key not in _LEGACY_KEYS},
            )
            groups.append(sub)
        return groups
    finally:
        conn.close()


_LEGACY_KEYS = {
    "group",
    "tier",
    "ownerQQ",
    "addTime",
    "expireTime",
    "autoLeaveExempt",
    "lastAlertDate",
    "aliases",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _atomic_write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _current_group_ids(target: SourceTarget) -> set[str]:
    if not target.db_path.is_file():
        return set()
    try:
        with sqlite3.connect(str(target.db_path), timeout=10.0) as conn:
            if not _table_exists(conn, "subscriptions"):
                return set()
            rows = conn.execute("SELECT group_id FROM subscriptions").fetchall()
            return {str(row[0]) for row in rows}
    except sqlite3.Error:
        return set()


def write_subscriptions(
    target: SourceTarget,
    groups: Sequence[Subscription],
    previous_group_ids: set[str] | None = None,
) -> None:
    """把整份账本写回 SQLite，并同步旧 JSON 快照与别名表。"""
    target.directory.mkdir(parents=True, exist_ok=True)
    old_ids = previous_group_ids if previous_group_ids is not None else _current_group_ids(target)
    new_ids = {group.group for group in groups if group.group.strip()}
    removed = old_ids - new_ids
    updated_at = _utc_now_iso()
    local_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(str(target.db_path), timeout=15.0)
    conn.isolation_level = None
    try:
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(_SUBSCRIPTIONS_TABLE_SQL)
        conn.execute(_ALIASES_TABLE_SQL)
        conn.execute("BEGIN IMMEDIATE")
        try:
            for group in groups:
                if not group.group.strip():
                    continue
                legacy = group.to_legacy_dict()
                conn.execute(
                    "INSERT INTO subscriptions "
                    "(group_id, tier, owner_qq, add_time, expire_date, auto_leave_exempt, "
                    "last_alert_date, extra_json, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(group_id) DO UPDATE SET "
                    "tier = excluded.tier, owner_qq = excluded.owner_qq, "
                    "add_time = excluded.add_time, expire_date = excluded.expire_date, "
                    "auto_leave_exempt = excluded.auto_leave_exempt, "
                    "last_alert_date = excluded.last_alert_date, extra_json = excluded.extra_json, "
                    "updated_at = excluded.updated_at",
                    (
                        group.group,
                        group.tier,
                        group.owner_qq,
                        group.add_time,
                        group.expire_time,
                        1 if group.auto_leave_exempt else 0,
                        group.last_alert_date,
                        json.dumps(legacy, ensure_ascii=False),
                        updated_at,
                    ),
                )
                conn.execute(
                    "DELETE FROM group_aliases WHERE canonical_group_id = ?",
                    (group.group,),
                )
                for alias in _dedupe_aliases(group.aliases):
                    conn.execute(
                        "INSERT INTO group_aliases "
                        "(bot_id, group_alias, canonical_group_id, created_at) "
                        "VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(bot_id, group_alias) DO UPDATE SET "
                        "canonical_group_id = excluded.canonical_group_id",
                        (alias.bot, alias.group_id, group.group, local_now),
                    )
            for group_id in removed:
                conn.execute("DELETE FROM group_aliases WHERE canonical_group_id = ?", (group_id,))
                conn.execute("DELETE FROM subscriptions WHERE group_id = ?", (group_id,))
            conn.execute("COMMIT")
        except sqlite3.Error:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()

    try:
        _atomic_write_json(
            target.directory / LEGACY_JSON_NAME,
            [group.to_legacy_dict() for group in groups],
        )
    except OSError:
        # 快照只是兼容用途；网站数据目录只读时不影响 SQLite 主存储。
        pass


def describe_source_text(target: SourceTarget) -> str:
    if target.ready:
        return f"{target.db_path} (SQLite subscriptions)"
    return f"{target.directory} (待创建 subscriptions 表)"
