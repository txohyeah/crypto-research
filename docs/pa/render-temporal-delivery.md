# LOD审核器：三时态与建议通道扩展

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

日期：2026-11-05。仅修改渲染、组装和测试；未修改旗子、状态、信号、回测逻辑。

## 样张

- `output/pa/flags_v03/review_v3_btc.html`：五币三年真实状态，三条色带默认开启；opportunities与capital_decisions为空，不接真实建议。
- `output/pa/flags_v03/review_v3_btc_fixture.html`：BTC单币状态＋明确标识的合成建议，顶部显示“合成建议展示·非真实信号/回测”。建议通道默认关闭；点“死锁区”后开启建议通道可看5个样例。

五币含逐根时态后主样张约14.5MB；单币fixture约3.13MB。均为自包含HTML，无网络请求。每次只绘制当前币种、当前视野；切币时建立索引，缩放时复用。样张变大来自真实逐根时态字段，不代表添加真实回测结果。

## 三时态视觉映射

| 层/数据 | 视觉元素 | 远景 >800根 | 中景 200～800根 | 近景 <200根 | 详情时间口径 |
| --- | --- | --- | --- | --- | --- |
| 即时：realtime | 价格图顶部“即时”带；多绿、空红、中性灰、na透明；衰竭叠线，不改变方向色 | 2px细带 | 连续增高 | 10px | 当根direction、q、强弱收盘、quality、available_at；不重算读数 |
| 当时结构：state_observations；states作审计/缺省来源 | 价格图下方第二行“当时”带 | 2px | 连续增高 | 10px | 连续当时读数的编号、起止、confirmed、实际生效时间 |
| 事后结构：states_reviewed | 价格图下方第一行“事后”带 | 2px | 连续增高 | 10px | 原段起止、规则/编号、confirmed与resolved分开；原available_at不覆盖 |
| 候选结局：candidate_resolutions | 事后带样式＋近景详情中的“账本#”入口 | 不铺账本文字 | 不铺账本文字 | 查看结局、规则、resolved_at及候选引用 | resolved_at与原available_at分离 |
| 旗子available_at | 既有旗子详情与救援叙事 | 按原LOD | 按原LOD | 完整详情 | pivot位置与救援/接纳时间分开 |
| 提醒：notices | 近景图顶部“!”；详情保留消息和时间 | 不画 | 临近近景渐入 | 显示 | 保留原index/pivot位置，另显示available_at |

色带高度为 `2+8×(1−smoothstep(200,800,count))`，高度、绘图留白与旧蜡烛alpha同步连续变化，不回退蜡烛渐变。

当时带优先用state_observations，绝不用事后状态回填。observations缺失但states存在时，仅按states.available_at映射到当时已收盘K；不按states.start_index提前生效，并在详情注明来源。显示连续段是展示聚合，不改原逐根对象或统计。若只提供部分数据，缺失的带不画；所有字段为空时回到“仅旗子与腿”。

## 四结局与附加归档

- S4确认：实色区间，confirmed=true、resolved=true。
- 趋势接管：归档区间实色＋斜线，confirmed仍按原值、resolved=true；不冒充S4确认。
- S6接管：归档区间实色＋点纹，保留原confirmed。
- 活候选：浅色＋虚线边，resolved=false。
- 既有“趋势止点收缩归档”仍独立显示该结局，不能伪称上述S4/S6确认。

结局样式只读账本引用。没有账本时仍显示输入的confirmed/resolved，不推测结局。近景详情可查看当前段关联记录及原候选范围覆盖当前K的记录；未覆盖部分或消失部分仍可按原候选引用追溯，不改写历史。

## 建议通道与fixture

`render_v2()`新增可空关键字字段：states、states_reviewed、state_observations、realtime、candidate_resolutions、notices、opportunities、capital_decisions。datasets内也用相同字段。每个列表及其完整嵌套记录均deepcopy；allow_nan=False保持不变。原render()代码逐字保持不变。

- 默认关闭。近景显示，200～320根渐入，远景隐藏；可独立勾选“远景也显示建议”。没有建议时控件禁用，空详情区不占通道。
- 多头过门：绿实心▲；门卫未过：绿空心▲；资金拦截：灰箭头＋叉；离场/减仓：红▼。
- 资金账用原主键(available_at,type,index)关联；不修改原建议的passed_gate、reason或状态。
- 悬停同一K可看全部建议的type、p/effective_p、E、passed_gate、available_at、原原因与资金拦截原因。
- fixture包含3条passed_gate=true（其中1条资金拦截）、1条门卫拒绝、1条离场；不是5笔实际交易。使用真实K的位置作绘图参照，p/E仅是合成字段，没有判断真实触发条件或运行回测。

正式组装器始终清空真实opportunities/capital_decisions；--fixture只注入tests/review_fixtures.py合成记录。未来真实结果可由调用方显式传入同接口，本轮未接入。

为减小样张，CLI仅对realtime投影展示字段（index、available_at、close、direction、always_in、quality、close_location、close_strength、event、reason），不携带未展示的references/pending_flags。API接受并深拷贝完整realtime；其余状态/账本/提醒记录不删字段。原JSON不修改。

## 验证与限制

- 231项通过：旧218项零断言改动＋新增13项。新测试涵盖3带LOD、q/衰竭读数、四结局/提醒、observations优先、仅states的available_at降级、建议显隐/远景显隐、门卫/资金/卖出路径、空数据、NaN拒绝及完整嵌套深拷贝。
- 原测试文件、七个逻辑模块SHA-256不变；所有输入文件哈希不变。五币states/reviewed/observations/账本/notices与源JSON逐条相等，realtime投影值逐条相等；正式样张两种建议账均为空。
- 原LOD裁剪、鼠标锚点、平移、密度导航、五币切换及RAF合帧测试继续通过。未重跑真实信号或回测来造案例。
- 自动化执行真实内联JS，使用Canvas/DOM替身检查控制流与几何。它不能代替浏览器像素与GPU/FPS验收；浏览器目检仍由韩立完成。旧离屏PNG是前版仅旗子底座，不用于本次时态验收。

校验记录：`output/pa/flags_v03/review_v3_validation.json`；新增用例记录：`review_temporal_cases.json`；原回归记录：`review_temporal_regression.json`。

## 复现

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.render_review
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.render_review --fixture --single
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m pytest tests/pa/test_render_temporal.py
node tests/pa/review_temporal_harness.js output/pa/flags_v03/review_v3_btc_fixture.html
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.validate_review_v3
```

韩立目检：检查远景三条细带、近景高度；悬停核对q和confirmed/resolved；查候选四结局及S7提醒；fixture开关前后比较5个标记，检查灰叉原因与门卫原因独立；切币或空数据时没有遗留标记。

### 布局修订：价格轴避让与视口内详情

- 价格轴首尾刻度文字限制在价格绘图区内；双带标签最小行距14px，远景2px色带不再造成文字叠压。
- 页面采用视口高度的纵向弹性布局，canvas填充剩余空间；详情区预留190–300px并独立滚动，密度条固定60px。极矮视口保留页面滚动，不隐藏溢出内容。叙事展开后图表随剩余空间调整。
- 标准样张与合成建议样张同步重生成；不改数据组装、逻辑层及旧render()。
- 原231项测试全通过，新增2项布局测试，共233项。新增检查覆盖1920×1080、2560×1440对应画布尺寸的全区/死锁区/近景，核验价格刻度与色带标签间距及OHLC/接纳证据文本；同时检查弹性高度与内部滚动CSS契约。
- Canvas/DOM替身不执行浏览器CSS排版。本环境Chromium启动未成功，以上尺寸检查不等同浏览器截图验收；真实视口的像素目检仍需复核。
