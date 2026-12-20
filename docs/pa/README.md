# PA 价格行为研究

PA 使用 BTC、ETH、SOL、BNB、AR 的 USDT 现货 4 小时已收盘行情。旗子、状态、信号、资金与回测计算由 `tech_indicators.pa_crypto` 提供。[应用目录](../../src/crypto_research/pa/)负责取数、串联计算、渲染与命令行，[experiments](../../src/crypto_research/pa/experiments/) 包含重放、对照实验与报告工具。

在仓库根目录使用已安装上述指标包的 Python 3.12 虚拟环境。各命令共用以下环境。

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
```

[路径定义](../../src/crypto_research/pa/paths.py)以仓库根为准。`data/pa/<SYMBOL>_4h.csv` 使用表头 `open_time,open,high,low,close,close_time`，时间为 UTC 毫秒。测试夹具不能直接代替缓存。`docs/pa/` 保存规范与历史记录，运行产物写到 `output/pa/`，下文的结果路径均相对该目录。缓存和产物不纳入版本控制。重复运行会覆盖同名结果，比较实验前应保留独立快照。

## 在线扫描

以下命令会联网，即使设置了 `PA_OFFLINE`。默认不推送。

```bash
venv/bin/python -m crypto_research.pa.live_scan --days 90 --lookback 2
```

`HITS` 是末根及前两根出现新建议的币种数，包含观察和未放行建议。`STRUCTURE_HITS` 是末根新确认微观旗子或宏观正式 C20-2 结构点（XH/XL）的币种数，文本中以「结构提醒（新确认 XH/XL，值得人工判断）」标出，试算与问号不触发；下游可按两类命中为对应币补 HTML 图。查看 `SAVED_JSON` 指向的 `live_scan/latest.json`，核对生成时间、各币错误和成功币数。零命中时也要检查取数是否成功。显式 `--push` 会发送一次飞书消息，包括零命中情形，发送失败可能仍返回零退出码，应检查 `PUSH`。迁移未切换定时任务。

<a id="rebuild"></a>

## 重建顺序

### 90 天单币图与双币回测

```bash
venv/bin/python -m crypto_research.pa.run --symbol BTCUSDT --days 90 --offline
venv/bin/python -m crypto_research.pa.run --symbol ARUSDT --days 90 --offline
venv/bin/python -m crypto_research.pa.backtest
```

`run` 可用 `PA_OFFLINE=1` 强制离线，否则默认联网。离线缺缓存会报错。`backtest` 读取默认目录下同批次的 `flags_btc` 和 `flags_ar` 各自的 JSON 与 HTML。若单独指定 `--output-dir`，需注意回测仍读默认路径。产出 `backtest_signals_v02_<coin>.json`、`backtest_capital_signals_v02_<coin>.json` 和 `weakening/current-90-report.md`。

### 年度诊断与弱化实验

```bash
venv/bin/python -m crypto_research.pa.diagnosis --days 365 --offline
venv/bin/python -m crypto_research.pa.experiments.weakening_experiment
```

诊断默认离线，读取行情缓存及 `diagnosis/data/`，只有 `--online` 允许补数。可用 `--now-ms` 指定窗口结束边界。先检查 `diagnosis/coverage_<coin>.json`，年度诊断可使用最长连续片段。弱化要求五币 `diagnosis/flags_<coin>.json` 的 G0 同窗且各有 2190 根，按前 9 个月、后 3 个月切分。结果见 `weakening/` 和 `reports/backtest-report-v0.2.md`。

### 三年重放与审阅

```bash
venv/bin/python -m crypto_research.pa.diagnosis --days 1095 --offline --progress
venv/bin/python -m crypto_research.pa.render_review --symbol BTCUSDT --single
```

固定窗口为 UTC 毫秒 1699185600000 至 1793793599999（含），五币各需连续 6570 根。审阅读取 `diagnosis3y/flags_btc.json` 的顶层 `bars`，单币图 JSON 结构不同。去掉 `--single` 可加载其他可用币，`--fixture` 仅展示合成建议。输出在 `flags_v03/review_v3_btc.html`，合成版另带 `_fixture` 后缀。

### 规则对照、资金与实验

以下均为 `crypto_research.pa.experiments` 下的模块。按需选择分支，用 `venv/bin/python -m crypto_research.pa.experiments.<模块名> --help` 查看参数。报告还依赖各阶段的证据文件。

1. `replay_flags_v03 --workers 2` 在完整三年行情上对照两版规则，会重写 `diagnosis3y/` 结果。`--compare90` 另需冻结的 `flags_v03/baseline_v02.json`。证据齐备后用 `report_flags_v03` 生成规则报告。
2. `recalculate_capital_v03` 读取三年旗子和回测，写入 `diagnosis3y_capital_v03/`。以此为冻结输入，`run_scaleout_v01` 生成 `scaleout_v0.1/scaleout_report.md` 及五币账本。回归需要本地可编辑安装的指标仓库和两库测试。
3. TI 分支先核验 `pre_registration.json` 与 `baseline_sha256.json`，分两次执行 `run_experiment_ti_v01 --phase v0` 和 `--phase variants`，再运行 `report_experiment_ti_v01`。`experiment_ti_v01/` 下生成 `full_report.md`、`yearly.md` 与 `summary.json`。
4. V5 依赖 TI 结果及对应基线。先以 `run_experiment_v5_v01 --default-only` 校验默认值，再运行完整模块和 `report_experiment_v5_v01`，详表位于 `experiment_v5_v01/`。
5. V6 使用 TI 与 V5 的 V2 结果。依次运行 `run_experiment_v6 --phase cost`、`statistics_experiment_v6` 的 `--phase bootstrap` 和 `--phase permutation`、`neighborhood_experiment_v6`、`report_experiment_v6`。成本敏感性、逐年表与哈希表位于 `experiment_v6_check/`。

## 历史输入与验证边界

- C2a 交付仅在临时位置核对了五币三年 CSV。迁移时正式缓存仅有 540–803 根，缺完整年度 G0 和弱化账本。未重建全量实验或重验历史 `T_age=535`。
- C2b 交付覆盖入口冒烟和部分样本。旧资金对照 `history/37f5979/backtest_<coin>.json`、旧摘要 `history/3e9e8c4/flags_v03_summary_<coin>.json`、90 天冻结基线、历史预注册、各阶段哈希及原测试日志未随代码迁入。缺证据时不能用本轮输出补作旧基线。V6 首次运行产生本轮注册，已有注册须通过源码核验。历史报告数字沿用原记录。
- Excel 导出需 openpyxl，浏览器验证需 Playwright 和浏览器，迁移环境未具备这些条件。Node 脚本和 Pillow 离屏预览无法证明真实页面交互、像素表现或飞书送达。

## 规范与历史索引

历史文档内的命令、测试路径和源码行号仅供追溯。指标源码路径以指标包所在目录为准，现行操作见上文。

- 规则与状态 · [旗子](flags-spec.md) · [状态](state-spec.md) · [信号](signals-spec.md) · [资金](capital-spec.md) · [分期](scaleout-spec.md)
- 信号与资金 · [信号交付](signals-delivery-v0.1.md) · [资金 v0.1](capital-spec-v0.1.md) · [资金交付](capital-delivery-v0.1.md) · [资金语境](capital-context-delivery-v0.3.md) · [卖出横幅](sell-signal-banner-v0.3.md)
- 回测与弱化 · [交付](backtest-delivery-v0.1.md) · [v0.1](backtest-report-v0.1.md) · [v0.2](backtest-report-v0.2.md) · [弱化](weakening-delivery-v0.2.md) · [经验概率](empirical-p-table-v2.md)
- 诊断与旗子 · [诊断 v0.1](diagnosis-report-v0.1.md) · [诊断 v0.2](diagnosis-report-v0.2.md) · [候选根因](flag-candidate-root-cause.md) · [旗子交付](flags-v03-delivery.md)
- 审阅与渲染 · [审阅 v3](render-review-v3.md) · [时序](render-temporal-delivery.md) · [横屏方案](mobile-landscape-chart-plan.md) · [实施记录](mobile-landscape-chart-impl-log.md)
- 实验 · [TI](experiment-ti-v01.md) · [V5](experiment-v5-v01.md) · [V6 成本与显著性](experiment-v6-cost-significance.md)
- 归档 · [资金回测](archive/backtest-report-capital-v0.2.md) · [旗子升级前诊断](archive/diagnosis-report-v0.2-before-flags-v03.md) · [信号 v0.1](archive/signals-spec-v0.1.md) · [分期验收](archive/scaleout-v01-acceptance.md)
