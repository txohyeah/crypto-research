# 卖出提示文案与持仓语境 v0.3 交付核验

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

日期为 2026-11-23。卖出提示的买入门卫不适用。触发收盘取信号 K 线收盘价，仅作参考。

## 文件与行为

- `src/crypto_research/pa/render.py` 更新卖出横幅、悬停和详情。无持仓或持仓段内同类重复的观察提示使用灰色横幅；观察原因优先取去重原因（持仓段内重复显示「同段同类重复」，不写「有多头持仓」）。同根先列买点、再列操作、最后列观察，各组保留原顺序，最多显示三条。旧记录语境缺省时以操作样式显示，详情显示「语境未标注」。
- `run.py` 与 `live_scan.py` 使用资金口径 B 的持仓段标注 D12 语境，并断言建议数量及原字段一致。离线 JSON 记录 `holding_segments` 和 `capital_context_version`。扫描 JSON 为近期建议补充 `context`、`context_reason`、`dedupe_reason` 和 `segment_type_count`。
- `tests/test_render.py` 与 `tests/test_live_scan_text.py` 新增六条验收用例。买点沿用已有文案，包括旧版悬停和详情中门卫失败时的实际字符串「未过买入门卫/离场提示」。

## 新旧文案对照

| 位置 | 原卖出文案 | v0.3 卖出文案 |
| --- | --- | --- |
| SOL 横幅 | 未过买入门卫 E=n/a；入场 70.32｜止损 n/a（n/a）｜2R目标 n/a | 观察·不操作（无多头持仓）｜平多/减仓 SOL · D7 LH反抽减仓提示 · 买入门卫不适用；触发收盘 70.32｜减仓提示不设止损/2R目标 |
| 悬停和详情 | 未过买入门卫/离场提示，列出 E、概率、止损及目标 | 卖出提示·买入门卫不适用；触发收盘=70.32｜语境 observation·无多头持仓（同段同类仅第 2 次起显示次数） |
| 推送 | 未过买入门卫（E=n/a）；入场 70.32｜止损 n/a（n/a）｜2R目标 n/a | 卖出提示·买入门卫不适用（观察·无多头持仓）；触发收盘 70.32｜减仓提示不设止损/2R目标 |
| 过期横幅 | 最近买点 | 最近提示（操作）或最近观察（观察） |

## 复现与结果

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS='-p no:cacheprovider' venv/bin/python -m pytest -q tests/test_render.py tests/test_signals.py tests/test_capital.py tests/test_capital_context.py tests/test_live_scan_text.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTEST_ADDOPTS='-p no:cacheprovider' venv/bin/python -m pytest -q tests
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --offline --days 90 --output-dir output/pa/live_test
for symbol in SOLUSDT BNBUSDT ETHUSDT ARUSDT; do
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --offline --days 90 --output-dir output/pa/live_test --symbol "$symbol"
done
```

定向基线为 `84 passed`，全量基线为 `5 failed, 332 passed`。改动后的原始结果如下。

```text
90 passed in 38.51s
```

```text
FAILED tests/test_flags.py::test_v02_btc_78230_space_rejection - assert 17876...
FAILED tests/test_flags.py::test_v02_btc_expected_sequence_and_replacement_chains
FAILED tests/test_state.py::test_s11_btc_raw_states_observations_and_statistics_match_v01_baseline
FAILED tests/test_state.py::test_s8_v03_btc_last_hh_and_archived_distribution
FAILED tests/test_state.py::test_s8_v03_ar_scan_crosses_hl_and_shares_turning_extreme
5 failed, 338 passed in 70.53s (0:01:10)
```

五个 `flags_*.json` 的 100 条卖出提示均为 `operation` 或 `observation`。SOL 第 537 根（`available_at=1795363199999`）在横幅中显示为无多头持仓观察，触发收盘 70.32，距最新收盘 2 根。该提示的北京时间为 2026-11-22 23:59，横幅「当前」行的北京时间为 2026-11-23 07:59。SOL 横幅未出现旧的 `E=n/a` 或 `止损 n/a`，内联脚本通过 `node --check`。使用相同离线缓存调用实时扫描函数，得到同一样本的两行推送文案。

## 未做事项

既有五项旗子和状态基线失败留在原范围。验收使用缓存数据，未调用在线行情或发送飞书消息。
