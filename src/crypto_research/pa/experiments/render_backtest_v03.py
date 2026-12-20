"""只读组装BTC冻结回测结果；仅复用ATR与资金核算，不运行旗子/状态/信号。"""
from ..paths import ROOT, OUT as PA_OUT
from copy import deepcopy
from collections import Counter
from datetime import datetime, timezone
import hashlib
import argparse
import json
from ..render_review import load_dataset
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import capital_analyze
from ..render import render_v2


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc(value):
    return '未平仓' if value is None else datetime.fromtimestamp(value / 1000, timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-dir', default=PA_OUT / 'diagnosis3y_capital_v03')
    args = parser.parse_args()
    source = ROOT / args.source_dir
    paths = [source / 'flags_btc.json', source / 'backtest_btc.json']
    hashes = {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p): sha(p) for p in paths}
    doc, result = [json.loads(p.read_text()) for p in paths]
    dataset = load_dataset('btc')
    for p in dataset['audit_sources']:
        hashes[str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)] = sha(p)
    bars, trades = doc['bars'], result['trades']
    opportunities = deepcopy(doc['opportunities'])
    buys = [o for o in opportunities if o['direction'] == '多']
    key = lambda o: (o['index'], o['type'])
    lookup = {key(t): t for t in trades}
    assert len(lookup) == len(trades) == 223
    assert len({key(o) for o in buys}) == len(buys) == 223
    assert set(lookup) == {key(o) for o in buys}
    assert len(opportunities) == 571 and len(bars) == 6570 and len(doc['flags']) == 607
    for o in buys:
        t = lookup[key(o)]
        assert o['available_at'] == t['available_at']
        assert o['entry_ref'] == t['entry'] and o['stop'] == t['stop']
        o.update(trade_status=t['status'], trade_r=t['r'], exit_index=t['exit_index'],
                 exit_at=t['exit_at'], exit_price=t['exit_price'], ambiguous=t['ambiguous'])
        gain = '未结算' if t['r'] is None else f"{t['r']:+.1f}R"
        o['reason'] += f"\n回测：{t['status']} {gain}，exit #{t['exit_index'] if t['exit_index'] is not None else '—'} {utc(t['exit_at'])}，ambiguous={t['ambiguous']}"
    # 与逐根重放一致：首百根初始化，其后Wilder递推；不实例化任何管线引擎。
    prefix, atrs, previous, tr_sum = [], [], None, 0.0
    for bar in bars:
        prefix.append(bar)
        previous, tr_sum = next_atr(prefix, previous, tr_sum)
        atrs.append(previous)
    capital = capital_analyze(doc['opportunities'], bars, doc['realtime'], atrs)
    decisions = capital['capital_decisions']
    assert len(decisions) == 223 and {key(d) for d in decisions} == set(lookup)
    if 'capital' in result:
        assert capital == result['capital'], '图中资金核算须与新版落盘组合逐条一致'
    for k in ('states', 'states_reviewed', 'state_observations', 'candidate_resolutions', 'notices'):
        dataset[k] = doc.get(k, [])
    dataset['meta']['source'] = str(paths[0].relative_to(ROOT)) if paths[0].is_relative_to(ROOT) else str(paths[0])
    dataset['opportunities'], dataset['capital_decisions'] = opportunities, decisions
    first = min(o['index'] for o in buys)
    label = '真实回测 · BTC 三年 2023-11~2026-11 · 223 笔'
    operation_count = sum(o.get('context') == 'operation' for o in opportunities)
    observation_count = sum(o.get('context') == 'observation' for o in opportunities)
    if operation_count or observation_count:
        label += f' · 操作提示 {operation_count} / 结构观察 {observation_count}'
    dataset['meta'].update(signals_default=True, review_label=label,
                           initial_view={'start': max(0, first - 30), 'count': 120})
    channels = {k: dataset[k] for k in ('states', 'states_reviewed', 'state_observations', 'realtime',
                'candidate_resolutions', 'notices', 'opportunities', 'capital_decisions')}
    page = render_v2(bars, doc['flags'], dataset['meta'], old_flags=dataset['old_flags'],
                     narratives=dataset['narratives'], **channels)
    assert label in page
    size = len(page.encode('utf-8'))
    assert size < 5_000_000, size
    assert all(sha(ROOT / p) == h for p, h in hashes.items())
    out = PA_OUT / 'flags_v03/review_v3_btc_backtest.html'
    out.parent.mkdir(parents=True, exist_ok=True)
    archive = out.with_name('review_v3_btc_backtest_before_capital_v03.html')
    if out.exists() and not archive.exists():
        archive.write_bytes(out.read_bytes())
        old_validation = out.with_suffix('.validation.json')
        if old_validation.exists():
            archive.with_suffix('.validation.json').write_bytes(old_validation.read_bytes())
    out.write_text(page)
    assert all(sha(ROOT / p) == h for p, h in hashes.items())
    proof = {'all_passed': True, 'bars': len(bars), 'flags': len(doc['flags']),
             'opportunities': len(opportunities), 'buys': len(buys), 'sells': len(opportunities) - len(buys),
             'sell_contexts': dict(Counter(o.get('context', 'legacy') for o in opportunities if o['direction'] != '多')),
             'trades': len(trades), 'matched': len(buys), 'duplicate_keys': 0,
             'trade_status': dict(Counter(t['status'] for t in trades)),
             'capital_decisions': len(decisions), 'capital_status': dict(Counter(d['status'] for d in decisions)),
             'capital_block_reasons': dict(Counter(d['reason'] for d in decisions if d['status'] == 'blocked')),
             'input_sha256': hashes, 'inputs_unchanged': True, 'logic_replayed': False,
             'capital_recomputed': True, 'html_bytes': size, 'html_under_5mb': True,
             'sample_hover': buys[0]['reason'], 'output': str(out.relative_to(ROOT))}
    out.with_suffix('.validation.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps(proof, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
