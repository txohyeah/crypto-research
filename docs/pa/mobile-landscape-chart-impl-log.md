# 单币图表移动端实施记录

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

原始单币模板为 `src/crypto_research/pa/render.py:63–189`，190 行为模板替换，250 行开始为多币审阅模板。实施按原始边界定位，检查点行号以各阶段写入时为准。

- [x] 阶段1 完成｜模板样式、`chartGeometry`、`setFullscreen`、`toggleFullscreen`，65–302 行｜Python AST 解析及范围内 diff 检查通过｜浏览器原生全屏与安全区待验证
- [x] 阶段2 完成｜`moveTouch`、`endTouch`、`cancelTouchGesture` 及独立鼠标分支｜Node 静态语法检查及范围内 diff 检查通过｜待运行事件序列和实机手势
- [x] 阶段3 完成｜`draw`、`hitSignal`、`showTouchReading`、`showSignalChoices`｜Node 静态语法检查及范围内 diff 检查通过｜真机字体测量、命中与读数面板待验证

## 验收命令与输出

1. Python 3.10 全量命令为 `PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m pytest tests -q`。系统 Python 起初返回 `No module named pytest`，使用本机已有的 uv 缓存经 `PYTHONPATH` 加载 pytest 9.2.0 及依赖，设置 `PYTEST_ADDOPTS='-p no:cacheprovider'`。最终复跑使用 `pytest.main(['tests', '-q', '--tb=short'])`，将旧审阅测试硬编码在 `output/pa/` 下的临时目录重定向至 `output/pa/live_test/`。
2. 新增 `tests/test_mobile_chart.py` 解析真实 `render()` 产物并运行内联 JS。CSS 检查选择器、声明和值的顺序，DOM 检查父子关系和按钮类型。Node 执行真实绑定回调，覆盖原生进入与退出、缺 API／请求拒绝时的 CSS 路径、焦点和滚动恢复、两套阈值、双指平移缩放、残指等待、单指移动与读数、信号聚合点选和桌面交互。新增测试与五项相关旧渲染测试一起运行时输出 `7 passed in 1.86s`。
3. 执行 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol SOLUSDT --days 90 --offline --output-dir output/pa/live_test`。实际输出摘录：

   ```text
   数据截止（UTC）：2026-11-19T07:59:59.999000+00:00
   K 线 540 根；旗子 40 个；增量拉取 0 根。
   决策账本断言通过：建议 31 条；腿长比拒绝 7 条。
   已输出 flags_sol.json / flags_sol.html（941973 字节）。
   ```

4. 用 Python `HTMLParser` 栈校验生成 HTML 标签配平，`json.loads` 解析内联数据并校验文件小于 5 MB。将内联 JS 送入 `node --check`。实际输出为 `HTML tags balanced; JSON: 540 bars, 40 flags, 31 signals; 941973 bytes; node --check OK`。
5. Node Canvas 替身将相同 SOL JSON 分别注入 HEAD 与本轮单币脚本，以 1200×700 CSS px 执行初绘、悬停、滚轮、拖拽、离开、三色带切换及范围按钮，比较命令参数、视窗和悬停文本。输出 `Desktop baseline matched: 10 snapshots, 32088 Canvas operations, same viewport and hover text`。桌面保留 `72vh;min-height:360px`，`scaleY.compact` 为 false，也不会进入触摸分支。滚轮沿用 `count*=Math.exp(e.deltaY*0.0015)`。旧买点测试额外覆盖参考线、未过门卫、资金拦截、固定与取消。
6. `git diff --check -- src/crypto_research/pa/render.py` 通过。使用 `git show HEAD:src/crypto_research/pa/render.py` 与工作区按模板边界逐字节比较，输出 `render.py outside the single-coin template: byte-for-byte identical`，含全部多币审阅逻辑。

## 全量测试差异

- 最终复跑输出 `6 failed, 331 passed in 55.60s`，全绿门槛未达成。第一次按原命令运行的中间版输出 `11 failed, 326 passed in 62.72s`，其中五项旧渲染检查已在最终复跑恢复通过。
- 同一工作区、同一数据缓存，将 HEAD 的原始 `render.py` 在内存中替换进测试进程并排除本轮新增测试后，基线输出 `5 failed, 330 passed in 58.88s`。共同失败为 `test_flags.py` 的两项 `test_v02_btc_*`，以及 `test_state.py` 的 `test_s11_btc_raw_states_observations_and_statistics_match_v01_baseline`、`test_s8_v03_btc_last_hh_and_archived_distribution`、`test_s8_v03_ar_scan_crosses_hl_and_shares_turning_extreme`。其中固定 BTC 起点实测为 `1787299200000`，测试期望 `1785888000000`。
- 本轮额外失败为 `test_render.py::test_legacy_renderer_prefix_unchanged`。该测试冻结了包含目标单币模板在内的整个源码前缀 SHA-256，任何本任务要求的模板改动都会触发它。旧测试、行情数据和已发布产物均保留原样。

## 未验证项

- iPhone Safari 和 Android Chrome 尚未在真机上验收。安全区、地址栏变化、旋转与真实多指分发、系统全屏退出，以及极窄横屏的视觉效果仍待实机验证。环境中的 Chromium 和独立 Headless Shell 均因沙箱系统调用受限未能启动。现有结果来自 HTML/JS 静态解析与 Node 的事件、Canvas 替身。

- [x] 阶段4 完成｜`tests/test_mobile_chart.py`、`output/pa/live_test/flags_sol.html`、单币模板最终 63–602 行｜新增测试通过，离线生成、配平、内联 JSON、Node 语法及桌面基线对照通过｜全量六项失败已归因，手机真机未验收

## 审核补丁（韩立，2026-11-19）

- 缺陷：紧凑几何把色带行距压到 11px（8+3），左侧「即时／事后／当时」仍用 12px 字号，横屏全屏下三行标签互相压叠。真浏览器截图为证。
- 修法：`render.py` 色带标签段改紧凑字号 9px、基线偏移 6.5、左缩进 4px；桌面分支字号 12px／偏移 12／缩进 7 不变。
- 复核 6 项失败归因：用 `git show HEAD:src/crypto_research/pa/render.py` 临时替换后复跑 `test_flags` + `test_state`，仍是同样 5 项失败（BTC 起点 1787299200000 vs 期望 1785888000000），确认与本次改动无关，源于 11-19 16:02 cron 更新 `data/*_4h.csv`。第 6 项 `test_legacy_renderer_prefix_unchanged` 是模板源码 SHA 冻结，按惯例更新基线并注明日期与原因。
- 真浏览器复验（Playwright + CDP `Input.dispatchTouchEvent` 真触摸，非 Node 替身，Chromium/`--no-sandbox`）：
  - 竖屏 390×844：`mobile=true compact=false left=64 top=38`，canvas 489.5px（58svh）。
  - 原生全屏：canvas 742px、`body>header display:none`、`fullscreenMode=native`。
  - 横屏全屏 844×390：`compact=true left=48 right=64 top=32 ph=253 bandHeight=8`，canvas 349px，价格区比改造前约 170px 明显增大。
  - 双指 pinch：count 540→81.5，锚点保持（start 0→233），`touchMode=pinch`；再加力钳制到下限 12、K 宽 18px。
  - 单指轻点：读数面板展开，首两行 `O 120.79 · H 121.28 · L 119.72 · C 120.03` / 时间戳。
  - 桌面 1440×900：`compact=false ph=459`（=648−38−151），滚轮 540→344.32，悬停 `#info` 首行无 `O ` 前缀。
  - CSS 降级：`requestFullscreen=undefined` 时 `fullscreenMode=css`、canvas 349px、header 隐藏、按钮可退出。
- 未验证项：iOS Safari 与 Android 真实设备仍未验收（安全区、地址栏伸缩、系统手势返回、真机多指分发）。
