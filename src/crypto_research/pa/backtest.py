"""冻结账本的同源校验及样本报告。"""
import argparse
from collections import Counter
import hashlib
import json
import re

from tech_indicators.pa_crypto.backtest import (
    BUY_TYPES, analyze, capital_analyze, frozen_atrs, scaleout_analyze, simulate, summarize,
)

from .paths import OUT


def frozen_input(out, coin):
    """回测 B3：读取既有 JSON 冻结建议与 HTML 原始行情，核对同源，不运行上游。"""
    document = json.loads((out / f"flags_{coin}.json").read_text())
    page = (out / f"flags_{coin}.html").read_text()
    match = re.search(r"const DATA=(.*);\nconst bars=", page)
    if match is None:
        raise ValueError("HTML 缺少冻结行情")
    payload = json.loads(match.group(1))
    if payload["opportunities"] != document["opportunities"]:
        raise ValueError("JSON 与 HTML 建议不同源，拒绝回测")
    bars = payload["bars"]
    if len(bars) != document["meta"]["bars"] or bars[-1]["close_time"] != document["meta"]["data_cutoff"]:
        raise ValueError("行情根数或截止时间与 JSON 不一致")
    return document, bars


def report(results, cutoffs):
    """回测 B4：双币类型/门卫对照、显著小样本警告及卖出计数。"""
    def number(value, percentage=False):
        if value is None:
            return "—"
        return f"{value * 100:.2f}%" if percentage else f"{value:.4f}"

    def row(coin, group, values):
        return "| " + " | ".join([coin.upper(), group, str(values["count"]), str(values["closed"]),
            number(values["win_rate"], True), number(values["average_win_r"]),
            number(values["average_loss_r"]), number(values["payoff_ratio"]),
            number(values["expectancy_r"]), str(values["ambiguous"]), str(values["open"])]) + " |"

    header = ("| 币种 | 分组 | 笔数 | 已平仓 | 胜率 | 平均盈利R | 平均亏损R（绝对值） | 实绩盈亏比 | 期望R/已平仓笔 | ambiguous数 | open数 |\n"
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    lines = ["# 决策账本第一份回测报告 v0.1", "", "日期：2026-11-04", "",
        f"> **样本量与统计效力警告：BTC过门仅{results['btc']['by_gate']['true']['count']}条、AR仅{results['ar']['by_gate']['true']['count']}条。样本不足，结论仅作方向性参考，不能据此确认0.45/0.50与0.38先验的差异或完成p校准。建议可能重叠，不能视为独立试验。**", "",
        "## 核算口径", "",
        "只读取冻结 opportunities 与对应已收盘 OHLC，不重跑状态机或旗子。每条买点独立模拟，passed_gate真/假均纳入。入场取触发K收盘；出场从下一根开始。目标=entry+2×(entry−stop)。high触及目标计+2R，low触及止损计−1R；同根双触按止损计并标ambiguous。末端未出场为open。", "",
        "笔数含open；胜率、平均盈亏、实绩盈亏比、每笔期望均仅用已平仓样本。平均亏损列为绝对R；实绩盈亏比=平均盈利/平均亏损绝对值；每笔期望=已平仓R合计/已平仓数。无相应样本时显示—。这是固定2R/1R、未计交易成本的价位触及核算；出现赢、亏两类时盈亏比按模型为2，并非独立验证出的优势。", "",
        "## 双币 × 买点类型", "", header]
    for coin, result in results.items():
        lines.extend(row(coin, kind, value) for kind, value in result["by_type"].items())
    lines += ["", "## 过门与未过门对照", "", header]
    for coin, result in results.items():
        lines.extend(row(coin, "passed_gate=" + gate, value) for gate, value in result["by_gate"].items())
    lines += ["", "过门组包括p=0.45的趋势回调与p=0.50的三叠加；未过门组按账本实值分组，不能预设所有未过门都来自p=0.38。门卫分组与类型、状态相关，小样本的样本内差异不能解释为因果优势。", "",
              "## 卖出提示（仅触发次数）", "", "| 币种 | 提示类型 | 次数 |", "| --- | --- | ---: |"]
    for coin, result in results.items():
        lines.extend(f"| {coin.upper()} | {kind} | {count} |" for kind, count in result["sell_counts"].items())
    lines += ["", "## 数据与复核", ""]
    for coin, cutoff in cutoffs.items():
        lines.append(f"- {coin.upper()}截止：{cutoff}；逐笔结果与分组统计：`{OUT}/backtest_signals_v02_{coin}.json`。")
    lines += ["", "复现命令：`PYTHONPATH=src venv/bin/python -m crypto_research.pa.backtest`。输入为现有双币JSON/HTML，命令不拉数、不改写输入账本。逐笔结果含出场索引、出场K收盘时间（OHLC粒度）、R、ambiguous与open状态，不声称知道盘中精确触发时间。", ""]
    return "\n".join(lines)


def capital_report(results, capitals, cutoffs, bars_by_coin):
    """资金 C7：原始/口径B对照、完整拦截清单及全历史亏损簇对照，不重置持仓账。"""
    lines = [report(results, cutoffs).replace("第一份回测报告 v0.1", "双口径回测报告 v0.2"),
             "## 资金约束口径 B", "",
             "每币独立持仓账，每类型至多一笔在场；异类可并存。passed_gate真/假买点共同处理，卖出提示不入持仓。逐根先结算旧仓，再处理当根收盘的新建议。重入比较同类型最近一笔已平仓放行建议，拦截建议不更新该基准。", "",
             "新建议当时S12为long或short时，止损绝对位移须至少达到REENTRY_MIN_SHIFT×最新ATR100，压线通过；neutral/na拦截。同类在场优先拦截。REENTRY_MIN_SHIFT=1.0。持仓账不因趋势段或观察窗口切换而重置。", "",
             "原opportunities、passed_gate及原始独立回测均不修改；capital_decisions按原主键引用建议。blocked不产生盈亏、不占统计分母；open照旧单列，胜率/期望只计已平仓。R为每笔固定风险单位，未引入币本位余额或资金权重。", "",
             "### 原始 vs 约束", "",
             "| 币种 | 口径 | 放行笔数 | 已平仓 | 胜率 | 期望R/已平仓笔 | 盈亏比 | 累计R | 拦截数 | open |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    def fmt(value, percent=False):
        return "—" if value is None else f"{100*value:.2f}%" if percent else f"{value:.4f}"
    for coin in results:
        for name, item, blocked in (("原始独立", results[coin], 0), ("资金口径B", capitals[coin], capitals[coin]["blocked"])):
            s = item["total"]
            net = sum(t["r"] for t in item["trades"] if t["r"] is not None)
            lines.append(f"| {coin.upper()} | {name} | {s['count']} | {s['closed']} | {fmt(s['win_rate'], True)} | {fmt(s['expectancy_r'])} | {fmt(s['payoff_ratio'])} | {net:+g} | {blocked} | {s['open']} |")
    lines += ["", "约束后样本更少；筛选后的样本内表现不能据此视为资金曲线改进或验证先验概率。", "",
              "### 拦截清单", "",
              "触发K以UTC open_time表示；拦截判断在该K收盘available_at时作出。差值为新旧止损的绝对位移。原passed_gate与资金拦截是两个字段。", "",
              "| 币种 | 触发K | 类型 | 原passed_gate | 原因 | S12 | 新stop | 前次已平仓stop | 位移 | 所需位移 |",
              "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |"]
    from datetime import datetime, timezone
    def stamp(coin, index):
        return datetime.fromtimestamp(bars_by_coin[coin][index]["open_time"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")
    for coin, capital in capitals.items():
        for d in capital["capital_decisions"]:
            if d["status"] == "blocked":
                lines.append("| " + " | ".join([coin.upper(), stamp(coin, d["index"]), d["type"], str(d["signal_passed_gate"]).lower(), d["reason"], d["s12_direction"], fmt(d["new_stop"]), fmt(d["previous_stop"]), fmt(d["shift"]), fmt(d["required_shift"])]) + " |")
    lines += ["", "### 团灭案例前后对照", "",
              "按原始同类型交易的持仓区间连通性识别重叠簇，仅列至少两笔且全部亏损的簇。沿用从数据起点开始的完整资金账，不为案例清空历史。", "",
              "| 币种 | 类型 | 簇内首末触发K | 原始笔数/累计R | 约束笔数/累计R | 说明 |",
              "| --- | --- | --- | --- | --- | --- |"]
    case_notes = []
    for coin, original in results.items():
        kept = {(t["available_at"], t["type"], t["index"]): t for t in capitals[coin]["trades"]}
        decisions = {(d["available_at"], d["type"], d["index"]): d for d in capitals[coin]["capital_decisions"]}
        for kind in BUY_TYPES:
            clusters, active, end = [], [], -1
            for trade in [t for t in original["trades"] if t["type"] == kind]:
                # 当根先出场再入场，所以同一根重入不算重叠。
                if active and trade["index"] >= end:
                    clusters.append(active)
                    active, end = [], -1
                active.append(trade)
                end = max(end, trade["exit_index"] if trade["exit_index"] is not None else len(bars_by_coin[coin]))
            if active:
                clusters.append(active)
            for cluster in clusters:
                if len(cluster) < 2 or any(t["status"] != "loss" for t in cluster):
                    continue
                refs = [(t["available_at"], t["type"], t["index"]) for t in cluster]
                accepted = [kept[key] for key in refs if key in kept]
                net = sum(t["r"] for t in accepted if t["r"] is not None)
                reasons = Counter(decisions[key]["reason"] for key in refs if decisions[key]["status"] == "blocked")
                text = "；".join(f"{reason}×{count}" for reason, count in reasons.items())
                lines.append(f"| {coin.upper()} | {kind} | {stamp(coin, cluster[0]['index'])} ～ {stamp(coin, cluster[-1]['index'])} | {len(cluster)}笔/{-len(cluster)}R | {len(accepted)}笔/{net:+g}R | {text} |")
                if coin == "btc" and len(cluster) == 5 and not accepted:
                    first = decisions[refs[0]]
                    prior = first["previous_closed_ref"]
                    if prior:
                        case_notes.append(f"BTC的5笔亏损簇实际为0笔/0R，而非预期1笔/−1R：此前{stamp(coin, prior['index'])}的同类仓已平仓，止损{first['previous_stop']:.4f}仍为重入基准；新stop绝对位移未达标，全部拦截。")
    lines += ["", *case_notes, "", "各簇使用完整历史持仓账，后续亏损簇也可能因更早的已平仓止损基准而全部拦截。以实际重放为准，不为案例重置持仓账。", "",
              f"双口径逐笔文件分别为 `{OUT}/backtest_signals_v02_{{btc,ar}}.json` 与 `{OUT}/backtest_capital_signals_v02_{{btc,ar}}.json`。资金判定同步输出到双币flags JSON的capital_decisions，按原主键关联，原建议对象不补字段。", ""]
    return "\n".join(lines)


def main():
    """回测 B3–B4：仅写回测结果和报告，原 JSON/HTML 输入保持只读。"""
    parser = argparse.ArgumentParser(description="读取 BTC、AR 冻结 JSON/HTML，生成独立及资金约束回测")
    parser.parse_args()
    results, capitals, cutoffs, bars_by_coin = {}, {}, {}, {}
    for coin in ("btc", "ar"):
        document, bars = frozen_input(OUT, coin)
        result = analyze(document["opportunities"], bars)
        result["input_sha256"] = {key: hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                                  for key, value in (("opportunities", document["opportunities"]), ("bars", bars))}
        (OUT / f"backtest_signals_v02_{coin}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        results[coin], cutoffs[coin] = result, document["meta"]["data_cutoff_utc"]
        capital = capital_analyze(document["opportunities"], bars, document["realtime"],
                                  frozen_atrs(document["opportunities"], len(bars)))
        if "capital_decisions" in document and capital["capital_decisions"] != document["capital_decisions"]:
            raise ValueError("资金判定与渲染输入不一致")
        capital["input_sha256"] = result["input_sha256"]
        (OUT / f"backtest_capital_signals_v02_{coin}.json").write_text(json.dumps(capital, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        capitals[coin], bars_by_coin[coin] = capital, bars
    destination = OUT / "weakening"
    destination.mkdir(exist_ok=True)
    (destination / "current-90-report.md").write_text(capital_report(results, capitals, cutoffs, bars_by_coin))
    print(f"当前双币回测完成：写入signals_v02结果及{destination}/current-90-report.md；v0.1存档与三组实验报告不覆盖。")


if __name__ == "__main__":
    main()
