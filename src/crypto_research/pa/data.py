"""规则 0 + 裁决 3：现货 K 线数据，标准库增量缓存。"""
import csv
import io
import json
import math
import os
import time
import urllib.parse
import urllib.request

from tech_indicators.pa_crypto import config as cfg

from .paths import DATA

BASE = "https://api.binance.com/api/v3/klines"
FALLBACK = "https://data-api.binance.vision/api/v3/klines"
COLUMNS = ("open_time", "open", "high", "low", "close", "close_time")
TIMEFRAME_MS = {"4h": 4 * 3600 * 1000, "1d": 24 * 3600 * 1000}
DEFAULT_DAYS = {"4h": 90, "1d": 400}


def timeframe_ms(tf):
    if tf not in TIMEFRAME_MS:
        raise ValueError(f"不支持的周期：{tf}")
    return TIMEFRAME_MS[tf]


def request_page(params):
    """规则 0 + 裁决 3：指定代理访问主站，失败后强制直连现货镜像。"""
    proxy = os.environ.get("PA_HTTP_PROXY") or os.environ.get("HTTPS_PROXY") or "http://127.0.0.1:7890"
    query = urllib.parse.urlencode(params)
    for base, proxies in ((BASE, {"http": proxy, "https": proxy}), (FALLBACK, {})):
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
            request = urllib.request.Request(base + "?" + query, headers={"User-Agent": "pa-crypto/0.1"})
            with opener.open(request, timeout=12) as response:
                result = json.load(response)
            if not isinstance(result, list):
                raise ValueError("接口未返回 K 线列表")
            return result
        except Exception:
            # 不输出代理地址、网络异常全文或其他环境信息。
            if base == FALLBACK:
                raise RuntimeError("现货主站与直连镜像均拉取失败") from None


def normalize(row, now_ms, bar_ms=cfg.BAR_MS):
    """规则 0：只接受已收盘且价格有效的 K 线。"""
    bar = {"open_time": int(row["open_time"])}
    bar["close_time"] = int(row.get("close_time") or bar["open_time"] + bar_ms - 1)
    if bar["close_time"] >= now_ms:
        return None
    if bar["open_time"] % bar_ms or bar["close_time"] != bar["open_time"] + bar_ms - 1:
        raise ValueError("缓存 K 线时间边界非法")
    for name in ("open", "high", "low", "close"):
        bar[name] = float(row[name])
        if not math.isfinite(bar[name]) or bar[name] <= 0:
            raise ValueError("缓存价格非法")
    if not bar["low"] <= min(bar["open"], bar["close"]) <= max(bar["open"], bar["close"]) <= bar["high"]:
        raise ValueError("缓存 OHLC 范围非法")
    return bar


def load_closed(symbol=cfg.SYMBOL, days=90, offline=False, tf="4h"):
    """规则 15、0：离线固定缓存重放，或增量拉取现货。"""
    if not symbol.isalnum() or not symbol.endswith("USDT") or days < 1:
        raise ValueError("标的须为 USDT 交易对，天数须为正整数")
    bar_ms = timeframe_ms(tf)
    now_ms = int(time.time() * 1000)
    path = DATA / f"{symbol}_{tf}.csv"
    cached = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                bar = normalize(row, now_ms, bar_ms)
                if bar is not None:
                    cached[bar["open_time"]] = bar
    if offline:
        if not cached:
            raise RuntimeError("离线模式无可用缓存")
        all_bars = sorted(cached.values(), key=lambda b: b["open_time"])
        if any(b["open_time"] - a["open_time"] != bar_ms
               for a, b in zip(all_bars, all_bars[1:])):
            raise ValueError("缓存存在缺口，拒绝跨缺口推进")
        # 固定缓存末端向前取 days；不按系统时钟移动起点，不改写缓存。
        bars = all_bars[-days * (24 * 3600 * 1000 // bar_ms):]
        return bars, {"warnings": [], "fetched_bars": 0, "offline": True,
                      "cached_bars": len(all_bars), "requested_days": days,
                      "source": "Binance SPOT /api/v3/klines (fixed cache)",
                      "data_cutoff": bars[-1]["close_time"]}
    requested_start = (now_ms - days * 24 * 3600 * 1000) // bar_ms * bar_ms
    warnings = []
    fetched = 0

    def fetch_range(start, end):
        """规则 0：分页读取已收盘 K，缓存不接纳未收盘行。"""
        nonlocal fetched
        while start < end:
            page = request_page({"symbol": symbol, "interval": tf,
                                 "startTime": start, "endTime": end - 1, "limit": 1000})
            if not page:
                break
            for raw in page:
                row = dict(zip(COLUMNS, (raw[0], raw[1], raw[2], raw[3], raw[4], raw[6])))
                bar = normalize(row, now_ms, bar_ms)
                if bar is not None:
                    fetched += int(bar["open_time"] not in cached)
                    cached[bar["open_time"]] = bar
            following = int(page[-1][0]) + bar_ms
            if following <= start:
                raise RuntimeError("接口分页未前进")
            start = following
            if len(page) < 1000:
                break

    try:
        if cached:
            earliest, latest = min(cached), max(cached)
            # 优先补最新数据；历史补拉失败也不影响已取回的新数据。
            fetch_range(latest + bar_ms, now_ms)
            if requested_start < earliest:
                fetch_range(requested_start, earliest)
        else:
            fetch_range(requested_start, now_ms)
    except (RuntimeError, ValueError, OSError):
        warnings.append("网络拉取未全部完成，使用本地已收盘现货缓存；数据未伪造。")
    if not cached:
        raise RuntimeError("无可用现货缓存，且未拉取到已收盘数据")
    all_bars = sorted(cached.values(), key=lambda b: b["open_time"])
    for left, right in zip(all_bars, all_bars[1:]):
        if right["open_time"] - left["open_time"] != bar_ms:
            raise ValueError("缓存存在缺口，拒绝跨缺口推进")
    # 先构造完整 CSV，再替换原文件，避免网络中断破坏缓存。
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(all_bars)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".csv.tmp")
    temporary.write_text(stream.getvalue(), encoding="utf-8")
    temporary.replace(path)
    bars = [b for b in all_bars if b["open_time"] >= requested_start]
    if not bars:
        bars = all_bars  # 网络不可用且缓存较旧时仍允许真实缓存验收。
    return bars, {"warnings": warnings, "fetched_bars": fetched,
                  "cached_bars": len(all_bars), "requested_days": days,
                  "source": "Binance SPOT /api/v3/klines",
                  "data_cutoff": bars[-1]["close_time"]}
