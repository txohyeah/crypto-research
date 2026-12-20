"""全币种参考版：冻结机会流、BNB因果重放与只读资金组装。"""
from ._evidence import code_hashes, evidence_path, required_json
from ..paths import ROOT, OUT as PA_OUT
import json,hashlib,argparse,pickle,time,os
from decimal import Decimal
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import capital_analyze,analyze
from tech_indicators.pa_crypto.v6_checks import cost_summary,cost_trade

OUT=PA_OUT / 'all_coins_v01'
SOURCE=PA_OUT / 'diagnosis3y_capital_v03'
COINS=('btc','eth','sol','ar','bnb')
MODES=('original','V5a','V5b')


def write(name,value):
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')


def read(path):return json.loads(path.read_text())


def hashes():
    rows=[]
    for name,digest in required_json(OUT/'baseline_sha256.json').items():
        after=hashlib.sha256(evidence_path(name).read_bytes()).hexdigest()
        rows.append({'file':name,'before':digest,'after':after,'identical':digest==after})
    assert all(r['identical'] for r in rows),'已有证据或代码改变'
    for folder in ('output/pa/experiment_v5_v01','output/pa/experiment_v6_check','output/pa/experiment_ti_v01','output/pa/diagnosis3y_capital_v03'):
        assert {r['file'] for r in rows if r['file'].startswith(folder+'/')}=={str(p.relative_to(ROOT)) for p in (ROOT/folder).rglob('*') if p.is_file()}
    write('sha256_comparison.json',rows)
    return rows


def atrs_for(bars):
    prefix=[];atrs=[];previous=None;tr_sum=0.
    for b in bars:
        prefix.append(b);previous,tr_sum=next_atr(prefix,previous,tr_sum);atrs.append(previous)
    return atrs


def opportunities(coin,flow):
    if coin=='bnb':return read(OUT/f'bnb_{flow}_signals.json')['opportunities']
    doc=read(PA_OUT / f'experiment_ti_v01/{coin}_{flow}.json')
    return doc.get('opportunities',read(SOURCE/f'flags_{coin}.json')['opportunities'])


def capital(opps,doc,atrs,mode):
    return capital_analyze(opps,doc['bars'],doc['realtime'],atrs,
        allow_parallel=mode!='original',check_reentry_shift=mode!='V5b')


def make_books(coins):
    proofs=[]
    if (OUT/'four_coin_equality.json').exists():proofs=read(OUT/'four_coin_equality.json')
    old_costs=read(PA_OUT / 'experiment_v6_check/cost_results.json')
    for coin in coins:
        doc=read(SOURCE/f'flags_{coin}.json');atrs=atrs_for(doc['bars'])
        for flow in ('V0','V2'):
            opps=opportunities(coin,flow)
            for mode in MODES:
                actual=capital(opps,doc,atrs,mode)
                costs=[cost_summary(actual['trades'],fee,slip) for fee in (.0003,.0005,.001,.0015) for slip in (0,.0002)]
                if coin!='bnb':
                    if mode=='original':expected=read(PA_OUT / f'experiment_ti_v01/{coin}_{flow}.json')['capital']
                    else:
                        old=read(PA_OUT / f'experiment_v5_v01/{coin}_{flow}_{mode}.json')
                        expected={k:old[k] for k in actual}
                    assert actual==expected,f'{coin}/{flow}/{mode}:资金账不等，停止'
                    assert costs==[cost_summary(expected['trades'],fee,slip) for fee in (.0003,.0005,.001,.0015) for slip in (0,.0002)]
                    direct=[]
                    if coin in ('btc','eth','sol') and flow=='V2':
                        for row in costs:
                            old=next(r for r in old_costs if r['variant']==('baseline' if mode=='original' else mode) and r['coin']==coin.upper() and r['year']=='ALL' and r['fee']==row['fee'] and r['slip']==row['slip'])
                            assert row=={k:old[k] for k in row},f'{coin}/{mode}:V6成本不等'
                        direct.append('V6八档成本完整汇总全等')
                    else:direct.append('既有V5交易逐条相等；同公式逐笔扣后全等（无旧V6对照）')
                    for t in actual['trades']:
                        if t['r'] is None:continue
                        e,x,s=(Decimal(str(t[k])) for k in ('entry','exit_price','stop'))
                        assert abs(float(Decimal(str(t['r']))-Decimal('.0012')*(e+x)/(e-s))-cost_trade(t,.001,.0002)['net_r'])<1e-12
                    proof={'coin':coin,'flow':flow,'mode':mode,'trades':len(actual['trades']),
                           'complete_capital_equal':True,'all_costs_equal':True,'evidence':direct}
                    proofs=[p for p in proofs if (p['coin'],p['flow'],p['mode'])!=(coin,flow,mode)]+[proof]
                    write('four_coin_equality.json',proofs)
                write(f'ledgers/{coin}_{flow}_{mode}.json',dict(actual,coin=coin.upper(),flow=flow,capital_mode=mode,costs=costs))
                print('BOOK',coin,flow,mode,len(actual['trades']),flush=True)
    hashes()


def replay_bnb():
    from copy import deepcopy
    from tech_indicators.pa_crypto.state import StateEngine
    from tech_indicators.pa_crypto.signals import SignalEngine
    from tech_indicators.pa_crypto.ti_experiment import D3Gate
    from .run_experiment_ti_v01 import flag_update
    doc=read(SOURCE/'flags_bnb.json');bars=doc['bars']
    fingerprint = code_hashes()
    fingerprint['source']=hashlib.sha256((SOURCE/'flags_bnb.json').read_bytes()).hexdigest()
    marker=OUT/'bnb_replay_validation.json'
    if marker.exists():
        assert read(marker)['fingerprint']==fingerprint
        print('BNB已完成，复用',flush=True);return
    checkpoint=OUT/'bnb_checkpoint.pkl';start=time.monotonic()
    events={e['trigger_index']:e for e in doc['changes']};assert len(events)==len(doc['changes'])==80
    if checkpoint.exists():
        saved=pickle.loads(checkpoint.read_bytes());assert saved['fingerprint']==fingerprint
        state,engines,live,frozen,prefix,atrs,previous,tr_sum=(saved[k] for k in ('state','engines','live','frozen','prefix','atrs','previous','tr_sum'))
        assert prefix==bars[:len(prefix)]
    else:
        state=StateEngine();engines={'V0':SignalEngine(),'V2':SignalEngine(d3_gate=D3Gate('V2'))}
        live={};frozen=[];prefix=[];atrs=[];previous=None;tr_sum=0.
    for i in range(len(prefix),len(bars)):
        prefix.append(bars[i]);previous,tr_sum=next_atr(prefix,previous,tr_sum);atrs.append(previous)
        frozen_indices={f['index'] for f in frozen}
        frozen.extend(deepcopy(live[j]) for j in sorted(live) if j<max(0,len(prefix)-15) and j not in frozen_indices)
        frozen.sort(key=lambda f:f['index'])
        if i in events:flag_update(live,events[i])
        flags=[live[j] for j in sorted(live)]
        state.update(flags,prefix,atrs,frozen)
        assert state.observations[-1]==doc['state_observations'][i],f'BNB状态快照不等 idx{i}'
        assert state.realtime[-1]==doc['realtime'][i],f'BNB即时快照不等 idx{i}'
        for e in engines.values():e.step(prefix,atrs,flags,state.states[-1],state.realtime[-1])
        if (i+1)%250==0 or i==len(bars)-1:
            saved=dict(fingerprint=fingerprint,state=state,engines=engines,live=live,frozen=frozen,
                       prefix=prefix,atrs=atrs,previous=previous,tr_sum=tr_sum)
            tmp=checkpoint.with_suffix('.tmp');tmp.write_bytes(pickle.dumps(saved,protocol=pickle.HIGHEST_PROTOCOL));os.replace(tmp,checkpoint)
        if (i+1)%1000==0:print('BNB',i+1,'/6570',round(time.monotonic()-start,1),'s',flush=True)
        if time.monotonic()-start>2300:raise SystemExit('BNB接近40分钟，已存checkpoint；请继续同命令')
    assert [live[j] for j in sorted(live)]==doc['flags']
    # 原冻结机会追加过资金语境字段，比较时只剥离派生标记，不改写源。
    emitted=engines['V0'].opportunities
    assert len(emitted)==len(doc['opportunities'])
    for a,b in zip(emitted,doc['opportunities']):assert a=={k:b[k] for k in a},f'BNB V0建议不等 index{a["index"]}'
    for flow,e in engines.items():
        e.validate(bars)
        write(f'bnb_{flow}_signals.json',{'opportunities':e.opportunities,'backtest':analyze(e.opportunities,bars),
              'gate_records':e._d3_gate.records if e._d3_gate else []})
    write(marker.name,{'fingerprint':fingerprint,'bars':len(bars),'changes':80,'flags':len(doc['flags']),
          'V0_opportunities_equal':True,'state_observations_equal':True,'realtime_equal':True,
          'V0_buy_types':dict(__import__('collections').Counter(o['type'] for o in emitted if o['direction']=='多'))})
    hashes();print('BNB REPLAY DONE',flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['four','bnb','bnb-books'],required=True);args=p.parse_args()
    hashes()
    if args.phase=='four':make_books(COINS[:4])
    elif args.phase=='bnb':replay_bnb()
    else:make_books(('bnb',))


if __name__ == "__main__":
    main()
