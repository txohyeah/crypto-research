"""V5预注册资金后处理：复用capital_analyze，不生成信号、不改上一轮证据。"""
from ._evidence import evidence_path, required_json
from ..paths import ROOT, OUT as PA_OUT
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from tech_indicators.pa_crypto.backtest import capital_analyze, summarize
from tech_indicators.pa_crypto.flags import next_atr

OUT = PA_OUT / 'experiment_v5_v01'
TI = PA_OUT / 'experiment_ti_v01'
SOURCE = PA_OUT / 'diagnosis3y_capital_v03'
COINS = ('btc', 'eth', 'sol', 'ar')
D3 = '趋势回调买'


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def inputs(coin, flow):
    source = json.loads((SOURCE / f'flags_{coin}.json').read_text())
    old = json.loads((TI / f'{coin}_{flow}.json').read_text())
    opportunities = old.get('opportunities', source['opportunities'])
    bars, atrs, previous, tr_sum = source['bars'], [], None, 0
    for i in range(len(bars)):
        previous, tr_sum = next_atr(bars[:i+1], previous, tr_sum)
        atrs.append(previous)
    for o in opportunities:
        if o['direction'] == '多':
            assert atrs[o['index']] == o['evidence']['atr100'], '冻结ATR与原next_atr不一致'
    return opportunities, bars, source['realtime'], atrs, old


def concurrency(trades, count, visible_indices=None):
    """只统计已有交易区间；先出场后入场，同根释放不算并发。"""
    starts, ends = {}, {}
    for t in trades:
        starts.setdefault(t['index'], []).append(t['type'])
        if t['exit_index'] is not None:
            ends.setdefault(t['exit_index'], []).append(t['type'])
    current, peaks, total = Counter(), Counter(), 0
    for i in range(count):
        current.subtract(ends.get(i, []))
        current.update(starts.get(i, []))
        if visible_indices is not None and i not in visible_indices:
            continue
        total = max(total, sum(current.values()))
        for kind, n in current.items():
            peaks[kind] = max(peaks[kind], n)
    return {'peak_total': total, 'peak_d3': peaks[D3],
            'peak_by_type': {kind: peaks[kind] for kind in ('趋势回调买', '三属性叠加突破', '普通突破跟进')}}


def stats(trades, count):
    s = summarize(trades)
    d3 = [t for t in trades if t['type'] == D3]
    other = [t for t in trades if t['type'] != D3]
    s.update(total_r=sum(t['r'] or 0 for t in trades), d3_count=len(d3),
             d3_total_r=sum(t['r'] or 0 for t in d3), non_d3_count=len(other),
             non_d3_total_r=sum(t['r'] or 0 for t in other), concurrency=concurrency(trades, count))
    return s


def verify_hashes():
    before = required_json(OUT / 'baseline_sha256.json')
    rows = []
    for name, digest in before.items():
        if name == 'tech_indicators/pa_crypto/backtest.py':
            continue
        after = hashlib.sha256(evidence_path(name).read_bytes()).hexdigest()
        rows.append({'file': name, 'before': digest, 'after': after, 'identical': digest == after})
    original_names = {n for n in before if n.startswith('output/pa/diagnosis3y_capital_v03/')}
    current_names = {str(p.relative_to(ROOT)) for p in SOURCE.rglob('*.json')}
    ti_names = {n for n in before if n.startswith('output/pa/experiment_ti_v01/')}
    assert original_names == current_names
    assert ti_names == {str(p.relative_to(ROOT)) for p in TI.rglob('*') if p.is_file()}
    write('sha256_comparison.json', rows)
    assert all(row['identical'] for row in rows), '保护文件发生变化'
    return rows


def run(default_only=False):
    verify_hashes()
    proof, contexts = [], {}
    # 所有默认结果全等后，才运行任何实验变体。
    for coin in COINS:
        for flow in ('V0', 'V2'):
            opps, bars, realtime, atrs, old = inputs(coin, flow)
            actual = capital_analyze(opps, bars, realtime, atrs)
            equal = {name: actual[name] == old['capital'][name]
                     for name in ('trades', 'capital_decisions', 'total', 'by_type', 'by_gate')}
            proof.append({'coin': coin, 'flow': flow, 'count': len(actual['trades']),
                          'checks': equal, 'complete_equal': actual == old['capital']})
            write('default_equality.json', proof)
            assert actual == old['capital'], f'默认路径不一致：{coin}/{flow} {equal}'
            contexts[coin, flow] = (opps, bars, realtime, atrs, old)
            print('DEFAULT 全等', coin, flow, len(actual['trades']), flush=True)
    if default_only:
        verify_hashes()
        return
    results, checks = [], []
    for (coin, flow), (opps, bars, realtime, atrs, old) in contexts.items():
        for variant, shift in (('baseline', None), ('V5a', True), ('V5b', False)):
            capital = old['capital'] if shift is None else capital_analyze(
                opps, bars, realtime, atrs, allow_parallel=True, check_reentry_shift=shift)
            summary = stats(capital['trades'], len(bars))
            if shift is not None:
                assert summary['concurrency'] == capital['concurrency']
                write(f'{coin}_{flow}_{variant}.json', dict(capital, coin=coin.upper(),
                      opportunity_flow=flow, variant=variant, summary=summary))
            yearly = {}
            for year in (2023, 2024, 2025, 2026):
                visible_indices = {i for i, bar in enumerate(bars) if datetime.fromtimestamp(
                    bar['open_time']/1000, timezone.utc).year == year}
                trades = [t for t in capital['trades'] if datetime.fromtimestamp(
                    bars[t['index']]['open_time']/1000, timezone.utc).year == year]
                yearly[str(year)] = stats(trades, len(bars))
                # 年度成绩按入场年归组；年度敞口按该年实际在场计算，包含上年带入。
                yearly[str(year)]['concurrency'] = concurrency(capital['trades'], len(bars), visible_indices)
            results.append({'coin': coin.upper(), 'flow': flow, 'variant': variant,
                            'summary': summary, 'yearly': yearly})
            print(coin, flow, variant, summary['count'], summary['d3_count'], summary['total_r'], summary['concurrency'], flush=True)
        a, b, c = results[-3:]
        independent = [t for t in old['backtest']['trades'] if t['type'] == D3]
        check = {'coin': coin, 'flow': flow, 'baseline': a['summary']['d3_count'],
                 'V5a': b['summary']['d3_count'], 'V5b': c['summary']['d3_count'],
                 'independent': len(independent)}
        checks.append(check)
        write('acceptance.json', checks)
        assert a['summary']['d3_count'] < b['summary']['d3_count'] < c['summary']['d3_count'], check
        # 强于10%容差：全量交易（不只D3）与原独立回测完整逐笔相等。
        assert capital['trades'] == old['backtest']['trades'], f'V5b与独立回测不等 {coin}/{flow}'
        write('summary.json', results)
    verify_hashes()
    print('ALL ACCEPTANCE PASSED', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--default-only', action='store_true')
    args = parser.parse_args()
    run(args.default_only)


if __name__ == "__main__":
    main()
