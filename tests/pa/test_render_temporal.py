"""三时态与建议通道：深拷贝、空值、真实JS路径；不执行回测。"""
from copy import deepcopy
import json, re
from crypto_research.pa.render import render_v2,_review_dataset
from .test_render import sample,data
from crypto_research.pa.render_review import load_dataset


def test_channels_full_deepcopy():
    bs,fs=sample();keys=['states','states_reviewed','state_observations','realtime','candidate_resolutions','notices','opportunities','capital_decisions']
    channels={k:[{'nested':{'values':[1,2]}}] for k in keys};before=deepcopy(channels)
    packed=_review_dataset(bs,fs,{},channels=channels)
    for k in keys:packed[k][0]['nested']['values'].append(99)
    assert channels==before


def test_none_channels_and_nan_rejection():
    bs,fs=sample();series=data(render_v2(bs,fs,states=None,opportunities=None))['series'][0]
    assert series['states']==series['opportunities']==[]
    try:render_v2(bs,fs,opportunities=[{'p':float('nan')}])
    except ValueError:pass
    else:raise AssertionError('禁止NaN')


def test_production_does_not_load_real_opportunities(review_root, monkeypatch):
    from crypto_research.pa import render_review
    monkeypatch.setattr(render_review, "ROOT", review_root)
    monkeypatch.setattr(render_review, "OUT", review_root / "output" / "pa")
    normal=load_dataset('btc');fixture=load_dataset('btc',fixture=True)
    assert normal['opportunities']==normal['capital_decisions']==[]
    assert len(fixture['opportunities'])==5 and fixture['meta']['opportunities_fixture']
    assert fixture['capital_decisions'][0]['status']=='blocked'


def _case(name):
    def test(js_cases):
        r=js_cases[name];assert r['passed'],r.get('error')
    return test
for _name in ('three_bands_lod','realtime_reading','synthetic_markers_switch','far_signals_opt_in',
              'gate_capital_sell_details','payload_isolation','empty_channels_graceful','states_only_available_fallback',
              'four_outcomes_and_notices','observations_priority'):
    globals()['test_js_'+_name]=_case(_name)


def test_review_proof(review_root, review_pages):
    import hashlib

    for suffix, coins in [("", ["BTC", "ETH", "SOL", "BNB", "AR"]), ("_fixture", ["BTC"])]:
        proof = json.loads((review_pages / f"review_v3_btc{suffix}_sources.json").read_text())
        assert proof["coins"] == [coin + "USDT" for coin in coins]
        assert proof["source_unchanged"]
        assert len(proof["sources"]) == len(coins) + 2
        for name, digest in proof["sources"].items():
            assert hashlib.sha256((review_root / name).read_bytes()).hexdigest() == digest
