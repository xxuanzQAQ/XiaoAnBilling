"""群目录与入群邀请决策的单元测试。"""

from __future__ import annotations

import sys
import asyncio
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_botmap import BotTarget, bot_target_uin  # noqa: E402
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_invite import decide_invite  # noqa: E402
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_directory import (  # noqa: E402
    GroupEntry,
    BotGroupList,
    GroupDirectoryReport,
    _parse_entries,
    get_group_name,
    remember_group,
    merge_directory,
    _fetch_connection,
    parse_group_list_payload,
    format_group_directory_report,
)
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_store.models import Subscription  # noqa: E402


class DirectoryParseTest(unittest.TestCase):
    def test_parse_wrapped_schema(self) -> None:
        data = {
            "groups": {
                "123": {
                    "ws_bot_id": "onebot",
                    "bot_id": "3889538044",
                    "bot_self_id": "3889538044",
                    "group_name": "测试群",
                }
            }
        }
        entries = _parse_entries(data)
        self.assertEqual(entries["123"].group_name, "测试群")
        self.assertEqual(entries["123"].target.bot_id, "3889538044")

    def test_parse_legacy_flat_schema_and_bad_rows(self) -> None:
        entries = _parse_entries(
            {
                "123": {
                    "ws_bot_id": "onebot",
                    "bot_id": "3889538044",
                    "bot_self_id": "3889538044",
                },
                "bad": {"ws_bot_id": "onebot"},
            }
        )
        self.assertEqual(set(entries), {"123"})


class GroupNameCacheTest(unittest.TestCase):
    def test_remember_group_name(self) -> None:
        target = BotTarget(ws_bot_id="onebot", bot_id="3889538044", bot_self_id="3889538044")
        remember_group("unit-test-group", "测试群名", target)
        self.assertEqual(get_group_name("unit-test-group"), "测试群名")


class InviteDecisionTest(unittest.TestCase):
    def _record(self, group: str, expire: str) -> Subscription:
        return Subscription(group=group, tier="高级版", expire_time=expire)

    def test_valid_group_approved(self) -> None:
        approve, policy = decide_invite(
            [self._record("123", "2099-01-01")],
            "123",
            "3889538044",
            [],
        )
        self.assertTrue(approve)
        self.assertIn("2099-01-01", policy)

    def test_missing_group_rejected(self) -> None:
        approve, policy = decide_invite([], "123", "3889538044", [])
        self.assertFalse(approve)
        self.assertIn("未购买", policy)

    def test_expired_group_rejected(self) -> None:
        approve, policy = decide_invite(
            [self._record("123", "2020-01-01")],
            "123",
            "3889538044",
            [],
        )
        self.assertFalse(approve)
        self.assertIn("到期", policy)

    def test_ignored_bot_approved(self) -> None:
        approve, policy = decide_invite([], "123", "3889538044", ["3889538044"])
        self.assertTrue(approve)
        self.assertIn("不计费", policy)


class GroupListPayloadTest(unittest.TestCase):
    def test_aggregate_payload_keeps_account_of_each_group(self) -> None:
        groups, bots = parse_group_list_payload(
            {
                "groups": [
                    {"group_id": "100", "group_name": "A", "bot_self_id": "111"},
                    {"group_id": "200", "group_name": "B", "bot_self_id": "222"},
                ],
                "bots": [
                    {"bot_self_id": "111", "group_count": 1, "bot_id": "onebot"},
                    {"bot_self_id": "222", "group_count": 1, "bot_id": "qqgroup"},
                ],
            }
        )
        self.assertEqual(groups[0], ("100", "A", "111"))
        self.assertEqual(groups[1], ("200", "B", "222"))
        self.assertEqual(bots, [("111", 1, "onebot"), ("222", 1, "qqgroup")])

    def test_single_payload_falls_back_to_top_level_self_id(self) -> None:
        groups, bots = parse_group_list_payload(
            {
                "groups": [{"group_id": "100", "group_name": "A"}],
                "bot_self_id": "111",
            }
        )
        self.assertIsNone(bots)
        self.assertEqual(groups, [("100", "A", "111")])

    def test_bad_payload(self) -> None:
        self.assertEqual(parse_group_list_payload("not-a-dict"), ([], None))
        self.assertEqual(parse_group_list_payload({"groups": "bad"}), ([], None))


class DirectoryMergeTest(unittest.TestCase):
    def _entries(self) -> dict[str, GroupEntry]:
        return {
            "g1": GroupEntry(BotTarget("ws", "onebot", "111")),
            "g2": GroupEntry(BotTarget("ws", "onebot", "222")),
        }

    def test_failed_account_keeps_cache(self) -> None:
        merged = merge_directory(
            self._entries(),
            [BotGroupList("ws", "onebot", "111", error="未实现的平台动作: get_group_list")],
        )
        self.assertEqual(set(merged), {"g1", "g2"})

    def test_successful_account_replaces_only_itself(self) -> None:
        merged = merge_directory(
            self._entries(),
            [BotGroupList("ws", "onebot", "111", (("g3", ""),))],
        )
        self.assertNotIn("g1", merged)
        self.assertIn("g2", merged)
        self.assertIn("g3", merged)
        self.assertEqual(merged["g3"].target.bot_self_id, "111")

    def test_aggregate_replaces_whole_connection(self) -> None:
        merged = merge_directory(
            self._entries(),
            [
                BotGroupList("ws", "onebot", "111", (("g3", ""),), aggregate=True),
                BotGroupList("ws", "onebot", "222", (("g4", ""),), aggregate=True),
            ],
        )
        self.assertEqual(set(merged), {"g3", "g4"})

    def test_aggregate_keeps_other_connection(self) -> None:
        entries = self._entries()
        entries["g5"] = GroupEntry(BotTarget("other", "onebot", "333"))
        merged = merge_directory(
            entries,
            [BotGroupList("ws", "onebot", "111", (("g3", ""),), aggregate=True)],
        )
        self.assertIn("g5", merged)
        self.assertIn("g3", merged)
        self.assertNotIn("g1", merged)


class DirectoryReportTextTest(unittest.TestCase):
    def test_report_mentions_total_accounts_and_groups(self) -> None:
        report = GroupDirectoryReport(
            bots=(
                BotGroupList("ws", "onebot", "111", (("100", "甲群"), ("200", "乙群"))),
                BotGroupList("ws", "onebot", "222", (("300", ""),)),
                BotGroupList("ws", "onebot", "333", error="超时"),
            ),
            groups=(("100", "甲群"), ("200", "乙群"), ("300", "")),
            refreshed=True,
        )
        text = format_group_directory_report(report)
        self.assertIn("群聊总数：3 个", text)
        self.assertIn("成功 2，失败 1", text)
        self.assertIn("111：2 个", text)
        self.assertIn("333：超时", text)
        self.assertIn("100 · 甲群", text)

    def test_keyword_filter(self) -> None:
        report = GroupDirectoryReport(
            bots=(BotGroupList("ws", "onebot", "111", (("100", "甲群"), ("200", "乙群"))),),
            groups=(("100", "甲群"), ("200", "乙群")),
            refreshed=True,
        )
        text = format_group_directory_report(report, keyword="乙")
        self.assertIn("200 · 乙群", text)
        self.assertNotIn("100 · 甲群", text)

    def test_cached_report_is_not_labelled_realtime(self) -> None:
        report = GroupDirectoryReport(groups=(("100", "甲群"),), refreshed=False)
        text = format_group_directory_report(report)
        self.assertIn("不是实时结果", text)
        self.assertIn("缓存群聊：1 个", text)


class _FakeResult:
    def __init__(self, ok: bool, data: dict | None = None, message: str = "") -> None:
        self.ok = ok
        self.data = data or {}
        self.message = message


class _FakeBot:
    """模拟适配器：aggregate=True 时支持空 bot_self_id 返回全部账号。"""

    def __init__(self, aggregate: bool) -> None:
        self.aggregate = aggregate
        self.calls: list[str] = []

    async def call_action(
        self,
        action: str,
        params: dict,
        target_type: str,
        target_id: str | None,
        bot_id: str,
        bot_self_id: str,
        timeout: float = 10.0,
    ) -> _FakeResult:
        self.calls.append(bot_self_id)
        if not bot_self_id:
            if not self.aggregate:
                return _FakeResult(False, message="未实现的平台动作: get_group_list")
            return _FakeResult(
                True,
                {
                    "groups": [
                        {"group_id": "100", "group_name": "A", "bot_self_id": "111"},
                        {"group_id": "200", "group_name": "B", "bot_self_id": "222"},
                        {"group_id": "300", "group_name": "共享", "bot_self_id": "111"},
                    ],
                    "bots": [
                        {"bot_self_id": "111", "group_count": 2, "bot_id": "onebot"},
                        {"bot_self_id": "222", "group_count": 2, "bot_id": "onebot"},
                    ],
                },
            )
        if bot_self_id == "111":
            return _FakeResult(True, {"groups": [{"group_id": "100", "group_name": "A"}], "bot_self_id": "111"})
        return _FakeResult(True, {"groups": [{"group_id": "200", "group_name": "B"}], "bot_self_id": "222"})


class FetchConnectionTest(unittest.TestCase):
    def _targets(self) -> dict[str, BotTarget]:
        return {
            "100": BotTarget("ws", "onebot", "111"),
            "200": BotTarget("ws", "onebot", "222"),
        }

    def test_old_adapter_falls_back_to_per_account(self) -> None:
        bot = _FakeBot(aggregate=False)
        results = asyncio.run(_fetch_connection("ws", bot, self._targets(), {}))
        self.assertEqual(bot.calls[0], "")
        self.assertEqual({item.bot_self_id for item in results}, {"111", "222"})
        self.assertTrue(all(item.ok for item in results))
        self.assertEqual(len(results), 2)

    def test_aggregate_uses_one_call(self) -> None:
        bot = _FakeBot(aggregate=True)
        results = asyncio.run(_fetch_connection("ws", bot, self._targets(), {}))
        self.assertEqual(bot.calls, [""])
        self.assertTrue(all(item.aggregate for item in results))
        groups = {group_id for item in results for group_id, _ in item.groups}
        self.assertEqual(groups, {"100", "200", "300"})
        # 共享群只落在一个账号的目录条目里，但每个账号的群数用适配器上报值。
        self.assertEqual({item.count for item in results}, {2})


class BotTargetUinTest(unittest.TestCase):
    def test_prefers_bot_self_id(self) -> None:
        target = BotTarget("ws", "onebot", "3902859636")
        self.assertEqual(bot_target_uin(target), "3902859636")

    def test_falls_back_to_legacy_numeric_bot_id(self) -> None:
        target = BotTarget("ws", "3889538044", "")
        self.assertEqual(bot_target_uin(target), "3889538044")

    def test_adapter_id_is_not_a_uin(self) -> None:
        target = BotTarget("ws", "onebot", "")
        self.assertEqual(bot_target_uin(target), "")


if __name__ == "__main__":
    unittest.main()
