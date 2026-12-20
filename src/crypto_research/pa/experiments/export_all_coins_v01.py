"""全币种审阅导出：冻结账本→因果特征/CSV/只读形态审阅页。"""

from .build_all_coins_v01 import OUT,SOURCE,COINS,MODES,read,write,hashes,atrs_for,opportunities
from .run_experiment_ti_v01 import flag_update
from tech_indicators.pa_crypto.signals import ema20
from tech_indicators.pa_crypto.ti_experiment import rsi6
from tech_indicators.pa_crypto.backtest import analyze
from tech_indicators.pa_crypto.v6_checks import cost_trade
from ..review_adapter import render_review
from datetime import datetime,timezone,timedelta
from collections import Counter
import argparse,csv,json,math

FIELDS=['coin','seq','entry_time_cst','type','passed_gate','rsi6_prev','rsi6','ema20_dist_atr',
        'last_hl_price','last_hl_dist_atr','last_ll_price','flags_state','atr100','stop','stop_width_pct',
        'entry','target_2r','exit_time_cst','exit_reason','hold_bars','r_raw','r_net_main','status']
EXTRA=['flow','capital_mode']
CST=timezone(timedelta(hours=8))


def key(o):return o['available_at'],o['type'],o['index']


def stamp(ms):return None if ms is None else datetime.fromtimestamp(ms/1000,CST).strftime('%Y-%m-%d %H:%M')


def row_for(coin,flow,mode,seq,trade,opportunity,feature):
    """出场只读冻结结果；特征只读发出当时；缺失保留None。"""
    entry=trade['entry'];atr=opportunity.get('evidence',{}).get('atr100')
    ema=opportunity.get('evidence',{}).get('ema20')
    hl,ll=feature['last_hl_price'],feature['last_ll_price']
    state=opportunity.get('state_snapshot')
    summary=(f"{state.get('type')}；confirmed={state.get('confirmed')}；" if state else '')+(feature['flags_summary'] or '')
    cost=cost_trade(trade,.001,.0002)
    return dict(coin=coin.upper(),seq=seq,entry_time_cst=stamp(trade['available_at']),type=trade['type'],
        passed_gate=trade['passed_gate'],rsi6_prev=feature['rsi6_prev'],rsi6=feature['rsi6'],
        ema20_dist_atr=(entry-ema)/atr if atr is not None and ema is not None else None,
        last_hl_price=hl,last_hl_dist_atr=(entry-hl)/atr if atr is not None and hl is not None else None,
        last_ll_price=ll,flags_state=summary or None,atr100=atr,stop=trade['stop'],
        stop_width_pct=100*(entry-trade['stop'])/entry,entry=entry,target_2r=trade['target_2r'],
        exit_time_cst=stamp(trade['exit_at']),exit_reason='2R' if trade['status']=='win' else 'stop' if trade['status']=='loss' else 'open',
        hold_bars=trade['exit_index']-trade['index'] if trade['exit_index'] is not None else None,
        r_raw=trade['r'],r_net_main=cost['net_r'] if cost is not None else None,status=trade['status'],
        flow=flow,capital_mode=mode,index=trade['index'],available_at=trade['available_at'],
        exit_index=trade['exit_index'],exit_price=trade['exit_price'],ambiguous=trade['ambiguous'],
        p=opportunity.get('effective_p',opportunity.get('p')),E=opportunity.get('E'))


def features(doc,flows):
    """逐轮应用changes，还原后来被移除的当时在位旗子，禁止最终旗子倒推。"""
    closes=[b['close'] for b in doc['bars']];rsi=rsi6(closes);ema=ema20(closes)
    all_opps=[o for opps in flows.values() for o in opps if o['direction']=='多']
    needed={o['index'] for o in all_opps}
    events={e['trigger_index']:e for e in doc['changes']};assert len(events)==len(doc['changes'])
    live={};result={}
    for i,bar in enumerate(doc['bars']):
        if i in events:flag_update(live,events[i])
        if i not in needed:continue
        flags=[live[j] for j in sorted(live)]
        assert all(f['index']<=i and f['available_at']<=bar['close_time'] for f in flags)
        hl=next((f['close'] for f in reversed(flags) if f['label']=='HL'),None)
        ll=next((f['close'] for f in reversed(flags) if f['label']=='LL'),None)
        tail=flags[-4:]
        result[i]={'rsi6_prev':rsi[i-1] if i else None,'rsi6':rsi[i],
                   'last_hl_price':hl,'last_ll_price':ll,
                   'flags_summary':' → '.join(f"{f['label'] or f['type']+'(首类)'} {f['close']}@#{f['index']}" for f in tail) or None}
    assert [live[j] for j in sorted(live)]==doc['flags']
    for o in all_opps:
        if o.get('evidence',{}).get('ema20') is not None:assert o['evidence']['ema20']==ema[o['index']]
    return result,ema


def save_csv(path,rows,fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader()
        for row in rows:
            writer.writerow({k:'null' if row.get(k) is None else 'true' if row[k] is True else 'false' if row[k] is False else row[k] for k in fields})


def bins(row,dimension):
    if dimension=='类型':return row['type']
    if dimension=='止损宽度%':
        v=row['stop_width_pct'];return '<1.5' if v<1.5 else '1.5~2.5' if v<2.5 else '2.5~4' if v<=4 else '>4'
    if dimension=='绝对EMA距离ATR':
        v=row['ema20_dist_atr']
        if v is None:return 'null'
        v=abs(v);return '<0.25' if v<.25 else '0.25~0.75' if v<.75 else '0.75~1.5' if v<=1.5 else '>1.5'
    if dimension=='RSI6':
        v=row['rsi6']
        if v is None:return 'null'
        return '<30' if v<30 else '30~40' if v<40 else '40~50' if v<=50 else '>50'
    return row['entry_time_cst'][:4]


def health(rows):
    lines=['# 信号分组数字表','','按flow与capital_mode分开；笔数含open，期望R仅计平仓。年份为北京时间入场年份。EMA按绝对距离分档。','']
    for flow in ('V0','V2'):
        for mode in MODES:
            selected=[r for r in rows if r['flow']==flow and r['capital_mode']==mode]
            lines+=['## '+flow+' / '+mode,'']
            for dimension in ('类型','止损宽度%','绝对EMA距离ATR','RSI6','入场年份'):
                lines+=['### '+dimension,'','| 币 | 分档 | 笔数 | 已平仓 | open | 扣前期望R | 主成本扣后期望R |','|---|---|---:|---:|---:|---:|---:|']
                groups=sorted({(r['coin'],bins(r,dimension)) for r in selected})
                for coin,group in groups:
                    subset=[r for r in selected if r['coin']==coin and bins(r,dimension)==group]
                    closed=[r for r in subset if r['r_raw'] is not None]
                    raw=math.fsum(r['r_raw'] for r in closed)/len(closed) if closed else None
                    net=math.fsum(r['r_net_main'] for r in closed)/len(closed) if closed else None
                    lines.append(f"| {coin} | {group} | {len(subset)} | {len(closed)} | {len(subset)-len(closed)} | {raw:.6f}"+f" | {net:.6f} |" if closed else f"| {coin} | {group} | {len(subset)} | 0 | {len(subset)} | null | null |")
                lines.append('')
    (OUT/'signal_health.md').write_text('\n'.join(lines)+'\n')


def export(pool_mode,exit_view):
    hashes();assert len(read(OUT/'four_coin_equality.json'))==24
    master=[];audit=[]
    for coin in COINS:
        doc=read(SOURCE/f'flags_{coin}.json');flows={flow:opportunities(coin,flow) for flow in ('V0','V2')}
        books={f'{flow}/{mode}':read(OUT/f'ledgers/{coin}_{flow}_{mode}.json') for flow in flows for mode in MODES}
        feature,ema=features(doc,flows);trade_rows={};pool_rows={}
        for flow in flows:
            all_opps=flows[flow];buy_opps={key(o):o for o in all_opps if o['direction']=='多'}
            decisions={mode:{key(d):d for d in books[f'{flow}/{mode}']['capital_decisions']} for mode in MODES}
            independent=analyze(all_opps,doc['bars'])
            assert len(independent['trades'])==len(buy_opps)
            pool=[]
            for seq,t in enumerate(independent['trades'],1):
                o=buy_opps[key(t)];r=row_for(coin,flow,'original',seq,t,o,feature[t['index']])
                r['blocked_reason_by_mode']={mode:decisions[mode][key(t)]['reason'] for mode in MODES}
                r['capital_status_by_mode']={mode:decisions[mode][key(t)]['status'] for mode in MODES}
                r['blocked_reason']=r['blocked_reason_by_mode']['original']
                for mode in MODES:
                    r['status_'+mode]=r['capital_status_by_mode'][mode]
                    r['blocked_reason_'+mode]=r['blocked_reason_by_mode'][mode]
                pool.append(r)
            pool_rows[flow]=pool
            if pool_mode=='columns':
                output=pool;pool_fields=FIELDS+['flow','blocked_reason']+[x for mode in MODES for x in ('status_'+mode,'blocked_reason_'+mode)]
            else:
                output=[]
                for r in pool:
                    for mode in MODES:output.append(dict(r,capital_mode=mode,blocked_reason=r['blocked_reason_by_mode'][mode],capital_status=r['capital_status_by_mode'][mode]))
                pool_fields=FIELDS+EXTRA+['blocked_reason','capital_status']
            save_csv(OUT/f'signals_pool_{coin}_{flow}.csv',output,pool_fields)
            sells=[{'coin':coin.upper(),'flow':flow,'entry_time_cst':stamp(o['available_at']),
                    'type':o['type'],'direction':o['direction'],'index':o['index'],'reason':o.get('reason'),'flags_state':json.dumps(o.get('state_snapshot'),ensure_ascii=False)}
                   for o in all_opps if o['direction']!='多']
            save_csv(OUT/f'observations/sell_notices_{coin}_{flow}.csv',sells,['coin','flow','entry_time_cst','type','direction','index','reason','flags_state'])
            for mode in MODES:
                book=books[f'{flow}/{mode}'];rows=[]
                for seq,t in enumerate(book['trades'],1):
                    r=row_for(coin,flow,mode,seq,t,buy_opps[key(t)],feature[t['index']])
                    r['blocked_reason_by_mode']={mode:''};r['capital_status_by_mode']={mode:'allowed'};rows.append(r)
                trade_rows[f'{flow}/{mode}']=rows;master.extend(rows)
                save_csv(OUT/f'trades/trades_{coin}_{flow}_{mode}.csv',rows,FIELDS+EXTRA)
                assert len(rows)==book['total']['count']
                assert sum(r['r_raw'] or 0 for r in rows)==sum(t['r'] or 0 for t in book['trades'])
                audit.append({'coin':coin,'flow':flow,'mode':mode,'ledger':len(book['trades']),'csv':len(rows),
                              'chart_markers':len(rows),'closed_pairs':sum(r['exit_index'] is not None for r in rows),
                              'pool_buy_signals':len(pool),'pool_allowed':sum(r['capital_status_by_mode'][mode]=='allowed' for r in pool)})
                assert audit[-1]['pool_allowed']==len(rows)
        page=render_review(coin,doc,flows,books,trade_rows,pool_rows,ema,expand_default=exit_view=='expand')
        (OUT/'charts').mkdir(exist_ok=True);(OUT/f'charts/{coin}.html').write_text(page)
        write(f'charts/{coin}.validation.json',{'coin':coin,'books':{k:len(v) for k,v in trade_rows.items()},
            'pools':{k:len(v) for k,v in pool_rows.items()},'mini_before_after':30,'exit_view':exit_view})
        print('EXPORT',coin,'chart bytes',len(page.encode()),flush=True)
    master.sort(key=lambda r:(r['coin'],r['available_at'],r['flow'],r['capital_mode'],r['type']))
    save_csv(OUT/'signals_review.csv',master,FIELDS+EXTRA)
    health(master);write('row_count_validation.json',audit);hashes()
    print('EXPORT DONE',len(master),'trade rows',len(audit),'books',flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--pool-mode',choices=['columns','rows'],required=True);p.add_argument('--exit-view',choices=['fixed','expand'],required=True);a=p.parse_args();export(a.pool_mode,a.exit_view)


if __name__ == "__main__":
    main()
