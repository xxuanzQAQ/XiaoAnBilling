"""平台动作层迁移到 OneBotUID 的单元测试。"""

from __future__ import annotations

import sys
import asyncio
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from gsuid_core.models import Event  # noqa: E402
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling import (
    xiaoan_botmap,  # noqa: E402
    xiaoan_invite,  # noqa: E402
    xiaoan_platform,  # noqa: E402
    xiaoan_directory,  # noqa: E402
)
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_botmap import BotTarget  # noqa: E402
from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_platform import ActionResult  # noqa: E402


class _FakeResult:
    def __init__(self, ok: bool, data: dict | None = None) -> None:
        self.ok = ok
        self.data = data or {}
        self.message = "" if ok else "失败"
        self.retcode = 0 if ok else 1400


class _FakeApi:
    def __init__(self, data: object = None, retcode: int = 0, wording: str = "") -> None:
        self.data = data
        self.retcode = retcode
        self.wording = wording
        self.calls: list[tuple[str, dict, float]] = []

    async def call(self, action: str, params: dict, timeout: float = 30) -> dict:
        self.calls.append((action, params, timeout))
        return {
            "status": "ok" if self.retcode in (0, 1) else "failed",
            "retcode": self.retcode,
            "wording": self.wording,
            "data": self.data,
        }


class _RecordingBot:
    def __init__(self, ok: bool = True, data: dict | None = None) -> None:
        self.ok = ok
        self.data = data
        self.calls: list[tuple] = []

    async def call_action(
        self,
        action: str,
        params: dict,
        *,
        target_type: str = "",
        target_id: str | None = None,
        bot_id: str = "",
        bot_self_id: str = "",
        timeout: float = 10.0,
    ) -> _FakeResult:
        self.calls.append((action, params, target_type, target_id, bot_id, bot_self_id, timeout))
        return _FakeResult(self.ok, self.data)


class PlatformCallActionTest(unittest.TestCase):
    def _patch_api(self, api: object | None) -> None:
        original = xiaoan_platform.find_onebot_api
        xiaoan_platform.find_onebot_api = lambda _sid="": api  # type: ignore[assignment]
        self.addCleanup(setattr, xiaoan_platform, "find_onebot_api", original)

    def test_onebot_connection_wins(self) -> None:
        api = _FakeApi(data={"group_name": "A"})
        self._patch_api(api)
        result = asyncio.run(xiaoan_platform.call_action("get_group_info", {"group_id": "1"}, bot_self_id="111"))
        self.assertTrue(result.ok)
        self.assertEqual(result.data, {"group_name": "A"})
        self.assertEqual(api.calls, [("get_group_info", {"group_id": "1"}, 10.0)])

    def test_onebot_failure_retcode(self) -> None:
        api = _FakeApi(retcode=1404, wording="没有权限")
        self._patch_api(api)
        result = asyncio.run(xiaoan_platform.call_action("get_group_info", {}, bot_self_id="111"))
        self.assertFalse(result.ok)
        self.assertEqual(result.retcode, 1404)
        self.assertEqual(result.message, "没有权限")

    def test_falls_back_to_legacy_action(self) -> None:
        bot = _RecordingBot(ok=True)
        self._patch_api(None)
        result = asyncio.run(
            xiaoan_platform.call_action(
                "set_group_leave",
                {"group_id": "1", "is_dismiss": False},
                bot=bot,
                bot_self_id="111",
                bot_id="onebot",
                target_type="group",
                target_id="1",
                timeout=5.0,
                legacy_action="group_leave",
                legacy_params={"dissolve": False},
            )
        )
        self.assertTrue(result.ok)
        self.assertEqual(
            bot.calls,
            [("group_leave", {"dissolve": False}, "group", "1", "onebot", "111", 5.0)],
        )

    def test_no_connection_and_no_legacy(self) -> None:
        self._patch_api(None)
        result = asyncio.run(xiaoan_platform.call_action("get_group_info", {}, bot_self_id="111"))
        self.assertFalse(result.ok)
        self.assertIn("OneBotUID", result.message)


class OnebotGroupListConversionTest(unittest.TestCase):
    def test_convert_group_list_array(self) -> None:
        self.assertEqual(
            xiaoan_directory._onebot_group_list(
                [{"group_id": 100, "group_name": "A"}, {"group_id": "200"}, "bad", {"group_id": ""}],
                "111",
            ),
            [("100", "A", "111"), ("200", "", "111")],
        )

    def test_call_group_list_accepts_array_data(self) -> None:
        async def fake_call_action(action: str, params: dict, **kwargs: object) -> ActionResult:
            self.assertEqual(action, "get_group_list")
            self.assertEqual(params, {})
            return ActionResult(True, data=[{"group_id": 100, "group_name": "A"}])

        original = xiaoan_directory.call_action
        xiaoan_directory.call_action = fake_call_action  # type: ignore[assignment]
        self.addCleanup(setattr, xiaoan_directory, "call_action", original)
        groups, bots, resolved, error = asyncio.run(xiaoan_directory._call_group_list(None, "onebot", "111", 10.0))
        self.assertEqual(groups, [("100", "A", "111")])
        self.assertIsNone(bots)
        self.assertEqual(resolved, "111")
        self.assertEqual(error, "")


class LeaveGroupTest(unittest.TestCase):
    def test_leave_group_uses_onebot_interface(self) -> None:
        captured: dict[str, object] = {}

        async def fake_call_action(action: str, params: dict, **kwargs: object) -> ActionResult:
            captured.update(action=action, params=params, kwargs=kwargs)
            return ActionResult(True)

        originals = {
            "call_action": xiaoan_botmap.call_action,
            "get_target": xiaoan_botmap.get_target,
            "_live_bot": xiaoan_botmap._live_bot,
        }
        xiaoan_botmap.call_action = fake_call_action  # type: ignore[assignment]
        xiaoan_botmap.get_target = lambda _gid: BotTarget("ws", "onebot", "111")  # type: ignore[assignment]
        xiaoan_botmap._live_bot = lambda _target: object()  # type: ignore[assignment]
        for name, original in originals.items():
            self.addCleanup(setattr, xiaoan_botmap, name, original)

        ok, _message = asyncio.run(xiaoan_botmap.leave_group("100"))
        self.assertTrue(ok)
        self.assertEqual(captured["action"], "set_group_leave")
        self.assertEqual(captured["params"], {"group_id": "100", "is_dismiss": False})
        kwargs = captured["kwargs"]
        assert isinstance(kwargs, dict)
        self.assertEqual(kwargs["legacy_action"], "group_leave")
        self.assertEqual(kwargs["legacy_params"], {"dissolve": False})


class InviteHandlerTest(unittest.TestCase):
    def test_handle_invite_maps_onebot_params(self) -> None:
        captured: dict[str, object] = {}

        async def fake_call_action(action: str, params: dict, **kwargs: object) -> ActionResult:
            captured.update(action=action, params=params, kwargs=kwargs)
            return ActionResult(True)

        original = xiaoan_invite.call_action
        xiaoan_invite.call_action = fake_call_action  # type: ignore[assignment]
        self.addCleanup(setattr, xiaoan_invite, "call_action", original)

        ev = Event(
            bot_id="onebot",
            bot_self_id="111",
            msg_id="",
            user_type="group",
            group_id="100",
            user_id="222",
        )
        ok, error = asyncio.run(xiaoan_invite._handle_invite(None, ev, "flag", False, "到期"))  # type: ignore[arg-type]
        self.assertTrue(ok)
        self.assertEqual(error, "")
        self.assertEqual(captured["action"], "set_group_add_request")
        self.assertEqual(
            captured["params"],
            {"flag": "flag", "sub_type": "invite", "approve": False, "reason": "到期"},
        )
        kwargs = captured["kwargs"]
        assert isinstance(kwargs, dict)
        self.assertEqual(kwargs["legacy_action"], "group_handle_request")


if __name__ == "__main__":
    unittest.main()
