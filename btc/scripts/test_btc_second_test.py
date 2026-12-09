#!/usr/bin/env python3
"""二次探底状态机回归测试，使用内存价格和成交量。"""

import unittest
from datetime import date, timedelta

from btc_monitor_db import evaluate_second_test, resolve_bottom_action


SUPPORT = {"level_value": 62900, "anchor_date": "2026-08-16", "source": "auto"}
LOW = 43078.71
REAL_PRICES = [
    ("2026-11-18", 63200), ("2026-11-19", 61986.73),
    ("2026-12-03", 52853.16), ("2026-12-04", 45500),
    ("2026-12-05", LOW), ("2026-12-06", 46428.74),
    ("2026-12-07", 47428.06), ("2026-12-08", 47328.08),
]


class SecondTestTest(unittest.TestCase):
    def evaluate(self, *after_confirm, rally_volume=100, pullback_volume=30):
        start = date(2026, 12, 5)
        closing_prices = [LOW, 46428.74, 47428.06, 47328.08, 48600, 50000]
        closing_prices.extend(after_confirm)
        closes = [
            ((start + timedelta(days=i)).isoformat(), price)
            for i, price in enumerate(closing_prices)
        ]
        volumes = [
            ((start - timedelta(days=i)).isoformat(), 100)
            for i in range(1, 21)
        ]
        volumes.extend(
            (day, rally_volume if i < 5 else pullback_volume)
            for i, (day, _) in enumerate(closes)
        )
        today = (start + timedelta(days=len(closes))).isoformat()
        return evaluate_second_test(REAL_PRICES[:2] + closes, volumes, SUPPORT, today)

    def test_current_sequence_and_intraday_isolation(self):
        result = evaluate_second_test(
            REAL_PRICES + [("2026-12-09", 47387.60)], [], SUPPORT, "2026-12-09"
        )
        self.assertEqual(result["old_round_status"], "failed")
        self.assertEqual(result["old_round_failed_date"], "2026-11-19")
        self.assertEqual(result["old_round_failed_price"], 61986.73)
        self.assertEqual((result["candidate_date"], result["candidate_low"]), ("2026-12-05", LOW))
        self.assertEqual(result["candidate_right_days"], 3)
        self.assertAlmostEqual(result["candidate_rebound_pct"] * 100, 10.10, places=2)
        self.assertEqual((result["signal"], result["retest_status"]), ("⏳", "candidate"))
        self.assertFalse(result["status"])
        self.assertIsNone(result["pullback_low"])
        self.assertEqual(result["current_price"], 47387.60)
        self.assertIn("62,900", result["display_lines"][0])
        self.assertIn("43,078.71", result["display_lines"][1])
        action = resolve_bottom_action({"signals_met": 3, "details": {"5_second_test": result}})
        self.assertIn("旧轮已失败，新轮尚未确认", action["action"])

    def test_confirmed_waits_for_pullback(self):
        result = self.evaluate()
        self.assertEqual(result["candidate_right_days"], 5)
        self.assertEqual(result["signal"], "⏳")
        self.assertEqual(result["retest_status"], "confirmed_wait_pullback")
        self.assertIn("47,386.58", result["reason"])
        self.assertIsNone(result["pullback_low"])

    def test_higher_low_pending(self):
        result = self.evaluate(45000)
        self.assertEqual((result["signal"], result["retest_status"]), ("⏳", "higher_low"))
        self.assertEqual(result["pullback_low"], 45000)

    def test_equal_low_pending(self):
        result = self.evaluate(LOW, 50000)
        self.assertEqual((result["signal"], result["retest_status"]), ("⏳", "waiting_retest"))
        self.assertIn("等低测试", result["reason"])

    def test_break_and_restart(self):
        failed = self.evaluate(42500)
        self.assertEqual((failed["signal"], failed["retest_status"]), ("❌", "failed"))
        self.assertEqual(failed["candidate_low"], LOW)
        restarted = self.evaluate(42500, 50200)
        self.assertEqual((restarted["signal"], restarted["candidate_low"]), ("⏳", 42500))
        self.assertEqual(restarted["old_round_failed_date"], "2026-11-19")

    def test_higher_low_breakout_and_volume(self):
        result = self.evaluate(45000, 50100)
        self.assertEqual((result["signal"], result["retest_status"]), ("✅", "passed"))
        self.assertTrue(result["status"])

    def test_higher_low_breakout_without_contraction(self):
        result = self.evaluate(45000, 50100, pullback_volume=100)
        self.assertEqual((result["signal"], result["retest_status"]), ("⚠️", "volume_warning"))

    def test_small_reversal_before_confirmation_is_not_a_pullback(self):
        self.assertIsNone(self.evaluate()["pullback_low"])

    def test_intraday_snapshot_cannot_break_old_support(self):
        result = evaluate_second_test(
            [("2026-11-18", 63200), ("2026-11-19", 61000)], [], SUPPORT, "2026-11-19"
        )
        self.assertEqual(result["old_round_status"], "holding")
        self.assertEqual(result["current_price"], 61000)


if __name__ == "__main__":
    unittest.main()
