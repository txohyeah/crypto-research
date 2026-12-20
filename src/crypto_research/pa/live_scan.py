"""4h / 1d 收盘后扫描五币最新买点，输出供飞书推送的紧凑文本 + JSON。

用法：PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m crypto_research.pa.live_scan [--tf {4h,1d}] [--days DAYS] [--lookback N]

纪律：
- 只读分析，不写交易；不产出 HTML（推送不需要）。
- 新确认的微观旗子、宏观正式点（XH/XL）单独标为结构提醒，供人工判断。
- 任何币拉数/计算失败，标 ERROR 行，不编造数据。
- 新买点判定：opportunity.index >= 末根 index - lookback。
"""
import sys


import argparse
import datetime
import json
import subprocess
import traceback

from .paths import ROOT, OUT

from tech_indicators.pa_crypto.backtest import capital_analyze
from tech_indicators.pa_crypto.capital import annotate_sell_context
from .data import DEFAULT_DAYS, TIMEFRAME_MS, load_closed, timeframe_ms
from tech_indicators.pa_crypto.macro import aggregate_macro_structure
from .macro_preview import latest_preview
from tech_indicators.pa_crypto.signals import run_signals

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ARUSDT")
DIR_CN = {"long": "多头", "short": "空头", "na": "无方向"}
QUALITY_CN = {"drive": "顺势推进", "ordinary": "普通", "na": "—", None: "—"}
RULE_CN = {"D3": "D3 趋势回调买", "D4": "D4 三属性叠加", "D5": "D5 普通突破跟进",
           "D6": "D6 结构止损离场提示", "D7": "D7 LH反抽减仓提示", "D8": "D8 红旗≥2渐进减仓"}
MACRO_HEADER = "宏观摘要（截至本轮收盘；试算可撤回，问号仅观察；HL=正式/含临时）"
STRUCTURE_HEADER = "结构提醒（新确认 XH/XL，值得人工判断）"


def cst(ms):
    """毫秒时间戳 → 北京时间字符串。"""
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")


def bar_time_cst(ms):
    """收盘/确认时间沿用 +1 秒取整，避免 19:59:59.999 显示成 19:59。"""
    return cst(ms + 1000)


def collect_structure_events(flags, macro_points, last_close_time):
    """收集末根新确认的微观旗子和宏观正式点（只取正式点，不取试算/问号）。"""
    micro = [
        {
            "type": f.get("type"),
            "label": f.get("label"),
            "close": f.get("close"),
            "pivot_at": f.get("pivot_at"),
            "available_at": f.get("available_at"),
        }
        for f in flags
        if f.get("available_at") == last_close_time
    ]
    macro = [
        {
            "type": p.get("type"),
            "label": p.get("label"),
            "close": p.get("close"),
            "pivot_at": p.get("pivot_at"),
            "available_at": p.get("available_at"),
            "lag": p.get("lag"),
        }
        for p in macro_points
        if p.get("available_at") == last_close_time
    ]
    return micro, macro


def structure_line(row, level, point):
    """单条结构提醒行；微观/宏观都用 XH/XL 泛称并标注实际标签。"""
    tag = "XH" if point.get("type") == "H" else "XL"
    if point.get("label"):
        tag = f"{tag}（{point['label']}）"
    return (
        f"【结构提醒】{row['coin']} {level} {tag}｜{fmt_num(point.get('close'))}｜"
        f"点 {bar_time_cst(point['pivot_at'])}｜确认 {bar_time_cst(point['available_at'])}｜"
        "值得人工判断"
    )


def macro_summary(macro_points, fallback, preview):
    """提取最新帧的宏观摘要；只做展示/试算，不进入买点信号。"""
    question = (preview or {}).get("question") or {}
    return {
        "official_points": len(macro_points),
        "trial_label": (preview or {}).get("trial_label"),
        "trial_eligible": bool((preview or {}).get("trial_eligible")),
        "trial_close": fallback.get("close") if fallback else None,
        "trial_shown_at": fallback.get("shown_at") if fallback else None,
        "question_label": question.get("label"),
        "question_close": question.get("close"),
        "question_index": question.get("index"),
        "hl_official": (preview or {}).get("hl_official", 0),
        "hl_trial": (preview or {}).get("hl_trial", 0),
        "as_of_index": (preview or {}).get("as_of_index"),
        "as_of_at": (preview or {}).get("as_of_at"),
    }


def scan(symbol, days, lookback, tf="4h"):
    bar_ms = timeframe_ms(tf)
    bars, meta = load_closed(symbol, days, offline=False, tf=tf)
    engine, state, signals = run_signals(bars, shallow=True, weakening=True, bar_ms=bar_ms)
    macro_points = aggregate_macro_structure(engine.flags, bars)
    macro_fallback, macro_preview = latest_preview(bars, bar_ms)
    lastbar = len(bars) - 1
    realtime = state.realtime
    capital = capital_analyze(signals.opportunities, bars, realtime, engine.atrs)
    annotated, _ = annotate_sell_context(signals.opportunities, capital, lastbar)
    assert len(annotated) == len(signals.opportunities)
    for before, after in zip(signals.opportunities, annotated):
        assert all(after[k] == v for k, v in before.items())
    last = realtime[-1] if realtime else {}
    recent = [o for o in annotated if o["index"] >= lastbar - lookback]
    new_micro_flags, new_macro_points = collect_structure_events(engine.flags, macro_points, bars[-1]["close_time"])
    last_op = max((o["index"] for o in annotated), default=None)
    return {
        "symbol": symbol,
        "coin": symbol.removesuffix("USDT"),
        "bars": len(bars),
        "last_index": lastbar,
        "last_close_time_cst": cst(bars[-1]["close_time"] + 1000),  # +1s 把 11:59:59.999 归到整点 12:00
        "close": bars[-1]["close"],
        "direction": last.get("direction"),
        "quality": last.get("quality"),
        "event": last.get("event"),
        "flags": len(state.flags) if hasattr(state, "flags") else None,
        "macro": macro_summary(macro_points, macro_fallback, macro_preview),
        "last_opportunity_index": last_op,
        "bars_since_last_opportunity": None if last_op is None else lastbar - last_op,
        "new_micro_flags": new_micro_flags,
        "new_macro_points": new_macro_points,
        "new_opportunities": [
            {
                "index": o["index"],
                "time_cst": cst(o["available_at"]),
                "rule": o.get("rule"),
                "type": o.get("type"),
                "direction": o.get("direction"),
                "passed_gate": o.get("passed_gate"),
                "E": o.get("E"),
                "p": o.get("p"),
                "entry": o.get("entry_ref"),
                "stop": o.get("stop"),
                "target_2r": o.get("target_2r"),
                "stop_width_pct": (
                    None
                    if o.get("entry_ref") in (None, 0) or o.get("stop") is None
                    else (o["entry_ref"] - o["stop"]) / o["entry_ref"]
                ),
                "ema20": (o.get("evidence") or {}).get("ema20"),
                "atr100": (o.get("evidence") or {}).get("atr100"),
                "reason": o.get("reason"),
                "state_snapshot": o.get("state_snapshot"),
                "red_flags": (o.get("evidence") or {}).get("red_flags"),
                "context": o.get("context"),
                "context_reason": o.get("context_reason"),
                "dedupe_reason": o.get("dedupe_reason"),
                "segment_type_count": o.get("segment_type_count"),
            }
            for o in recent
        ],
        "error": None,
    }


def fmt_num(v, digits=2):
    if v is None:
        return "n/a"
    return f"{v:,.{digits}f}"


def macro_line(row):
    """单币宏观摘要行；无宏观数据/拉数失败不抛错。"""
    coin = row.get("coin") or str(row.get("symbol", "")).removesuffix("USDT")
    if row.get("error") is not None:
        return f"{coin} 宏观 —（数据错误）"
    m = row.get("macro")
    if not m:
        return f"{coin} 正式0｜试算—｜问号—｜HL 0/0"
    if m.get("trial_eligible") and m.get("trial_label"):
        trial = f"试算{m['trial_label']} {fmt_num(m.get('trial_close'))}"
    elif m.get("trial_close") is not None:
        trial = "试算待确认（仅展示）"
    else:
        trial = "试算—"
    if m.get("question_label"):
        question = f"问号{m['question_label']} {fmt_num(m.get('question_close'))}"
    else:
        question = "问号—"
    return (
        f"{coin} 正式{int(m.get('official_points') or 0)}｜{trial}｜{question}｜"
        f"HL {int(m.get('hl_official') or 0)}/{int(m.get('hl_trial') or 0)}"
    )


def macro_block(rows):
    """推送文本末尾的宏观摘要块。"""
    return "\n".join([MACRO_HEADER] + [macro_line(row) for row in rows])


def line_status(row):
    """无新买点时的单行状态。"""
    sent = "" if row["bars_since_last_opportunity"] is None else f"｜最近买点 {row['bars_since_last_opportunity']} 根前"
    return (
        f"【无买点】{row['coin']} {DIR_CN.get(row['direction'], row['direction'])}·"
        f"{QUALITY_CN.get(row['quality'], row['quality'])}｜{fmt_num(row['close'], 1)}{sent}"
    )


def line_signal(row, o):
    rule = RULE_CN.get(o["rule"], o["type"])
    if o["direction"] != "多":
        observation = "（观察·无多头持仓）" if o.get("context") == "observation" else ""
        return (f"【平多/减仓】{row['coin']}｜{rule}｜卖出提示·买入门卫不适用{observation}\n"
                f"   触发收盘 {fmt_num(o['entry'])}｜{o['direction']}提示不设止损/2R目标｜{o['time_cst']}")
    gate = "已过买入门卫" if o["passed_gate"] else "未过买入门卫"
    width = "n/a" if not o["entry"] or o["stop"] is None else f"{(o['stop'] - o['entry']) / o['entry']:+.2%}"
    e = "n/a" if o["E"] is None else f"{o['E']:+.2f}R"
    text = (f"【做多】{row['coin']}｜{rule}｜{gate}（E={e}）\n"
            f"   入场 {fmt_num(o['entry'])}｜止损 {fmt_num(o['stop'])}（{width}）｜2R目标 {fmt_num(o['target_2r'])}｜{o['time_cst']}")
    if o.get("red_flags"):
        state = o.get("state_snapshot") or {}
        description = state.get("type", "na") if isinstance(state, dict) else state
        if isinstance(state, dict) and description == "旗子区间":
            description += "（确认）" if state.get("confirmed") else "（归档）" if state.get("resolved") is True else "（候选）"
        text += f"\n   ⚠ 当时结构 {description}｜红旗：{'、'.join(o['red_flags'])}"
    return text


def main():
    parser = argparse.ArgumentParser(description="五币最新买点扫描")
    parser.add_argument("--tf", choices=TIMEFRAME_MS, default="4h")
    parser.add_argument("--days", type=int)
    parser.add_argument("--lookback", type=int, help="末根往前多少根算新买点")
    parser.add_argument("--json-out")
    parser.add_argument("--push", action="store_true", help="直接调用 feishu_send_text.py 推送（推原文，不经中转改写）")
    args = parser.parse_args()

    if args.days is None:
        args.days = DEFAULT_DAYS[args.tf]
    if args.lookback is None:
        args.lookback = 1 if args.tf == "1d" else 2
    if args.json_out is None:
        filename = "latest_1d.json" if args.tf == "1d" else "latest.json"
        args.json_out = OUT / "live_scan" / filename

    rows = []
    for symbol in SYMBOLS:
        try:
            rows.append(scan(symbol, args.days, args.lookback, tf=args.tf))
        except Exception as exc:  # 拉数失败不编造
            rows.append({"symbol": symbol, "coin": symbol.removesuffix("USDT"), "error": f"{type(exc).__name__}: {exc}"})
            traceback.print_exc(file=sys.stderr)

    ok = [r for r in rows if r.get("error") is None]
    stamp = ok[0]["last_close_time_cst"][-5:] if ok else "--:--"
    hits = [r for r in ok if r["new_opportunities"]]
    structure_rows = [r for r in ok if r.get("new_micro_flags") or r.get("new_macro_points")]

    lines = [f"PA 策略 {args.tf} {stamp}｜{len(ok)}/{len(SYMBOLS)} 币扫描"]
    for r in rows:
        if r.get("error"):
            lines.append(f"{r['coin']} ⚠️ ERROR {r['error']}")
        elif r["new_opportunities"]:
            for o in r["new_opportunities"]:
                lines.append(line_signal(r, o))
        else:
            lines.append(line_status(r))
    if not hits:
        lines.append("—— 本轮无新买点")
    if structure_rows:
        lines.append("")
        lines.append(STRUCTURE_HEADER)
        for r in structure_rows:
            for point in r.get("new_micro_flags", []):
                lines.append(structure_line(r, "微观", point))
            for point in r.get("new_macro_points", []):
                lines.append(structure_line(r, "宏观", point))

    text = "\n".join(lines)
    text = text + "\n\n" + macro_block(rows)
    payload = {
        "generated_at_cst": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "lookback": args.lookback,
        "days": args.days,
        "text": text,
        "rows": rows,
        "hit_count": len(hits),
        "structure_hit_count": len(structure_rows),
    }
    if args.tf == "1d":
        payload["tf"] = args.tf
    out = (ROOT / args.json_out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    print(text)
    print(f"HITS: {len(hits)}")
    print(f"STRUCTURE_HITS: {len(structure_rows)}")
    print(f"SAVED_JSON: {out}")

    if args.push:
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "btc" / "scripts" / "feishu_send_text.py"), text],
                capture_output=True, text=True, timeout=90
            )
            ok = proc.returncode == 0
            detail = (proc.stdout + proc.stderr).strip().replace("\n", " ")[:300]
            print(f"PUSH: {'ok' if ok else 'fail'} | {detail}")
        except Exception as exc:
            print(f"PUSH: fail | {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
