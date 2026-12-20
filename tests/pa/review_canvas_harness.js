// 用原始内联脚本驱动可记录的Canvas/DOM替身；不声称这等同浏览器像素或GPU验证。
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),{performance}=require('perf_hooks');
const page=fs.readFileSync(process.argv[2],'utf8');const code=page.match(/<script>([\s\S]*)<\/script>/)[1];
const captureRequested=process.argv.includes('--capture'),commands={};
const methods=['setTransform','fillRect','strokeRect','beginPath','moveTo','lineTo','stroke','fill','arc','fillText','save','restore','rect','clip','setLineDash'];
function node(id){const ctx={measureText:t=>({width:t.length*6.5})};for(const m of methods)ctx[m]=(...args)=>{if(!captureRequested||id!=='chart')return;if(m==='fillRect'&&args[0]===0&&args[1]===0)commands[id]=[];(commands[id]||(commands[id]=[])).push([m,args,{fill:ctx.fillStyle,stroke:ctx.strokeStyle,width:ctx.lineWidth,alpha:ctx.globalAlpha,align:ctx.textAlign,font:ctx.font}]);};
 return {id,clientWidth:1440,clientHeight:id==='density'?72:620,width:0,height:0,style:{},listeners:{},checked:false,disabled:false,textContent:'',children:[],
 getContext:()=>ctx,addEventListener(t,f){this.listeners[t]=f;},setPointerCapture(){},append(...items){this.children.push(...items);},replaceChildren(){this.children=[];},getBoundingClientRect(){return {left:0,top:0,width:this.clientWidth,height:this.clientHeight};}};}
const els=new Map(),document={getElementById:id=>{if(!els.has(id))els.set(id,node(id));return els.get(id);},createElement:()=>node('option')};
const queue=[],context=vm.createContext({document,console,performance,requestAnimationFrame:f=>{queue.push(f);return queue.length;},window:{devicePixelRatio:1,addEventListener(){}}});
vm.runInContext(code,context);const $=id=>document.getElementById(id),flush=()=>{let n=0;while(queue.length){assert(n++<20,'animation recursion');queue.shift()();}};flush();
const api=context.window.reviewChart,metric=()=>api.getMetrics(),run=expr=>vm.runInContext(expr,context),out={},record=(name,fn)=>{try{fn();out[name]={passed:true};}catch(e){out[name]={passed:false,error:e.stack};}};
const view=(start,count)=>{api.setView(start,count);flush();};
record('far_structure',()=>{view(0,6570);assert.equal(metric().candles,0);assert.equal(metric().points,607);assert.equal(metric().legs,606);});
record('mid_near',()=>{view(450,500);assert(metric().candleAlpha>0&&metric().candleAlpha<1);view(450,120);assert.equal(metric().candleAlpha,1);assert.equal(metric().candles,120);assert(metric().legLabels>0);});
record('lod_continuity',()=>{for(const n of [200,800]){const a=api.layers(n-.0001),b=api.layers(n+.0001);for(const key of ['candle','label','detail','width'])assert(Math.abs(a[key]-b[key])<.00001);}
 view(450.1,799.9999);const a=metric();view(450.1,800.0001);const b=metric();assert(Math.abs(a.priceLow-b.priceLow)<.001);assert(Math.abs(a.priceHigh-b.priceHigh)<.001);});
record('viewport_culling',()=>{view(1000,80);assert(metric().candles<=81);assert(metric().points<40);assert(metric().legs<40);});
record('wheel_anchor',()=>{view(1000,500);const before=metric(),fraction=.3,anchor=before.start+fraction*before.count;let prevented=false;
 $('chart').listeners.wheel({clientX:28+fraction*(1440-120),deltaY:-100,preventDefault(){prevented=true;}});flush();const after=metric();assert(prevented);assert(Math.abs(after.start+fraction*after.count-anchor)<1e-8);});
record('drag_and_bounds',()=>{view(1000,120);const c=$('chart');c.listeners.pointerdown({clientX:500,pointerId:1});c.listeners.pointermove({clientX:600});c.listeners.pointerup();flush();assert(metric().start<1000);view(-10000,1);assert.equal(metric().start,0);assert.equal(metric().count,12);view(100000,100000);assert.equal(metric().count,6570);assert.equal(metric().start,0);});
record('quick_navigation',()=>{$('recent').onclick();flush();assert.equal(metric().count,540);assert.equal(metric().start,6030);$('lock').onclick();flush();assert(metric().start<479&&metric().start+metric().count>493);$('all').onclick();flush();assert.equal(metric().count,6570);});
record('density_navigation',()=>{$('all').onclick();flush();$('density').listeners.pointerdown({clientX:28+.5*(1440-120)});flush();assert.equal(metric().count,540);assert(Math.abs(metric().start+270-3285)<1);$('density').listeners.pointermove({clientX:100});assert($('density').title.includes('豁免'));});
record('rescue_details',()=>{view(465,60);api.focusFlag(481);flush();const text=$('flagDetail').textContent;for(const s of ['admission_rule','空间约束','时间约束','严格分形','救援时刻','#482','40,084.88'])assert(text.includes(s),s);});
record('narrative_and_old',()=>{const before=run('JSON.stringify(DATA.series)');$('narrative').checked=true;$('narrative').onchange();$('compare').checked=true;$('compare').onchange();flush();assert.equal($('story').style.display,'block');assert.equal(run('JSON.stringify(DATA.series)'),before);assert.equal(run('s.old_flags.length'),36);assert.equal(run('fs.some(f=>f.index===493)'),false);assert.equal(run('s.narratives[0].points[2].index'),493);});
record('coin_switch',()=>{for(let i=1;i<5;i++){$('symbol').onchange({target:{value:String(i)}});flush();assert.notEqual(metric().symbol,'BTCUSDT');assert($('lock').disabled);assert($('narrative').disabled);}assert.equal(metric().symbol,'ARUSDT');$('symbol').onchange({target:{value:'0'}});flush();assert.equal(metric().symbol,'BTCUSDT');});
record('density_counts',()=>{assert.equal(run('density.reduce((a,b)=>a+b.normal+b.exempt,0)'),607);assert.equal(run('density.reduce((a,b)=>a+b.exempt,0)'),54);});
record('raf_coalescing',()=>{view(0,120);for(let i=0;i<100;i++)$('chart').listeners.wheel({clientX:600,deltaY:1,preventDefault(){}});assert.equal(queue.length,1);flush();});
record('mobile_geometry',()=>{$('chart').clientWidth=390;view(450,100);assert(Number.isFinite(metric().priceLow));assert(metric().candles<=101);$('chart').clientWidth=1440;view(450,100);});
record('keyboard',()=>{api.focusFlag(481);$('chart').listeners.keydown({key:'Escape'});flush();assert($('flagDetail').textContent.includes('远景看腿'));let prevented=false;$('chart').listeners.keydown({key:'ArrowRight',preventDefault(){prevented=true;}});flush();assert(prevented);});
const durations=[];for(let i=0;i<80;i++){view(500+i*20,120);durations.push(metric().drawMs);}durations.sort((a,b)=>a-b);
const previews={};if(captureRequested){for(const [name,a,n] of [['far',0,6570],['mid',450,500],['near',465,64]]){$('narrative').checked=name==='near';$('narrative').onchange();view(a,n);previews[name]=commands.chart;}}
console.log(JSON.stringify({cases:out,previews,canvas_stub_timing_ms:{median:durations[40],p95:durations[76],note:'只含JS绘制准备和Canvas替身调用；不是浏览器FPS或GPU耗时'}}));
if(Object.values(out).some(c=>!c.passed))process.exitCode=1;
