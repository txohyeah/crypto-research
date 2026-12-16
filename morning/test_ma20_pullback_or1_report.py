#!/usr/bin/env python3
"""离线回归测试，所有推送和行情均在本地模拟。"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import ma20_pullback_or1_report as report


NOW = datetime(2026, 12, 16, 8, 7, tzinfo=report.SHANGHAI)
DAY = '2026-12-15'


def bars(side='long', exit_today=False, day=DAY):
    prices = [90 if side == 'long' else 110] * 41 + [100] * 20
    if exit_today:
        prices.extend([100, 50 if side == 'long' else 150])
    dates = pd.date_range(end=day, periods=len(prices)).strftime('%Y-%m-%dT00:00:00Z')
    return pd.DataFrame({'open_time_utc': dates, 'close': prices, 'high': prices, 'low': prices})


class SignalTests(unittest.TestCase):
    def test_real_entries_and_exits(self):
        for side in ('long', 'short'):
            self.assertEqual(report.evaluate(bars(side), side), report.Signal(None, DAY, 'entry'))
            self.assertEqual(report.evaluate(bars(side, True), side),
                             report.Signal('2026-12-13', None, 'exit'))

    def replay(self, signals, exits):
        dates = pd.date_range(end=DAY, periods=60 + len(signals))
        frame = pd.DataFrame({'open_time_utc': dates.strftime('%Y-%m-%d')})
        entries = pd.Series([False] * 60 + signals)
        reasons = pd.Series([None] * 60 + exits, dtype=object)
        with patch.object(report, 'ma20_pullback_or1_signal_series', return_value=entries), \
             patch.object(report, 'ma20_pullback_or1_exit_reason_series', return_value=reasons):
            return report.evaluate(frame, 'long')

    def test_flat_ignores_exit(self):
        self.assertEqual(self.replay([False], ['exit']), report.Signal(None, None, None))

    def test_ignore_exit_on_execution_day(self):
        self.assertEqual(self.replay([True, True], [None, 'exit']),
                         report.Signal('2026-12-14', '2026-12-14', None))
        self.assertEqual(self.replay([True, False, False], [None, 'exit', 'exit']),
                         report.Signal('2026-12-13', None, 'exit'))

    def test_hold_after_execution_day_exit(self):
        self.assertEqual(self.replay([True, True, True], [None, 'exit', None]),
                         report.Signal('2026-12-13', '2026-12-13', None))

    def test_reentry_only_after_exit_day(self):
        signals = [True, False, True]
        exits = [None, None, 'exit']
        self.assertEqual(self.replay(signals, exits), report.Signal('2026-12-13', None, 'exit'))
        self.assertEqual(self.replay(signals + [False], exits + [None]), report.Signal(None, None, None))
        self.assertEqual(self.replay(signals + [True], exits + [None]), report.Signal(None, DAY, 'entry'))

    def test_message(self):
        data = dict(zip(report.POOL, [bars(), bars('long', True), bars('short'), bars('short', True)]))
        text, updates = report.build_report(data, NOW, DAY, {})
        self.assertEqual(len(updates), 4)
        for label in ('做多｜买入信号', '做多｜卖出信号', '做空｜开仓信号', '做空｜平仓信号',
                      '收盘<MA60、MA20下行', '收盘>MA60、MA20上行', '前日 MA20', 'MA60',
                      '低点距 MA20 0.00%', '高点距 MA20 0.00%', '08:07 Asia/Shanghai'):
            self.assertIn(label, text)
        positions = text.split('当前信号仓')[1]
        self.assertIn('做多 BTCUSDT（信号日期 2026-12-15）', positions)
        self.assertIn('做空 BNBUSDT', positions)
        self.assertNotIn('ETHUSDT', positions)
        self.assertNotIn('SOLUSDT', positions)

    def test_single_trigger_and_no_holdings(self):
        frame = bars('long', True)
        frame.loc[62, 'close'] = 99
        text, _ = report.build_report({'BTCUSDT': frame}, NOW, DAY, {})
        self.assertIn('触发 MA20下行', text)
        self.assertNotIn('收盘<MA60', text)
        self.assertIn('无持仓', text)


class MainTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = root / 'state.json'
        self.args = ['--state-file', str(self.path), '--database', str(root / 'mock.db')]
        self.repo = self.enterContext(patch.object(report, 'ReadOnlyRepository')).return_value
        self.repo.fetch_ohlcv.return_value = bars()
        self.push = self.enterContext(patch.object(report, 'push_feishu', return_value=True))
        self.replace = self.enterContext(patch.object(os, 'replace', wraps=os.replace))

    def run_report(self, *args, now=NOW, code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = report.main([*self.args, *args], now=now)
        self.assertEqual(result, code, err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_success_dedup_and_next_day(self):
        old = {'short:BTCUSDT': '2026-12-01', 'long:BTCUSDT': DAY}
        self.path.write_text(json.dumps({'version': 1, 'sent': old}))
        out, _ = self.run_report()
        self.assertIn('推送成功', out)
        message = self.push.call_args.args[0]
        self.assertIn(message, out)
        self.assertNotIn('BTCUSDT', message.split('当前信号仓')[0])
        self.assertIn('BTCUSDT', message.split('当前信号仓')[1])
        self.replace.assert_called_once()
        src, dest = self.replace.call_args.args
        self.assertEqual(Path(src).parent, self.path.parent)
        self.assertEqual(dest, self.path)
        sent = old | {f'long:{sym}': DAY for sym in report.POOL}
        self.assertEqual(json.loads(self.path.read_text()), {'version': 1, 'sent': sent})
        out, _ = self.run_report()
        self.assertEqual(out, f'{DAY} 今日无新信号\n')
        self.push.assert_called_once()
        self.replace.assert_called_once()
        self.repo.fetch_ohlcv.return_value = bars(day='2026-12-16')
        self.run_report(now=NOW + timedelta(days=1))
        self.assertEqual(self.push.call_count, 2)
        self.assertEqual(json.loads(self.path.read_text())['sent']['long:BTCUSDT'], '2026-12-16')

    def test_dry_run_and_utc_boundary(self):
        self.repo.fetch_ohlcv.return_value = bars(day='2026-12-14')
        out, _ = self.run_report('--dry-run', now=NOW.replace(hour=7))
        self.assertIn('做多｜买入信号', out)
        self.assertIn('2026-12-14', out)
        self.assertEqual(self.repo.fetch_ohlcv.call_count, 6)
        for call, symbol in zip(self.repo.fetch_ohlcv.call_args_list, report.POOL):
            self.assertEqual(call.kwargs, dict(symbol=symbol, market_type='spot', exchange='binance',
                                               timeframe='1d', limit=5000))
        self.push.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_push_failure(self):
        self.push.return_value = False
        self.run_report(code=1)
        self.push.assert_called_once()
        self.replace.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_no_event(self):
        frame = bars()
        frame['close'] = 100
        self.repo.fetch_ohlcv.return_value = frame
        self.assertEqual(self.run_report()[0], f'{DAY} 今日无新信号\n')
        self.push.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_invalid_pool(self):
        self.repo.fetch_ohlcv.side_effect = [
            bars(), pd.DataFrame(), bars().iloc[1:], bars(day='2026-12-14'), bars(), bars()]
        out, err = self.run_report(code=1)
        self.assertFalse(out)
        for detail in ('ETHUSDT 0 根，最新 无', 'BNBUSDT 60 根', 'SOLUSDT 61 根，最新 2026-12-14',
                       '预期 2026-12-15'):
            self.assertIn(detail, err)
        self.push.assert_not_called()
        self.assertFalse(self.path.exists())


class ChannelTests(unittest.TestCase):
    def test_priority_and_failure(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(report, 'SECRETS', root))
        post = self.enterContext(patch.object(report, 'post_json'))
        self.assertFalse(report.push_feishu('test'))
        post.assert_not_called()
        (root / 'feishu_lark.env').write_text('LARK_APP_ID=test\nLARK_APP_SECRET=test')
        for name, kind in [('open_id', 'open_id'), ('chat', 'chat_id')]:
            (root / f'feishu_target_{name}').write_text('test')
            post.side_effect = [{'code': 0, 'tenant_access_token': 'test'}, {'code': 0}]
            self.assertTrue(report.push_feishu('test'))
            self.assertTrue(post.call_args.args[0].endswith('=' + kind))
        (root / 'feishu_webhook_url').write_text('mock')
        post.side_effect = [{'StatusCode': 0}, OSError('sensitive')]
        self.assertTrue(report.push_feishu('test'))
        self.assertEqual(post.call_args.args[0], 'mock')
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            self.assertFalse(report.push_feishu('test'))
        self.assertEqual(output.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
