# signals v0.2 交付说明

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

日期：2026-11-04

## 文件改动清单

- `docs/pa/signals-spec.md`：v0.2四证据、组合矩阵、episode、追加字段、实验口径及局限。
- `tech_indicators/pa_crypto/config.py`：K_DEEP=1.25、WEAKENING_P=0.30、WEAKENING_QUORUM=2、过滤器版本。
- `tech_indicators/pa_crypto/signals.py`：每根收盘的因果检测器，强阴线纯判据共享，追加趋势回调买快照与有效门卫。
- `src/crypto_research/pa/render.py`：过滤建议紫色环，hover/详情显示base/effective p及filter_reason；保持灰色资金拦截、三线选中和三层色带。
- `run.py`：生产元信息附过滤器版本与参数；不改变输入数据和上游状态。
- `src/crypto_research/pa/experiments/weakening_experiment.py`：五币一年G0/G1/G2四视角、9/3切分、敏感性、完整资金重放、逐条隔离材料。
- `src/crypto_research/pa/backtest.py`：CLI改写到signals_v02命名结果；既有回测计算与资金规则不变，防止覆盖v0.1存档。
- `tests/test_weakening.py`：24项新增测试。
- `docs/pa/backtest-report-v0.2.md`：本次五币实验报告；`docs/pa/archive/signals-spec-v0.1.md`和`docs/pa/archive/backtest-report-capital-v0.2.md`保留原规范及原资金报告。
- `output/pa/weakening/`：五币完整实验、敏感性、因果证据流、逐条E/门卫变更、基线与核验结果。
- `output/pa/flags_{btc,ar}.{json,html}`：双币90天离线重渲染；`output/pa/backtest_signals_v02_{btc,ar}.json`、`output/pa/backtest_capital_signals_v02_{btc,ar}.json`为新版本派生成绩。

## 测试与运行

174/174通过：原旗子29、状态66、决策27、回测13、资金15，共150项原测试保持逐字不变；新增势能24项。没有调整任何旧断言，不存在未说明的断言语义变化。

新增测试覆盖：线几何/压线/出生在线下/重夺后穿越/先旧后新/重复穿线去重；LH零票与强阴不组合、结构组合、待计票撤销、已计票不回删；加深1.25严格边界、不自比、参照冻结/缺腿；强阴OR含压线；无买点也检测；两票粘性及退出复位；p及门卫字段；旧建议冻结；其他类型隔离；前缀防前视；旧字段归因；训练阈值与9个月切分；G1压线；渲染标记。

双币命令均退出0，旗子、状态、事后视图、决策账本断言通过；使用既有缓存，不拉数。HTML通过Node语法检查、JSON/页面建议载荷逐字对照及无外部请求检查；本轮未作浏览器截图目检。

```bash
PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol BTCUSDT --days 90
PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol ARUSDT --days 90
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.weakening_experiment
```

| 币种 | 数据截止UTC | 建议总数 | 降档回调买 | HTML字节 |
| --- | --- | ---: | ---: | ---: |
| BTC | 2026-11-02T23:59:59.999000+00:00 | 41 | 7 | 960246 |
| AR | 2026-11-03T23:59:59.999000+00:00 | 42 | 4 | 946203 |

## 三组核心对照

| 时段 | 组 | 笔数 | 已平仓 | 胜率 | 期望R/笔 | 新增拦赢家 | 新增拦亏家 | 新增拦open | 净过滤收益R |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 全年 | G0 | 265 | 265 | 0.2491 | -0.2528 | 0 | 0 | 0 | +0 |
| 全年 | G1 | 155 | 155 | 0.2387 | -0.2839 | 29 | 81 | 0 | +23 |
| 全年 | G2 | 19 | 19 | 0.2105 | -0.3684 | 62 | 184 | 0 | +60 |
| 训练期 | G0 | 176 | 175 | 0.2686 | -0.1943 | 0 | 0 | 0 | +0 |
| 训练期 | G1 | 116 | 116 | 0.2672 | -0.1983 | 16 | 43 | 1 | +11 |
| 训练期 | G2 | 13 | 13 | 0.2308 | -0.3077 | 44 | 118 | 1 | +30 |
| 验证期 | G0 | 89 | 89 | 0.2022 | -0.3933 | 0 | 0 | 0 | +0 |
| 验证期 | G1 | 39 | 39 | 0.1538 | -0.5385 | 12 | 38 | 0 | +14 |
| 验证期 | G2 | 6 | 6 | 0.1667 | -0.5000 | 17 | 66 | 0 | +32 |

笔数为过滤后执行集；胜率/期望排除open。G1的T_age=535根，由前9个月训练期触发时在线年龄的2/3分位向上取整，只用特征、不用结果。G1仅实验，不进入生产。

全年G2净过滤收益+60R来自避免184笔亏损、错过62笔赢家；剩余19笔期望−0.3684R，不能宣称提高单笔胜率。验证期G2只剩6笔，期望−0.50R。资金组合为各组完整前向重放，全年G0/G1/G2回调买分别20/20/6笔，期望−0.55/−0.55/0R；不能把独立账+60R当成资金组合收益。

## 两票实际发生次数

| 币种 | episode数 | 首次两票次数 | 降档建议数 | 同根建立的降档建议 | 有线bar/趋势bar |
| --- | ---: | ---: | ---: | ---: | --- |
| BTC | 1 | 1 | 162 | 0 | 1855/1860 |
| ETH | 8 | 7 | 31 | 6 | 278/374 |
| SOL | 7 | 7 | 42 | 0 | 355/450 |
| BNB | 7 | 7 | 19 | 7 | 178/307 |
| AR | 7 | 7 | 15 | 7 | 158/216 |

五币30个episode中29次首次达到两票，共269笔回调买降档（包含23笔原已不过门）；真正新增拦截246笔。90天BTC/AR分别7/4笔降档。

## 隔离核验与逐条改动

基线在本次改动前捕获：`output/pa/weakening/baseline-before-v02.json`。`validation.json`逐项记录原测试/存档字节SHA-256，以及双币非决策上游字段规范化JSON SHA-256；规范化算法为json.dumps(sort_keys=True,ensure_ascii=False)后UTF-8 SHA-256。states/state_observations/states_reviewed/candidate_resolutions/notices/run_analysis（时长统计）全部相同；flags/changes/rejections/realtime/signal_rejections等其余非决策字段也相同。五币一年分别有isolation_*.json，上游逐字段相同、旧建议逐条旧字段相同（下列可归因两字段除外）。

原p保持0.45、原engine_version保持基础触发引擎v0.1，新增weakening_engine_version=v0.2及生产meta.signals_version=v0.2。旧条目type/index/pivot_at/available_at/entry_ref/stop/target_2r/state_snapshot/reason/evidence等逐条值不改；只对降档条目重算E和passed_gate。capital_decisions是派生资金账，只有signal_passed_gate随新门卫更新；持仓放行/拦截理由和结构基准维持原规则。

v0.1报告与backtest_{btc,ar}.json原结果文件字节SHA-256未变化。正式双币90天逐条重算如下；全年269条完整变更详见isolation_{btc,eth,sol,bnb,ar}.json，不以汇总替代逐条材料。

| 币种 | 索引 | available_at UTC | 原E→新E | 原门卫→新门卫 | filter_reason |
| --- | ---: | --- | --- | --- | --- |
| BTC | 298 | 2026-09-23T19:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深 |
| BTC | 303 | 2026-09-24T15:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越 |
| BTC | 311 | 2026-09-25T23:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| BTC | 313 | 2026-09-26T07:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| BTC | 319 | 2026-09-27T07:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| BTC | 322 | 2026-09-27T19:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| BTC | 472 | 2026-10-22T19:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深 |
| AR | 196 | 2026-09-07T19:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| AR | 201 | 2026-09-08T15:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；回调加深；趋势线穿越；LH |
| AR | 284 | 2026-09-22T11:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；趋势线穿越；回调加深 |
| AR | 287 | 2026-09-22T23:59:59.999000+00:00 | 0.35→-0.10 | True→False | 强阴线；趋势线穿越；回调加深 |

## 已知局限全文

- 同一回调可能同时产生穿线、加深、强阴线，证据非独立；同根多类不等于课程中的两次独立确认。
- 整段累计使长趋势更容易凑票，可能成为隐含年龄过滤。
- 两HL线可能过陡，对正常回调误报。
- 早期不足两个严格抬高HL时无趋势线覆盖。
- 新线出生已在线下、随后一直在线下可能漏报严格穿越。
- 降档不复原可能错过后续创新HH后的恢复机会。
- 已计票证据后来被替换仍保留，表示当时历史观察，不等于最终结构持续减弱。
- 0.30是策略设定，不能宣传为实证概率。
- 当前整年样本已用于诊断和选择方案，属于in-sample；9/3不是未触碰hold-out。
- 重叠建议和同一趋势内样本不独立，小样本改善不证明策略优势。

上述整年数据已参与诊断与方案选择；9/3为回溯时间外验证，严格hold-out依靠未来数据。阈值不根据本次结果调整。
