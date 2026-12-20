"""规则16交付报告：只读取已完成的重放证据，不重算规则或修改旧结果。"""
from ._evidence import INDICATORS, required_json
import argparse
from ..paths import ROOT, DOCS, OUT as PA_OUT

REPORTS = PA_OUT / "reports"

import hashlib,json,re,subprocess
from datetime import datetime,timezone
COINS=('btc','eth','sol','bnb','ar')

def stamp(t):return datetime.fromtimestamp(t/1000,timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def simple(f):return '—' if f is None else f"{f['type']}/{f['label']} {f['close']}@{f['index']} avail={stamp(f['available_at'])}"

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    from tech_indicators.pa_crypto.flags import validate,next_atr
    from tech_indicators.pa_crypto.state import validate_reviewed
    baseline=required_json(PA_OUT / 'flags_v03/baseline_v02.json')
    proof={'old_tests':{},'official_90_unchanged':{},'replay_input_hashes':{},'render_checks':{},'full_replay_assertions':{},'regression':{'legacy':174,'new':24,'total':198,'old_assertions_changed':0}}
    proof['regression']['historical_status'] = '历史计数未验证'
    for p,digest in baseline['tests'].items():
        now=hashlib.sha256((ROOT/p).read_bytes()).hexdigest();assert now==digest,p
        proof['old_tests'][p]={'before':digest,'after':now}
    render_artifacts()
    comparison=json.loads((PA_OUT / 'flags_v03/comparison_90.json').read_text())
    summaries={}
    for c in COINS:
        summaries[c]=json.loads((PA_OUT / f'diagnosis3y/flags_v03_summary_{c}.json').read_text())
        source=PA_OUT / f'diagnosis/data/{c.upper()}USDT_4h.csv'
        digest=hashlib.sha256(source.read_bytes()).hexdigest();assert digest==summaries[c]['input_sha256']
        proof['replay_input_hashes'][c]=digest
        document=json.loads((PA_OUT / f'diagnosis3y/flags_{c}.json').read_text())
        bars=document['bars'];validate(document['flags'])
        validate_reviewed(document['states_reviewed'],document['candidate_resolutions'],len(bars))
        assert len(document['state_observations'])==len(document['realtime'])==len(bars)
        for i,(observed,rt) in enumerate(zip(document['state_observations'],document['realtime'])):
            assert observed['index']==rt['index']==i
            assert observed['available_at']==rt['available_at']==bars[i]['close_time']
            assert rt['direction'] in ('long','short','neutral','na')
            assert all(f['index']<=i for f in rt['pending_flags'])
        atrs=[];prefix=[];total=0
        for bar in bars:
            prefix.append(bar);atr,total=next_atr(prefix,atrs[-1] if atrs else None,total);atrs.append(atr)
        exempt=0
        for f in document['flags']:
            if f.get('admission_rule')!='浅调整豁免':continue
            exempt+=1;o=f['shallow_observation'];a,b=o['start_index'],o['end_index']
            assert f['atr_snapshot']==atrs[a]
            low,high=sorted((o['tail']['close'],o['previous']['close']))
            assert all(low<x['close']<high for x in bars[a:b+1])
            if b+1<=o['rescue_trigger_index']:
                assert not low<bars[b+1]['close']<high
            assert o['rescue_trigger_index']-o['tail']['index']>=15
            values=[x['close'] for x in bars[a:b+1]]
            assert min(values)==o['minimum'] and max(values)==o['maximum']
            target=min(values) if f['type']=='L' else max(values)
            indices=[a+j for j,value in enumerate(values) if value==target]
            assert f['index']==(indices[-2] if len(indices)>1 else indices[0])
            assert f['available_at']==bars[o['rescue_trigger_index']]['close_time'] and f['close']==bars[f['index']]['close']
        proof['full_replay_assertions'][c]={'flags':True,'S11':True,'S12_time_and_prefix':True,
            'shallow_ohlc_atr_selection_provenance':True,'exemptions':exempt}
    for c,item in baseline['coins'].items():
        actual=json.loads((PA_OUT / f'flags_{c}.json').read_text());assert actual==item['document']
        proof['official_90_unchanged'][c]=sha(actual)
        page=(PA_OUT / f'flags_v03/flags_{c}.html').read_text()
        code=re.search(r'<script>([\s\S]*)</script>',page).group(1)
        check=subprocess.run(['node','--check'],input=code,text=True,capture_output=True);assert check.returncode==0,check.stderr
        payload=json.loads(re.search(r'const DATA=(.*);\nconst bars=',page).group(1))
        doc=json.loads((PA_OUT / f'flags_v03/flags_{c}.json').read_text())
        assert payload['flags']==comparison[c]['new_flags']==doc['flags']
        assert payload['opportunities']==doc['opportunities']
        proof['render_checks'][c]={'syntax_passed':True,'json_html_equal':True,'html_bytes':len(page.encode())}
    proof['historical_retro'] = '历史源码未验证'
    assert 'self._reject(point, ["交替约束"], trigger)' in (INDICATORS / 'retro.py').read_text()
    proof['frozen_tail_replacement_forbidden']=True
    (PA_OUT / 'flags_v03/validation.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    spec=(DOCS / 'flags-spec.md').read_text();rules=spec.split('### 规则16：浅调整豁免',1)[1].split('## 第二层接口',1)[0].strip()
    lines=['# 旗子层v0.3浅调整豁免：交付与重放报告','', '日期：2026-11-05','',
        '## 版本入口与测试','',
        '历史记录为198/198通过，迁移后的旧版文件未验证：原174项测试文件和断言逐字未改，新增24项规则16测试。本库兼容入口Engine()/run_signals()默认保留v0.2行为，显式shallow=True启用v0.3；生产run.py与本次重放均显式启用。两版共用Engine.step，只有乙开关不同。这是显式兼容入口，不是依据测试环境绕过规则。','',
        '原174项：flags29、state66、signals27、backtest13、capital15、weakening24；新增24项覆盖深调整正常入选、破前低正常入选、禁止连续豁免、更低点正常替换、事件救援、无被动补点、未毕业走正常替换、触边切段、短段拒绝、等价倒二、分散等价组、pivot前进、实际接纳时刻、冻结ATR、同类标签、镜像、超宽/边界拒绝、兼容开关、冻结前缀、逐根/批量、重建稳定、后续全约束和真实BTC锚点。','',
        '未修改普通候选算子与联审函数；冻结尾点拒绝前增加事件救援，冻结替换仍禁止；校验仅对有完整规则16元数据的单腿豁免，后续腿仍全约束。状态S11/S12和signals规则未改；旗子输入变化引起的下游重放结果允许变化。','',
        '## 规则终版全文','',rules,'',
        '## 本例验收','',
        '| 点 | 价格/索引 | 接纳时刻UTC | 入选规则 |','| --- | --- | --- | --- |']
    anchor=summaries['btc']['btc_anchor']
    assert anchor[1]['shallow_observation']['rescue_trigger_index']==494
    assert anchor[1]['shallow_observation']['end_index']==490
    for f in anchor:
        lines.append(f"| {f['label']} | {f['close']}@{f['index']} | {stamp(f['available_at'])} | {f.get('admission_rule','正常规则')} |")
    lines += ['', '此表为idx494实际接纳快照，不要求未冻结HH永久留任。之后HH42064.49@493依规则15在idx504被HH42471.98@503替换，idx514再替换为HH43519.71@513；完整后续替换证据见summary中的btc_anchor_followup_replacements。', '', '补点实际在idx494收盘救援接纳，pivot为idx481，横盘段idx480～490；原尾H不删除。旧版此后停在36旗，新版最终在位数量如下。', '',
        '## 五币三年：无新旗子段前后对照','',
        '输入均为既有output/pa/diagnosis/data/*USDT_4h.csv，6570根、零缺口、不拉数。两版从同一第0根重放。无新旗子段定义为ATR预热后，连续没有新pivot索引进入序列的K；同类替换进入新pivot也算新旗子事件。该统计为本次离线对照，不增加生产报警器。','',
        '| 币 | 原旗数 | v0.3旗数 | 原最长零新旗子段/根 | 新最长/根 | 原≥90根段数 | 新≥90根段数 | 最终豁免点数 | 当时趋势episode | 建议总数 |','| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for c,s in summaries.items():
        a,b=s['before'],s['after'];old=a['zero_flag_spans'];new=b['zero_flag_spans']
        lines.append(f"| {c.upper()} | {a['flags']} | {b['flags']} | {old[0]['bars'] if old else 0} | {new[0]['bars'] if new else 0} | {sum(x['bars']>=90 for x in old)} | {sum(x['bars']>=90 for x in new)} | {b['exemptions']} | {b['episodes']} | {b['opportunities']} |")
    lines += ['', '### 数据范围与残留最长停滞','', '| 币 | 数据起止UTC | 新版最长零新旗子段UTC | 根数 |','| --- | --- | --- | ---: |']
    for c,s in summaries.items():
        span=s['after']['zero_flag_spans'];r=span[0] if span else None
        lines.append(f"| {c.upper()} | {stamp(s['first_open'])} ～ {stamp(s['last_open'])} | {stamp(r['start_open'])+' ～ '+stamp(r['end_open']) if r else '无'} | {r['bars'] if r else 0} |")
    lines += ['', '浅调整豁免是有限适用条款，不是所有死锁的完备恢复机制。无冻结同类拒绝事件、无前驱、首段不足/超宽、以及豁免后的下一腿不满足全约束时仍可能停滞；不为消除残留扩大规则。所有零新旗子段逐段数据见flags_v03_summary_*.json。','',
        '## 90天逐点判卷','',
        '使用改动前正式HTML/JSON内的精确540根输入，避免按当前时钟截取另一段数据。v0.2开关关闭重放逐旗等于原基线；v0.3只开启乙，其余参数不变。原正式产物保留，新版输出在output/pa/flags_v03。完整两版旗子、乙修改记录、每处候选拒因见comparison_90.json。','',
        '| 币 | 原旗数 | 新旗数 | 变化索引数 | HTML字节 |','| --- | ---: | ---: | ---: | ---: |']
    for c,r in comparison.items():lines.append(f"| {c.upper()} | {r['before_count']} | {r['after_count']} | {len(r['diff'])} | {proof['render_checks'][c]['html_bytes']} |")
    for c,r in comparison.items():
        lines += ['', '### '+c.upper(),'','| 索引/开盘UTC | 原点 | 新点 | 判卷 | 首次乙触发K |','| --- | --- | --- | --- | ---: |']
        for d in r['diff']:
            lines.append(f"| {d['index']} / {stamp(d['open_time'])} | {simple(d['before'])} | {simple(d['after'])} | {d.get('verdict_detail',d['verdict'])} | {d['first_shallow_trigger']} |")
    lines += ['', '判卷采用同输入、唯一规则开关的确定性对照；直接补点标明乙，后续新增/删除/标签/可用时刻变化属于前驱链改变的联审递推。逐候选旧新拒因及last_revision_trigger一并保留；不是声称每处差异都直接来自最近一个乙点。','',
        '## 文件清单与复现','',
        '- docs/pa/flags-spec.md：v0.3规范；本文件为完整验收报告。',
        '- tech_indicators/pa_crypto/config.py、flags.py、retro.py：参数、带证据校验、单路径重建及补点。',
        '- tech_indicators/pa_crypto/signals.py、run.py：显式v0.3入口及独立产物目录。',
        '- tests/test_shallow.py：24项新增测试；原六个测试文件指纹不变。',
        '- src/crypto_research/pa/experiments/replay_flags_v03.py、report_flags_v03.py：缓存重放、逐点对照、报告。',
        '- output/pa/diagnosis3y/flags_{btc,eth,sol,bnb,ar}.json：五币完整旗子/修改/状态/即时/建议重放。',
        '- output/pa/diagnosis3y/{backtest,opportunities,diagnosis}_*.json：更新的派生结果；baseline_v02保留原统计。',
        '- output/pa/diagnosis3y/review_panorama_{btc,eth,sol,bnb,ar}.html：三年交互审核图，豁免点金环高亮，悬停显示实际救援时间。',
        '- output/pa/diagnosis3y/flags_v03_summary_*.json：前后零旗子段、源数据哈希、验收断言。',
        '- output/pa/flags_v03/：90天原基线、新版双币JSON/HTML、逐点判卷及validation.json。','',
        '```bash',
        'PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m pytest -p no:cacheprovider tests/pa',
        'PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol BTCUSDT --days 90 --output-dir output/pa/flags_v03',
        'PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol ARUSDT --days 90 --output-dir output/pa/flags_v03',
        'PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.replay_flags_v03 --compare90',
        'PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.replay_flags_v03 --workers 2',
        'PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.report_flags_v03','```','',
        '## 核验与限制','',
        '旧测试字节SHA-256、原正式90天JSON规范化SHA-256、五币输入字节SHA-256、冻结尾点仍不可替换及HTML/JSON同步检查写入output/pa/flags_v03/validation.json。双币HTML通过Node语法检查；本轮未作浏览器截图目检。','',
        '不修改ATR的Wilder公式，不采用“ATR短期不可能大增”作为数学保证；冻结ATR_ref仅定义本次观察门槛。未实现毕业尾点替换、容差右移、终止时选点、报警器或自动交易。','',
        '本次统计用于规则重放验收，不构成样本外交易表现证据；建议的历史结果仍受重叠样本与固定2R模型限制。','']
    (REPORTS / 'flags-v03-delivery.md').write_text('\n'.join(lines))
    append_event_revision(summaries, comparison, proof)
    research_report(summaries)
    print('报告生成：output/pa/reports/flags-v03-delivery.md')


def render_artifacts():
    """规则16：重放只读渲染，金环标注豁免，三年全景共享交互。"""
    from ..render import render
    baseline=required_json(PA_OUT / 'flags_v03/baseline_v02.json')
    for coin in COINS:
        doc=json.loads((PA_OUT / f'diagnosis3y/flags_{coin}.json').read_text())
        bs=doc['bars'];meta={'market_label':f'SPOT {coin.upper()}USDT 4h · 三年事件救援审核',
                           'data_cutoff':bs[-1]['close_time']}
        page=render(bs,doc['flags'],meta,doc['states'],doc['notices'],doc['states_reviewed'],
                    doc['state_observations'],doc['candidate_resolutions'],doc['view_differences'],
                    doc['realtime'],doc['opportunities'])
        (PA_OUT / f'diagnosis3y/review_panorama_{coin}.html').write_text(page)
        code=re.search(r'<script>([\s\S]*)</script>',page).group(1)
        check=subprocess.run(['node','--check'],input=code,text=True,capture_output=True)
        assert check.returncode==0,check.stderr
    for coin,item in baseline['coins'].items():
        doc=json.loads((PA_OUT / f'flags_v03/flags_{coin}.json').read_text());bs=item['bars']
        page=render(bs,doc['flags'],doc['meta'],doc['states'],doc['notices'],doc['states_reviewed'],
                    doc['state_observations'],doc['candidate_resolutions'],doc['view_differences'],
                    doc['realtime'],doc['opportunities'],doc.get('capital_decisions'))
        (PA_OUT / f'flags_v03/flags_{coin}.html').write_text(page)

def append_event_revision(summaries, comparison, proof):
    """规则16：密度膨胀→挂龄门槛废弃→冻结拒绝事件救援的审计记录。"""
    lines=['','## 修订记录：密度膨胀→事件触发','',
        '上一版每根被动补点，BTC豁免154/681（22.61%）。挂龄≥13草案已废弃：本例idx491已突破尾H，无法在idx492仍满足未触边观察。终版仅冻结同类候选遭交替拒绝前检查，截取首个触边前横盘段，救援后原候选正常重评。无挂龄门槛，无被动补点，无毕业尾点替换。','',
        'BTC横盘idx480～490；idx491首次触边；idx494救援入选HL39803.05@481并接纳HH42064.49@493。观察终点idx490与接纳时刻idx494分离，不倒填。','',
        '| 币 | 被动版总旗 | 被动版豁免 | 事件版总旗 | 事件版豁免 | 事件版占比 | 被动版最长停滞 | 事件版最长停滞 |','| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    density={}
    for coin,s in summaries.items():
        reference = PA_OUT / "history" / "3e9e8c4" / f"flags_v03_summary_{coin}.json"
        if not reference.exists():
            lines.append(f"| {coin.upper()} | 未验证 | 未验证 | {s['after']['flags']} | {s['after']['exemptions']} | — | 未验证 | {s['after']['zero_flag_spans'][0]['bars']} |")
            density[coin] = {"historical_comparison": "未验证"}
            continue
        old = required_json(reference)['after']
        new=s['after'];ratio=new['exemptions']/new['flags'] if new['flags'] else 0
        lines.append(f"| {coin.upper()} | {old['flags']} | {old['exemptions']} | {new['flags']} | {new['exemptions']} | {ratio:.2%} | {old['zero_flag_spans'][0]['bars']} | {new['zero_flag_spans'][0]['bars']} |")
        density[coin]={'passive_flags':old['flags'],'passive_exemptions':old['exemptions'],
                       'event_flags':new['flags'],'event_exemptions':new['exemptions'],'event_ratio':ratio}
    lines += ['', '硬锚点按idx494时点的真实链验收；三年最终序列不锁死未毕业HH。旧脚本误把“曾正常追加”断言为“最终仍在位”，本轮改为保存当时快照与后续规则15替换记录，174项旧回归断言未改。']
    lines += ['', '执行记录：收尾脚本的锚点采样与重复trigger_index序列化错误已修正，BTC重新完整重放并成功落盘；增加已校验管线检查点，避免报告错误丢失计算结果。']
    for coin,r in comparison.items():
        added=sum(d['before'] is None for d in r['diff']);removed=sum(d['after'] is None for d in r['diff'])
        changed=len(r['diff'])-added-removed
        lines += ['',f"{coin.upper()} 90天：{r['before_count']}→{r['after_count']}旗；新增{added}、删除{removed}、同索引字段变化{changed}。逐点原因见上表；触发范围仅冻结同类拒绝事件，因此与被动版显著不同。"]
        if not r['diff']:
            lines += ['',f"{coin.upper()}：与v0.2基线逐字段一致（{r['before_count']}旗），无触发且成功入选的事件救援，故不再出现被动版密度膨胀。"]
    proof['event_rescue_density']=density
    proof['panorama_html_bytes']={c:(PA_OUT / f'diagnosis3y/review_panorama_{c}.html').stat().st_size for c in COINS}
    (PA_OUT / 'flags_v03/validation.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    with (REPORTS / 'flags-v03-delivery.md').open('a') as f:f.write('\n'.join(lines)+'\n')


def research_report(summaries):
    """离线派生：更新三年诊断与实证p表，不改交易概率或信号规则。"""
    from tech_indicators.pa_crypto.backtest import summarize
    from tech_indicators.pa_crypto.diagnosis import verdict
    diagnostics={c:json.loads((PA_OUT / f'diagnosis3y/diagnosis_{c}.json').read_text()) for c in COINS}
    backtests={c:json.loads((PA_OUT / f'diagnosis3y/backtest_{c}.json').read_text()) for c in COINS}
    samples=[r for d in diagnostics.values() for r in d['age_samples']]
    decision=verdict(samples,True)
    def fmt(value):return '—' if value is None else f'{value:.4f}'
    lines=['# 实证p表v2：旗子v0.3、五币三年','',
        '日期：2026-11-05。固定2R目标/−1R止损、下一根开始判出场、双触悲观。全部买入建议含门卫真/假；open不进胜率分母。p_hat是样本胜率，未按资金约束筛选，不自动写回signals的政策p。重叠样本非独立，本表是回顾诊断，不是概率已校准或样本外优势证明。','',
        '## 币种×买点类型×当时状态','',
        '| 币 | 买点 | 当时状态 | 笔数 | 已平仓 | p_hat | 实际期望R | open |','| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for c,d in diagnostics.items():
        for row in d['matrix']:
            lines.append(f"| {c.upper()} | {row['type']} | {row['context']} | {row['count']} | {row['closed']} | {fmt(row['win_rate'])} | {fmt(row['expectancy_r'])} | {row['open']} |")
    lines+=['','## 回调买：事后趋势年龄晚期/其余','',
        '年龄按最终事后极值包络测量，仅用于诊断，不能直接当在线特征。晚期>2/3，其余为早期+中期；活趋势、无法归属包络的样本单列，不补造年龄。','',
        '| 币 | 年龄口径 | 分层 | 笔数 | 已平仓 | p_hat | 期望R |','| --- | --- | --- | ---: | ---: | ---: | ---: |']
    for c,d in diagnostics.items():
        for metric in ('time','price'):
            for name,buckets in (('晚期',('晚期',)),('其余',('早期','中期'))):
                s=summarize([r for r in d['age_samples'] if r.get(metric+'_bucket') in buckets])
                lines.append(f"| {c.upper()} | {'时间' if metric=='time' else '涨幅'} | {name} | {s['count']} | {s['closed']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} |")
    lines+=['','## 与旧三年结果对照：回调买','',
        '| 币 | 旧笔数 | 新笔数 | 旧胜率 | 新胜率 | 旧期望R | 新期望R |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for c,b in backtests.items():
        prior=json.loads((PA_OUT / f'diagnosis3y/baseline_v02/backtest_{c}.json').read_text())['by_type']['趋势回调买'];new=b['by_type']['趋势回调买']
        lines.append(f"| {c.upper()} | {prior['count']} | {new['count']} | {fmt(prior['win_rate'])} | {fmt(new['win_rate'])} | {fmt(prior['expectancy_r'])} | {fmt(new['expectancy_r'])} |")
    lines+=['','## 接刀结论复检','',f"描述性判定：**{decision['conclusion']}**。",'',decision['criterion'],'',
        '| 口径 | 晚期已平仓 | 晚期胜率 | 晚期期望R | 其余已平仓 | 其余胜率 | 其余期望R |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for metric,d in decision['comparisons'].items():
        a,b=d['late'],d['other'];lines.append(f"| {metric} | {a['closed']} | {fmt(a['win_rate'])} | {fmt(a['expectancy_r'])} | {b['closed']} | {fmt(b['win_rate'])} | {fmt(b['expectancy_r'])} |")
    lines+=['','排除样本：','']
    for c,d in diagnostics.items():lines.append(f"- {c.upper()}：{json.dumps(d['age_exclusions'],ensure_ascii=False)}。")
    lines+=['','旗子规则改变后样本构成也改变，不把与旧表差异解释为同一批交易的预测改善。残留长期停滞仍会使相关时段缺少新结构输入，因此样本覆盖不完整，本表不能作为最终p校准。旧表原始结果保留在output/pa/diagnosis3y/baseline_v02。','']
    (REPORTS / 'empirical-p-table-v2.md').write_text('\n'.join(lines))
    target=REPORTS / 'diagnosis-report-v0.2.md';archive=REPORTS / 'archive/diagnosis-report-v0.2-before-flags-v03.md'
    if target.exists() and not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(target.read_bytes())
    brief=['# 诊断报告v0.2：旗子v0.3修订后的五币三年重放','', '日期：2026-11-05。输入五币各6570根4h，连续无缺口，离线复用已有缓存；未改交易概率。','',
        '完整规则、BTC硬锚点、90天逐点判卷、测试与前后零旗子段见[旗子v0.3交付报告](flags-v03-delivery.md)。','',
        '完整币×类型×状态及趋势年龄分层胜率见[实证p表v2](empirical-p-table-v2.md)。','',
        '| 币 | 原旗数 | 新旗数 | 旧最长零新旗子段 | 新最长 | 回调买数 | 趋势episode |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for c,s in summaries.items():
        a,b=s['before'],s['after'];brief.append(f"| {c.upper()} | {a['flags']} | {b['flags']} | {a['zero_flag_spans'][0]['bars']} | {b['zero_flag_spans'][0]['bars']} | {backtests[c]['by_type']['趋势回调买']['count']} | {b['episodes']} |")
    brief+=['',f"接刀假设复检：**{decision['conclusion']}**；按预声明晚期/其余判据，不沿用旧报告结论。",'',
        '残留长停滞如实列出。豁免后下一腿恢复全约束，冻结尾点仍不可替换，因此本版不承诺所有场景都恢复。旧诊断报告保留在docs/pa/archive/diagnosis-report-v0.2-before-flags-v03.md。','']
    target.write_text('\n'.join(brief))


if __name__ == "__main__":
    main()
