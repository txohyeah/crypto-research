from tech_indicators.pa_crypto import config as cfg
from tech_indicators.pa_crypto.flags import label
from tech_indicators.pa_crypto.state import StateEngine, run_analysis
from .helpers import cache_bars


def fixture(prices, tail=0, atr=4):
    """规则 S1–S10：构造交替旗子，首 H/L 均无标签。"""
    count = 3 * len(prices) + 2 + tail
    bars = [{"open_time": i * cfg.BAR_MS, "close_time": (i + 1) * cfg.BAR_MS - 1,
             "open": 1000, "high": 1001, "low": 999, "close": 1000}
            for i in range(count)]
    flags = []
    for j, close in enumerate(prices):
        index = 3 * j + 2
        flag = {"index": index, "type": "H" if j % 2 == 0 else "L", "close": close,
                "pivot_at": bars[index]["close_time"], "available_at": bars[index + 1]["close_time"],
                "atr_snapshot": atr if j else None, "leg_length": None if not j else abs(close - prices[j - 1])}
        flag["label"] = label(flag, flags)
        bars[index]["close"] = close
        flags.append(flag)
    return flags, bars, [atr] * count


def test_s10_render_payload_same_as_state_output():
    """规则 S9–S10：色带与提醒的内联数据逐项等于 JSON 来源。"""
    import json
    import re
    from crypto_research.pa.render import render
    flags, bars, atrs = fixture([120, 80, 121, 81, 122, 82, 123, 83])
    state = StateEngine().update(flags, bars, atrs)
    page = render(bars, flags, {"market_label": "SPOT BTCUSDT 4h"}, state.states, state.notices)
    payload = json.loads(re.search(r"const DATA=(.*);\nconst bars=", page).group(1))
    assert payload["states"] == state.states and payload["notices"] == state.notices
    assert payload["state_colors"] == cfg.STATE_COLORS
    assert 'bandY' in page and '⚠️' in page
    assert '<script src=' not in page and 'fetch(' not in page


def s11_fixture(outcome="S4确认", full=False):
    """规则 S11：构造完整时间线及覆盖前候选来源，覆盖不伪造空洞。"""
    _, bars, _ = fixture([], tail=18)
    def segment(kind, confirmed, start, end, rule, available):
        return {"type": kind, "confirmed": confirmed, "start_index": start, "end_index": end,
                "start_pivot_at": bars[start]["close_time"], "end_pivot_at": bars[end]["close_time"],
                "available_at": bars[available]["close_time"], "trigger_flags": None, "rule": rule}
    na = segment("na", None, 0, 2, "总则", 0)
    source = segment("旗子区间", False, 3, 8, "S2", 8)
    if outcome == "活候选":
        source["end_index"] = len(bars) - 1
        source["end_pivot_at"] = bars[-1]["close_time"]
        return [na, source], bars, []
    kind, confirmed, rule = {"S4确认": ("旗子区间", True, "S4"),
                             "趋势接管": ("趋势↑", None, "S5"),
                             "S6接管": ("窄区间", None, "S6")}[outcome]
    target = segment(kind, confirmed, 3 if full else 9, len(bars) - 1, rule, 12)
    return ([na, target] if full else [na, source, target]), bars, [{"source": source, "target": target}]


def test_s11_hover_four_outcomes_are_distinct(node):
    """规则 S11：实际内联悬停函数区分四结局，不把接管说成 S4 确认。"""
    import json
    import re
    import subprocess
    from tech_indicators.pa_crypto.state import build_reviewed
    from crypto_research.pa.render import render
    records = []
    for outcome in ("S4确认", "趋势接管", "S6接管", "活候选"):
        states, bars, history = s11_fixture(outcome)
        reviewed, ledger = build_reviewed(states, bars, history)
        records.extend(ledger)
    page = render(bars, [], {"market_label": "SPOT BTCUSDT 4h"}, states, [], reviewed, [], records)
    function = page.split('function resolutionText(r)', 1)[1].split('function hoverText', 1)[0]
    assert '被趋势接管（非 S4 确认）' in function and '被 S6 窄区间接管（非 S4 确认）' in function
    assert '活候选：截至数据末端仍无结局' in function and '获 S4 确认' in function
    script = "const fs=require('fs');const r=JSON.parse(fs.readFileSync(0,'utf8'));const time=t=>String(t);function resolutionText(r)" + function + ";console.log(JSON.stringify(r.map(resolutionText)));"
    process = subprocess.run([node, '-e', script], input=json.dumps(records), text=True, capture_output=True, check=True)
    text = json.loads(process.stdout)
    assert '获 S4 确认' in text[0]
    assert '被趋势接管（非 S4 确认）' in text[1]
    assert '被 S6 窄区间接管（非 S4 确认）' in text[2]
    assert '仍无结局' in text[3]


def test_s11_dual_view_payload_keeps_all_four_sources():
    """规则 S11：渲染内联保留四件套，不能用上行替换下行或审计源。"""
    import json
    import re
    from tech_indicators.pa_crypto.state import build_reviewed
    from crypto_research.pa.render import render
    states, bars, history = s11_fixture()
    reviewed, ledger = build_reviewed(states, bars, history)
    observations = [{"index": i, "available_at": b["close_time"], "type": "na", "confirmed": None}
                    for i, b in enumerate(bars)]
    page = render(bars, [], {"market_label": "SPOT BTCUSDT 4h"}, states, [], reviewed, observations, ledger)
    payload = json.loads(re.search(r'const DATA=(.*);\nconst bars=', page).group(1))
    for key, value in (("states", states), ("states_reviewed", reviewed),
                       ("state_observations", observations), ("candidate_resolutions", ledger)):
        assert payload[key] == value
    assert 'bandHeight=15,bandGap=6' in page
    assert '隐藏事后行' in page and '隐藏当时行' in page


def test_s12_three_band_render_payload_and_historical_markers():
    import json, re
    from crypto_research.pa.render import render
    bars = cache_bars('btc')[:245]
    flags, state = run_analysis(bars)
    page = render(bars, flags.flags, {"market_label": "SPOT BTCUSDT 4h"}, state.states, state.notices,
                  state.states_reviewed, state.observations, state.candidate_resolutions, [], state.realtime)
    payload = json.loads(re.search(r'const DATA=(.*);\nconst bars=', page).group(1))
    assert payload['realtime'] == state.realtime
    assert all(t in page for t in ['toggleRealtime', 'toggleReviewed', 'toggleObserved', 'realtimeY', "r.quality==='exhaustion'"])
    assert '即时方向读数，不代表结构趋势已确认' in page
    assert 'realtime[index]' in page and 'snapshot.pending_flags' in page
    assert '<script src=' not in page and 'fetch(' not in page
