// Canvas坐标回归；不把DOM替身当作浏览器CSS布局验证。
const fs=require('fs');
const bootstrap=fs.readFileSync(__dirname+'/review_canvas_harness.js','utf8').split("record('far_structure'")[0];
eval(bootstrap+String.raw`
for(const [width,height] of [[1920,1080],[2560,1440]]){
 record(width+'x'+height,()=>{
  $('chart').clientWidth=width;$('chart').clientHeight=height-540;
  for(const [a,n] of [[0,6570],[450,100],[465,64]]){
   view(a,n);
   const texts=commands.chart.filter(c=>c[0]==='fillText');
   const reviewed=texts.find(c=>c[1][0]==='事后'),observed=texts.find(c=>c[1][0]==='当时');
   assert(reviewed&&observed);assert(observed[1][2]-reviewed[1][2]>=14);
   const prices=texts.filter(c=>c[1][1]===width-92+12&&/^\d/.test(c[1][0]));
   assert.equal(prices.length,6);
   assert(Math.max(...prices.map(c=>c[1][2]))+4<=reviewed[1][2]-10);
   assert(observed[1][2]+4<$('chart').clientHeight-13);
   api.focusFlag(481);flush();
   assert($('barDetail').textContent.includes('O '));assert($('barDetail').textContent.includes(' C '));
   assert($('flagDetail').textContent.includes('admission_rule'));
  }
 });
}
console.log(JSON.stringify(out));if(Object.values(out).some(r=>!r.passed))process.exitCode=1;
`);
