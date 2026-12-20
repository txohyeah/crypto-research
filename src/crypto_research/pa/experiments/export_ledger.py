"""导出 BTC 三年买卖账本到 xlsx（只读数据,不改账本）。"""
import argparse
from ..paths import OUT as PA_OUT
import json, datetime


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    from openpyxl.utils import get_column_letter

    doc = json.loads((PA_OUT / "diagnosis3y_capital_v03/backtest_btc.json").read_text())
    flags = json.loads((PA_OUT / "diagnosis3y_capital_v03/flags_btc.json").read_text())
    cap = doc["capital"]
    bars = flags["bars"]


    def utc(ms):
        return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")


    def local(ms):
        return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")


    wb = Workbook()
    HEAD = Font(bold=True, color="FFFFFF")
    HEAD_FILL = PatternFill("solid", fgColor="2F4F4F")
    GREEN = PatternFill("solid", fgColor="D9EAD3")
    RED = PatternFill("solid", fgColor="F5D5D2")
    GREY = PatternFill("solid", fgColor="464B52")


    def style_head(ws, ncol):
        for c in range(1, ncol + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = HEAD
            cell.fill = HEAD_FILL
            cell.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A2"


    # ---------- Sheet1: 资金账本 ----------
    ws = wb.active
    ws.title = "资金账本(99笔)"
    cols = ["#", "入场时间(记)" , "入场时间(北京)", "买点类型", "过门卫", "入场价", "止损价", "2R目标", "风险(USD)",
            "出场时间(北京)", "出场价", "结果", "R", "累计R"]
    ws.append(cols)
    style_head(ws, len(cols))
    cum = 0.0
    for i, t in enumerate(cap["trades"], 1):
        ws.append([
            i, utc(t["available_at"]), local(t["available_at"]), t["type"],
            "是" if t["passed_gate"] else "否",
            round(t["entry"], 2), round(t["stop"], 2), round(t["target_2r"], 2), round(t["risk"], 2),
            local(t["exit_at"]) if t.get("exit_at") else "持仓中/未平",
            round(t["exit_price"], 2) if t.get("exit_price") else "—",
            {"win": "止盈(2R)", "loss": "止损(-1R)", "open": "未平"}.get(t["status"], t["status"]),
            t["r"] if t.get("r") is not None else "—",
            None,
        ])
        r = ws.max_row
        cum += (t["r"] or 0)
        ws.cell(row=r, column=14).value = round(cum, 2)
        fill = GREEN if t["status"] == "win" else RED if t["status"] == "loss" else GREY
        ws.cell(row=r, column=12).fill = fill
    for c, w in zip("ABCDEFGHIJKLMN", (5, 17, 17, 16, 8, 12, 12, 12, 10, 17, 12, 11, 6, 9)):
        ws.column_dimensions[c].width = w

    # ---------- Sheet2: 研究账 ----------
    ws2 = wb.create_sheet("研究账(223笔·未过门全记录)")
    cols2 = ["#", "入场时间(北京)", "买点类型", "过门卫", "入场价", "止损价", "2R目标", "出场时间(北京)", "结果", "R"]
    ws2.append(cols2)
    style_head(ws2, len(cols2))
    for i, t in enumerate(doc["trades"], 1):
        ws2.append([i, local(t["available_at"]), t["type"], "是" if t["passed_gate"] else "否",
                    round(t["entry"], 2), round(t["stop"], 2), round(t["target_2r"], 2),
                    local(t["exit_at"]) if t.get("exit_at") else "未平",
                    {"win": "止盈(2R)", "loss": "止损(-1R)", "open": "未平"}.get(t["status"], t["status"]),
                    t["r"] if t.get("r") is not None else "—"])
        r = ws2.max_row
        ws2.cell(row=r, column=9).fill = GREEN if t["status"] == "win" else RED if t["status"] == "loss" else GREY
    for c, w in zip("ABCDEFGHIJ", (5, 17, 16, 8, 12, 12, 12, 17, 11, 6)):
        ws2.column_dimensions[c].width = w

    # ---------- Sheet3: 卖出操作提示 ----------
    ws3 = wb.create_sheet("卖出提示(56操作)")
    cols3 = ["#", "时间(北京)", "类型", "当时持仓段", "说明"]
    ws3.append(cols3)
    style_head(ws3, len(cols3))
    sells = [o for o in flags["opportunities"] if o.get("direction") != "多" and o.get("context") == "operation"]
    for i, o in enumerate(sorted(sells, key=lambda x: x["index"]), 1):
        ws3.append([i, local(o["available_at"]), o["type"], o.get("holding_segment_ref", "—"),
                    "该段同类第一次,有仓 → 提示减仓/离场"])
    for c, w in zip("ABCDE", (5, 17, 22, 14, 30)):
        ws3.column_dimensions[c].width = w

    # ---------- Sheet4: 统计 ----------
    ws4 = wb.create_sheet("统计")
    rows = [
        ["指标", "值", "说明"],
        ["资金账本笔数", cap["total"]["count"], "三年 BTC 4h,资金口径(同类互斥+绝对距离重入)"],
        ["已平仓", cap["total"]["closed"], ""],
        ["胜", cap["total"]["wins"], "止盈 2R"],
        ["负", cap["total"]["losses"], "止损 -1R"],
        ["胜率", f"{cap['total']['win_rate']*100:.1f}%", ""],
        ["期望 R/笔", f"{cap['total']['expectancy_r']:+.4f}", "胜率×2 − 负率×1"],
        ["累计 R", round(sum(t["r"] or 0 for t in cap["trades"]), 2), ""],
        ["其中过门卫笔数", sum(1 for t in cap["trades"] if t["passed_gate"]), "门卫 E≥0.25R"],
        ["过门卫期望 R", f"{cap['by_gate'].get('passed', {}).get('expectancy_r', 0):+.4f}" if isinstance(cap.get("by_gate"), dict) else "—", ""],
        ["卖出操作提示", len(sells), "有仓且本段同类第一次"],
    ]
    for r in rows:
        ws4.append(r)
    style_head(ws4, 3)
    for c, w in zip("ABC", (18, 14, 46)):
        ws4.column_dimensions[c].width = w

    out = PA_OUT / "BTC买卖账本_2023-11_2026-11.xlsx"
    wb.save(out)
    print(out)
    print("资金账本:", cap["total"])
    print("by_gate:", json.dumps(cap.get("by_gate"), ensure_ascii=False))
    print("sell_operation:", len(sells))


if __name__ == "__main__":
    main()
