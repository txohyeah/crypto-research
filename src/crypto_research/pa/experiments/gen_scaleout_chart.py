"""分期出场 v0.1 对照图(自包含 HTML)。只读 output/pa/scaleout_v0.1/。"""
import argparse
from ..paths import OUT as PA_OUT
import json, statistics



def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    OUT = PA_OUT / "scaleout_v0.1"
    COINS = ["BTC", "ETH", "SOL", "BNB", "AR"]
    MODES = ["全平2R", "B1跟踪", "B2止损不动", "B3等值4R"]
    KEYS = ["baseline_full_exit", "B1", "B2", "B3"]

    payload = {"coins": COINS, "modes": MODES, "common": {}, "indep": {}, "diag": {}}
    for coin in COINS:
        d = json.loads((OUT / f"scaleout_{coin.lower()}.json").read_text())
        common, indep = [], []
        def tr(block):
            return sum(t["r"] for t in block["trades"] if t["status"] != "open")
        common.append(tr(d["common_entries"]["baseline_full_exit"]))
        indep.append(tr(d["baseline_full_exit"]))
        for k in KEYS[1:]:
            common.append(d["common_entries"]["variants"][k]["total"]["total_r"])
            indep.append(d["variants"][k]["total"]["total_r"])
        payload["common"][coin] = common
        payload["indep"][coin] = indep
        base = [t for t in d["baseline_full_exit"]["trades"] if t["status"] != "open"]
        payload["diag"][coin] = {
            "hit2r": sum(t["status"] == "win" for t in base) / len(base) if base else 0,
            "Ebase": d["baseline_full_exit"]["total"]["expectancy_r"],
            "EB1": statistics.mean([t["leg_B"]["r"] for t in d["common_entries"]["variants"]["B1"]["trades"] if t["leg_B"]["r"] is not None]),
            "EB2": statistics.mean([t["leg_B"]["r"] for t in d["common_entries"]["variants"]["B2"]["trades"] if t["leg_B"]["r"] is not None]),
            "n_indep_B1": len(d["variants"]["B1"]["trades"]),
            "n_base": len(d["baseline_full_exit"]["trades"]),
        }

    html = """<!doctype html><html><head><meta charset="utf-8"><title>分期出场 v0.1 对照</title>
<style>
 body{margin:0;background:#0a0c10;color:#c8d2dc;font:14px/1.5 -apple-system,"PingFang SC",sans-serif}
 header{padding:18px 24px 4px} h1{margin:0;font:600 20px/1.4 inherit;color:#e6edf3}
 .sub{color:#7d8996;font-size:12px;margin-top:6px}
 .wrap{padding:10px 24px 30px;max-width:1180px}
 .card{background:#11151b;border:1px solid #1e2530;border-radius:10px;padding:14px 16px;margin-bottom:16px}
 .card h2{margin:0 0 4px;font:600 13.5px/1.4 inherit;color:#8fd3e8}
 .card .note{color:#6e7a87;font-size:11.5px;margin-bottom:8px}
 canvas{width:100%;display:block}
 .legend{display:flex;gap:16px;font-size:11.5px;color:#8b98a8;margin-top:6px;flex-wrap:wrap}
 .dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
</style></head><body>
<header><h1>分期出场 v0.1 · 五币对照</h1>
<div class="sub">2R 卖一半(腿A 50%) + 剩余半仓三种口径 · 基线=全平 2R · 2023-11~2026-11</div></header>
<div class="wrap">
 <div class="card"><h2>① 共同成交集:只换出场规则(隔离纯出场差异)</h2>
  <div class="note">同一批已放行的建议,四种出场口径各算一遍。柱高=已全平总 R。</div>
  <canvas id="c1" height="260"></canvas><div class="legend" id="lg"></div></div>
 <div class="card"><h2>② 独立占仓:各口径自己跑资金约束(真实执行)</h2>
  <div class="note">腿B 持仓更久→占用同类仓位更久→成交笔数下降。这是分期的真实成本。</div>
  <canvas id="c2" height="260"></canvas></div>
 <div class="card"><h2>③ 为什么有的币变好有的变差:两条腿的期望</h2>
  <div class="note">分期后每笔 = 0.5×腿A + 0.5×腿B。只有"腿B 期望 &gt; 全平期望"时才改善。</div>
  <canvas id="c3" height="250"></canvas>
  <div class="legend"><span><span class="dot" style="background:#5b93d6"></span>基线全平期望</span><span><span class="dot" style="background:#e8c97a"></span>腿B 期望(B1跟踪)</span><span><span class="dot" style="background:#ed7485"></span>腿B 期望(B2止损不动)</span></div></div>
</div>
<script>
window.onerror=function(m,u,l){document.title="JSERR "+m+" @"+l;};
const D=__DATA__;
const COIN_COL={"BTC":"#f7931a","ETH":"#5b93d6","SOL":"#9b6cf0","BNB":"#c9a227","AR":"#3fbf8f"};
const MODE_COL={"全平2R":"#4a5563","B1跟踪":"#42c790","B2止损不动":"#e8c97a","B3等值4R":"#5b93d6"};
const PAD={l:52,r:18,t:14,b:34};
function setup(id,hh){const c=document.getElementById(id);const dpr=window.devicePixelRatio||1;
 const w=c.clientWidth;c.width=w*dpr;c.height=hh*dpr;c.style.height=hh+'px';
 const x=c.getContext('2d');x.scale(dpr,dpr);x.font='11px -apple-system,PingFang SC,sans-serif';return {x,w,h:hh};}
function grid(s,vmin,vmax,ticks,unit,dec){dec=dec==null?0:dec;s.x.strokeStyle='#1e2530';s.x.lineWidth=1;
 for(let i=0;i<=ticks;i++){const v=vmin+(vmax-vmin)*i/ticks;const y=s.h-PAD.b-(v-vmin)/(vmax-vmin)*(s.h-PAD.t-PAD.b);
  s.x.beginPath();s.x.moveTo(PAD.l,y);s.x.lineTo(s.w-PAD.r,y);s.x.stroke();
  s.x.fillStyle='#6e7a87';s.x.fillText((v>0?'+':'')+v.toFixed(dec)+(unit===null?'':(unit||'R')),6,y+4);}
 return v=>s.h-PAD.b-(v-vmin)/(vmax-vmin)*(s.h-PAD.t-PAD.b);}
function bars(id,data,hn){const s=setup(id,hn);const allv=[];D.coins.forEach(c=>data[c].forEach(v=>allv.push(v)));
 let lo=Math.min(0,...allv),hi=Math.max(...allv);const m=(hi-lo)*0.12;lo-=m;hi+=m;
 const Y=grid(s,lo,hi,6);
 const bw=(s.w-PAD.l-PAD.r)/D.coins.length, gw=bw*0.19;
 D.coins.forEach((c,ci)=>{D.modes.forEach((md,mi)=>{const v=data[c][mi];
   const x0=PAD.l+ci*bw+bw*0.06+mi*gw;const y0=Y(Math.max(0,v)),y1=Y(Math.min(0,v));
   s.x.fillStyle=MODE_COL[md];s.x.globalAlpha=mi?0.95:0.6;
   s.x.fillRect(x0,y0,gw*0.88,Math.max(1,Math.abs(y1-y0)));s.x.globalAlpha=1;});
  const tot=data[c][0];s.x.fillStyle='#dfe7ef';s.x.fillText(c,PAD.l+ci*bw+bw*0.3,s.h-8);});
 document.getElementById('lg').innerHTML=D.modes.map(m=>`<span><span class="dot" style="background:${MODE_COL[m]}"></span>${m}</span>`).join('');
}
bars('c1',D.common,260);bars('c2',D.indep,260);
(function(){const s=setup('c3',250);
 const vals=[];D.coins.forEach(c=>{const g=D.diag[c];vals.push(g.Ebase,g.EB1,g.EB2);});
 const lo=Math.min(...vals,0)-0.15,hi=Math.max(...vals,0)+0.15;const Y=grid(s,lo,hi,5,'',2);
 const bw=(s.w-PAD.l-PAD.r)/D.coins.length,gw=bw*0.22;
 D.coins.forEach((c,ci)=>{const g=D.diag[c];[[g.Ebase,'#5b93d6'],[g.EB1,'#e8c97a'],[g.EB2,'#ed7485']].forEach(([v,col],k)=>{
  const x0=PAD.l+ci*bw+bw*0.1+k*gw;const y0=Y(Math.max(0,v)),y1=Y(Math.min(0,v));
  s.x.fillStyle=col;s.x.fillRect(x0,y0,gw*0.82,Math.max(1,Math.abs(y1-y0)));
  s.x.fillStyle='#9aa7b8';s.x.fillText((v>0?'+':'')+v.toFixed(2),x0,y0-4);});
  s.x.fillStyle='#dfe7ef';s.x.fillText(c,PAD.l+ci*bw+bw*0.28,s.h-24);
  s.x.fillStyle='#6e7a87';s.x.fillText('2R率 '+(g.hit2r*100).toFixed(0)+'%',PAD.l+ci*bw+bw*0.16,s.h-8);});
})();
</script></body></html>"""
    html = html.replace("__DATA__", json.dumps(payload, ensure_ascii=False))
    out = PA_OUT / "scaleout_v0.1/scaleout_compare.html"
    out.write_text(html, encoding="utf-8")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
