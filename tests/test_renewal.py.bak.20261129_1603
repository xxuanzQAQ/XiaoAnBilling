"""续费/档位折算的单元测试：``python -m unittest discover tests``。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from gsuid_core.plugins.XiaoAnBilling.XiaoAnBilling.xiaoan_group import (  # noqa: E402
    PRICE_CONFIG,
    js_round,
    calculate_renewal,
    normalize_tier_name,
)


class TierTest(unittest.TestCase):
    def test_tier_aliases(self) -> None:
        self.assertEqual(normalize_tier_name("普通版"), "普通版")
        self.assertEqual(normalize_tier_name("P"), "普通版")
        self.assertEqual(normalize_tier_name("15"), "普通版")
        self.assertEqual(normalize_tier_name("vip"), "高级版")
        self.assertEqual(normalize_tier_name("20元"), "高级版")
        self.assertEqual(normalize_tier_name("定制版"), "")

    def test_prices(self) -> None:
        self.assertEqual(PRICE_CONFIG["普通版"], 15)
        self.assertEqual(PRICE_CONFIG["高级版"], 20)

    def test_js_round(self) -> None:
        self.assertEqual(js_round(0.5), 1)
        self.assertEqual(js_round(1.5), 2)
        self.assertEqual(js_round(2.5), 3)
        self.assertEqual(js_round(-0.5), 0)


class RenewalTest(unittest.TestCase):
    def test_same_tier_extends(self) -> None:
        result = calculate_renewal("2030-01-01", "高级版", "高级版", 10)
        self.assertEqual(result.expire_time, "2030-01-11")
        self.assertFalse(result.tier_changed)

    def test_upgrade_keeps_existing_days(self) -> None:
        # 2026-11-29 起：换档不再按价格折算，原剩余天数原样保留，只顺延新购天数
        result = calculate_renewal("2030-01-01", "普通版", "高级版", 30)
        remaining = (date(2030, 1, 1) - date.today()).days
        self.assertEqual(result.converted_days, 0)
        self.assertEqual(result.remaining_days, remaining)
        self.assertEqual(result.expire_time, "2030-01-31")
        self.assertTrue(result.tier_changed)

    def test_expired_does_not_convert(self) -> None:
        result = calculate_renewal("2020-01-01", "普通版", "高级版", 30)
        self.assertEqual(result.converted_days, 0)
        self.assertTrue(result.tier_changed)


if __name__ == "__main__":
    unittest.main()
