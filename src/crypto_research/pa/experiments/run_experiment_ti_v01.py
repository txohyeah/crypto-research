"""D3预注册实验：V0真实上游逐根重放并逐笔核对后，才准运行三种注入变体。"""
from ._evidence import evidence_path, required_json
from ..paths import ROOT, OUT as PA_OUT
import argparse,json,hashlib,time,pickle,os
from concurrent.futures import ProcessPoolExecutor,as_completed
from copy import deepcopy
from collections import Counter
from datetime import datetime,timezone
from tech_indicators.pa_crypto.retro import Engine
from tech_indicators.pa_crypto.state import StateEngine
from tech_indicators.pa_crypto.signals import SignalEngine
from tech_indicators.pa_crypto.flags import next_atr,validate
from tech_indicators.pa_crypto.backtest import analyze,capital_analyze,summarize
from tech_indicators.pa_crypto.ti_experiment import D3Gate

SOURCE=PA_OUT / 'diagnosis3y_capital_v03';OUT=PA_OUT / 'experiment_ti_v01'
COINS=('btc','eth','sol','ar')


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():return {str(p.relative_to(ROOT)):sha(p) for p in sorted(SOURCE.rglob('*')) if p.is_file()}


def check_hashes():
    baseline=required_json(OUT/'baseline_sha256.json')
    assert len(baseline)==11 and sources()==baseline,'受保护目录SHA-256变化'
    return baseline


def check_preregistered_code():
    """检查gate、旗子、状态、回测及参数代码与预注册哈希一致。"""
    expected=required_json(OUT/'pre_registration.json')['code_sha256']
    for name,digest in expected.items():
        assert sha(evidence_path(name))==digest, f'预注册代码发生变化：{name}'
    return expected


def inputs(coin):
    doc=json.loads((SOURCE/f'flags_{coin}.json').read_text())
    bt=json.loads((SOURCE/f'backtest_{coin}.json').read_text())
    assert doc['symbol']==coin.upper()+'USDT' and len(doc['bars'])==len(doc['realtime'])==len(doc['state_observations'])
    return doc,bt


def key(item):return item['index'],item['type']


def stats(trades):
    s=summarize(trades)
    s['total_r']=sum(t['r'] for t in trades if t['r'] is not None)
    passed=[t for t in trades if t['passed_gate']]
    s['passed_gate_count']=len(passed)
    s['passed_gate_expectancy_r']=summarize(passed)['expectancy_r']
    return s


def report_analysis(trades,bars):
    """只聚合已有simulate/analyze交易，不另写退出或资金规则。"""
    d3=[t for t in trades if t['type']=='趋势回调买']
    result={'all_buy_types':stats(trades),'d3':stats(d3),'yearly':{},'all_buy_yearly':{}}
    for year in (2023,2024,2025,2026):
        rows=[t for t in d3 if datetime.fromtimestamp(bars[t['index']]['open_time']/1000,timezone.utc).year==year]
        result['yearly'][str(year)]=stats(rows)
        result['all_buy_yearly'][str(year)]=stats([t for t in trades if datetime.fromtimestamp(bars[t['index']]['open_time']/1000,timezone.utc).year==year])
    return result


def compare_trades(actual,expected,coin):
    """V0全买点逐笔：索引、类型、入场、止损、R及条数严格相等。"""
    if len(actual)!=len(expected):
        raise AssertionError(f'{coin}: V0交易笔数不一致 actual={len(actual)} expected={len(expected)}')
    am={key(t):t for t in actual};em={key(t):t for t in expected}
    if len(am)!=len(actual) or len(em)!=len(expected) or am.keys()!=em.keys():
        raise AssertionError(f'{coin}: V0交易主键缺失/重复：仅实际{list(am.keys()-em.keys())[:10]}，仅基线{list(em.keys()-am.keys())[:10]}')
    fields=('index','type','entry','stop','r')
    diffs=[{'key':k,'field':f,'actual':am[k].get(f),'expected':em[k].get(f)} for k in em for f in fields if am[k].get(f)!=em[k].get(f)]
    if diffs:
        write(OUT/f'v0_mismatch_{coin}.json',{'count':len(diffs),'examples':diffs[:100]})
        raise AssertionError(f'{coin}: V0逐笔有{len(diffs)}项不一致，已落差异')
    return {'coin':coin.upper(),'count':len(actual),'fields':list(fields),'identical':True}


def run_v0(coin):
    """实跑现有旗子→状态/S12→SignalEngine；保存同一因果上游上下文供变体复用。"""
    doc,baseline=inputs(coin);bars=doc['bars'];start=time.monotonic()
    source_hash=sha(SOURCE/f'flags_{coin}.json');backtest_hash=sha(SOURCE/f'backtest_{coin}.json')
    result_path=OUT/f'{coin}_V0.json';cache_path=OUT/f'upstream_v0_{coin}.json'
    if result_path.exists() and cache_path.exists():
        result=json.loads(result_path.read_text());cache=json.loads(cache_path.read_text())
        assert cache['source_hash']==source_hash and cache['backtest_hash']==backtest_hash
        assert len(cache['states'])==len(bars) and cache['capital_equal'] is True
        comparison=compare_trades(result['backtest']['trades'],baseline['trades'],coin)
        assert result['capital']==baseline['capital']
        print(f'V0 {coin.upper()} 已完成且逐笔核对，直接复用',flush=True)
        return comparison
    old_events=doc['changes'];ckpt=OUT/f'checkpoint_v0_{coin}.pkl'
    if ckpt.exists():
        with ckpt.open('rb') as f: saved=pickle.load(f)
        assert saved['source_hash']==source_hash and saved['backtest_hash']==backtest_hash
        assert saved['code_sha256']==required_json(OUT/'pre_registration.json')['code_sha256']
        for name,digest in saved['code_sha256'].items():assert sha(evidence_path(name))==digest
        engine,state,signal,states,change_cursor=(saved[k] for k in ('engine','state','signal','states','change_cursor'))
        offset=len(engine.bars)
        assert engine.bars==bars[:offset] and len(engine.atrs)==len(state.observations)==len(state.realtime)==len(states)==offset
        assert len(engine.changes)==change_cursor and signal._last_index==offset-1 and len(signal._ema)==offset
        if offset:
            assert signal._previous_state==states[-1]
            assert state.observations[-1]==doc['state_observations'][offset-1] and state.realtime[-1]==doc['realtime'][offset-1]
        print(f'V0 {coin.upper()} 从已验证检查点 {offset}/{len(bars)} 继续',flush=True)
    else:
        engine=Engine(shallow=True);state=StateEngine();signal=SignalEngine();change_cursor=0;states=[];offset=0
    for i in range(offset,len(bars)):
        bar=bars[i]
        oldlen=len(engine.changes);engine.step(bar)
        for event in engine.changes[oldlen:]:
            if change_cursor>=len(old_events) or event!=old_events[change_cursor]:
                raise AssertionError(f'{coin}: 旗子修改记录在idx{i}与基线不一致')
            change_cursor+=1
        if change_cursor<len(old_events) and old_events[change_cursor]['trigger_index']<=i:
            raise AssertionError(f'{coin}: 缺少基线旗子修改记录 idx{i}')
        state.update(engine.flags,engine.bars,engine.atrs,engine.frozen)
        if state.observations[-1]!=doc['state_observations'][i]:
            raise AssertionError(f'{coin}: 状态观察在idx{i}不一致')
        if state.realtime[-1]!=doc['realtime'][i]:
            raise AssertionError(f'{coin}: S12在idx{i}不一致')
        states.append(deepcopy(state.states[-1]))
        signal.step(engine.bars,engine.atrs,engine.flags,state.states[-1],state.realtime[-1])
        if (i+1)%250==0:
            saved={'source_hash':source_hash,'backtest_hash':backtest_hash,
                   'code_sha256':required_json(OUT/'pre_registration.json')['code_sha256'],
                   'engine':engine,'state':state,'signal':signal,'states':states,'change_cursor':change_cursor}
            tmp=ckpt.with_suffix('.tmp')
            with tmp.open('wb') as f:pickle.dump(saved,f,protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp,ckpt)
        if (i+1)%500==0:print(f'V0 {coin.upper()} {i+1}/{len(bars)} 用时{time.monotonic()-start:.0f}s（检查点已保存）',flush=True)
    assert change_cursor==len(old_events) and engine.flags==doc['flags']
    validate(engine.flags);signal.validate(engine.bars)
    generated=analyze(signal.opportunities,engine.bars)
    comparison=compare_trades(generated['trades'],baseline['trades'],coin)
    capital=capital_analyze(signal.opportunities,engine.bars,state.realtime,engine.atrs)
    assert capital==baseline['capital'],f'{coin}: V0资金账不一致'
    # 变体复用的输入来自实际V0逐根计算，flags由逐条已核对的changes按时还原。
    cache={'states':states,'source_hash':sha(SOURCE/f'flags_{coin}.json'),
           'backtest_hash':sha(SOURCE/f'backtest_{coin}.json'),
           'changes_equal':True,'realtime_equal':True,'observations_equal':True,
           'final_flags_equal':True,'all_trades_equal':comparison,'capital_equal':True}
    write(OUT/f'upstream_v0_{coin}.json',cache)
    result={'coin':coin.upper(),'variant':'V0','comparison':comparison,
            'analysis':report_analysis(generated['trades'],bars),'capital_analysis':report_analysis(capital['trades'],bars),'backtest':generated,'capital':capital}
    write(OUT/f'{coin}_V0.json',result)
    print(f'V0 {coin.upper()} 逐笔{comparison["count"]}条全等，资金账全等；用时{time.monotonic()-start:.0f}s',flush=True)
    return comparison


def flag_update(live,event):
    for old in event['before']:
        assert live.get(old['index'])==old
        del live[old['index']]
    for point in event['after']:
        assert point['index'] not in live
        live[point['index']]=point


def gate_summary(records,variant):
    evaluated=len(records);denied=[r for r in records if not r['allowed']]
    invalid=[r for r in records if r['position']['valid'] is False]
    invalid_blocked=[r for r in denied if not r['position']['valid'] and variant in ('V1','V3')]
    return {'evaluations':evaluated,'passed':evaluated-len(denied),'blocked':len(denied),
            'blocked_ratio':len(denied)/evaluated if evaluated else None,
            'no_valid_line':len(invalid) if variant in ('V1','V3') else None,
            'no_valid_line_ratio':len(invalid)/evaluated if evaluated and variant in ('V1','V3') else None,
            'blocked_by_no_valid_line':len(invalid_blocked) if variant in ('V1','V3') else None,
            'blocked_by_no_valid_line_ratio':len(invalid_blocked)/evaluated if evaluated and variant in ('V1','V3') else None,
            'line_invalid_reasons':dict(Counter(r['position']['reason'] for r in invalid)),
            'blocked_by_position_including_invalid':sum(not r['position']['pass'] for r in denied) if variant in ('V1','V3') else None,
            'blocked_by_timing':sum(not r['cross40'] for r in denied) if variant in ('V2','V3') else None,
            'denominator':'待命且强收盘的gate评估次数；同一接触可反复评估，非独立交易数'}


def run_variants(coin):
    """同一V0因果上游快照逐根喂入三个独立SignalEngine，复用原回测与资金账。"""
    doc,baseline=inputs(coin);bars=doc['bars'];cache=json.loads((OUT/f'upstream_v0_{coin}.json').read_text())
    assert cache['source_hash']==sha(SOURCE/f'flags_{coin}.json') and cache['backtest_hash']==sha(SOURCE/f'backtest_{coin}.json')
    assert all(cache[k] is True for k in ('changes_equal','realtime_equal','observations_equal','final_flags_equal','capital_equal'))
    assert cache['all_trades_equal']['identical'] and len(cache['states'])==len(bars)
    done=set()
    for v in ('V1','V2','V3'):
        path=OUT/f'{coin}_{v}.json'
        if path.exists():
            row=json.loads(path.read_text());assert row['coin']==coin.upper() and row['variant']==v
            assert row['source_hash']==cache['source_hash'] and row['backtest_hash']==cache['backtest_hash']
            done.add(v)
    if len(done)==3:
        print(f'变体 {coin.upper()} 已完成，直接复用',flush=True);return coin
    if done:print(f'变体 {coin.upper()} 复用已完成：{sorted(done)}',flush=True)
    events={event['trigger_index']:event for event in doc['changes']};assert len(events)==len(doc['changes'])
    ckpt=OUT/f'checkpoint_variants_{coin}.pkl';start=time.monotonic()
    if ckpt.exists():
        with ckpt.open('rb') as f:saved=pickle.load(f)
        assert saved['source_hash']==cache['source_hash'] and saved['backtest_hash']==cache['backtest_hash']
        assert saved['code_sha256']==required_json(OUT/'pre_registration.json')['code_sha256']
        for name,digest in saved['code_sha256'].items():assert sha(evidence_path(name))==digest
        gates,signals,live,prefix,atrs,prev,tr_sum=(saved[k] for k in ('gates','signals','live','prefix','atrs','prev','tr_sum'))
        offset=len(prefix);assert prefix==bars[:offset] and len(atrs)==offset
        assert all((v in done or (signals[v]._last_index==offset-1 and len(signals[v]._ema)==offset)) and signals[v]._d3_gate is gates[v] for v in gates)
        if offset:
            assert all(v in done or signals[v]._previous_state==cache['states'][offset-1] for v in gates)
        print(f'变体 {coin.upper()} 从已验证检查点 {offset}/{len(bars)} 继续',flush=True)
    else:
        gates={v:D3Gate(v) for v in ('V1','V2','V3')}
        signals={v:SignalEngine(d3_gate=gates[v]) for v in gates}
        live={};prefix=[];atrs=[];prev=None;tr_sum=0.;offset=0
    for i in range(offset,len(bars)):
        bar=bars[i]
        prefix.append(bar);prev,tr_sum=next_atr(prefix,prev,tr_sum);atrs.append(prev)
        if i in events:flag_update(live,events[i])
        flags=[live[k] for k in sorted(live)]
        for v,engine in signals.items():
            if v not in done:engine.step(prefix,atrs,flags,cache['states'][i],doc['realtime'][i])
        if (i+1)%500==0:
            saved={'source_hash':cache['source_hash'],'backtest_hash':cache['backtest_hash'],
                   'code_sha256':required_json(OUT/'pre_registration.json')['code_sha256'],
                   'gates':gates,'signals':signals,'live':live,'prefix':prefix,'atrs':atrs,'prev':prev,'tr_sum':tr_sum}
            tmp=ckpt.with_suffix('.tmp')
            with tmp.open('wb') as f:pickle.dump(saved,f,protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp,ckpt)
        if (i+1)%1000==0:print(f'变体 {coin.upper()} {i+1}/{len(bars)} 用时{time.monotonic()-start:.0f}s（检查点已保存）',flush=True)
    assert [live[k] for k in sorted(live)]==doc['flags']
    for v,engine in signals.items():
        if v in done:continue
        engine.validate(bars)
        backtest=analyze(engine.opportunities,bars)
        capital=capital_analyze(engine.opportunities,bars,doc['realtime'],atrs)
        row={'coin':coin.upper(),'variant':v,'source_hash':cache['source_hash'],'backtest_hash':cache['backtest_hash'],
             'analysis':report_analysis(backtest['trades'],bars),'capital_analysis':report_analysis(capital['trades'],bars),
             'gate_summary':gate_summary(gates[v].records,v),'gate_records':gates[v].records,
             'opportunities':engine.opportunities,'backtest':backtest,'capital':capital}
        write(OUT/f'{coin}_{v}.json',row)
    print(f'变体 {coin.upper()} 完成；用时{time.monotonic()-start:.0f}s',flush=True)
    return coin


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=('v0','variants'),required=True)
    parser.add_argument('--workers',type=int,default=2);args=parser.parse_args()
    assert 1<=args.workers<=2
    check_hashes();check_preregistered_code()
    if args.phase=='variants':
        marker=OUT/'v0_all_equal.json'
        assert marker.exists(),'V0未全部逐笔对齐，禁止启动变体'
        report=json.loads(marker.read_text());assert report['all_identical'] and set(report['coins'])=={c.upper() for c in COINS}
        assert report['sha256']==check_hashes()
    worker=run_v0 if args.phase=='v0' else run_variants
    result=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending={pool.submit(worker,c):c for c in COINS}
        for future in as_completed(pending):result.append(future.result())
    baseline=check_hashes();check_preregistered_code()
    if args.phase=='v0':
        assert len(result)==4 and all(r['identical'] for r in result)
        write(OUT/'v0_all_equal.json',{'all_identical':True,'coins':[r['coin'] for r in result],
              'comparisons':result,'sha256':baseline})
    print('阶段完成',args.phase,'受保护11文件SHA-256逐一不变',flush=True)


if __name__ == "__main__":
    main()
