"""V6成本前后统计；原simulate负责随机时点后的全部出场判定。"""
from ..paths import OUT as PA_OUT
from .run_experiment_v6 import OUT,COINS,SEED,FEE,SLIP,dataset,write
from tech_indicators.pa_crypto.v6_checks import cost_trade,bootstrap_sums,bootstrap_summary,month_bootstrap,overlap_effective_n,quantile
from tech_indicators.pa_crypto.backtest import simulate
from datetime import datetime,timezone
from decimal import Decimal
import random,json,pickle,time,os,argparse,hashlib


def bootstrap():
    closed=[t for t in dataset('V5b') if t['r'] is not None]
    raw=[t['r'] for t in closed]; net=[cost_trade(t,FEE,SLIP)['net_r'] for t in closed]
    rows=[]
    for block in (10,30,60):
        rows.append({'method':'trade_block','block':block,'raw':bootstrap_summary(bootstrap_sums(raw,block)),
                     'net':bootstrap_summary(bootstrap_sums(net,block))})
    source=json.loads((PA_OUT / 'diagnosis3y_capital_v03/flags_btc.json').read_text())
    start=datetime.fromtimestamp(source['bars'][0]['close_time']/1000,timezone.utc)
    bounds=[]
    for k in range(37):
        month=start.year*12+start.month-1+k
        bounds.append(start.replace(year=month//12,month=month%12+1).timestamp()*1000)
    totals_raw=[0.]*36; totals_net=[0.]*36; counts=[0]*36
    for t,rv,nv in zip(closed,raw,net):
        group=next(i for i in range(36) if bounds[i]<=t['available_at']<bounds[i+1])
        totals_raw[group]+=rv;totals_net[group]+=nv;counts[group]+=1
    rows.append({'method':'month_block','block':36,'origin':start.isoformat(),
                 'counts':counts,'raw_month_totals':totals_raw,'net_month_totals':totals_net,
                 'raw':bootstrap_summary(month_bootstrap(totals_raw)),
                 'net':bootstrap_summary(month_bootstrap(totals_net))})
    result={'seed':SEED,'repetitions':2000,'closed':len(closed),'actual_raw':sum(raw),'actual_net':sum(net),
            'tests':rows,'effective_n':overlap_effective_n(closed)}
    write('bootstrap.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def permutation():
    bars={c:json.loads((PA_OUT / f'diagnosis3y_capital_v03/flags_{c}.json').read_text())['bars'] for c in COINS}
    original={c:[t for t in dataset('V5b') if t['coin']==c.upper()] for c in COINS}
    fingerprint={c:hashlib.sha256(json.dumps(original[c],sort_keys=True).encode()).hexdigest() for c in COINS}
    path=OUT/'permutation_checkpoint.pkl';rng=random.Random(SEED);rows=[]
    if path.exists():
        saved=pickle.loads(path.read_bytes());assert saved['fingerprint']==fingerprint
        rows=saved['rows'];rng.setstate(saved['rng'])
    started=time.monotonic()
    for rep in range(len(rows),1500):
        raw=net=0.;opens=ambiguous=0
        for coin in COINS:
            opportunities=[]
            for t in original[coin]:
                index=rng.randrange(len(bars[coin])-1)
                entry=Decimal(str(bars[coin][index]['close']))
                ratio=(Decimal(str(t['entry']))-Decimal(str(t['stop'])))/Decimal(str(t['entry']))
                opportunities.append({'type':t['type'],'direction':'多','index':index,
                    'available_at':bars[coin][index]['close_time'],'entry_ref':float(entry),
                    'stop':float(entry*(1-ratio)),'passed_gate':t['passed_gate'],'p':t['p']})
            trades=simulate(opportunities,bars[coin])
            for trade in trades:
                cost=cost_trade(trade,FEE,SLIP)
                if cost is None:opens+=1
                else:raw+=trade['r'];net+=cost['net_r'];ambiguous+=trade['ambiguous']
        rows.append({'raw_total_r':raw,'net_total_r':net,'open':opens,'ambiguous':ambiguous})
        if (rep+1)%25==0:
            tmp=path.with_suffix('.tmp');tmp.write_bytes(pickle.dumps({'fingerprint':fingerprint,'rng':rng.getstate(),'rows':rows}));os.replace(tmp,path)
            print('PERMUTATION',rep+1,'/1500',round(time.monotonic()-started,1),'s',flush=True)
        if time.monotonic()-started>2300:
            print('已落checkpoint，接近40分钟，退出等待继续',flush=True);return
    actual_raw=sum(t['r'] or 0 for t in dataset('V5b'))
    actual_net=sum(cost_trade(t,FEE,SLIP)['net_r'] for t in dataset('V5b') if t['r'] is not None)
    result={'seed':SEED,'repetitions':1500,'question':'信号时点有没有信息价值，不是这套规则赚不赚钱',
            'randomization':'独立逐笔在各币已有全部行情0..倒数第二根均匀抽样；保持风险百分比，复用simulate；随机open单列、不补收益',
            'actual_raw_r':actual_raw,'actual_net_r':actual_net,'samples':rows,
            'open_distribution':{'min':min(x['open'] for x in rows),'median':quantile([x['open'] for x in rows],.5),'max':max(x['open'] for x in rows)}}
    for key,actual in [('raw_total_r',actual_raw),('net_total_r',actual_net)]:
        values=[r[key] for r in rows]
        result[key]={'actual':actual,'ci95':[quantile(values,.025),quantile(values,.975)],
                     'percentile_midrank':(sum(x<actual for x in values)+.5*sum(x==actual for x in values))/len(values),
                     'right_tail_p_plus_one':(1+sum(x>=actual for x in values))/(1+len(values))}
    write('permutation.json',result)
    print('PERMUTATION DONE',json.dumps({k:v for k,v in result.items() if k!='samples'},ensure_ascii=False),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['bootstrap','permutation'],required=True);args=p.parse_args()
    bootstrap() if args.phase=='bootstrap' else permutation()


if __name__ == "__main__":
    main()
