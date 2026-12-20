"""账本v0.3：复用冻结三年触发流，逐根资金重算+卖出语境派生，旧产物只读。"""
import argparse
from ..paths import ROOT, OUT as PA_OUT

REPORTS = PA_OUT / "reports"

import json, hashlib
from ._evidence import code_hashes
from collections import Counter
from copy import deepcopy
from tech_indicators.pa_crypto.flags import next_atr
from tech_indicators.pa_crypto.backtest import capital_analyze
from tech_indicators.pa_crypto.capital import annotate_sell_context

OUT = PA_OUT / 'diagnosis3y_capital_v03'
BASELINE = '37f5979'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False)+'\n')


def historical_capital(coin, source_hash):
    """可选的原提交冻结账本，须能核对同一份输入。"""
    path = PA_OUT / "history" / BASELINE / f"backtest_{coin}.json"
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    if record["baseline_commit"] != BASELINE or record["flags_sha256"] != source_hash:
        raise ValueError(f"{coin} 历史资金账本与触发流不同源")
    return record["capital"]


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    logic = code_hashes()
    old_btc = None
    sources = [PA_OUT / f'diagnosis3y/{kind}_{coin}.json'
               for coin in ('btc','eth','sol','bnb','ar') for kind in ('flags','backtest')]
    hashes = {str(p.relative_to(ROOT)):digest(p) for p in sources}
    rows = []
    for coin in ('btc','eth','sol','bnb','ar'):
        doc = json.loads((PA_OUT / f'diagnosis3y/flags_{coin}.json').read_text())
        raw = json.loads((PA_OUT / f'diagnosis3y/backtest_{coin}.json').read_text())
        atrs, prefix, previous, tr_sum = [], [], None, 0.0
        for bar in doc['bars']:
            prefix.append(bar);previous,tr_sum=next_atr(prefix,previous,tr_sum);atrs.append(previous)
        key = str((PA_OUT / f'diagnosis3y/flags_{coin}.json').relative_to(ROOT))
        old = historical_capital(coin, hashes[key])
        if coin == 'btc':
            old_btc = old
        new = capital_analyze(doc['opportunities'], doc['bars'], doc['realtime'], atrs)
        annotated, segments = annotate_sell_context(doc['opportunities'], new, len(doc['bars'])-1)
        assert len(annotated)==len(doc['opportunities'])
        for before,after in zip(doc['opportunities'],annotated):
            assert all(after[k]==v for k,v in before.items()), (coin,before['index'])
        enriched=deepcopy(doc);enriched['opportunities']=annotated
        enriched['capital_decisions']=new['capital_decisions']
        enriched['holding_segments']=segments
        enriched['capital_context_version']='v0.3'
        revised=deepcopy(raw);revised['capital']=new
        revised['sell_operation_counts']=dict(Counter(o['type'] for o in annotated if o.get('context')=='operation'))
        revised['sell_observation_counts']=dict(Counter(o['type'] for o in annotated if o.get('context')=='observation'))
        assert all(revised[k]==v for k,v in raw.items())
        write(OUT/f'flags_{coin}.json',enriched);write(OUT/f'backtest_{coin}.json',revised)
        passed=lambda c:sum(d['signal_passed_gate'] and d['status']=='allowed' for d in c['capital_decisions'])
        sellers=[o for o in annotated if o['direction']!='多']
        row={'coin':coin.upper(),'raw':raw['total'],'raw_by_gate':raw['by_gate'],
             'before':None if old is None else {'allowed':old['total']['count'],'passed_allowed':passed(old),'total':old['total'],'by_gate':old['by_gate']},
             'after':{'allowed':new['total']['count'],'passed_allowed':passed(new),'total':new['total'],'by_gate':new['by_gate']},
             'blocked_reasons':dict(Counter(d['reason'] for d in new['capital_decisions'] if d['status']=='blocked')),
             'sells_original':len(sellers),'operations':sum(o['context']=='operation' for o in sellers),
             'observations':sum(o['context']=='observation' for o in sellers),
             'no_position':sum(o['context_reason']=='无多头持仓' for o in sellers),
             'duplicate':sum(o['dedupe_reason'] is not None for o in sellers),
             'segments':len(segments)}
        assert row['operations']+row['observations']==row['sells_original']
        rows.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    assert all(digest(ROOT/p)==v for p,v in hashes.items())
    assert logic == code_hashes(), "重算期间源码变化"
    naive_summary = None
    if old_btc is not None:
        naive = [d for d in old_btc["capital_decisions"] if d["status"] == "allowed" or
                 d["reason"] == "止损位位移不足" and abs(d["shift"]) >= d["required_shift"]]
        naive_summary = {"allowed": len(naive), "passed_allowed": sum(d["signal_passed_gate"] for d in naive)}
    complete = all(row["before"] is not None for row in rows)
    proof={'version':'v0.3','all_passed':complete,'historical_code_comparison':'未验证','source_sha256':hashes,'inputs_unchanged':True,
           'frozen_logic_sha256':logic,'baseline_commit':BASELINE,'rows':rows,
           'invalid_naive_reclassification':naive_summary,
           'method':'五币逐根完整资金重放；原始独立trades和建议既有字段逐条不变；非触发流重算'}
    write(OUT/'validation.json',proof)
    report(proof)


def report(proof):
    fmt=lambda x:'—' if x is None else f'{x:.4f}'
    lines=['# 资金与卖出语境修订交付 v0.3','',
           '旧三年产物原样保留。新版位于 `output/pa/diagnosis3y_capital_v03/`，只重算资金组合并追加卖出语境，不重跑旗子、状态、S12、买点或p表。','',
           '## 组合对照','',
           '| 币 | 资金放行前→后 | 其中过门前→后 | 组合期望R前→后 | 过门组合期望R前→后 | 原卖出 | 操作 | 观察（无仓/重复） |',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in proof['rows']:
        a = r["before"] or {"allowed": "未验证", "passed_allowed": "未验证",
                            "total": {"expectancy_r": None}, "by_gate": {"true": {"expectancy_r": None}}}
        b = r["after"]
        lines.append(f"| {r['coin']} | {a['allowed']}→{b['allowed']} | {a['passed_allowed']}→{b['passed_allowed']} | {fmt(a['total']['expectancy_r'])}→{fmt(b['total']['expectancy_r'])} | {fmt(a['by_gate']['true']['expectancy_r'])}→{fmt(b['by_gate']['true']['expectancy_r'])} | {r['sells_original']} | {r['operations']} | {r['observations']}（{r['no_position']}/{r['duplicate']}） |")
    lines+=['','## 预核差异解释','',
            (f"旧决定直接取绝对值的预核结果 {proof['invalid_naive_reclassification']}，原参考值为 219/57。仅为预核，不能替代完整重放。"
             if proof["invalid_naive_reclassification"] else "缺少历史资金决策，预核 219/57 未验证。"),
            "历史提交 37f5979 源码一致性未验证。本次检查迁移后的源码和输入在重放期间保持不变。", "",
            '## 卖出归属与展示','',
            '重叠及共享端点持仓闭区间合并为连续有仓段，按index/available_at/原顺序累计。同段同类首次为operation，其余observation；无仓为observation。完整原建议既有字段逐条保留。观察提示不画红三角，但当根详情仍可查语境、重复原因及同类第N次。卖出提示不驱动仓位退出。','',
            '## 旧测试修订清单','',
            '- `test_short_bias_reentry_stop_higher_is_mirror_not_short_order`：short下止损降低10也达到绝对距离，原拒绝断言改为放行，位移为10。',
            '- `test_real_capital_raw_unmodified_and_expected_actual_results`：旧冻结90天数据BTC放行/拦截2/11改为6/7，AR4/14改为9/9；其余独立trade逐条一致与输入不变断言保留。',
            '- 其他旧测试断言不变。完整测试结果与交互验证另见提交交付。','',
            '## 隔离核验','',
            'validation.json包含10个旧源文件SHA-256、冻结flags/retro/state/signals/config源码SHA-256。新flags除了opportunities新增字段及新增资金/持仓段顶层字段外，原内容保留；所有旧建议键值逐条对照，原backtest全部顶层字段与独立trades原样保留。旧回测图更新前以git历史及独立archive文件保留。',
            '','## 限制','',
            '资金统计仍为独立R单位，不模拟现金余额、交易费、滑点或分批出场。所有门卫真假买点共同占资金槽，与旧规则一致；按门卫过滤后单独执行组合属于另一实验，不用子集减法代替。新卖出语境是资金模型派生，不宣称用户实际持仓。浏览器像素目检需在可启动浏览器的环境完成。','']
    (REPORTS / 'capital-context-delivery-v0.3.md').write_text('\n'.join(lines))


if __name__ == "__main__":
    main()
