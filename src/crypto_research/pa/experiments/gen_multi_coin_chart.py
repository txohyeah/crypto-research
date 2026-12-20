"""五币资金账本对照图(自包含 HTML)。只读数据。"""
import argparse
from ..paths import OUT as PA_OUT
import json, glob, os, datetime



def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    COINS = ["BTC", "ETH", "SOL", "BNB", "AR"]
    TY = ["三属性叠加突破", "普通突破跟进", "趋势回调买"]

    data = {"coins": COINS, "types": TY, "series": {}}
    for coin in COINS:
        d = json.loads((PA_OUT / f"diagnosis3y_capital_v03/backtest_{coin.lower()}.json").read_text())["capital"]["trades"]
        d.sort(key=lambda x: x["available_at"])
        row = {"rec": [{"t": t["available_at"], "type": t["type"], "r": t["r"] or 0} for t in d], "by_type": {}}
        for ty in TY:
            s = [t for t in d if t["type"] == ty]
            row["by_type"][ty] = {"n": len(s), "r": sum(t["r"] or 0 for t in s)}
        row["total"] = {"n": len(d), "r": sum(t["r"] or 0 for t in d)}
        data["series"][coin] = row

    payload = json.dumps(data, ensure_ascii=False)

    html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>五币资金账本对照</title>
<style>
 body{margin:0;background:#0a0c10;color:#c8d2dc;font:14px/1.5 -apple-system,"PingFang SC",sans-serif}
 header{padding:18px 24px 4px}
 h1{margin:0;font:600 20px/1.4 inherit;color:#e6edf3}
 .sub{color:#7d8996;font-size:12px;margin-top:6px}
 .wrap{padding:10px 24px 30px;max-width:1180px}
 .card{background:#11151b;border:1px solid #1e2530;border-radius:10px;padding:14px 16px;margin-bottom:16px}
 .card h2{margin:0 0 4px;font:600 13.5px/1.4 inherit;color:#8fd3e8}
 .card .note{color:#6e7a87;font-size:11.5px;margin-bottom:8px}
 canvas{width:100%;display:block}
 .legend{display:flex;gap:18px;font-size:11.5px;color:#8b98a8;margin-top:6px;flex-wrap:wrap}
 .dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
</style></head><body>
<header><h1>五币资金账本对照 · 三年</h1>
<div class="sub">资金口径(同类互斥 + 绝对距离重入) · 2023-11 ~ 2026-11 · 全平 2R / -1R</div></header>
<div class="wrap">
 <div class="card"><h2>① 各币 × 买点类型 累计 R</h2>
  <div class="note">看钱到底是哪个类型赚的、在哪个币赚的。</div>
  <canvas id="c1" height="250"></canvas>
  <div class="legend" id="lg1"></div></div>
 <div class="card"><h2>② 五币合计累计 R 曲线</h2>
  <div class="note">线条越陡=该币越赚;走平或下滑=不赚。</div>
  <canvas id="c2" height="260"></canvas>
  <div class="legend" id="lg2"></div></div>
 <div class="card"><h2>③ 趋势回调买 · 五币累计曲线</h2>
  <div class="note">同一买点在五个币上的表现:全部向下=系统性弱项,非个案。</div>
  <canvas id="c3" height="250"></canvas>
  <div class="legend" id="lg3"></div></div>
 <div class="card"><h2>④ 买点类型跨五币总账</h2>
  <div class="note">把五个币合并:哪个买点整体赚、哪个整体亏。</div>
  <canvas id="c4" height="190"></canvas><div class="legend" id="lg4"></div></div>
</div>
<script>
window.onerror=function(m,u,l){document.title="JSERR "+m+" @"+l;};
const D = __DATA__;
const COIN_COL={"BTC":"#f7931a","ETH":"#5b93d6","SOL":"#9b6cf0","BNB":"#c9a227","AR":"#3fbf8f"};
const TY_COL={"三属性叠加突破":"#42c790","普通突破跟进":"#e8c97a","趋势回调买":"#ed7485"};
const PAD={l:52,r:18,t:14,b:30};
function setup(id){const c=document.getElementById(id);const dpr=window.devicePixelRatio||1;
 const w=c.clientWidth;c.width=w*dpr;c.height=parseInt(c.getAttribute('height'))*dpr;
 c.style.height=parseInt(c.getAttribute('height'))+'px';const x=c.getContext('2d');x.scale(dpr,dpr);
 x.font='11px -apple-system,PingFang SC,sans-serif';return {x,w,h:parseInt(c.getAttribute('height'))};}
function grid({x,w,h},ymin,ymax,ticks){
 x.strokeStyle='#1e2530';x.lineWidth=1;
 for(let i=0;i<=ticks;i++){const v=ymin+(ymax-ymin)*i/ticks;const y=h-PAD.b-(v-ymin)/(ymax-ymin)*(h-PAD.t-PAD.b);
  x.beginPath();x.moveTo(PAD.l,y);x.lineTo(w-PAD.r,y);x.stroke();
  x.fillStyle='#6e7a87';x.fillText((v>0?'+':'')+v.toFixed(0)+'R',6,y+4);}
 const Y=v=>h-PAD.b-(v-ymin)/(ymax-ymin)*(h-PAD.t-PAD.b);return Y;}
// ① 分组柱
(function(){const s=setup('c1');
 let ymin=-30,ymax=25;const Y=grid(s,ymin,ymax,6);
 const bw=(s.w-PAD.l-PAD.r)/D.coins.length, gw=bw*0.15;
 D.coins.forEach((c,ci)=>{const row=D.series[c];
  D.types.forEach((ty,ti)=>{
   const v=row.by_type[ty].r; const x0=PAD.l+ci*bw+bw*0.18+ti*(bw*0.24);
   const y0=Y(Math.max(0,v)),y1=Y(Math.min(0,v));
   s.x.fillStyle=TY_COL[ty];s.x.globalAlpha=.92;
   s.x.fillRect(x0, y0, gw, Math.max(1,Math.abs(y1-y0)));s.x.globalAlpha=1;
   s.x.fillStyle='#9aa7b8';s.x.fillText((v>0?'+':'')+v.toFixed(0), x0, v>0?y0-4:y1+12);
  });
  const tot=row.total.r;
  s.x.fillStyle='#dfe7ef';s.x.fillText(c, PAD.l+ci*bw+bw*0.3, s.h-10);
  s.x.fillStyle=tot>0?'#7ee3a8':'#f08a98';s.x.fillText((tot>0?'+':'')+tot.toFixed(0)+'R', PAD.l+ci*bw+bw*0.3, s.h-24);
 });
 document.getElementById('lg1').innerHTML=D.types.map(t=>`<span><span class="dot" style="background:${TY_COL[t]}"></span>${t}</span>`).join('');
})();
// ② 五币累计
(function(){const s=setup('c2');
 const all=[];D.coins.forEach(c=>D.series[c].rec.forEach(r=>all.push(r.t)));
 const xmin=Math.min(...all),xmax=Math.max(...all);
 const tp=[];D.coins.forEach(c=>{let cum=0;const pts=[{x:xmin,y:0}];D.series[c].rec.forEach(r=>{cum+=r.r;pts.push({x:r.t,y:cum});});tp.push(pts);});
 const vmin=Math.min(...tp.map(p=>Math.min(...p.map(q=>q.y))),0)-2;
 const vmax=Math.max(...tp.map(p=>Math.max(...p.map(q=>q.y))),0)+2;
 const Y=grid(s,vmin,vmax,6);
 const X=v=>PAD.l+(v-xmin)/(xmax-xmin)*(s.w-PAD.l-PAD.r);
 D.coins.forEach((c,ci)=>{const pts=tp[ci];s.x.strokeStyle=COIN_COL[c];s.x.lineWidth=1.8;s.x.beginPath();
  pts.forEach((p,i)=>{const px=X(p.x),py=Y(p.y);i?s.x.lineTo(px,py):s.x.moveTo(px,py);});s.x.stroke();});
 s.x.fillStyle='#6e7a87';let last='';
 all.sort((a,b)=>a-b);all.forEach(t=>{const d=new Date(t);const m=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0');
  if(m!==last&&m.endsWith('-01')){last=m;const px=X(t);if(px>PAD.l+10)s.x.fillText(m,px-14,s.h-10);}});
 document.getElementById('lg2').innerHTML=D.coins.map(c=>`<span><span class="dot" style="background:${COIN_COL[c]}"></span>${c}</span>`).join('');
})();
// ③ 回调买五币
(function(){const s=setup('c3');
 let xmin=Infinity,xmax=-Infinity;const tp=[];
 D.coins.forEach(c=>{let cum=0;const pts=[];D.series[c].rec.forEach(r=>{if(r.type!=='趋势回调买')return;
   cum+=r.r;pts.push({x:r.t,y:cum});});if(pts.length){xmin=Math.min(xmin,pts[0].x);xmax=Math.max(xmax,pts[pts.length-1].x);tp.push({c,pts});}});
 if(!tp.length)return;
 const vmin=-25,vmax=12;const Y=grid(s,vmin,vmax,6);
 const X=v=>PAD.l+(v-xmin)/(xmax-xmin)*(s.w-PAD.l-PAD.r);
 tp.forEach(({c,pts},k)=>{s.x.strokeStyle=COIN_COL[c];s.x.lineWidth=1.8;s.x.beginPath();
  pts.forEach((p,i)=>{const px=X(p.x),py=Y(p.y);i?s.x.lineTo(px,py):s.x.moveTo(px,py);});s.x.stroke();});
 const ends=tp.map(({c,pts})=>({c,pts,y:Y(pts[pts.length-1].y)}));
 ends.forEach((e)=>{s.x.fillStyle=COIN_COL[e.c];
  s.x.beginPath();s.x.arc(X(e.pts[e.pts.length-1].x)+3, e.y, 3.2, 0, 6.29);s.x.fill();});
 const endsMap={};tp.forEach(({c,pts})=>endsMap[c]=pts[pts.length-1].y);
 document.getElementById('lg3').innerHTML=D.coins.map(c=>`<span><span class="dot" style="background:${COIN_COL[c]}"></span>${c} ${endsMap[c]!=null?((endsMap[c]>0?'+':'')+endsMap[c].toFixed(0)+'R'):''}</span>`).join('');
})();
// ④ 类型总账
(function(){const s=setup('c4');
 const agg=D.types.map(ty=>D.coins.reduce((a,c)=>a+D.series[c].by_type[ty].r,0));
 const n=D.types.map(ty=>D.coins.reduce((a,c)=>a+D.series[c].by_type[ty].n,0));
 const vmin=Math.min(0,...agg)-2,vmax=Math.max(...agg)+2;const Y=grid(s,vmin,vmax,4);
 const bw=(s.w-PAD.l-PAD.r)/D.types.length,gw=bw*0.5;
 D.types.forEach((ty,i)=>{const v=agg[i];const x0=PAD.l+i*bw+bw*0.25;
  const y0=Y(Math.max(0,v)),y1=Y(Math.min(0,v));
  s.x.fillStyle=TY_COL[ty];s.x.fillRect(x0,y0,gw,Math.max(1,Math.abs(y1-y0)));
  s.x.fillStyle='#8b98a8';s.x.fillText((v>0?'+':'')+v.toFixed(0)+'R / '+n[i]+'笔', x0-4, v>0?y0-8:y1+14);});
})();
</script></body></html>"""
    html = html.replace("__DATA__", payload)
    out = PA_OUT / "multi_coin_ledger.html"
    out.write_text(html, encoding="utf-8")
    print(out, out.stat().st_size)
    print(json.dumps({c: data["series"][c]["by_type"] for c in COINS}, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
