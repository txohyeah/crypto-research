# 渲染增强与首份回测交付 v0.1

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

## 文件清单

- 修改：`src/crypto_research/pa/render.py`（悬停/点击选中、三条水平线、详情卡、卖出K高亮）。
- 新增：`src/crypto_research/pa/backtest.py`、`tests/test_backtest.py`、`docs/pa/backtest-report-v0.1.md`、本交付说明。
- 生成：`output/pa/backtest_btc.json`、`output/pa/backtest_ar.json`、`output/pa/backtest-validation-v0.1.json`。
- 更新：双币 `output/pa/flags_{btc,ar}.{html,json}`；原账本字段不变。

## 测试与运行

135/135通过：旧122项三个测试文件SHA-256完全未变，新增13项。其中12项覆盖回测边界与手工账、1项执行真实Canvas内联脚本，检查过门/未过门、悬停消失、点击固定/再点取消、缩放轴坐标、拖拽、卖出高亮与不画止损目标线、输入不可变。另对已生成双币HTML执行脚本核对。未做真实浏览器目检。

```sh
PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol BTCUSDT --days 90
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol ARUSDT --days 90 --offline
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.backtest
```

双币均退出码0、断言通过；使用与基线完全相同的固定缓存行情。回测模块单独读取现有冻结建议及对应OHLC，不导入或运行状态/旗子计算，不改写输入JSON或HTML。另用独立浮点逐笔扫描与模块Decimal结果核对，BTC13笔、AR18笔结果完全一致。

## 核心数字

**BTC过门仅8条、AR仅5条，样本不足且建议可重叠。结果仅方向性参考，不确认先验概率差异。**

| 币种 | 门卫 | 笔数 | 胜/负 | 胜率 | 实绩盈亏比 | 期望R/已平仓笔 | ambiguous/open |
| --- | --- | ---: | --- | ---: | ---: | ---: | --- |
| BTC | true | 8 | 1/7 | 12.50% | 2.00 | -0.6250 | 0/0 |
| BTC | false | 5 | 1/4 | 20.00% | 2.00 | -0.4000 | 0/0 |
| AR | true | 5 | 0/5 | 0.00% | — | -1.0000 | 0/0 |
| AR | false | 13 | 6/7 | 46.15% | 2.00 | 0.3846 | 0/0 |

按类型详细分组、平均盈利/亏损R及卖出触发次数见 `docs/pa/backtest-report-v0.1.md`。平均亏损用绝对值；胜率和期望只用已平仓样本。实绩盈亏比缺赢或缺亏样本时为—。

## 隔离核验

改动前保存原双币JSON中所有非meta字段的SHA-256；重渲染后按 `sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())` 重算。每币14项、共28项全部一致，包括opportunities、states、state_observations、states_reviewed、candidate_resolutions、signal_rejections、notices、完整run_analysis、realtime及上游旗子账本。基线与当前哈希保存在 `output/pa/backtest-validation-v0.1.json`；旧三份测试文件另做原文件SHA-256核验。回测逐笔文件另存输入opportunities及bars的SHA-256。

## 交互与产物

悬停仅预览，移开取消；点击固定，缩放平移保持选中，再点同一标记取消。买点线使用冻结entry_ref/stop/target_2r，价格轴包含参考价；卖出仅高亮触发K和详情。详情卡位于画布下方，不改变命中坐标或底部三行布局。

| 币种 | HTML字节 | 数据截止UTC |
| --- | ---: | --- |
| BTC | 937439 | 2026-11-02T23:59:59.999000+00:00 |
| AR | 926438 | 2026-11-03T23:59:59.999000+00:00 |
