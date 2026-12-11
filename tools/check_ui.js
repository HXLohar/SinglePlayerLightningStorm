'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const root=path.join(__dirname,'../lightning_storm/ui');
const code=fs.readFileSync(path.join(root,'i18n.js'),'utf8');
const context=vm.createContext({console});
vm.runInContext(code+'\nthis.catalog=messages;this.localeList=languages;this.translate=t;this.selectLocale=value=>language=value;',context);
let checks=0;
for(const [key,row] of Object.entries(context.catalog)){
  assert.equal(row.length,4,key);
  const placeholders=text=>[...text.matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort();
  for(let i=0;i<4;i++){assert.equal(typeof row[i],'string',key);assert.ok(row[i].trim(),key);assert.deepEqual(placeholders(row[i]),placeholders(row[2]),key);checks++;}
}
for(const file of ['app.js','presentations.js','index.html']){
  const source=fs.readFileSync(path.join(root,file),'utf8');
  const keys=file.endsWith('.html')?[...source.matchAll(/data-i18n(?:-aria)?="([^"]+)"/g)].map(m=>m[1]):[...source.matchAll(/\bt\('([^']+)'/g)].map(m=>m[1]);
  for(const key of keys){assert.ok(context.catalog[key],file+': '+key);checks++;}
}
for(const locale of context.localeList){context.selectLocale(locale);assert.ok(context.translate('youWon',{amount:'1,234'}).includes('1,234'));assert.ok(!context.translate('rtp',{numbers:'95.13',storm:'95.12',x:'95.13',full:'95.1291'}).includes('{'));checks++;}
const keySource=fs.readFileSync(path.join(root,'app.js'),'utf8').split('\n').find(line=>line.includes("document.addEventListener('keydown',")).trim();
const keyHandler=vm.runInNewContext('('+keySource.slice("document.addEventListener('keydown',".length,-2)+')');
for(const modifier of ['ctrlKey','altKey','metaKey','shiftKey','isComposing']){assert.doesNotThrow(()=>keyHandler({code:'Space',repeat:false,[modifier]:true}),modifier+' must not start a round');checks++;}
const appSource=fs.readFileSync(path.join(root,'app.js'),'utf8');
const axisContext=vm.createContext({});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function cents('))+'\n'+appSource.slice(appSource.indexOf('function chartAxis('),appSource.indexOf('function renderChart('))+'\nthis.axis=chartAxis;',axisContext);
const points=values=>values.map(value=>({balance:String(value)}));
const actual=points([10000,20000]),mean=points([10000,15000]),best=points([10000,200000]);
assert.equal(axisContext.axis([actual,mean]).top,2500000n);checks++;
assert.equal(axisContext.axis([actual,mean,best]).top,25000000n);checks++;
assert.equal(axisContext.axis([points([10000])]).top,1200000n);checks++;
for(const rows of [[actual,mean],[actual,best],[points(['1000000000000000000000000000000'])]]){const axis=axisContext.axis(rows);assert.ok(axis.step%100000n===0n&&axis.ticks.every(value=>value%100000n===0n));assert.ok(axis.top>=1200000n);checks++;}
const negativeAxis=axisContext.axis([actual,points([10000,-5898.56])]);
assert.ok(negativeAxis.bottom<-589856n&&negativeAxis.ticks.includes(0n));checks++;
vm.runInContext(appSource.slice(appSource.indexOf('function chartLabels('),appSource.indexOf('function renderChart('))+'\nthis.place=chartLabels;',axisContext);
for(const y of [35,40,100,190,195]){
  const labels=axisContext.place(['actual','best','mean','worst'].map((key,i)=>({key,y:y+i/10})));
  assert.equal(labels[0].center,y);checks++;
  labels.forEach((p,i)=>labels.slice(i+1).forEach(q=>{assert.ok(Math.abs(p.center-q.center)>=36);checks++;}));
}
const tied=axisContext.place(['actual','best','mean','worst'].map(key=>({key,y:100,value:'7000.00'})));
assert.equal(tied[0].center,100);assert.deepEqual([...tied].sort((a,b)=>a.center-b.center).map(p=>p.key),['best','mean','actual','worst']);checks+=2;
for(const a of [35,100,195])for(const b of [35,100,195])for(const c of [35,100,195])for(const d of [35,100,195]){
  const labels=axisContext.place(['actual','best','mean','worst'].map((key,i)=>({key,y:[a,b,c,d][i]})));
  assert.equal(labels[0].center,a);assert.ok(labels.every((p,i)=>labels.slice(i+1).every(q=>Math.abs(p.center-q.center)>=36)));
  const order=[...labels].sort((p,q)=>p.center-q.center),priority={best:0,mean:1,actual:2,worst:3};assert.ok(order.every((p,i)=>!i||order[i-1].y<p.y||(order[i-1].y===p.y&&priority[order[i-1].key]<priority[p.key])));assert.ok(labels.every(p=>p.center-17>=-100&&p.center+17<=330));checks++;
}
const presentationSource=fs.readFileSync(path.join(root,'presentations.js'),'utf8');
const stripContext=vm.createContext({});vm.runInContext(presentationSource.split('\n').find(line=>line.startsWith('function monsterStrip('))+'\nthis.strip=monsterStrip;',stripContext);
for(const reels of [[['Regular',12],['Special',2],['Regular',4]],[['Regular',3],['Regular',20],['Global',5]]])for(let i=0;i<3;i++){const strip=stripContext.strip(reels,i);assert.equal(JSON.stringify(strip.items[strip.landing]),JSON.stringify(reels[i]));assert.equal(strip.items.slice(strip.landing-1,strip.landing+2).length,3);checks++;}
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function timelineStart('))+'\nthis.start=timelineStart;',axisContext);
assert.equal(axisContext.start(points([10,20,30,40]),points([10,20,35,45])),1);checks++;
assert.equal(axisContext.start(points([10,20,30]),points([10,20,30])),-1);checks++;
assert.equal(axisContext.start(points([10,20,30]),points([10,22,30])),0);checks++;
const clicks=[],keyContext=vm.createContext({busy:false,state:{pending:{phase:'choice',wheel:{bonus:'StormBonus'}}},$:()=>({hidden:false}),document:{querySelector:selector=>selector==='dialog[open]'?null:{disabled:false,click:()=>clicks.push(Number(selector.match(/data-choice="(\d)"/)[1]))}}});
const stormKeys=vm.runInContext('('+keySource.slice("document.addEventListener('keydown',".length,-2)+')',keyContext);
for(const code of ['Digit1','Digit2','Digit3','Numpad1','Numpad2','Numpad3']){stormKeys({code,target:{closest:()=>null},preventDefault(){}});checks++;}
assert.deepEqual(clicks,[0,1,2,0,1,2]);checks++;
keyContext.state.pending.wheel.bonus='HotSpot';stormKeys({code:'Digit1',target:{closest:()=>null},preventDefault(){}});assert.equal(clicks.length,6);checks++;
const marker=vm.runInNewContext(appSource.split('\n').find(line=>line.startsWith('function fireballDoubleMarkup('))+'\nfireballDoubleMarkup');
for(const count of [0,1,3]){assert.equal((marker(count).match(/fire-double-marker/g)||[]).length,count);checks++;}


const ordered=axisContext.place([{key:'actual',y:140,amount:-1451500n},{key:'mean',y:130,amount:-1260389n},{key:'best',y:35,amount:588500n},{key:'worst',y:160,amount:-1866500n}]);assert.ok(ordered.find(p=>p.key==='mean').center<ordered[0].center);assert.equal(ordered[0].center,140);checks++;
const precise=axisContext.place([{key:'actual',y:100,amount:10000n},{key:'best',y:100,amount:9999n}]);assert.ok(precise[0].center<precise[1].center);checks++;
console.log(`${checks} localization, keyboard, reels and chart checks passed.`);
