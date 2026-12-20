from tech_indicators.pa_crypto.backtest import analyze
from crypto_research.pa.backtest import report


def bars(*prices):
    return [{'open_time': i*100, 'close_time': i*100+99, 'high': high, 'low': low,
             'open': 100, 'close': 100} for i, (high, low) in enumerate(prices)]


def signal(index=0, passed=True, typ='趋势回调买', entry=100, stop=90):
    return {'type': typ, 'direction': '多', 'index': index, 'available_at': index*100+99,
            'entry_ref': entry, 'stop': stop, 'target_2r': entry+2*(entry-stop),
            'passed_gate': passed, 'p': .45 if passed else .38}


def test_report_prominent_sample_warning_and_required_tables():
    result=analyze([signal()],bars((100,95),(120,95)))
    content=report({'btc':result,'ar':result},{'btc':'UTC','ar':'UTC'})
    assert '样本量与统计效力警告' in content and '样本不足' in content
    assert '双币 × 买点类型' in content and 'passed_gate=true' in content and 'passed_gate=false' in content
    assert '平均亏损R' in content and 'ambiguous数' in content and 'open数' in content


def test_canvas_selection_lines_card_cancel_zoom_sell_and_read_only(node, frozen):
    """渲染B5：执行实际内联JS，验证过门/不过门、卖出、固定/取消和轴坐标。"""
    import json, re, subprocess
    from crypto_research.pa.render import render
    root=frozen
    doc=json.loads((root/'flags_btc.json').read_text())
    old=(root/'flags_btc.html').read_text()
    payload=json.loads(re.search(r'const DATA=(.*);\nconst bars=',old).group(1))
    page=render(payload['bars'],doc['flags'],doc['meta'],doc['states'],doc['notices'],
                doc['states_reviewed'],doc['state_observations'],doc['candidate_resolutions'],
                doc['view_differences'],doc['realtime'],doc['opportunities'])
    js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const page=fs.readFileSync(0,'utf8'),code=page.match(/<script>([\s\S]*?)<\/script>/)[1];
const events={},nodes={},calls=[],styles={};
const ctx=new Proxy(styles,{get:(o,k)=>k in o?o[k]:(...a)=>calls.push({k,a,color:o.fillStyle}),set:(o,k,v)=>(o[k]=v,true)});
const node=id=>nodes[id]||(nodes[id]={style:{},textContent:'',setAttribute(){},getContext:()=>ctx,setPointerCapture(){},getBoundingClientRect:()=>({width:1200,height:700,left:0,top:100}),addEventListener:(k,f)=>events[k]=f});
const box={document:{getElementById:node},window:{devicePixelRatio:1,addEventListener(){}}};vm.createContext(box);vm.runInContext(code,box);
const q=code=>vm.runInContext(code,box),before=q('JSON.stringify(DATA)');
const point=h=>({clientX:h.x,clientY:h.y+100,pointerId:1});
const lines=()=>calls.filter(c=>c.k==='fillText'&&/^(entry|stop −1R|target \+2R) /.test(c.a[0]));
let hit=q("signalHits.find(h=>h.signal.direction==='多'&&h.signal.passed_gate)");
calls.length=0;events.pointermove(point(hit));assert.equal(q('activeSignal().index'),hit.signal.index);assert.equal(lines().length,3);assert(node('signalCard').textContent.includes('available_at：'));assert(node('signalCard').textContent.includes('当时状态：'));
events.pointerleave();assert.equal(q('activeSignal()'),null);assert.equal(node('signalCard').style.display,'none');
hit=q("signalHits.find(h=>h.signal.direction==='多'&&!h.signal.passed_gate)");events.pointerdown(point(hit));events.pointerup();const selected=q('activeSignal()');
events.pointermove({clientX:200,clientY:500});assert.equal(q('activeSignal().index'),selected.index);
calls.length=0;events.wheel({preventDefault(){},clientX:hit.x,deltaY:-200});assert.equal(lines().length,3);
const stopText=lines().find(c=>c.a[0].startsWith('stop −1R'));assert(Math.abs(stopText.a[2]-(q('scaleY.y(activeSignal().stop)')-4))<1e-9);
events.pointerdown({clientX:600,clientY:300,pointerId:1});events.pointermove({clientX:620,clientY:300});events.pointerup();assert.equal(q('activeSignal().index'),selected.index);
hit=q('signalHits.find(h=>h.signal===activeSignal())');assert(hit);events.pointerdown(point(hit));events.pointerup();assert.equal(q('activeSignal()'),null);
// 再点取消后，同一位置的微移不会立即重新激活。
events.pointermove(point(hit));assert.equal(q('activeSignal()'),null);
q('start=0;count=bars.length;draw()');hit=q("signalHits.find(h=>h.signal.direction!=='多')");calls.length=0;events.pointermove(point(hit));assert(q("activeSignal().direction!=='多'"));assert.equal(lines().length,0);assert(calls.some(c=>c.k==='fillRect'&&c.color==='#ed748538'));assert(node('signalCard').textContent.includes('不适用'));
events.pointerleave();assert.equal(q('activeSignal()'),null);assert.equal(q('JSON.stringify(DATA)'),before);
console.log('实际Canvas脚本交互与输入不可变校验通过');
"""
    result=subprocess.run([node,'-e',js],input=page,text=True,capture_output=True)
    assert result.returncode==0,result.stderr
