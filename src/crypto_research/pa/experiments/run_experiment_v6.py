"""V6固定规则计算入口：成本先行，不修改历史证据。"""
from ._evidence import code_hashes, required_json
from ..paths import ROOT, OUT as PA_OUT
import json,hashlib,argparse,math
from decimal import Decimal
from datetime import datetime,timezone
from tech_indicators.pa_crypto.v6_checks import cost_summary,cost_trade,distribution

OUT=PA_OUT / 'experiment_v6_check'
COINS=('btc','eth','sol')
FEE=.001
SLIP=.0002
SEED=20261106


def write(name,value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def sources(coin,variant):
    p=(PA_OUT / f'experiment_v5_v01/{coin}_V2_{variant}.json' if variant!='baseline'
       else PA_OUT / f'experiment_ti_v01/{coin}_V2.json')
    d=json.loads(p.read_text())
    return d if variant!='baseline' else d['capital']


def dataset(variant):
    result=[]
    for coin in COINS:
        for t in sources(coin,variant)['trades']:
            result.append(dict(t,coin=coin.upper()))
    return sorted(result,key=lambda t:(t['available_at'],t['coin'],t['type'],t['index']))


def preregister():
    p=OUT/'pre_registration.json'
    if p.exists():
        registered = required_json(p)
        if registered["code_before"] != code_hashes():
            raise ValueError("V6 预注册源码不匹配，未验证，保留原文件")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    print("历史预注册未验证，首次记录本次 V6 固定参数和源码摘要")
    write(p.name,{'source':'用户固定规则；成本结果出炉前记录',
        'coins':COINS,'excluded':'AR/BNB','baseline_correction':'此前引用 +77R 为四币口径（含 AR −5R），三币口径为 +82R',
        'fee_grid':[.0003,.0005,.001,.0015],'slip_grid':[0,.0002,.0005],
        'main_fee':FEE,'main_slip':SLIP,'bootstrap_blocks':[10,30,60],
        'bootstrap_repetitions':2000,'permutation_repetitions':1500,'seed':SEED,
        'thresholds':[35,40,45],'reentry_shifts':[.5,1,1.5],
        'robustness':'资金口径与位移各自看三币合并扣后期望：35/45均与40相差<=20%且三档正=稳健；仅40正=尖峰，判过拟合；其余弱稳健；另并列扣前同判据，不调参',
        'bootstrap':'356笔已平仓按available_at排序；循环移动块；扣前/后使用相同随机块；百分位区间',
        'months':'36个自数据起点日时锚定的连续月块，末块按数据截止截断；零交易块保留，归组时间=entry available_at；不删首尾交易',
        'permutation':'各币保持每笔risk/entry比例，随机抽该币0..倒数第二根入场，所有359笔迁移；simulate原实现独立结算；open不虚构r，公布每次open数及右尾比例；目标检验信号时点的信息价值',
        'replay':'35/40/45三引擎共享原因果状态缓存/changes和next_atr，仍逐根实际SignalEngine.step；阈值40先完整对账，不通过停；不改signals.py',
        'code_before': code_hashes()})


def costs():
    preregister()
    scenarios=sorted({(f,s) for f in (.0003,.0005,.001,.0015) for s in (0,.0002,.0005)}|{(0,s) for s in (0,.0002,.0005)})
    rows=[]
    for variant in ('baseline','V5a','V5b'):
        trades=dataset(variant)
        for coin in ('ALL','BTC','ETH','SOL'):
            selected=[t for t in trades if coin=='ALL' or t['coin']==coin]
            for year in ('ALL',2023,2024,2025,2026):
                subset=[t for t in selected if year=='ALL' or datetime.fromtimestamp(t['available_at']/1000,timezone.utc).year==year]
                for fee,slip in scenarios:
                    rows.append(dict(variant=variant,coin=coin,year=year,**cost_summary(subset,fee,slip)))
    baseline=dataset('V5b');assert len(baseline)==359 and sum(t['r'] is None for t in baseline)==3 and sum(t['r'] or 0 for t in baseline)==82
    write('cost_results.json',rows)
    write('main_cost_trades.json',[dict(t,cost=cost_trade(t,FEE,SLIP)) for t in baseline])
    # open只列真实已发生的开仓成本，绝不假设出场价或平仓成本。
    open_rows=[]
    for variant in ('baseline','V5a','V5b'):
        for t in dataset(variant):
            if t['r'] is not None:
                continue
            coefficient=Decimal(str(t['entry']))/(Decimal(str(t['entry']))-Decimal(str(t['stop'])))
            for fee,slip in scenarios:
                open_rows.append({'variant':variant,'coin':t['coin'],'index':t['index'],
                    'available_at':t['available_at'],'fee':fee,'slip':slip,
                    'entry_fee_r':float(Decimal(str(fee))*coefficient),
                    'entry_slip_r':float(Decimal(str(slip))*coefficient),
                    'entry_cost_r':float((Decimal(str(fee))+Decimal(str(slip)))*coefficient),
                    'exit_cost_r':None,'unrealized_price_r':None})
    write('open_entry_costs.json',open_rows)
    for r in rows:
        if r['coin']=='ALL' and r['year']=='ALL' and r['fee']==FEE and r['slip']==SLIP:
            print(r['variant'],'n',r['count'],'closed',r['closed'],'raw',r['raw_total_r'],'net',r['net_total_r'],'E',r['net_expectancy_r'],flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=['cost'],default='cost');args=p.parse_args();costs()


if __name__ == "__main__":
    main()
