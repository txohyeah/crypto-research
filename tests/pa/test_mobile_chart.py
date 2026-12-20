"""Contracts and event behavior of the generated single-coin chart."""
from html.parser import HTMLParser
import re
import shutil
import subprocess

from unittest import SkipTest

from crypto_research.pa.render import _REVIEW_TEMPLATE, render


class ChartHTML(HTMLParser):
    void = {"meta", "link", "br", "hr", "img", "input"}

    def __init__(self, source):
        super().__init__()
        self.stack = []
        self.elements = {}
        self.script = ""
        self.css = ""
        self.feed(source)
        self.close()
        assert not self.stack

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        element_id = attrs.get("id")
        if element_id:
            assert element_id not in self.elements
            self.elements[element_id] = tag, attrs, tuple(self.stack)
        if tag not in self.void:
            self.stack.append((tag, element_id))

    def handle_endtag(self, tag):
        assert self.stack.pop()[0] == tag

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == "script":
            self.script += data
        if self.stack and self.stack[-1][0] == "style":
            self.css += data


def make_chart():
    bars = [
        dict(open=10, high=13, low=9, close=12, open_time=i * 14400000,
             close_time=(i + 1) * 14400000 - 1)
        for i in range(180)
    ]
    signal = dict(index=90, available_at=bars[90]["close_time"], direction="多",
                  passed_gate=True, E=1, p=0.6, entry_ref=12, stop=9, target_2r=18,
                  type="测试买点", reason="测试理由")
    flag = dict(index=40, type="H", close=12, label="HH", pivot_at=bars[40]["close_time"])
    macro = dict(flag, label="LH", available_at=bars[65]["close_time"], available_index=65, lag=25)
    low = dict(index=120, type="L", close=10, label="LL", pivot_at=bars[120]["close_time"])
    fallback = dict(low, micro_available_at=bars[121]["close_time"], shown_at=bars[125]["close_time"])
    question = dict(index=179, type="H", label="LH?", close=12, pivot_at=bars[179]["close_time"],
                    anchor_is_trial=True, anchor_index=120, anchor_type="L", anchor_close=10,
                    reference_index=40, reference_type="H", reference_close=12,
                    shown_at=bars[179]["close_time"], as_of_at=bars[179]["close_time"])
    preview = dict(trial_label="HL", trial_eligible=True, trial_since=126,
                   hl_official=0, hl_trial=2, question=question, as_of_at=question["as_of_at"])
    return ChartHTML(render(bars, [flag, low], {"market_label": "SOL/USDT", "data_cutoff": 0},
                            macro_points=[macro], macro_fallback=fallback, macro_preview=preview,
                            opportunities=[signal, {**signal, "type": "第二买点"}]))


def declarations(css, selector):
    rule = re.search(r"(?:^|[{}])\s*" + re.escape(selector) + r"\s*\{([^{}]*)\}", css)
    assert rule, selector
    return [tuple(part.strip().split(":", 1)) for part in rule[1].split(";") if ":" in part]


def test_single_coin_markup_and_css():
    chart = make_chart()
    assert chart.elements["chartShell"][0] == "section"
    for element in ("chart", "fullscreenButton", "toggleRealtime", "toggleReviewed",
                    "toggleObserved", "toggleMacro", "toggleFallback", "toggleQuestion",
                    "signalCard", "info", "touchReadout"):
        assert ("section", "chartShell") in chart.elements[element][2]
    for element in ("toggleMacro", "toggleFallback", "toggleQuestion"):
        assert chart.elements[element][1]["aria-pressed"] == "true"
    assert chart.elements["chart"][0] == "canvas"
    tag, attrs, _ = chart.elements["fullscreenButton"]
    assert tag == "button" and attrs["aria-controls"] == "chartShell"
    assert attrs["aria-pressed"] == "false"
    desktop = dict(declarations(chart.css, "#chart"))
    assert desktop["height"] == "72vh" and desktop["min-height"] == "360px"
    assert desktop["touch-action"] == "none"
    fallback = declarations(chart.css, "#chartShell.chartCssFullscreen")
    assert dict(fallback)["position"] == "fixed" and dict(fallback)["inset"] == "0"
    assert [value for name, value in fallback if name == "height"] == ["100vh", "100svh"]
    assert dict(declarations(chart.css, ".chartFullscreen body"))["overflow"] == "hidden"
    assert dict(declarations(chart.css, ".chartFullscreen body>header,.chartFullscreen body>footer"))["display"] == "none"
    assert [value for name, value in declarations(chart.css, ".mobileChart #chart") if name == "height"] == [
        "clamp(300px,58vh,560px)", "clamp(300px,58svh,560px)",
    ]
    assert "chartShell" not in _REVIEW_TEMPLATE


EVENT_CONTRACT = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(0, 'utf8');
function setup(mobile, script=source) {
 const nodes = new Map(), classes = new Set(), frames = [], labels=[];
 let focused, scroll;
 function target() {
  return {handlers: {}, style: {}, attrs: {}, children: [],
   addEventListener(name, fn) { this.handlers[name] = fn; },
   setAttribute(name, value) { this.attrs[name] = value; },
   focus() { focused = this; },
   append(child) { this.children.push(child); },
   replaceChildren() { this.children = []; },
   classList: {toggle(name, active) { if (active) classes.add(name); else classes.delete(name); }}
  };
 }
 const node = id => {
  if (!nodes.has(id)) nodes.set(id, target());
  return nodes.get(id);
 };
 const doc = Object.assign(target(), {
  getElementById: node, createElement: target, documentElement: target(),
  exitFullscreen() { this.fullscreenElement = null; this.handlers.fullscreenchange(); }
 });
 const window = Object.assign(target(), {
  devicePixelRatio: 2, scrollX: 0, scrollY: 175,
  scrollTo(x, y) { scroll = [x, y]; },
 });
 const canvas = node('chart');
 canvas.getBoundingClientRect = () => ({width: 844, height: mobile ? 280 : 518, left: 0, top: 0});
 canvas.setPointerCapture = () => {};
 canvas.getContext = () => new Proxy({measureText: s => ({width: s.length * 7}),
  fillText(s) { labels.push(s); }}, {
  get(obj, prop) { return obj[prop] ?? (() => {}); }
 });
 const context = vm.createContext({
  document: doc, window,
  matchMedia: q => ({matches: q.includes('landscape') || mobile, addEventListener() {}}),
  requestAnimationFrame: cb => frames.push(cb),
 });
 vm.runInContext(script, context);
 const read = expression => vm.runInContext(expression, context);
 const flush = () => { while (frames.length) frames.shift()(); };
 const click = id => node(id).handlers.click({currentTarget: node(id)});
 const pointer = (type, id, x, y = 100, pointerType = 'touch') => {
  const event = {type, pointerId: id, clientX: x, clientY: y, pointerType};
  if (window.handlers[type]) window.handlers[type](event);
  if (canvas.handlers[type]) canvas.handlers[type](event);
 };
 return {node, doc, classes, click, pointer, read, flush, canvas, labels,
         focus: () => focused, scroll: () => scroll};
}
async function run() {
 const desktop = setup(false);
 assert.equal(desktop.node('officialCount').textContent, '1 个宏观点');
 assert.match(desktop.node('trialStatus').textContent, /试算 HL/);
 assert.match(desktop.node('questionStatus').textContent, /问号 LH\?/);
 assert.match(desktop.node('hlStatus').textContent, /正式 0 · 含临时 2/);
 assert.match(desktop.node('legend').textContent, /C20-2/);
 assert.match(desktop.read('hoverText(40)'), /宏观 LH.*UTC.*价格 12.*正式确认.*UTC.*滞后 25 根/);
 assert.match(desktop.read('hoverText(120)'), /截至最新帧.*宏观 HL（试算）.*极值时间.*UTC.*价格 10.*来源可用时间.*UTC.*首次显示时间.*UTC.*试算生效.*不计入正式序列/);
 assert.match(desktop.read('hoverText(179)'), /截至最新帧.*宏观 LH\?.*价格 12.*试算锚 #120.*同类基准 #40.*首次显示时间.*仅观察，不计入/);
 assert.doesNotMatch(desktop.read('hoverText(125)'), /截至最新帧/);
 assert.match(desktop.node('legend').textContent, /浅色虚线方框.*仅观察，不计入/);
 assert.match(desktop.node('legend').textContent, /青色虚线菱形/);
 desktop.node('toggleFallback').onclick();
 assert.doesNotMatch(desktop.read('hoverText(120)'), /试算/);
 assert.match(desktop.read('hoverText(40)'), /宏观 LH/);
 const probe = setup(true);
 probe.read('showTouchReading(40,null)');
 assert.match(probe.node('touchReadoutText').textContent, /宏观 LH/);
 probe.node('toggleMacro').onclick();
 assert.doesNotMatch(probe.node('touchReadoutText').textContent, /宏观 LH/);
 assert.equal(probe.node('toggleMacro').textContent, '显示宏观');
 probe.read('showTouchReading(120,null)');
 assert.match(probe.node('touchReadoutText').textContent, /截至最新帧.*试算.*首次显示时间/);
 probe.node('toggleFallback').onclick();
 assert.equal(probe.node('toggleFallback').textContent, '显示试算');
 assert.doesNotMatch(probe.node('touchReadoutText').textContent, /试算/);
 probe.node('toggleFallback').onclick();
 assert.match(probe.node('touchReadoutText').textContent, /宏观 HL（试算）/);
 probe.read('showTouchReading(179,null)');
 assert.match(probe.node('touchReadoutText').textContent, /宏观 LH\?.*仅观察，不计入/);
 probe.node('toggleQuestion').onclick();
 assert.equal(probe.node('toggleQuestion').textContent, '显示问号');
 assert.doesNotMatch(probe.node('touchReadoutText').textContent, /宏观 LH\?/);
 for(const mobile of [false,true]){
  const ui=setup(mobile), original=ui.read('JSON.stringify(DATA)');
  const buttons=['toggleMacro','toggleFallback','toggleQuestion'];
  for(let mask=0;mask<8;mask++){
   buttons.forEach((id,i)=>{
    if(ui.read(['showMacro','showFallback','showQuestion'][i])!==Boolean(mask&(1<<i)))ui.node(id).onclick();
   });
   ui.labels.length=0;
   ui.read('draw()');
   ['宏观 LH','宏观 HL（试算）','宏观 LH?'].forEach((label,i)=>{
    assert.equal(ui.labels.includes(label),Boolean(mask&(1<<i)),label+' '+mask);
   });
   assert.ok(ui.labels.includes('HH')&&ui.labels.includes('LL'));
   assert.equal(ui.read('JSON.stringify(DATA)'),original);
   assert.match(ui.node('hlStatus').textContent,/正式 0 · 含临时 2/);
  }
  ui.read('question.close=50;draw()');
  assert.ok(ui.read('scaleY.y(50)>=scaleY.top'));
  ui.read('question.index=120');
  assert.equal(ui.read('questionAt(120)'),false);
  ui.read('fallback.index=40');
  assert.equal(ui.read('fallbackAt(40)'),false);
 }
 const old=setup(false,source.replace(/const DATA=(.*);/,(_,json)=>{
  const data=JSON.parse(json);
  delete data.macro_preview;
  return 'const DATA='+JSON.stringify(data)+';';
 }));
 assert.match(old.read('hoverText(120)'),/待确认低（仅展示）/);
 assert.doesNotMatch(old.read('hoverText(120)'),/试算生效/);
 assert.equal(desktop.read('DESKTOP_DRAG_THRESHOLD'), 4);
 assert.equal(desktop.read('TOUCH_DRAG_THRESHOLD'), 8);
 assert.equal(desktop.read('scaleY.compact'), false);
 assert.equal(desktop.read('scaleY.priceEnd'), 518 - 151);
 const mouse = (type, x, y) => desktop.pointer(type, 41, x, y, 'mouse');
 mouse('pointermove', 250);
 assert.match(desktop.node('info').textContent, /事后/);
 assert.doesNotMatch(desktop.node('info').textContent, /^O /);
 const center = 408;
 desktop.canvas.handlers.wheel({clientX: center, deltaY: -300, preventDefault() {}});
 assert.ok(Math.abs(desktop.read('count') - 180 * Math.exp(-300 * 0.0015)) < 1e-9);
 assert.ok(Math.abs(desktop.read('start+plotFraction(408)*count') - 90) < 1e-9);
 const start = desktop.read('start');
 mouse('pointerdown', 250);
 mouse('pointermove', 255);
 assert.ok(desktop.read('start') < start);
 mouse('pointerup', 255);
 assert.equal(desktop.read('touchPointers.size'), 0);
 const desktopHit = desktop.read('signalHits[0]');
 mouse('pointerdown', desktopHit.x, desktopHit.y);
 mouse('pointerup', desktopHit.x, desktopHit.y);
 assert.equal(desktop.read('pinnedSignal.type'), desktopHit.signal.type);
 mouse('pointerdown', desktopHit.x, desktopHit.y);
 mouse('pointerup', desktopHit.x, desktopHit.y);
 assert.equal(desktop.read('pinnedSignal'), null);
 for (const id of ['toggleMacro', 'toggleRealtime', 'toggleReviewed', 'toggleObserved']) {
  desktop.node(id).onclick();
  assert.equal(desktop.node(id).attrs['aria-pressed'], 'false');
  desktop.node(id).onclick();
  assert.equal(desktop.node(id).attrs['aria-pressed'], 'true');
 }
 desktop.node('recent').onclick();
 assert.equal(desktop.read('start'), 60);
 assert.equal(desktop.read('count'), 120);
 desktop.node('reset').onclick();
 assert.equal(desktop.read('start'), 0);
 assert.equal(desktop.read('count'), 180);

 const mobile = setup(true);
 assert.equal(mobile.read('scaleY.compact'), true);
 assert.equal(mobile.read('scaleY.bandHeight'), 8);
 await mobile.click('fullscreenShortcut');
 assert.equal(mobile.read('fullscreenMode'), 'css');
 assert.ok(mobile.classes.has('chartCssFullscreen'));
 assert.equal(mobile.node('fullscreenButton').attrs['aria-pressed'], 'true');
 mobile.doc.handlers.keydown({key: 'Escape', preventDefault() {}});
 mobile.flush();
 assert.equal(mobile.read('fullscreenMode'), null);
 assert.equal(mobile.focus(), mobile.node('fullscreenShortcut'));
 assert.deepEqual(mobile.scroll(), [0, 175]);

 mobile.doc.fullscreenEnabled = true;
 mobile.node('chartShell').requestFullscreen = () => Promise.reject(new Error('denied'));
 await mobile.click('fullscreenButton');
 assert.equal(mobile.read('fullscreenMode'), 'css');
 await mobile.click('fullscreenButton');
 mobile.node('chartShell').requestFullscreen = async () => {
  mobile.doc.fullscreenElement = mobile.node('chartShell');
  mobile.doc.handlers.fullscreenchange();
 };
 await mobile.click('fullscreenButton');
 assert.equal(mobile.read('fullscreenMode'), 'native');
 mobile.doc.exitFullscreen();
 assert.equal(mobile.read('fullscreenMode'), null);

 const touch = mobile.pointer;
 const cluster = mobile.read('signalHits.find(hit=>hit.signals)');
 touch('pointerdown', 1, cluster.x, cluster.y);
 touch('pointerup', 1, cluster.x, cluster.y);
 assert.equal(mobile.node('touchSignalChoices').children.length, 2);
 mobile.node('touchSignalChoices').children[1].handlers.click();
 assert.equal(mobile.read('pinnedSignal.type'), '第二买点');
 assert.match(mobile.node('touchReadoutText').textContent, /入场参考/);
 mobile.flush();

 touch('pointerdown', 1, 400);
 touch('pointerdown', 2, 420);
 const anchor = mobile.read('start+plotFraction(410)*count');
 touch('pointermove', 1, 260);
 touch('pointermove', 2, 560);
 assert.equal(mobile.read('count'), 12);
 assert.ok(Math.abs(mobile.read('start+plotFraction(410)*count') - anchor) < 1e-9);
 touch('pointermove', 1, 300);
 touch('pointermove', 2, 600);
 assert.ok(Math.abs(mobile.read('start+plotFraction(450)*count') - anchor) < 1e-9);
 const pinchedStart = mobile.read('start');
 touch('pointerup', 2, 600);
 touch('pointermove', 1, 800);
 touch('pointerup', 1, 800);
 assert.equal(mobile.read('start'), pinchedStart);
 assert.equal(mobile.read('pinnedSignal.type'), '第二买点');
 touch('pointerdown', 3, 300);
 touch('pointermove', 3, 305);
 assert.equal(mobile.read('start'), pinchedStart);
 touch('pointerup', 3, 305);
 assert.match(mobile.node('touchReadoutText').textContent, /^O 10 · H 13 · L 9 · C 12/);
 assert.equal(mobile.node('info').textContent, undefined);
 touch('pointerdown', 4, 300);
 touch('pointermove', 4, 20000);
 touch('pointerup', 4, 20000);
 assert.equal(mobile.read('start'), 0);
}
run().catch(error => {console.error(error); process.exitCode = 1;});
"""


def test_generated_fullscreen_and_pointer_contract():
    chart = make_chart()
    node = shutil.which("node")
    if not node:
        raise SkipTest("Node is required to execute the generated script")
    result = subprocess.run([node, "-e", EVENT_CONTRACT], input=chart.script, text=True,
                            capture_output=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
