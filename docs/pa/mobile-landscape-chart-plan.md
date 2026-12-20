# 单币页移动端横屏 K 线改造方案

> 历史记录。数字、行号、提交与测试结果对应当时版本。原命令已失效，部分路径按迁移后位置标注，运行请见[现行入口与重建说明](README.md)。

## 结论摘要

- 沿用单文件离线 HTML、原生 JS 和 Canvas 2D，全部拟改动集中在 `src/crypto_research/pa/render.py` 的 `render()` 模板。
- Android Chrome 优先进入原生全屏。iPhone Safari 使用固定定位图表层，提示手动横屏，旋转后自动重排。
- 手机横屏压缩图例和色带占用，保留三条时间对齐色带。触摸双指共享横向缩放模型，单指可平移、轻点可读数及固定买点。
- 价格轴继续自动适配可见 K 线和符合条件的交易参考价，纵轴手动缩放列为可选增强。

## 现状诊断

- 单币模板实际是 [63–189 行](../../src/crypto_research/pa/render.py)（预核写的"结束于 200 行"有误：200 行已是 `return template.replace(...)` 收尾，`_review_dataset()` 在其后）。`LEFT=64,RIGHT=92` 实在 100 行，105 行是 `byTime`。头部从 76 行开始，81 行是三色带控件，82 行是画布。其余关键状态、几何及事件位置与 71、106、116、121、175–185 行的预核吻合。
- `height:72vh;min-height:360px` 配合固定 `top=38,bottom=151`，在 360–420 CSS px 的**画布**上只留 171–231 px 给价格区。实际设备视口还要扣浏览器栏和控件。长横幅、说明和图例在画布上方占据较多竖屏空间。
- `touch-action:none` 已接管画布的原生平移和缩放。当前只有 wheel 和单一 `drag`，第二指可覆盖第一指的起点。拖动判定为 4 CSS px，鼠标悬停通过 `hoverText()` 写入 `#info`。当前读数含时间、状态及信号细节，普通 K 的 OHLC 尚未列入。
- 按预核，`PYTHONPATH=src venv/bin/python -m crypto_research.pa.run --symbol SOLUSDT --days 90 --output-dir output/pa/live` 生成约 930 KB 的 `output/pa/live/flags_sol.html`，数据内嵌。本次仅做静态分析。

## 方案分节

### 第1节 · 横屏全屏进退

**必须做 · 中 · 中风险。** 在 [76–83 行](../../src/crypto_research/pa/render.py) 的 `</header>` 与 `<canvas id="chart">` 一带增加 `#chartShell`，包裹三色带按钮、画布、`#signalCard` 和 `#info`。图表工具栏置于画布上方，使用同一个常驻「全屏图表／退出全屏」按钮，显示在壳内最上方且不覆盖画布。在触屏布局同时于标题后加一个「全屏图表」快捷入口。全屏隐藏壳外 `header`（含横幅、说明、长图例、两范围按钮）和 `footer`。壳内保留色带开关与读数入口，读数面板默认收起并可滚动，覆盖区只在打开时占用画布局部。退出后恢复原页面显示与控件状态。

在 [185–188 行](../../src/crypto_research/pa/render.py) 控件绑定旁加入状态 `fullscreenMode = null | 'native' | 'css'`、`pending` 和进入前滚动、焦点快照。在按钮 click 的同步用户激活内，若 `document.fullscreenEnabled && shell.requestFullscreen`，直接调用 `shell.requestFullscreen()`。以 `fullscreenchange` 和 `document.fullscreenElement === shell` 确认原生进入，Promise 拒绝或同步异常时切 CSS 路径。进入请求期间避免重入。原生退出调用 `document.exitFullscreen()`，按钮、系统返回及 Escape 统一由 `fullscreenchange` 收尾。CSS 路径用 `position:fixed;inset:0;z-index`、页面状态类隐藏壳外 DOM，并锁定 body 滚动。退出按钮和 Escape 调同一收尾函数。解除隐藏与锁定后恢复入口焦点（`preventScroll:true`），下一帧 `scrollTo(savedX,savedY)`，旋转后允许浏览器按新文档高度限幅。两路径均保留 `start/count`、固定信号和色带状态，清理手势会话。

Android Chrome 支持普通元素原生全屏。iPhone Safari 的普通元素无法用 `Element.requestFullscreen()` 进入原生全屏，视频有专用全屏能力。CSS 路径铺满页面视区，浏览器栏可能仍可见。触屏竖屏全屏时显示「请将手机横过来」，通过触屏媒体查询配合 `(orientation: landscape)` 自动布局，旋回竖屏继续显示提示及退出按钮。横竖屏切换均保留当前模式。旋转由用户完成。[WebKit 全屏支持说明](https://webkit.org/blog/13966/webkit-features-in-safari-16-4/) · [WebKit iPhone 支持跟踪](https://bugs.webkit.org/show_bug.cgi?id=328773) · [Chrome 版本说明](https://storage.googleapis.com/support-kms-prod/K4IRCuY62dXzsKT4Zug8yWXlCRSj26RQYsP5)

- [x] 第1节 完成

### 第2节 · 画布高度和价格区

**必须做 · 中 · 中风险。** [65–75 行](../../src/crypto_research/pa/render.py) 从 `height:72vh;min-height:360px` 出发，普通桌面沿用原值。手机竖屏取 `height:clamp(300px,58svh,560px)`，横屏页面内取 `height:clamp(230px,72svh,420px)`，覆盖旧 `min-height`。先声明 `vh` 回退，支持时覆盖为 `svh`。原生全屏壳用 `height:100%` 和纵向 flex。CSS 全屏壳用 `100svh`（旧版回退 `100vh`）限制高度，画布为 `flex:1;min-height:0`，工具栏不收缩。添加 `viewport-fit=cover` 并在壳应用 `env(safe-area-inset-*)`，普通布局也为横屏凹口留边。采用稳定的小视区避免地址栏动效逐帧改画布尺寸，地址栏收起后 CSS 路径允许留下少量空余。[WebKit 视区单位说明](https://webkit.org/blog/12445/new-webkit-features-in-safari-15-4/)

在 [100、118–132、151、155–172 行](../../src/crypto_research/pa/render.py) 将 `top=38,bottom=151` 和 `bandY=height-73` 改为共享几何。手机横屏或低画布的触屏全屏启用紧凑布局，尺寸起点为 `left=48,right=64,top=32,bottom=64`。从价格区下沿顺排提醒槽 14px、三色带各 8px、间隔各 3px、时间轴 20px，按该几何设标签基线和十字线终点。三条色带保持同一时间轴，关闭某行保留行槽。色带纹理步幅可按新行高调整。320 px 实际画布可留约 224 px 价格区，画布仅 270 px 时仍约 174 px。绘图区太小时跳过运行几何相关绘制，待布局稳定再画。

在 [118–119、185 行](../../src/crypto_research/pa/render.py) 用 `ResizeObserver(canvas)` 和一个合并重绘的 `requestAnimationFrame` 调度替换直接 resize 重绘，旧浏览器回退到 resize。旋转媒体查询及全屏状态变化也走调度。画布 CSS 尺寸、DPR 换算得到的 backing store 整数尺寸变化时才重新赋值，重绘依然设置 transform 并清屏。所有手势坐标用 CSS px，几何变化时取消当前手势并让未抬起的指针耗尽后再接收新手势。

- [x] 第2节 完成

### 第3节 · 双指缩放、平移与点选

**必须做 · 大 · 高风险。** [106–112、175–184 行](../../src/crypto_research/pa/render.py) 在 `drag` 旁增加 `touchPointers = new Map()`（pointerId → clientX/Y）、`pinch`、触屏会话模式和 `touchSelection`。保留桌面 mouse/pen 分支的 4 CSS px 阈值、按下命中、松手切换固定及悬停逻辑。触摸进入独立分支，复用固定买点状态和绘制。Canvas 继续使用 `touch-action:none`，工具栏、面板与页面保留原生滚动。以 Pointer Events 为唯一手势输入。首版无需注册 Safari 专有 `gesturestart/gesturechange`。实机若出现画布触发 Safari 页面缩放，再对画布目标做局部、可取消事件的 `preventDefault()`（`passive:false`），并确认 Pointer Events 缩放仍工作。

1. 首指 down 保存起点、`start` 和命中标记，capture 该 id。移动超出 8 CSS px 进入拖动，按 `start0 - dx*count/pw` 平移；阈值也用最终 up 坐标复核。
2. 第二指 down 将本轮设置为触摸手势、取消点选资格并 capture 第二 id。保存初始中点、距离 `d0`、`count0` 和锚点。距离不足 8 CSS px 时等分开后再建立基线。第三指进入后转为等全部抬起的状态，避免更换配对带来的跳变。
3. 每次 move 更新 id 的坐标，用如下计算同时处理缩放及中点平移。使用同一份绘图区域几何计算 wheel、拖动、读数与命中。以连续 K 坐标作为锚，`x(i)` 中的 `+0.5` 已包含在边界坐标约定中。中点平移时锚点跟随中点，碰到数据边界时由 `clamp()` 限幅。

```js
fraction = clientX => clamp01((clientX - rect.left - left) / pw)
anchor = start0 + fraction(midX0) * count0
count = limitCount(count0 * d0 / Math.max(d, 8))
start = anchor - fraction(midX) * count
clamp()
```

4. [116、175 行](../../src/crypto_research/pa/render.py) 提取同一个 `limitCount`，范围为 `min(12,bars.length)..bars.length`；先截 count 再按锚点求 start，保持 wheel 的指数方向和缩放速率。空数据提前返回。12 根时跨度约 `pw/12`，K 实体继续以 1 CSS px 为下限；全量过密时允许重叠，放大后可逐根辨认。
5. 首次双指 up 后残指进入等待模式，到全部抬起才接受新手势。cancel 或意外 lostpointercapture 同样取消点选并等待剩余指针；正常 up 先从 Map 移除，随后产生的 lostpointercapture 忽略。单指轻点买点复用现有固定、再点取消规则；轻点普通 K 保留原有取消固定语义，同时停住十字线并打开读数（点击色带按同列取 K）。移动及多指会话清掉临时十字线和悬停信号，保留已固定买点。触摸 leave 不清除轻点读数，鼠标 leave 沿用当前行为。触摸更新合并到每帧一次。

在 [72、83、179–180 行](../../src/crypto_research/pa/render.py) 的 `hoverText(index)` 与 `#info` 接入触屏读数，保留现有时间、状态与信号内容，给触屏增加 OHLC，用现有 `number` 格式化。全屏面板可展开与关闭、独立滚动；若点中买点，同时提供现有 `signalDetails`。普通鼠标悬停继续写入原有 `#info`。

- [x] 第3节 完成

### 第4节 · 价格轴缩放

**必须做 · 小 · 低风险。** [123–129 行](../../src/crypto_research/pa/render.py) 保留可见 K 高低点、已选未被拦截多头信号的 entry/stop/target 和 14% padding。双指只改变时间轴，随可见区重算价格域。基础版优先保证用户始终能看到整个价格范围。

**可选增强 · 中 · 中风险。** 在同一段 `y=v=>top+(hi-v)/(hi-lo)*ph` 前增加触屏显式纵轴控件 `zy`（初值 1，建议范围 1–3）。从自动域取中心 `mid=(hi+lo)/2`，以 `(hi-lo)/(2*zy)` 为半跨度重算显示域。刻度、所有价格绘制和裁剪用新域。随时间窗口重新计算自动域中心，同时保留倍率；点「自动」重置为 1。实机验证极端波动会裁掉部分高低点及参考线，控件应显示倍率，桌面始终沿用自动域。

- [x] 第4节 完成

### 第5节 · 放大后的可读性

**必须做 · 中 · 中风险。** [128–145、148、152、155–158 行](../../src/crypto_research/pa/render.py) 下述调整仅应用触屏布局，桌面沿用现有绘制与命中规则。

- `bw=Math.max(1,Math.min(13,pw/count*0.65))` 保留最小 1px，手机放大后的上限试取 18px。844×390 的横屏视口若实际 `pw≈670`，12 根每格约 56 px，实体约 18 px。
- 用 `measureText` 和约 12px 留白替换固定 `ceil(count/7)` 的密度。依据 `pw` 推出可容标签数，再按全局索引取步长；标签在边界放不下或与上一项重叠时跳过。以 80–90px 间距衡量，670px 通常容约 7–8 个 UTC 月日时分标签。价格轴按价格区高度减刻度行数，极低价使用与现价标签一致的有效小数，先测宽再设右边距。
- `yp=8+slot*10` 在顶部 32px 中只用两排实体（例如 8、18），末排用于数字聚合。先按相邻像素列聚合过密信号；只将实际画出的标记注册到 `signalHits`。真实单标记仍直接切换固定。聚合点击打开信号列表，从列表选一条复用 `pinnedSignal`；触摸命中区扩到约 22 CSS px 半径，重叠取最近可见中心，在顶部条外继续普通 K 点选。高密度点选通过列表和放大两条路径完成。
- 当前普通与即时待确认旗子均直接 `fillText`。保留点和金环，给拟画字串测量边界，按优先级（当前触摸选中、其余按索引）尝试上下偏移及小幅左右避让。碰撞、出价格区或遮挡交易线标签时省略该文字，选择对应 K 后在读数面板展示该标识。交易线右侧价格和当前信号价签先登记占用区。

- [x] 第5节 完成

### 第6节 · 手势发现性

**必须做 · 小 · 低风险。** [77、81–82 行](../../src/crypto_research/pa/render.py) 当前提示为「滚轮缩放 · 拖拽平移 · 悬停查看数据」。在移动端壳内工具栏放常驻短提示「双指缩放 · 单指拖动 · 轻点读数」，支持换行，全屏继续可见。文字可以重复查看，无需遮图或保存首次访问状态，对离线文件同样适用。全屏转回竖屏时同时显示横屏提示。

- [x] 第6节 完成

### 第7节 · 改动映射

以下清单以当前模板行号定位，同一处若跨样式、DOM 和事件绑定，在一行内列齐。工作量按实现与人工复测合计。

## 改动清单表

| 落点（文件:行） | 现状 | 改法 | 理由 | 工作量 | 风险 |
| --- | --- | --- | --- | --- | --- |
| `src/crypto_research/pa/render.py:65–83,185–188` | `</header>` 后是三色带按钮及独立 canvas、读数和 footer | 必须。加 `#chartShell`、常驻进退按钮和移动标题快捷入口，原生全屏失败切 CSS，统一隐藏、焦点与滚动复原 | iPhone 与 Android 均有可达进退路径 | 中 | 中，全屏事件与拒绝竞态 |
| `src/crypto_research/pa/render.py:65–75,118–119,185` | `height:72vh;min-height:360px`，`resize → draw`，每画重设 backing store | 必须。触屏使用稳定 `svh` 与全屏 flex，增加安全区，按尺寸变化分配 backing store，观察 canvas 并合并调度 | 横屏可见、地址栏变化时稳定 | 中 | 中，安全区及容器高度 |
| `src/crypto_research/pa/render.py:100,121–132,151,155–172,175,180` | `LEFT=64,RIGHT=92`、`top=38,bottom=151`、`bandY=height-73` | 必须。共享 `left/pw/top/ph` 与紧凑行槽，输入、刻度、颜色带、十字线都从实际几何取值 | 留出价格空间并维持对齐 | 中 | 中，绘制和命中偏移 |
| `src/crypto_research/pa/render.py:71,106–112,116,175–184` | `drag` 单指槽位、`setPointerCapture`、wheel 指数缩放 | 必须。以 pointerId 追踪，二指中点与距离求视窗，统一限幅，取消事件和残指耗尽，保留桌面分支 | 缩放、平移和触点判定稳定 | 大 | 高，真实多指与 capture |
| `src/crypto_research/pa/render.py:72,83,108–112,179–180` | `hoverText(index)`、`#info`、`syncSignalCard()` | 必须。手机轻点显示 OHLC、状态、旗子及信号，壳内面板可展开、关闭和滚动 | 触屏可查看完整细节 | 中 | 中，面板占图及悬停隔离 |
| `src/crypto_research/pa/render.py:123–129` | 可见高低点和交易参考价加 padding 后得到 `y(v)` | 必须。保留自动适配，横向缩放后按新可见区重算 | 保证价格范围可见 | 小 | 低 |
| `src/crypto_research/pa/render.py:128–145,148,152,155–158` | 固定 `ceil(count/7)`、实体上限 13、`yp=8+slot*10`、旗字直接绘制 | 必须。移动端按字宽布刻度，放大时提高实体上限，过密信号聚合并可点选，旗字测量避让 | 小屏上可辨认、可点选 | 中 | 中，密集信号与标签碰撞 |
| `src/crypto_research/pa/render.py:77,81–82` | 头部只有桌面交互说明 | 必须。壳内常驻触屏短提示，全屏竖屏追加横屏提示 | 进入图表即可发现手势 | 小 | 低 |
| `src/crypto_research/pa/render.py:81–83,123–129,132–152` | `y(v)` 始终使用自动域 | 可选。加独立纵轴倍率与自动恢复，用收窄域同步刻度和裁剪 | 深入查看窄价格变化 | 中 | 中，可能裁掉高低点及参考价 |

- [x] 第7节 完成

### 第8节 · 验收覆盖

验收使用实施后生成的单币 HTML，以目标浏览器实际打开。先确认离线可从本地打开，另外验证原生全屏被宿主禁止时的回退；手机模拟器仅用于尺寸预检，双指、旋转、地址栏和系统退出以实机为准。

## 验收清单

### 手机（iPhone Safari、Android Chrome）

- [ ] 竖屏初始打开 SOL 单币页。头部显示横幅和快捷入口，画布旁能看到手势提示。画布外正常滚动，轻点普通 K 能看到该根时间、OHLC 与三状态，触摸标记可固定及取消。
- [ ] 从有明显滚动偏移的工具栏进入全屏，旋转到横屏。Android Chrome 验证有原生全屏权限时进入原生模式，并验证请求被拒绝时进入 CSS 模式。iPhone Safari 验证 CSS 铺屏，竖屏可见横屏提示，横转后自动紧凑布局。确认退出按钮、三个色带开关和读数入口可达，横幅、说明、长图例和页脚已隐藏。
- [ ] 在约 844×390 CSS px 及更矮横屏上观察布局。标签与安全区不重叠，三条色带与 K 对齐，提醒与时间轴可辨认。普通页面下通过滚动画布外内容触发地址栏变化，画布高度保持稳定；全屏进退和旋转后检查画布清晰度与触点对齐。
- [ ] 选一根靠中央的 K 作参照，保持中点不动双指张开到约 12 根。在离数据边界时，参照 K 的水平位置保持稳定；两指保持距离横移时 K 随中点移动。合拢能恢复更宽视窗，超过范围时锁在 12 根或全量，少于 12 根的文件上限与下限均为全量。
- [ ] 双指先抬一根，再移动剩余一根并抬起。当轮不误触、平移或取消已固定信号。重新单指拖到最早一根，并尝试拖过最早及最晚边界。旋转或系统取消手势后，完全抬手再触摸能恢复。检查密集信号通过列表可点选，旗子标签省略后仍能从对应 K 读出。
- [ ] 保持横屏退出全屏，核对退出前最后的 K 窗口、固定信号、色带设置及页面滚动位置（按新尺寸限幅）。转回竖屏并继续滚动、读数、进入和退出。Android 补测系统返回退出原生全屏，CSS 路径补测壳内退出按钮。

### 桌面零回归

- [ ] 原页面保持现有画布高度和边距，滚轮以鼠标为锚且方向、力度和上下限一致，拖动只平移时间窗，横向边界正确。
- [ ] 悬停更新 `#info` 和十字线，移出清除当前悬停；点击买点固定卡片与参考线，再点取消，点击空白仍可清除，拖拽结束不误点。
- [ ] 即时、事后、当时三按钮各自保留开关、文案和 `aria-pressed`，互不干扰；横幅原文与当前信号辅助标注保留。
- [ ] 「显示全部」恢复全量且从首根开始，「最近 120 根」右对齐最新一根，短数据使用全量。纵轴仍自动适配，正常缩放、调整窗口与进退全屏后读数及点选命中一致。

- [x] 第8节 完成

## 未决/需用户拍板项

- 首版按自动纵轴交付。若要把独立纵轴倍率纳入首版，需确认用户接受手动模式会裁去部分高低点与参考线。
- 紧凑布局的行高、触控半径和最小可用价格区先按文档初值实现，最终数值以两平台真机验收定稿。当前设计无需为其预先拍板。
