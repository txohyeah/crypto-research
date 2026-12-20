// 非浏览器检查：真实页面脚本在最小DOM/canvas桩中执行；绝不冒充目检。
const fs=require('fs'),vm=require('vm'),zlib=require('zlib');
const root=process.argv[2];
if (!root) {
  console.error('Usage: node check_all_coins_js_v01.js <all_coins_v01 directory>');
  process.exit(2);
}
class Element{
 constructor(tag='div'){this.tagName=tag;this.children=[];this.value='';this.textContent='';this.dataset={};this.style={};this.classList={toggle(){}};this.clientWidth=436;this.clientHeight=345;this.contentWindow={postMessage(){}};}
 append(e){this.children.push(e);if(this.tagName==='select'&&!this.value)this.value=e.value;}
 replaceChildren(...items){this.children=items;}
 getContext(){return new Proxy({},{get:(obj,key)=>key in obj?obj[key]:(()=>{}),set:(obj,key,value)=>(obj[key]=value,true)});}
}
(async()=>{
 const cases=JSON.parse(fs.readFileSync(`${root}/visual_cases.json`));const results=[];
 for(const coin of ['btc','eth','sol','ar','bnb']){
  const html=fs.readFileSync(`${root}/charts/${coin}.html`,'utf8');const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);if(scripts.length!==1)throw new Error('Outer script count');
  const nodes={};for(const id of ['title','book','source','kind','search','counter','warning','overview','prev','next','expand','local','mini','miniCaption','detail','rows'])nodes[id]=new Element(['book','source','kind'].includes(id)?'select':'div');
  nodes.source.value='trades';nodes.kind.value='all';
  const doc={title:'',getElementById:id=>nodes[id],createElement:tag=>new Element(tag)};
  const context=vm.createContext({document:doc,window:{devicePixelRatio:1,addEventListener(){}},console,atob,Blob,Response,DecompressionStream,Uint8Array,Math,Number,String,JSON,Date,Promise,Set,Map});
  new vm.Script(scripts[0]).runInContext(context);
  vm.runInContext("$('book').value='V0/V5b';refresh();",context);
  const list=[];
  for(const c of cases.filter(c=>c.coin===coin)){
   vm.runInContext(`selectRow(${c.table_index})`,context);
   if(Number(nodes.mini.dataset.entryIndex)!==c.index)throw new Error('Selected entry index mismatch');
   if(nodes.mini.dataset.end-nodes.mini.dataset.start+1!==61)throw new Error('Mini not 61');
   const out=c.exit_index>nodes.mini.dataset.end;
   if(out){if(nodes.mini.dataset.exitVisible!==false)throw new Error('Exit falsely shown');nodes.expand.onclick();}
   if(nodes.mini.dataset.exitVisible!==true)throw new Error('Exit not visible after expansion');
   if(!nodes.detail.textContent.includes('stop=')||!nodes.detail.textContent.includes('RSI6'))throw new Error('Details missing');
   list.push({...c,mini61:true,expanded_exit_visible:true});
  }
  for(const key of vm.runInContext('D.keys',context)){
   nodes.book.value=key;nodes.source.value='trades';nodes.kind.value='all';vm.runInContext('refresh()',context);
   if(nodes.rows.children.length!==vm.runInContext(`D.trades[${JSON.stringify(key)}].length`,context))throw new Error('Trade table count');
   nodes.source.value='pool';vm.runInContext('refresh()',context);
   if(nodes.rows.children.length!==vm.runInContext(`D.pool[${JSON.stringify(key.split('/')[0])}].length`,context))throw new Error('Pool count');
  }
  const encoded=vm.runInContext('D.base_html_gzip',context);const base=zlib.gunzipSync(Buffer.from(encoded,'base64')).toString('utf8');
  for(const m of base.matchAll(/<script>([\s\S]*?)<\/script>/g))new vm.Script(m[1]);
  results.push({coin,status:'pass_non_browser_only',cases:list});
  console.log(coin,'Node DOM/canvas stub checks PASS');
 }
 fs.writeFileSync(`${root}/non_browser_js_validation.json`,JSON.stringify({actual_browser:false,description:'仅脚本执行与数据检查，不算真实浏览器目检',results},null,2)+'\n');
})().catch(error=>{console.error(error);process.exitCode=1;});
