#!/usr/bin/env python3
"""BTC 信号监控 - 每日自动采集脚本

功能：
1. 自动采集 CoinMetrics（MVRV、价格、交易所流）
2. 自动采集 Fear & Greed Index
3. 自动采集 Binance（资金费率、未平仓量）
4. ETF 数据通过 Tavily 搜索获取（输出待处理）
5. 更新筑底清单状态
6. 生成每日摘要

用法：
    python3 btc_daily_collect.py                    # 采集今天数据
    python3 btc_daily_collect.py --date 2026-08-20  # 采集指定日期
"""

import json
import sys
import os
import re
import ssl
import urllib.request
from datetime import datetime, date, timedelta
from pathlib import Path

# 添加脚本目录到路径
sys.path.insert(0, str(Path(__file__).parent))
from btc_monitor_db import (
    init_db, upsert_daily_metrics, log_collect, get_conn,
    check_checklist, update_checklist_status, get_recent_metrics,
    update_auto_support, check_top_checklist, update_top_checklist_status
)
from btc_collector import collect_fear_greed, collect_binance, collect_binance_spot_klines, collect_mvrv_bitcoindata, collect_mvrv_coinmetrics, collect_all_top_indicators


def _push_state_path() -> Path:
    """当日飞书推送幂等状态文件（防止同日重复推送）。"""
    return Path(__file__).parent.parent / "reports" / ".feishu_push_state.json"


def _already_pushed_today(target_date: str) -> bool:
    try:
        p = _push_state_path()
        if p.exists():
            return json.loads(p.read_text()).get("last_push_date") == target_date
    except Exception:
        pass
    return False


def _mark_pushed_today(target_date: str) -> None:
    try:
        p = _push_state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"last_push_date": target_date}))
    except Exception:
        pass


def _prev_trading_day(target_date: str) -> str:
    """返回 target_date 的前一交易日（简单跳过周末）。

    Farside 在美东晚间/夜间更新，每天早间跑采集时表上只有前一交易日的行；
    当天行要等美东当日盘后才出现。
    """
    dt = datetime.strptime(target_date, "%Y-%m-%d") - timedelta(days=1)
    while dt.weekday() >= 5:  # 5=周六, 6=周日
        dt -= timedelta(days=1)
    return dt.strftime("%Y-%m-%d")


# ============================================================
# ETF 自动采集（2026-09-24 上线）：jina → Farside BTC 表
# 替代旧的"只提示人工 Tavily 补录"半自动模式；手动参数仍保留。
# ============================================================
FARSIDE_JINA = "https://r.jina.ai/https://farside.co.uk/btc/"
_FETCH_PROXY = "http://127.0.0.1:7890"


def _fetch_via_proxy(url: str, timeout: int = 90) -> str:
    """走本地代理抓取（jina/Farside 直连大陆超时）。"""
    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": _FETCH_PROXY, "https": _FETCH_PROXY}),
        urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers={"User-Agent": "btc-monitor/1.0"})
    with opener.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def collect_etf_from_farside() -> dict:
    """jina → Farside BTC ETF 表，解析 {ISO日期: 净流入$M}。

    行样例（与 Farside ETH 表同构，解析逻辑照抄 cf-crypto-site sync_daily 已验证实现）：
        | 21 Sep 2026 | 381.4 | ... | 999.0 |     最后一个数值列=Total，括号=负数。
    无日期行（Total/Average 等）不匹配正则，静默跳过。
    """
    txt = _fetch_via_proxy(FARSIDE_JINA)
    flows = {}
    for line in txt.splitlines():
        m = re.match(r"\|\s*(\d{2} [A-Za-z]{3} \d{4})\s*\|(.+)\|\s*$", line.strip())
        if not m:
            continue
        cells = [c.strip().replace(",", "") for c in m.group(2).split("|")]
        if not cells:
            continue
        s = cells[-1]
        neg = s.startswith("(") and s.endswith(")")
        if neg:
            s = s[1:-1]
        try:
            flow = float(s)
        except ValueError:
            continue
        day = datetime.strptime(m.group(1), "%d %b %Y").date().isoformat()
        flows[day] = -flow if neg else flow
    return flows


def sync_etf_from_farside(target_date: str) -> tuple:
    """用 Farside 表回填/修正 daily_metrics 的 ETF 净流入，返回 (fill, fix, detail)。

    保守自愈规则：
      date <= D-2   Farside 值覆盖（issuers 已报齐的终值；修正 provisional 错值）
      date == D-1   仅 DB 为空时首填（防 provisional 写入；错值次日由上一条规则自愈）
      date >= D     跳过（当日行未报齐，宁缺毋滥）
    """
    flows = collect_etf_from_farside()
    if not flows:
        return 0, 0, "farside parsed=0 rows"
    d2 = (datetime.strptime(target_date, "%Y-%m-%d").date() - timedelta(days=2)).isoformat()
    d1 = (datetime.strptime(target_date, "%Y-%m-%d").date() - timedelta(days=1)).isoformat()
    conn = get_conn()
    have = {r["date"]: r["etf_net_flow_m"] for r in conn.execute(
        "SELECT date, etf_net_flow_m FROM daily_metrics WHERE etf_net_flow_m IS NOT NULL")}
    conn.close()
    fill, fix, rows = 0, 0, []
    for d in sorted(flows):
        if d >= target_date:
            continue  # 当日行未报齐，跳过
        v = flows[d]
        hv = have.get(d)
        if d <= d2:
            if hv is None or abs(hv - v) > 0.01:   # 终值覆盖/修正
                upsert_daily_metrics({"date": d, "etf_net_flow_m": v})
                rows.append(f"{d}={v}" + (f"(原{hv:g})" if hv is not None else "(新)"))
                fix += 1
        elif d == d1 and hv is None:               # 昨日仅首填
            upsert_daily_metrics({"date": d, "etf_net_flow_m": v})
            rows.append(f"{d}={v}(首填)")
            fill += 1
    return fill, fix, "; ".join(rows[:8]) + (" ..." if len(rows) > 8 else "")


def collect_etf_via_tavily(target_date: str) -> dict:
    """通过 Tavily 搜索获取 ETF 数据

    注意：Tavily API 需要通过 Agent 调用，这里生成搜索命令供 Agent 使用
    返回需要手动补充的提示信息

    2026-09-22 修复：Farside 早间只发布前一交易日的行数据，搜索关键词用
    target_date（今天）会长期搜不到（collect_log 恒 pending）。改为搜索
    前一交易日，并在提示里带上 --etf-date 补录参数。
    """
    prev_day = _prev_trading_day(target_date)
    dt = datetime.strptime(prev_day, "%Y-%m-%d")
    month_day = dt.strftime("%b %d")  # e.g., "Sep 21"
    year = dt.strftime("%Y")

    search_query = f"Bitcoin spot ETF net flow {month_day} {year}"

    return {
        "source": "etf",
        "status": "need_agent",
        "search_query": search_query,
        "etf_date": prev_day,
        "message": f"需要通过 Tavily 搜索: {search_query}（Farside 早间仅有前一交易日 {prev_day} 数据；补录用 --etf-date {prev_day} --etf-flow <值>）"
    }


def get_latest_metrics(recent: list) -> dict:
    """从多天数据中取每个指标的最新可用值"""
    metrics = {}
    fields = ['price_usd', 'mvrv', 'fear_greed_value', 'fear_greed_label',
              'funding_rate', 'open_interest', 'etf_net_flow_m', 'etf_total_aum_b',
              'exchange_flow_in', 'exchange_flow_out']
    for f in fields:
        for r in recent:
            if r.get(f) is not None:
                metrics[f] = r[f]
                break
    return metrics


def generate_daily_report(target_date: str, metrics: dict, checklist: dict) -> str:
    """生成每日报告 Markdown"""
    
    price_str = f"${metrics['price_usd']:,.2f}" if metrics.get('price_usd') is not None else '-'
    # MVRV 是 T+1 源、且可能滞后：展示值必须带 as_of 日期，否则旧值会被误读成当日值
    if metrics.get('mvrv') is not None:
        _mvrv_asof = metrics.get('_mvrv_asof')
        mvrv_str = f"{metrics['mvrv']:.4f}" + (f" ({_mvrv_asof[5:].replace('-', '/')})" if _mvrv_asof else "")
    else:
        mvrv_str = '-'
    fg_str = f"{metrics.get('fear_greed_value', '-')} ({metrics.get('fear_greed_label', '-')})"
    fr_str = f"{metrics['funding_rate']:.6f}" if metrics.get('funding_rate') is not None else '-'
    oi_str = f"{metrics['open_interest']:,.2f} BTC" if metrics.get('open_interest') is not None else '-'
    flow_in_str = f"{metrics['exchange_flow_in']:,.0f} BTC" if metrics.get('exchange_flow_in') is not None else '-'
    flow_out_str = f"{metrics['exchange_flow_out']:,.0f} BTC" if metrics.get('exchange_flow_out') is not None else '-'
    
    report = f"""# BTC 每日监控报告

**日期**: {target_date}  
**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---

## 📊 核心指标

| 指标 | 数值 | 状态 |
|------|------|------|
| **BTC 价格** | {price_str} | - |
| **MVRV** | {mvrv_str} | {'✅ 1.0-1.2' if metrics.get('mvrv') and 1.0 <= metrics['mvrv'] <= 1.2 else '❌ 目标 1.0-1.2'} |
| **恐惧贪婪指数** | {fg_str} | {'✅ <15' if metrics.get('fear_greed_value') and metrics['fear_greed_value'] < 15 else '❌ 目标 <15'} |
| **ETF 单日净流入** | {'$' + str(round(metrics['_etf_display_flow'], 1)) + 'M' + (f"（{metrics.get('_etf_asof', '')}）" if metrics.get('_etf_asof') and metrics.get('_etf_asof') != target_date else '') if metrics.get('_etf_display_flow') is not None else '待补充'} | - |
| **ETF 总 AUM** | {'$' + str(round(metrics['_etf_display_aum'], 2)) + 'B' if metrics.get('_etf_display_aum') is not None else '待补充'} | - |
| **资金费率** | {fr_str} | {'✅ >0' if metrics.get('funding_rate') and metrics['funding_rate'] > 0 else '❌ 目标 >0'} |
| **未平仓量** | {oi_str} | - |
| **交易所流入** | {flow_in_str} | - |
| **交易所流出** | {flow_out_str} | - |

---

## 🎯 筑底清单状态

**满足信号数: {checklist['signals_met']}/6**

| # | 信号 | 当前值 | 目标 | 状态 |
|---|------|--------|------|------|
"""
    
    details = checklist.get('details', {})
    signal_names = {
        '1_mvrv': 'MVRV 回落',
        '2_fear_greed': '恐惧贪婪极值',
        '3_etf_inflow': 'ETF 连续流入',
        '4_spot_perp': '现货+永续需求',
        '5_second_test': '二次探底不破低',
        '6_time_window': '时间窗口 Q4'
    }
    
    for key, name in signal_names.items():
        d = details.get(key, {})
        status = "✅" if d.get('status') else "❌"
        value = d.get('value', d.get('inflow_days', d.get('consecutive_days', d.get('period_low', d.get('current', '-')))))
        target = d.get('target', d.get('target_days', d.get('support', '-')))
        
        # 格式化值
        if key == '1_mvrv' and isinstance(value, float):
            # 带数据日期（MVRV 为 T+1 源且可能滞后，不带日期会把旧值误读成当日值）
            _mvrv_asof = d.get('as_of') or ''
            value = f"{value:.4f}" + (f" ({_mvrv_asof[5:].replace('-', '/')})" if _mvrv_asof else "")
        elif key == '2_fear_greed' and isinstance(value, int):
            value = f"{value}"
        elif key == '3_etf_inflow':
            total = d.get('total_trading_days', 20)
            value = f"{value}/{total}天"
        elif key == '4_spot_perp':
            # 与 HTML 报告同口径：details 里没有 value 键，通用取键会回落成 '-天'
            value = f"累计 {d.get('cumulative_30d', 0):.4f} / 7日均值 {d.get('avg_7d', 0):.6f}"
            target = '>0 且 >0'
        elif key == '5_second_test':
            # 与 HTML 报告同口径：前低 + 来源 + 锚定日期（原通用取键只会得到 '-'）
            if d.get('support_level'):
                _src = {'manual': '人工', 'auto': '自动'}.get(
                    d.get('support_source'), d.get('support_source', '?'))
                value = f"前低 ${d['support_level']:,.0f} ({_src}·锚定{d.get('support_anchor', '-')})"
            target = '回踩不破前低'
        
        report += f"| {key.split('_')[0]} | {name} | {value} | {target} | {status} |\n"
    
    # 操作建议
    action = "观望"
    if checklist['signals_met'] >= 3:
        action = "🟢 可开始分批建仓"
    elif checklist['signals_met'] >= 2:
        action = "🟡 密切关注"

    # ---- 见顶清单 v2 区块 ----
    top_section = ""
    try:
        top = check_top_checklist()
        state_icon = {"confirm": "🔴", "region": "⚠️", "normal": "🟢"}.get(top["level"], "·")
        dim_icon = {"warn": "⚠️ 过热", "turn": "🔴 转折", "green": "🟢 正常", None: "⏳ 无数据"}
        top_section += f"""
---

## 🔺 见顶清单 v2（六维三态）

**{state_icon} {top['action']}** · 过热 {top['overheat_cnt']} 维 / 转折 {top['turn_cnt']} 维（硬信号转折 {top['hard_turn']}）· 数据覆盖 {top['data_ok']}/6 维

| 维度 | 状态 | 当前值 | 判定说明 |
|------|------|--------|----------|
"""
        for d in top["dims"]:
            val = d.get("value")
            val_str = str(val) if val is not None else "-"
            top_section += f"| {d['name']} | {dim_icon.get(d['state'], '·')} | {val_str} | {d['note']} |\n"
        cyc = top["cycle"]
        top_section += f"""
**🕐 减半周期钟**: {cyc['phase']}
下轮减半 ≈ {cyc['next_halving']}（还剩 {cyc['days_to_next_halving']} 天），理论顶部高危窗 **{cyc['next_high_risk_window']}**

> 触发规则：⚠️≥2 维过热 → 停止加仓；🔴≥2 维转折且含资金流/杠杆硬信号 → 执行离场。
> 估值/情绪慢变量单独永不触发行动。参数：MVRV-Z 警戒线 {4.0}、SOPR 转折连续 {3} 天。
"""
    except Exception as e:
        top_section = f"\n---\n\n## 🔺 见顶清单 v2\n\n⚠️ 计算异常: {e}\n"

    report += f"""
**操作建议**: {action}
{top_section}
---

## 📈 近7天趋势

"""
    
    recent = get_recent_metrics(7)
    if recent:
        report += "| 日期 | 价格 | MVRV | 恐惧贪婪 | ETF净流入 | 资金费率 |\n"
        report += "|------|------|------|----------|-----------|----------|\n"
        for r in recent:
            price = f"${r['price_usd']:,.0f}" if r.get('price_usd') else '-'
            mvrv = f"{r['mvrv']:.4f}" if r.get('mvrv') else '-'
            fg = str(r['fear_greed_value']) if r.get('fear_greed_value') is not None else '-'
            etf = f"${r['etf_net_flow_m']:.1f}M" if r.get('etf_net_flow_m') is not None else '-'
            fr = f"{r['funding_rate']:.6f}" if r.get('funding_rate') is not None else '-'
            report += f"| {r['date']} | {price} | {mvrv} | {fg} | {etf} | {fr} |\n"
    
    report += f"""
---

## 📝 备注

- 数据源: Binance 现货日K (价格/现货量), bitcoin-data.com (MVRV, T+1), alternative.me (恐惧贪婪), Binance (资金费率/未平仓), CoinMarketCap (ETF)
- Binance 数据通过 Clash 代理获取
- ETF 数据需通过 Tavily 搜索补充
- 筑底清单满足 3/6 以上时触发建仓提醒

---

*报告由 BTC Monitor 自动生成*
"""
    
    return report


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="BTC 每日数据采集")
    parser.add_argument("--date", default=date.today().isoformat(), 
                        help="采集日期 (YYYY-MM-DD)，默认今天")
    parser.add_argument("--etf-flow", type=float, help="ETF 单日净流入（百万美元）")
    parser.add_argument("--etf-aum", type=float, help="ETF 总资产净值（十亿美元）")
    parser.add_argument("--etf-date", default=None,
                        help="ETF 数据归属交易日 (YYYY-MM-DD)。Farside 每天早上发布的是前一交易日数据，"
                             "记到采集日名下会造成整体右移（2026-09-20 确诊的 off-by-one），补采时必须指定")
    parser.add_argument("--etf-refresh-file", default=None,
                        help="按真实交易日批量回刷 ETF 的 JSON 文件。格式: "
                             '{"2026-09-18": {"flow": 433.0, "aum": 102.0}, "2026-09-19": null}，'
                             "值为 null 表示清除该日期的 ETF 字段（用于清理错位行）")
    parser.add_argument("--report", action="store_true", help="生成每日报告")
    parser.add_argument("--no-chart", action="store_true", help="不生成 ETF 图表")
    parser.add_argument("--no-feishu", action="store_true", help="不推送到飞书")
    parser.add_argument("--force-push", action="store_true", help="即使当日已推送过也强制重推")
    parser.add_argument("--push-note", default=None,
                        help="重发/特殊推送时的说明，会作为一条文本先于报告发出（解释为什么重发）")
    parser.add_argument("--output-dir", default=str(Path(__file__).parent.parent / "reports"),
                        help="报告输出目录")
    
    args = parser.parse_args()
    
    target_date = args.date
    print(f"\n{'='*50}")
    print(f"🔄 BTC 每日采集 - {target_date}")
    print(f"{'='*50}\n")
    
    # 初始化数据库
    init_db()
    
    # 合并数据
    metrics = {"date": target_date}
    
    # 1. Binance 现货日K：价格 + 成交量（CoinMetrics 已退役；全量回填历史，幂等）
    print("📡 [1/4] Binance 现货K线（价格+成交量）...")
    try:
        r1 = collect_binance_spot_klines()
        log_collect("binance_spot_klines", r1["status"], r1.get("message", ""))
        if r1["status"] == "ok":
            for row in r1["data"]:
                # 历史行补写：COALESCE 保护 FG/funding 等字段不被抹除
                upsert_daily_metrics({"date": row["date"],
                                      "price_usd": row["price_usd"],
                                      "spot_volume": row["spot_volume"]})
            if r1.get("latest"):
                # 今天行写实时价（二次探底的"当前价"判定用它；次日自动修正为收盘价）
                metrics.update({"price_usd": r1["latest"]["price_usd"]})
            lv = r1["data"][-1]
            print(f"   ✅ 覆盖 {r1['count']} 天（{lv['date']} 收盘 ${lv['price_usd']:,.0f} / 量 {lv['spot_volume']/1e9:.2f}B）")
        else:
            print(f"   ⚠️ {r1.get('message')}")
    except Exception as e:
        print(f"   ❌ 异常: {e}")
        log_collect("binance_spot_klines", "error", str(e))

    # 1.6 MVRV（bitcoin-data.com 替代 CoinMetrics；全量回填，幂等，T+1 出数）
    # 限流友好：与 1.7 共享免费档 10 请求/小时配额（2026-09-12 曾因高频重跑把配额打爆，
    # MVRV 连续 4 天缺数），故 DB 已有昨日值时跳过本次请求，把配额留给 1.7。
    print("📡 [1.6/4] MVRV（bitcoin-data.com）...")
    try:
        _mvrv_skip = False
        _skip_reason = ""
        try:
            # 省配额判据（2026-09-17 重构）。旧版只看"DB 已有昨日值"，会被复制值自锁：
            # 兜底旧值被写进当天行 → 次日判据即误判达标 → 永不请求（MVRV 冻结 9/12~9/17）。
            # 现改为：1) 今日已成功取过数 → 同日重跑不再请求（这才是"省配额"的本意）
            #        2) DB 已有昨日及更新的真实值（mvrv > 0）→ 无需请求
            _today_ok = get_conn().execute(
                "SELECT COUNT(*) FROM collect_log WHERE date = ? "
                "AND source IN ('coinmetrics_mvrv', 'bitcoindata_mvrv') AND status = 'ok'",
                (date.today().isoformat(),)).fetchone()[0]
            if _today_ok:
                _mvrv_skip, _skip_reason = True, f"今日已成功取数 {_today_ok} 次，同日重跑省配额"
            else:
                _latest_mvrv = get_conn().execute(
                    "SELECT MAX(date) FROM daily_metrics WHERE mvrv IS NOT NULL AND mvrv > 0").fetchone()[0]
                _yday = (date.today() - timedelta(days=1)).isoformat()
                if _latest_mvrv and _latest_mvrv >= _yday:
                    _mvrv_skip, _skip_reason = True, f"DB 已有 {_latest_mvrv} 的 MVRV（T+1 出数已达标）"
        except Exception:
            pass  # 判断失败则照常请求
        if _mvrv_skip:
            print(f"   ⏭️ {_skip_reason}，跳过请求")
            log_collect("coinmetrics_mvrv", "skipped", _skip_reason)
            # 顶部 KPI 需要最近可用值（T+1 源导致今天行恒为 None，取 DB 最近一条真实值）。
            # 只用于展示，并记录 as_of 日期；写库时会被剔除，绝不写进当天行。
            _row = get_conn().execute(
                "SELECT date, mvrv FROM daily_metrics WHERE mvrv IS NOT NULL AND mvrv > 0 "
                "ORDER BY date DESC LIMIT 1").fetchone()
            if _row:
                metrics.update({"mvrv": _row[1], "_mvrv_asof": _row[0]})
        else:
            # 主源 CoinMetrics（2026-09-13 恢复；bitcoin-data.com 免费档延迟 7 天）
            r16 = collect_mvrv_coinmetrics()
            if r16["status"] != "ok":
                print(f"   ⚠️ CoinMetrics: {r16.get('message')}，回退 bitcoin-data.com")
                log_collect("coinmetrics_mvrv", r16["status"], r16.get("message", ""))
                r16 = collect_mvrv_bitcoindata()
                log_collect("bitcoindata_mvrv", r16["status"], r16.get("message", ""))
            else:
                log_collect("coinmetrics_mvrv", r16["status"], r16.get("message", ""))
            if r16["status"] == "ok":
                # 只落库真实行（mvrv > 0）；展示值另存 _mvrv_asof，绝不写进当天行
                _rows = [r for r in r16["data"] if r.get("mvrv") and r["mvrv"] > 0]
                for row in _rows:
                    upsert_daily_metrics({"date": row["date"], "mvrv": row["mvrv"]})
                if _rows:
                    mv = _rows[-1]
                    metrics.update({"mvrv": mv["mvrv"], "_mvrv_asof": mv["date"]})  # 顶部 KPI 用最近可用值
                    print(f"   ✅ 覆盖 {len(_rows)} 天（最新 {mv['date']}: MVRV {mv['mvrv']:.4f}）")
            else:
                print(f"   ⚠️ {r16.get('message')}")
    except Exception as e:
        print(f"   ❌ 异常: {e}")
        log_collect("bitcoindata_mvrv", "error", str(e))

    # 1.7 见顶系统 v2 链上指标（bitcoin-data.com 六端点；限流友好：间隔8s、429熔断、增量续传）
    print("📡 [1.7/4] 见顶链上指标（mvrv-z/sopr/puell/nupl/reserve-risk/realized-profit）...")
    try:
        top_summary = collect_all_top_indicators(interval_sec=8.0)
        log_collect("bitcoindata_top6",
                    "ok" if not top_summary["failed"] else ("rate_limited" if top_summary["rate_limited"] else "partial"),
                    f"ok={len(top_summary['ok'])} failed={len(top_summary['failed'])}")
        if not top_summary["ok"] and not top_summary["failed"]:
            print("   ⚠️ 无端点成功")
    except Exception as e:
        print(f"   ❌ 异常: {e}")
        log_collect("bitcoindata_top6", "error", str(e))

    # 2. Fear & Greed
    print("📡 [2/4] Fear & Greed Index...")
    r2 = collect_fear_greed(target_date)
    log_collect("fear_greed", r2["status"], r2.get("message", ""))
    if r2["status"] == "ok":
        metrics.update(r2["data"])
        print(f"   ✅ 恐惧贪婪={r2['data']['fear_greed_value']} ({r2['data']['fear_greed_label']})")
    else:
        print(f"   ⚠️ {r2['message']}")
    
    # 3. Binance
    print("📡 [3/4] Binance...")
    r3 = collect_binance()
    log_collect("binance", r3["status"], r3.get("message", ""))
    if r3["status"] == "ok":
        metrics.update(r3["data"])
        print(f"   ✅ 资金费率={r3['data']['funding_rate']:.6f}, 未平仓={r3['data']['open_interest']:,.2f} BTC")
    else:
        print(f"   ⚠️ {r3['message']}")
    
    # 3.5 同步 OI 历史数据到 oi_daily 表
    try:
        import requests as _req
        _url = "https://fapi.binance.com/futures/data/openInterestHist"
        _params = {"symbol": "BTCUSDT", "period": "1d", "limit": 31}
        _r = _req.get(_url, params=_params, proxies={"https": "http://127.0.0.1:7890"}, timeout=15)
        if _r.status_code == 200:
            import sqlite3 as _sqlite3
            _conn = _sqlite3.connect(str(Path(__file__).parent.parent / "data" / "btc_monitor.db"))
            _count = 0
            for _d in _r.json():
                from datetime import datetime as _dt
                _date = _dt.fromtimestamp(_d["timestamp"] / 1000).strftime("%Y-%m-%d")
                _conn.execute(
                    "INSERT OR REPLACE INTO oi_daily (date, oi_btc, oi_usd) VALUES (?, ?, ?)",
                    (_date, float(_d["sumOpenInterest"]), float(_d["sumOpenInterestValue"])),
                )
                _count += 1
            _conn.commit()
            _conn.close()
            print(f"   ✅ OI 历史同步: {_count} 条")
    except Exception as e:
        print(f"   ⚠️ OI 历史同步失败: {e}")
    
    # 3.6 同步资金费率历史数据
    try:
        import requests as _req
        _url = "https://fapi.binance.com/fapi/v1/fundingRate"
        _params = {"symbol": "BTCUSDT", "limit": 1000}
        _r = _req.get(_url, params=_params, proxies={"https": "http://127.0.0.1:7890"}, timeout=15)
        if _r.status_code == 200:
            import sqlite3 as _sqlite3
            from datetime import datetime as _dt, timezone as _tz, timedelta as _td
            _conn = _sqlite3.connect(str(Path(__file__).parent.parent / "data" / "btc_monitor.db"))
            _daily = {}
            for _d in _r.json():
                _dt8 = _dt.fromtimestamp(_d["fundingTime"] / 1000, tz=_tz(_td(hours=8)))
                _date = _dt8.strftime("%Y-%m-%d")
                _rate = float(_d["fundingRate"])
                if _date not in _daily:
                    _daily[_date] = []
                _daily[_date].append(_rate)
            _count = 0
            for _date, _rates in _daily.items():
                _avg = sum(_rates) / len(_rates)
                _conn.execute(
                    """INSERT INTO daily_metrics (date, funding_rate) VALUES (?, ?)
                       ON CONFLICT(date) DO UPDATE SET funding_rate = excluded.funding_rate""",
                    (_date, _avg),
                )
                _count += 1
            _conn.commit()
            _conn.close()
            print(f"   ✅ 资金费率历史同步: {_count} 天")
    except Exception as e:
        print(f"   ⚠️ 资金费率历史同步失败: {e}")
    
    # 4. ETF（外部传入或提示需要 Agent）
    print("📡 [4/4] ETF 数据...")
    _etf_written_today = False   # True=etf 值属于 target_date 本身（旧模式），需随 metrics 写库
    farside_fail = False         # True=Farside 抓取失败且未兜底成功（推送护栏用，2026-10-23）
    if args.etf_refresh_file:
        # 按真实交易日批量回刷（修复 2026-09-20 确诊的 off-by-one + 终值修正）。
        # Farside 每天早上发布的行是前一交易日的数据，且当天行后续会修正为终值；
        # 此模式由 Agent 用 Tavily 抓 Farside 全表后按「行自带日期」生成 JSON 回刷。
        try:
            with open(args.etf_refresh_file, encoding="utf-8") as _f:
                _refresh = json.load(_f)
        except Exception as e:
            print(f"   ❌ refresh 文件解析失败: {e}")
            sys.exit(2)
        _n_up, _n_clear = 0, 0
        for _d, _v in sorted(_refresh.items()):
            try:
                datetime.strptime(_d, "%Y-%m-%d")
            except ValueError:
                print(f"   ⚠️ 跳过非法日期: {_d}")
                continue
            if _v is None:
                # upsert 的 ON CONFLICT 用 COALESCE 保护旧值，null 会被忽略；
                # 清除错位行必须显式 UPDATE（只清 etf 两字段，不碰价格等其他维度）
                _c = get_conn()
                _c.execute(
                    "UPDATE daily_metrics SET etf_net_flow_m = NULL, etf_total_aum_b = NULL WHERE date = ?",
                    (_d,),
                )
                _c.commit()
                _c.close()
                _n_clear += 1
                print(f"   🧹 清除错位行 {_d}")
            else:
                _p = {"date": _d}
                if _v.get("flow") is not None:
                    _p["etf_net_flow_m"] = _v["flow"]
                if _v.get("aum") is not None:
                    _p["etf_total_aum_b"] = _v["aum"]
                upsert_daily_metrics(_p)
                _n_up += 1
                print(f"   ✅ 回刷 {_d}: flow={_v.get('flow')}, aum={_v.get('aum')}")
        log_collect("etf", "ok", f"refresh_file: upsert={_n_up}, cleared={_n_clear}")
        print(f"   ✅ 批量回刷完成: upsert={_n_up}, cleared={_n_clear}")
    elif args.etf_flow is not None or args.etf_aum is not None:
        if args.etf_date:
            # 指定归属日期：直接按该日期 upsert（不再记到采集日名下）
            _p = {"date": args.etf_date}
            if args.etf_flow is not None:
                _p["etf_net_flow_m"] = args.etf_flow
            if args.etf_aum is not None:
                _p["etf_total_aum_b"] = args.etf_aum
            upsert_daily_metrics(_p)
            print(f"   ✅ 净流入=${args.etf_flow}M, AUM=${args.etf_aum}B → 记入 {args.etf_date}")
        else:
            # 旧模式：记到采集日名下（已知会造成日期右移，仅为兼容保留并提示）
            metrics["etf_net_flow_m"] = args.etf_flow
            metrics["etf_total_aum_b"] = args.etf_aum
            _etf_written_today = True
            print(f"   ✅ 净流入=${args.etf_flow}M, AUM=${args.etf_aum}B（记入 {target_date}）")
            print(f"   ⚠️ 未指定 --etf-date：该值将记到采集日名下，若它实为前一交易日数据请改用 --etf-date")
        if not _etf_written_today:
            log_collect("etf", "ok", f"flow={args.etf_flow}, aum={args.etf_aum}, as_of={args.etf_date or 'refresh'}")
    else:
        # ── 自动环节（2026-09-24）：jina → Farside BTC 表回填缺口+终值修正 ──
        metrics["etf_net_flow_m"] = None
        metrics["etf_total_aum_b"] = None
        farside_fail = False
        try:
            _fill, _fix, _detail = sync_etf_from_farside(target_date)
        except Exception as _e:
            _fill, _fix, _detail = 0, 0, f"farside_fail: {_e}"
        if _fill == 0 and _fix == 0 and _detail.startswith("farside_fail"):
            # 抓取失败才回落旧的"人工 Tavily 补录"提示
            farside_fail = True
            etf_hint = collect_etf_via_tavily(target_date)
            print(f"   ⏳ {_detail}")
            print(f"   ⏳ {etf_hint['message']}")
            log_collect("etf", "pending", _detail)
        elif _fill == 0 and _fix == 0:
            print(f"   ✅ Farside 自动核对完成：无缺口（{_detail}）")
            log_collect("etf", "ok", f"farside_auto: no_gap ({_detail})")
        else:
            print(f"   ✅ Farside 自动回填: 首填 {_fill} 行 / 终值修正 {_fix} 行")
            print(f"      {_detail}")
            log_collect("etf", "ok", f"farside_auto: fill={_fill}, fix={_fix}; {_detail}")

    # ETF 展示值：报告头部永远显示「最近一个有数据交易日」的值（周末/节假日自动顺延）。
    # 注意必须存入下划线前缀键（写库段会过滤），否则回读值会随 metrics 再次写入采集日行，
    # 重新造成日期错位（2026-09-20 第二轮修复时踩过：9/20 名下被回填 433.0）。
    if _etf_written_today:
        metrics["_etf_display_flow"] = metrics.get("etf_net_flow_m")
        metrics["_etf_display_aum"] = metrics.get("etf_total_aum_b")
    else:
        try:
            _conn = get_conn()
            _row = _conn.execute(
                "SELECT date, etf_net_flow_m, etf_total_aum_b FROM daily_metrics "
                "WHERE etf_net_flow_m IS NOT NULL AND date <= ? ORDER BY date DESC LIMIT 1",
                (target_date,),
            ).fetchone()
            _conn.close()
            if _row:
                metrics["_etf_display_flow"] = _row[1]
                metrics["_etf_display_aum"] = _row[2]
                metrics["_etf_asof"] = _row[0]
                print(f"   📊 报告展示值: { _row[0] } 净流入=${_row[1]}M")
        except Exception as e:
            print(f"   ⚠️ ETF 展示值回读失败: {e}")
    
    # 写入数据库
    print("\n💾 写入数据库...")
    _db_payload = {k: v for k, v in metrics.items() if not k.startswith("_")}
    # MVRV 是 T+1 源：真实值已在 1.6 段按各自日期逐行 upsert，这里必须剔除，
    # 否则 metrics['mvrv']（= 最近可用值，常为昨天的数）会被写进"当天行"，
    # 次日跳过判据 MAX(date) WHERE mvrv IS NOT NULL 即误判"已达标"→ 永不请求、
    # 旧值天天复制（2026-09-12 起实际发生的自锁冻结）。
    _db_payload.pop("mvrv", None)
    upsert_daily_metrics(_db_payload)
    print("   ✅ daily_metrics 已更新")
    
    # 重算自动前低（二次探底信号用，manual 设置优先不受影响）
    print("\n📍 更新关键位（swing-low 前低）...")
    sup = update_auto_support()
    if sup.get("level"):
        print(f"   ✅ 前低 ${sup['level']:,.0f}（锚定 {sup['anchor_date']}，此后反弹 {sup['rebound_pct']*100:.1f}%，窗口 {sup['window_days']} 天）")
    else:
        print(f"   ⚠️ 未识别前低: {sup.get('reason')}")

    # 更新筑底清单
    print("\n🎯 检查筑底清单...")
    checklist = update_checklist_status()
    print(f"   满足信号数: {checklist['signals_met']}/6")

    if checklist['signals_met'] >= 3:
        print("   🟢 ⚠️ 信号触发：可开始分批建仓！")

    # 见顶清单 v2（六维三态；当前周期已过顶，系统静默备勤但每日照常体检）
    print("\n🔺 检查见顶清单 v2...")
    try:
        top = update_top_checklist_status()
        state_icon = {"confirm": "🔴", "region": "⚠️ ", "normal": "🟢"}.get(top["level"], "·")
        print(f"   {state_icon} 过热{top['overheat_cnt']}维 / 转折{top['turn_cnt']}维"
              f"(硬信号{top['hard_turn']}) · 数据{top['data_ok']}/6维 → {top['action']}")
        for d in top["dims"]:
            icon = {"warn": "⚠️", "turn": "🔴", "green": "🟢", None: "⏳"}.get(d["state"], "·")
            val = d.get("value")
            print(f"      {icon} {d['name']:<18} {val if val is not None else '-'} | {d['note'][:60]}")
        print(f"   🕐 周期钟: {top['cycle']['phase']}")
    except Exception as e:
        print(f"   ❌ 异常: {e}")
        top = None
    
    # 生成 ETF 图表
    chart_path = None
    if not args.no_chart:
        try:
            from btc_etf_chart import render_chart
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            chart_path = str(output_dir / "etf_flows_latest.png")
            print(f"\n📊 生成 ETF 图表...")
            render_chart(output_path=chart_path)
        except Exception as e:
            print(f"   ⚠️ 图表生成失败: {e}")
    
    # 生成 MVRV 趋势图
    mvrv_chart_path = None
    if not args.no_chart:
        try:
            from btc_mvrv_chart import fetch_mvrv_data, render_chart as render_mvrv_chart
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            mvrv_chart_path = str(output_dir / "mvrv_latest.png")
            print(f"\n📊 生成 MVRV 趋势图...")
            mvrv_data = fetch_mvrv_data(90)
            if mvrv_data:
                render_mvrv_chart(mvrv_data, output_path=mvrv_chart_path)
        except Exception as e:
            print(f"   ⚠️ MVRV 图表生成失败: {e}")
    
    # 生成恐惧贪婪趋势图
    fg_chart_path = None
    if not args.no_chart:
        try:
            from btc_fear_greed_chart import fetch_fg_data, render_chart as render_fg_chart
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            fg_chart_path = str(output_dir / "fear_greed_latest.png")
            print(f"\n📊 生成恐惧贪婪趋势图...")
            fg_data = fetch_fg_data(90)
            if fg_data:
                render_fg_chart(fg_data, output_path=fg_chart_path)
        except Exception as e:
            print(f"   ⚠️ 恐惧贪婪图表生成失败: {e}")
    
    # 生成 OI 趋势图
    oi_chart_path = None
    if not args.no_chart:
        try:
            from btc_oi_chart import fetch_oi_data, render_chart as render_oi_chart
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            oi_chart_path = str(output_dir / "oi_trend_latest.png")
            print(f"\n📊 生成 OI 趋势图...")
            oi_data = fetch_oi_data(180)
            render_oi_chart(oi_data, output_path=oi_chart_path)
        except Exception as e:
            print(f"   ⚠️ OI 图表生成失败: {e}")
    
    # 生成资金费率趋势图
    fr_chart_path = None
    if not args.no_chart:
        try:
            from btc_funding_chart import fetch_funding_data, render_chart as render_fr_chart
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            fr_chart_path = str(output_dir / "funding_rate_latest.png")
            print(f"\n📊 生成资金费率趋势图...")
            fr_data = fetch_funding_data(60)
            if fr_data:
                render_fr_chart(fr_data, output_path=fr_chart_path)
        except Exception as e:
            print(f"   ⚠️ 资金费率图表生成失败: {e}")
    
    # 生成 HTML 报告（含图表）
    html_path = None
    try:
        from btc_report_html import generate_html_report
        print(f"\n📄 生成 HTML 报告...")
        html_path = generate_html_report(target_date, chart_path, mvrv_chart_path, fg_chart_path, oi_chart_path, fr_chart_path)
    except Exception as e:
        print(f"   ⚠️ HTML 报告生成失败: {e}")
    
    # 生成报告
    if args.report:
        print("\n📄 生成报告...")
        report = generate_daily_report(target_date, metrics, checklist)
        
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        report_path = output_dir / f"{target_date}.md"
        
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)
        
        print(f"   ✅ 报告已保存: {report_path}")
    
    # 飞书推送 HTML 报告（ETF 数据缺失时跳过推送，避免推送残缺版）
    if html_path and not args.no_feishu:
        if metrics.get("_etf_display_flow") is None:
            print(f"\n📱 跳过飞书推送: ETF 数据缺失（需先补采 --etf-flow/--etf-aum 再推送）")
        elif farside_fail and not args.force_push:
            # 2026-10-23 修复：Farside 失败时最新交易日 ETF 缺数，先推会发出表格缺数的版本
            # （用户会拿着旧版来问为什么缺数）。跳过推送，由 Agent 兜底补录后 --force-push 重推。
            print(f"\n📱 跳过飞书推送: Farside 抓取失败，最新交易日 ETF 数据待兜底补录（补录后加 --force-push 重推）")
        elif _already_pushed_today(target_date) and not args.force_push:
            print(f"\n📱 跳过飞书推送: {target_date} 已推送过（幂等跳过；如需重推加 --force-push）")
        else:
            try:
                from feishu_send_file import get_feishu_config, get_tenant_token, upload_file, send_file_message
                from feishu_send_text import send_text_message
                print(f"\n📱 推送到飞书...")
                app_id, app_secret, open_id = get_feishu_config()
                if not open_id:
                    raise Exception("未指定接收人: 请设置环境变量 FEISHU_OPEN_ID 或在 config 中配置 open_id")
                token = get_tenant_token(app_id, app_secret)
                # 重发场景：若当日已推过，先发改说明，让接收方知道为何又来一份
                if _already_pushed_today(target_date):
                    if args.push_note:
                        send_text_message(token, open_id, f"📌 重发说明（{target_date}）：{args.push_note}")
                        print(f"   ✅ 重发说明已发送")
                    else:
                        send_text_message(token, open_id, f"📌 提示：{target_date} 的报告为重新推送（未附说明）。")
                        print(f"   ⚠️ 当日重推但未加 --push-note，已发默认提示")
                file_key, file_type = upload_file(token, html_path)
                send_file_message(token, open_id, file_key, file_type)
                print(f"   ✅ 飞书推送完成")
                
                # 推送文本摘要
                summary = generate_daily_report(target_date, metrics, checklist)
                send_text_message(token, open_id, summary)
                print(f"   ✅ 文本摘要已推送")
                _mark_pushed_today(target_date)
            except Exception as e:
                print(f"   ⚠️ 飞书推送失败: {e}")
    
    print(f"\n{'='*50}")
    print(f"✅ 采集完成: {target_date}")
    print(f"{'='*50}\n")
    
    return metrics, checklist, chart_path, html_path


if __name__ == "__main__":
    main()
