# 资金约束口径B交付 v0.1

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

## 文件清单

- 修改：`src/crypto_research/pa/backtest.py`、`tech_indicators/pa_crypto/config.py`、`src/crypto_research/pa/render.py`、`run.py`。
- 新增：`docs/pa/capital-spec-v0.1.md`、`docs/pa/backtest-report-v0.2.md`、本交付说明、`tests/test_capital.py`。
- 新增产物：`output/pa/backtest_capital_btc.json`、`output/pa/backtest_capital_ar.json`、`output/pa/capital-validation-v0.1.json`。
- 重渲染双币flags HTML/JSON，JSON只新增capital_decisions，原opportunities及全部旧字段保持不变；原始回测和v0.1报告保留。

## 测试与运行

150/150通过：旧135项四份测试文件SHA-256未变，新增15项覆盖同类拦、异类共存、1.0/0.99压线、新ATR、S12镜像、neutral/na、同根先出场后重入、基准更新、blocked完整记账、前缀因果一致、双口径隔离和真实Canvas脚本灰标记/放行三线交互。

```sh
PA_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol BTCUSDT --days 90
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol ARUSDT --days 90 --offline
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.backtest
```

双币固定缓存，与基线输入一致；均退出码0、原断言通过。新增资金计算每币独立，过门/未过门共同进入每类型一仓持仓账。

## 双口径核心数字

| 币种 | 口径 | 笔数 | 胜率 | 期望R/已平仓笔 | 盈亏比 | 累计R | 拦截数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BTC | 原始独立 | 13 | 15.38% | -0.5385 | 2.0000 | -7 | 0 |
| BTC | 资金口径B | 2 | 50.00% | 0.5000 | 2.0000 | +1 | 11 |
| AR | 原始独立 | 18 | 33.33% | 0.0000 | 2.0000 | +0 | 0 |
| AR | 资金口径B | 4 | 25.00% | -0.2500 | 2.0000 | -1 | 14 |

两币均无open和ambiguous；样本缩减至BTC2笔、AR4笔，不能据此验证策略优势。当前AR约束后每笔期望低于原始口径，如实保留。

## 案例及差异

- BTC趋势回调5笔亏损簇：原始−5R；完整资金账实际全部位移不足而拦截，为0笔/0R，不是预期1笔/−1R。此前09-20同类盈利仓平仓的stop≈79925.021仍为基准，不为案例重置账本。
- AR首个重叠2笔回调亏损：收缩为1笔/−1R；后续另2笔因位移不足全部被拦。
- 全部25条拦截原因、S12方向、新旧stop、位移与门槛及更多重叠亏损簇见 `docs/pa/backtest-report-v0.2.md`。

## 隔离核验

实现前保存双币全部原有非meta字段的SHA-256；实现后用 `sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())` 重算。每币14项、共28项全部一致，包含opportunities、states、state_observations、states_reviewed、candidate_resolutions、notices、完整run_analysis、realtime及旗子/信号账本。原始两份回测结果JSON的规范化SHA-256也一致；旧四份测试文件按原文件字节做SHA-256核验。全部基线与当前值见 `output/pa/capital-validation-v0.1.json`。

另用独立信号事件法（仅按已到时的原始出场释放持仓）对照逐K实现，BTC13条、AR18条资金决定状态及原因全部一致。新资金决定只依赖当时S12与ATR，未来追加K不改历史决定。

## 渲染与HTML大小

两币实际生成的HTML已执行Canvas脚本核验：capital_decisions与JSON一致；被拦灰▲、详情原因可查，原passed_gate仍保留；放行标记仍支持三线，资金账不受选中影响。未做真实浏览器目检。

| 币种 | HTML字节 | 截止UTC |
| --- | ---: | --- |
| BTC | 945666 | 2026-11-02T23:59:59.999000+00:00 |
| AR | 937641 | 2026-11-03T23:59:59.999000+00:00 |
