"""只读审计：卖出提示发生时是否有(研究账)持仓在场。"""
import argparse
from ..paths import OUT as PA_OUT
import json
from collections import Counter, defaultdict


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    doc=json.loads((PA_OUT / 'diagnosis3y/flags_btc.json').read_text())
    bt=json.loads((PA_OUT / 'diagnosis3y/backtest_btc.json').read_text())
    opp=doc['opportunities']
    sells=[o for o in opp if o.get('direction')!='多']
    buy_trades=[t for t in bt['trades']]
    # 持仓区间：entry index -> exit_index(未平=末根)
    oi=sorted([(t['index'], t.get('exit_index') if t.get('exit_index') is not None else len(doc['bars'])-1, t['type']) for t in buy_trades])
    held=set()
    for a,b,_ in oi:
        for i in range(a,b+1): held.add(i)
    stat=Counter(); bykind=defaultdict(lambda: Counter())
    for s in sells:
        in_pos = s['index'] in held
        stat['有仓' if in_pos else '空仓']+=1
        bykind[s['type']]['有仓' if in_pos else '空仓']+=1
    print('卖出提示总数:',len(sells), dict(stat))
    for k,v in bykind.items(): print(' ',k, dict(v))
    # 每个持仓的平均卖出提示数
    print('研究账买点笔数:',len(buy_trades))
    print('持仓根数(去重,研究账重叠):',len(held))
    # 卖出提示密度：每100根
    print('卖出提示/100根: %.1f'%(len(sells)/len(doc['bars'])*100))


if __name__ == "__main__":
    main()
