from pathlib import Path
from tech_indicators.pa_crypto.capital import annotate_sell_context


def data(count=5, changes=None):
    bars=[{'open_time':i*100,'close_time':i*100+99,'open':100,'close':100,'high':105,'low':95} for i in range(count)]
    for i,values in (changes or {}).items():bars[i].update(values)
    realtime=[{'index':i,'available_at':b['close_time'],'direction':'long'} for i,b in enumerate(bars)]
    return bars,realtime,[10]*count


def signal(index, stop=90, typ='趋势回调买', entry=100, passed=True):
    return {'type':typ,'direction':'多','index':index,'available_at':index*100+99,
            'entry_ref':entry,'stop':stop,'target_2r':entry+2*(entry-stop),'passed_gate':passed,
            'p':.45 if passed else .38,'evidence':{'atr100':10}}


def sale(i, typ='LH反抽减仓提示'):
    return dict(signal(i),type=typ,direction='减仓',stop=None,target_2r=None,p=None,E=None,reason='原文',passed_gate=False)


def trade(start,end,typ='趋势回调买'):
    return dict(index=start,exit_index=end,type=typ,available_at=start*100+99)


def annotate(ops,trades,n=20):
    return annotate_sell_context(ops,{'trades':trades},n-1)[0]


def test_renderer_hides_observations_but_retains_hover_and_immutable_payload(node, tmp_path):
    import subprocess
    from crypto_research.pa.render import render_v2
    b,_,_=data(20)
    ops=annotate([sale(3),sale(4),sale(15)],[trade(2,6)])
    page=render_v2(b,[],{'symbol':'TEST','signals_default':True},opportunities=ops)
    root = Path(__file__).parent
    driver="""
const fs=require('fs');
const bootstrap=fs.readFileSync(process.argv[1]+'/review_canvas_harness.js','utf8').split("record('far_structure'")[0];
process.argv[2]=process.argv[2];
eval(bootstrap+String.raw`
const before=run('JSON.stringify(DATA.series)');
assert($('signals').checked);assert.equal(metric().signalsDrawn,1);
api.focusFlag(4);flush();assert($('opportunityDetail').textContent.includes('observation'));
assert($('opportunityDetail').textContent.includes('同段同类重复'));
assert($('opportunityDetail').textContent.includes('本段同类第 2 次'));
assert.equal(run('JSON.stringify(DATA.series)'),before);
`);
"""
    path=tmp_path/'chart.html';path.write_text(page)
    r=subprocess.run([node,'-e',driver,str(root),str(path)],capture_output=True,text=True)
    assert r.returncode==0,r.stderr
