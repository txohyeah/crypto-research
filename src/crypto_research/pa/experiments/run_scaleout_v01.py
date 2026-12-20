"""分期v0.1验收：旧账本只读、双视角五币核算、测试与SHA256报告。"""
from ..paths import ROOT, OUT as PA_OUT
import argparse, hashlib, json, os, subprocess
import sys
import re
from ._evidence import INDICATORS, code_hashes, verify_backtest_functions
from decimal import Decimal
from collections import Counter
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import summarize, BUY_TYPES
from tech_indicators.pa_crypto.scaleout import scaleout_analyze, summarize_scaleout

SOURCE=PA_OUT / 'diagnosis3y_capital_v03'
OUT=PA_OUT / 'scaleout_v0.1'
TESTS={'backtest':13,'capital_context':19,'capital':15,'flags':29,'render_layout':2,
       'render':20,'render_temporal':13,'shallow':24,'signals':27,'state':66,'weakening':24,'scaleout':25}


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def snapshot():return {str(p.relative_to(ROOT)):sha(p) for p in sorted(SOURCE.rglob('*')) if p.is_file()}


def write(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def tests():
    results={}
    indicator_tests = INDICATORS.parents[2] / "tests" / "pa_crypto"
    app_tests = ROOT / "tests" / "pa"
    for name, count in TESTS.items():
        candidates = [indicator_tests / f"test_{name}.py", app_tests / f"test_{name}.py",
                      app_tests / f"test_{name}_integration.py"]
        files = [str(path) for path in candidates if path.is_file()]
        if not files:
            raise FileNotFoundError(f"缺少 {name} 回归测试，未验证")
        r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", *files],
                           cwd=ROOT, capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src"})
        (OUT / f"test_{name}.log").write_text(r.stdout + r.stderr)
        summary = r.stdout.splitlines()[-1]
        matched = re.search(r"(\d+) passed", summary)
        if r.returncode or not matched or "skipped" in summary or int(matched[1]) < count:
            raise RuntimeError(f"{name} 未通过原测试数量下限 {count}，详见日志")
        passed = int(matched[1])
        results[name] = {"count": passed, "passed": passed, "exit_code": r.returncode,
                         "last_line": summary, "historical_count": count}
        print(name,results[name]['last_line'],flush=True)
    write(OUT/'test_results.json',results)
    return results


def metrics(trades,baseline=False):
    if baseline:
        result=summarize(trades)
        result['total_r']=float(sum((Decimal(str(t['r'])) for t in trades if t['status']!='open'),Decimal(0)))
        return result
    return summarize_scaleout(trades)


def f(value,percent=False):return '—' if value is None else (f'{value*100:.2f}%' if percent else f'{value:.4f}')


def table(rows):
    lines=['| 币种/类型 | 口径 | 笔数 | 已平 | open | 胜率 | 平均盈利R | 平均亏损R | 期望R | 总R | ambiguous |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for label,mode,stats in rows:
        lines.append(f"| {label} | {mode} | {stats['count']} | {stats['closed']} | {stats['open']} | {f(stats['win_rate'],True)} | {f(stats['average_win_r'])} | {f(stats['average_loss_r'])} | {f(stats['expectancy_r'])} | {f(stats['total_r'])} | {stats['ambiguous']} |")
    return lines


def audit(results):
    """逐笔检查固定集合、共享交易退出一致、资金引用与旗子时间因果。"""
    output={}
    key=lambda t:(t['available_at'],t['type'],t['index'])
    for coin,result in results.items():
        refs={key(t) for t in result['baseline_full_exit']['trades']};checked=0
        for mode,v in result['variants'].items():
            common={key(t):t for t in result['common_entries']['variants'][mode]['trades']}
            assert set(common)==refs
            trades={key(t):t for t in v['trades']}
            for t in v['trades']:
                if key(t) in common:assert t==common[key(t)]
                if t['status']!='open':
                    assert abs(.5*(t['r_A']+t['r_B'])-t['r_total'])<1e-9
                    assert (t['r_total']>0)==(t['status']=='win')
                    assert t['r_total']>=-1-1e-9
                else:assert t['r_total'] is None
                for u in t['stop_updates']:
                    assert t['available_at']<u['flag_ref']['available_at']<=u['available_at']
                    assert u['new_stop']>u['old_stop']
                if t['leg_B']['flag_ref']:
                    f=t['leg_B']['flag_ref'];assert t['available_at']<f['available_at']<=t['leg_B']['exit_at']
            for d in v['capital_decisions']:
                h=d['holding_ref'];p=d['previous_closed_ref'];checked+=1
                if h:
                    t=trades[key(h)];assert t['exit_index'] is None or t['exit_index']>d['index']
                if p:
                    t=trades[key(p)];assert t['exit_index']<=d['index']
                    assert t['final_stop_B']==d['previous_final_stop_B']
                if d['status']=='allowed':
                    assert not h and d['s12_direction'] in ('long','short') and (p is None or d['shift']>=d['required_shift'])
        output[coin]={'capital_decisions_verified':checked,'common_entry_set_exact':True,
                      'shared_trade_exit_exact':True,'causal_refs_and_stop_updates':True}
    return output


def report(results,proof,test_results):
    lines=['# 分期出场双视角报告 v0.1','',
           '## 口径与限制','',
           '基线为当前资金口径B全平2R。共同成交集固定为基线allowed主键：即使新退出规则造成同类重叠也强制同价入场，仅隔离退出差异，不能当作满足一类一仓的可执行组合。独立占仓为各口径逐根重放，两腿全平才释放，并按上一笔最终stop_B做重入绝对位移。两视角不混算。',
           '门卫true/false共用同类型持仓槽，沿用旧C1，不另造只交易过门样本的组合。HL/LL必须入场后才available且不晚于当根收盘。使用冻结最终旗子列表，只按available_at消费，不重跑旗子；因此本报告检验指定冻结输入，不声称恢复后来已被删除的历史旗子。',
           '50/50，A固定2R，B1跟踪HL冻结ATR止损/LL收盘，B2原止损/LL收盘，B3原止损/LL收盘/4R。整笔收益>0才算win，0算loss；任一腿open则全笔open，不计期望/胜率/总R。未模拟费用、滑点、保证金或本金复利。','',
           '## (a) 共同成交集：纯出场差异','']
    all_rows={}
    for view in ('common_entries','independent'):
        rows=[]
        for coin,result in results.items():
            source=result['common_entries'] if view=='common_entries' else result
            rows.append((coin.upper(),'全平2R',metrics(source['baseline_full_exit']['trades'],True)))
            for mode,v in source['variants'].items():rows.append((coin.upper(),mode,metrics(v['trades'])))
        all_rows[view]=rows
        if view=='independent':lines+=['','## (b) 独立占仓：实际执行口径','']
        lines+=table(rows)
        baseline_rows=[r[2] for r in rows if r[1]=='全平2R']
        lines+=['',f"基线合计：{sum(r['count'] for r in baseline_rows)}笔，{f(sum(r['total_r'] for r in baseline_rows))}R。",'']
    aggregate={}
    lines+=['','## 五币总体（两视角分别汇总）','']
    for view in ('common_entries','independent'):
        rows=[]
        for mode in ('全平2R','B1','B2','B3'):
            merged=[]
            for result in results.values():
                source=result['common_entries'] if view=='common_entries' else result
                merged.extend(source['baseline_full_exit']['trades'] if mode=='全平2R' else source['variants'][mode]['trades'])
            rows.append((view,mode,metrics(merged,mode=='全平2R')))
        aggregate[view]=rows
        lines+=table(rows)+['']
    for view,title in (('common_entries','(a) 共同成交集'),('independent','(b) 独立占仓')):
        rows=[]
        for kind in BUY_TYPES:
            for mode in ('全平2R','B1','B2','B3'):
                merged=[]
                for result in results.values():
                    source=result['common_entries'] if view=='common_entries' else result
                    trades=source['baseline_full_exit']['trades'] if mode=='全平2R' else source['variants'][mode]['trades']
                    merged.extend(t for t in trades if t['type']==kind)
                rows.append((kind,mode,metrics(merged,mode=='全平2R')))
        lines+=['',f'## 五币合并按买点类型：{title}','']+table(rows)
    lines+=['','## 独立占仓逐笔差异归因','',
            '每币JSON的entry_differences保存每个入场决定不同的建议主键，以及基线/B1/B2/B3的完整决定、在场腿、holding_ref、previous_closed_ref、最终止损参照和所需/实际位移。除占仓持续时间外，最终stop_B不同也可能改变下次位移检查，均须追溯，不能强求成交笔数相同。','',
            '| 币 | 决定有差异的建议数 | B1拒因 | B2拒因 | B3拒因 |','|---|---:|---|---|---|']
    for coin,result in results.items():
        reasons=[dict(Counter(d['reason'] for d in result['variants'][m]['capital_decisions'] if d['status']=='blocked')) for m in ('B1','B2','B3')]
        lines.append(f"| {coin.upper()} | {len(result['entry_differences'])} | {reasons[0]} | {reasons[1]} | {reasons[2]} |")
    lines+=['','## 可疑点与解释','',
            '- “2R卖半后最坏+0.5R”仅适用于A已实际止盈的交易；未到2R两腿同时止损仍为-1R，不得宣传全体交易下界提高到+0.5R。',
            '- 共同成交集允许同类重叠，是控制变量反事实；独立占仓样本数量和参照止损发生变化，改善不能全部归功于退出价格。',
            '- B1在本K收盘确认HL之后才上移，下一K才能按新止损出场；不以当根low追打新止损。B1可能先平B而A未平，仍继续占仓。',
            '- B3按任务指定stop > LL > 4R的事件优先级，不凭未知盘中路径挑选目标。ambiguous是事件冲突标记，不是胜负类别。',
            '- 同一批三年数据已用于此前研究，全部比较均属历史回放，不能视为前向验证。','']
    suspicious=[]
    for view,rows in all_rows.items():
        for coin in results:
            group={m:s for c,m,s in rows if c==coin.upper()}
            base=group['全平2R']['expectancy_r']
            if base is not None and all(group[m]['expectancy_r'] is not None and group[m]['expectancy_r']>base for m in ('B1','B2','B3')):
                suspicious.append(f"{coin.upper()}在{view}中三口径期望均高于基线，必须连同样本选择、open排除、止损及LL退出逐笔检查，不直接认定策略改善。")
    lines.extend('- '+s for s in suspicious)
    if not suspicious:lines.append('- 本次未出现单币同一视角下三个分期口径期望全部高于基线的模式；仍不能据此认定无偏或可盈利。')
    lines+=['','## 冻结旗子输入覆盖与open效应','',
            '| 币 | 旗子数 | 最后pivot索引 | 最后available_at | 最后确认后无旗子的K数 |',
            '|---|---:|---:|---|---:|']
    from bisect import bisect_left
    from datetime import datetime,timezone
    for coin in results:
        doc=json.loads((SOURCE/f'flags_{coin}.json').read_text())
        fs=doc['flags'];latest=max(f['available_at'] for f in fs)
        available_index=bisect_left([b['close_time'] for b in doc['bars']],latest)
        stamp=datetime.fromtimestamp(latest/1000,timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        lines.append(f"| {coin.upper()} | {len(fs)} | {max(f['index'] for f in fs)} | {stamp} | {len(doc['bars'])-available_index-1} |")
    lines+=['',
            '**BNB输入限制：冻结列表只有32旗，最后pivot为idx532，idx565买入之后没有任何新的HL/LL。B1/B2因此缺少结构跟踪/LL离场证据，一笔独立仓位的B腿持续open并拦后续同类建议；共同集合5笔B腿open。不能据此单独判定跟踪止损优劣。**',
            'open整笔按用户口径不计总R，即使A已实现+2R也不计入整笔战果。这是报告约定，意味着各口径的已平样本不完全相同；不得把open排除导致的总R减少全部归为经济损失。冻结输入不在本任务中修复。','']
    lines+=['','## SHA256隔离与测试','',
            f"受保护账本目录共{len(proof['source_before'])}个文件；前后新增/删除/变更均为0。SHA256全集见isolation.json。",
            'audit.json另含逐笔共同集合、共享交易退出一致、在场引用、最终止损参照和旗子时间核验，所有项目通过。',
            '历史文件与原 backtest 前缀未验证。当前源码摘要在运行前后对照，独立回测函数与 5633c18 对照，五币基线逐条核验。','',
            '| 测试文件 | 通过 |','|---|---:|']
    lines += [f"| test_{name}.py | {r['passed']}/{r['count']} |" for name,r in test_results.items()]
    lines += ['', f"本轮 pytest 合计 {sum(r['count'] for r in test_results.values())} 项。历史记录 252+25 项，旧文件逐字对照未验证。", "",
            '## 验收A–E','',
            '- [ ] A：旧11文件逐字对照未验证。',
            '- [x] B：新增25项测试，含用户修订测试15的占仓差异例及共同成交固定集合。',
            '- [x] C：旧资金产物全量SHA256零变化。',
            '- [x] D：两视角五币各四口径全指标，以及各视角三类型五币汇总。',
            '- [ ] E：docs/pa/scaleout-spec.md 规格另行核验。',
            '- 未执行git commit；状态清单见交付回复。','']
    (OUT/'scaleout_report.md').write_text('\n'.join(lines))
    write(OUT/'comparison.json',{'by_coin':all_rows,'aggregate':aggregate})


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    before=snapshot()
    assert before,'缺少冻结源数据'
    protected = code_hashes()
    verify_backtest_functions()
    test_results=tests();results={}
    for coin in ('btc','eth','sol','bnb','ar'):
        doc=json.loads((SOURCE/f'flags_{coin}.json').read_text())
        baseline=json.loads((SOURCE/f'backtest_{coin}.json').read_text())
        prefix,atrs,previous,tr_sum=[],[],None,0.0
        for bar in doc['bars']:
            prefix.append(bar);previous,tr_sum=next_atr(prefix,previous,tr_sum);atrs.append(previous)
        result=scaleout_analyze(doc['opportunities'],doc['bars'],doc['realtime'],atrs,doc['flags'])
        assert result['baseline_full_exit']==baseline['capital'],coin
        results[coin]=result;write(OUT/f'scaleout_{coin}.json',result)
        print(coin,'baseline',result['baseline_full_exit']['total']['count'],
              {m:(v['total']['count'],v['total']['total_r']) for m,v in result['variants'].items()},flush=True)
    observed_baseline={'count':sum(r['baseline_full_exit']['total']['count'] for r in results.values()),
                       'total_r':sum(metrics(r['baseline_full_exit']['trades'],True)['total_r'] for r in results.values())}
    print('预核参考382笔/+13R；实际',observed_baseline,flush=True)
    write(OUT/'audit.json',audit(results))
    after=snapshot();assert before==after,'受保护资金目录变化'
    assert protected == code_hashes(), "测试与重算期间源码变化"
    proof={'all_passed':True,'source_before':before,'source_after':after,'changed_files':[],
           'source_files':len(before),'source_manifest_sha256':hashlib.sha256(json.dumps(before,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
           'protected_code_sha256':protected,
           'old_test_files_unchanged':None,'backtest_original_prefix_unchanged':None,'history':'历史文件未验证',
           'baseline_capital_exact_match_all_five':True,'observed_baseline':observed_baseline}
    write(OUT/'isolation.json',proof);report(results,proof,test_results)
    print('完成：共同成交集与独立占仓双报告；旧账本SHA256零变化；未提交git',flush=True)


if __name__ == "__main__":
    main()
