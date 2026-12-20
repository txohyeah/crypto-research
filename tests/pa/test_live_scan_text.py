"""离线验证推送文本。"""
import json
import subprocess
import sys
from unittest.mock import Mock

import pytest

from crypto_research.pa import live_scan
from .helpers import cache_bars
from crypto_research.pa.live_scan import (
    MACRO_HEADER,
    STRUCTURE_HEADER,
    collect_structure_events,
    line_signal,
    line_status,
    macro_block,
    macro_line,
    structure_line,
)


def test_signal():
    row = {'coin': 'SOL'}
    o = {'direction': '多', 'passed_gate': False, 'stop_width_pct': 0.028,
         'E': 0.14, 'rule': 'D5', 'type': '普通突破跟进', 'entry': 72.83,
         'stop': 70.76350880786255, 'target_2r': 76.9629823842749,
         'time_cst': '2026-11-17 11:59', 'state_snapshot': {'type': '趋势↓'},
         'red_flags': ['HH失守（LL）', 'LH反抽', '单根大阴线']}
    text = line_signal(row, o)
    assert text.startswith('【做多】SOL｜D5 普通突破跟进｜未过买入门卫（E=+0.14R）')
    assert '止损 70.76（-2.84%）｜2R目标 76.96' in text
    assert '⚠ 当时结构 趋势↓｜红旗：HH失守（LL）、LH反抽、单根大阴线' in text
    o.update(direction='空', passed_gate=True, red_flags=[])
    text = line_signal(row, o)
    # 卖出提示的买入门卫不适用，即使旧记录带有 passed_gate=True。
    assert text.startswith('【平多/减仓】') and '卖出提示·买入门卫不适用' in text
    assert len(text.splitlines()) == 2


def sell_text(context):
    return line_signal({'coin': 'SOL'}, {'direction': '减仓', 'rule': 'D7',
                                        'type': 'LH反抽减仓提示', 'entry': 70.32,
                                        'time_cst': '2026-11-23 07:59', 'context': context})


def test_sell_signal_operation():
    assert sell_text('operation').splitlines() == [
        '【平多/减仓】SOL｜D7 LH反抽减仓提示｜卖出提示·买入门卫不适用',
        '   触发收盘 70.32｜减仓提示不设止损/2R目标｜2026-11-23 07:59',
    ]


def test_sell_signal_observation():
    assert sell_text('observation').splitlines() == [
        '【平多/减仓】SOL｜D7 LH反抽减仓提示｜卖出提示·买入门卫不适用（观察·无多头持仓）',
        '   触发收盘 70.32｜减仓提示不设止损/2R目标｜2026-11-23 07:59',
    ]


def test_status():
    text = line_status({'coin': 'BTC', 'direction': 'short', 'quality': 'drive',
                        'close': 73.1, 'bars_since_last_opportunity': 12})
    assert text == '【无买点】BTC 空头·顺势推进｜73.1｜最近买点 12 根前'


def test_collect_structure_events_and_lines():
    last = 1797767999999
    old = 1797681599999
    flags = [
        {'index': 537, 'type': 'L', 'label': 'LL', 'close': 1.74,
         'pivot_at': old, 'available_at': old},
        {'index': 538, 'type': 'H', 'label': 'HH', 'close': 2.18,
         'pivot_at': 1797753599999, 'available_at': last},
    ]
    macro_points = [
        {'index': 510, 'type': 'L', 'label': 'LL', 'close': 1.75, 'lag': 12,
         'pivot_at': 1797753599999, 'available_at': old},
        {'index': 511, 'type': 'H', 'label': None, 'close': 2.30, 'lag': 8,
         'pivot_at': 1797753599999, 'available_at': last},
    ]
    micro, macro = collect_structure_events(flags, macro_points, last)
    assert micro == [{'type': 'H', 'label': 'HH', 'close': 2.18,
                      'pivot_at': 1797753599999, 'available_at': last}]
    assert macro == [{'type': 'H', 'label': None, 'close': 2.30, 'lag': 8,
                      'pivot_at': 1797753599999, 'available_at': last}]
    row = {'coin': 'AR'}
    assert structure_line(row, '微观', micro[0]) == (
        '【结构提醒】AR 微观 XH（HH）｜2.18｜点 2026-12-20 16:00｜确认 2026-12-20 20:00｜值得人工判断'
    )
    assert structure_line(row, '宏观', macro[0]) == (
        '【结构提醒】AR 宏观 XH｜2.30｜点 2026-12-20 16:00｜确认 2026-12-20 20:00｜值得人工判断'
    )
    assert structure_line(row, '宏观', {**macro[0], 'type': 'L', 'label': 'LL'}) == (
        '【结构提醒】AR 宏观 XL（LL）｜2.30｜点 2026-12-20 16:00｜确认 2026-12-20 20:00｜值得人工判断'
    )
    assert STRUCTURE_HEADER == '结构提醒（新确认 XH/XL，值得人工判断）'


def test_macro_line_eligible():
    row = {'coin': 'SOL', 'macro': {
        'official_points': 3, 'trial_label': 'LL', 'trial_eligible': True,
        'trial_close': 53.67, 'trial_shown_at': 1766000000000,
        'question_label': 'LH?', 'question_close': 60.52, 'question_index': 539,
        'hl_official': 0, 'hl_trial': 0, 'as_of_index': 539, 'as_of_at': 1766000000000}}
    assert macro_line(row) == 'SOL 正式3｜试算LL 53.67｜问号LH? 60.52｜HL 0/0'


def test_macro_line_ineligible_and_missing():
    row = {'coin': 'BTC', 'macro': {
        'official_points': 2, 'trial_label': 'HL', 'trial_eligible': False,
        'trial_close': 83120, 'question_label': None, 'question_close': None,
        'hl_official': 1, 'hl_trial': 2}}
    assert macro_line(row) == 'BTC 正式2｜试算待确认（仅展示）｜问号—｜HL 1/2'
    row = {'coin': 'ETH', 'macro': {
        'official_points': 0, 'trial_label': None, 'trial_eligible': False,
        'trial_close': None, 'question_label': None, 'question_close': None,
        'hl_official': 0, 'hl_trial': 0}}
    assert macro_line(row) == 'ETH 正式0｜试算—｜问号—｜HL 0/0'
    assert macro_line({'coin': 'BNB'}) == 'BNB 正式0｜试算—｜问号—｜HL 0/0'
    assert macro_line({'coin': 'AR', 'error': 'timeout'}) == 'AR 宏观 —（数据错误）'


def test_macro_block():
    rows = [
        {'coin': 'BTC', 'macro': {'official_points': 3, 'trial_eligible': False,
                                   'trial_close': None, 'hl_official': 0, 'hl_trial': 0}},
        {'coin': 'SOL', 'macro': {'official_points': 3, 'trial_label': 'LL',
                                   'trial_eligible': True, 'trial_close': 53.67,
                                   'question_label': 'LH?', 'question_close': 60.52,
                                   'hl_official': 0, 'hl_trial': 0}},
    ]
    lines = macro_block(rows).splitlines()
    assert lines[0] == MACRO_HEADER
    assert lines[1].startswith('BTC 正式3｜试算—｜问号—｜HL 0/0')
    assert lines[2] == 'SOL 正式3｜试算LL 53.67｜问号LH? 60.52｜HL 0/0'


@pytest.mark.parametrize("mode", ["zero", "no_push", "fail", "timeout", "all_failed"])
def test_scan_cli(monkeypatch, capsys, mode):
    bars = cache_bars("btc")

    def load(symbol, days, offline, tf):
        assert tf == "4h"
        assert not offline and days == 90
        if mode == "all_failed" or (mode == "fail" and symbol == "BTCUSDT"):
            raise ValueError("固定错误")
        return bars[:80 if mode == "zero" or symbol == "ARUSDT" else 244], {}

    monkeypatch.setattr(live_scan, "load_closed", load)
    send = Mock(return_value=subprocess.CompletedProcess([], int(mode == "fail"), "好\n", "x" * 320))
    if mode == "timeout":
        send.side_effect = subprocess.TimeoutExpired("sender", 90)
    monkeypatch.setattr(live_scan.subprocess, "run", send)
    monkeypatch.setattr(sys, "argv", ["live_scan"] + ([] if mode == "no_push" else ["--push"]))
    live_scan.main()
    path = live_scan.OUT / "live_scan" / "latest.json"
    doc = json.loads(path.read_text())
    assert list(doc) == ["generated_at_cst", "lookback", "days", "text", "rows", "hit_count", "structure_hit_count"]
    assert [r["symbol"] for r in doc["rows"]] == list(live_scan.SYMBOLS)
    hits = {"zero": 0, "all_failed": 0, "fail": 3}.get(mode, 4)
    structure_hits = {"zero": 0, "all_failed": 0, "fail": 3}.get(mode, 4)
    assert doc["hit_count"] == hits
    assert doc["structure_hit_count"] == structure_hits
    output = capsys.readouterr()
    expected = f"{doc['text']}\nHITS: {hits}\nSTRUCTURE_HITS: {structure_hits}\nSAVED_JSON: {path}\n"
    if mode == "no_push":
        send.assert_not_called()
    else:
        sender = live_scan.ROOT / "btc" / "scripts" / "feishu_send_text.py"
        send.assert_called_once_with([sys.executable, str(sender), doc["text"]],
                                     capture_output=True, text=True, timeout=90)
        if mode == "timeout":
            expected += f"PUSH: fail | TimeoutExpired: {send.side_effect}\n"
        else:
            status = "fail" if mode == "fail" else "ok"
            expected += f"PUSH: {status} | 好 " + "x" * 298 + "\n"
    assert output.out == expected
    if mode in ("fail", "all_failed"):
        assert "ValueError: 固定错误" in output.err
        assert "BTC ⚠️ ERROR ValueError: 固定错误" in doc["text"]
    if hits:
        row = doc["rows"][1]
        buy, sell = row["new_opportunities"]
        assert buy["index"] == row["last_index"] - 2 and buy["passed_gate"] is False
        assert sell["context"] == "observation"
    else:
        assert "—— 本轮无新买点\n\n" + MACRO_HEADER in doc["text"]
    if structure_hits:
        assert "\n\n" + STRUCTURE_HEADER + "\n" in doc["text"]
        assert "【结构提醒】ETH 微观 " in doc["text"]
        assert "｜值得人工判断" in doc["text"]
        assert doc["rows"][1]["new_micro_flags"]
        assert doc["rows"][1]["new_macro_points"] == []
    else:
        assert STRUCTURE_HEADER not in doc["text"]
