#!/usr/bin/env python3
"""筑底操作建议硬门禁的定向回归测试。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from btc_monitor_db import resolve_bottom_action


def _checklist(signals_met=4, second_signal="✅", second_status=True):
    return {
        "signals_met": signals_met,
        "details": {
            "5_second_test": {
                "signal": second_signal,
                "status": second_status,
            }
        },
    }


def _top(level="normal", action="未见顶风险"):
    return {"level": level, "action": action}


class BottomActionPolicyTest(unittest.TestCase):
    def test_second_test_failure_vetoes_buy_even_with_top_confirmation(self):
        policy = resolve_bottom_action(
            _checklist(second_signal="❌", second_status=False),
            _top("confirm", "顶部确认，执行离场"),
        )
        self.assertIn("二次探底失败", policy["action"])
        self.assertIn("见顶风险", policy["action"])
        self.assertIn("停止建仓", policy["action"])
        self.assertNotIn("分批建仓", policy["action"])
        self.assertEqual(policy["color"], "#c0392b")

    def test_second_test_pending_vetoes_buy(self):
        policy = resolve_bottom_action(
            _checklist(second_signal="⏳", second_status=False),
            _top(),
        )
        self.assertIn("尚未确认", policy["action"])
        self.assertNotIn("分批建仓", policy["action"])

    def test_top_region_vetoes_buy_when_second_test_passes(self):
        policy = resolve_bottom_action(_checklist(), _top("region", "停止加仓"))
        self.assertIn("见顶风险", policy["action"])
        self.assertNotIn("分批建仓", policy["action"])

    def test_top_unknown_vetoes_buy(self):
        policy = resolve_bottom_action(_checklist(), _top("unknown", "计算异常"))
        self.assertIn("见顶数据不足", policy["action"])
        self.assertNotIn("分批建仓", policy["action"])

    def test_all_hard_gates_pass_allows_staged_buy(self):
        policy = resolve_bottom_action(_checklist(), _top())
        self.assertIn("可开始分批建仓", policy["action"])
        self.assertEqual(policy["color"], "#27ae60")

    def test_two_signals_remain_watch_only(self):
        policy = resolve_bottom_action(_checklist(signals_met=2), _top())
        self.assertIn("密切关注", policy["action"])
        self.assertNotIn("分批建仓", policy["action"])


if __name__ == "__main__":
    unittest.main()
