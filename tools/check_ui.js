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
console.log(`${checks} localization and keyboard safety checks passed.`);
