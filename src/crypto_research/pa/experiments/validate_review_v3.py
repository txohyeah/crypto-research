"""渲染交付：只读核验逻辑层与源数据，记录真实JS测试和浏览器限制。"""
import argparse
from ._evidence import code_hashes, required_json
from ..paths import ROOT, OUT as PA_OUT
import hashlib,json,re,subprocess

def digest(content):return hashlib.sha256(content).hexdigest()

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    current_code = code_hashes()
    unchanged = {}
    source=required_json(PA_OUT / 'flags_v03/review_v3_btc_sources.json')
    assert all(digest((ROOT/p).read_bytes())==h for p,h in source['sources'].items())
    page=(PA_OUT / 'flags_v03/review_v3_btc.html').read_text()
    script=re.search(r'<script>([\s\S]*)</script>',page).group(1)
    checked=subprocess.run(['node','--check'],input=script,text=True,capture_output=True);assert checked.returncode==0,checked.stderr
    payload=json.loads(re.search(r'const DATA=(.*);\nconst \$=',page).group(1))
    for series in payload['series']:
        doc=json.loads((ROOT/series['meta']['source']).read_text())
        original=[{k:v for k,v in f.items() if k!='rescue_candidate'} for f in series['flags']]
        assert original==doc['flags'],series['symbol']
        assert series['bars']==[[b['open_time'],b['open'],b['high'],b['low'],b['close'],b['close_time']] for b in doc['bars']]
    btc=next(d for d in payload['series'] if d['symbol']=='BTCUSDT')
    rescued=next(f for f in btc['flags'] if f['index']==481)
    assert rescued['rescue_candidate']['index']==482
    btc_doc=json.loads((ROOT/btc['meta']['source']).read_text())
    candidate_audit=[r for r in btc_doc['rejections'] if r['trigger_index']==494 and r['candidate']['index']==482]
    assert any('时间约束' in r['reasons'] for r in candidate_audit)
    cases=required_json(PA_OUT / 'flags_v03/review_v3_interactions.json')
    assert all(c['passed'] for c in cases['cases'].values())
    regression=required_json(PA_OUT / 'flags_v03/review_temporal_regression.json')
    assert all(r['exit_code']==0 for r in regression.values())
    assert '20/20' in (PA_OUT / 'flags_v03/review_v3_render_tests.log').read_text()
    old_tests={}
    temporal=required_json(PA_OUT / 'flags_v03/review_temporal_cases.json')
    assert all(r['passed'] for r in temporal['cases'].values())
    assert '13/13' in (PA_OUT / 'flags_v03/review_temporal_tests.log').read_text()
    for series in payload['series']:
        doc=json.loads((ROOT/series['meta']['source']).read_text())
        for key in ('states','states_reviewed','state_observations','candidate_resolutions','notices'):
            assert series[key]==doc.get(key,[])
        assert series['opportunities']==series['capital_decisions']==[]
        for row,original in zip(series['realtime'],doc.get('realtime',[])):
            assert all(original[k]==v for k,v in row.items())
        assert len(series['realtime'])==len(doc.get('realtime',[]))
    assert current_code == code_hashes()
    proof={'current_code_sha256':current_code,
           'history':{'7267f03':'原源码未验证','a201d79':'原测试文件未验证','counts':'历史参考值'},
           'scope':'样张生成纯渲染，未运行Engine/StateEngine/SignalEngine或改写输入；回归测试单独执行',
           'logic_unchanged_sha256':unchanged,'old_tests_unchanged_sha256':old_tests,
           'sources':source,'payload_flags_and_bars_exact':True,'node_syntax_passed':True,'btc_candidate_audit':candidate_audit,
           'regression':regression,'test_counts':{'old':218,'new':13,'total':231},'temporal_cases':temporal['cases'],'real_opportunities_attached':False,
           'interaction_cases':cases['cases'],'canvas_stub_timing_ms':cases['canvas_stub_timing_ms'],
           'browser_verification':{'passed':False,'reason':'本脚本未执行浏览器目检'}}
    (PA_OUT / 'flags_v03/review_v3_validation.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    print('输入、页面和交互记录核验完成，旧源码与旧测试逐字对照及浏览器目检未验证。')


if __name__ == "__main__":
    main()
