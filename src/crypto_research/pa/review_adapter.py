"""全币种只读审阅器：复用render_v2总览，独立绘制逐笔形态，不写原账本。"""
from copy import deepcopy
import base64
import gzip
import json
from .render import render_v2


def attach_trade(opportunity, trade):
    """只在深拷贝上附加显示字段；旧建议/交易对象不受污染。"""
    o=deepcopy(opportunity)
    o.update(trade_status=trade['status'],trade_r=trade['r'],exit_index=trade['exit_index'],
             exit_at=trade['exit_at'],exit_price=trade['exit_price'],ambiguous=trade['ambiguous'],
             entry=trade['entry'],r=trade['r'])
    o['reason']=o.get('reason','')+f"；独立/账本触价结果：{trade['status']} / {trade['r']}R / exit #{trade['exit_index']}"
    return o


def render_review(coin,doc,flows,books,trade_rows,pool_rows,ema,*,expand_default=False):
    """六账本总览+逐笔表+侧栏61根形态图；所有输入在序列化前深拷贝。"""
    datasets=[];keys=[]
    for flow in ('V0','V2'):
        opps={(o['available_at'],o['type'],o['index']):o for o in flows[flow] if o['direction']=='多'}
        for mode in ('original','V5a','V5b'):
            key=f'{flow}/{mode}';book=books[key];keys.append(key)
            selected=[attach_trade(opps[t['available_at'],t['type'],t['index']],t) for t in book['trades']]
            datasets.append({'bars':doc['bars'],'flags':doc['flags'],
                'meta':{'symbol':f'{coin.upper()}USDT · {key}','market':'SPOT','signals_default':True,
                        'review_label':f'全币种参考版 · {coin.upper()} · {key} · 放行买点 {len(selected)}笔 · 含门卫未过'},
                'states':doc['states'],'states_reviewed':doc['states_reviewed'],
                'state_observations':doc['state_observations'],'realtime':doc['realtime'],
                'candidate_resolutions':doc['candidate_resolutions'],'notices':doc['notices'],
                'opportunities':selected,'capital_decisions':book['capital_decisions']})
    primary=datasets[0]
    shared=('bars','flags','states','states_reviewed','state_observations','realtime',
            'candidate_resolutions','notices','old_flags','narratives')
    # 六本账使用同一只读行情/结构，传输一次；各账只保留独有建议和资金记录。
    compact=[dict(d,**{k:[] for k in shared}) for d in datasets[1:]]
    base=render_v2(primary['bars'],primary['flags'],primary['meta'],datasets=compact,
        **{k:primary[k] for k in ('states','states_reviewed','state_observations','realtime','candidate_resolutions','notices','opportunities','capital_decisions')})
    end=base.index(';\n',base.index('const DATA='))+2
    hydrate='\nfor (const item of DATA.series.slice(1)) { for (const key of '+json.dumps(shared)+') item[key]=DATA.series[0][key]; }\n'
    base=base[:end]+hydrate+base[end:]
    # 适配层只调用现成choose/setView接口；不替换任何原绘制函数。
    bridge=r'''<script>
window.addEventListener('message',e=>{if(e.source!==parent||e.data?.type!=='pa-review-select')return;
const m=e.data;if(Number.isInteger(m.book)&&m.book>=0&&m.book<DATA.series.length)choose(m.book);
if(Number.isInteger(m.index)&&m.index>=0&&m.index<bs.length){const end=Math.max(m.index,Number.isInteger(m.exit)?m.exit:m.index);setView(Math.max(0,m.index-30),Math.min(bs.length,end-m.index+61));hover=m.index;updateInfo(m.index);schedule();}});
parent.postMessage({type:'pa-review-ready'},'*');
</script>'''
    base=base.replace('</body>',bridge+'</body>')
    encoded=base64.b64encode(gzip.compress(base.encode(),mtime=0)).decode('ascii')
    payload={'coin':coin.upper(),'keys':keys,'base_html_gzip':encoded,'bars':doc['bars'],'ema':ema,
             'trades':trade_rows,'pool':pool_rows,'expand_default':expand_default}
    safe=json.dumps(deepcopy(payload),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    return _TEMPLATE.replace('__PAYLOAD__',safe)


_TEMPLATE=r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>全币种信号逐笔审阅</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0b121a;color:#dce8f3;font:13px system-ui;height:100vh;min-height:760px;display:flex;flex-direction:column}header{padding:12px 18px;border-bottom:1px solid #304152;display:flex;gap:12px;align-items:center;flex-wrap:wrap}h1{font-size:19px;margin:0}button,select,input{background:#152536;border:1px solid #405468;border-radius:4px;color:#dce8f3;padding:6px 10px;font:inherit}button{cursor:pointer}button:disabled{opacity:.4}input{width:210px}.hint{color:#93a6b9;font-size:12px}#workspace{display:grid;grid-template-columns:minmax(0,1fr) 460px;flex:1;min-height:0}#overview{width:100%;height:100%;border:0;min-height:0}aside{border-left:1px solid #304152;overflow:auto;padding:12px;min-height:0}#mini{width:100%;height:345px;display:block;background:#0b121a;border:1px solid #304152}#detail{white-space:pre-wrap;line-height:1.65;overflow-wrap:anywhere;font-family:ui-monospace,monospace}#miniCaption{min-height:38px;margin:7px 0;line-height:1.5;color:#b5c8d7}.controls{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}#tableWrap{height:235px;min-height:130px;overflow:auto;border-top:1px solid #304152}table{border-collapse:collapse;width:100%;font-size:12px}thead{position:sticky;top:0;background:#172637;z-index:1}th,td{text-align:left;padding:7px 10px;white-space:nowrap;border-bottom:1px solid #26384a}tr[data-index]{cursor:pointer}tr[data-index]:hover{background:#183240}tr.selected{background:#244658}#counter{min-width:120px}#warning{color:#e8c97a}a{color:#88c9e3}@media(max-width:1050px){body{height:auto}#workspace{display:block}#overview{height:820px}aside{border-left:0;min-height:600px}#tableWrap{height:320px}#mini{height:380px}}
</style></head><body><header><h1 id="title"></h1><select id="book"></select><select id="source"><option value="trades">放行成交账</option><option value="pool">买点信号全集（含拦截）</option></select><select id="kind"><option value="all">全部类型</option><option>趋势回调买</option><option>三属性叠加突破</option><option>普通突破跟进</option></select><input id="search" placeholder="搜索时间 / 状态 / 拒因"><span id="counter"></span><span id="warning"></span></header>
<div id="workspace"><iframe id="overview" title="结构总览：既有render_v2"></iframe><aside><div class="controls"><button id="prev">← 上一笔</button><button id="next">下一笔 →</button><button id="expand">展开至实际出场</button><button id="local">入场前后30根</button></div><canvas id="mini" aria-label="入场前后形态：EMA20/入场/止损/2R/实际出场"></canvas><div id="miniCaption"></div><div class="hint">D3 青▲ / D4 金◆ / D5 紫■；EMA20 橙线；○赢 / ✕亏。全集的被拦交易仅展示独立触价结果，不表示成交。</div><pre id="detail"></pre></aside></div><div id="tableWrap"><table><thead><tr><th>序号</th><th>入场北京时间</th><th>类型</th><th>门卫</th><th>本口径资金状态</th><th>入场</th><th>结果</th><th>扣后R</th><th>拦截原因</th></tr></thead><tbody id="rows"></tbody></table></div>
<script>const REVIEW_DATA=__PAYLOAD__;
const $=id=>document.getElementById(id),D=REVIEW_DATA;let ready=false,visible=[],cursor=-1,expanded=D.expand_default,current=null;
const styles={'趋势回调买':{color:'#5bc8e8',shape:'tri'},'三属性叠加突破':{color:'#e8c97a',shape:'dia'},'普通突破跟进':{color:'#a98bf0',shape:'sq'}};
const fmt=v=>v===null||v===undefined?'null':typeof v==='number'?Number(v.toFixed(6)).toString():String(v);
function stamp(ms){if(ms===null||ms===undefined)return 'null';return new Date(ms+8*3600000).toISOString().slice(0,16).replace('T',' ');}
$('title').textContent=D.coin+' · 全币种参考版';document.title=D.coin+' · 逐笔信号与形态审阅';
if(D.coin==='BNB')$('warning').textContent='BNB：80 changes / 32旗；106买点中D3仅8笔，样本意义存疑';
for(const k of D.keys){const opt=document.createElement('option');opt.value=k;opt.textContent=k;$('book').append(opt);}
async function loadOverview(){try{const bytes=Uint8Array.from(atob(D.base_html_gzip),c=>c.charCodeAt(0));const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));$('overview').srcdoc=await new Response(stream).text();}catch(e){$('warning').textContent='总览加载失败：'+e.message+'；请使用支持DecompressionStream的现代浏览器。';}}
loadOverview();
window.addEventListener('message',e=>{if(e.source===$('overview').contentWindow&&e.data?.type==='pa-review-ready'){ready=true;syncOverview();}});
function capitalState(row){const mode=$('book').value.split('/')[1];return row.capital_status_by_mode?.[mode]||'allowed';}
function blockedReason(row){const mode=$('book').value.split('/')[1];return row.blocked_reason_by_mode?.[mode]||'';}
function refresh(){const key=$('book').value,flow=key.split('/')[0],source=$('source').value,kind=$('kind').value,q=$('search').value.toLowerCase();const data=source==='trades'?D.trades[key]:D.pool[flow];visible=data.filter(r=>(kind==='all'||r.type===kind)&&(!q||[r.entry_time_cst,r.type,r.flags_state,blockedReason(r),r.status].join(' ').toLowerCase().includes(q)));cursor=visible.length?0:-1;drawRows();selectRow(cursor);}
function drawRows(){const body=$('rows');body.replaceChildren();visible.forEach((r,i)=>{const tr=document.createElement('tr');tr.dataset.index=String(i);const values=[r.seq,r.entry_time_cst,r.type,r.passed_gate?'过门':'未过门',capitalState(r),fmt(r.entry),r.status,fmt(r.r_net_main),blockedReason(r)];for(const v of values){const td=document.createElement('td');td.textContent=v;tr.append(td);}tr.onclick=()=>selectRow(i);body.append(tr);});}
function selectRow(i){cursor=i;current=i>=0?visible[i]:null;for(const tr of $('rows').children)tr.classList.toggle('selected',Number(tr.dataset.index)===i);$('counter').textContent=(i>=0?i+1:0)+' / '+visible.length+'笔';$('prev').disabled=i<=0;$('next').disabled=i<0||i>=visible.length-1;expanded=D.expand_default;updateDetail();drawMini();syncOverview();}
function updateDetail(){if(!current){$('detail').textContent='本筛选没有买点。';$('miniCaption').textContent='无记录';return;}const r=current;const lines=[`${r.type}｜${r.flow} / ${$('book').value.split('/')[1]}`,`入场 ${r.entry_time_cst}（北京时间）｜#${r.index}`,`资金 ${capitalState(r)}｜${blockedReason(r)||'无拦截原因'}`,`门卫 ${r.passed_gate}｜p=${fmt(r.p)}｜E=${fmt(r.E)}R`,`entry=${fmt(r.entry)} / stop=${fmt(r.stop)} / target=${fmt(r.target_2r)}`,`结果 ${r.status}｜${r.exit_reason}｜raw=${fmt(r.r_raw)}R / net=${fmt(r.r_net_main)}R`,`出场 ${r.exit_time_cst}｜#${fmt(r.exit_index)}｜价格 ${fmt(r.exit_price)}｜持有 ${fmt(r.hold_bars)}根`,`RSI6 ${fmt(r.rsi6_prev)} → ${fmt(r.rsi6)}`,`EMA距=${fmt(r.ema20_dist_atr)}ATR｜HL=${fmt(r.last_hl_price)} / 距=${fmt(r.last_hl_dist_atr)}ATR`,`最近LL=${fmt(r.last_ll_price)}｜ATR=${fmt(r.atr100)}`,`当时结构 ${r.flags_state??'null'}`];if($('source').value==='pool')lines.push('买点全集：结果为独立触价模拟；被拦信号没有实际资金盈亏。');if(r.ambiguous)lines.push('同根双触，按止损。');$('detail').textContent=lines.join('\n');}
function syncOverview(){if(!ready)return;const book=D.keys.indexOf($('book').value);$('overview').contentWindow.postMessage({type:'pa-review-select',book,index:current?.index??0,exit:current?.exit_index??null},'*');}
function marker(ctx,x,y,shape,color,filled){ctx.strokeStyle=ctx.fillStyle=color;ctx.lineWidth=1.8;ctx.beginPath();if(shape==='dia'){ctx.moveTo(x,y-6);ctx.lineTo(x+6,y);ctx.lineTo(x,y+6);ctx.lineTo(x-6,y);ctx.closePath();}else if(shape==='sq')ctx.rect(x-5,y-5,10,10);else{ctx.moveTo(x,y-7);ctx.lineTo(x-6,y+5);ctx.lineTo(x+6,y+5);ctx.closePath();}if(filled)ctx.fill();else ctx.stroke();}
function drawMini(){const cv=$('mini'),w=cv.clientWidth,h=cv.clientHeight,dpr=Math.min(3,window.devicePixelRatio||1);cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr);const c=cv.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);c.fillStyle='#0b121a';c.fillRect(0,0,w,h);if(!current)return;const r=current,a=Math.max(0,r.index-30),z=Math.min(D.bars.length,Math.max(r.index+31,expanded&&r.exit_index!==null?r.exit_index+1:r.index+31));let lo=Infinity,hi=-Infinity;for(let i=a;i<z;i++){lo=Math.min(lo,D.bars[i].low);hi=Math.max(hi,D.bars[i].high);if(D.ema[i]!==null){lo=Math.min(lo,D.ema[i]);hi=Math.max(hi,D.ema[i]);}}for(const v of [r.entry,r.stop,r.target_2r])if(v!==null){lo=Math.min(lo,v);hi=Math.max(hi,v);}const pad=(hi-lo)*.12||1;lo-=pad;hi+=pad;const left=10,right=78,top=24,bottom=28,pw=w-left-right,ph=h-top-bottom,step=pw/(z-a),x=i=>left+(i-a+.5)*step,y=v=>top+(hi-v)/(hi-lo)*ph;c.font='10px system-ui';c.strokeStyle='#203344';for(let k=0;k<5;k++){const v=lo+(hi-lo)*k/4;c.beginPath();c.moveTo(left,y(v));c.lineTo(w-right,y(v));c.stroke();c.fillStyle='#8da5b9';c.fillText(fmt(v),w-right+5,y(v)+3);}for(let i=a;i<z;i++){const b=D.bars[i],xp=x(i),up=b.close>=b.open;c.strokeStyle=c.fillStyle=up?'#64cbb5':'#d77c86';c.beginPath();c.moveTo(xp,y(b.high));c.lineTo(xp,y(b.low));c.stroke();const yy=Math.min(y(b.open),y(b.close)),hh=Math.max(1,Math.abs(y(b.open)-y(b.close)));c.fillRect(xp-Math.max(.5,step*.28),yy,Math.max(1,step*.56),hh);}c.strokeStyle='#efae55';c.lineWidth=1.7;c.beginPath();let begun=false;for(let i=a;i<z;i++){if(D.ema[i]===null)continue;if(!begun){c.moveTo(x(i),y(D.ema[i]));begun=true;}else c.lineTo(x(i),y(D.ema[i]));}c.stroke();for(const [value,color,label,dashed] of [[r.entry,'#cbd6e0','entry',false],[r.stop,'#ed7e86','stop −1R',true],[r.target_2r,'#69d3bc','target +2R',true]]){if(value===null)continue;c.strokeStyle=c.fillStyle=color;c.setLineDash(dashed?[5,4]:[]);c.beginPath();c.moveTo(left,y(value));c.lineTo(w-right,y(value));c.stroke();c.setLineDash([]);c.fillText(label,left+4,y(value)-4);}const st=styles[r.type]||styles['趋势回调买'];marker(c,x(r.index),y(r.entry),st.shape,st.color,r.passed_gate&&capitalState(r)==='allowed');const exitVisible=r.exit_index!==null&&r.exit_index>=a&&r.exit_index<z;if(exitVisible){c.strokeStyle=r.status==='win'?'#7bd9c0':'#ed7e86';c.setLineDash([3,3]);c.beginPath();c.moveTo(x(r.index),y(r.entry));c.lineTo(x(r.exit_index),y(r.exit_price));c.stroke();c.setLineDash([]);c.fillStyle=c.strokeStyle;c.font='bold 16px system-ui';c.fillText(r.status==='win'?'○':'✕',x(r.exit_index)-6,y(r.exit_price)+5);}c.fillStyle='#b6c8d8';c.font='10px system-ui';c.fillText(stamp(D.bars[a].open_time),left,h-9);c.textAlign='right';c.fillText(stamp(D.bars[z-1].open_time),w-8,h-9);c.textAlign='left';$('miniCaption').textContent=`#${a}—#${z-1}｜${expanded?'扩展至实际出场':'入场前后各30根（边界按实有K）'}｜EMA20橙线`+(r.status==='open'?'｜open，无出场点':exitVisible?'｜出场点已显示':`｜实际出场#${r.exit_index}在窗外，请点击展开`);cv.dataset.start=a;cv.dataset.end=z-1;cv.dataset.entryIndex=r.index;cv.dataset.exitVisible=exitVisible;cv.dataset.exitIndex=r.exit_index??'null';}
$('prev').onclick=()=>{if(cursor>0)selectRow(cursor-1);};$('next').onclick=()=>{if(cursor<visible.length-1)selectRow(cursor+1);};$('expand').onclick=()=>{expanded=true;drawMini();};$('local').onclick=()=>{expanded=false;drawMini();};for(const id of ['book','source','kind'])$(id).onchange=refresh;$('search').oninput=refresh;window.addEventListener('resize',drawMini);refresh();
</script></body></html>'''
