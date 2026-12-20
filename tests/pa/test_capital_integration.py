import json
import re
from tech_indicators.pa_crypto.backtest import capital_analyze, frozen_atrs
from crypto_research.pa.backtest import frozen_input


def test_gray_blocked_markers_and_allowed_reference_lines_read_only(node, frozen):
    import subprocess
    from crypto_research.pa.render import render
    root=frozen;doc,b=frozen_input(root,'btc')
    c=capital_analyze(doc['opportunities'],b,doc['realtime'],frozen_atrs(doc['opportunities'],len(b)))
    page=render(b,doc['flags'],doc['meta'],doc['states'],doc['notices'],doc['states_reviewed'],
                doc['state_observations'],doc['candidate_resolutions'],doc['view_differences'],
                doc['realtime'],doc['opportunities'],c['capital_decisions'])
    payload=json.loads(re.search(r'const DATA=(.*);\nconst bars=',page).group(1))
    assert payload['opportunities']==doc['opportunities'] and payload['capital_decisions']==c['capital_decisions']
    js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(0,'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];const nodes={},events={},calls=[],styles={};
const ctx=new Proxy(styles,{get:(o,k)=>k in o?o[k]:(...a)=>calls.push({k,a,color:o.fillStyle}),set:(o,k,v)=>(o[k]=v,true)});
const node=id=>nodes[id]||(nodes[id]={style:{},textContent:'',setAttribute(){},getContext:()=>ctx,setPointerCapture(){},getBoundingClientRect:()=>({width:1200,height:700,left:0,top:100}),addEventListener:(k,f)=>events[k]=f});
const box={document:{getElementById:node},window:{devicePixelRatio:1,addEventListener(){}}};vm.createContext(box);vm.runInContext(code,box);const q=c=>vm.runInContext(c,box),before=q('JSON.stringify(DATA)');
assert(calls.some(c=>(c.k==='fill'||c.k==='stroke')&&c.color==='#8b98a8'));
let hit=q('signalHits.find(h=>isBlocked(h.signal))');calls.length=0;events.pointermove({clientX:hit.x,clientY:hit.y+100});assert(node('signalCard').textContent.includes('资金口径B：拦截'));assert(!calls.some(c=>c.k==='fillText'&&/^stop −1R /.test(c.a[0])));
events.pointerleave();hit=q("signalHits.find(h=>h.signal.direction==='多'&&!isBlocked(h.signal))");calls.length=0;events.pointermove({clientX:hit.x,clientY:hit.y+100});assert(calls.some(c=>c.k==='fillText'&&/^stop −1R /.test(c.a[0])));assert(node('signalCard').textContent.includes('资金口径B：放行'));assert.equal(q('JSON.stringify(DATA)'),before);
"""
    result=subprocess.run([node,'-e',js],input=page,text=True,capture_output=True)
    assert result.returncode==0,result.stderr


def test_frozen_pair_rejects_mismatch(frozen):
    import pytest

    for coin in ("btc", "ar"):
        doc, bars = frozen_input(frozen, coin)
        assert len(bars) == 540
        path = frozen / f"flags_{coin}.json"
        doc["meta"]["data_cutoff"] += 1
        path.write_text(json.dumps(doc))
        with pytest.raises(ValueError, match="截止时间"):
            frozen_input(frozen, coin)
        doc["opportunities"].pop()
        path.write_text(json.dumps(doc))
        with pytest.raises(ValueError, match="不同源"):
            frozen_input(frozen, coin)
