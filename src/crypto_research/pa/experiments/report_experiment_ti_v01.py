"""TI预注册实验交付：只汇总已通过V0门槛的真实重放结果，不重做策略规则。"""
from ._evidence import evidence_path, required_json
import argparse
from ..paths import ROOT, OUT as PA_OUT

REPORTS = PA_OUT / "reports"

import json,hashlib,re
from datetime import datetime,timezone
from .run_experiment_ti_v01 import COINS,OUT,SOURCE,check_hashes


def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def value(x,percent=False):return '—' if x is None else (f'{100*x:.1f}%' if percent else f'{x:+.3f}')

def cell(s):
    return f"{s['count']} / {value(s['win_rate'],True)} / {value(s['expectancy_r'])} / {s['total_r']:+g} / {s['passed_gate_count']} / {value(s['passed_gate_expectancy_r'])}"

def header():
    return ['| 币 | 变体 | 笔数 | 胜率 | 期望R | 总R | 过门笔数 | 过门期望R |',
            '|---|---|---:|---:|---:|---:|---:|---:|']

def row(coin,variant,s):
    return f"| {coin.upper()} | {variant} | {s['count']} | {value(s['win_rate'],True)} | {value(s['expectancy_r'])} | {s['total_r']:+g} | {s['passed_gate_count']} | {value(s['passed_gate_expectancy_r'])} |"


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    before=required_json(OUT/'baseline_sha256.json');after=check_hashes();assert before==after
    reg=required_json(OUT/'pre_registration.json')
    for name,h in reg['code_sha256'].items():assert hashlib.sha256(evidence_path(name).read_bytes()).hexdigest()==h,(name,'预注册代码变化')
    marker=json.loads((OUT/'v0_all_equal.json').read_text());assert marker['all_identical'] and marker['sha256']==before
    assert set(marker['coins'])=={c.upper() for c in COINS}
    tests=required_json(OUT/'test_results.json');total=0
    for name,r in tests.items():
        match=re.search(r'(\d+)/(\d+)',r['summary']);assert r['exit_code']==0 and match and match[1]==match[2],name
        total+=int(match[1])
    data={c:{v:json.loads((OUT/f'{c}_{v}.json').read_text()) for v in ('V0','V1','V2','V3')} for c in COINS}
    nond3_proof={}
    appended={'context','dedupe_reason','context_reason','holding_segment_ref','segment_type_count','segment_sell_count'}
    for c in COINS:
        source=json.loads((SOURCE/f'flags_{c}.json').read_text())
        expected=[({k:value for k,value in o.items() if k not in appended} if o['direction']!='多' else o)
                  for o in source['opportunities'] if o['type']!='趋势回调买']
        nond3_proof[c.upper()]={'count':len(expected),'variants':{}}
        for v in ('V1','V2','V3'):
            item=data[c][v]
            observed=[o for o in item['opportunities'] if o['type']!='趋势回调买']
            assert observed==expected,(c,v,'非D3建议变化')
            nond3_proof[c.upper()]['variants'][v]=True
            assert item['source_hash']==before[str((SOURCE/f'flags_{c}.json').relative_to(ROOT))]
            assert item['backtest_hash']==before[str((SOURCE/f'backtest_{c}.json').relative_to(ROOT))]
            summary=item['gate_summary'];assert summary['evaluations']==summary['passed']+summary['blocked']
            records=item['gate_records'];assert len(records)==summary['evaluations']
            assert len({r['index'] for r in records})==len(records)
            emitted={t['index'] for t in item['backtest']['trades'] if t['type']=='趋势回调买'}
            assert {r['index'] for r in records if r['allowed']}==emitted
            for r in records:
                prev,cur=r['previous_rsi6'],r['rsi6']
                cross=prev is not None and cur is not None and prev<=40 and cur>40
                assert r['cross40']==cross
                pos=r['position']
                for anchor in pos['anchors']:
                    assert anchor['index']<=r['index'] and anchor['available_at']<=r['available_at']
                if v in ('V1','V3'):
                    if not pos['valid']:
                        assert pos['pass'] is False
                    elif pos['distance'] not in (-.25,1.0):
                        assert pos['pass']==(-.25<=pos['distance']<=1.0)
                expected_gate=pos['pass'] if v=='V1' else cross if v=='V2' else pos['pass'] and cross
                assert r['allowed']==expected_gate
    sha_rows=[{'file':name,'before':h,'after':after[name],'identical':h==after[name]} for name,h in before.items()]
    write(OUT/'sha256_comparison.json',sha_rows)
    year_lines=['# 口径B：逐根重放分年结果','',
        '按入场K开盘时间的UTC年份分组；笔数包含open，胜率/期望R及总R只使用已平仓；“过门”是现有建议门卫，与资金账户放行分开。',
        '以下为D3独立交易记账；资金约束结果在各币各变体JSON的capital_analysis及完整capital账本中。','',
        '单元格顺序：笔数 / 胜率 / 期望R / 总R / 过门笔数 / 过门期望R。','',
        '| 币 | 年份 | V0 | V1 | V2 | V3 |','|---|---:|---|---|---|---|']
    for c in COINS:
        for year in ('2023','2024','2025','2026'):
            year_lines.append(f"| {c.upper()} | {year} | "+' | '.join(cell(data[c][v]['analysis']['yearly'][year]) for v in ('V0','V1','V2','V3'))+' |')
    year_lines+=['','## 资金约束D3逐年','',
                  '同一份现有capital_analyze资金账中筛选D3，门卫真假共同参与占仓；切勿将此列与上方独立交易混算。','',
                  '| 币 | 年份 | V0 | V1 | V2 | V3 |','|---|---:|---|---|---|---|']
    for c in COINS:
        for year in ('2023','2024','2025','2026'):
            year_lines.append(f"| {c.upper()} | {year} | "+' | '.join(cell(data[c][v]['capital_analysis']['yearly'][year]) for v in ('V0','V1','V2','V3'))+' |')
    (OUT/'yearly.md').write_text('\n'.join(year_lines)+'\n')
    lines=['# D3位置×时机预注册实验 v0.1','',
        '## 口径B：独立交易全样本D3','',
        'V0不过滤；V1位置；V2 RSI6上穿40；V3两者同时通过。入口须原本满足趋势↑、待命及强收盘；拒绝不emit并保持waiting。所有规则固定于本轮变体重放前；先前已查看A及同批数据，不构成未触碰的样本外。',
        '位置线取当时在位、available_at≤当根close_time且index≤当根index的最后两L，第二低点须严格抬高；用当根ATR100归一距离，闭区间[−0.25,1.0]通过，无法建线不通过。RSI使用通达信价差SMA(X,6,1)，首根None；前值≤40且当前值>40才通过。',
        '旗子与状态上游在V0由现有引擎逐根计算；逐根变更记录、S12及状态观察对照原文件，保存当时状态快照；V1～V3重用该因果上游逐根输入，各自独立运行SignalEngine。回测analyze与资金capital_analyze均直接使用现有函数。',
        '笔数包括open；胜率、期望R、总R与过门期望R仅用已平仓。过门笔数是D3建议门卫，不是资金约束放行；按入场K的UTC开盘年份分年。','']+header()
    for c in COINS:
        for v in ('V0','V1','V2','V3'):lines.append(row(c,v,data[c][v]['analysis']['d3']))
    lines+=['','逐币期望R相对V0的方向（描述性统计，不作显著性或样本外结论）：']
    for v in ('V1','V2','V3'):
        deltas=[data[c][v]['analysis']['d3']['expectancy_r']-data[c]['V0']['analysis']['d3']['expectancy_r']
                for c in COINS if data[c][v]['analysis']['d3']['expectancy_r'] is not None and data[c]['V0']['analysis']['d3']['expectancy_r'] is not None]
        lines.append(f"- {v}：提高{sum(x>0 for x in deltas)}币、下降{sum(x<0 for x in deltas)}币、相同{sum(x==0 for x in deltas)}币；可比较{len(deltas)}币。")
    lines+=['','## D3触发集合变化','',
            '在各自逐根重放的触发流中，对比每币V0与变体的D3索引；新增索引可来自否决后继续等待，不把A的同K过滤结果当作B。','',
            '| 币 | 变体 | 与V0相同索引 | 相对V0新增索引 | V0中不再出现索引 |',
            '|---|---|---:|---:|---:|']
    trigger_delta={}
    for c in COINS:
        baseline={t['index'] for t in data[c]['V0']['backtest']['trades'] if t['type']=='趋势回调买'}
        trigger_delta[c.upper()]={}
        for v in ('V1','V2','V3'):
            current={t['index'] for t in data[c][v]['backtest']['trades'] if t['type']=='趋势回调买'}
            delta={'same':sorted(baseline & current),'added':sorted(current-baseline),'removed':sorted(baseline-current)}
            trigger_delta[c.upper()][v]=delta
            lines.append(f"| {c.upper()} | {v} | {len(delta['same'])} | {len(delta['added'])} | {len(delta['removed'])} |")
    write(OUT/'trigger_delta.json',trigger_delta)
    lines+=['','BNB按用户裁决排除实验（仅8笔且已知数据缺陷），其两个受保护文件仍计入SHA-256核验。',
            '逐年详细表见[yearly.md](yearly.md)；各JSON同时保存全买点、资金账户、逐条交易及gate评估记录。','',
            '## 资金约束D3（完整逐根资金模拟）','',
            '资金账户的同类占仓和重入位移沿用现有capital_analyze；门卫真/假建议按现有规则共同进入资金账户。不能用独立交易组的筛选结果代替资金回放。','']+header()
    for c in COINS:
        for v in ('V0','V1','V2','V3'):lines.append(row(c,v,data[c][v]['capital_analysis']['d3']))
    lines+=['','## gate拒绝与无有效线','',
            '分母为“当时处于D3待命且本根强收盘”的gate评估次数；同一次待命可以多根评估，因此不是基线D3交易数。V3位置与时机拒因可重叠。','',
            '| 币 | 变体 | 评估 | 放行 | 拒绝 | 拒绝率 | 无有效线 | 无有效线拒绝率 | 无有效线原因 |',
            '|---|---|---:|---:|---:|---:|---:|---:|---|']
    for c in COINS:
        for v in ('V1','V2','V3'):
            x=data[c][v]['gate_summary'];missing='不适用' if x['no_valid_line'] is None else str(x['no_valid_line'])
            invalidrate='不适用' if x['no_valid_line'] is None else value(x['blocked_by_no_valid_line_ratio'],True)
            reasons='；'.join(f'{k}:{n}' for k,n in x['line_invalid_reasons'].items()) or '—'
            lines.append(f"| {c.upper()} | {v} | {x['evaluations']} | {x['passed']} | {x['blocked']} | {value(x['blocked_ratio'],True)} | {missing} | {invalidrate} | {reasons} |")
    lines+=['','## 口径A封版差异：仅诊断，最终旗子列禁止用于结论','',
            '原预核使用最终旗子序列，即使筛选available_at/index，仍依赖旗子事后是否存活，存在幸存旗子偏差。用户已裁决原V1/V3预核作废。当时快照由changes逐根还原；这些也是原D3信号同K事后筛选，不能代替V1～V3等待后可能改变入场时刻的真实重放。',
            '完整16行并排表、BTC idx286实例与原始记录保存在[a_precheck.md](a_precheck.md)和a_precheck.json；这两个证据文件保持原样。','']
    source_lines=(OUT/'a_precheck.md').read_text().splitlines()
    start=next(i for i,line in enumerate(source_lines) if line.startswith('| 币 | 变体 |'))
    end=next(i for i in range(start,len(source_lines)) if not source_lines[i].strip())
    lines+=source_lines[start:end]
    lines+=['', '## V0、源码与数据隔离','',
            '| 币 | 全买点逐笔对齐 | index/type/entry/stop/r | 完整资金账 |','|---|---:|---|---|']
    for c in COINS:
        proof=data[c]['V0']['comparison'];lines.append(f"| {c.upper()} | {proof['count']} | 全等 | 全等 |")
    lines+=['',f'旧测试与新测试共{total}项通过；按文件结果见test_results.json和各test_*.log。',
            '四币每种变体的所有非D3建议与冻结基线逐条全等（基线卖出提示后加的资金语境字段在对照前去掉）；gate允许记录与实际D3发射索引逐条全等。',
            '11个受保护文件逐一SHA-256比对：','', '| 文件 | 修改前SHA-256 | 修改后SHA-256 | 一致 |','|---|---|---|---|']
    for r in sha_rows:lines.append(f"| {r['file']} | {r['before']} | {r['after']} | 是 |")
    lines+=['','## 局限','',
            '样本薄、同趋势内交易不独立；只有一批历史数据，阈值经过先验观察，不是真正样本外。结果未加入未建模的手续费或滑点；BNB不纳入。位置线近似几何外推、有效性由两低点决定，不代表真实可交易支撑。V0完整逐根对账后共享其已验证的上游状态，变体没有重跑上游几何派生，但每根均重放独立信号与资金账。','']
    (OUT/'full_report.md').write_text('\n'.join(lines))
    summary={'preregistered':True,'BNB':'排除：仅8笔且已知数据缺陷','tests_passed':total,
             'v0':marker['comparisons'],'data_sha256':sha_rows,'non_d3_unchanged':nond3_proof,'coins':{}}
    for c in COINS:
        summary['coins'][c.upper()]={v:{k:data[c][v][k] for k in ('analysis','capital_analysis')} for v in ('V0','V1','V2','V3')}
        for v in ('V1','V2','V3'):summary['coins'][c.upper()][v]['gate_summary']=data[c][v]['gate_summary']
    write(OUT/'summary.json',summary)
    doc=['# D3位置与时机实验 v0.1','',
         '> 口径B为主要结果；现货4h，BTC/ETH/SOL/AR。BNB因仅8笔且已知数据缺陷排除。',
         '> 参数在本轮变体重放前固定；同批历史数据已被观察，本报告不是独立样本外验证。','',
         'V0=无额外过滤，V1=趋势线位置，V2=RSI6上穿40，V3=两者同时通过。每个变体从同一因果上游、独立逐根重放D3；gate拒绝不emit、waiting保持。',
         '位置线用当时可见的最后两L，第二点须严格抬高，收盘距线/ATR100位于[−0.25,1.0]才通过，无有效线不通过；时机为通达信价差RSI6前值≤40且当前>40。','',
         '**核心结果：D3独立交易记账**（笔数 / 胜率 / 期望R / 总R / 过门数 / 过门期望R）','',
         '| 币 | V0 | V1 | V2 | V3 |','|---|---|---|---|---|']
    for c in COINS:doc.append(f"| {c.upper()} | "+' | '.join(cell(data[c][v]['analysis']['d3']) for v in ('V0','V1','V2','V3'))+' |')
    doc+=['','**相对V0的D3期望R变化**（V1 / V2 / V3，独立交易，全部列出）：']
    for c in COINS:
        base=data[c]['V0']['analysis']['d3']['expectancy_r']
        changes=[]
        for v in ('V1','V2','V3'):
            estimate=data[c][v]['analysis']['d3']['expectancy_r']
            changes.append(value(estimate-base) if estimate is not None and base is not None else '—')
        doc.append(f"- {c.upper()}：{' / '.join(changes)} R。")
    doc+=['','**无有效线**：分母为待命且强收盘的gate评估次数，同次待命可能跨多根；不是被删掉的基线交易比例。']
    for c in COINS:
        vals=[]
        for v in ('V1','V3'):
            x=data[c][v]['gate_summary'];vals.append(f"{v} {x['blocked_by_no_valid_line']}/{x['evaluations']}（{value(x['blocked_by_no_valid_line_ratio'],True)}）")
        doc.append(f"- {c.upper()}：{'；'.join(vals)}。")
    doc+=['','**解释边界**：V0四币全部全买点按index/type/entry/stop/r逐笔全等，资金账也逐条全等。V1～V3各自从同一已验证因果上游逐根跑信号；出场和资金函数沿用原实现。门卫数与资金放行数不同；后者见完整报告。',
          '原A最终旗子筛选有事后存活偏差，已作废且不得用于结论；当时快照A也只是在原D3信号同K筛选，不等于否决后继续等待的B重放。原差异证据完整保留。',
          f'全部{total}项测试通过；11个受保护文件（含BNB）SHA-256逐一不变。未建模的成本、薄样本及同趋势内相关性均限制结论。',
          '', '[完整报告、资金口径、逐项SHA-256及A差异](../experiment_ti_v01/full_report.md) · [逐年表](../experiment_ti_v01/yearly.md) · [机器可读汇总](../experiment_ti_v01/summary.json)','']
    (REPORTS / 'experiment-ti-v01.md').write_text('\n'.join(doc))
    assert check_hashes()==before
    print('交付报告完成，测试',total,'项，受保护',len(sha_rows),'文件SHA-256全等')


if __name__ == "__main__":
    main()
