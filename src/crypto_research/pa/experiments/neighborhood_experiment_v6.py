"""35/40/45真实信号重放：每币一遍前缀、三独立SignalEngine；不改上游。"""
from ._evidence import code_hashes
import argparse
from ..paths import ROOT, OUT as PA_OUT
from .run_experiment_v6 import OUT,COINS,FEE,SLIP,write,sha
from .run_experiment_ti_v01 import flag_update
from tech_indicators.pa_crypto.signals import SignalEngine
from tech_indicators.pa_crypto.ti_experiment import D3Gate
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import capital_analyze
from tech_indicators.pa_crypto.v6_checks import cost_summary
from concurrent.futures import ProcessPoolExecutor,as_completed
import json,pickle,time,os

THRESHOLDS=(35,40,45)


def replay(coin):
    source=PA_OUT / f'diagnosis3y_capital_v03/flags_{coin}.json'
    doc=json.loads(source.read_text());bars=doc['bars']
    cache=json.loads((PA_OUT / f'experiment_ti_v01/upstream_v0_{coin}.json').read_text())
    assert cache['source_hash']==sha(source) and cache['capital_equal'] and cache['changes_equal'] and cache['realtime_equal']
    expected=json.loads((PA_OUT / f'experiment_ti_v01/{coin}_V2.json').read_text())
    events={x['trigger_index']:x for x in doc['changes']};assert len(events)==len(doc['changes'])
    code = code_hashes()
    fingerprint={'source_hash':sha(source),'cache_hash':sha(PA_OUT / f'experiment_ti_v01/upstream_v0_{coin}.json'),'code':code}
    completed=OUT/f'replay_{coin}.json'
    if completed.exists():
        result=json.loads(completed.read_text());assert result['fingerprint']==fingerprint
        print(coin,'已完成，复用',flush=True);return coin
    checkpoint=OUT/f'neighbor_checkpoint_{coin}.pkl';started=time.monotonic()
    if checkpoint.exists():
        saved=pickle.loads(checkpoint.read_bytes());assert saved['fingerprint']==fingerprint
        engines,gates,live,prefix,atrs,previous,tr_sum=(saved[k] for k in ('engines','gates','live','prefix','atrs','previous','tr_sum'))
        assert prefix==bars[:len(prefix)] and len(atrs)==len(prefix)
        assert all(e._last_index==len(prefix)-1 for e in engines.values())
        print(coin,'恢复',len(prefix),flush=True)
    else:
        gates={t:D3Gate('V2',rsi_threshold=t) for t in THRESHOLDS}
        engines={t:SignalEngine(d3_gate=gates[t]) for t in THRESHOLDS}
        live={};prefix=[];atrs=[];previous=None;tr_sum=0.
    for i in range(len(prefix),len(bars)):
        prefix.append(bars[i]);previous,tr_sum=next_atr(prefix,previous,tr_sum);atrs.append(previous)
        if i in events:flag_update(live,events[i])
        flags=[live[k] for k in sorted(live)]
        for engine in engines.values():engine.step(prefix,atrs,flags,cache['states'][i],doc['realtime'][i])
        if (i+1)%250==0 or i==len(bars)-1:
            saved={'fingerprint':fingerprint,'engines':engines,'gates':gates,'live':live,
                   'prefix':prefix,'atrs':atrs,'previous':previous,'tr_sum':tr_sum}
            tmp=checkpoint.with_suffix('.tmp');tmp.write_bytes(pickle.dumps(saved,protocol=pickle.HIGHEST_PROTOCOL));os.replace(tmp,checkpoint)
        if (i+1)%1000==0:print(coin,i+1,'/6570',round(time.monotonic()-started,1),'s checkpoint',flush=True)
        if time.monotonic()-started>2300:
            print(coin,'接近40分钟；checkpoint已保存，请继续',flush=True);return None
    assert [live[k] for k in sorted(live)]==doc['flags']
    assert gates[40].records==expected['gate_records'],f'{coin}:40 gate轨迹不一致'
    assert engines[40].opportunities==expected['opportunities'],f'{coin}:40建议全集不一致'
    # 先复现40+1.0的V5a/b完整资金对象，不只比较收益。
    anchor=[]
    for variant,shift in [('V5a',True),('V5b',False)]:
        actual=capital_analyze(engines[40].opportunities,bars,doc['realtime'],atrs,
            allow_parallel=True,check_reentry_shift=shift,reentry_min_shift=1.0)
        old=json.loads((PA_OUT / f'experiment_v5_v01/{coin}_V2_{variant}.json').read_text())
        assert actual=={k:old[k] for k in actual},f'{coin}:40+1.0 {variant}不一致，停止'
        anchor.append({'variant':variant,'full_equal':True,'count':len(actual['trades'])})
    rows=[]
    base_non=[o for o in expected['opportunities'] if o['type']!='趋势回调买']
    for threshold in THRESHOLDS:
        opportunities=engines[threshold].opportunities
        assert [o for o in opportunities if o['type']!='趋势回调买']==base_non
        write(f'signals_{coin}_{threshold}.json',{'coin':coin,'threshold':threshold,
              'opportunities':opportunities,'gate_records':gates[threshold].records})
        for shift in (.5,1.,1.5):
            for variant,check in [('V5a',True),('V5b',False)]:
                capital=capital_analyze(opportunities,bars,doc['realtime'],atrs,
                    allow_parallel=True,check_reentry_shift=check,reentry_min_shift=shift)
                summary=cost_summary(capital['trades'],FEE,SLIP)
                rows.append({'coin':coin.upper(),'threshold':threshold,'shift':shift,'variant':variant,'summary':summary})
                write(f'capital_{coin}_rsi{threshold}_{variant}_shift{shift:g}.json',capital)
        v5b=[]
        for shift in (.5,1.,1.5):
            v5b.append(json.loads((OUT/f'capital_{coin}_rsi{threshold}_V5b_shift{shift:g}.json').read_text())['trades'])
        assert v5b[0]==v5b[1]==v5b[2],f'{coin}/{threshold}:V5b被无效位移参数影响'
    write(completed.name,{'coin':coin,'fingerprint':fingerprint,'anchors':anchor,'results':rows})
    print(coin,'重放及18组资金完成',round(time.monotonic()-started,1),'s',flush=True)
    return coin


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(replay,c) for c in COINS]
        done=[f.result() for f in as_completed(futures)]
    if None in done:raise SystemExit('checkpoint暂停，尚未全部完成')
    rows=[];proof=[]
    for coin in COINS:
        d=json.loads((OUT/f'replay_{coin}.json').read_text());rows.extend(d['results']);proof.append({'coin':coin,'checks':d['anchors']})
    write('neighborhood.json',rows);write('threshold40_equality.json',proof)
    print('NEIGHBORHOOD DONE',len(rows),'资金组，6锚点完整全等',flush=True)


if __name__ == "__main__":
    main()
