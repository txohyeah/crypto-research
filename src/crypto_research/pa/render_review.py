"""规则16展示：只读既有重放JSON，生成独立五币LOD审核图，不运行管线。"""
import argparse,json,re,hashlib
from .paths import ROOT, OUT
from .render import render_v2


def load_dataset(coin, fixture=False):
    """规则16展示：候选身份来自当轮扫描顺序；当时锚点不冒充最终旗子。"""
    path=OUT/f'diagnosis3y/flags_{coin}.json'
    doc=json.loads(path.read_text());summary_path=OUT/f'diagnosis3y/flags_v03_summary_{coin}.json'
    summary=json.loads(summary_path.read_text()) if summary_path.exists() else {}
    old=[];narratives=[];audit_sources=[path]+([summary_path] if summary_path.exists() else [])
    if coin=='btc':
        reference_path=OUT/'flags_v03/review_v3_old_btc.json'
        old_path=OUT/'flags_v03/review_panorama_v2.html'
        if reference_path.exists():
            reference=json.loads(reference_path.read_text());old=reference['flags'];audit_sources.append(reference_path)
        elif old_path.exists():
            match=re.search(r'const DATA=(.*?);\s*const bars=',old_path.read_text(),re.S)
            if match:
                raw=json.loads(match.group(1));audit_sources.append(old_path)
                old=[{'index':f['i'],'close':f['c'],'type':f['ty'],'pivot_at':f['t']} for f in raw.get('oldflags',[])]
        if old:
            assert len(old)==summary['before']['flags']==36
            assert old[-1]['index']==479 and old[-1]['close']==40209.34
        anchor=summary.get('btc_anchor',[])
        if anchor:
            assert [f['index'] for f in anchor]==[479,481,493]
            points=[dict(f,caption=caption) for f,caption in zip(anchor,['冻结尾高','救援补低','正常接上·后替换'])]
            narratives=[{'title':'2024-01 / 冻结尾点的事件救援',
                'description':'1 冻结尾高40209.34 → 2 横盘低点39803.05获豁免 → 3 HH42064.49同轮正常接上。补点与高点实际于idx494收盘接纳；HH493随后依规则15被503、513等更高点替换。虚线展示当时接入链，不是最终在位链。',
                'points':points}]
    channels={k:doc.get(k,[]) for k in ('states','states_reviewed','state_observations','candidate_resolutions','notices')}
    # 即时带仅消费这些读数字段；不携带未展示的pending/references，原记录不变。
    rt_keys=('index','available_at','close','direction','always_in','quality','close_location','close_strength','event','reason')
    channels['realtime']=[{k:r[k] for k in rt_keys if k in r} for r in (doc.get('realtime') or [])]
    channels.update(opportunities=[],capital_decisions=[])
    if fixture:
        from .review_fixtures import opportunities_fixture
        channels['opportunities'],channels['capital_decisions']=opportunities_fixture(doc['bars'])
    return {**channels,'bars':doc['bars'],'flags':doc['flags'],'old_flags':old,'narratives':narratives,
            'meta':{'symbol':doc['symbol'],'market':'SPOT','parameters':{'window':15},
                    'source':str(path.relative_to(ROOT)),'opportunities_fixture':fixture},'source':path,'audit_sources':audit_sources}


def main():
    """渲染验收：记录输入哈希并验证没有改写逻辑层或原正式产物。"""
    parser=argparse.ArgumentParser();parser.add_argument('--symbol',default='BTCUSDT');parser.add_argument('--single',action='store_true');parser.add_argument('--fixture',action='store_true',help='仅合成建议展示，不是真实信号')
    args=parser.parse_args();coin=args.symbol.removesuffix('USDT').lower()
    coins=[coin]+([] if args.single else [c for c in ('btc','eth','sol','bnb','ar') if c!=coin])
    sources=[load_dataset(c,fixture=args.fixture) for c in coins if (OUT/f'diagnosis3y/flags_{c}.json').exists()]
    if not sources or sources[0]['meta']['symbol']!=args.symbol:raise SystemExit('缺少请求币种的重放JSON')
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for d in sources for p in d['audit_sources']}
    primary=sources[0]
    page=render_v2(primary['bars'],primary['flags'],primary['meta'],old_flags=primary['old_flags'],
                   narratives=primary['narratives'],datasets=sources[1:],
                   **{k:primary[k] for k in ('states','states_reviewed','state_observations','realtime',
                       'candidate_resolutions','notices','opportunities','capital_decisions')})
    suffix='_fixture' if args.fixture else ''
    out=OUT/f'flags_v03/review_v3_{coin}{suffix}.html';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(page)
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==digest for p,digest in hashes.items())
    proof={'sources':hashes,'source_unchanged':True,'coins':[d['meta']['symbol'] for d in sources],
           'html_bytes':out.stat().st_size,'renderer':'crypto_research.pa.render.render_v2','logic_replayed':False}
    (out.parent/f'review_v3_{coin}{suffix}_sources.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    print(f'生成 {out.relative_to(ROOT)} / {out.stat().st_size:,} bytes / {len(sources)}币 / 输入SHA-256不变')

if __name__=='__main__':main()
