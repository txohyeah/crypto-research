# 分层 Zigzag 审核器 v3

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

本文件记录a201d79旗子审核底座；最新三时态和建议通道见 [扩展说明](render-temporal-delivery.md)。本页的离屏PNG仅对应旗子底座。

日期：2026-11-05。状态：代码与结构/交互测试完成，待韩立在真实浏览器目检。

## 样张与迁移

打开 `output/pa/flags_v03/review_v3_btc.html`。单文件约2.39MB，内嵌BTC/ETH/SOL/BNB/AR五币数据；切换不联网。BTC为6570根K、607旗、54豁免。原正式图、原临时审核图及原始重放JSON均不覆盖。

`src/crypto_research/pa/render.py` 新增并行入口 `render_v2()`；原 `render()` 的代码逐字不变，`run.py`继续提供原三行状态图。本审核器不接管状态、信号或统计。

函数接口：

```python
render_v2(bars, flags, meta=None, *, old_flags=None,
          evidence=None, narratives=None, datasets=None)
```

`bars/flags`沿用现有已收盘行情与升序旗子；meta包含symbol、market和可选parameters.window。datasets为同字段的额外币种列表。调用者可以提供旧旗子、独立叙事快照及已知rescue_candidates引用。输出仍是内联JSON＋原生Canvas，无CDN、无外部请求。

`render_v2`是正式并行API名称；样张v3用于区别被否决的临时v2图，不代表修改交易规则版本。

## 五项设计决策

1. **腿优先。** 连续旗子用2.8～3.6px折线相连；向上青绿、向下淡紫。普通端点远景收小、降低亮度；金色只强调豁免腿及端点。收盘辅助线与红绿蜡烛退到背景，避免蜡烛淹没结构。
2. **三层LOD。** 远景>800根仅画结构、微小端点和收盘细线；中景200～800根逐步出现标签、腿长与蜡烛；近景<200根显示完整蜡烛、标签以及“腿长·ATR”。文字共享碰撞避让，金旗优先；放不下的细节始终可悬停/点击查看。
3. **连续过渡。** 蜡烛alpha为 `1−smoothstep(200,800,视野根数)`；标签650～800根淡出，端点尺寸与线宽连续变化，近景信息200～320根淡入。价格轴中影线的贡献也按同一蜡烛alpha插值，避免800根边界突然跳轴。日期/价格轴没有改变旗子的价格或索引。
4. **密度与导航。** 底部按100根K堆叠普通旗数、金色豁免数，最后一桶显示实际剩余区间；描框表示当前视窗。点密度条可从全景进入540根窗口。保留鼠标中心缩放、拖拽、详情固定、全区/死锁区/最近90天按钮；支持方向键平移、加减缩放和Escape取消固定。
5. **叙事独立。** “死锁修复叙事”默认关闭。开启后出现三步说明和金色虚线；当前视图不包含案例时自动定位。40209→39803→42064采用idx494当时快照，HH493不再最终在位，绝不补回最终旗子数组。中远景将步骤说明分开放置，近景贴近锚点；旧版36旗可独立开启灰圈对照。非BTC且未提供叙事的币种禁用案例按钮，不编造案例。

## 证据与时间口径

普通旗子始终取最终在位序列。叙事数组是独立证据，按实际接纳快照绘制，不能当交易当时可见状态。悬停显示pivot与available_at；豁免显示规则、三项豁免、横盘区间、ATR_ref、实际救援时间和对应候选。

源旗子没有直接保存触发候选引用时，展示层按事件元数据中的冻结尾点、救援当轮窗口及原候选扫描顺序核对，只增加展示引用，不运行Engine、不改写旗子或账本；若信息缺失则显示未提供，不虚构身份。调用者可用evidence.rescue_candidates显式提供引用，非默认窗口须在meta.parameters.window提供真实窗口。

BTC idx494那轮首先遇到H40084.88@482，补入L481后该候选因时间约束未接纳；H42064.49@493随后正常接上。它们角色不同。详情中的候选为H482，叙事第三步为H493。HH493后续规则15替换链仍保留在原数据中。

旧36旗从原临时图导出为 `output/pa/flags_v03/review_v3_old_btc.json`，保存原图SHA-256并核对旗数及最后H40209.34@479。正式生成器优先读该归档；临时图移走后仍可复现旧旗对照。

## 验证

- **218/218：** 原198项全绿且测试文件未改；新增20项为原渲染器前缀哈希、payload不可变/安全转义、通用/空输入、无外部依赖、DOM引用，以及15项原始内联JS交互检查。
- 覆盖远中近LOD、200/800边界alpha及价格轴连续性、可见范围裁剪、鼠标锚点、拖拽/缩放边界、快捷按钮、密度跳转与计数、救援详情、独立历史叙事、五币切换、RAF合帧、窄屏几何和键盘。
- `flags/retro/state/signals/config/data/backtest`七模块相对提交7267f03逐字不变；原测试文件SHA-256不变；源JSON/对照输入哈希不变。
- 五币payload的行情和旗子与源JSON逐条精确一致，旗子仅增加展示用rescue_candidate字段；HTML通过Node语法检查。窗口120根时仅绘制可见120根蜡烛；全景6570根时蜡烛数为0，结构腿为606条。
- 校验记录：`output/pa/flags_v03/review_v3_validation.json`。Canvas替身耗时只用于检查JS绘制准备，不是浏览器FPS或GPU性能数据。

## 视觉验收边界

本环境Chromium因沙箱setsockopt权限限制无法启动，禁用crashpad后仍失败；未完成浏览器截图、字体布局或实际帧率验收。不能把结构/交互替身测试当浏览器视觉验收。

`review_v3_canvas_{far,mid,near}.png`由真实JS绘制命令离屏栅格化，用于检查腿、点、标签位置。它们不是浏览器截图：字体（尤其中文）、虚线、透明度和抗锯齿可能与浏览器不同，不用于验收中文显示或实际帧率。

韩立目检建议：

1. 全区不出现蜡烛碎线，青绿/淡紫结构连续，金旗可识别；检查密度计数与视窗框。
2. 滚轮跨800与200根，没有蜡烛、价格轴突然跳变；中景标签避让，近景腿长与ATR可读。
3. 开启叙事后进入死锁区，检查三步标注及“虚线非最终在位”说明；点L481看idx494救援与H482候选。
4. 关闭叙事确认HH493不会留在最终旗子序列；切五币，检查无数据的叙事/旧对照控件正确禁用。
5. 拖拽、鼠标中心缩放、密度点击定位以及窄屏布局；用实际浏览器性能面板确认真实交互流畅度。

## 文件与复现

- `src/crypto_research/pa/render.py`：原入口不动，新增分层审核API与模板。
- `render_review.py`：只读既有JSON、生成五币自包含样张。
- `tests/test_render.py`、`tests/review_canvas_harness.js`：结构测试及原始JS交互执行器。
- `src/crypto_research/pa/experiments/validate_review_v3.py`：隔离与payload校验；`review_canvas_preview.py`：可选离屏布局预览，Pillow只用于开发检查，HTML运行不依赖它。
- `output/pa/flags_v03/review_v3_btc.html`：正式样张；同目录sources/validation/regression JSON与旧36旗归档提供复核依据。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.render_review
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.render_review --symbol ARUSDT --single
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m pytest tests/pa/test_render.py
node tests/pa/review_canvas_harness.js output/pa/flags_v03/review_v3_btc.html
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.validate_review_v3
```

可选重建离屏预览：

```bash
node tests/pa/review_canvas_harness.js output/pa/flags_v03/review_v3_btc.html --capture > output/pa/flags_v03/review_v3_interactions.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.experiments.review_canvas_preview
```
