"""生成 BTC 资金账本盈亏分析图(自包含 HTML,canvas 手绘)。只读数据。"""
import argparse
from ..paths import OUT as PA_OUT
import json, datetime



def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    trades = json.loads((PA_OUT / "diagnosis3y_capital_v03/backtest_btc.json").read_text())["capital"]["trades"]

    rec = []
    for t in trades:
        rec.append({"t": t["available_at"], "type": t["type"], "r": t["r"] or 0,
                    "gate": bool(t["passed_gate"]), "status": t["status"]})
    rec.sort(key=lambda x: x["t"])

    TY = ["三属性叠加突破", "趋势回调买", "普通突破跟进"]
    YEAR = sorted({datetime.datetime.fromtimestamp(r["t"] / 1000, datetime.timezone.utc).year for r in rec})
    data = json.dumps({"rec": rec, "types": TY, "years": YEAR}, ensure_ascii=False)

    html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>BTC 三年资金账本 · 盈亏分析</title>
<style>
 body{margin:0;background:#0a0c10;color:#c8d2dc;font:14px/1.5 -apple-system,"PingFang SC",sans-serif}
 header{padding:18px 24px 4px}
 h1{margin:0;font:600 20px/1.4 inherit;color:#e6edf3;letter-spacing:.5px}
 .sub{color:#7d8996;font-size:12px;margin-top:6px}
 .wrap{padding:10px 24px 30px;max-width:1180px}
 .card{background:#11151b;border:1px solid #1e2530;border-radius:10px;padding:14px 16px;margin-bottom:16px}
 .card h2{margin:0 0 4px;font:600 13.5px/1.4 inherit;color:#8fd3e8;letter-spacing:.4px}
 .card .note{color:#6e7a87;font-size:11.5px;margin-bottom:8px}
 canvas{width:100%;display:block}
 .legend{display:flex;gap:18px;font-size:11.5px;color:#8b98a8;margin-top:6px;flex-wrap:wrap}
 .dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
 #tip{position:fixed;pointer-events:none;background:#1b2230;border:1px solid #2b3545;color:#e6edf3;
      font-size:12px;padding:6px 9px;border-radius:6px;display:none;white-space:nowrap;z-index:9}
</style></head><body>
<header>
 <h1>BTC 三年资金账本 · 盈亏分析</h1>
 <div class="sub">资金口径(同类互斥 + 绝对距离重入) · 99 笔 · 2023-11 ~ 2026-11 · 全平 2R 或 -1R</div>
</header>
<div class="wrap">
 <div class="card"><h2>① 累计 R 曲线(按买点类型)</h2>
  <div class="note">线越接近直线=贡献越均匀;阶梯跳跃=靠少数几笔撑起。黑虚线为合计。</div>
  <canvas id="c1" height="260"></canvas>
  <div class="legend" id="lg1"></div></div>
 <div class="card"><h2>② 逐年 × 买点类型 累计 R</h2>
  <div class="note">看利润是集中在某年某类型,还是稳定分布。</div>
  <canvas id="c2" height="240"></canvas>
  <div class="legend" id="lg2"></div></div>
 <div class="card"><h2>③ 三属性叠加突破 · 逐笔 R</h2>
  <div class="note">17 笔,合计 +19R。看点状柱的高度分布与累计线斜率是否均匀。</div>
  <canvas id="c3" height="250"></canvas>
  <div class="legend"><span><span class="dot" style="background:#42c790"></span>止盈 +2R</span>
   <span><span class="dot" style="background:#ed7485"></span>止损 -1R</span>
   <span><span class="dot" style="background:#e8c97a"></span>累计 R</span></div></div>
</div>
<div id="tip"></div>
<script>
const D = __DATA__;
const COL = {"三属性叠加突破":"#42c790","趋势回调买":"#8fb4ea","普通突破跟进":"#e8c97a","合计":"#9aa7b8"};
const PAD={l:52,r:18,t:14,b:30};
function setup(id){const c=document.getElementById(id);const dpr=window.devicePixelRatio||1;
 const w=c.clientWidth;c.width=w*dpr;c.height=parseInt(c.getAttribute('height'))*dpr;
 c.style.height=parseInt(c.getAttribute('height'))+'px';const x=c.getContext('2d');x.scale(dpr,dpr);
 x.font='11px -apple-system,PingFang SC,sans-serif';return {x,w,h:parseInt(c.getAttribute('height'))};}
function grid(s,xmin,xmax,ymin,ymax,ticksY){
 const {x:ctx,w,h}=s, X=v=>PAD.l+(v-xmin)/(xmax-xmin)*(w-PAD.l-PAD.r),
       Y=v=>h-PAD.b-(v-ymin)/(ymax-ymin)*(h-PAD.t-PAD.b);
 ctx.strokeStyle='#1e2530';ctx.lineWidth=1;
 for(let i=0;i<=ticksY;i++){const v=ymin+(ymax-ymin)*i/ticksY;const y=Y(v);
  ctx.beginPath();ctx.moveTo(PAD.l,y);ctx.lineTo(w-PAD.r,y);ctx.stroke();
  ctx.fillStyle='#6e7a87';ctx.fillText((v>0?'+':'')+v.toFixed(0)+'R',6,y+4);}
 return {X,Y};
}
function fmt(ms){const d=new Date(ms);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0');}
// ---------- 图1 ----------
(function(){
 const s=setup('c1');const rec=D.rec;
 const xmin=rec[0].t,xmax=rec[rec.length-1].t;
 const series={};
 D.types.forEach(k=>series[k]=[{x:rec[0].t,y:0}]);series['合计']=[{x:rec[0].t,y:0}];
 const cum={};D.types.forEach(k=>cum[k]=0);let tot=0;
 rec.forEach(r=>{cum[r.type]+=r.r;tot+=r.r;series[r.type].push({x:r.t,y:cum[r.type]});series['合计'].push({x:r.t,y:tot});});
 const allv=Object.values(cum).concat([tot]);const ymin=Math.min(0,...allv)-2,ymax=Math.max(...allv)+2;
 const g=grid(s,xmin,xmax,ymin,ymax,6);
 const keys=['合计'].concat(D.types);
 keys.forEach(k=>{const pts=series[k];const c=COL[k];s.x.strokeStyle=c;s.x.lineWidth=k==='合计'?2:1.6;
  s.x.setLineDash(k==='合计'?[5,4]:[]);s.x.beginPath();
  pts.forEach((p,i)=>{const X=g.X(p.x),Y=g.Y(p.y);i?s.x.lineTo(X,Y):s.x.moveTo(X,Y);});
  s.x.stroke();s.x.setLineDash([]);});
 // x 轴月份
 s.x.fillStyle='#6e7a87';let last='';
 rec.forEach(r=>{const m=fmt(r.t);if(m!==last&&m.endsWith('-01')){last=m;const X=g.X(r.t);
  if(X>PAD.l+10)s.x.fillText(m,X-14,s.h-10);}});
 document.getElementById('lg1').innerHTML=keys.map(k=>`<span><span class="dot" style="background:${COL[k]}"></span>${k}</span>`).join('');
})();
// ---------- 图2 ----------
(function(){
 const s=setup('c2');const years=D.years;
 const agg={};years.forEach(y=>{agg[y]={};D.types.forEach(t=>agg[y][t]=0);});
 D.rec.forEach(r=>{const y=new Date(r.t).getFullYear();agg[y][r.type]+=r.r;});
 const vals=[];years.forEach(y=>D.types.forEach(t=>vals.push(agg[y][t])));
 const ymin=Math.min(0,...vals)-1,ymax=Math.max(...vals)+1;
 const g=grid(s,0,years.length,ymin,ymax,4);
 const bw=(s.w-PAD.l-PAD.r)/years.length;const gw=bw*0.82/ D.types.length;
 years.forEach((y,yi)=>{
  D.types.forEach((t,ti)=>{
   const v=agg[y][t];const x0=PAD.l+yi*bw+bw*0.09+ti*gw;const y0=g.Y(Math.max(0,v)),y1=g.Y(Math.min(0,v));
   s.x.fillStyle=COL[t];s.x.globalAlpha=0.9;
   s.x.fillRect(x0+1,y0, gw-2, Math.max(1,Math.abs(y1-y0)));s.x.globalAlpha=1;
   if(Math.abs(v)>=1){s.x.fillStyle='#8b98a8';s.x.fillText((v>0?'+':'')+v.toFixed(0),x0+2,v>0?y0-4:y1+12);}
  });
  s.x.fillStyle='#8b98a8';s.x.fillText(y,PAD.l+yi*bw+bw*0.35,s.h-10);
 });
 document.getElementById('lg2').innerHTML=D.types.map(t=>`<span><span class="dot" style="background:${COL[t]}"></span>${t}</span>`).join('');
})();
// ---------- 图3 ----------
(function(){
 const s=setup('c3');const rec=D.rec.filter(r=>r.type==='三属性叠加突破');
 let cum=0;const pts=rec.map((r,i)=>{cum+=r.r;return {...r,i:i+1,cum};});
 const vals=pts.map(p=>p.r);const ymin=-3,ymax=Math.max(...vals)+2;
 const bw=(s.w-PAD.l-PAD.r)/pts.length;
 const cmin=Math.min(0,...pts.map(p=>p.cum))-1,cmax=Math.max(...pts.map(p=>p.cum))+1;
 const YR=v=>s.h-PAD.b-(v-ymin)/(ymax-ymin)*(s.h-PAD.t-PAD.b);
 const YC=v=>s.h-PAD.b-(v-cmin)/(cmax-cmin)*(s.h-PAD.t-PAD.b);
 // 左轴网格(R)
 grid(s,0,1,ymin,ymax,4);
 const zero=YR(0);
 pts.forEach((p,ix)=>{
  const x0=PAD.l+ix*bw+bw*0.2;const hgt=Math.abs(YR(p.r)-zero);
  s.x.fillStyle=p.r>0?'#42c790':'#ed7485';
  s.x.fillRect(x0, p.r>0?YR(p.r):zero, bw*0.6, Math.max(2,hgt));
  s.x.fillStyle='#5f6b78';s.x.fillText(String(p.i),x0+bw*0.12,zero+ (p.r>0? -hgt-4 : hgt+12));
 });
 // 累计线用右轴
 s.x.strokeStyle='#e8c97a';s.x.lineWidth=1.8;s.x.beginPath();
 pts.forEach((p,ix)=>{const X=PAD.l+ix*bw+bw*0.5,Y=YC(p.cum);ix?s.x.lineTo(X,Y):s.x.moveTo(X,Y);});
 s.x.stroke();
 s.x.fillStyle='#e8c97a';s.x.fillText('累计 +'+pts[pts.length-1].cum.toFixed(0)+'R', s.w-PAD.r-100, YC(pts[pts.length-1].cum)-6);
})();
// tooltip
window.addEventListener('mousemove',e=>{const tip=document.getElementById('tip');
 if(e.target.tagName!=='CANVAS'){tip.style.display='none';return;}
});
</script></body></html>"""
    html = html.replace("__DATA__", data)
    out = PA_OUT / "ledger_btc.html"
    out.write_text(html, encoding="utf-8")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
