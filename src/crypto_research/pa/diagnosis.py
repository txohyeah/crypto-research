"""现货历史覆盖率、诊断重放和年龄画像。"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import time

from tech_indicators.pa_crypto import config as cfg
from tech_indicators.pa_crypto.backtest import analyze
from tech_indicators.pa_crypto.diagnosis import (
    BUCKETS, age_samples, age_values, bucket, bucket_stats, diagnose, distribution, verdict,
)
from tech_indicators.pa_crypto.flags import validate as validate_flags
from tech_indicators.pa_crypto.retro import Engine
from tech_indicators.pa_crypto.signals import SignalEngine
from tech_indicators.pa_crypto.state import StateEngine, segment_id, view_differences

from . import data
from .paths import DATA, OUT, ROOT

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ARUSDT")
HISTORY_END = 1793793600000  # 5633c18 五币三年输入的排他边界


def dump(path, value):
    """A1：诊断JSON只在调用方指定的独立目录生成，保留完整精度。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def stamp(value):
    """A1：全部报告时间统一UTC。"""
    return datetime.fromtimestamp(value / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def output_hashes(root=None):
    """A6：核对 PA 正式产物，排除两个诊断目录。"""
    out = OUT if root is None else root / OUT.relative_to(ROOT)
    return {str(p.relative_to(root or ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.rglob("*"))
            if p.is_file() and p.relative_to(out).parts[0] not in ("diagnosis", "diagnosis3y")}


def missing_ranges(cached, start, end):
    """A1：仅请求缺失区间，末端为开盘时间排他边界。"""
    ranges, cursor = [], start
    for index in sorted(t for t in cached if start <= t < end):
        if index > cursor:
            ranges.append((cursor, index))
        cursor = index + cfg.BAR_MS
    if cursor < end:
        ranges.append((cursor, end))
    return ranges


def fetch_history(symbol, root=None, days=365, now_ms=None, offline=True,
                  request=None, attempts=2):
    """仅显式在线时按缺口分页。相同时间以诊断缓存、当次现货响应依次覆盖。"""
    if not symbol.isalnum() or not symbol.endswith("USDT") or days < 1 or attempts < 1:
        raise ValueError("需提供 USDT 交易对、正天数和正重试次数")
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    end = now_ms // cfg.BAR_MS * cfg.BAR_MS
    start = end - days * 6 * cfg.BAR_MS
    request = data.request_page if request is None else request
    out = OUT if root is None else root / OUT.relative_to(ROOT)
    cache = DATA if root is None else root / DATA.relative_to(ROOT)
    output = out / "diagnosis"
    cached, origins, conflicts, warnings = {}, {}, [], []
    # 两个窗口共享诊断缓存，短窗查询保留窗外历史。
    target = output / "data" / f"{symbol}_4h.csv"
    stored = {}
    sources = [(cache / f"{symbol}_4h.csv", "本库只读缓存"),
               (target, "诊断缓存")]

    def add(bar, origin):
        if bar is None or not start <= bar["open_time"] < end:
            return
        key = bar["open_time"]
        if key in cached and cached[key] != bar:
            conflicts.append({"open_time": key, "old_source": origins[key], "new_source": origin})
        cached[key], origins[key] = bar, origin
    for path, origin in sources:
        if not path.exists():
            continue
        with path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                try:
                    key = int(row["open_time"])
                    if path == target and not start <= key < end:
                        stored[key] = {name: row.get(name) for name in data.COLUMNS}
                    else:
                        add(data.normalize(row, now_ms), origin)
                except (ValueError, KeyError, TypeError):
                    warnings.append(origin + "中有无效行，未纳入")
    calls, failures, fetched = 0, [], 0
    if not offline:
        for left, right in missing_ranges(cached, start, end):
            cursor = left
            while cursor < right:
                page = None
                for _ in range(attempts):
                    calls += 1
                    try:
                        page = request({"symbol": symbol, "interval": "4h", "startTime": cursor,
                                        "endTime": right - 1, "limit": 1000})
                        if not isinstance(page, list):
                            raise ValueError("返回非列表")
                        break
                    except Exception:
                        page = None  # 不回显代理、环境或网络异常全文。
                if page is None:
                    failures.append({"start": cursor, "end": right, "reason": "代理及镜像重试后失败"})
                    break
                if not page:
                    failures.append({"start": cursor, "end": right, "reason": "接口未返回剩余历史"})
                    break
                for raw in page:
                    row = dict(zip(data.COLUMNS, (raw[0], raw[1], raw[2], raw[3], raw[4], raw[6])))
                    bar = data.normalize(row, now_ms)
                    if bar is not None and start <= bar["open_time"] < end:
                        fetched += int(bar["open_time"] not in cached)
                        add(bar, "Binance SPOT API")
                following = int(page[-1][0]) + cfg.BAR_MS
                if following <= cursor:
                    failures.append({"start": cursor, "end": right, "reason": "分页未前进"})
                    break
                cursor = following
    ordered = sorted(cached.values(), key=lambda b: b["open_time"])
    # 不能让旗子引擎跨缺口；显式选择最长连续段，其他段完整留在诊断CSV并报告。
    runs = []
    for bar in ordered:
        if not runs or bar["open_time"] != runs[-1][-1]["open_time"] + cfg.BAR_MS:
            runs.append([])
        runs[-1].append(bar)
    bars = max(runs, key=lambda r: (len(r), r[-1]["open_time"])) if runs else []
    stored.update(cached)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=data.COLUMNS)
    writer.writeheader()
    writer.writerows(stored[key] for key in sorted(stored))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".csv.tmp")
    temporary.write_text(stream.getvalue(), encoding="utf-8")
    temporary.replace(target)
    meta = {"symbol": symbol, "market": "SPOT", "days_requested": days,
            "requested_start": start, "requested_end": end - 1, "expected_bars": days * 6,
            "cached_bars": len(ordered), "replayed_bars": len(bars), "fetched_bars": fetched,
            "actual_start": bars[0]["open_time"] if bars else None,
            "actual_end": bars[-1]["close_time"] if bars else None,
            "complete": len(bars) == days * 6, "request_calls": calls,
            "failures": failures, "warnings": sorted(set(warnings)), "conflicts": conflicts,
            "sources": dict(Counter(origins.values())),
            "missing_ranges": missing_ranges(cached, start, end),
            "excluded_contiguous_runs": [{"start": r[0]["open_time"], "end": r[-1]["close_time"], "bars": len(r)}
                                         for r in runs if r is not bars]}
    return bars, meta


def replay(bars, symbol, progress=False, *, shallow=False, weakening=True):
    """A2：直接调用冻结flags→state/S12→signals，旁路记录当时趋势段身份。"""
    if not bars:
        raise ValueError("无可重放的连续行情")
    flags = Engine(shallow=shallow)
    state = StateEngine()
    signals = SignalEngine(weakening=weakening)
    episodes, contexts = [], {}
    active = None
    count = 0
    for index, bar in enumerate(bars):
        flags.step(bar)
        state.update(flags.flags, flags.bars, flags.atrs, flags.frozen)
        current = state.states[-1]
        kind = current["type"]
        if active is not None and kind != active["type"]:
            active.update(exit_index=index, exit_at=bar["close_time"], exit_rule=current["rule"], censored=False)
            active = None
        if kind in ("趋势↑", "趋势↓") and active is None:
            active = {"episode_id": len(episodes), "type": kind, "seal_index": index,
                      "seal_at": bar["close_time"], "exit_index": None, "exit_at": None, "censored": True}
            episodes.append(active)
        signals.step(flags.bars, flags.atrs, flags.flags, current, state.realtime[-1])
        opportunities = signals.opportunities
        for opportunity in opportunities[count:]:
            if opportunity["type"] == "趋势回调买":
                contexts[str(opportunity["index"])] = {"episode_id": active["episode_id"] if active else None,
                    "state_version": segment_id(current), "state_available_at": current["available_at"]}
        count = len(opportunities)
        if progress and (index + 1) % 250 == 0:
            print(f"{symbol} 重放 {index + 1}/{len(bars)}", flush=True)
    validate_flags(flags.flags)
    state.validate(bars)
    signals.validate(bars)
    document = {"symbol": symbol, "bars": bars, "flags": flags.flags, "changes": flags.changes,
                "rejections": flags.rejections, "states": state.states, "states_reviewed": state.states_reviewed,
                "candidate_resolutions": state.candidate_resolutions, "notices": state.notices,
                "state_observations": state.observations, "realtime": state.realtime,
                "run_analysis": state.metadata(), "opportunities": opportunities,
                "signal_rejections": signals.rejections, "episodes": episodes, "entry_contexts": contexts,
                "view_differences": view_differences(state.states_reviewed, state.observations)}
    return document, analyze(opportunities, bars)


def profile_svg(samples):
    """A3：独立SVG画像，早中晚桶胜/负/open堆叠，零样本也保留坐标。"""
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="380" viewBox="0 0 900 380">',
              '<rect width="900" height="380" fill="#101820"/><g font-family="sans-serif" font-size="14" fill="#e5edf5">',
              '<text x="25" y="28">回调买年龄画像：绿=win / 红=loss / 灰=open（仅已完成且可归属趋势）</text>']
    for panel, metric in enumerate(("time", "price")):
        stats = bucket_stats(samples, metric)
        maximum = max([v["count"] for v in stats.values()] + [1])
        origin = 40 + panel * 440
        pieces.append(f'<text x="{origin}" y="60">{"时间年龄" if metric == "time" else "涨幅进度"}</text>')
        for j, (name, value) in enumerate(stats.items()):
            x, y = origin + j * 125, 300
            for key, color in (("wins", "#42c790"), ("losses", "#ed7485"), ("open", "#8b98a8")):
                height = value[key] * 200 / maximum
                y -= height
                pieces.append(f'<rect x="{x}" y="{y}" width="75" height="{height}" fill="{color}"/>')
            pieces.append(f'<text x="{x}" y="325">{name} n={value["count"]}</text>')
    pieces.append('</g></svg>')
    return "".join(pieces)


def main():
    parser = argparse.ArgumentParser(description="按 UTC 时间窗诊断五币 4h 现货，默认仅使用本地缓存")
    parser.add_argument("--symbol", choices=SYMBOLS, help="只重放指定币，默认五币")
    parser.add_argument("--days", type=int, default=365, help="默认 365，1095 使用固定三年窗口")
    parser.add_argument("--now-ms", type=int, help="UTC 毫秒，向下取整至 4h 排他边界")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--online", action="store_true", help="允许请求缺失现货区间")
    mode.add_argument("--offline", action="store_true", help="仅使用缓存（默认）")
    parser.add_argument("--progress", action="store_true", help="每 250 根打印重放进度")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("天数须为正整数")

    historical = args.days == 1095
    now_ms = args.now_ms
    if historical:
        if now_ms is not None and now_ms // cfg.BAR_MS * cfg.BAR_MS != HISTORY_END:
            parser.error("三年重放须使用固定历史截止时间")
        now_ms = HISTORY_END
    elif now_ms is None:
        now_ms = int(time.time() * 1000)
    symbols = (args.symbol,) if args.symbol else SYMBOLS
    out = OUT / ("diagnosis3y" if historical else "diagnosis")
    before = output_hashes()
    samples = []
    complete = args.days == 365 and symbols == SYMBOLS
    for symbol in symbols:
        coin = symbol.removesuffix("USDT").lower()
        bars, coverage = fetch_history(symbol, days=args.days, now_ms=now_ms, offline=not args.online)
        dump(out / f"coverage_{coin}.json", coverage)
        if not bars or (historical and not coverage["complete"]):
            parser.error(f"{symbol} 缺少所需行情，覆盖率见 {out}/coverage_{coin}.json")
        complete = complete and coverage["complete"]
        # 年度诊断是 G0 输入，三年审核使用 v0.3 浅调整和弱化。
        doc, trades = replay(bars, symbol, args.progress, shallow=historical, weakening=historical)
        stats = diagnose(doc, trades)
        samples.extend(stats["age_samples"])
        dump(out / f"flags_{coin}.json", doc)
        dump(out / f"backtest_{coin}.json", trades)
        dump(out / f"opportunities_{coin}.json", doc["opportunities"])
        dump(out / f"diagnosis_{coin}.json", stats)
        print(f"{symbol} {len(bars)}/{coverage['expected_bars']} 根，截至 {stamp(coverage['actual_end'])}")
    dump(out / "verdict.json", verdict(samples, complete))
    (out / "profile.svg").write_text(profile_svg(samples), encoding="utf-8")
    if before != output_hashes():
        raise RuntimeError("诊断目录外的 PA 产物发生变化")


if __name__ == "__main__":
    main()
