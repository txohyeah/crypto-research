"""定位专用：用sys.settrace隔离插桩，不修改或替换生产函数。"""
from ._evidence import INDICATORS, code_hashes
import argparse
from ..paths import ROOT, OUT as PA_OUT
import sys

import csv
import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone

from tech_indicators.pa_crypto import config as cfg
from ..data import normalize
from tech_indicators.pa_crypto.flags import candidate, review, review_replacement, validate
from tech_indicators.pa_crypto.retro import Engine


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stamp(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat()


def brief(point):
    return {k: point[k] for k in ('index', 'type', 'close', 'label') if k in point} if point else None


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = PA_OUT / 'diagnosis/data/BTCUSDT_4h.csv'
    before = {**code_hashes(), str(source.relative_to(ROOT)): digest(source)}
    with source.open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    end = max(int(r['close_time']) for r in rows) + 1
    bars = [normalize(r, end) for r in rows]
    assert len(bars) == 6570 and all(bars)
    assert all(b['open_time'] - a['open_time'] == cfg.BAR_MS for a, b in zip(bars, bars[1:]))
    import inspect
    step_lines, start_line = inspect.getsourcelines(Engine.step)
    rebuild_line = next(i for i, line in enumerate(step_lines, start_line) if "self._rebuild(" in line)
    engine, trace_log, rounds = Engine(), [], []
    trigger = None
    frozen479_at = None

    def log(file, line, event, **values):
        trace_log.append({'trigger': trigger, 'file': file, 'line': line, 'event': event, **deepcopy(values)})

    def trace(frame, event, arg):
        filename = frame.f_code.co_filename
        name, loc, line = frame.f_code.co_name, frame.f_locals, frame.f_lineno
        if filename == str(INDICATORS / 'flags.py') and name == 'candidate':
            if loc.get('index') in (481, 482, 483, 493) and event == 'return':
                log('flags.py', line, 'candidate返回', index=loc['index'], result=arg,
                    bar_count=len(loc['bars']), close=loc.get('close'), neighbors=loc.get('neighbors'), kind=loc.get('kind'))
        if filename != str(INDICATORS / 'retro.py'):
            return trace
        if name == 'step' and event == 'line' and line == rebuild_line:
            log('retro.py', line, '冻结后进入重建', start=loc['start'],
                tail=brief(loc['before'][-1]), frozen_tail=brief(engine.frozen[-1]) if engine.frozen else None)
        if name == '_rebuild' and event == 'line':
            if 'anchor_end' in loc and 'index' not in loc:
                log('retro.py', line, '循环边界', start=loc['start'], anchor_end=loc['anchor_end'],
                    range_start=max(loc['start'], loc['anchor_end']), range_stop=len(engine.bars))
            if loc.get('index') in (481, 482, 483, 493):
                point = loc.get('point')
                log('retro.py', line, '执行行', index=loc['index'], point=point,
                    tail=brief(loc['result'][-1]) if loc['result'] else None,
                    tail_frozen=bool(loc['result'] and loc['result'][-1]['index'] in loc['frozen_indices']),
                    reasons=loc.get('reasons'))
        return trace

    for index, bar in enumerate(bars):
        trigger = index
        traced = index in (476, 477, 480, 481, 482, 483, 484, 493, 494)
        rejection_start = len(engine.rejections)
        if traced:
            sys.settrace(trace)
        try:
            engine.step(bar)
        finally:
            sys.settrace(None)
        if frozen479_at is None and any(f['index'] == 479 for f in engine.frozen):
            frozen479_at = index
        if traced:
            rounds.append({'trigger': index, 'bar_count': len(engine.bars),
                'window_start': max(0, len(engine.bars) - engine.window),
                'tail': brief(engine.flags[-1]), 'frozen_tail': brief(engine.frozen[-1]),
                'flag_count': len(engine.flags),
                'candidate482': candidate(engine.bars, 482),
                'target_rejections': [deepcopy(r) for r in engine.rejections[rejection_start:]
                                      if r['candidate']['index'] in (481, 482, 483, 493)]})
    validate(engine.flags)
    tail = engine.flags[-1]
    target = candidate(bars, 493)
    rejected493 = [r for r in engine.rejections if r['trigger_index'] == 494 and r['candidate']['index'] == 493]
    assert candidate(bars, 482)['type'] == 'H'
    assert bars[482]['low'] == 39484.19 and bars[482]['close'] == 40084.88
    assert rejected493 and rejected493[0]['reasons'] == ['交替约束']
    assert review_replacement(engine.flags[-2], tail, target, engine.atrs[494]) == []
    after = {**code_hashes(), str(source.relative_to(ROOT)): digest(source)}
    assert before == after
    target_rejections = [r for r in engine.rejections if r['candidate']['index'] == 482]
    hypothetical = {'index': 482, 'type': 'L', 'close': bars[482]['low']}
    result = {'input': {'path': str(source.relative_to(ROOT)), 'sha256': digest(source), 'bars': len(bars),
        'first_open_utc': stamp(bars[0]['open_time']), 'last_open_utc': stamp(bars[-1]['open_time']), 'gap_count': 0},
        'index_mapping': [{'index': i, 'open_utc': stamp(bars[i]['open_time']), **bars[i]} for i in range(473, 495)],
        'rounds': rounds, 'trace': trace_log,
        'candidate482_summary': {'actual': candidate(bars, 482), 'hypothetical_low_candidate': hypothetical,
            'atr483': engine.atrs[483], 'hypothetical_review': review(tail, hypothetical, engine.atrs[483]),
            'rejection_count': len(target_rejections), 'first_rejection': target_rejections[0] if target_rejections else None,
            'has_L39484_rejection': any(r['candidate']['type'] == 'L' and r['candidate']['close'] == bars[482]['low'] for r in engine.rejections)},
        'frozen_branch': {'tail': tail, 'frozen479_at': frozen479_at, 'candidate': target,
            'confirmation_index': 494, 'atr494': engine.atrs[494], 'replacement_review_if_unfrozen': [], 'actual': rejected493[0]},
        'final': {'flag_count': len(engine.flags), 'frozen_count': len(engine.frozen), 'last_change_trigger': engine.changes[-1]['trigger_index']},
        'production_and_input_unchanged': before == after, 'sha256_before': before, 'sha256_after': after}
    destination = PA_OUT / 'diagnosis3y/flag-candidate-trace.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    for row in rounds:
        if row['trigger'] in (481, 482, 483, 484):
            print(json.dumps(row, ensure_ascii=False))
    print('idx482 close=', bars[482]['close'], 'low=', bars[482]['low'], 'ATR483=', engine.atrs[483])
    print('冻结分支：', json.dumps(result['frozen_branch'], ensure_ascii=False))
    print('最终：', result['final'], '生产源码与输入SHA-256一致：', before == after)
    print('隔离插桩日志：', destination.relative_to(ROOT))


if __name__ == "__main__":
    main()
