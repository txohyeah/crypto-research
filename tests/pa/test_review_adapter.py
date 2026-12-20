"""全币种逐笔审阅：只读隔离、因果特征、CSV字段和形态通道。"""
from copy import deepcopy
import csv,json,re
import base64,gzip
from crypto_research.pa.review_adapter import render_review,attach_trade
from crypto_research.pa.experiments.export_all_coins_v01 import row_for,features,save_csv,bins,FIELDS,EXTRA


def fixture():
    bars=[dict(open_time=i*14400000,close_time=(i+1)*14400000-1,open=100,high=105,low=95,close=101) for i in range(70)]
    trade=dict(type='趋势回调买',index=32,available_at=bars[32]['close_time'],passed_gate=False,p=.3,
        entry=101,stop=90,target_2r=123,risk=11,status='win',ambiguous=False,exit_index=65,
        exit_at=bars[65]['close_time'],exit_price=123,r=2)
    opportunity=dict(type='趋势回调买',direction='多',index=32,available_at=trade['available_at'],
        passed_gate=False,p=.3,E=-.1,entry_ref=101,stop=90,target_2r=123,
        state_snapshot=dict(type='趋势↑',confirmed=True),evidence=dict(ema20=100,atr100=10))
    feature=dict(rsi6_prev=39,rsi6=41,last_hl_price=98,last_ll_price=91,flags_summary='HL 98@#20')
    row=row_for('btc','V0','original',1,trade,opportunity,feature)
    row.update(blocked_reason_by_mode={'original':''},capital_status_by_mode={'original':'allowed'})
    doc=dict(bars=bars,flags=[],changes=[],states=[],states_reviewed=[],state_observations=[],realtime=[],candidate_resolutions=[],notices=[])
    flows={'V0':[opportunity],'V2':[opportunity]}
    books={f'{flow}/{mode}':dict(trades=[trade],capital_decisions=[]) for flow in flows for mode in ['original','V5a','V5b']}
    rows={k:[row] for k in books};pools={f:[row] for f in flows}
    return doc,flows,books,rows,pools,[100]*70,row,trade,opportunity


def page():
    doc,flows,books,rows,pools,ema,*_=fixture()
    return render_review('btc',doc,flows,books,rows,pools,ema)


def payload(page):return json.loads(re.search(r'const REVIEW_DATA=(.*);\nconst \$',page).group(1))


def test_adapter_preserves_all_input_objects():
    args=fixture()[:6];before=deepcopy(args)
    render_review('btc',*args)
    assert args==before


def test_trade_attachment_deep_copy_and_result_fields():
    *_,trade,opportunity=fixture();old=deepcopy((trade,opportunity))
    result=attach_trade(opportunity,trade)
    assert result['trade_r']==2 and result['exit_index']==65 and result['entry']==101
    result['state_snapshot']['type']='changed'
    assert (trade,opportunity)==old


def test_six_books_and_self_contained_shape_channels():
    p=page();d=payload(p)
    assert len(d['keys'])==6 and len(d['trades'])==6
    for text in ['EMA20','stop −1R','target +2R','drawMini','pa-review-select','srcdoc']:
        assert text in p
    assert 'cdn.' not in p and '<script src=' not in p


def test_mini_default61_and_exit_expansion_controls():
    p=page();d=payload(p)
    assert d['expand_default'] is False
    assert 'r.index-30' in p and 'r.index+31' in p
    assert '展开至实际出场' in p and 'exitVisible' in p and '在窗外' in p


def test_previous_next_and_pool_controls():
    p=page()
    for text in ['id="prev"','id="next"','value="pool"','blocked_reason_by_mode']:
        assert text in p


def test_csv_required_columns_null_and_gate_false(tmp_path):
    *_,row,trade,opp=fixture();row['last_hl_price']=None
    path=tmp_path/'trades.csv';save_csv(path,[row],FIELDS+EXTRA)
    rows=list(csv.DictReader(path.open(encoding='utf-8-sig')))
    assert len(rows)==1 and set(FIELDS+EXTRA)==set(rows[0])
    assert rows[0]['last_hl_price']=='null' and rows[0]['passed_gate']=='false'
    assert rows[0]['flow']=='V0'


def test_signed_ema_distance_csv_absolute_health_bin():
    *_,row,trade,opp=fixture()
    row['ema20_dist_atr']=-1.0
    assert bins(row,'绝对EMA距离ATR')=='0.75~1.5'
    assert row['ema20_dist_atr']==-1.0


def test_band_boundaries_no_gap_or_overlap():
    for value,expected in [(1.49,'<1.5'),(1.5,'1.5~2.5'),(2.5,'2.5~4'),(4,'2.5~4'),(4.01,'>4')]:
        assert bins({'stop_width_pct':value},'止损宽度%')==expected
    assert bins({'rsi6':40},'RSI6')=='40~50' and bins({'rsi6':50},'RSI6')=='40~50'


def test_no_future_final_flag_used_for_hl():
    doc=fixture()[0];doc['bars']=doc['bars'][:6]
    seed=dict(type='L',label=None,index=0,close=90,available_at=doc['bars'][1]['close_time'])
    high=dict(type='H',label=None,index=1,close=110,available_at=doc['bars'][2]['close_time'])
    low=dict(type='L',label='HL',index=2,close=98,available_at=doc['bars'][3]['close_time'])
    replacement=dict(type='L',label='HL',index=4,close=95,available_at=doc['bars'][5]['close_time'])
    doc['changes']=[dict(trigger_index=1,before=[],after=[seed]),dict(trigger_index=2,before=[],after=[high]),
                    dict(trigger_index=3,before=[],after=[low]),dict(trigger_index=5,before=[low],after=[replacement])]
    doc['flags']=[seed,high,replacement]
    flow={'V0':[dict(direction='多',index=3,evidence={})]}
    f,_=features(doc,flow)
    assert f[3]['last_hl_price']==98 and doc['flags'][-1]['close']==95


def test_row_distances_and_pct_are_explicit():
    *_,r,t,o=fixture()
    assert r['ema20_dist_atr']==.1 and r['last_hl_dist_atr']==.3
    assert r['stop_width_pct']==100*11/101 and r['hold_bars']==33
    assert r['exit_reason']=='2R' and r['r_net_main']<2


def test_open_row_no_fabricated_exit():
    *_,r,t,o=fixture();t.update(status='open',r=None,exit_index=None,exit_at=None,exit_price=None)
    f=dict(rsi6_prev=None,rsi6=None,last_hl_price=None,last_ll_price=None,flags_summary=None)
    r=row_for('btc','V0','V5b',1,t,o,f)
    for k in ['exit_time_cst','hold_bars','r_raw','r_net_main','last_hl_price']:
        assert r[k] is None
    assert r['exit_reason']=='open'


def test_payload_escape_does_not_allow_script_breakout():
    doc,flows,books,rows,pools,ema,*_=fixture()
    rows['V0/original'][0]['flags_state']='</script><script>bad()</script>'
    p=render_review('btc',doc,flows,books,rows,pools,ema)
    assert '</script><script>bad()' not in p
    assert payload(p)['trades']['V0/original'][0]['flags_state']=='</script><script>bad()</script>'


def test_compressed_overview_keeps_all_six_book_markers_and_shared_history():
    d=payload(page())
    base=gzip.decompress(base64.b64decode(d['base_html_gzip'])).decode()
    packed=json.loads(re.search(r'const DATA=(.*);\n',base).group(1))
    assert len(packed['series'])==6
    assert all(len(s['opportunities'])==1 for s in packed['series'])
    assert len(packed['series'][0]['bars'])==70
    assert 'item[key]=DATA.series[0][key]' in base
