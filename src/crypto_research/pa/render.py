"""规则 12、14：单文件离线画布图，显示发生位置及确认记账。"""
import html
import json

from tech_indicators.pa_crypto import config as cfg


def render(bars, flags, meta, states=None, notices=None, states_reviewed=None,
           state_observations=None, candidate_resolutions=None, differences=None, realtime=None,
           opportunities=None, capital_decisions=None, macro_points=None, macro_fallback=None,
           macro_preview=None):
    """规则16、D9、S12、S11：金环豁免、三行及不可变建议展示，历史快照不回填。"""
    title = html.escape(meta["market_label"])
    payload = json.dumps({"bars": bars, "flags": flags, "meta": meta,
                          "macro_points": macro_points or [],
                          "macro_fallback": macro_fallback,
                          "macro_preview": macro_preview,
                          "states": states or [], "notices": notices or [],
                          "states_reviewed": states_reviewed if states_reviewed is not None else states or [],
                          "state_observations": state_observations or [],
                          "candidate_resolutions": candidate_resolutions or [],
                          "view_differences": differences or [],
                          "realtime": realtime or [],
                          "opportunities": opportunities or [],
                          "capital_decisions": capital_decisions or [],
                          "state_colors": cfg.STATE_COLORS},
                         ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    from datetime import datetime, timezone, timedelta
    latest = max(opportunities or [], key=lambda o: o["available_at"], default=None)
    same_bar = [o for o in (opportunities or []) if latest and o["index"] == latest["index"]]
    same_bar.sort(key=lambda o: (o.get("direction") != "多",
                                 o.get("direction") != "多" and o.get("context") == "observation"))
    def price(v):
        return "n/a" if v is None else f"{v:,.{6 if abs(v) < 0.01 else 4 if abs(v) < 1 else 2}f}"
    def banner_item(o):
        entry, stop = o.get("entry_ref"), o.get("stop")
        state = o.get("state_snapshot") or {}
        description = state.get("type", "na") if isinstance(state, dict) else state
        if isinstance(state, dict) and description == "旗子区间":
            description += "（确认）" if state.get("confirmed") else "（归档）" if state.get("resolved") is True else "（候选）"
        stamp = datetime.fromtimestamp(o["available_at"] / 1000, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
        coin = meta.get("symbol", "").removesuffix("USDT") or meta.get("market_label", "").split("/")[0].replace("USDT", "")
        esc = lambda v: html.escape(str(v))
        is_buy = o.get("direction") == "多"
        obs = not is_buy and o.get("context") == "observation"
        age = len(bars)-1-o["index"]
        rule_type = f'{esc(o.get("rule") or "")} {esc(o.get("type") or "")}'
        if not is_buy:
            # 观察态原因优先用去重原因：持仓段内同类重复时 context_reason 是"有多头持仓"。
            context_reason = esc(o.get("dedupe_reason") or o.get("context_reason") or "无多头持仓")
            gate = "卖出提示·买入门卫不适用"
            if age > 6:
                label = "最近观察" if obs else "最近提示"
                detail = f"观察·不操作·{context_reason}" if obs else gate
                return (f'<div class="bannerStale">{label}：平多/减仓 · {rule_type}（{detail}）'
                        f'｜{age} 根前 · {stamp}｜触发收盘 {price(entry)}</div>')
            title = f'平多/减仓 {esc(coin)} · {rule_type}'
            if obs:
                item_class, color = "bannerItem bannerObs", "#8b98a8"
                title = f"观察·不操作（{context_reason}）｜{title} · 买入门卫不适用"
            else:
                item_class, color = "bannerItem", "#ed7485"
                title += f" · {gate}"
            count = o.get("segment_type_count") or 0
            repeat = f"｜本段同类第{count}次" if obs and count > 1 else ""
            return (f'<div class="{item_class}" style="border-color:{color}">'
                    f'<strong>{title}</strong>'
                    f'<div>触发收盘 {price(entry)}｜{esc(o.get("direction"))}提示不设止损/2R目标{repeat}</div>'
                    f'<div>当时结构：{esc(description)}｜{stamp} 收盘 · {max(0, age)} 根前</div>'
                    f'<div class="bannerReason">{esc(o.get("reason") or "")}</div></div>')
        direction, color = "做多", "#42c790"
        width = "n/a" if not entry or stop is None else f"{(stop-entry)/entry:+.2%}"
        e = o.get("E")
        expectation = "n/a" if e is None else f"{e:+.2f}R"
        gate = "已过买入门卫" if o.get("passed_gate") else "未过买入门卫"
        if len(bars)-1-o["index"] > 6:
            return (f'<div class="bannerStale">最近买点：{direction} · {esc(o.get("rule") or "")} {esc(o.get("type") or "")}（{gate} E={expectation}）'
                    f'｜{len(bars)-1-o["index"]} 根前 · {stamp}｜入场 {price(entry)}｜止损 {price(stop)}｜2R {price(o.get("target_2r"))}</div>')
        return (f'<div class="bannerItem" style="border-color:{color}">'
                f'<strong>{direction} {esc(coin)} · {esc(o.get("rule") or "")} {esc(o.get("type") or "")} · {gate} E={expectation}</strong>'
                f'<div>入场 {price(entry)}｜止损 {price(stop)}（{width}）｜2R目标 {price(o.get("target_2r"))}</div>'
                f'<div>当时结构：{esc(description)}｜{stamp} 收盘 · {max(0, len(bars)-1-o["index"])} 根前</div>'
                f'<div class="bannerReason">{esc(o.get("reason") or "")}</div></div>')
    current = (realtime or [{}])[-1] or {}
    current_direction = current.get("direction", "na")
    direction_text = {"long": "多头", "short": "空头", "neutral": "中性", "na": "无方向"}.get(current_direction, "无方向")
    quality_text = {"drive": "顺势推进", "exhaustion": "本根衰竭", "ordinary": "维持"}.get(current.get("quality"), "预热")
    color = {"long": "#42c790", "short": "#ed7485"}.get(current_direction, "#8b98a8")
    close = price(bars[-1].get("close")) if bars else "n/a"
    timestamp = datetime.fromtimestamp(bars[-1]["close_time"] / 1000, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M") if bars else "时间未知"
    banner = f'<div class="bannerCurrent" style="color:{color}">当前 {direction_text}·{quality_text}｜{close}｜{timestamp} 收盘</div>'
    banner += "".join(banner_item(o) for o in same_bar[:3]) if same_bar else "本图无买点记录"
    if len(same_bar) > 3:
        banner += f"<div>另有 {len(same_bar)-3} 条</div>"
    template = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>__TITLE__ · 旗子标注 __VERSION__</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101820;color:#e5edf5;font:14px system-ui,sans-serif}
header{padding:18px 24px;border-bottom:1px solid #30404f}h1{font-size:21px;margin:0 0 8px}
p{margin:6px 0;color:#b3c3d2}button{background:#233646;color:#e5edf5;border:1px solid #526476;border-radius:4px;padding:6px 12px;cursor:pointer}
#chart{display:block;width:100%;height:72vh;min-height:360px;touch-action:none;cursor:grab}
#chartShell{position:relative;background:#101820}
#chartToolbar{padding:8px 24px}
#summary,#info,#macroStatus{overflow-wrap:anywhere}
#macroStatus{display:flex;flex-wrap:wrap;gap:5px 18px;margin:10px 0;font-variant-numeric:tabular-nums}
#toggleMacro,#officialCount{color:#c698ff}
#toggleFallback,#trialStatus{color:#26e6e6}
#toggleQuestion,#questionStatus{color:#e8eef5}
#chartToolbar button[aria-pressed="false"]:not(#fullscreenButton){color:#a1b1c1;background:transparent}
#fullscreenButton{float:right}
#fullscreenShortcut,#touchHint,#rotateHint,#touchReadoutButton{display:none}
.mobileChart #fullscreenShortcut{display:inline-block}
.mobileChart #touchHint{display:block}
.mobileChart #touchReadoutButton{display:inline-block}
#touchReadoutButton:disabled{opacity:.55}
.mobileChart #info:empty{display:none}
.mobileChart #signalCard{display:none!important}
#touchReadout{position:absolute;z-index:1;right:env(safe-area-inset-right,0px);
 bottom:env(safe-area-inset-bottom,0px);width:min(100%,380px);max-height:55%;overflow:auto;
 overscroll-behavior:contain;padding:8px 12px;background:#172633;border:1px solid #526476;
 overflow-wrap:anywhere}
#touchReadoutText{white-space:pre-wrap;font-variant-numeric:tabular-nums;margin:6px 0}
#touchSignalChoices button{display:block;max-width:100%;margin:4px 0;text-align:left}
.chartFullscreen{overflow:hidden;overscroll-behavior:none}
.chartFullscreen body{position:fixed;inset:0;overflow:hidden}
.chartFullscreen body>header,.chartFullscreen body>footer{display:none}
#chartShell.chartCssFullscreen{position:fixed;inset:0;z-index:100;height:100vh;height:100svh}
.chartFullscreen #chartShell{display:flex;flex-direction:column;width:100%;
 padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}
#chartShell:fullscreen{height:100%}
.chartFullscreen #chartToolbar{flex:none}
.chartFullscreen #chart{flex:1 1 0;height:0;min-height:0}
.chartFullscreen #info,.chartFullscreen #signalCard{display:none!important}
.mobileChart:not(.chartFullscreen) #chartShell{padding-inline:env(safe-area-inset-left) env(safe-area-inset-right)}
.mobileChart #chartToolbar{display:flex;align-items:center;flex-wrap:wrap;gap:4px 8px;padding:4px 8px}
.mobileChart #fullscreenButton{order:-1}
.mobileChart #chart{height:clamp(300px,58vh,560px);height:clamp(300px,58svh,560px);min-height:0}
@media(orientation:landscape){
 .mobileChart #chart{height:clamp(230px,72vh,420px);height:clamp(230px,72svh,420px)}
}
@media(orientation:portrait){
 .mobileChart.chartFullscreen #rotateHint{display:inline}
}
.mobileChart.chartFullscreen #chart{height:0}
#info{padding:8px 24px;min-height:56px;white-space:pre-wrap;font-variant-numeric:tabular-nums}
#signalBanner{margin:12px 24px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.bannerItem{border-left:4px solid;padding:8px 12px;margin:8px 0;background:#172633}.bannerItem strong{font-size:16px}.bannerReason{font-size:12px;color:#9cafc0}.bannerCurrent{font-weight:bold}.bannerStale{font-size:12px;color:#8b98a8;margin-top:6px}@media(max-width:700px){#signalBanner{margin:8px 16px;font-size:13px}.bannerItem{padding:6px 8px}.bannerItem strong{font-size:14px}.bannerReason{font-size:13px}}
#signalCard{margin:8px 24px;padding:10px 14px;border:1px solid #526476;border-radius:5px;white-space:pre-wrap;font-variant-numeric:tabular-nums;background:#172633}
.high{color:#f5b76b}.low{color:#70c9f1}footer{padding:8px 24px;color:#9cafc0}
.bannerObs{background:#131c26}.bannerObs strong{color:#b3c3d2}
</style></head><body><header><h1>__TITLE__ · 旗子标注 __VERSION__</h1>
<button id="fullscreenShortcut" type="button" aria-controls="chartShell">全屏图表</button>
<p id="summary"></p>
<div id="macroStatus"><strong id="officialCount"></strong><strong id="trialStatus"></strong>
<strong id="questionStatus"></strong><span id="hlStatus"></span></div><div id="signalBanner">__BANNER__</div><p>滚轮缩放 · 拖拽平移 · 悬停查看数据 · <span class="high">H 高点</span> / <span class="low">L 低点</span></p>
<p>标签为 None 的非种子显示 H / L；SEED 仅表示无前驱腿的种子。收盘价辅助线为淡蓝色。</p>
<p id="legend"></p>
<button id="reset">显示全部</button> <button id="recent">最近 120 根</button></header>
<section id="chartShell" aria-label="K线图表">
<div id="chartToolbar"><button id="fullscreenButton" type="button" aria-controls="chartShell" aria-pressed="false">全屏图表</button>
<button id="toggleMacro" aria-pressed="true">隐藏宏观</button>
<button id="toggleFallback" aria-pressed="true">隐藏试算</button>
<button id="toggleQuestion" aria-pressed="true">隐藏问号</button>
<button id="toggleRealtime" aria-pressed="true">隐藏即时行</button> <button id="toggleReviewed" aria-pressed="true">隐藏事后行</button> <button id="toggleObserved" aria-pressed="true">隐藏当时行</button>
<button id="touchReadoutButton" type="button" aria-controls="touchReadout" aria-expanded="false" disabled>查看读数</button>
<span id="touchHint">双指缩放 · 单指拖动 · 轻点读数</span>
<span id="rotateHint">请将手机横过来</span></div>
<canvas id="chart" aria-label="4小时K线与旗子图"></canvas>
<div id="signalCard" role="status" style="display:none"></div><div id="info"></div>
<div id="touchReadout" role="region" aria-label="图表读数" hidden>
<button id="closeTouchReadout" type="button">收起读数</button>
<div id="touchSignalChoices"></div><div id="touchReadoutText" aria-live="polite"></div>
</div></section><footer id="warning"></footer>
<script>
'use strict';
const DATA=__PAYLOAD__;
const bars=DATA.bars, flags=DATA.flags, canvas=document.getElementById('chart'),ctx=canvas.getContext('2d');
const states=DATA.states,notices=DATA.notices;
const reviewed=DATA.states_reviewed,observations=DATA.state_observations,resolutions=DATA.candidate_resolutions;
const realtime=DATA.realtime;
const opportunities=DATA.opportunities;
const latestSignal=opportunities.reduce((latest,o)=>!latest||o.available_at>latest.available_at?o:latest,null);
const bannerSignal=latestSignal&&bars.length-1-latestSignal.index<=6?latestSignal:null;
const capitalDecisions=DATA.capital_decisions;
const capitalKey=s=>JSON.stringify([s.available_at,s.type,s.index]);
const capitalByKey=new Map(capitalDecisions.map(d=>[capitalKey(d.opportunity_ref),d]));
const capitalDecision=s=>capitalByKey.get(capitalKey(s));
const isBlocked=s=>capitalDecision(s)?.status==='blocked';
const capitalText=s=>{const d=capitalDecision(s);return d?'资金口径B：'+(d.status==='blocked'?'拦截｜'+d.reason:'放行'):'资金口径B：未评估';};
const shell=document.getElementById('chartShell'), fullscreenButton=document.getElementById('fullscreenButton');
const root=document.documentElement;
const coarsePointer=typeof matchMedia==='function'?matchMedia('(pointer: coarse)'):null;
const landscape=typeof matchMedia==='function'?matchMedia('(orientation: landscape)'):null;
let usingTouch=false,fullscreenMode=null,fullscreenPending=false,fullscreenOrigin=null;
let scaleY=null,frame=0;
const DESKTOP_DRAG_THRESHOLD=4,TOUCH_DRAG_THRESHOLD=8;
const touchPointers=new Map();
let touchDrag=null,pinch=null,touchMode=null,touchSelection=null,gestureRight=null;
function scheduleDraw(){
 if(typeof requestAnimationFrame!=='function')draw();
 else if(!frame)frame=requestAnimationFrame(()=>{frame=0;draw();});
}
function chartGeometry(w,h){
 const mobile=Boolean(coarsePointer?.matches||usingTouch);
 const compact=mobile&&(landscape?.matches||h<360);
 const {left=64,right=92,top=38,bottom=151,bandHeight=15,bandGap=6,bandOffset=57,timeHeight=20}=compact
  ?{left:48,right:64,top:32,bottom:64,bandHeight:8,bandGap:3,bandOffset:14}
  :mobile?{left:48,right:64}:{};
 const pw=Math.max(1,w-left-right),priceEnd=h-bottom,ph=priceEnd-top;
 const realtimeY=priceEnd+bandOffset,bandY=realtimeY+bandHeight+bandGap;
 const observedY=bandY+bandHeight+bandGap;
 return {mobile,compact,left,right,top,pw,priceEnd,ph,bandHeight,realtimeY,bandY,observedY,
  bandLabelOffset:compact?8:12,noticeY:realtimeY-(compact?3:9),timeY:h-timeHeight/2};
}
function updateChartLayout(){
 root?.classList.toggle('mobileChart',Boolean(coarsePointer?.matches||usingTouch));
 scheduleDraw();
}
function setFullscreen(mode){
 cancelTouchGesture();
 fullscreenMode=mode;
 root.classList.toggle('chartFullscreen',Boolean(mode));
 shell.classList.toggle('chartCssFullscreen',mode==='css');
 fullscreenButton.textContent=mode?'退出全屏':'全屏图表';
 fullscreenButton.setAttribute('aria-pressed',String(Boolean(mode)));
 if(mode)fullscreenButton.focus({preventScroll:true});
 else if(fullscreenOrigin){
  const {x,y,button}=fullscreenOrigin;
  fullscreenOrigin=null;
  button.focus({preventScroll:true});
  requestAnimationFrame(()=>{if(!fullscreenOrigin)window.scrollTo(x,y);});
 }
 scheduleDraw();
}
async function toggleFullscreen(event){
 if(fullscreenPending)return;
 if(fullscreenMode==='css'){setFullscreen(null);return;}
 if(fullscreenMode==='native'){
  if(document.fullscreenElement!==shell)setFullscreen(null);
  else{
   fullscreenPending=true;
   try{await document.exitFullscreen();}
   catch{fullscreenButton.focus({preventScroll:true});}
   finally{fullscreenPending=false;}
  }
  return;
 }
 fullscreenOrigin={x:window.scrollX,y:window.scrollY,button:event.currentTarget};
 if(document.fullscreenEnabled&&typeof shell.requestFullscreen==='function'){
  fullscreenPending=true;
  try{
   await shell.requestFullscreen();
   if(document.fullscreenElement===shell)return;
  }catch{
   // 请求被浏览器或宿主拒绝时仍可在页面内铺屏。
  }finally{fullscreenPending=false;}
  if(!fullscreenOrigin)return;
 }
 setFullscreen('css');
}
document.addEventListener?.('fullscreenchange',()=>{
 if(document.fullscreenElement===shell)setFullscreen('native');
 else if(fullscreenMode==='native')setFullscreen(null);
});
document.addEventListener?.('keydown',event=>{
 if(event.key==='Escape'&&fullscreenMode==='css'){
  event.preventDefault();
  setFullscreen(null);
 }
});
fullscreenButton.addEventListener('click',toggleFullscreen);
document.getElementById('fullscreenShortcut').addEventListener('click',toggleFullscreen);
const macroByIndex=new Map(DATA.macro_points.map(point=>[point.index,point]));
let showMacro=true,showFallback=true,showQuestion=true;
const preview=DATA.macro_preview??null;
const fallback=DATA.macro_fallback??null;
const question=preview?.question??null;
const trialName=preview?.trial_label||(fallback?.type==='H'?'待确认高':'待确认低');
const fallbackLabel=preview?.trial_eligible?'宏观 '+trialName+'（试算）':trialName+'（仅展示）';
function fallbackAt(index){
 return showFallback&&fallback?.index===index&&!macroByIndex.has(index);
}
function questionAt(index){
 return showQuestion&&question?.index===index&&index!==fallback?.index&&!macroByIndex.has(index);
}
let showReviewed=true,showObserved=true,showRealtime=true;
const observedSegments=[];
for(const o of observations){const last=observedSegments[observedSegments.length-1];if(last&&last.end_index+1===o.index&&last.type===o.type&&last.confirmed===o.confirmed){last.end_index=o.index;}else observedSegments.push({...o,start_index:o.index,end_index:o.index});}
document.getElementById('legend').textContent='现货口径：只标做多买点与平多/减仓，不标做空。上行事后：pivot 结构与候选结局；下行当时：逐根收盘时已知状态。趋势↑绿 / 趋势↓红 / 旗子区间黄 / 窄区间灰 / na透明。上行归档实色、活候选浅色；下行候选浅色。统计只按当时视图，⚠️ 为提醒。即时方向读数，不代表结构趋势已确认；即时多绿/空红，衰竭加纹理，中性灰、na透明。顶部买点绿▲（过门实心/未过门空心），离场或减仓红▼。悬停建议看参考线；点击固定，再点取消，悬停移开取消。灰▲为资金口径B拦截，独立于原门卫；详情显示拦截原因。紫圈▲为势能衰减降档，可与灰色资金拦截并存。金色圆环旗子为浅调整事件救援补点。紫色圆环为正式 C20-2 宏观点。青色虚线菱形为可撤回的试算点，仅合格时计入含临时连续 HL。浅色虚线方框为下一腿收盘极值问号，仅观察，不计入。试算和问号均截至最新帧，微观即时标签独立显示。';
const byTime=new Map(flags.map(f=>[f.pivot_at,f]));
let start=0,count=bars.length,width=0,height=0,drag=null,hover=null,infoIndex=null;
let signalHits=[],hoveredSignal=null,pinnedSignal=null,suppressedSignal=null;
const activeSignal=()=>pinnedSignal||hoveredSignal;
const number=v=>v===null?'不适用':String(Number(v.toFixed(8)));
function sellContextText(s){
 if(!s.context)return '｜语境未标注';
 const parts=[s.context,s.context_reason,s.dedupe_reason];
 if(s.segment_type_count>1)parts.push(`本段同类第${s.segment_type_count}次`);
 return '｜语境 '+parts.filter(Boolean).join('·');
}
function signalDetails(s){
 if(s.direction!=='多')return `${s.type}｜${s.direction}｜卖出提示·买入门卫不适用\n当时状态：${describe(s.state_snapshot)}\navailable_at：${time(s.available_at)}\n触发收盘=${number(s.entry_ref)}${sellContextText(s)}`;
 return `${s.type}｜${s.direction}｜${s.passed_gate?'过门':'未过买入门卫/离场提示'}\nE：${number(s.E)}${s.E===null?'':'R'} / p_effective：${number(s.effective_p??s.p)} / p_base：${number(s.base_p??s.p)}\n当时状态：${describe(s.state_snapshot)}\navailable_at：${time(s.available_at)}\n入场参考：${number(s.entry_ref)} / stop：${number(s.stop)} / target：${number(s.target_2r)}`;}
function syncSignalCard(){const selected=activeSignal(),card=document.getElementById('signalCard');card.style.display=selected?'block':'none';card.textContent=selected?signalDetails(selected)+String.fromCharCode(10)+capitalText(selected)+(selected.weakening_filtered?String.fromCharCode(10)+'势能衰减降档：'+selected.filter_reason:''):'';}
function hitSignal(e){
 const r=canvas.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top;
 const touch=e.pointerType==='touch';
 if(touch&&(py<0||py>=scaleY.top||px<scaleY.left||px>scaleY.left+scaleY.pw))return null;
 let best=null,distance=touch?22**2:49;
 for(const h of signalHits){
  if(!touch&&!h.signal)continue;
  const d=(h.x-px)**2+(h.y-py)**2;
  if(d<=distance){best=h;distance=d;}
 }
 return touch?best:best?.signal??null;
}
const time=t=>new Date(t).toISOString().replace('T',' ').replace('.999Z',' UTC').replace('.000Z',' UTC');
document.getElementById('summary').textContent=`${bars.length} 根已收盘 K · ${flags.length} 个旗子 · 两视图不同 ${DATA.view_differences.length} 段 · 截至 ${time(preview?.as_of_at??DATA.meta.data_cutoff)} · 断言校验通过`;
document.getElementById('officialCount').textContent=`${macroByIndex.size} 个宏观点`;
document.getElementById('trialStatus').textContent=fallback
 ? (preview?.trial_eligible?'试算 '+trialName:fallbackLabel)+' · '+number(fallback.close) : '试算 —';
document.getElementById('questionStatus').textContent=question?'问号 '+question.label+' · '+number(question.close):'问号 —';
if(preview)document.getElementById('hlStatus').textContent=`连续 HL　正式 ${preview.hl_official} · 含临时 ${preview.hl_trial}`;
document.getElementById('warning').textContent=(DATA.meta.warnings||[]).join(' ');
const limitCount=value=>Math.min(bars.length,Math.max(Math.min(12,bars.length),value));
function clamp(){count=limitCount(count);start=Math.max(0,Math.min(bars.length-count,start));}
function draw(){
 const rect=canvas.getBoundingClientRect(),dpr=window.devicePixelRatio||1;
 const nextGeometry=chartGeometry(rect.width,rect.height);
 if(rect.width!==width||rect.height!==height||scaleY?.compact!==nextGeometry.compact)cancelTouchGesture();
 width=rect.width;height=rect.height;
 const pixelWidth=Math.round(width*dpr),pixelHeight=Math.round(height*dpr);
 if(canvas.width!==pixelWidth)canvas.width=pixelWidth;
 if(canvas.height!==pixelHeight)canvas.height=pixelHeight;
 ctx.setTransform(dpr,0,0,dpr,0,0);
 scaleY=nextGeometry;
 signalHits=[];
 ctx.fillStyle='#101820';ctx.fillRect(0,0,width,height);if(!bars.length)return;
 const {mobile,left,right,top,priceEnd,ph,bandHeight,realtimeY,bandY,observedY,
  bandLabelOffset,noticeY,timeY}=scaleY;
 if(ph<=0||scaleY.pw<=1)return;
 clamp();
 const a=Math.floor(start),z=Math.min(bars.length,Math.ceil(start+count));
 let lo=Infinity,hi=-Infinity;for(let i=a;i<z;i++){lo=Math.min(lo,bars[i].low);hi=Math.max(hi,bars[i].high);}
 if(question&&question.index>=a&&question.index<z){
  lo=Math.min(lo,question.close);hi=Math.max(hi,question.close);
 }
 const selected=activeSignal();
 if(selected&&selected.direction==='多'&&!isBlocked(selected)){lo=Math.min(lo,selected.entry_ref,selected.stop,selected.target_2r);hi=Math.max(hi,selected.entry_ref,selected.stop,selected.target_2r);}
 const pad=(hi-lo||hi*0.01)*0.14;lo-=pad;hi+=pad;
 const priceLabel=v=>v.toFixed(!mobile?2:Math.abs(v)<0.01?6:Math.abs(v)<1?4:2);
 ctx.font='12px system-ui';
 const ticks=mobile?Math.max(2,Math.min(5,Math.floor(ph/32))):5;
 const prices=Array.from({length:ticks+1},(_,j)=>lo+(hi-lo)*j/ticks);
 if(mobile){
  scaleY.right=touchMode&&gestureRight!==null?gestureRight
   :Math.max(right,Math.ceil(Math.max(...prices.map(v=>ctx.measureText(priceLabel(v)).width)))+16);
  scaleY.pw=Math.max(1,width-left-scaleY.right);
 }
 const {pw}=scaleY;
 if(pw<=1)return;
 scaleY.x=i=>left+(i-start+0.5)*pw/count;
 scaleY.y=v=>top+(hi-v)/(hi-lo)*ph;
 const {x,y}=scaleY;
 ctx.font='12px system-ui';ctx.lineWidth=1;
 for(const v of prices){
  const yp=y(v);
  ctx.strokeStyle='#263642';ctx.beginPath();ctx.moveTo(left,yp);ctx.lineTo(left+pw,yp);ctx.stroke();
  ctx.fillStyle='#9cafc0';ctx.fillText(priceLabel(v),left+pw+14,yp+4);
 }
 const timeLabel=i=>new Date(bars[i].open_time).toISOString().slice(5,16).replace('T',' ');
 const labelSpacing=mobile?ctx.measureText('00-00 00:00').width+12:0;
 const tickCount=mobile?Math.max(1,Math.floor(pw/labelSpacing)):7;
 const gap=Math.max(1,Math.ceil(count/tickCount));
 let lastTimeEnd=-Infinity;
 for(let i=Math.ceil(a/gap)*gap;i<z;i+=gap){
  const label=timeLabel(i);
  const labelWidth=mobile?ctx.measureText(label).width:48;
  const lx=x(i)-labelWidth/2;
  if(mobile&&(lx<left||lx+labelWidth>left+pw||lx<lastTimeEnd+12))continue;
  ctx.fillStyle='#9cafc0';ctx.fillText(label,lx,timeY);
  lastTimeEnd=lx+labelWidth;
 }
 ctx.save();ctx.beginPath();ctx.rect(left,0,pw,priceEnd);ctx.clip();
 if(selected&&selected.index>=a&&selected.index<z){ctx.fillStyle=isBlocked(selected)?'#8b98a838':selected.direction==='多'?'#42c79028':'#ed748538';ctx.fillRect(x(selected.index)-Math.max(3,pw/count/2),top,Math.max(6,pw/count),ph);}
 if(bannerSignal&&bannerSignal.index>=a&&bannerSignal.index<z){const xp=x(bannerSignal.index),buy=bannerSignal.direction==='多';ctx.strokeStyle=buy?'#42c790':'#ed7485';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(xp,top);ctx.lineTo(xp,top+ph);ctx.stroke();ctx.setLineDash([]);}
 const bw=Math.max(1,Math.min(mobile?18:13,pw/count*0.65));
 for(let i=a;i<z;i++){const b=bars[i],xp=x(i);ctx.strokeStyle=ctx.fillStyle=b.close>=b.open?'#4ec9a0':'#ed7d88';ctx.beginPath();ctx.moveTo(xp,y(b.high));ctx.lineTo(xp,y(b.low));ctx.stroke();ctx.fillRect(xp-bw/2,Math.min(y(b.open),y(b.close)),bw,Math.max(1,Math.abs(y(b.close)-y(b.open))));}
 ctx.strokeStyle='#8bbbea88';ctx.beginPath();for(let i=a;i<z;i++){if(i===a)ctx.moveTo(x(i),y(bars[i].close));else ctx.lineTo(x(i),y(bars[i].close));}ctx.stroke();
 ctx.strokeStyle='#a4b9cb88';ctx.setLineDash([4,4]);ctx.beginPath();let first=true;
 for(const f of flags){if(f.index<a-1||f.index>z)continue;if(first){ctx.moveTo(x(f.index),y(f.close));first=false;}else ctx.lineTo(x(f.index),y(f.close));}ctx.stroke();ctx.setLineDash([]);
 const flagLabels=[],labelBoxes=[];
 function flagText(f,label,color,priority=0,offset=0){
  const high=f.type==='H',xp=x(f.index),yp=y(f.close);
  const ly=high?Math.min(yp-13,y(bars[f.index].high)-10):Math.max(yp+22,y(bars[f.index].low)+18);
  flagLabels.push({label,xp,yp:ly+(high?-offset:offset),index:f.index,high,color,priority});
 }
 for(const f of flags){
  if(f.index<a||f.index>=z)continue;
  const xp=x(f.index),yp=y(f.close),c=f.type==='H'?'#f5b76b':'#70c9f1';
  const macro=showMacro&&macroByIndex.get(f.index);
  const rescue=f.admission_rule==='浅调整豁免';
  if(!macro){
   ctx.fillStyle=c;
   ctx.beginPath();ctx.arc(xp,yp,3,0,Math.PI*2);ctx.fill();
  }
  if(macro||rescue){
   ctx.strokeStyle=macro?'#c698ff':'#ffd34d';
   ctx.lineWidth=2;ctx.beginPath();ctx.arc(xp,yp,macro?7:6,0,Math.PI*2);ctx.stroke();ctx.lineWidth=1;
  }
  if(macro){
   flagText(f,'宏观 '+macro.label,'#c698ff',3,18);
   labelBoxes.push([xp-7,yp-7,xp+7,yp+7]);
  }
  flagText(f,flagTag(f),c,macro||fallbackAt(f.index)||questionAt(f.index)?1:0);
 }
 const reading=hover??touchSelection;
 // S12：微观即时标签只读对应历史快照，与最新宏观问号分开。
 const snapshot=realtime[reading===null?bars.length-1:reading];
 if(showRealtime&&snapshot)for(const f of snapshot.pending_flags){
  if(f.index<a||f.index>=z)continue;
  ctx.strokeStyle=f.type==='H'?'#f5b76b':'#70c9f1';
  ctx.setLineDash([3,3]);ctx.beginPath();ctx.arc(x(f.index),y(f.close),6,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);
  flagText(f,f.display,ctx.strokeStyle,2,4);
 }
 // 独立绘制最新两层，末根方框允许越过绘图区边线，避免裁掉右半边。
 ctx.restore();
 ctx.save();
 ctx.lineWidth=2;ctx.setLineDash([4,3]);
 if(fallback&&fallbackAt(fallback.index)&&fallback.index>=a&&fallback.index<z){
  const xp=x(fallback.index),yp=y(fallback.close);
  ctx.strokeStyle='#26e6e6';
  ctx.beginPath();ctx.moveTo(xp,yp-11);ctx.lineTo(xp+11,yp);
  ctx.lineTo(xp,yp+11);ctx.lineTo(xp-11,yp);ctx.closePath();ctx.stroke();
  flagText(fallback,fallbackLabel,ctx.strokeStyle,4,20);
  labelBoxes.push([xp-11,yp-11,xp+11,yp+11]);
 }
 if(question&&questionAt(question.index)&&question.index>=a&&question.index<z){
  const xp=x(question.index),yp=y(question.close);
  ctx.strokeStyle='#e8eef5';ctx.strokeRect(xp-10,yp-10,20,20);
  flagText(question,'宏观 '+question.label,ctx.strokeStyle,4,24);
  labelBoxes.push([xp-10,yp-10,xp+10,yp+10]);
 }
 ctx.restore();
 ctx.save();ctx.beginPath();ctx.rect(left,0,pw,priceEnd);ctx.clip();
 if(selected&&selected.direction==='多'&&!isBlocked(selected)){
  ctx.save();ctx.beginPath();ctx.rect(left,top,pw,ph);ctx.clip();ctx.lineWidth=1.3;ctx.font='12px system-ui';ctx.textAlign='right';
  for(const [price,color,dash,label] of [[selected.entry_ref,'#e5edf5',[],'entry'],[selected.stop,'#ed7485',[6,4],'stop −1R'],[selected.target_2r,'#42c790',[6,4],'target +2R']]){const yp=y(price);ctx.strokeStyle=color;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(left,yp);ctx.lineTo(left+pw,yp);ctx.stroke();ctx.setLineDash([]);const text=label+' '+number(price),w=mobile?ctx.measureText(text).width+10:205;
   ctx.fillStyle='#101820dd';ctx.fillRect(left+pw-w,yp-16,w,15);
   ctx.fillStyle=color;ctx.fillText(text,left+pw-5,yp-4);
   labelBoxes.push([left+pw-w,yp-16,left+pw,yp-1]);}
  ctx.restore();
 }
 if(reading!==null&&reading>=a&&reading<z){ctx.strokeStyle='#dce9f788';ctx.beginPath();ctx.moveTo(x(reading),top);ctx.lineTo(x(reading),priceEnd);ctx.stroke();}
 if(bannerSignal&&bannerSignal.index>=a&&bannerSignal.index<z){const xp=x(bannerSignal.index),buy=bannerSignal.direction==='多',price=Number(bannerSignal.entry_ref);ctx.font='bold 13px system-ui';ctx.textAlign='left';const label=(buy?'多 ':'平多 ')+price.toFixed(Math.abs(price)<0.01?6:Math.abs(price)<1?4:2),w=ctx.measureText(label).width+6,h=19;let lx=xp+6;if(lx+w>left+pw)lx=xp-w-6;lx=Math.max(left,Math.min(left+pw-w,lx));const ly=Math.max(top,Math.min(top+ph-h,y(price)-18-h/2));ctx.fillStyle='#172633';ctx.fillRect(lx,ly,w,h);ctx.strokeStyle=buy?'#42c790':'#ed7485';ctx.lineWidth=1;ctx.strokeRect(lx,ly,w,h);ctx.fillStyle='#ffffff';ctx.fillText(label,lx+3,ly+14);labelBoxes.push([lx,ly,lx+w,ly+h]);}
 if(flagLabels.length){
  flagLabels.sort((a,b)=>b.priority-a.priority||Number(b.index===reading)-Number(a.index===reading)||a.index-b.index);
  ctx.textAlign='center';
  for(const {priority,label,xp,yp,high,color} of flagLabels){
   const macro=priority>=3;
   ctx.font=macro&&!mobile?'bold 14px system-ui':'bold 12px system-ui';
   const half=ctx.measureText(label).width/2+2,away=high?-22:22;
   const anchorX=Math.max(left+half,Math.min(left+pw-half,xp));
   const anchorY=Math.max(top+15,Math.min(priceEnd-5,yp));
   const offsets=[[0,0],[0,away],[-10,0],[10,0],[-10,away],[10,away]];
   if(priority){
    for(const dy of [0,away,-away,2*away,-2*away,3*away,-3*away]){
     offsets.push([0,dy],[-half-16,dy],[half+16,dy],[-2*half-6,dy],[2*half+6,dy]);
    }
   }
   for(const [dx,dy] of offsets){
    const lx=anchorX+dx,ly=anchorY+dy,box=[lx-half,ly-(macro?15:12),lx+half,ly+(macro?5:3)];
    if(box[0]<left||box[2]>left+pw||box[1]<top||box[3]>priceEnd)continue;
    if(labelBoxes.some(b=>box[0]<b[2]&&box[2]>b[0]&&box[1]<b[3]&&box[3]>b[1]))continue;
    if(priority){
     ctx.fillStyle='#101820e6';ctx.fillRect(box[0],box[1],box[2]-box[0],box[3]-box[1]);
    }
    ctx.fillStyle=color;
    ctx.fillText(label,lx,ly);
    labelBoxes.push(box);
    break;
   }
  }
 }
 ctx.restore();ctx.textAlign='left';
 // D9：价格图顶部预留区独立排建议，同根分槽；不占用三行色带或提醒行。
 ctx.save();ctx.beginPath();ctx.rect(left,0,pw,top);ctx.clip();
 function drawSignal(signal,xp,yp){
  const buy=signal.direction==='多';
  signalHits.push({signal,x:xp,y:yp});
  const baseColor=buy?'#42c790':'#ed7485';ctx.strokeStyle=ctx.fillStyle=isBlocked(signal)?'#8b98a8':baseColor;ctx.lineWidth=signal===selected?2.3:1.2;ctx.beginPath();ctx.moveTo(xp,yp+(buy?-3:3));ctx.lineTo(xp-3,yp+(buy?3:-3));ctx.lineTo(xp+3,yp+(buy?3:-3));ctx.closePath();if(!buy||signal.passed_gate)ctx.fill();else ctx.stroke();if(signal.weakening_filtered){ctx.strokeStyle='#c7a4ff';ctx.beginPath();ctx.arc(xp,yp,4.5,0,Math.PI*2);ctx.stroke();}if(signal===selected){ctx.strokeStyle='#ffffff';ctx.strokeRect(xp-5,yp-5,10,10);}
 }
 if(mobile){
  const columns=new Map(),columnWidth=32;
  const lastColumn=Math.max(0,Math.floor(pw/columnWidth)-1);
  for(const signal of opportunities){
   const xp=x(signal.index);
   if(signal.index<a||signal.index>=z||xp<left||xp>left+pw)continue;
   const column=Math.min(lastColumn,Math.floor((xp-left)/columnWidth));
   if(!columns.has(column))columns.set(column,[]);
   columns.get(column).push(signal);
  }
  for(const [column,signals] of columns){
   if(signals.length===1){
    const signal=signals[0];
    drawSignal(signal,Math.max(left+5,Math.min(left+pw-5,x(signal.index))),8);
    continue;
   }
   const label=String(signals.length),yp=top-11;
   ctx.font='bold 12px system-ui';
   const w=ctx.measureText(label).width+8;
   const columnCenter=left+Math.min(pw,(column+0.5)*columnWidth);
   const xp=Math.max(left+w/2,Math.min(left+pw-w/2,columnCenter));
   ctx.fillStyle='#233646';ctx.fillRect(xp-w/2,yp-7,w,14);
   ctx.strokeStyle=signals.includes(selected)?'#ffffff':'#526476';ctx.lineWidth=1;
   ctx.strokeRect(xp-w/2,yp-7,w,14);
   ctx.fillStyle='#e5edf5';ctx.textAlign='center';ctx.fillText(label,xp,yp+4);
   signalHits.push({signals,x:xp,y:yp});
  }
 }else{
  const signalSlots=new Map();
  for(const signal of opportunities){
   if(signal.index<a||signal.index>=z)continue;
   const slot=signalSlots.get(signal.index)||0;
   signalSlots.set(signal.index,slot+1);
   drawSignal(signal,x(signal.index),8+slot*10);
  }
 }
 ctx.restore();
 const step=pw/count;
 ctx.save();ctx.beginPath();ctx.rect(left,0,pw,height);ctx.clip();
 function drawBand(segments,yp,upper){for(const s of segments){if(s.end_index<a||s.start_index>=z)continue;const from=Math.max(a,s.start_index),to=Math.min(z,s.end_index+1);const pending=s.type==='旗子区间'&&!s.confirmed&&(!upper||s.resolved!==true);ctx.globalAlpha=pending?0.35:0.85;ctx.fillStyle=DATA.state_colors[s.type];ctx.fillRect(x(from)-step/2,yp,(to-from)*step,bandHeight);}}
 if(showRealtime){for(let i=a;i<z;i++){const r=realtime[i];if(!r)continue;ctx.globalAlpha=0.85;ctx.fillStyle=r.direction==='long'?DATA.state_colors['趋势↑']:r.direction==='short'?DATA.state_colors['趋势↓']:r.direction==='neutral'?DATA.state_colors['窄区间']:'transparent';const xp=x(i)-step/2;ctx.fillRect(xp,realtimeY,step,bandHeight);if(r.quality==='exhaustion'){ctx.save();ctx.beginPath();ctx.rect(xp,realtimeY,step,bandHeight);ctx.clip();ctx.strokeStyle='#10202daa';ctx.lineWidth=1;for(let t=xp-15;t<xp+step;t+=5){ctx.beginPath();ctx.moveTo(t,realtimeY+bandHeight);ctx.lineTo(t+15,realtimeY);ctx.stroke();}ctx.restore();}}}
 if(showReviewed)drawBand(reviewed,bandY,true);
 if(showObserved)drawBand(observedSegments,observedY,false);
 ctx.globalAlpha=1;ctx.font='13px system-ui';
 // 提醒行占 19px，保持在双行上方；两行共用同一根十字线。
 for(const n of notices){if(n.index<a||n.index>=z)continue;ctx.fillStyle='#ffe28a';ctx.fillText('⚠️',x(n.index)-7,noticeY);}
 if(reading!==null&&reading>=a&&reading<z){ctx.strokeStyle='#dce9f788';ctx.beginPath();ctx.moveTo(x(reading),top);ctx.lineTo(x(reading),observedY+bandHeight);ctx.stroke();}
 ctx.restore();ctx.globalAlpha=1;
 ctx.font=(scaleY.compact?'9px':'12px')+' system-ui';ctx.fillStyle='#b3c3d2';ctx.textAlign='right';
 const bandLabelX=left-(scaleY.compact?4:7),bandLabelDy=scaleY.compact?6.5:bandLabelOffset;
 ctx.fillText(showRealtime?'即时':'即时·隐',bandLabelX,realtimeY+bandLabelDy);ctx.fillText(showReviewed?'事后':'事后·隐',bandLabelX,bandY+bandLabelDy);ctx.fillText(showObserved?'当时':'当时·隐',bandLabelX,observedY+bandLabelDy);ctx.textAlign='left';
 syncSignalCard();
}
function plotFraction(clientX){
 const rect=canvas.getBoundingClientRect();
 return Math.max(0,Math.min(1,(clientX-rect.left-scaleY.left)/scaleY.pw));
}
function barAt(clientX){
 const rect=canvas.getBoundingClientRect();
 return Math.max(0,Math.min(bars.length-1,Math.floor(start+(clientX-rect.left-scaleY.left)*count/scaleY.pw)));
}
function togglePinned(hit){
 if(hit&&pinnedSignal!==hit){pinnedSignal=hit;suppressedSignal=null;}
 else{pinnedSignal=null;hoveredSignal=null;suppressedSignal=hit;}
}
function cancelTouchGesture(){
 touchDrag=pinch=null;
 touchMode=touchPointers.size?'waiting':null;
 gestureRight=null;
}
function moveTouch(e){
 if(!touchPointers.has(e.pointerId)||touchMode==='waiting')return;
 touchPointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
 if(touchMode==='pinch'){
  const [a,b]=touchPointers.values();
  const d=Math.hypot(a.x-b.x,a.y-b.y),mid=(a.x+b.x)/2;
  if(!pinch){
   if(d>=TOUCH_DRAG_THRESHOLD)pinch={d,count,anchor:start+plotFraction(mid)*count};
   return;
  }
  count=limitCount(pinch.count*pinch.d/Math.max(d,TOUCH_DRAG_THRESHOLD));
  start=pinch.anchor-plotFraction(mid)*count;
 }else{
  const dx=e.clientX-touchDrag.x;
  touchDrag.moved=touchDrag.moved||Math.hypot(dx,e.clientY-touchDrag.y)>TOUCH_DRAG_THRESHOLD;
  if(!touchDrag.moved)return;
  touchSelection=null;
  setReadoutOpen(false);
  start=touchDrag.start-dx*count/scaleY.pw;
 }
 clamp();
 scheduleDraw();
}
function endTouch(e){
 if(!touchPointers.has(e.pointerId))return;
 if(e.type==='pointerup'&&touchMode==='single'){
  moveTouch(e);
  if(!touchDrag.moved){
   const hit=touchDrag.hit;
   if(hit?.signals)showSignalChoices(hit.signals);
   else showTouchReading(hit?.signal?.index??barAt(e.clientX),hit?.signal??null);
  }
 }
 touchPointers.delete(e.pointerId);
 cancelTouchGesture();
 scheduleDraw();
}
canvas.addEventListener('wheel',e=>{
 e.preventDefault();
 if(!bars.length)return;
 const fraction=plotFraction(e.clientX),anchor=start+fraction*count;
 count*=Math.exp(e.deltaY*0.0015);
 clamp();
 start=anchor-fraction*count;
 draw();
},{passive:false});
canvas.addEventListener('pointerdown',e=>{
 if(e.pointerType==='touch'){
  if(!bars.length)return;
  if(!usingTouch){usingTouch=true;updateChartLayout();draw();}
  if(scaleY.ph<=0||scaleY.pw<=1)return;
  touchPointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
  canvas.setPointerCapture(e.pointerId);
  hover=hoveredSignal=null;
  if(touchMode==='waiting'||touchPointers.size>2)cancelTouchGesture();
  else if(touchPointers.size===2){
   touchMode='pinch';
   touchDrag=null;
   touchSelection=null;
   setReadoutOpen(false);
   moveTouch(e);
  }else{
   touchMode='single';
   gestureRight=scaleY.right;
   touchDrag={x:e.clientX,y:e.clientY,start,moved:false,hit:hitSignal(e)};
  }
  scheduleDraw();
  return;
 }
 drag={x:e.clientX,y:e.clientY,start,moved:false,hit:hitSignal(e)};
 canvas.setPointerCapture(e.pointerId);
 canvas.style.cursor='grabbing';
});
function describe(s){if(!s)return 'na';if(s.type!=='旗子区间')return s.type;return s.type+(s.confirmed?'（确认）':s.resolved===true?'（归档）':'（候选）');}
function resolutionText(r){if(r.outcome==='趋势止点收缩归档')return `趋势止点后归档：${time(r.resolved_at)}（非 S4 确认）`;if(r.outcome==='活候选')return '活候选：截至数据末端仍无结局';const at=time(r.resolved_at);if(r.outcome==='S4确认')return `候选于 ${at} 获 S4 确认`;if(r.outcome==='趋势接管')return `候选于 ${at} 被趋势接管（非 S4 确认）`;return `候选于 ${at} 被 S6 窄区间接管（非 S4 确认）`;}
function hoverText(index){const b=bars[index],u=reviewed.find(s=>s.start_index<=index&&s.end_index>=index),o=observations.find(s=>s.index===index);const before=describe(o),after=describe(u);const rnow=realtime[index];const quality=rnow?({drive:'顺势推进',exhaustion:'本根衰竭',ordinary:'维持'}[rnow.quality]||'预热'):'';const lines=[time(b.close_time)+'（收盘）','即时：'+(rnow?rnow.always_in+'｜'+quality:'未提供'),'当时：'+before,'事后：'+after];
 const macro=showMacro&&macroByIndex.get(index);
 if(fallbackAt(index)){
  const since=preview?.trial_eligible?'｜试算生效 '+time(bars[preview.trial_since].close_time):'';
  lines.push(`截至最新帧 ${time(preview?.as_of_at??DATA.meta.data_cutoff)}｜${fallbackLabel}｜极值时间 ${time(fallback.pivot_at)}｜价格 ${number(fallback.close)}｜来源可用时间 ${time(fallback.micro_available_at)}｜首次显示时间 ${time(fallback.shown_at)}${since}｜可撤回，不计入正式序列`);
 }
 if(questionAt(index)){
  const ref=question.reference_index==null?'无同类基准':`同类基准 #${question.reference_index} ${question.reference_type} ${number(question.reference_close)}`;
  lines.push(`截至最新帧 ${time(question.as_of_at)}｜宏观 ${question.label}｜收盘极值 ${time(question.pivot_at)}｜价格 ${number(question.close)}｜${question.anchor_is_trial?'试算':'正式'}锚 #${question.anchor_index} ${question.anchor_type} ${number(question.anchor_close)}｜${ref}｜首次显示时间 ${time(question.shown_at)}｜仅观察，不计入`);
 }
 const micro=byTime.get(b.close_time);
 if(micro)lines.push('微观旗子：'+flagTag(micro));
 const pending=showRealtime?rnow?.pending_flags?.find(f=>f.index===index):null;
 if(pending)lines.push('微观即时待确认：'+pending.display);
 if(macro)lines.push(`宏观 ${macro.label}｜点时间 ${time(macro.pivot_at)}｜价格 ${number(macro.close)}｜正式确认 ${time(macro.available_at)}｜滞后 ${macro.lag} 根`);
 if(micro?.admission_rule==='浅调整豁免')lines.push('金环：浅调整豁免｜实际救援 '+time(micro.available_at)+'｜豁免 '+micro.exemptions.join('、'));
 if(before!==after)lines.push(`两视图不同：当时${before} → 事后${after}`);const r=resolutions.find(r=>u&&u.resolution_id===r.candidate_id)||resolutions.find(r=>r.source_segment.start_index<=index&&r.source_segment.end_index>=index);if(r)lines.push(resolutionText(r));for(const signal of opportunities.filter(s=>s.index===index)){const num=v=>v===null?'不适用':Number(v.toFixed(6));if(signal.direction!=='多'){
 lines.push(`${signal.type}｜${signal.direction}｜卖出提示·买入门卫不适用｜触发收盘=${num(signal.entry_ref)}${sellContextText(signal)} / 当时=${describe(signal.state_snapshot)}`);
}else lines.push(`${signal.type}｜${signal.direction}｜${signal.passed_gate?'🔴 有机会':'未过买入门卫/离场提示'}｜E=${num(signal.E)}R / p_effective=${num(signal.effective_p??signal.p)} / p_base=${num(signal.base_p??signal.p)} / 止损=${num(signal.stop)} / 目标=${num(signal.target_2r)} / 当时=${describe(signal.state_snapshot)}`);lines.push(signal.reason);if(signal.weakening_filtered)lines.push('势能衰减降档：'+signal.filter_reason);if(capitalDecision(signal))lines.push(capitalText(signal));}return lines.join(String.fromCharCode(10));}
const touchReadout=document.getElementById('touchReadout');
const touchReadoutButton=document.getElementById('touchReadoutButton');
const touchReadoutText=document.getElementById('touchReadoutText');
const touchSignalChoices=document.getElementById('touchSignalChoices');
function setReadoutOpen(open){
 touchReadout.hidden=!open;
 touchReadoutButton.setAttribute('aria-expanded',String(open));
 if(open){
  touchReadoutButton.disabled=false;
  touchReadout.scrollTop=0;
 }
}
touchReadoutButton.addEventListener('click',()=>setReadoutOpen(touchReadout.hidden));
document.getElementById('closeTouchReadout').addEventListener('click',()=>{
 setReadoutOpen(false);
 touchReadoutButton.focus({preventScroll:true});
});
function flagTag(flag){return flag.leg_length===null?'SEED':(flag.label||flag.type);}
function showTouchReading(index,signal){
 togglePinned(signal);
 touchSelection=index;
 updateTouchReading(index,signal);
 setReadoutOpen(true);
 scheduleDraw();
}
function updateTouchReading(index,signal){
 const b=bars[index];
 const lines=[`O ${number(b.open)} · H ${number(b.high)} · L ${number(b.low)} · C ${number(b.close)}`,hoverText(index)];
 if(signal)lines.push(signalDetails(signal),capitalText(signal));
 touchSignalChoices.replaceChildren();
 touchReadoutText.textContent=lines.join(String.fromCharCode(10));
}
function showSignalChoices(signals){
 touchSelection=null;
 touchSignalChoices.replaceChildren();
 touchReadoutText.textContent='请选择买卖点';
 for(const signal of signals){
  const button=document.createElement('button');
  button.type='button';
  button.textContent=time(bars[signal.index].close_time)+' · '+signal.type+' · '+signal.direction;
  button.addEventListener('click',()=>showTouchReading(signal.index,signal));
  touchSignalChoices.append(button);
 }
 setReadoutOpen(true);
}
canvas.addEventListener('pointermove',e=>{
 if(e.pointerType==='touch'){moveTouch(e);return;}
 if(drag){
  drag.moved=drag.moved||Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>DESKTOP_DRAG_THRESHOLD;
  if(drag.moved)start=drag.start-(e.clientX-drag.x)*count/scaleY.pw;
  draw();
  return;
 }
 if(!bars.length)return;
 const hit=hitSignal(e);
 if(hit!==suppressedSignal)suppressedSignal=null;
 hoveredSignal=hit===suppressedSignal?null:hit;
 hover=barAt(e.clientX);
 infoIndex=hover;
 document.getElementById('info').textContent=hoverText(infoIndex);
 draw();
});
function stop(){drag=null;canvas.style.cursor='grab';}
canvas.addEventListener('pointerup',e=>{
 if(e?.pointerType==='touch')return;
 if(drag&&!drag.moved)togglePinned(drag.hit);
 stop();
 draw();
});
canvas.addEventListener('pointercancel',e=>{if(e.pointerType!=='touch')stop();});
window.addEventListener('pointerup',endTouch,true);
window.addEventListener('pointercancel',endTouch,true);
canvas.addEventListener('lostpointercapture',e=>{
 if(touchPointers.has(e.pointerId))cancelTouchGesture();
});
canvas.addEventListener('pointerleave',e=>{
 if(e?.pointerType==='touch')return;
 hoveredSignal=null;hover=null;suppressedSignal=null;
 draw();
});
document.getElementById('reset').onclick=()=>{start=0;count=bars.length;draw();};document.getElementById('recent').onclick=()=>{count=Math.min(120,bars.length);start=bars.length-count;draw();};window.addEventListener('resize',scheduleDraw);
if(typeof ResizeObserver==='function')new ResizeObserver(scheduleDraw).observe(canvas);
for(const query of [coarsePointer,landscape]){
 if(query?.addEventListener)query.addEventListener('change',updateChartLayout);
 else query?.addListener(updateChartLayout);
}
if(root)updateChartLayout();
draw();
function layerToggle(id,name,toggle){
 document.getElementById(id).onclick=function(){
  const visible=toggle();
  this.textContent=(visible?'隐藏':'显示')+name;
  this.setAttribute('aria-pressed',String(visible));
  if(infoIndex!==null)document.getElementById('info').textContent=hoverText(infoIndex);
  if(touchSelection!==null)updateTouchReading(touchSelection,pinnedSignal);
  draw();
 };
}
layerToggle('toggleMacro','宏观',()=>showMacro=!showMacro);
layerToggle('toggleFallback','试算',()=>showFallback=!showFallback);
layerToggle('toggleQuestion','问号',()=>showQuestion=!showQuestion);
layerToggle('toggleRealtime','即时行',()=>showRealtime=!showRealtime);
document.getElementById('toggleReviewed').onclick=()=>{showReviewed=!showReviewed;const button=document.getElementById('toggleReviewed');button.textContent=showReviewed?'隐藏事后行':'显示事后行';button.setAttribute('aria-pressed',String(showReviewed));draw();};
document.getElementById('toggleObserved').onclick=()=>{showObserved=!showObserved;const button=document.getElementById('toggleObserved');button.textContent=showObserved?'隐藏当时行':'显示当时行';button.setAttribute('aria-pressed',String(showObserved));draw();};
</script></body></html>'''
    return template.replace("__TITLE__", title).replace("__VERSION__", cfg.VERSION).replace("__PAYLOAD__", payload).replace("__BANNER__", banner)


def _review_dataset(bars, flags, meta, old_flags=None, evidence=None, narratives=None, channels=None):
    """规则16展示：压缩只读行情，补齐救援候选引用；不重放或改写逻辑层。"""
    from copy import deepcopy
    from tech_indicators.pa_crypto.flags import candidate
    packed = [[b['open_time'], b['open'], b['high'], b['low'], b['close'], b['close_time']]
              for b in bars]
    points = deepcopy(flags)
    context = evidence or {}
    explicit = context.get('rescue_candidates', {})
    window = meta.get('parameters', {}).get('window', cfg.WINDOW)
    for point in points:
        observation = point.get('shallow_observation')
        if not observation:
            continue
        trigger = observation.get('rescue_trigger_index')
        provided = explicit.get(str(point['index']), explicit.get(point['index']))
        point['rescue_candidate'] = deepcopy(provided) if provided else None
        if trigger is None or provided or trigger >= len(bars):
            continue
        # 只核对既有事件：冻结尾点后窗口内首个同类分形就是进入冻结拒绝分支的候选。
        # 尾点未被反向点接上，否则该尾点不会成为本次救援的尾点；不生成新旗子。
        tail = observation['tail']
        prefix = bars[:trigger + 1]
        for index in range(max(tail['index'] + 1, trigger - window + 1), trigger):
            found = candidate(prefix, index)
            if found and found['type'] == tail['type']:
                point['rescue_candidate'] = {**found, 'confirmation_at': bars[index + 1]['close_time'],
                    'source': '按救援当轮冻结锚点、窗口与候选扫描顺序核对'}
                break
    temporal = {key: deepcopy((channels or {}).get(key) or []) for key in
                ('states', 'states_reviewed', 'state_observations', 'realtime', 'candidate_resolutions',
                 'notices', 'opportunities', 'capital_decisions')}
    return {**temporal, 'symbol': meta.get('symbol', 'ASSET'), 'market': meta.get('market', 'SPOT'),
            'bars': packed, 'flags': points, 'old_flags': deepcopy(old_flags or []),
            'narratives': deepcopy(narratives or []), 'meta': deepcopy(meta)}


def render_v2(bars, flags, meta=None, *, old_flags=None, evidence=None, narratives=None, datasets=None,
              states=None, states_reviewed=None, state_observations=None, realtime=None,
              candidate_resolutions=None, notices=None, opportunities=None, capital_decisions=None):
    """规则16展示：并行审核入口；原render三色带入口保持不动，纯数据派生。"""
    metadata = dict(meta or {})
    channels = dict(states=states, states_reviewed=states_reviewed, state_observations=state_observations,
                    realtime=realtime, candidate_resolutions=candidate_resolutions, notices=notices,
                    opportunities=opportunities, capital_decisions=capital_decisions)
    primary = _review_dataset(bars, flags, metadata, old_flags, evidence, narratives, channels)
    series = [primary]
    for dataset in datasets or []:
        if dataset.get('meta', {}).get('symbol') == primary['symbol']:
            continue
        series.append(_review_dataset(dataset['bars'], dataset['flags'], dataset.get('meta', {}),
                                      dataset.get('old_flags'), dataset.get('evidence'), dataset.get('narratives'), dataset))
    payload = json.dumps({'series': series, 'schema': 'review-lod-v2', 'state_colors': cfg.STATE_COLORS}, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).replace('<', '\\u003c')
    return _REVIEW_TEMPLATE.replace('__REVIEW_PAYLOAD__', payload)


_REVIEW_TEMPLATE = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PA CRYPTO · 结构审核 / Zigzag</title>
<style>
:root{color-scheme:dark;--bg:#0b121a;--panel:#101c28;--line:#253545;--text:#e0eaf2;--dim:#8b9eaf;--up:#69d3bc;--down:#929eea;--gold:#f3c86c}
*{box-sizing:border-box}body{height:100vh;height:100dvh;min-height:760px;display:flex;flex-direction:column;overflow:auto;margin:0;background:var(--bg);color:var(--text);font:13px system-ui,sans-serif}header{padding:22px 28px 16px;border-bottom:1px solid var(--line)}
.eyebrow{font:11px ui-monospace,monospace;color:var(--up);letter-spacing:2px}.heading{display:flex;justify-content:space-between;align-items:center;gap:16px}h1{font-size:23px;letter-spacing:.3px;font-weight:550;margin:8px 0}#summary{color:var(--dim);font:12px ui-monospace,monospace;line-height:1.7}
.toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:16px}button,select{background:#152332;border:1px solid #35495a;color:var(--text);border-radius:5px;padding:8px 12px;font:inherit}button{cursor:pointer}button:hover,button.active{border-color:var(--up);background:#1a343a}button:disabled{opacity:.4;cursor:default}button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--gold);outline-offset:3px}label{display:flex;gap:6px;align-items:center;cursor:pointer;color:#afc0ce;padding:5px}input{accent-color:var(--gold)}.spacer{flex:1}
.legend{display:flex;gap:18px;flex-wrap:wrap;color:var(--dim);font-size:12px;padding:12px 28px 0}.swatch{display:inline-block;width:17px;height:3px;vertical-align:middle;margin-right:6px}.gold{color:var(--gold)}.badge{border:1px solid #3a5365;border-radius:20px;padding:6px 12px;color:#afc0ce;white-space:nowrap;font:11px ui-monospace,monospace}
#chart{display:block;width:100%;flex:1 1 0;height:0;min-height:220px;touch-action:none;cursor:crosshair}#density{display:block;width:100%;height:60px;flex:0 0 60px;touch-action:none;cursor:pointer}#densityLabel{display:flex;justify-content:space-between;padding:0 28px;color:var(--dim);font:11px ui-monospace,monospace}
#details{margin:14px 28px 0;border-top:1px solid var(--line);padding:14px 0;display:grid;grid-template-columns:minmax(230px,1fr) minmax(300px,2fr);gap:12px 24px;flex:0 0 clamp(190px,24vh,300px);min-height:190px;overflow:auto;overscroll-behavior:contain}.detailTitle{font-size:14px;margin-bottom:8px}#temporalDetail,#opportunityDetail,#flagDetail,#barDetail{white-space:pre-wrap;line-height:1.8;color:#aebfce;font:12px/1.8 ui-monospace,monospace}#story{display:none;background:#201f1b;border:1px solid #66563a;margin:14px 28px 0;padding:12px 16px;border-radius:6px;color:#cfbd93;line-height:1.8}#story strong{color:var(--gold)}footer{padding:10px 28px 20px;color:#72889b;font-size:11px;line-height:1.8}
@media(max-width:700px){header{padding:16px}.legend{padding-left:16px}h1{font-size:19px}#details{margin:12px 16px;grid-template-columns:1fr;gap:10px}.spacer{display:none}.badge{font-size:10px}#story{margin:12px 16px}#chart{min-height:220px}}
header,.legend,#story,#densityLabel,footer{flex-shrink:0}
#opportunityDetail:empty{display:none}
#temporalDetail,#opportunityDetail{grid-column:1/-1;border-top:1px solid var(--line);padding-top:10px}
</style></head><body>
<header><div class="eyebrow">PA CRYPTO / STRUCTURE REVIEW</div><div class="heading"><h1 id="title">旗子与腿 · 从整体到细节</h1><span id="lod" class="badge"></span></div><div id="summary"></div>
<div class="toolbar"><select id="symbol" aria-label="切换币种"></select><button id="all">全区</button><button id="lock">死锁区</button><button id="recent">最近90天</button><span class="spacer"></span><label><input id="narrative" type="checkbox">死锁修复叙事</label><label><input id="compare" type="checkbox"><span id="compareLabel">旧版旗子对照</span></label><label><input id="temporal" type="checkbox" checked>三时态</label><label><input id="signals" type="checkbox">买卖点通道</label><label><input id="signalsFar" type="checkbox">远景也显示建议</label><span id="fixtureLabel" class="gold"></span></div><div id="sigLegend" style="display:none;padding:0 24px 10px;font:11.5px system-ui;color:#8b98a8;white-space:nowrap">
<label style="display:inline-flex;cursor:pointer;margin-right:18px"><input type="checkbox" id="fD3" checked style="accent-color:#5bc8e8;vertical-align:-2px"> <span style="color:#5bc8e8">▲ D3 趋势回调买</span></label>
<label style="display:inline-flex;cursor:pointer;margin-right:18px"><input type="checkbox" id="fD4" checked style="accent-color:#e8c97a;vertical-align:-2px"> <span style="color:#e8c97a">◆ D4 三属性叠加</span></label>
<label style="display:inline-flex;cursor:pointer;margin-right:18px"><input type="checkbox" id="fD5" checked style="accent-color:#a98bf0;vertical-align:-2px"> <span style="color:#a98bf0">■ D5 普通突破</span></label>
<span style="color:#7d8996">○ 赢出场 · ✕ 亏出场 · 细线=入场→出场配对 · 空心=未过门卫</span></div></header>
<div class="legend"><span><i class="swatch" style="background:#69d3bc"></i>向上腿</span><span><i class="swatch" style="background:#929eea"></i>向下腿</span><span class="gold"><i class="swatch" style="background:#f3c86c"></i>豁免腿 / 金色端点</span><span>滚轮聚焦 · 拖拽平移 · 点击端点固定详情</span><span>色带：顶部即时 / 底部事后、当时；趋势↑绿、↓红、区间黄、窄区间灰。斜纹=趋势接管、点纹=S6接管、浅虚线=未决。</span></div>
<div id="story"></div><canvas id="chart" aria-label="可缩放Zigzag结构审核图" tabindex="0"></canvas>
<div id="densityLabel"><span>全区密度 / 每100根K · 点击定位</span><span>普通旗子 <span style="color:#f3c86c">＋ 豁免旗子</span></span></div><canvas id="density" aria-label="全区旗子密度与当前视窗"></canvas>
<section id="details" aria-live="polite"><div><div class="detailTitle">当前收盘 / UTC</div><div id="barDetail">移动鼠标查看行情</div></div><div><div class="detailTitle">结构与接纳证据</div><div id="flagDetail">远景看腿，放大后查看端点、腿长与ATR快照。</div></div><div id="temporalDetail"></div><div id="opportunityDetail"></div></section>
<footer>事后结构审核图：端点画在pivot位置，available_at才是实际接纳时刻。蜡烛与细节随缩放渐入；缩放不改变底层旗子。叙事虚线为当时接入证据，非最终在位旗子。原三行状态图由render()继续提供。</footer>
<script>
'use strict';
const DATA=__REVIEW_PAYLOAD__;
const $=id=>document.getElementById(id),cv=$('chart'),ctx=cv.getContext('2d'),dc=$('density'),dx=dc.getContext('2d');
const C={bg:'#0b121a',grid:'#1d2b39',text:'#d8e5ef',dim:'#8398aa',up:'#69d3bc',down:'#929eea',gold:'#f3c86c',old:'#80909e'};
let seriesIndex=0,s,bs,fs,start=0,count=1,hover=null,pinned=null,drag=null,frame=0,hits=[],transform=null,lastStats={},density=[],rtIndex=[],observedIndex=[],reviewedIndex=[],observedRuns=[],resolutionMap=new Map(),noticeIndex=new Map(),signalIndex=new Map(),capitalIndex=new Map(),signalHits=[],temporalVisible=true;
const fmt=(n)=>n===null||n===undefined?'—':Number(n).toLocaleString('en-US',{maximumFractionDigits:5});
const time=t=>t==null?'—':new Date(t).toISOString().slice(0,16).replace('T',' ')+' UTC';
const smooth=(a,b,v)=>{const t=Math.max(0,Math.min(1,(v-a)/(b-a)));return t*t*(3-2*t);};
function layers(n){return {candle:1-smooth(200,800,n),label:1-smooth(650,800,n),detail:1-smooth(200,320,n),width:2.8+.8*(1-smooth(200,800,n))};}
const lower=(arr,index)=>{let l=0,r=arr.length;while(l<r){const m=(l+r)>>1;if(arr[m].index<index)l=m+1;else r=m;}return l;};
function clamp(){count=Math.max(Math.min(12,bs.length),Math.min(bs.length,count));start=Math.max(0,Math.min(bs.length-count,start));}
function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;draw();});}
function size(canvas,h){const w=canvas.clientWidth,dpr=Math.min(3,window.devicePixelRatio||1);if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}const c=canvas.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);return w;}
function bandHeight(){return 2+8*(1-smooth(200,800,count));}
function hasTemporal(){return !!(s&&(s.realtime.length||s.states.length||s.states_reviewed.length||s.state_observations.length));}
function bounds(){const on=hasTemporal()&&$('temporal').checked;return {left:28,right:92,top:on&&s.realtime.length?38:26,bottom:36+(on&&(s.states_reviewed.length||observedRuns.length)?2*Math.max(14,bandHeight()+5)+22:0)};}
function setView(a,n){start=a;count=n;clamp();hover=null;pinned=null;updateInfo(null);schedule();}
function choose(i){seriesIndex=i;s={...DATA.series[i]};bs=s.bars;fs=s.flags;prepareChannels();density=[];for(let a=0;a<bs.length;a+=100)density.push({a,end:Math.min(bs.length,a+100),normal:0,exempt:0});for(const f of fs){const bin=density[Math.floor(f.index/100)];if(bin)bin[f.admission_rule?'exempt':'normal']++;}
 $('title').textContent=`${s.market} ${s.symbol} ${s.meta.interval || s.meta.tf || '4h'} · 旗子与腿`;
 const ex=fs.filter(f=>f.admission_rule==='浅调整豁免').length;
 $('summary').textContent=`${bs.length.toLocaleString()} 根已收盘K / ${fs.length} 旗 / ${ex} 豁免 (${fs.length?(100*ex/fs.length).toFixed(1):0}%) / ${bs.length?time(bs[0][0])+' — '+time(bs[bs.length-1][0]):'无行情'}`;
 document.title=`${s.symbol} · Zigzag结构审核 v3`;
 $('lock').disabled=!s.narratives.length;$('narrative').disabled=!s.narratives.length;
 if(!s.narratives.length)$('narrative').checked=false;
 $('compareLabel').textContent=s.old_flags.length?`旧版 ${s.old_flags.length} 旗对照`:'无旧版对照';$('compare').disabled=!s.old_flags.length;if(!s.old_flags.length)$('compare').checked=false;
 $('temporal').disabled=!hasTemporal();$('temporal').checked=hasTemporal()&&temporalVisible;$('signals').checked=!!s.meta.signals_default&&!!s.opportunities.length;$('signals').disabled=!s.opportunities.length;$('sigLegend').style.display=$('signals').checked?'block':'none';$('signalsFar').checked=false;$('signalsFar').disabled=!s.opportunities.length;$('fixtureLabel').textContent=s.meta.opportunities_fixture?'合成建议展示 · 非真实信号/回测':s.meta.review_label||'';
 setView(s.meta.initial_view?.start||0,s.meta.initial_view?.count||Math.max(1,bs.length));storyText();}
function storyText(){const node=$('story');node.style.display=$('narrative').checked&&s.narratives.length?'block':'none';node.replaceChildren();for(const story of s.narratives){const title=document.createElement('strong');title.textContent=story.title;const p=document.createElement('div');p.textContent=story.description;node.append(title,p);}}
function draw(){if(!s)return;const t0=performance.now(),h=cv.clientHeight,w=size(cv,h),b=bounds(),pw=Math.max(1,w-b.left-b.right),ph=h-b.top-b.bottom;
 ctx.fillStyle=C.bg;ctx.fillRect(0,0,w,h);hits=[];if(!bs.length){ctx.fillStyle=C.dim;ctx.fillText('没有已收盘行情',b.left,60);drawDensity();return;}
 clamp();const a=Math.max(0,Math.floor(start)),z=Math.min(bs.length,Math.ceil(start+count)),lv=layers(count);let lo=Infinity,hi=-Infinity;
 for(let i=a;i<z;i++){lo=Math.min(lo,bs[i][4]+(bs[i][3]-bs[i][4])*lv.candle);hi=Math.max(hi,bs[i][4]+(bs[i][2]-bs[i][4])*lv.candle);}
 const first=Math.max(0,lower(fs,start)-1),last=Math.min(fs.length,lower(fs,start+count)+1);
 const x=i=>b.left+(i-start+.5)*pw/count;
 // 将跨视野边界的腿按边界插值计入价格范围，不把屏幕外极值拉入当前轴。
 for(let j=first+1;j<last;j++){const p=fs[j-1],q=fs[j];for(const edge of [start,start+count])if(p.index<edge&&q.index>edge){const v=p.close+(q.close-p.close)*(edge-p.index)/(q.index-p.index);lo=Math.min(lo,v);hi=Math.max(hi,v);}}
 let span=hi-lo||Math.max(1,Math.abs(hi)*.01);lo-=span*.15;hi+=span*.15;span=hi-lo;const y=v=>b.top+(hi-v)/span*ph;
 transform={x,y,a,z,w,h,left:b.left,pw,ph,lo,hi};
 ctx.font='11px ui-monospace,monospace';ctx.textAlign='left';ctx.fillStyle=C.dim;
 for(let j=0;j<=5;j++){const v=lo+span*j/5,yp=y(v);ctx.strokeStyle=C.grid;ctx.beginPath();ctx.moveTo(b.left,yp);ctx.lineTo(w-b.right,yp);ctx.stroke();ctx.fillText(v.toLocaleString('en-US',{maximumFractionDigits:hi>1000?0:hi>10?2:3}),w-b.right+12,Math.max(b.top+11,Math.min(b.top+ph-6,yp+4)));}
 const tick=Math.max(1,Math.ceil(count/6));for(let i=Math.ceil(a/tick)*tick;i<z;i+=tick){ctx.fillStyle=C.dim;ctx.fillText(new Date(bs[i][0]).toISOString().slice(2,10),Math.max(b.left,x(i)-26),h-13);}
 ctx.save();ctx.beginPath();ctx.rect(b.left,b.top,pw,ph);ctx.clip();
 ctx.strokeStyle='#526e8170';ctx.lineWidth=.85;ctx.beginPath();for(let i=Math.max(0,a-1);i<Math.min(bs.length,z+1);i++){if(i===Math.max(0,a-1))ctx.moveTo(x(i),y(bs[i][4]));else ctx.lineTo(x(i),y(bs[i][4]));}ctx.stroke();
 let candleCount=0;if(lv.candle>0){ctx.globalAlpha=lv.candle*.72;const width=Math.max(.6,Math.min(12,pw/count*.66));for(let i=a;i<z;i++){const row=bs[i],xp=x(i);ctx.fillStyle=ctx.strokeStyle=row[4]>=row[1]?'#478b7c':'#a16673';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(xp,y(row[2]));ctx.lineTo(xp,y(row[3]));ctx.stroke();ctx.fillRect(xp-width/2,Math.min(y(row[1]),y(row[4])),width,Math.max(1,Math.abs(y(row[4])-y(row[1]))));candleCount++;}ctx.globalAlpha=1;}
 if($('compare').checked){ctx.strokeStyle=C.old;ctx.lineWidth=1;ctx.setLineDash([2,4]);for(const f of s.old_flags){if(f.index<start||f.index>=start+count)continue;ctx.beginPath();ctx.arc(x(f.index),y(f.close),7,0,Math.PI*2);ctx.stroke();}ctx.setLineDash([]);}
 let legCount=0;for(let j=first+1;j<last;j++){const p=fs[j-1],q=fs[j];if(q.index<start||p.index>start+count)continue;ctx.strokeStyle=q.admission_rule?C.gold:q.close>p.close?C.up:C.down;ctx.lineWidth=q.admission_rule?lv.width+.6:lv.width;ctx.lineJoin='round';ctx.beginPath();ctx.moveTo(x(p.index),y(p.close));ctx.lineTo(x(q.index),y(q.close));ctx.stroke();legCount++;}
 const boxes=[];function text(label,xp,yp,color,alpha=1,force=false){if(alpha<.015||xp<b.left+5||xp>w-b.right-5)return false;ctx.font='11px ui-monospace,monospace';const tw=ctx.measureText(label).width;const box=[xp-tw/2-5,yp-12,tw+10,17];if(box[0]<b.left||box[0]+box[2]>w-b.right||box[1]<b.top||box[1]+17>b.top+ph)return false;if(!force&&boxes.some(r=>box[0]<r[0]+r[2]&&box[0]+box[2]>r[0]&&box[1]<r[1]+r[3]&&box[1]+box[3]>r[1]))return false;boxes.push(box);ctx.globalAlpha=alpha;ctx.fillStyle='#0b121aeb';ctx.fillRect(...box);ctx.textAlign='center';ctx.fillStyle=color;ctx.fillText(label,xp,yp);ctx.globalAlpha=1;return true;}
 let pointCount=0;for(const goldPass of [true,false])for(let j=first;j<last;j++){const f=fs[j];if(Boolean(f.admission_rule)!==goldPass)continue;if(f.index<start||f.index>=start+count)continue;const xp=x(f.index),yp=y(f.close),gold=f.admission_rule==='浅调整豁免';ctx.globalAlpha=gold?1:.65+.35*lv.label;ctx.fillStyle=gold?C.gold:C.text;ctx.beginPath();ctx.arc(xp,yp,gold?3.2+.9*lv.detail:1.35+2*lv.label,0,Math.PI*2);ctx.fill();ctx.globalAlpha=1;if(gold){ctx.strokeStyle=C.gold+'88';ctx.lineWidth=1;ctx.beginPath();ctx.arc(xp,yp,7,0,Math.PI*2);ctx.stroke();}hits.push({f,x:xp,y:yp});pointCount++;
 const sign=f.type==='H'?-1:1;let label=f.label||f.type;if(f.leg_length===null)label='SEED';text(label,xp,yp+sign*19,gold?C.gold:C.text,lv.label);
 if(lv.detail>.01&&f.atr_snapshot!==null&&f.atr_snapshot!==undefined)text('Δ '+fmt(f.leg_length)+' · ATR '+fmt(f.atr_snapshot),xp,yp+sign*40,gold?C.gold:C.dim,lv.detail);}
 let legLabels=0;for(let j=first+1;j<last;j++){const p=fs[j-1],q=fs[j];if(q.index<start||p.index>start+count)continue;const spanX=Math.abs(x(q.index)-x(p.index));const label='Δ '+fmt(q.leg_length);if(spanX>ctx.measureText(label).width+32&&lv.label>.01){if(text(label,(x(p.index)+x(q.index))/2,(y(p.close)+y(q.close))/2-7,q.admission_rule?C.gold:C.dim,lv.label))legLabels++;}}
 if($('narrative').checked){for(const story of s.narratives){const pts=story.points;ctx.strokeStyle=C.gold;ctx.lineWidth=2.5;ctx.setLineDash([7,5]);ctx.beginPath();pts.forEach((p,i)=>i?ctx.lineTo(x(p.index),y(p.close)):ctx.moveTo(x(p.index),y(p.close)));ctx.stroke();ctx.setLineDash([]);pts.forEach((p,i)=>{if(p.index<start||p.index>=start+count)return;ctx.fillStyle=C.gold;ctx.beginPath();ctx.arc(x(p.index),y(p.close),5,0,Math.PI*2);ctx.fill();if(count>200){const xp=b.left+pw*(.18+i*.31),yp=b.top+22;ctx.strokeStyle=C.gold+'66';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(p.index),y(p.close));ctx.lineTo(xp,yp+8);ctx.stroke();text(`${i+1} ${p.caption}`,xp,yp,C.gold,1,true);}else{text(`${i+1} ${p.caption}`,x(p.index),y(p.close)+(i%2?-58:48),C.gold,1,true);}});}}
 if(hover!==null){const xp=x(hover);ctx.strokeStyle='#d7e8f24a';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(xp,b.top);ctx.lineTo(xp,b.top+ph);ctx.stroke();}
 const selected=pinned||nearestFlag();if(selected){ctx.strokeStyle=C.text;ctx.lineWidth=1;ctx.beginPath();ctx.arc(x(selected.index),y(selected.close),10,0,Math.PI*2);ctx.stroke();}
 ctx.restore();const temporalStats=drawTemporal(x,b,h,a,z);const signalsDrawn=drawOpportunities(x,y,a,z,lv);drawDensity();$('lod').textContent=(count>800?'远景 · 结构':count>=200?'中景 · 腿与标签':'近景 · 蜡烛与证据')+` / ${Math.round(count)} K`;
 lastStats={bandHeight:bandHeight(),temporalRows:temporalStats.rows,signalsDrawn,priceLow:lo,priceHigh:hi,visibleBars:z-a,candles:candleCount,legs:legCount,points:pointCount,legLabels,candleAlpha:lv.candle,drawMs:performance.now()-t0};if(hover!==null)updateInfo(hover);}
function nearestFlag(){if(hover===null||!transform)return null;let best=null,dist=Infinity;for(const hit of hits){const d=Math.abs(hit.x-transform.x(hover));if(d<dist){best=hit.f;dist=d;}}return dist<=28?best:null;}
function updateInfo(index){temporalInfo(index);opportunityInfo(index);if(index===null||!bs[index]){$('barDetail').textContent='移动鼠标查看行情；点击旗子固定详情。';$('flagDetail').textContent='远景看腿，放大后查看端点、腿长与ATR快照。';return;}const b=bs[index];$('barDetail').textContent=`${time(b[0])} / 开盘时间 / #${index}\nO ${fmt(b[1])}   H ${fmt(b[2])}   L ${fmt(b[3])}   C ${fmt(b[4])}`;
 const f=pinned||nearestFlag();if(!f){$('flagDetail').textContent='当前K没有选中旗子。靠近结构端点查看腿与接纳证据。';return;}
 const lines=[`${f.label||f.type} / ${f.type} · ${fmt(f.close)} · #${f.index}`,`腿长 ${fmt(f.leg_length)} / ATR快照 ${fmt(f.atr_snapshot)}`,`pivot ${time(f.pivot_at)}`,`available_at ${time(f.available_at)}${f.admission_rule?' / 救援时刻':''}`];
 if(f.admission_rule){lines.push(`admission_rule：${f.admission_rule}`,`豁免：${(f.exemptions||[]).join(' / ')}`);const o=f.shallow_observation;if(o)lines.push(`横盘 #${o.start_index}—#${o.end_index} / 极差 ${fmt(o.maximum-o.minimum)} / ATR_ref ${fmt(o.atr_ref)}`);const c=f.rescue_candidate;lines.push(c?`当轮冻结同类拒绝候选：${c.type} ${fmt(c.close)} #${c.index}；救援后按普通约束重评`:'具体触发候选未随输入提供，不推测身份');if(c&&c.source)lines.push(c.source);}
 $('flagDetail').textContent=lines.join('\n');}

function signalKey(o){const r=o.opportunity_ref||o;return JSON.stringify([r.available_at,r.type,r.index]);}
function prepareChannels(){
 for(const k of ['states','states_reviewed','state_observations','realtime','candidate_resolutions','notices','opportunities','capital_decisions'])if(!s[k])s[k]=[];
 rtIndex=[];observedIndex=[];reviewedIndex=[];observedRuns=[];resolutionMap=new Map();noticeIndex=new Map();signalIndex=new Map();capitalIndex=new Map();
 for(const r of s.realtime)rtIndex[r.index]=r;
 for(const [id,r] of s.states_reviewed.entries()){const view={...r,view_id:'reviewed#'+id};for(let i=Math.max(0,r.start_index);i<=Math.min(bs.length-1,r.end_index);i++)reviewedIndex[i]=view;}
 if(s.state_observations.length){for(const r of s.state_observations)observedIndex[r.index]=r;}
 else if(s.states.length){const ordered=[...s.states].filter(r=>r.available_at!==undefined).sort((a,b)=>a.available_at-b.available_at);let j=0,active=null;for(let i=0;i<bs.length;i++){while(j<ordered.length&&ordered[j].available_at<=bs[i][5])active=ordered[j++];if(active)observedIndex[i]={type:active.type,confirmed:active.confirmed,available_at:active.available_at,rule:active.rule,source:'states按available_at映射'};}}
 let active=null;for(let i=0;i<bs.length;i++){const r=observedIndex[i];if(!r){active=null;continue;}if(!active||active.type!==r.type||active.confirmed!==r.confirmed){active={...r,start_index:i,end_index:i,view_id:'observed#'+observedRuns.length};observedRuns.push(active);}else active.end_index=i;observedIndex[i]=active;}
 for(const r of s.candidate_resolutions)resolutionMap.set(r.candidate_id,r);
 for(const n of s.notices){if(!noticeIndex.has(n.index))noticeIndex.set(n.index,[]);noticeIndex.get(n.index).push(n);}
 for(const o of s.opportunities){if(!signalIndex.has(o.index))signalIndex.set(o.index,[]);signalIndex.get(o.index).push(o);}
 for(const d of s.capital_decisions)capitalIndex.set(signalKey(d),d);
}
function resolutionFor(seg){return seg?resolutionMap.get(seg.resolution_id):null;}
function outcomeText(r){if(!r)return '';return `${r.outcome} / ${r.trigger_rule||'—'} / resolved=${r.resolved} / resolved_at=${r.resolved_at==null?'未解决':time(r.resolved_at)} / 账本#${r.candidate_id}`;}
function drawTemporal(x,b,h,a,z){const bh=bandHeight();let rows=0;if($('temporal').checked){
 if(s.realtime.length){rows++;for(let i=a;i<z;i++){const r=rtIndex[i];if(!r)continue;const color=r.direction==='long'?DATA.state_colors['趋势↑']:r.direction==='short'?DATA.state_colors['趋势↓']:r.direction==='neutral'?DATA.state_colors['窄区间']:'transparent';const width=transform.pw/count;ctx.fillStyle=color;ctx.globalAlpha=.8;ctx.fillRect(Math.max(b.left,x(i)-width/2),8,Math.max(0,Math.min(b.left+transform.pw,x(i)+width/2)-Math.max(b.left,x(i)-width/2)),bh);if(r.quality==='exhaustion'){ctx.strokeStyle='#e8e1cb';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(i)-width/2,8+bh);ctx.lineTo(x(i)+width/2,8);ctx.stroke();}}ctx.globalAlpha=1;ctx.fillStyle=C.dim;ctx.font='10px system-ui';ctx.textAlign='left';ctx.fillText('即时',transform.w-b.right+10,8+bh);}
 const base=h-b.bottom+12,step=transform.pw/count;
 for(const [series,yp,title,review] of [[s.states_reviewed,base,'事后',true],[observedRuns,base+Math.max(14,bh+5),'当时',false]]){if(!series.length)continue;rows++;const first=lower(series.map(r=>({index:r.end_index})),a);for(let j=first;j<series.length;j++){const seg=series[j];if(seg.start_index>=z)break;const from=Math.max(a,seg.start_index),to=Math.min(z,seg.end_index+1);if(to<=from)continue;const left=Math.max(b.left,x(from)-step/2),width=Math.max(0,Math.min(b.left+transform.pw,x(to)-step/2)-left),r=review?resolutionFor(seg):null;const pending=seg.type==='旗子区间'&&!seg.confirmed&&(!review||seg.resolved!==true);ctx.fillStyle=DATA.state_colors[seg.type]||'transparent';ctx.globalAlpha=pending?.3:.85;ctx.fillRect(left,yp,width,bh);ctx.globalAlpha=1;ctx.strokeStyle='#0b121ab0';ctx.lineWidth=1;
 if(review&&r&&r.outcome==='趋势接管'){for(let xp=left;xp<left+width;xp+=8){ctx.beginPath();ctx.moveTo(xp,yp+bh);ctx.lineTo(Math.min(xp+5,left+width),yp);ctx.stroke();}}
 if(review&&r&&['S6接管','趋势止点收缩归档'].includes(r.outcome)){for(let xp=left+2;xp<left+width;xp+=7){ctx.fillStyle='#0b121ab0';ctx.fillRect(xp,yp+bh/2,2,Math.min(2,bh));}}
 if(pending){ctx.strokeStyle='#f0d38a';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(left,yp+bh);ctx.lineTo(left+width,yp+bh);ctx.stroke();ctx.setLineDash([]);}}
 ctx.fillStyle=C.dim;ctx.font='10px system-ui';ctx.textAlign='left';ctx.fillText(title,transform.w-b.right+10,yp+bh);}
 }
 if(count<320){ctx.globalAlpha=layers(count).detail;ctx.font='11px system-ui';ctx.fillStyle='#e8bd55';for(let i=a;i<z;i++)if(noticeIndex.has(i))ctx.fillText('!',x(i),b.top+12);ctx.globalAlpha=1;}
 return {rows};}
const TYPE_STYLE={'趋势回调买':{c:'#5bc8e8',shape:'tri',lbl:'D3 趋势回调买'},'三属性叠加突破':{c:'#e8c97a',shape:'dia',lbl:'D4 三属性叠加'},'普通突破跟进':{c:'#a98bf0',shape:'sq',lbl:'D5 普通突破'}};
function typeStyle(t){return TYPE_STYLE[t]||{c:'#42c790',shape:'tri',lbl:t};}
function drawMark(xp,yp,size,shape,filled,color){ctx.strokeStyle=ctx.fillStyle=color;ctx.lineWidth=1.8;ctx.beginPath();if(shape==='dia'){ctx.moveTo(xp,yp-size);ctx.lineTo(xp+size,yp);ctx.lineTo(xp,yp+size);ctx.lineTo(xp-size,yp);ctx.lineTo(xp,yp-size);}else if(shape==='sq'){ctx.rect(xp-size*.85,yp-size*.85,size*1.7,size*1.7);}else{ctx.moveTo(xp,yp-size);ctx.lineTo(xp-size*.9,yp+size*.75);ctx.lineTo(xp+size*.9,yp+size*.75);ctx.lineTo(xp,yp-size);}if(filled)ctx.fill();else ctx.stroke();}
function drawOpportunities(x,y,a,z,lv){signalHits=[];if(!$('signals').checked)return 0;const alpha=$('signalsFar').checked?1:lv.detail;if(alpha<=.01)return 0;const showLink=count<=420||$('signalsFar').checked;const TF={'趋势回调买':$('fD3').checked,'三属性叠加突破':$('fD4').checked,'普通突破跟进':$('fD5').checked};ctx.save();ctx.beginPath();ctx.rect(transform.left,transform.y(transform.hi),transform.pw,transform.ph);ctx.clip();ctx.globalAlpha=alpha;let drawn=0,linked=0;
 for(let i=a;i<z;i++){const list=signalIndex.get(i)||[];for(const [slot,o] of list.entries()){if(o.direction!=='多'&&o.context==='observation')continue;if(o.direction==='多'&&TYPE_STYLE[o.type]&&!TF[o.type])continue;const buy=o.direction==='多',st=typeStyle(o.type),d=capitalIndex.get(signalKey(o)),blocked=d&&d.status==='blocked',tr=buy&&o.exit_index!=null&&o.trade_r!=null?{r:o.trade_r,exit_index:o.exit_index,exit_price:o.exit_price,status:o.trade_status,ambiguous:o.ambiguous,entry:o.entry_ref,index:o.index}:null,xp=x(i),yp=y(buy?bs[i][3]:bs[i][2])+(buy?14:-14)+(buy?1:-1)*slot*11,color=blocked?'#8b98a8':(buy?st.c:'#ed7485');
  if(tr&&tr.exit_index!=null&&showLink){const xe=x(tr.exit_index),ye=y(tr.exit_price);ctx.strokeStyle=color;ctx.globalAlpha=alpha*.42;ctx.lineWidth=1.1;ctx.beginPath();ctx.moveTo(xp,yp);ctx.lineTo(xe,ye);ctx.stroke();ctx.globalAlpha=alpha;ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.beginPath();if(tr.r>0){ctx.arc(xe,ye,4.6,0,Math.PI*2);ctx.stroke();}else{ctx.moveTo(xe-4,ye-4);ctx.lineTo(xe+4,ye+4);ctx.moveTo(xe+4,ye-4);ctx.lineTo(xe-4,ye+4);ctx.stroke();}linked++;}
  drawMark(xp,yp,4.3,st.shape,!buy||(o.passed_gate&&!blocked),color);
  if(blocked){ctx.strokeStyle='#8b98a8';ctx.beginPath();ctx.moveTo(xp-5,yp-5);ctx.lineTo(xp+5,yp+5);ctx.moveTo(xp+5,yp-5);ctx.lineTo(xp-5,yp+5);ctx.stroke();}
  signalHits.push({index:i,opportunity:o,trade:tr});drawn++;}}
 ctx.restore();ctx.globalAlpha=1;return drawn;}
function stateDescription(seg){if(!seg)return '未提供';const r=resolutionFor(seg);return `${seg.view_id||'状态'} ${seg.type} / 规则=${seg.rule||'逐根观察'} / #${seg.start_index}—#${seg.end_index} / confirmed=${seg.confirmed} / resolved=${seg.resolved==null?'未提供':seg.resolved}\n  起止 ${bs[seg.start_index]?time(bs[seg.start_index][5]):'—'} — ${bs[seg.end_index]?time(bs[seg.end_index][5]):'—'} / available_at=${time(seg.available_at)}${seg.source?' / '+seg.source:''}${r?' / 结局='+r.outcome:''}`;}
function temporalInfo(index){const node=$('temporalDetail');if(!hasTemporal()&&!s.notices.length&&!s.candidate_resolutions.length){node.textContent='未提供时态数据：仅旗子与腿';return;}if(index===null||!bs[index]){node.textContent='移动到K线查看即时读数、当时/事后状态；近景展开提醒与候选账本。';return;}const rt=rtIndex[index],lines=[];if(rt)lines.push(`即时：${rt.always_in||rt.direction} / direction=${rt.direction} / q=${fmt(rt.close_location)} / 强弱=${rt.close_strength||'—'} / ${rt.quality==='exhaustion'?'当根衰竭':rt.quality||'—'} / available_at=${time(rt.available_at)}`);else lines.push('即时：未提供');lines.push('当时：'+stateDescription(observedIndex[index]),'事后：'+stateDescription(reviewedIndex[index]));if(count<200){for(const n of noticeIndex.get(index)||[])lines.push(`提醒：${n.message} / pivot=${time(n.pivot_at)} / available_at=${time(n.available_at)}`);const linked=resolutionFor(reviewedIndex[index]);for(const r of s.candidate_resolutions){const source=r.source_segment;if(r===linked||source&&source.start_index<=index&&source.end_index>=index)lines.push('账本：'+outcomeText(r));}}node.textContent=lines.join('\n');}
function opportunityInfo(index){const node=$('opportunityDetail');if(!$('signals').checked){node.textContent='';return;}const list=signalIndex.get(index)||[];node.textContent=list.length?list.map(o=>{const d=capitalIndex.get(signalKey(o));return `${s.meta.opportunities_fixture?'【合成fixture，非真实信号/回测】':''}${o.type} / ${o.direction} / index=${o.index}\n  p=${fmt(o.effective_p??o.p)} / E=${fmt(o.E)}R / passed_gate=${o.passed_gate} / available_at=${time(o.available_at)}\n  ${o.reason||'未提供原因'}${o.context?'\n  卖出语境 '+o.context+' / '+(o.dedupe_reason||o.context_reason)+' / 本段同类第 '+o.segment_type_count+' 次':''}${d?'\n  资金 '+d.status+'：'+d.reason:''}${(()=>{const tr=o.direction==='多'&&o.exit_index!=null&&o.trade_r!=null?o:null;return tr?`\n  配对出场：${tr.type}｜入场 ${fmt(tr.entry)}（#${tr.index}）→ 出场 ${fmt(tr.exit_price)}（#${tr.exit_index}）｜${tr.status}｜${fmt(tr.r)}R${tr.ambiguous?'（同根双触保守）':''}`:'';})()}`;}).join('\n'):'此K没有建议；通道已启用，放大到近景查看（或打开远景显示）。';}
function drawDensity(){const h=72,w=size(dc,h),left=28,right=92,pw=Math.max(1,w-left-right);dx.fillStyle=C.bg;dx.fillRect(0,0,w,h);if(!bs.length)return;const max=Math.max(1,...density.map(r=>r.normal+r.exempt));for(const bin of density){const x=left+bin.a/bs.length*pw,bw=(bin.end-bin.a)/bs.length*pw-1;const normal=bin.normal/max*35,ex=bin.exempt/max*35;dx.fillStyle='#476477';dx.fillRect(x,52-normal,Math.max(1,bw),normal);dx.fillStyle=C.gold;dx.fillRect(x,52-normal-ex,Math.max(1,bw),ex);}dx.strokeStyle='#b7cbd7';dx.fillStyle='#b7cbd712';const x=left+start/bs.length*pw,bw=count/bs.length*pw;dx.fillRect(x,9,bw,48);dx.strokeRect(x,9,bw,48);}
cv.addEventListener('wheel',e=>{e.preventDefault();if(!bs.length)return;const r=cv.getBoundingClientRect(),b=bounds(),pw=Math.max(1,r.width-b.left-b.right),f=Math.max(0,Math.min(1,(e.clientX-r.left-b.left)/pw)),anchor=start+f*count;const next=count*Math.exp(Math.max(-1,Math.min(1,e.deltaY*.0015)));count=next;clamp();start=anchor-f*count;clamp();schedule();},{passive:false});
cv.addEventListener('pointerdown',e=>{drag={x:e.clientX,start,moved:false};cv.setPointerCapture(e.pointerId);cv.style.cursor='grabbing';});
cv.addEventListener('pointermove',e=>{if(!bs.length)return;const r=cv.getBoundingClientRect(),b=bounds(),pw=Math.max(1,r.width-b.left-b.right);if(drag){if(Math.abs(e.clientX-drag.x)>3)drag.moved=true;if(drag.moved){start=drag.start-(e.clientX-drag.x)*count/pw;clamp();}}hover=Math.max(0,Math.min(bs.length-1,Math.floor(start+(e.clientX-r.left-b.left)/pw*count)));schedule();updateInfo(hover);});
cv.addEventListener('pointerup',()=>{if(drag&&!drag.moved){const f=nearestFlag();pinned=pinned&&f&&pinned.index===f.index?null:f;updateInfo(hover);}drag=null;cv.style.cursor='crosshair';schedule();});
cv.addEventListener('pointercancel',()=>{drag=null;schedule();});cv.addEventListener('pointerleave',()=>{if(!drag){hover=null;schedule();if(!pinned)updateInfo(null);}});
cv.addEventListener('keydown',e=>{if(e.key==='Escape'){pinned=null;hover=null;updateInfo(null);schedule();}if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();start+=(e.key==='ArrowLeft'?-1:1)*count*.15;clamp();schedule();}if(e.key==='+'||e.key==='-')setView(start+count*(e.key==='+'?.125:-.1667),count*(e.key==='+'?.75:1.3333));});
dc.addEventListener('pointerdown',e=>{if(!bs.length)return;const r=dc.getBoundingClientRect(),fraction=Math.max(0,Math.min(1,(e.clientX-r.left-28)/Math.max(1,r.width-120)));const next=Math.min(count,540);setView(fraction*bs.length-next/2,next);});
dc.addEventListener('pointermove',e=>{const r=dc.getBoundingClientRect(),fraction=Math.max(0,Math.min(.999999,(e.clientX-r.left-28)/Math.max(1,r.width-120))),bin=density[Math.floor(fraction*bs.length/100)];if(bin)dc.title=`#${bin.a}—#${bin.end-1}：普通 ${bin.normal} + 豁免 ${bin.exempt}`;});
$('all').onclick=()=>setView(0,bs.length);$('recent').onclick=()=>setView(Math.max(0,bs.length-540),Math.min(540,bs.length));$('lock').onclick=()=>{const n=s.narratives[0];if(n){const a=Math.min(...n.points.map(p=>p.index)),z=Math.max(...n.points.map(p=>p.index));setView(Math.max(0,a-18),Math.min(bs.length,z-a+50));}};
$('temporal').onchange=()=>{temporalVisible=$('temporal').checked;schedule();};$('signals').onchange=()=>{$('sigLegend').style.display=$('signals').checked?'block':'none';opportunityInfo(hover);schedule();};$('signalsFar').onchange=schedule;for(const id of ['fD3','fD4','fD5'])$(id).onchange=schedule;
$('narrative').onchange=()=>{storyText();if($('narrative').checked&&!s.narratives.some(n=>n.points.some(p=>p.index>=start&&p.index<start+count)))$('lock').onclick();schedule();};$('compare').onchange=schedule;$('symbol').onchange=e=>choose(Number(e.target.value));window.addEventListener('resize',schedule);
DATA.series.forEach((item,i)=>{const option=document.createElement('option');option.value=i;option.textContent=item.symbol;$('symbol').append(option);});choose(0);
// 审核与自动化只读指标；setView仅改变显示窗口，绝不修改payload。
window.reviewChart={getMetrics:()=>({...lastStats,start,count,symbol:s.symbol}),layers,setView,
 focusFlag:index=>{pinned=fs.find(f=>f.index===index)||null;hover=index;updateInfo(index);schedule();}};
</script></body></html>'''
