"""五币年度弱化对照重放、隔离核对及报告。"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from statistics import median

from tech_indicators.pa_crypto import config as cfg
from tech_indicators.pa_crypto.backtest import summarize
from tech_indicators.pa_crypto.retro import Engine
from tech_indicators.pa_crypto.signals import SignalEngine
from tech_indicators.pa_crypto.state import StateEngine
from tech_indicators.pa_crypto.weakening import (
    compare_legacy, cut_time, evaluate, fit_age_threshold, policy, replay_detector,
)

from ..paths import DOCS, OUT, ROOT

YEAR_BARS = 365 * 6
COINS = ("btc", "eth", "sol", "bnb", "ar")


def write(path, value):
    """实验E1：只写独立过滤实验目录，不改诊断与v0.1存档。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def sha(value):
    """实验E1：规范化JSON哈希，供状态六件套和触发全集隔离验证。"""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def replay(bars):
    """实验E2：原旗子/状态逐根推进一次，记录因果输入以重放敏感性检测器。"""
    flags, state, signals, contexts = Engine(), StateEngine(), SignalEngine(), []
    for index, bar in enumerate(bars):
        flags.step(bar)
        state.update(flags.flags, flags.bars, flags.atrs, flags.frozen)
        current = state.states[-1]
        contexts.append({k: deepcopy(current[k]) for k in ("type", "available_at", "trigger_flags")})
        signals.step(flags.bars, flags.atrs, flags.flags, current, state.realtime[-1])
        if (index + 1) % 500 == 0:
            print(f"  重放 {index + 1}/{len(bars)}", flush=True)
    signals.validate(bars)
    return flags, state, signals, contexts


def experiment(root=None):
    """实验 E1–E5：同一年度的五币 G0 账本，规格和诊断输入均只读。"""
    out = OUT if root is None else root / OUT.relative_to(ROOT)
    output = out / "weakening"
    window = None
    data, training_ages = {}, []
    for coin in COINS:
        print(coin.upper() + " G2主版本", flush=True)
        source = json.loads((out / "diagnosis" / f"flags_{coin}.json").read_text())
        bars = source["bars"]
        if source["symbol"] != coin.upper() + "USDT" or len(bars) != YEAR_BARS:
            raise ValueError(f"{coin} 需要同币完整年度诊断输入")
        bounds = (bars[0]["open_time"], bars[-1]["close_time"])
        if window is not None and bounds != window:
            raise ValueError("五币年度时间窗不一致")
        window = bounds
        if any("weakening_filtered" in o for o in source["opportunities"]):
            raise ValueError(f"{coin} 需要未启用弱化的 G0 诊断输入")
        flags, state, signals, contexts = replay(bars)
        changes = compare_legacy(source["opportunities"], signals.opportunities)
        proof = {}
        for key, value in (("flags", flags.flags), ("changes", flags.changes), ("rejections", flags.rejections),
                           ("states", state.states), ("states_reviewed", state.states_reviewed),
                           ("state_observations", state.observations), ("candidate_resolutions", state.candidate_resolutions),
                           ("notices", state.notices), ("run_analysis", state.metadata()), ("realtime", state.realtime),
                           ("signal_rejections", signals.rejections)):
            assert value == source[key], coin + " " + key + " 隔离失败"
            proof[key] = sha(value)
        split_at = cut_time(bars[0]["open_time"])
        split = next(i for i, b in enumerate(bars) if b["open_time"] >= split_at)
        history = signals.weakening.history
        training_ages.extend(history[o["index"]]["seal_age_bars"] for o in source["opportunities"]
                             if o["type"] == "趋势回调买" and o["index"] < split and history[o["index"]]["seal_age_bars"] is not None)
        replayed = replay_detector(bars, flags.changes, contexts, flags.atrs, state.realtime, cfg.K_DEEP)
        assert replayed.history == history, "敏感性输入重建与在线检测不一致"
        sensitivities = {}
        for k in (1.0, 1.5):
            sensitivities[str(k)] = replay_detector(bars, flags.changes, contexts, flags.atrs, state.realtime, k).history
        data[coin] = {"source": source, "bars": bars, "atrs": flags.atrs, "rt": state.realtime,
                      "history": history, "signals": signals.opportunities, "events": signals.weakening.events,
                      "sensitivities": sensitivities, "split": split, "split_at": split_at}
        write(output / f"signals_g2_{coin}.json", {"opportunities": signals.opportunities,
              "weakening_history": history, "weakening_events": signals.weakening.events})
        write(output / f"isolation_{coin}.json", {"passed": True, "field_hashes": proof, "opportunity_changes": changes})
        print(coin.upper() + f" 完成：回调{sum(o['type']=='趋势回调买' for o in signals.opportunities)}，E/门卫改动{len(changes)}", flush=True)
    threshold = fit_age_threshold(training_ages)
    results, sensitivity_results = {}, {}
    for coin, item in data.items():
        base = item["source"]["opportunities"]
        groups = {"G0": base, "G1": policy(base, item["history"], "G1", threshold), "G2": item["signals"]}
        results[coin] = evaluate(base, groups, item["bars"], item["rt"], item["atrs"], item["split"])
        write(output / f"experiment_{coin}.json", results[coin])
        sensitivity_results[coin] = {}
        for k, history in item["sensitivities"].items():
            variants = {"G2": policy(base, history, "G2")}
            sensitivity_results[coin][k] = evaluate(base, variants, item["bars"], item["rt"], item["atrs"], item["split"])
        write(output / f"sensitivity_{coin}.json", sensitivity_results[coin])
    write(output / "manifest.json", {"version": "v0.2", "K_deep": cfg.K_DEEP, "T_age": threshold,
          "T_age_method": "前9个月所有因果回调触发的seal_age_bars之2/3分位向上取整，不用收益标签",
          "training_age_count": len(training_ages), "split": {c: d["split_at"] for c, d in data.items()}})
    reports = out / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    report = make_report(root, data, results, sensitivity_results, threshold)
    (reports / "backtest-report-v0.2.md").write_text(report, encoding="utf-8")
    print("五币三组四视角实验报告已生成", flush=True)


def make_report(root, data, results, sensitivities, threshold):
    """实验E5：完整成本、同根/恢复机会、覆盖率、局限全文和in-sample声明。"""
    docs = DOCS if root is None else root / DOCS.relative_to(ROOT)
    out = OUT if root is None else root / OUT.relative_to(ROOT)

    def fmt(v):
        return "—" if v is None else f"{v:.4f}"
    def combined(period, group, view, source=results):
        counts = [d[period][group]["views"][view] for d in source.values()]
        closed = sum(s["closed"] for s in counts)
        wins = sum(s["wins"] for s in counts)
        return {"count": sum(s["count"] for s in counts), "win_rate": wins / closed if closed else None,
                "expectancy_r": (3 * wins - closed) / closed if closed else None,
                "closed": closed}
    lines = ["# signals v0.2：势能衰减三组对照报告", "", "日期：2026-11-04", "",
        "> **in-sample声明：整年数据已经参与诊断与方案选择。前9个月/后3个月仅为回溯时间外验证，严格hold-out依靠未来数据。重叠建议、同一趋势内样本非独立，不能以样本内改善证明优势。**", "",
        f"主版本K_deep=1.25，1.0/1.5仅敏感性对照。G1仅研究，T_age={threshold}根：训练期所有回调触发在线seal_age_bars的2/3分位向上取整，不使用收益、最终趋势长度或事后年龄标签选阈值。", "",
        f"原p及engine_version保留基础触发引擎值；effective_p取0.45或策略降档0.30，E与passed_gate按有效p重算。其他旧字段逐条不改。每币旧字段对照及全部E/门卫变化见{out}/weakening/isolation_*.json。v0.1报告和结果存档不覆盖。", "",
        "## 三组核心表（回调买，过滤后执行集）", "",
        "| 时段 | 组 | 笔数 | 已平仓 | 胜率 | 期望R/笔 | 新增拦赢家 | 新增拦亏家 | 新增拦open | 净过滤收益R |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for period in ("全年", "训练期", "验证期"):
        for group in ("G0", "G1", "G2"):
            s = combined(period, group, "过滤后执行集")
            costs = [r[period][group]["cost"] for r in results.values()]
            lines.append(f"| {period} | {group} | {s['count']} | {s['closed']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} | {sum(c['removed_winners'] for c in costs)} | {sum(c['removed_losses'] for c in costs)} | {sum(c['removed_open'] for c in costs)} | {sum(c['net_filter_gain_r'] for c in costs):+g} |")
    lines += ["", "胜率列为0–1比例。净过滤收益=避免的−1R亏损数−错过的+2R赢家数×2；只对原门卫通过而新门卫不通过的新增拦截计收益，原已不过门样本不冒充收益。open不进胜率、期望和净收益。训练结果按训练末端截断出场；验证执行资金账延续完整历史，不在切点重置。G1训练表现为回溯in-sample，阈值验证期冻结。", "",
        "## 四视角（全年，回调买）", "", "| 组 | 视角 | 笔数 | 胜率 | 期望R/笔 |", "| --- | --- | ---: | ---: | ---: |"]
    for group in ("G0", "G1", "G2"):
        for view in ("全建议研究账", "原门卫执行集", "过滤后执行集", "执行资金口径"):
            s = combined("全年", group, view)
            lines.append(f"| {group} | {view} | {s['count']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} |")
    lines += ["", "全建议研究账触发全集不变；原门卫执行集为共同基线。现有研究口径B仍定义为真假门卫全流，本报告第四视角是另列的执行资金口径，先筛本组passed_gate再完整重放，不能用减法代替组合模拟。", "",
              "## 三类买点合计（全年，补充完整组合）", "",
              "| 组 | 视角 | 笔数 | 已平仓 | 胜率 | 期望R/笔 |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for group in ('G0', 'G1', 'G2'):
        for view in ('全建议研究账', '原门卫执行集', '过滤后执行集', '执行资金口径'):
            pool = []
            for result in results.values():
                period = result['全年']
                source = period[group]['research'] if view == '全建议研究账' else period['G0']['execution'] if view == '原门卫执行集' else period[group]['execution'] if view == '过滤后执行集' else period[group]['capital']
                pool.extend(source['trades'])
            s = summarize(pool)
            lines.append(f"| {group} | {view} | {s['count']} | {s['closed']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} |")
    lines += ["", "三属性叠加突破与普通突破建议逐条保持原样；这里的三类合计包含两类对照，不与上面的回调买专表混用。", "",
        "## 分币执行结果（全年）", "", "| 币种 | 组 | 笔数 | 胜率 | 期望R | 净过滤收益R |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for coin, output in results.items():
        for group in ("G0", "G1", "G2"):
            value = output["全年"][group];s = value["views"]["过滤后执行集"]
            lines.append(f"| {coin.upper()} | {group} | {s['count']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} | {value['cost']['net_filter_gain_r']:+g} |")
    lines += ["", "## 两票建立与覆盖率", "", "| 币种 | episode数 | 首次两票次数 | 降档建议数 | 同根建立的降档建议 | 有线bar/趋势bar |", "| --- | ---: | ---: | ---: | ---: | --- |"]
    for coin, item in data.items():
        hist = item["history"];rows = [o for o in item["signals"] if o.get("weakening_filtered")]
        episodes = {r["trend_episode_ref"]["seal_available_at"] for r in hist if r["trend_episode_ref"]}
        established = {r["established_at"] for r in hist if r["established_at"] is not None}
        lines.append(f"| {coin.upper()} | {len(episodes)} | {len(established)} | {len(rows)} | {sum(o['same_bar_multihit'] for o in rows)} | {sum(r['line_available'] for r in hist)}/{sum(r['trend_episode_ref'] is not None for r in hist)} |")
    lines += ["", "## 首票与两票时点（相对首次盖章，单位为4h根数）", "",
              "| 币种 | 穿线覆盖episode | LH计票episode | 加深覆盖episode | 强阴线覆盖episode | 首票年龄中位数 | 两票年龄中位数 | 首票至两票中位数 |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for coin, item in data.items():
        episodes = {}
        for snapshot in item['history']:
            if snapshot['trend_episode_ref']:
                episodes[snapshot['trend_episode_ref']['seal_available_at']] = snapshot
        first_ages, two_ages, delays = [], [], []
        coverage = {category: 0 for category in ('趋势线穿越', 'LH', '回调加深', '强阴线')}
        for snapshot in episodes.values():
            evidence = snapshot['weakening_evidence']
            seal = snapshot['trend_episode_ref']['seal_available_at']
            for category in coverage:
                coverage[category] += any(e['category'] == category for e in evidence)
            if evidence:
                first = min(e['available_at'] for e in evidence)
                first_ages.append((first - seal) / cfg.BAR_MS)
                if snapshot['established_at'] is not None:
                    two_ages.append((snapshot['established_at'] - seal) / cfg.BAR_MS)
                    delays.append((snapshot['established_at'] - first) / cfg.BAR_MS)
        stats = [fmt(median(values)) if values else '—' for values in (first_ages, two_ages, delays)]
        lines.append('| ' + ' | '.join([coin.upper(), *map(str, coverage.values()), *stats]) + ' |')
    lines += ["", "## 机会成本分层（G2全年，新增拦截）", "", "| 分层 | 拦赢家 | 拦亏家 | 毛错过收益R | 避免亏损R | 净R |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    layers = {"同根建立": [], "跨根建立": [], "创新HH后仍降档": []}
    for coin, item in data.items():
        mapping = {o["index"]: o for o in item["signals"] if o["type"] == "趋势回调买"}
        for trade in results[coin]["全年"]["G2"]["removed"]:
            o = mapping[trade["index"]]
            layers["同根建立" if o["same_bar_multihit"] else "跨根建立"].append(trade)
            # 用逐根变更记录定位HH首次实际可用时刻，不读取最终旗子充当过去证据。
            changes = item["source"]["changes"]
            recovered = any(o["established_at"] < c["trigger_at"] <= o["available_at"] and any(f["label"] == "HH" for f in c["after"]) for c in changes)
            if recovered:
                layers["创新HH后仍降档"].append(trade)
    for name, trades in layers.items():
        w, l = sum(t["status"] == "win" for t in trades), sum(t["status"] == "loss" for t in trades)
        lines.append(f"| {name} | {w} | {l} | {2*w} | {l} | {l-2*w:+g} |")
    lines += ["", "创新HH分层与同根/跨根层可重叠，不相加；HH恢复仅用于机会成本展示，不恢复p。", "",
        "## K_deep敏感性（不据此改主版本）", "", "| K_deep | 时段 | 执行笔数 | 胜率 | 期望R | 净过滤收益R |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for k in ("1.0", "1.25", "1.5"):
        source = results if k == "1.25" else {c: d[k] for c, d in sensitivities.items()}
        for period in ("全年", "验证期"):
            s = combined(period, "G2", "过滤后执行集", source)
            net = sum(r[period]["G2"]["cost"]["net_filter_gain_r"] for r in source.values())
            lines.append(f"| {k} | {period} | {s['count']} | {fmt(s['win_rate'])} | {fmt(s['expectancy_r'])} | {net:+g} |")
    lines += ["", "## 时间切分与逐笔材料", ""]
    for coin, item in data.items():
        split = datetime.fromtimestamp(item["split_at"] / 1000, timezone.utc).isoformat()
        lines.append(f"- {coin.upper()}：{len(item['bars'])}根，验证起点{split}；完整四视角/逐笔/成本见{out}/weakening/experiment_{coin}.json。")
    lines += ["", "## 已知局限全文", ""]
    spec = (docs / "signals-spec.md").read_text()
    lines.append(spec.split("**已知局限全文：**", 1)[1].split("## 已知限制与不做范围", 1)[0].strip())
    lines += ["", "## 结果解读", "",
              "原报告所述的 G2 减少交易并在独立固定R账上获得正的净过滤收益，不等于提高剩余信号的预测能力。应同时看执行笔数、剩余胜率/期望和错过赢家；原报告中全年与验证期的G2剩余执行集均未表现出正期望，本轮结果以表格为准，不能据此宣称策略有效。执行资金口径样本更少，亦不能用独立账净收益替代。固定R结果未扣手续费、滑点及资金机会成本。", "",
              "训练期出场在训练末端截断，因此训练期open可能在全年账结算；训练与验证的已实现净收益不要求相加等于全年。", "",
              "所有局限按预注册口径如实展示，不要求G2必须改善；未来数据才是严格未触碰验证。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="重放五币年度 G0 诊断输入，输出 G0/G1/G2 对照和敏感性报告")
    parser.parse_args()
    experiment()


if __name__ == "__main__":
    main()
