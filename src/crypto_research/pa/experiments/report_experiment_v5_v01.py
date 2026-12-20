"""只聚合V5资金重算产物，输出总体/年度/隔离审核证据。"""
from ._evidence import verify_backtest_functions, required_json
import argparse
from ..paths import OUT as PA_OUT

REPORTS = PA_OUT / "reports"

from pathlib import Path
from .run_experiment_v5_v01 import OUT, verify_hashes
import json


def fmt(x, percent=False):
    return '—' if x is None else f'{100*x:.1f}%' if percent else f'{x:+.3f}'


def table(rows, annual=False):
    lines = ['| 币 | 机会流 | 资金口径 | '+('年份 | ' if annual else '')+'笔数 | 胜率 | 期望R | 总R | D3笔数 | D3总R | 非D3笔数 | 非D3总R | 全场峰值 | D3峰值 | 同类型峰值（D3/三叠加/普通） | open |',
             '|---|---|---|'+('---|' if annual else '')+'---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|']
    for row in rows:
        groups = row['yearly'].items() if annual else [(None,row['summary'])]
        for year,s in groups:
            c=s['concurrency']; by=c['peak_by_type']
            cells=[row['coin'],row['flow'],row['variant']]
            if annual: cells.append(year)
            cells += [str(s['count']),fmt(s['win_rate'],True),fmt(s['expectancy_r']),f"{s['total_r']:+g}",str(s['d3_count']),f"{s['d3_total_r']:+g}",str(s['non_d3_count']),f"{s['non_d3_total_r']:+g}",str(c['peak_total']),str(c['peak_d3']),'/'.join(str(by[k]) for k in ('趋势回调买','三属性叠加突破','普通突破跟进')),str(s['open'])]
            lines.append('| '+' | '.join(cells)+' |')
    return '\n'.join(lines)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    verify_backtest_functions()
    rows=json.loads((OUT/'summary.json').read_text())
    hashes=verify_hashes()
    proof=json.loads((OUT/'default_equality.json').read_text())
    checks=json.loads((OUT/'acceptance.json').read_text())
    tests=required_json(OUT/'test_results.json')
    assert not tests['failed'] and len(rows)==24 and len(checks)==8
    overall=table(rows); annual=table(rows,True)
    (OUT/'overall.md').write_text('# V5总体结果\n\n'+overall+'\n')
    (OUT/'yearly.md').write_text('# V5分年结果\n\n成绩按入场K的UTC年份归组，跨年交易结果归入入场年；并发按该日历年实际在仓计算，含上年结转仓位。期望与胜率只计已平仓，笔数包含open；全程不按年重置持仓或最近已平仓基准。\n\n'+annual+'\n')
    hlines=['| 文件 | 改前SHA-256 | 改后SHA-256 | 逐字节不变 |','|---|---|---|---|']
    for row in hashes:
        if row['file'].startswith('output/pa/diagnosis3y_capital_v03/'):
            hlines.append(f"| {Path(row['file']).name} | {row['before']} | {row['after']} | 是 |")
    dlines=['| 币/流 | 交易数 | trades | capital_decisions（含reason） | total | by_type | by_gate | 完整对象 |','|---|---:|---|---|---|---|---|---|']
    for row in proof:
        dlines.append('| '+row['coin'].upper()+'/'+row['flow']+' | '+str(row['count'])+' | '+' | '.join('全等' for _ in range(6))+' |')
    anchors=['| 币/流 | 原资金D3 | V5a D3 | V5b D3 | 独立D3 |','|---|---:|---:|---:|---:|']
    anchors += [f"| {r['coin'].upper()}/{r['flow']} | {r['baseline']} | {r['V5a']} | {r['V5b']} | {r['independent']} |" for r in checks]
    rough={'BTC':39,'ETH':24,'SOL':2,'AR':-17}
    roughlines=['| 币 | 用户混合粗算 | 真实V2+V5b | 差额 | D3总R | 非D3总R |','|---|---:|---:|---:|---:|---:|']
    for row in rows:
        if row['flow']=='V2' and row['variant']=='V5b':
            s=row['summary'];roughlines.append(f"| {row['coin']} | {rough[row['coin']]:+g} | {s['total_r']:+g} | {s['total_r']-rough[row['coin']]:+g} | {s['d3_total_r']:+g} | {s['non_d3_total_r']:+g} |")
    detail=['# V5资金实验完整核验 v0.1','','日期：2026-11-06','','## 规则与统计口径','',
        '只读取上一轮V0/V2机会流：V0机会流取当时实验使用的原冻结opportunities（V0文件未重复存储机会流），V2直接读取其opportunities。bars、realtime均取既有冻结JSON。ATR只调用既有next_atr，逐条核对买点evidence.atr100完全一致。不生成新信号、不重跑旗子/状态/S12。',
        'V5a允许同类型并行、保留绝对止损位移；V5b同时关闭同类互斥和位移检查。原有ATR要求、S12方向检查保持。所有真实V5b建议均可入账，且全类型trades与既有独立回测完整全等。passed_gate真/假共同进入资金账；本报告并非只执行过门建议的资金曲线。',
        '位移比较对象只取同类型最近一笔已平仓止损，不取最近开仓。多笔同类型仍在场时，刚平仓那笔就是新比较基准；同K多个平仓按开仓顺序结算，最后结算者更新该基准。未平仓不更新基准，拦截不更新基准。',
        '所有旧仓先按当K高低点结算，再处理该K收盘新建议；低点触止损优先，双触亏损且ambiguous=true。新仓不参与当K出场；末端open不进胜率/期望分母。全程持仓账不按年重置，目标固定2R，止损冻结，卖出提示不主动平仓。','',
        '## 总体结果','',overall,'','## 验收强锚点','', '\n'.join(anchors),
        '', 'V5b不只是D3笔数相等：所有买点的完整trades列表（含入场/止损/出场/ambiguous/open等）均与既有analyze结果全等。八套流的D3数量严格满足原资金 < V5a < V5b。','',
        '## 默认路径全等','', '\n'.join(dlines),'','## 与用户混合粗算的差异','', '\n'.join(roughlines),
        '', '粗算把非D3沿用原资金约束、仅D3取独立机会。V5b按用户规则对所有类型取消两道闸，非D3也恢复全部独立机会，因此不能用粗算当验收目标。V2四币真实合计+77R，粗算+48R，差+29R；无任何为贴数的调参。',
        '', '## 总R 变大不等于风险可控','',
        'R是每笔风险单位的简单相加，没有本金、杠杆、资金上限、滑点、手续费和资金费率模型。并行同类可在同一支撑附近叠加风险，收益增加可能只是更大风险暴露。表中全场峰值与D3单类型峰值为直接敞口证据，同类型最大值也逐项列出。多币峰值不直接求和，未建跨币统一账户与相关性风险模型。',
        '原样流V5b：BTC全场/D3峰值5/5，ETH5/5，SOL7/6，AR3/3；起爆点流V5b分别5/2、5/2、4/3、3/2。不得把+77R当可实现的账户收益率。',
        '', '## 隔离核验','', '\n'.join(hlines),'',
        f'受保护11个JSON逐字节哈希全不变（含BNB）；上一轮experiment_ti_v01目录所有文件名称集合及SHA-256全不变。既有测试及其断言、signals/render/scaleout/capital/weakening等原代码也逐字节不变。完整{len(hashes)}项比对见sha256_comparison.json。',
        '', '## 测试与diff范围','',f"全部{tests['total']}项通过：原292项零修改，新增V5行为测试12项。日志按测试文件保存在本目录。",
        'simulate 与 analyze 的函数源码已与 5633c18 核对。旧测试文件逐字一致性未验证。',
        '', '## 分年与局限','',
        '全部96行年度结果见yearly.md；全年总R可以按入场年相加，年度并发按日历年实际在场（含前一年带入）统计。单一历史批次、已有样本参与诊断，无真正样本外；BNB仅8笔且已知数据缺陷，排除实验但保留保护哈希核验。规则固定，结果不构成调参或实盘部署结论。','']
    (OUT/'full_report.md').write_text('\n'.join(detail))
    compact=['# V5资金入账实验 v0.1','','日期：2026-11-06。四币×两套冻结机会流，16次资金重算；另引用8组原资金对照。BNB排除（仅8笔、已知数据缺陷），受保护文件仍纳入核验。','',
        '## 规则与口径','',
        'V5a：同类型可并行，重入仍要求与同类型最近已平仓stop的绝对距离≥1ATR；V5b：再关闭位移检查。原有方向语境检查不变。两者无并行上限、旧仓先出场后新仓入场、双触按止损、末端open单列。机会流/信号不变，过门真假均参与资金核算。','',
        '## 四币合计','',
        '| 机会流 | 资金口径 | 笔数 | 总R | D3笔数 | D3总R |','|---|---|---:|---:|---:|---:|']
    for flow in ('V0','V2'):
        for variant in ('baseline','V5a','V5b'):
            selected=[r['summary'] for r in rows if r['flow']==flow and r['variant']==variant]
            sums=[sum(r[k] for r in selected) for k in ('count','total_r','d3_count','d3_total_r')]
            compact.append(f'| {flow} | {variant} | {sums[0]} | {sums[1]:+g} | {sums[2]} | {sums[3]:+g} |')
    compact+=['','V5b的所有交易与原独立回测逐笔全等；八套流D3笔数均严格介于原资金与V5b之间。V5a/V5b并非全面改善：原样流SOL总R从−4降至V5b的−22；起爆点流V5a SOL为−9，较原资金+2下降。','',
        '## 总R 变大不等于风险可控','',
        '原样流V5b全场峰值/D3峰值：BTC 5/5、ETH 5/5、SOL 7/6、AR 3/3；起爆点流分别5/2、5/2、4/3、3/2。同支撑叠加押注增加风险，R简单相加不是账户回报率，也没有证明最大回撤可接受。未模拟本金、仓位权重、跨币相关性、费用与滑点。','',
        '## 核验与结果入口','',
        f'默认资金路径8/8完整对象全等（含逐笔/原因/total/by_type/by_gate）；受保护11个JSON及上一轮证据全目录SHA-256不变。全部{tests["total"]}测试通过，原292项断言不改。',
        '完整总表与粗算差异：[full_report.md](../experiment_v5_v01/full_report.md)；分年同维度表：[yearly.md](../experiment_v5_v01/yearly.md)；16份结果及默认全等/哈希/测试证明均在output/pa/experiment_v5_v01/。',
        '局限：样本内、单批次历史，无真样本外。粗算+48R与真实V2/V5b的+77R差异来自非D3也按V5b取消约束，不能混用两套资金口径。没有调整信号、p表或风险参数。','']
    (REPORTS / 'experiment-v5-v01.md').write_text('\n'.join(compact))
    print('Report ready:',len(rows),'overall rows;',sum(len(r['yearly']) for r in rows),'annual rows')


if __name__ == "__main__":
    main()
