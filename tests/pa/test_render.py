"""LOD审核器结构与真实内联JS交互测试；Canvas替身不代表浏览器像素验收。"""
import hashlib, json, re
from copy import deepcopy
from crypto_research.pa.render import render_v2


def sample():
    bs=[dict(open_time=i*14400000,close_time=(i+1)*14400000-1,open=10+i,high=12+i,low=9+i,close=11+i) for i in range(3)]
    fs=[dict(index=1,type='H',label=None,close=12,pivot_at=bs[1]['close_time'],available_at=bs[2]['close_time'],leg_length=None,atr_snapshot=None)]
    return bs,fs


def data(page):return json.loads(re.search(r'const DATA=(.*);\nconst \$=',page).group(1))


def test_legacy_render_snapshot():
    from crypto_research.pa.render import render
    page = render(*sample(), {"market_label": "测试"})
    assert hashlib.sha256(page.encode()).hexdigest() == "13285b4d81edbe3fb4a650702f81823dde0e19ed1aab789c402a48769af3c344"


def test_legacy_preview_is_optional_and_separate():
    from crypto_research.pa.render import render
    bs,fs=sample()
    fallback=dict(fs[0],shown_at=bs[-1]['close_time'],micro_available_at=bs[-1]['close_time'])
    preview=dict(trial_label=None,trial_eligible=False,trial_since=None,
                 hl_official=0,hl_trial=0,question=None,as_of_at=bs[-1]['close_time'])
    before=deepcopy((bs,fs,fallback,preview))
    for value in (None,preview):
        page=render(bs,fs,{'market_label':'测试','data_cutoff':bs[-1]['close_time']},
                    macro_fallback=fallback,macro_preview=value)
        payload=json.loads(re.search(r'const DATA=(.*);\nconst bars=',page).group(1))
        assert payload['macro_preview']==value and payload['macro_fallback']==fallback
        assert payload['macro_points']==[] and payload['flags']==fs
        assert all(page.count(f'id="toggle{name}" aria-pressed="true">隐藏{label}')==1
                   for name,label in [('Macro','宏观'),('Fallback','试算'),('Question','问号')])
    assert (bs,fs,fallback,preview)==before


def test_legacy_banner_freshness():
    from crypto_research.pa.render import render
    bs=[dict(close=100+i, close_time=(i+1)*14400000-1) for i in range(10)]
    meta={'market_label':'测试','symbol':'BTCUSDT'}
    realtime=[{'direction':'short','quality':'ordinary'}]
    o={'index':3,'available_at':bs[3]['close_time'],'direction':'多','rule':'D5',
       'type':'普通突破跟进','passed_gate':False,'E':0.14,'entry_ref':100,
       'stop':95,'target_2r':110,'state_snapshot':{'type':'趋势↓'},'reason':'原因'}
    def banner(opportunities):
        page=render(bs,[],meta,realtime=realtime,opportunities=opportunities)
        return page.split('<div id="signalBanner">',1)[1].split('<p>滚轮缩放',1)[0]
    fresh=banner([o])
    assert '当前 空头·维持｜109.00' in fresh and '做多 BTC · D5 普通突破跟进' in fresh
    assert 'class="bannerItem"' in fresh and '6 根前' in fresh
    o['index']=2
    stale=banner([o])
    assert '当前 空头·维持' in stale and '最近买点：做多 · D5 普通突破跟进' in stale
    assert '7 根前' in stale and 'class="bannerItem"' not in stale
    empty=banner([])
    assert '当前 空头·维持' in empty and '本图无买点记录' in empty


def sell_banner(index=9, **context):
    from crypto_research.pa.render import render
    bs=[dict(close=100+i, close_time=(i+1)*14400000-1) for i in range(10)]
    meta={'market_label':'测试','symbol':'BTCUSDT'}
    o={'index':index,'available_at':bs[index]['close_time'],'direction':'减仓',
       'rule':'D7','type':'LH反抽减仓提示','passed_gate':False,'E':None,'entry_ref':100,
       'stop':None,'target_2r':None,'state_snapshot':{'type':'趋势↓'},'reason':'原因',
       **context}
    page=render(bs,[],meta,opportunities=[o])
    return page.split('<div id="signalBanner">',1)[1].split('<p>滚轮缩放',1)[0]


def test_legacy_banner_sell_wording():
    banner=sell_banner(context='operation')
    assert '卖出提示·买入门卫不适用' in banner
    assert '触发收盘 100.00｜减仓提示不设止损/2R目标' in banner
    assert all(text not in banner for text in ('止损 n/a','E=n/a','入场 '))


def test_legacy_banner_sell_observation_muted():
    banner=sell_banner(context='observation', context_reason='无多头持仓', segment_type_count=3)
    assert 'class="bannerItem bannerObs"' in banner
    assert '观察·不操作（无多头持仓）' in banner
    assert '本段同类第3次' in banner


def test_legacy_banner_sell_observation_dedupe_reason():
    # 持仓段内同类重复时，观察原因取去重原因，不能写成"有多头持仓"（自相矛盾）。
    banner=sell_banner(context='observation', context_reason='有多头持仓',
                       dedupe_reason='同段同类重复', segment_type_count=2)
    assert '观察·不操作（同段同类重复）' in banner and '本段同类第2次' in banner
    assert '有多头持仓' not in banner


def test_legacy_banner_sell_stale():
    assert '最近提示：平多/减仓' in sell_banner(index=2, context='operation')


def test_legacy_banner_context_none_is_operation():
    assert sell_banner() == sell_banner(context=None) == sell_banner(context='operation')


def test_payload_immutable_compact_and_escaped():
    bs,fs=sample();meta={'symbol':'ETHUSDT','note':'</script><img src=x>'};before=deepcopy((bs,fs,meta))
    page=render_v2(bs,fs,meta);d=data(page)
    assert (bs,fs,meta)==before
    assert len(d['series'][0]['bars'][0])==6
    assert d['series'][0]['meta']==meta
    assert page.count('</script>')==1 and '<img src=x>' not in page


def test_generic_and_empty_input_no_btc_dependency():
    bs,fs=sample();d=data(render_v2(bs,fs,{'symbol':'ANYUSDT'}))['series'][0]
    assert d['symbol']=='ANYUSDT' and d['narratives']==[] and d['old_flags']==[]
    assert data(render_v2([],[]))['series'][0]['bars']==[]


def test_no_external_dependencies():
    bs,fs=sample();page=render_v2(bs,fs)
    assert not re.search(r'<(?:script|link)[^>]+(?:src|href)=',page)
    assert 'fetch(' not in page and 'WebSocket(' not in page


def test_dom_references_have_real_elements():
    bs,fs=sample();page=render_v2(bs,fs)
    ids=set(re.findall(r'id="([^"]+)"',page))
    references=set(re.findall(r"\$\('([^']+)'\)",page))
    assert references<=ids,references-ids


def _case(name):
    def check(js_cases):
        result=js_cases[name]
        assert result['passed'],result.get('error')
    return check


for _name in ('far_structure','mid_near','lod_continuity','viewport_culling','wheel_anchor','drag_and_bounds',
              'quick_navigation','density_navigation','rescue_details','narrative_and_old','coin_switch',
              'density_counts','raf_coalescing','mobile_geometry','keyboard'):
    globals()['test_js_'+_name]=_case(_name)
