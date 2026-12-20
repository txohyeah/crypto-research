# 分期出场 v0.1 业务验收

五币三年数据采用同一批冻结建议。基线按原资金规则在 2R 全平。分期以原始风险为单位，两腿各占 50%。以[分期出场规范](../scaleout-spec.md)的 SO2 区分共同成交与独立占仓。

## 交易与统计规则

### C1 触发集与资金口径不变
- 触发流直接用冻结 `opportunities`（direction=多），出场从 `index+1` 起
- **同类互斥**：按 `type` 占用仓位；一条建议拆两条腿，**两腿全平才算整笔平仓释放仓位**。腿A 已平、腿B 未平期间，同类新建议照旧拦截（reason="同类持仓期间"）
- **重入位移基准**：上一笔同类的**最终 stop_B**（含跟踪上移后的值），不是原始止损
- S12 方向语境校验、`REENTRY_MIN_SHIFT=1.0` 绝对距离口径全部沿用 `capital_analyze` 现有语义

### C2 腿 A（50%，固定）
- 目标 `target_2r = entry + 2*risk`，`risk = entry - 原始stop`
- **同根双触保守**：若某根 K 同时满足 `low <= 原始stop` 与 `high >= target`，腿A 按**止损**结算 `r_A = -1`（不取 +2R），`ambiguous=true`
- 单触 target → `exit_price=target, r_A=+2`；单触 stop → `exit_price=stop, r_A=-1`
- 从触发 K 的下一根才开始判定

### C3 腿 B 共用基础
- 初始 `stop_B = 原始stop`；`risk` 同腿A
- **不得使用入场前已存在的旗子**：任何 HL/LL 引用必须满足 `available_at > trade.available_at` 且 `available_at <= 当根bar.close_time`（防前视，两个条件缺一不可）
- 出场结算价一律按规则价（止损价 / 4R 价）或收盘价（LL 离场），不用盘中未知价
- `r_B = (exit_price - entry) / risk`（可为正：跟踪止损上移到入场价之上后被打掉）

### C4 B1（书中主口径：跟踪止损 + LL 平多停买）
- 每根 K 顺序：**先判出场，再收盘后更新止损**
- 出场判定：
  1. `low <= stop_B` → 按 `stop_B` 结算，`exit_rule="trail_stop"`
  2. 否则若存在新 LL 旗子（`type=="L" && label=="LL" && available_at<=bar.close_time && available_at>trade.available_at`）→ **当根收盘**离场，`exit_price=bar.close`，`exit_rule="LL"`
- 止损更新（仅当本根未出场）：取满足 C3 时间约束的**最新 HL**，候选 `= HL.close - 0.3*HL.atr_snapshot`；仅当候选 `> stop_B` 时上移（单调，绝不下降）；不加"必须高于入场价"的约束
- 无固定目标

### C5 B2（最简：止损不动）
- `stop_B` 恒为原始 stop；无目标；LL 离场规则同 C4

### C6 B3（等幅延伸：4R）
- `stop_B` 恒为原始 stop；`bar.high >= entry + 4*risk` → 按 4R 价结算，`r_B=+4`，`exit_rule="target_4r"`
- LL 离场同 C4；**同根同时满足 4R 与 LL/止损时，按更不利者结算**（止损 > LL > 4R 的优先级），标 `ambiguous=true`

### C7 整笔合成与统计
- `r_total = 0.5*r_A + 0.5*r_B`，Decimal 计算后转 float；断言 `abs(0.5*(r_A+r_B) - r_total) < 1e-9`
- 胜负：`r_total > 0` → win；`r_total <= 0` → loss（等于 0 归 loss，保守；规范里写明）
- 任一腿 `status=open` 则整笔 `status="open"`，`r_total=null`，不进期望与胜率统计，`open` 数单列
- `by_type` / `by_gate` 结构与现有 `summarize` 保持一致

### C8 输出与隔离
- 所有中间产物写入**新目录** `output/pa/scaleout_v0.1/`（`scaleout_btc.json` 等五币 + `scaleout_report.md`）
- 运行前后对 `output/pa/diagnosis3y_capital_v03/` 全量文件做 SHA256 快照比对，必须**零变化**，结果写入报告

同根先结算旧仓，再处理收盘建议。门卫真、假共用同类仓位。S12 为 neutral 或 na 时拒绝重入，long 和 short 均要求新止损与上笔同类最终 stop_B 的绝对距离至少为新建议的 1 倍 ATR100。拒绝的建议不改变参照。

## 边界用例

1. 腿A 先到 2R、腿B 后打原始止损 → `r_total == 0.5*2 + 0.5*(-1) = 0.5`
2. 同根 K 双触（high≥target 且 low≤stop）→ 腿A `r_A=-1` 且 `ambiguous=true`
3. B1 跟踪：HL 使 stop_B 上移到 entry 之上后被打掉 → `r_B > 0`，`exit_rule="trail_stop"`
4. B1 跟踪止损**单调**：候选低于当前 stop_B 时不得下移
5. B1 新 LL 出现 → 当根收盘离场，`exit_rule="LL"`
6. **防前视**：HL 的 `available_at` 晚于当根 `close_time` → 不得生效（构造旗子故意后置）
7. 防前视2：HL 的 `available_at <= trade.available_at`（入场前已有）→ 不得使用
8. B2 全程 stop_B 不变，LL 触发离场
9. B3 到 4R 结算 `r_B=+4`
10. B3 同根 4R 与 stop 双触 → 按 stop 结算（更不利），`ambiguous=true`
11. 末端未出场 → 整笔 `status="open"`、`r_total=None`
12. 整笔 `r_total==0` 判 `loss`
13. 资金口径：腿A 已平、腿B 未平时，同类新建议仍被拦截
14. 重入位移基准取上一笔**最终 stop_B**
15. 在 common_entries 下，基线与 B1/B2/B3 的成交键 (available_at, type, index)、入场时刻和价格一致，构造能区分三种退出结果的行情。共同集合允许同类重叠。独立占仓时各口径成交数可不同。

## 报告验收

两个视角分开列示。BTC、ETH、SOL、BNB、AR 各列全平基线及 B1、B2、B3，逐项报告笔数、已平数、open 数、胜率、平均盈利 R、平均亏损 R、期望 R、总 R、ambiguous 数。合并五币后按三类建议和退出口径汇总。每种结果保留 trades、total、by_type、by_gate 和冻结输入的哈希对照。

## 历史预核值

| 项 | 已核数据 |
|---|---|
| 基线五币合计 | 382 笔 / +13R（BTC +19 / ETH +9 / SOL −4 / BNB +16 / AR −27） |
| 回调买 | 192 笔 / −39R（五币全负） |
| 普通突破 | 149 笔 / +39R（期望最高但门卫恒 false） |
| 三属性 | 41 笔 / +13R（仅 BTC 正，BTC 17 笔 +19R） |

这些数字仅供对齐历史样本。腿 A 兑现 2R、腿 B 原始止损时合计 +0.5R。两腿均触发原始止损仍为 −1R。若 2R 到达率低却各组大幅改善，应复核入场集合、统计分母与时间约束。
