"""规则16验收：固定缓存、双版本旗子对照、v0.3全管线与90天逐点判卷。"""
from ._evidence import required_json
from ..paths import OUT as PA_OUT
import sys
import argparse,csv,json,hashlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from copy import deepcopy
from datetime import datetime,timezone
from tech_indicators.pa_crypto.retro import Engine
from tech_indicators.pa_crypto.state import StateEngine,view_differences
from tech_indicators.pa_crypto.signals import SignalEngine
from tech_indicators.pa_crypto.flags import validate
from ..data import normalize
from ..diagnosis import HISTORY_END
from tech_indicators.pa_crypto.backtest import analyze
from tech_indicators.pa_crypto.diagnosis import diagnose


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')


def zero_spans(indices,bars):
    events=[i for i in indices if i>=99];start=99;result=[]
    for end in events+[len(bars)]:
        if end>start:result.append({'start_index':start,'end_index':end-1,'bars':end-start,
            'start_open':bars[start]['open_time'],'end_open':bars[end-1]['open_time']})
        start=end+1
    return sorted(result,key=lambda r:(-r['bars'],r['start_index']))


def inputs(coin):
    path=PA_OUT / f'diagnosis/data/{coin.upper()}USDT_4h.csv'
    with path.open(newline='') as handle:bs=[normalize(r,10**15) for r in csv.DictReader(handle)]
    assert len(bs)==6570 and bs[-1]['close_time'] == HISTORY_END - 1 and all(b['open_time']-a['open_time']==14400000 for a,b in zip(bs,bs[1:]))
    return bs,hashlib.sha256(path.read_bytes()).hexdigest()


def replay(coin):
    bs,input_hash=inputs(coin);old=Engine(shallow=False);new=Engine(shallow=True);state=StateEngine();signals=SignalEngine()
    old_events=[];new_events=[];active=None;episodes=[];contexts={};count=0;anchor_snapshot=None
    for i,bar in enumerate(bs):
        for engine,events in ((old,old_events),(new,new_events)):
            before={f['index'] for f in engine.flags};engine.step(bar)
            if any(f['index'] not in before for f in engine.flags):events.append(i)
        if coin=='btc' and i==494:anchor_snapshot=deepcopy(new.flags)
        state.update(new.flags,new.bars,new.atrs,new.frozen)
        current=state.states[-1]
        if active is not None and current['type']!=active['type']:
            active.update(exit_index=i,exit_at=bar['close_time'],exit_rule=current['rule'],censored=False);active=None
        if current['type'] in ('趋势↑','趋势↓') and active is None:
            active={'episode_id':len(episodes),'type':current['type'],'seal_index':i,'seal_at':bar['close_time'],
                     'exit_index':None,'exit_at':None,'censored':True};episodes.append(active)
        signals.step(new.bars,new.atrs,new.flags,current,state.realtime[-1])
        from tech_indicators.pa_crypto.state import segment_id
        for row in signals.opportunities[count:]:
            if row['type']=='趋势回调买':contexts[str(row['index'])]={'episode_id':active['episode_id'] if active else None,
                'state_version':segment_id(current),'state_available_at':current['available_at']}
        count=len(signals.opportunities)
        if (i+1)%500==0:print(coin.upper()+f' {i+1}/{len(bs)} flags={len(new.flags)}',flush=True)
    validate(old.flags);validate(new.flags);state.validate(bs);signals.validate(bs)
    document={'symbol':coin.upper()+'USDT','version':'v0.3','bars':bs,'flags':new.flags,'changes':new.changes,
        'rejections':new.rejections,'states':state.states,'states_reviewed':state.states_reviewed,
        'candidate_resolutions':state.candidate_resolutions,'notices':state.notices,'state_observations':state.observations,
        'realtime':state.realtime,'run_analysis':state.metadata(),'opportunities':signals.opportunities,
        'signal_rejections':signals.rejections,'episodes':episodes,'entry_contexts':contexts,
        'view_differences':view_differences(state.states_reviewed,state.observations)}
    # 先保存已通过全量校验的管线检查点，避免后续报告采样错误丢失重放。
    write(PA_OUT / f'diagnosis3y/checkpoint_{coin}.json',
          {'document':document,'anchor_snapshot':anchor_snapshot,'old_events':old_events,'new_events':new_events,
           'old_flags':old.flags,'old_last_change':old.changes[-1]['trigger_index'] if old.changes else None})
    backtest=analyze(signals.opportunities,bs);diagnostic=diagnose(document,backtest)
    summary={'coin':coin,'bars':len(bs),'input_sha256':input_hash,'first_open':bs[0]['open_time'],'last_open':bs[-1]['open_time'],
        'before':{'flags':len(old.flags),'last_change_trigger':old.changes[-1]['trigger_index'] if old.changes else None,
                  'zero_flag_spans':zero_spans(old_events,bs)},
        'after':{'flags':len(new.flags),'last_change_trigger':new.changes[-1]['trigger_index'] if new.changes else None,
                 'zero_flag_spans':zero_spans(new_events,bs),'exemptions':sum(f.get('admission_rule')=='浅调整豁免' for f in new.flags),
                 'episodes':len(episodes),'opportunities':len(signals.opportunities),'buys':backtest['total'],
                 'buy_counts':dict(Counter(o['type'] for o in signals.opportunities if o['direction']=='多'))},
        'assertions_passed':True}
    if coin=='btc':
        points=[f for f in anchor_snapshot if f['index'] in (479,481,493)]
        assert [(f['index'],f['label'],f['close']) for f in points]==[(479,'LH',40209.34),(481,'HL',39803.05),(493,'HH',42064.49)]
        assert points[1]['admission_rule']=='浅调整豁免'
        assert points[1]['available_at']==points[2]['available_at']==bs[494]['close_time']
        assert points[1]['shallow_observation']['end_index']==490
        summary['btc_anchor']=points
        summary['btc_anchor_trigger_index']=494
        summary['btc_anchor_followup_replacements']=[{**r,'trigger_index':c['trigger_index']}
            for c in new.changes for r in c['replacements'] if 493<=r['T']['index']<=517]
    out=PA_OUT / 'diagnosis3y'
    # C2a 已可能写入 v0.3，不可将这些结果冒充旧基线。
    if not (out / 'baseline_v02' / f'backtest_{coin}.json').is_file():
        print(f"{coin} 历史 v0.2 统计未验证", flush=True)
    write(out/f'flags_{coin}.json',document);write(out/f'backtest_{coin}.json',backtest)
    write(out/f'opportunities_{coin}.json',signals.opportunities);write(out/f'diagnosis_{coin}.json',diagnostic)
    write(out/f'flags_v03_summary_{coin}.json',summary)
    (PA_OUT / f'diagnosis3y/checkpoint_{coin}.json').unlink(missing_ok=True)
    print(coin.upper()+f' 完成 {len(old.flags)}→{len(new.flags)} flags，建议{len(signals.opportunities)}',flush=True)
    return summary


def compare90():
    class AuditEngine(Engine):
        """只读插桩：记录拒绝发生时的真实尾点，不改变生产拒因或选点。"""
        def __init__(self,**kwargs):
            super().__init__(**kwargs);self.audit=[]
        def _reject(self,point,reasons,trigger,**details):
            frame=sys._getframe(1);sequence=frame.f_locals.get('result',[])
            ref=lambda f:{k:f[k] for k in ('index','type','label','close') if k in f} if f else None
            self.audit.append({'index':point['index'],'trigger_at':trigger['close_time'],
                'tail':ref(sequence[-1]) if sequence else None,'previous':ref(sequence[-2]) if len(sequence)>1 else None,
                'reasons':list(reasons)})
            return super()._reject(point,reasons,trigger,**details)
    base=required_json(PA_OUT / 'flags_v03/baseline_v02.json');result={}
    for coin,item in base['coins'].items():
        bs=item['bars'];old=AuditEngine(shallow=False).replay(bs);new=AuditEngine(shallow=True).replay(bs)
        assert old.flags==item['document']['flags'],'v0.2未复现原90天基线'
        old_map={f['index']:f for f in old.flags};new_map={f['index']:f for f in new.flags};diff=[]
        changed=sorted(i for i in old_map.keys()|new_map.keys() if old_map.get(i)!=new_map.get(i))
        influence=[]
        for step in new.changes:
            if any(f.get('admission_rule')=='浅调整豁免' for f in step['after']):influence.append(step)
        for i in changed:
            revisions=[s for s in new.changes+old.changes if i in s['changed_indices']]
            causal=[s for s in influence if revisions and s['trigger_index']<=max(r['trigger_index'] for r in revisions)]
            assert causal,('差异无乙因果前缀',coin,i)
            before,after=old_map.get(i),new_map.get(i)
            when=(before or after)['available_at']
            audit={}
            for version,engine in (('old',old),('new',new)):
                matches=[r for r in engine.audit if r['index']==i]
                exact=[r for r in matches if r['trigger_at']==when]
                audit[version]=(exact or matches)[0] if matches else None
            ref=lambda f:'无' if f is None else f"{f['type']}@{f['index']}={f['close']}"
            detail=''
            if after and after.get('admission_rule')=='浅调整豁免':
                detail='乙直接入选；观察尾点'+ref(after['shallow_observation']['tail'])
            elif before is None:
                r=audit['old'];detail=('旧版在尾点'+ref(r['tail'])+'拒绝：'+','.join(r['reasons'])) if r else '前驱链变化后首次通过联审'
            elif after is None:
                r=audit['new'];detail=('新版在尾点'+ref(r['tail'])+'拒绝：'+','.join(r['reasons'])) if r else '乙改变前驱链，旧点未在最终序列保留'
            else:
                keys=[k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)]
                a=next((f for f in reversed(old.flags) if f['index']<i),None)
                b=next((f for f in reversed(new.flags) if f['index']<i),None)
                detail='变更'+','.join(sorted(keys))+'；前驱'+ref(a)+'→'+ref(b)
            diff.append({'index':i,'open_time':bs[i]['open_time'],'before':before,'after':after,
                'verdict':'乙直接入选' if new_map.get(i,{}).get('admission_rule')=='浅调整豁免' else '乙改变前驱链后联审/标签/可用时刻递推',
                'verdict_detail':detail,'rejection_trace':audit,
                'first_shallow_trigger':causal[0]['trigger_index'],'last_revision_trigger':max(r['trigger_index'] for r in revisions),
                'old_rejection_evidence':[r for r in old.rejections if r['candidate']['index']==i],
                'new_rejection_evidence':[r for r in new.rejections if r['candidate']['index']==i]})
        # 两版唯一逻辑开关是shallow；同输入确定性重放排除其他模块漂移。
        result[coin]={'before_count':len(old.flags),'after_count':len(new.flags),'diff':diff,
            'old_assertions_reproduced':True,'only_algorithm_switch':'Engine(shallow=False/True)',
            'old_flags':old.flags,'new_flags':new.flags,'shallow_changes':influence}
    write(PA_OUT / 'flags_v03/comparison_90.json',result)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--coins',nargs='+',default=['btc','eth','sol','bnb','ar']);p.add_argument('--workers',type=int,default=2)
    p.add_argument('--compare90', action='store_true', help='仅验证独立的 90 天历史基线')
    args = p.parse_args()
    if args.compare90:
        compare90()
        return
    print("90 天历史对照未验证，须单独运行 --compare90", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        tasks={pool.submit(replay,c):c for c in args.coins}
        for future in as_completed(tasks):future.result()
    print('指定币种v0.3全管线重放完成。',flush=True)


if __name__ == "__main__":
    main()
