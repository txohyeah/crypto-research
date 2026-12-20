"""仅渲染用合成建议：不调用信号/回测引擎，不保存为真实opportunities。"""
from copy import deepcopy


def opportunities_fixture(bars):
    """三条门卫过门（其中一条资金拦截）、一条门卫拒绝、一条离场。"""
    if len(bars)<500:return [],[]
    points=[]
    for i,kind,passed,p in [(482,'合成趋势回调买',True,.45),(484,'合成叠加突破',True,.5),
                            (486,'合成资金拦截',True,.45),(488,'合成普通突破',False,.38)]:
        entry=bars[i]['close'];risk=max(entry*.01,.01)
        points.append(dict(type=kind,direction='多',index=i,pivot_at=bars[i]['close_time'],
            available_at=bars[i]['close_time'],entry_ref=entry,stop=entry-risk,target_2r=entry+2*risk,
            p=p,E=round(3*p-1,2),passed_gate=passed,state_snapshot={'type':'合成语境','confirmed':False},
            reason='合成fixture，仅验证渲染；'+('门卫过门样例' if passed else '门卫拒绝样例'),engine_version='fixture-only'))
    i=490
    points.append(dict(type='合成离场提示',direction='离场',index=i,pivot_at=bars[i]['close_time'],
        available_at=bars[i]['close_time'],p=None,E=None,passed_gate=False,reason='合成fixture，非真实离场建议',
        stop=None,target_2r=None,entry_ref=bars[i]['close']))
    rejected=points[2]
    decisions=[dict(opportunity_ref={k:deepcopy(rejected[k]) for k in ('available_at','type','index')},
                    status='blocked',reason='合成同类持仓期间')]
    return points,decisions
