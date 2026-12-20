"""只读模拟：把资金口径"有向位移"换成"绝对距离"后,allowed 数变化(不入库)。"""
import argparse
from ..paths import OUT as PA_OUT
import json
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import capital_analyze


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print("当前引擎已用绝对位移，历史有向位移结果未验证")
    doc=json.loads((PA_OUT / 'diagnosis3y/flags_btc.json').read_text())
    bars,rt,opp=doc['bars'],doc['realtime'],doc['opportunities']
    atrs=[];total=0
    for i in range(len(bars)):
        atr,total=next_atr(bars[:i+1],atrs[-1] if atrs else None,total);atrs.append(atr)
    res=capital_analyze(opp,bars,rt,atrs)
    dec=res['capital_decisions']
    allowed_directed=[d for d in dec if d['status']=='allowed']
    abs_ok=[];still=[]
    for d in dec:
        if d['status']=='allowed': abs_ok.append(d);continue
        if d['reason']=='同类持仓期间': still.append(d);continue
        if d['reason']=='无方向语境': still.append(d);continue
        req=d['required_shift'];sh=d['shift']
        if sh is not None and abs(sh)>=req: abs_ok.append(d)
        else: still.append(d)
    print('原口径 allowed:',len(allowed_directed),'blocked:',len(dec)-len(allowed_directed))
    print('绝对距离口径 allowed:',len(abs_ok),'blocked:',len(still))
    from collections import Counter
    print('仍拦原因:',Counter(d['reason'] for d in still))
    print('放行中 passed_gate=True:',sum(1 for d in abs_ok if d['signal_passed_gate']))
    print('原口径放行中 passed_gate=True:',sum(1 for d in allowed_directed if d['signal_passed_gate']))


if __name__ == "__main__":
    main()
