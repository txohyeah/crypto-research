"""规则0–16：现货数据→v0.3逐根推进→全量校验→JSON与离线HTML。"""


import argparse
from datetime import datetime, timezone
import json
import os

from .paths import ROOT, OUT
from tech_indicators.pa_crypto import config as cfg
from .data import DEFAULT_DAYS, TIMEFRAME_MS, load_closed, timeframe_ms
from tech_indicators.pa_crypto.flags import validate
from tech_indicators.pa_crypto.macro import MACRO_META, aggregate_macro_structure
from .macro_preview import latest_preview
from .render import render
from tech_indicators.pa_crypto.state import view_differences, validate_reviewed
from tech_indicators.pa_crypto.signals import run_signals
from tech_indicators.pa_crypto.backtest import capital_analyze
from tech_indicators.pa_crypto.capital import annotate_sell_context


def main():
    """规则 0–14：任何运行时断言失败均在输出前报错。"""
    parser = argparse.ArgumentParser(description=f"SPOT 旗子标注 {cfg.VERSION}")
    parser.add_argument("--symbol", default=cfg.SYMBOL)
    parser.add_argument("--tf", choices=TIMEFRAME_MS, default="4h")
    parser.add_argument("--days", type=int)
    parser.add_argument("--offline", action="store_true", help="固定缓存离线重放，不拉数、不改写 CSV")
    parser.add_argument("--output-dir", help="产物目录，必须在本库内")
    args = parser.parse_args()
    if args.days is None:
        args.days = DEFAULT_DAYS[args.tf]
    if args.output_dir is None:
        args.output_dir = OUT / "1d" if args.tf == "1d" else OUT
    offline = args.offline or os.environ.get("PA_OFFLINE") == "1"
    bars, data_meta = load_closed(args.symbol, args.days, offline=offline, tf=args.tf)
    bar_ms = timeframe_ms(args.tf)
    engine, state, signals = run_signals(bars, shallow=True, bar_ms=bar_ms)
    validate(engine.flags)
    state.validate(bars)
    validate_reviewed(state.states_reviewed, state.candidate_resolutions, len(bars))
    signals.validate(bars)
    capital = capital_analyze(signals.opportunities, bars, state.realtime, engine.atrs)
    annotated, holding_segments = annotate_sell_context(signals.opportunities, capital, len(bars) - 1)
    # 防 2026-11-23 语境未接入
    assert len(annotated) == len(signals.opportunities)
    for before, after in zip(signals.opportunities, annotated):
        assert all(after[k] == v for k, v in before.items())
    sells = [o for o in annotated if o["direction"] != "多"]
    assert all(o["context"] in ("operation", "observation") for o in sells)
    operations = sum(o["context"] == "operation" for o in sells)
    observations = len(sells) - operations
    without_holdings = sum(o["context_reason"] == "无多头持仓" for o in sells)
    differences = view_differences(state.states_reviewed, state.observations)
    print("断言校验通过：普通腿三约束、浅调整单腿豁免证据及标签一致；状态时间线连续、枚举与时间语义一致。")
    cutoff = datetime.fromtimestamp(bars[-1]["close_time"] / 1000, timezone.utc).isoformat()
    meta = {**data_meta, "market_label": f"{cfg.MARKET} {args.symbol} {args.tf}",
            "market": cfg.MARKET, "symbol": args.symbol, "interval": args.tf,
            "version": cfg.VERSION, "signals_version": cfg.WEAKENING_VERSION, "mode": "online", "data_cutoff_utc": cutoff,
            "bars": len(bars), "flag_count": len(engine.flags), "assertions_passed": True,
            "parameters": {"k": cfg.K, "atr_period": cfg.ATR_PERIOD,
                           "leg_multiplier": cfg.LEG_MULTIPLIER,
                           "min_index_gap": cfg.MIN_INDEX_GAP, "window": cfg.WINDOW,
                           "AI_CLOSE_ZONE": cfg.AI_CLOSE_ZONE, "K_deep": cfg.K_DEEP,
                           "weakening_p": cfg.WEAKENING_P, "weakening_quorum": cfg.WEAKENING_QUORUM}}
    meta["parameters"].update(shallow_enabled=True, shallow_min_bars=cfg.SHALLOW_MIN_BARS)
    macro_points = aggregate_macro_structure(engine.flags, bars)
    macro_fallback, macro_preview = latest_preview(bars, bar_ms)
    document = {"meta": meta, "flags": engine.flags, "changes": engine.changes,
                "macro_points": macro_points, "macro_meta": MACRO_META,
                "macro_fallback": macro_fallback, "macro_preview": macro_preview,
                "rejections": engine.rejections, "version_events": engine.version_events,
                "states": state.states, "notices": state.notices,
                "run_analysis": state.metadata(), "state_observations": state.observations}
    document.update(states_reviewed=state.states_reviewed, candidate_resolutions=state.candidate_resolutions,
                    view_differences=differences, realtime=state.realtime,
                    opportunities=annotated, signal_rejections=signals.rejections,
                    holding_segments=holding_segments, capital_context_version="v0.3",
                    capital_decisions=capital["capital_decisions"])
    json_text = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)
    html_text = render(bars, engine.flags, meta, state.states, state.notices,
                       state.states_reviewed, state.observations, state.candidate_resolutions, differences,
                       state.realtime, opportunities=annotated, capital_decisions=capital["capital_decisions"],
                       macro_points=macro_points, macro_fallback=macro_fallback,
                       macro_preview=macro_preview)
    if len(html_text.encode("utf-8")) >= 5_000_000:
        raise RuntimeError("HTML 超过 5MB，拒绝输出")
    output = (ROOT / args.output_dir).resolve()
    if not output.is_relative_to(ROOT):
        raise ValueError("产物目录必须在本库内")
    output.mkdir(exist_ok=True, parents=True)
    name = args.symbol if args.tf == "1d" else args.symbol.removesuffix("USDT")
    stem = "flags_" + name.lower()
    (output / (stem + ".json")).write_text(json_text, encoding="utf-8")
    (output / (stem + ".html")).write_text(html_text, encoding="utf-8")
    for warning in data_meta["warnings"]:
        print(warning)
    print(f"数据截止（UTC）：{cutoff}")
    print(f"K 线 {len(bars)} 根；旗子 {len(engine.flags)} 个；增量拉取 {data_meta['fetched_bars']} 根。")
    print(f"状态 {len(state.states)} 段；提醒 {len(state.notices)} 条（时长统计按 available_at）。")
    print(f"候选/归档记录 {len(state.candidate_resolutions)} 条；两视图不同 {len(differences)} 段；S11 断言通过。")
    print(f"决策账本断言通过：建议 {len(signals.opportunities)} 条；腿长比拒绝 {len(signals.rejections)} 条。")
    print(f"资金口径B：放行 {capital['total']['count']} 笔；拦截 {capital['blocked']} 笔。")
    print(f"卖出提示语境：操作 {operations} 条 / 观察 {observations} 条（无持仓 {without_holdings} 条）")
    print(f"已输出 {stem}.json / {stem}.html（{len(html_text.encode('utf-8'))} 字节）。")


if __name__ == "__main__":
    main()
