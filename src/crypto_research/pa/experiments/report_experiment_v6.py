"""V6报告：只读取已完成成本/统计/真实邻域产物。"""
from ._evidence import evidence_path, verify_backtest_functions, required_json
import argparse
from ..paths import ROOT, OUT as PA_OUT

REPORTS = PA_OUT / "reports"

from pathlib import Path
import json,hashlib,math
OUT=PA_OUT / 'experiment_v6_check'


def read(name):return json.loads((OUT/name).read_text())


def write(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def f(x, digits=3):return '—' if x is None else f'{x:+.{digits}f}'


def pct(x):return '—' if x is None else f'{100*x:.3f}%'


def costs_table(rows):
    lines=['| 资金口径 | 币 | 笔数/已平/open | 扣前总R | 手续费R | 滑点R | 扣后总R | 扣后期望R |',
           '|---|---|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        lines.append(f"| {r['variant']} | {r['coin']} | {r['count']}/{r['closed']}/{r['open']} | {f(r['raw_total_r'])} | {f(r['fee_total_r'])} | {f(r['slip_total_r'])} | {f(r['net_total_r'])} | {f(r['net_expectancy_r'])} |")
    return '\n'.join(lines)


def robustness(es):
    e35,e40,e45=es
    if all(e>0 for e in es) and abs(e35-e40)<=.2*abs(e40) and abs(e45-e40)<=.2*abs(e40):return '稳健'
    if e40>0 and e35<=0 and e45<=0:return '尖峰，判过拟合'
    return '弱稳健（未满足稳健或尖峰定义，不代表已证明盈利）'


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    rows=read('cost_results.json');boot=read('bootstrap.json');perm=read('permutation.json')
    neighbor=read('neighborhood.json');tests=read('test_results.json');assert not tests['failed']
    before=required_json(OUT / 'baseline_sha256.json');hashrows=[]
    modified={'tech_indicators/pa_crypto/backtest.py','tech_indicators/pa_crypto/ti_experiment.py'}
    for path,expected in before.items():
        after=hashlib.sha256(evidence_path(path).read_bytes()).hexdigest()
        hashrows.append({'file':path,'before':expected,'after':after,'identical':expected==after,'authorized_code_change':path in modified})
        assert expected==after or path in modified,path
    for folder in ('output/pa/diagnosis3y_capital_v03','output/pa/experiment_ti_v01','output/pa/experiment_v5_v01'):
        assert {n for n in before if n.startswith(folder+'/')}=={str(p.relative_to(ROOT)) for p in (ROOT/folder).rglob('*') if p.is_file()}
    write('sha256_comparison.json',hashrows)
    verify_backtest_functions()
    matrices=[];aggregate=[]
    for variant in ('V5a','V5b'):
        for shift in (.5,1.,1.5):
            es_raw=[];es_net=[]
            for threshold in (35,40,45):
                group=[r['summary'] for r in neighbor if r['variant']==variant and r['shift']==shift and r['threshold']==threshold]
                assert len(group)==3
                closed=sum(x['closed'] for x in group);count=sum(x['count'] for x in group)
                raw=math.fsum(x['raw_total_r'] for x in group);net=math.fsum(x['net_total_r'] for x in group)
                cell={'variant':variant,'shift':shift,'threshold':threshold,'count':count,'closed':closed,'open':count-closed,
                      'raw_total_r':raw,'net_total_r':net,'raw_expectancy_r':raw/closed,'net_expectancy_r':net/closed}
                aggregate.append(cell);es_raw.append(raw/closed);es_net.append(net/closed)
            matrices.append({'variant':variant,'shift':shift,'raw_judgment':robustness(es_raw),'net_judgment':robustness(es_net)})
    write('neighborhood_aggregate.json',{'rows':aggregate,'judgments':matrices})
    main=[r for r in rows if r['year']=='ALL' and r['fee']==.001 and r['slip']==.0002]
    main_v5b=next(r for r in main if r['variant']=='V5b' and r['coin']=='ALL')
    yearly=[r for r in rows if r['year']!='ALL' and r['fee']==.001 and r['slip']==.0002]
    (OUT/'cost_main.md').write_text('# 主成本\n\n'+costs_table(main)+'\n')
    annual=['# 主成本分年\n\n按入场available_at的UTC年份归组；跨年结果归入入场年，open不补成本。\n']
    for year in (2023,2024,2025,2026):
        annual+=['\n## '+str(year)+'\n',costs_table([r for r in yearly if r['year']==year])]
    (OUT/'cost_yearly.md').write_text('\n'.join(annual)+'\n')
    sens=['# 成本敏感性：精确实际出场价\n\n全档位及每币逐年明细均见cost_results.json。\n',
          '| 资金口径 | 手续费/边 | 滑点/边 | 三币扣后总R | 扣后期望R |','|---|---:|---:|---:|---:|']
    for r in rows:
        if r['year']=='ALL' and r['coin']=='ALL':sens.append(f"| {r['variant']} | {pct(r['fee'])} | {pct(r['slip'])} | {f(r['net_total_r'])} | {f(r['net_expectancy_r'])} |")
    (OUT/'cost_sensitivity.md').write_text('\n'.join(sens)+'\n')
    matrix=['# 参数邻域：三币合计（真实重跑信号）\n\n每单元格：笔数/扣前总R/扣后总R/扣后期望R；30/50未运行，按本轮裁决只跑35/40/45。\n']
    for variant in ('V5a','V5b'):
        matrix+=['\n## '+variant+'\n','| RSI阈值 | 0.5ATR | 1.0ATR | 1.5ATR |','|---|---|---|---|']
        for threshold in (35,40,45):
            cells=[]
            for shift in (.5,1.,1.5):
                r=next(r for r in aggregate if r['variant']==variant and r['shift']==shift and r['threshold']==threshold)
                cells.append(f"{r['count']} / {f(r['raw_total_r'])} / {f(r['net_total_r'])} / {f(r['net_expectancy_r'])}")
            matrix.append('| '+str(threshold)+' | '+' | '.join(cells)+' |')
        matrix+=['\n| 位移 | 扣前判定 | 主成本扣后判定 |','|---|---|---|']
        matrix += [f"| {r['shift']} | {r['raw_judgment']} | {r['net_judgment']} |" for r in matrices if r['variant']==variant]
    matrix+=['\n## 分币同矩阵\n','每单元格为扣后期望R。']
    for coin in ('BTC','ETH','SOL'):
        for variant in ('V5a','V5b'):
            matrix+=['\n### '+coin+' '+variant+'\n','| RSI阈值 | 0.5ATR | 1.0ATR | 1.5ATR |','|---|---:|---:|---:|']
            for threshold in (35,40,45):
                cells=[f(next(r['summary']['net_expectancy_r'] for r in neighbor if r['coin']==coin and r['variant']==variant and r['threshold']==threshold and r['shift']==shift)) for shift in (.5,1.,1.5)]
                matrix.append('| '+str(threshold)+' | '+' | '.join(cells)+' |')
    (OUT/'neighborhood.md').write_text('\n'.join(matrix)+'\n')
    dist=['| 币 | 止损宽度Q1/中位/Q3 | 主成本/R：Q1/中位/Q3 | 独立盈亏平衡手续费/边 | 独立盈亏平衡滑点/边 | 滑点0.02%时手续费平衡点 |',
          '|---|---|---|---:|---:|---:|']
    for r in main:
        if r['variant']!='V5b':continue
        w=r['stop_width_fraction'];c=r['cost_r_distribution']
        dist.append('| '+r['coin']+' | '+' / '.join(pct(w[k]) for k in ('q1','median','q3'))+' | '+' / '.join(f(c[k]) for k in ('q1','median','q3'))+f" | {pct(r['break_even_fee_slip_zero'])} | {pct(r['break_even_slip_fee_zero'])} | {pct(r['break_even_fee_at_this_slip'])} |")
    bist=['| 重采样块 | 扣前95%CI | 扣前P(总R>0) | 扣前判定 | 扣后95%CI | 扣后P(总R>0) | 扣后判定 |','|---|---|---:|---|---|---:|---|']
    for b in boot['tests']:
        name=str(b['block'])+'笔' if b['method']=='trade_block' else '36月块'
        ra,ne=b['raw'],b['net']
        bist.append(f"| {name} | [{f(ra['ci95'][0],2)}, {f(ra['ci95'][1],2)}] | {100*ra['positive_fraction']:.2f}% | {ra['judgment']} | [{f(ne['ci95'][0],2)}, {f(ne['ci95'][1],2)}] | {100*ne['positive_fraction']:.2f}% | {ne['judgment']} |")
    protected=[r for r in hashrows if r['file'].startswith('output/pa/diagnosis3y_capital_v03/')]
    ht=['| 文件 | 改前SHA256 | 改后SHA256 | 相同 |','|---|---|---|---|']
    ht += [f"| {Path(r['file']).name} | {r['before']} | {r['after']} | 是 |" for r in protected]
    (OUT/'hashes.md').write_text('# 受保护文件逐字节核验\n\n'+'\n'.join(ht)+'\n\n其余全部逐文件比对见sha256_comparison.json。\n')
    fee_only=[r for r in rows if r['year']=='ALL' and r['coin']=='ALL' and r['variant']=='V5b' and r['slip']==0 and r['fee']>0]
    slip_only=[r for r in rows if r['year']=='ALL' and r['coin']=='ALL' and r['variant']=='V5b' and r['fee']==0 and r['slip']>0]
    separation=['| 单独成本项 | 单边费率 | 扣减R | 扣后总R |','|---|---:|---:|---:|']
    for label,values in [('只扣手续费',fee_only),('只扣滑点',slip_only)]:
        for r in values:separation.append(f"| {label} | {pct(r['fee']+r['slip'])} | {f(r['fee_total_r']+r['slip_total_r'])} | {f(r['net_total_r'])} |")
    annual_main=['| 入场年份 | 笔数/已平仓 | 扣前总R | 主成本扣后总R |','|---|---:|---:|---:|']
    for r in yearly:
        if r['variant']=='V5b' and r['coin']=='ALL':
            annual_main.append(f"| {r['year']} | {r['count']}/{r['closed']} | {f(r['raw_total_r'])} | {f(r['net_total_r'])} |")
    v=perm['raw_total_r'];nv=perm['net_total_r'];eff=boot['effective_n']
    open_entries=[r for r in read('open_entry_costs.json') if r['variant']=='V5b' and r['fee']==.001 and r['slip']==.0002]
    open_entry_cost=math.fsum(r['entry_cost_r'] for r in open_entries)
    primarymatrix='\n'.join(matrix[1:])
    lines=['# 成本、显著性与参数邻域检验 v0.1','',
        '**一句话结论：不值得按当前方案投入实盘——主成本后仍有+37.04R，但所有扣后95%置信区间跨0，尚无可靠净收益证据。**','',
        '日期：2026-11-06。只用BTC/ETH/SOL；AR与BNB不纳入成绩。',
        '**口径更正：此前引用 +77R 为四币口径（含 AR −5R），三币口径为 +82R。** 三币359笔、356平仓、3笔open；扣前期望+0.230R/已平仓笔。open不虚构出场价与平仓成本；尚未扣的open开仓费也未混入已平仓统计。','',
        '## 1. 成本账（主口径：手续费0.10%/边+滑点0.02%/边）','',costs_table(main),'',
        '按每笔实际entry与exit_price，cost_R=(fee+slip)×(entry+exit_price)/(entry-stop)，使用Decimal逐笔计算；win用实际2R目标价、loss用实际stop。无均价替代、无统一entry近似。胜率/期望只计已平仓；总R为各笔净R简单相加。','',
        f'3笔open已发生的开仓手续费与滑点另列open_entry_costs.json，主成本合计{open_entry_cost:.6f}R；没有假设其平仓成本或未实现价格盈亏。若从已平净R中再记这笔已知开仓成本，净额为{main_v5b["net_total_r"]-open_entry_cost:.6f}R，这仍不是含浮盈亏的账户净值。','',
        '### V5b三币逐年','', '\n'.join(annual_main),'',
        '2023只覆盖起始残年、2026截至数据截止。正收益集中在较早年份，2025与2026主成本后均亏；不得仅看三年累计数。','',
        '### 手续费与滑点独立拆分','', '\n'.join(separation),'',
        '主成本扣减44.962R=手续费37.468R+滑点7.494R：在指定档位手续费贡献更大。同样单边费率下两者数学影响完全相同。12档fee×slip及额外fee=0滑点档见[cost_sensitivity.md](../experiment_v6_check/cost_sensitivity.md)；每币逐年同口径见[cost_yearly.md](../experiment_v6_check/cost_yearly.md)，全精度900行见cost_results.json。','',
        '### 止损宽度、成本/R与盈亏平衡','', '\n'.join(dist),'',
        '止损宽度=(entry-stop)/entry，分位数含全部359笔；成本/R分位数只用356笔已平仓。分位数为(n−1)p线性插值。盈亏平衡rate=原总R/Σ[(entry+exit_price)/(entry-stop)]；独立手续费率令slip=0，独立滑点率令fee=0，故两者数值相同。负值表示即使零成本也亏，没有非负盈亏平衡费率。',
        'BTC止损中位1.690%最窄，主成本中位0.142R，高于ETH的0.120R与SOL的0.079R；解释了它单笔R更吃成本。BTC合计成本22.041R最高，但它净总R仍+37.959R，不能把“最吃成本”误写成“净成绩最差”。','',
        '## 2. 显著性：扣前与扣后并列','', '\n'.join(bist),'',
        '每档2000次，seed=20261106。逐笔按available_at排序（同刻按coin/type/index定序），对356笔已平仓做循环移动块，重采样总长固定356；扣前/扣后用相同抽样。P(总R>0)是bootstrap样本占比，不是贝叶斯盈利概率。',
        '月度采用36个从数据起点日时锚定的连续月块，而非丢掉两端残月；末块截于数据截止，零交易月保留。每次抽36整块，原月内的跨币聚集保留。月份锚定、分组明细在pre_registration.json/bootstrap.json。',
        '**判断：扣后各块长及月度块均不显著。扣前逐笔块显著为正，但月度块也不显著；不能只选显著的分块口径。**','',
        '### 随机时点置换','',
        f"1500次，seed=20261106。实际扣前+82R位于随机分布第{100*v['percentile_midrank']:.2f}百分位，右尾加一p={v['right_tail_p_plus_one']:.4f}；主成本扣后+37.04R位于第{100*nv['percentile_midrank']:.2f}百分位，p={nv['right_tail_p_plus_one']:.4f}。",
        f"随机扣前总R的95%区间[{f(v['ci95'][0],2)}, {f(v['ci95'][1],2)}]；扣后[{f(nv['ci95'][0],2)}, {f(nv['ci95'][1],2)}]。",
        '保持每笔风险占entry比例及2R结构，独立均匀搬到各币已有行情0..倒数第二根，取该K收盘重建entry/stop，再直接调用原simulate处理出场；没有复制出场循环。搬移全部359笔；每次随机open单列且不补R（0至4笔，中位0），与实际3笔open不完全相同。',
        '**这个检验问的是“信号时点有没有信息价值”，不是“这套规则赚不赚钱”。** 它没有保留实际信号聚集与市场regime条件，时点结果优于随机不等于净收益显著，更不等于可实现账户收益。','',
        '### 有效样本近似','',
        f"跨币共同时间轴上，持仓时间加权并发=∫并发²dt/∫并发dt={eff['trade_time_weighted_concurrency']:.3f}；n_eff≈356/该值={eff['n_eff_approx']:.1f}。区间为入场close至出场close，重叠粗折算非严格自由度；还未充分计入非重叠交易的趋势相关性。",'',
        '## 3. 参数邻域（真实因果重放）','',
        '按本轮裁决只跑35/40/45×0.5/1.0/1.5×V5a/V5b×三币，共54组资金核算。RSI30/50未运行。每币一次遍历，同时喂三独立SignalEngine，共享已验证V0因果state快照、changes复原的当时旗子、next_atr；改变阈值后待命消费由原引擎自然决定，非静态筛选。',
        '阈值40的gate_records与opportunities全集精确复现旧V2；随后40+1.0的V5a/V5b六个完整资金对象全等。所有邻域的非D3建议原样全等，V5b三档位移的交易列表全等。checkpoint每250根写入，保护指纹校验后才允许续跑。',
        '预注册判据：35与45的期望与40相差各≤20%，且三档都正→稳健；仅40正、35与45均≤0→尖峰，判过拟合；否则弱稳健。相对差分母为abs(E40)；扣后为主、扣前并列，不用看结果后改判据。','',
        primarymatrix,'',
        '## 4. 隔离、测试与局限','',
        f"默认路径16组旧变体完整资金对象全等，另核验8套旧默认资金路径与显式1.0全等。全部{tests['total']}项测试通过；历史记录为旧304项及新增15项，迁移后历史测试文件未验证。signals/render/state/scaleout/capital及已有输出逐字节不变；只参数化ti_experiment.D3Gate与backtest.capital_analyze，simulate/analyze源码逐行不变。",
        '受保护原JSON、上一轮TI目录及V5目录全部逐文件核验；[哈希表](../experiment_v6_check/hashes.md)与sha256_comparison.json保留前后完整哈希。无git commit。',
        '局限：同一历史批次多轮研究、已参与规则选择，没有真样本外；月块仅36个；bootstrap近似平稳，无法涵盖未来regime变化；随机时点不保留聚集及趋势条件；固定2R未计资金费率、跳空额外损失和流动性冲击；滑点是对出场结果固定扣费，不模拟滑点改变触发顺序；open未实现风险未计入；合并R不是有本金约束的收益率，仍有并发敞口。','',
        '## 5. 这套系统扣完成本还值不值得做？','',
        '**不值得。** 按当前整套三币方案投入实盘不值得：主成本净收益虽为正，扣后相关性重采样区间全部跨0，SOL净亏损，叠加仓位也未证明风险可控。这个判断针对当前方案的实盘投入，不把“有时点信息”误当成“已经有可靠可执行收益”。','']
    (REPORTS / 'experiment-v6-cost-significance.md').write_text('\n'.join(lines))
    write('final_validation.json',{'protected_files':len(hashrows),'identical_files':sum(r['identical'] for r in hashrows),
          'authorized_modified_files':sorted(modified),'default_variants_equal':len(read('default_equality.json')),
          'threshold40_anchors_equal':6,'neighborhood_groups':len(neighbor),'test_count':tests['total'],
          'simulate_analyze_unchanged':True,'baseline_count':359,'baseline_closed':356,'baseline_r':82})
    print('REPORT READY',len(neighbor),'groups',tests['total'],'tests')
    for r in matrices:print(r)


if __name__ == "__main__":
    main()
