"""小岸付费账本的运行期数据结构。"""

from __future__ import annotations

from dataclasses import field, dataclass

from ..xiaoan_group import PaidAlias

JsonScalar = str | int | float | bool | None
JsonValue = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]


@dataclass(slots=True)
class Subscription:
    """与付费网站 ``subscriptions`` 表 / 旧 JSON 账本一一对应的记录。"""

    group: str
    tier: str
    owner_qq: str = ""
    add_time: str = ""
    expire_time: str = ""
    auto_leave_exempt: bool = False
    last_alert_date: str = ""
    aliases: list[PaidAlias] = field(default_factory=list)
    extra: dict[str, JsonValue] = field(default_factory=dict)

    def to_legacy_dict(self) -> dict[str, JsonValue]:
        """转成 Yunzai / 网站兼容的 JSON 对象（含 aliases）。"""
        result: dict[str, JsonValue] = dict(self.extra)
        result["group"] = self.group
        result["tier"] = self.tier
        result["ownerQQ"] = self.owner_qq
        result["addTime"] = self.add_time
        result["expireTime"] = self.expire_time
        result["autoLeaveExempt"] = self.auto_leave_exempt
        result["lastAlertDate"] = self.last_alert_date
        result["aliases"] = [{"bot": alias.bot, "groupId": alias.group_id} for alias in self.aliases]
        return result

    @classmethod
    def from_legacy_dict(cls, data: dict[str, JsonValue]) -> "Subscription":
        raw_aliases = data["aliases"] if "aliases" in data else []
        aliases: list[PaidAlias] = []
        if isinstance(raw_aliases, list):
            for item in raw_aliases:
                if not isinstance(item, dict):
                    continue
                group_id = item["groupId"] if "groupId" in item else ""
                bot = item["bot"] if "bot" in item else ""
                if not isinstance(group_id, str):
                    continue
                if not isinstance(bot, str):
                    bot = ""
                alias = PaidAlias(bot=bot.strip(), group_id=group_id.strip())
                if alias.group_id:
                    aliases.append(alias)

        extra = dict(data)
        for key in (
            "group",
            "tier",
            "ownerQQ",
            "addTime",
            "expireTime",
            "autoLeaveExempt",
            "lastAlertDate",
            "aliases",
        ):
            extra.pop(key, None)

        return cls(
            group=_text(data, "group"),
            tier=_text(data, "tier"),
            owner_qq=_text(data, "ownerQQ"),
            add_time=_text(data, "addTime"),
            expire_time=_text(data, "expireTime"),
            auto_leave_exempt=data["autoLeaveExempt"] is True if "autoLeaveExempt" in data else False,
            last_alert_date=_text(data, "lastAlertDate"),
            aliases=aliases,
            extra=extra,
        )


def _text(data: dict[str, JsonValue], key: str) -> str:
    if key not in data:
        return ""
    value = data[key]
    return value if isinstance(value, str) else str(value) if value is not None else ""
