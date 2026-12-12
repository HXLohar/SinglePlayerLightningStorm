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
  assert.equal(labels[0].center,Math.max(55,Math.min(y,257)));checks++;
  labels.forEach((p,i)=>labels.slice(i+1).forEach(q=>{assert.ok(Math.abs(p.center-q.center)>=36);checks++;}));
}
const tied=axisContext.place(['actual','best','mean','worst'].map(key=>({key,y:100,value:'7000.00'})));
assert.equal(tied[0].center,127);assert.deepEqual([...tied].sort((a,b)=>a.center-b.center).map(p=>p.key),['best','mean','actual','worst']);checks+=2;
for(const a of [35,175,315])for(const b of [35,175,315])for(const c of [35,175,315])for(const d of [35,175,315]){
  const labels=axisContext.place(['actual','best','mean','worst'].map((key,i)=>({key,y:[a,b,c,d][i]})));
  assert.ok(labels.every((p,i)=>labels.slice(i+1).every(q=>Math.abs(p.center-q.center)>=36)));
  const order=[...labels].sort((p,q)=>p.center-q.center),priority={best:0,mean:1,actual:2,worst:3};assert.ok(order.every((p,i)=>!i||order[i-1].y<p.y||(order[i-1].y===p.y&&priority[order[i-1].key]<priority[p.key])));const rank=order.findIndex(p=>p.key==='actual');assert.equal(labels[0].center,Math.max(55+rank*36,Math.min(a,365-(3-rank)*36)));assert.ok(labels.every(p=>p.center-17>=38&&p.center+17<=382));checks++;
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


let clock=0,frameId=0,randomPicks=0;const frames=new Map(),bar={value:8},timerText={};
const timerState={pending:{id:'hot-timeout',phase:'choice'}};
const timerContext=vm.createContext({state:timerState,busy:false,autoLeft:0,performance:{now:()=>clock},requestAnimationFrame:fn=>{frames.set(++frameId,fn);return frameId;},cancelAnimationFrame:id=>frames.delete(id),t:(key,values)=>String(values.seconds),$:()=>({querySelector:selector=>selector==='[data-random-choice]'?{click:()=>{randomPicks++;timerState.pending.phase='bonus';}}:selector.endsWith('progress')?bar:timerText})});
vm.runInContext('let choiceCountdown=null;'+appSource.slice(appSource.indexOf('function stopChoiceCountdown('),appSource.indexOf('function renderChoice('))+';this.start=startChoiceCountdown;this.stop=stopChoiceCountdown;this.timer=()=>choiceCountdown;',timerContext);
const tickTimer=now=>{clock=now;const id=timerContext.timer().frame,fn=frames.get(id);frames.delete(id);fn(now);};
timerContext.start(timerState.pending);tickTimer(0);assert.equal(bar.max,8);checks++;assert.equal(bar.value,8);tickTimer(7999);assert.equal(randomPicks,0);timerContext.start(timerState.pending);assert.equal(timerContext.timer().deadline,8000);tickTimer(8000);assert.equal(randomPicks,1);checks+=4;
timerContext.stop();clock=10000;timerState.pending={id:'storm-timeout',phase:'choice'};timerContext.start(timerState.pending);timerContext.busy=true;tickTimer(18000);assert.equal(randomPicks,1);timerContext.busy=false;tickTimer(18001);assert.equal(randomPicks,2);checks+=2;
timerContext.stop();clock=20000;timerState.pending={id:'manual',phase:'choice'};timerContext.start(timerState.pending);timerState.pending.phase='bonus';tickTimer(20001);assert.equal(timerContext.timer(),null);assert.equal(frames.size,0);assert.equal(randomPicks,2);checks+=3;


for(const [i,bonus] of ['HotSpot','StormBonus'].entries()){timerContext.stop();timerContext.autoLeft=2;const began=30000+i*10000;clock=began;timerState.pending={id:bonus+'-auto',phase:'choice'};const before=randomPicks;timerContext.start(timerState.pending);tickTimer(began);assert.equal(bar.max,5);assert.equal(bar.value,5);tickTimer(began+4999);assert.equal(randomPicks,before);timerContext.autoLeft=0;timerContext.start(timerState.pending);assert.equal(timerContext.timer().deadline,began+5000);assert.equal(timerContext.timer().seconds,5);tickTimer(began+5000);assert.equal(randomPicks,before+1);checks+=6;}timerContext.stop();
const halveContext=vm.createContext({busy:false,state:{pending:null},autoLeft:0,chipBets:[0n,10n,20n,30n,40n,50n,250n,1000n,1000000000000000000000000000001n],updateWager(){}});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function halveBets('))+';this.halve=halveBets;',halveContext);halveContext.halve();assert.deepEqual([...halveContext.chipBets],[0n,10n,10n,10n,20n,20n,120n,500n,500000000000000000000000000000n]);checks++;
for(const flag of ['busy','autoLeft']){const before=[...halveContext.chipBets];halveContext[flag]=1;halveContext.halve();assert.deepEqual([...halveContext.chipBets],before);halveContext[flag]=0;checks++;}
halveContext.state.pending={phase:'wheel'};const beforeHalf=[...halveContext.chipBets];halveContext.halve();assert.deepEqual([...halveContext.chipBets],beforeHalf);checks++;
let closedFeature=0,singleSpins=0,hasFeature=true;const autoButton={id:'auto-spin',matches:()=>false};
const focusContext=vm.createContext({busy:false,state:{pending:null},$:id=>({hidden:false,disabled:false,querySelector:()=>hasFeature?{}:null}),document:{querySelector:()=>null},closeBonus:()=>closedFeature++,spinRound:()=>singleSpins++});
const focusedSpace=vm.runInContext('('+keySource.slice("document.addEventListener('keydown',".length,-2)+')',focusContext);
const spaceEvent=()=>({code:'Space',target:{closest:selector=>selector==='#auto-spin,#auto-more'||selector==='button'?autoButton:null},preventDefault(){this.defaultPrevented=true;}});
let space=spaceEvent();focusedSpace(space);assert.ok(space.defaultPrevented);assert.equal(closedFeature,1);assert.equal(singleSpins,0);checks+=3;
focusContext.busy=true;space=spaceEvent();focusedSpace(space);assert.ok(space.defaultPrevented);assert.equal(closedFeature,1);focusContext.busy=false;checks+=2;
hasFeature=false;space=spaceEvent();focusedSpace(space);assert.ok(space.defaultPrevented);assert.equal(singleSpins,1);checks+=2;

hasFeature=true;autoButton.id='auto-more';space=spaceEvent();focusedSpace(space);assert.ok(space.defaultPrevented);assert.equal(closedFeature,2);checks+=2;

async function checkAutoSpins(){
  let spins=0,gaps=[],stoppedFunds=0;
  const model={active:true,pending:null,save_name:'auto-test',balance:'10000',completed_rounds:0,degenerate_mode:false};
  const autoContext=vm.createContext({spotLimit:()=>100000n,autoLeft:0,autoRun:0,busy:false,state:model,chipBets:[10n],$:()=>({hidden:false}),lockControls(){},wagerCost:()=>20n,t:key=>key,toast:key=>{if(key==='autoStoppedFunds')stoppedFunds++;},delay:async ms=>gaps.push(ms),spinRound:async(skipped,automatic)=>{assert.equal(skipped,false);assert.equal(automatic,true);spins++;model.completed_rounds++;model.balance=String(BigInt(model.balance)-20n);}});
  vm.runInContext(appSource.slice(appSource.indexOf('async function toggleAutoSpin('),appSource.indexOf('function renderState('))+';this.toggle=toggleAutoSpin;',autoContext);
  await autoContext.toggle();assert.equal(spins,10);assert.deepEqual(gaps,Array(9).fill(300));assert.equal(autoContext.autoLeft,0);checks+=3;
  for(const rounds of [25,50,100]){spins=0;gaps=[];model.balance='10000';await autoContext.toggle(rounds);assert.equal(spins,rounds);assert.deepEqual(gaps,Array(rounds-1).fill(300));assert.equal(autoContext.autoLeft,0);checks+=3;}
  const beforeInvalid=spins;await autoContext.toggle(15);assert.equal(spins,beforeInvalid);checks++;
  spins=0;gaps=[];model.balance='39';await autoContext.toggle();assert.equal(spins,1);assert.equal(stoppedFunds,1);assert.equal(autoContext.autoLeft,0);checks+=3;
  spins=0;model.balance='-33480';model.balance_floor='-33500';model.degenerate_mode=true;await autoContext.toggle();assert.equal(spins,1);assert.equal(model.balance,'-33500');checks+=2;delete model.balance_floor;model.degenerate_mode=false;
  spins=0;model.balance='10000';autoContext.delay=async ms=>{if(ms===300)await autoContext.toggle();};await autoContext.toggle();assert.equal(spins,1);assert.equal(autoContext.autoLeft,0);checks+=2;
  spins=0;let polls=0;autoContext.spinRound=async()=>{spins++;model.pending={phase:'choice'};};autoContext.delay=async ms=>{assert.equal(ms,50);polls++;await autoContext.toggle();};await autoContext.toggle();assert.equal(spins,1);assert.equal(polls,1);assert.ok(model.pending);assert.equal(autoContext.autoLeft,0);checks+=4;
  const recovery=vm.createContext({busy:false,autoLeft:3,autoRun:4,lockControls(){},console:{warn(){}},toast(){},t:key=>key,api:async()=>({state:{pending:{phase:'choice'}}}),renderState(){}});vm.runInContext(appSource.slice(appSource.indexOf('async function action('),appSource.indexOf('function renderBetLabels('))+';this.run=action;',recovery);await recovery.run(async()=>{throw Error('offline');});assert.equal(recovery.autoLeft,0);assert.equal(recovery.autoRun,5);assert.equal(recovery.busy,false);checks+=3;
  model.pending=null;spins=0;polls=0;autoContext.spinRound=async()=>{spins++;model.pending={phase:'choice'};};autoContext.delay=async ms=>{if(ms===50){polls++;model.pending=null;model.completed_rounds++;}else if(ms===300)await autoContext.toggle();};await autoContext.toggle();assert.equal(spins,1);assert.equal(polls,1);assert.equal(model.pending,null);checks+=3;
}
// Ape activation requires a continuous six-second hold and can be cancelled.
let heldCallback=null,holdDelay=null,apePrompts=0;
const apeState={degenerate_mode:true,ape_mode:false,pending:null};
const holdContext=vm.createContext({apeHold:null,busy:false,autoLeft:0,state:apeState,setTimeout:(fn,ms)=>{heldCallback=fn;holdDelay=ms;return 1;},clearTimeout:()=>{heldCallback=null;},$:()=>({showModal:()=>apePrompts++})});
vm.runInContext(appSource.slice(appSource.indexOf('function cancelApeHold('),appSource.indexOf('async function extremeAutoSpin('))+';this.start=startApeHold;this.cancel=cancelApeHold;',holdContext);
holdContext.start();assert.equal(holdDelay,6000);assert.equal(apePrompts,0);heldCallback();assert.equal(apePrompts,1);checks+=3;
holdContext.start();holdContext.cancel();assert.equal(heldCallback,null);checks++;
for(const field of ['ape_mode','pending']){apeState[field]=true;holdContext.start();assert.equal(heldCallback,null);apeState[field]=false;checks++;}
apeState.degenerate_mode=false;holdContext.start();assert.equal(heldCallback,null);checks++;
apeState.degenerate_mode=true;holdContext.start();holdContext.busy=true;heldCallback();assert.equal(apePrompts,1);checks++;
const budget=vm.createContext({chipBets:[],spotLimit:()=>100000n,state:{balance:'6000',degenerate_mode:true,ape_mode:false,balance_floor:'-30000'},cost:6000n,wagerCost:()=>budget.cost});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function wagerProblem('))+';this.problem=wagerProblem;',budget);
assert.equal(budget.problem(),null);budget.cost=6010n;assert.equal(budget.problem(),'debtWagerLimit');budget.state.balance='-30000';budget.cost=10n;assert.equal(budget.problem(),'autoStoppedFunds');budget.state.ape_mode=true;budget.state.balance_floor=null;assert.equal(budget.problem(),null);budget.cost=5000n;assert.equal(budget.problem(),null);budget.cost=5010n;assert.equal(budget.problem(),null);budget.state.ape_mode=false;assert.equal(budget.problem(),'debtWagerLimit');checks+=7;
const durationContext=vm.createContext({});vm.runInContext(appSource.split('\n').find(line=>line.startsWith('const extremeDurations='))+';this.durations=extremeDurations;',durationContext);assert.deepEqual({...durationContext.durations},{100:2000,250:5000,500:10000,1000:20000,2000:40000,100000:null,1000000:null});checks++;
const optionsContext=vm.createContext({extremeDurations:durationContext.durations,t:context.translate,money:value=>BigInt(value).toLocaleString('en-US')});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function extremeOptionsMarkup('))+';this.options=extremeOptionsMarkup;',optionsContext);
for(const locale of context.localeList){context.selectLocale(locale);const normal=optionsContext.options(),drunk=optionsContext.options(true);assert.equal((normal.match(/data-extreme-rounds=/g)||[]).length,5);assert.equal((drunk.match(/data-extreme-rounds=/g)||[]).length,2);for(const count of ['100,000','1,000,000'])assert.ok(drunk.includes(context.translate('roundsCount',{count})));assert.ok(!/Stupid|Estúpido|愚蠢|null|seconds/.test(drunk));checks+=5;}
context.selectLocale('en');
const estimateContext=vm.createContext({t:context.translate});vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function extremeEstimate('))+';this.estimate=extremeEstimate;',estimateContext);
assert.equal(estimateContext.estimate(10,100,4999),context.translate('estimatingRemaining'));assert.equal(estimateContext.estimate(0,100,6000),context.translate('estimatingRemaining'));assert.ok(estimateContext.estimate(10,100,5000).endsWith('00:00:45'));assert.ok(estimateContext.estimate(20,100,5000).endsWith('00:00:20'));assert.ok(estimateContext.estimate(1,1000000,5000).endsWith('1388:53:15'));assert.ok(estimateContext.estimate(100,100,5000).endsWith('00:00:00'));checks+=6;
const progressNodes={'extreme-progress':{},'extreme-progress-text':{}};
const progressContext=vm.createContext({$:id=>progressNodes[id]});vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function renderExtremeProgress('))+';this.render=renderExtremeProgress;',progressContext);
for(const [done,total] of [[0,100],[37,100],[100,100],[1,2000]]){progressContext.render(done,total);assert.equal(progressNodes['extreme-progress'].max,total);assert.equal(progressNodes['extreme-progress'].value,done);assert.equal(progressNodes['extreme-progress-text'].textContent,done+' / '+total);checks+=3;}
const topContext=vm.createContext({icons:{Fireball:'fire',HotSpot:'hot',StormBonus:'storm'},names:{Fireball:'Fireball',HotSpot:'Hot Zone',StormBonus:'Storm'},t:key=>key,multiplier:value=>value+'×',boostTier:value=>value>=25?'gold':value>=10?'purple':value>=5?'blue':'green'});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function extremeTopMarkup('))+';this.render=extremeTopMarkup;',topContext);
const topHtml=topContext.render({Fireball:[{sequence:7,number:4,multiplier:500,boost:50,mean:null,participated:false}],HotSpot:[{sequence:9,number:12,multiplier:100,boost:2,mean:22.036,participated:true}],StormBonus:[]});assert.ok(topHtml.includes('#7')&&topHtml.includes('500×')&&topHtml.includes('boost-gold')&&topHtml.includes('×50'));assert.ok(topHtml.includes('boost-green')&&topHtml.includes('22.04×'));assert.ok(topHtml.includes('batch-win-number')&&topHtml.includes('>#4</span>')&&topHtml.includes('>#12</span>'));checks++;assert.equal((topHtml.match(/batch-missed/g)||[]).length,1);checks++;assert.ok(!topHtml.includes('null')&&topHtml.includes('data-top-bonus="StormBonus"'));checks+=3;
const summaryNodes={'extreme-completed':{},'extreme-summary':{},'extreme-summary-heading':{}},summaryContext=vm.createContext({$:id=>summaryNodes[id],t:(key,values)=>key==='roundRange'?'#'+values.first+'–#'+values.last:values?values.count+' / '+values.total:key,money:value=>String(value),signed:value=>(BigInt(value)>0n?'+':'')+value,icons:{},extremeTopMarkup:()=>'',esc:value=>value,errorMessage:value=>value});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function renderExtremeSummary('))+';this.render=renderExtremeSummary;',summaryContext);
for(const [net,tone] of [['100','gain'],['-100','loss'],['0','even']]){summaryContext.render({net,completed:100,requested:100,first_sequence:101,last_sequence:200,total_bet:1000,payout:1000n+BigInt(net),outcomes:{},top_results:{},balance_after:'987654321'});assert.ok(summaryNodes['extreme-summary'].innerHTML.includes('batch-net '+tone));assert.ok(!summaryNodes['extreme-summary'].innerHTML.includes('987654321'));assert.ok(summaryNodes['extreme-completed'].innerHTML.includes('100 / 100')&&summaryNodes['extreme-completed'].innerHTML.includes('#101–#200'));checks+=3;}
const capRuntime=vm.createContext({state:{ape_mode:true,degenerate_mode:true,balance:'-10000',balance_floor:null},busy:false,autoLeft:0,chipValue:10000,chipBets:Array(22).fill(0n),updateWager(){},toast(){},t:key=>key,money:value=>String(value)});
vm.runInContext(appSource.split('\n').filter(line=>['function spotLimit(','function addBets(','function doubledBets(','function canDoubleBets(','function doubleBets(','function wagerCost(','function wagerProblem('].some(prefix=>line.startsWith(prefix))).join('\n')+';this.add=addBets;this.double=doubleBets;this.can=canDoubleBets;this.problem=wagerProblem;',capRuntime);
for(const [index,limit] of [[0,100000n],[19,100000n],[20,50000n],[21,30000n]]){capRuntime.chipBets.fill(0n);capRuntime.chipBets[index]=limit/2n;assert.ok(capRuntime.can());capRuntime.double();assert.equal(capRuntime.chipBets[index],limit);assert.equal(capRuntime.can(),false);const before=[...capRuntime.chipBets];capRuntime.double();capRuntime.add([index]);assert.deepEqual([...capRuntime.chipBets],before);checks+=4;}
capRuntime.chipBets.fill(0n);capRuntime.chipBets[0]=100000n;capRuntime.add(Array.from({length:20},(_,i)=>i));assert.equal(capRuntime.chipBets[0],100000n);assert.ok(capRuntime.chipBets.slice(1,20).every(value=>value===10000n));assert.equal(capRuntime.chipBets[20]+capRuntime.chipBets[21],0n);checks+=3;
capRuntime.chipBets.fill(0n);capRuntime.chipBets[0]=10000n;assert.equal(capRuntime.problem(),null);capRuntime.state.ape_mode=false;assert.equal(capRuntime.problem(),'debtWagerLimit');assert.equal(capRuntime.can(),false);capRuntime.state.ape_mode=true;capRuntime.chipBets[0]=100010n;assert.equal(capRuntime.problem(),'betLimitsHelp');checks+=4;
capRuntime.chipBets.fill(0n);capRuntime.chipBets[0]=10000n;capRuntime.busy=true;capRuntime.add([0]);capRuntime.double();assert.equal(capRuntime.chipBets[0],10000n);checks++;capRuntime.busy=false;capRuntime.state.ape_mode=false;capRuntime.state.balance='1000000';assert.ok(capRuntime.can());checks++;
capRuntime.chipBets.fill(0n);capRuntime.chipBets[0]=50010n;capRuntime.state.balance='100000';assert.ok(capRuntime.can());capRuntime.double();assert.equal(capRuntime.chipBets[0],100000n);checks+=2;
capRuntime.chipBets[0]=50010n;capRuntime.state.balance='99990';assert.equal(capRuntime.can(),false);capRuntime.double();assert.equal(capRuntime.chipBets[0],50010n);checks+=2;
capRuntime.state.ape_mode=true;capRuntime.state.balance='-10000';capRuntime.chipBets[0]=100000n;capRuntime.chipBets[1]=70n;capRuntime.chipBets[20]=25010n;capRuntime.chipBets[21]=15010n;capRuntime.double();assert.deepEqual([capRuntime.chipBets[0],capRuntime.chipBets[1],capRuntime.chipBets[20],capRuntime.chipBets[21]],[100000n,140n,50000n,30000n]);checks++;
for(const flag of ['busy','autoLeft']){capRuntime[flag]=1;const before=[...capRuntime.chipBets];capRuntime.double();assert.deepEqual([...capRuntime.chipBets],before);capRuntime[flag]=0;checks++;}
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function chartDragRange('))+';this.range=chartDragRange;',axisContext);
for(const [from,to,count,expected] of [[249,567,101,{start:20,end:60}],[567,249,101,{start:20,end:60}],[-100,2000,101,{start:0,end:100}],[400,405,101,null],[400,400,101,null],[90,885,1,null],[500,510,2,null]]){assert.equal(JSON.stringify(axisContext.range(from,to,count)),JSON.stringify(expected));checks++;}
for(const locale of ['en','es']){context.selectLocale(locale);assert.equal(context.translate('notPlaying'),'MISSED');assert.equal(context.translate('youDidNotPlay'),'MISSED');checks+=2;}
const recentNode={},recentRuntime=vm.createContext({state:{recent_rounds:[{sequence:1,wheel:{bonus:null,number:null,boost:1},net:-10,participated:false,skipped:false},{sequence:2,wheel:{bonus:'Fireball',number:4,boost:1},net:-10,display_multiplier:100,participated:false,skipped:false},{sequence:3,wheel:{bonus:'HotSpot',number:5,boost:2},net:100,display_multiplier:20,final_summary:{mean:21},participated:true,skipped:false},{sequence:4,wheel:{bonus:'StormBonus',number:6,boost:1},net:0,display_multiplier:30,participated:false,skipped:true}]},$:()=>recentNode,t:key=>key,icons:{Leaf:'leaf',Fireball:'fire',HotSpot:'hot',StormBonus:'storm'},multiplier:value=>value+'×',signed:String,boostTier:()=> 'green'});
vm.runInContext(appSource.split('\n').find(line=>line.startsWith('function renderRecent('))+';renderRecent();',recentRuntime);assert.equal((recentNode.innerHTML.match(/recent-missed/g)||[]).length,1);assert.ok(!recentNode.innerHTML.includes('recent-status'));assert.ok(recentNode.innerHTML.includes('recent-missed">notPlaying</span></div></div>'));checks+=3;
const rtpContext=vm.createContext({});vm.runInContext(appSource.split('\n').filter(line=>line.startsWith('function cents(')||line.startsWith('function fixedRtpSeries(')).join('\n')+';this.series=fixedRtpSeries;this.cents=cents;',rtpContext);
const rtpInput=[{sequence:0,balance:'10000',total_bet:'0',skipped:false},{sequence:1,balance:'0',total_bet:'1000',skipped:false},{sequence:2,balance:'0',total_bet:'999999',skipped:true},{sequence:3,balance:'0',total_bet:'500',skipped:false}];
for(const [rate,last] of [['70.00','9550.00'],['80.00','9700.00'],['87.00','9805.00'],['90.00','9850.00'],['93.00','9895.00'],['95.12','9926.80'],['97.00','9955.00'],['98.50','9977.50'],['100.50','10007.50'],['102.00','10030.00'],['105.00','10075.00'],['110.00','10150.00'],['120.00','10300.00']]){const rows=rtpContext.series(rtpInput,rate);assert.equal(rows.at(-1).balance,last);assert.equal(rows[1].balance,rows[2].balance);assert.equal(rows[0].balance,'10000.00');checks+=3;}
const fractional=rtpContext.series([{balance:'100',total_bet:'0'},...Array.from({length:10},(_,i)=>({sequence:i+1,balance:'100',total_bet:'1'}))],'95.12');assert.equal(fractional.at(-1).balance,'99.51');checks++;
const huge='1000000000000000000000000000000',hugeRtp=rtpContext.series([{balance:huge},{balance:huge,total_bet:huge}],'105.00');assert.equal(rtpContext.cents(hugeRtp[1].balance),BigInt(huge)*105n);checks++;
assert.equal(rtpContext.series([{balance:'0'},{balance:'0',total_bet:'1'}],'87.00')[1].balance,'-0.13');checks++;
const tiedFive=axisContext.place(['actual','best','mean','worst','rtp'].map(key=>({key,y:100,amount:700000n})));assert.deepEqual([...tiedFive].sort((a,b)=>a.center-b.center).map(p=>p.key),['best','mean','actual','worst','rtp']);assert.equal(tiedFive[0].center,127);checks+=2;
async function checkExtremeCompletion(rounds=100){
  let shown=false,rendered=0;
  const stage={classList:{remove(){}},replaceChildren(){}},button={disabled:true,focus(){}},dialog={showModal(){shown=true;},close(){shown=false;}},nodes={'stage':stage,'view-extreme-results':button,'stop-extreme':{},'extreme-eta':{},'extreme-progress-heading':{},'extreme-progress':{setAttribute(){}},'extreme-progress-dialog':dialog,'extreme-summary-dialog':{showModal(){rendered++;}}};
  const response={summary:{completed:rounds,requested:rounds},state:{save_name:'fast',last_round:null}};
  const runtime=vm.createContext({state:{ape_mode:true,active:true,pending:null},busy:false,autoLeft:0,performance:{now:()=>0},extremeEstimate:()=>'',t:key=>key,extremeDurations:durationContext.durations,wagerCost:()=>10n,wagerProblem:()=>null,toast(){},$:id=>nodes[id],crypto:{randomUUID:()=> 'fast'},renderExtremeProgress(){},stopChoiceCountdown(){},setInterval:()=>1,clearInterval(){},api:async()=>response,bets:()=>({}),delay:()=>{throw Error('Client must not wait after the backend finishes');},renderExtremeSummary(){},renderState(){},lastSequence:null,action:async fn=>fn()});
  vm.runInContext(appSource.slice(appSource.indexOf('async function extremeAutoSpin('),appSource.indexOf('function renderState('))+';this.run=extremeAutoSpin;',runtime);
  const completed=runtime.run(rounds);for(let i=0;i<8;i++)await Promise.resolve();assert.ok(!button.disabled&&shown&&rendered===0);assert.equal(nodes['stop-extreme'].hidden,rounds<=2000);assert.equal(nodes['stop-extreme'].disabled,true);checks+=3;button.onclick();await completed;assert.equal(rendered,1);assert.equal(shown,false);checks+=2;
}
async function checkDrunkStop(){
  let resolveBatch,poll,shown=false,rendered=0,stops=0,clock=0;
  const button={disabled:true,focus(){}},stop={},eta={},dialog={showModal(){shown=true;},close(){shown=false;}},nodes={'stage':{classList:{remove(){}},replaceChildren(){}},'view-extreme-results':button,'stop-extreme':stop,'extreme-eta':eta,'extreme-progress-heading':{},'extreme-progress':{setAttribute(){}},'extreme-progress-dialog':dialog,'extreme-summary-dialog':{showModal(){rendered++;}}};
  const response={summary:{completed:4,requested:1000000,cancelled:true},state:{save_name:'stop-test',last_round:null}};
  const runtime=vm.createContext({state:{ape_mode:true,active:true,pending:null},busy:false,autoLeft:0,performance:{now:()=>clock},extremeEstimate:estimateContext.estimate,t:key=>key,extremeDurations:durationContext.durations,wagerCost:()=>10n,wagerProblem:()=>null,toast(){throw Error('Unexpected stop error');},$:id=>nodes[id],crypto:{randomUUID:()=> 'stop-test'},renderExtremeProgress(){},stopChoiceCountdown(){},setInterval:fn=>{poll=fn;return 1;},clearInterval(){},api:async(method,id)=>{assert.equal(id,'stop-test');if(method==='extreme_auto_spin')return new Promise(resolve=>{resolveBatch=resolve;});if(method==='get_extreme_progress')return {progress:{completed:4,requested:1000000}};if(method==='stop_extreme'){stops++;resolveBatch(response);return {accepted:true};}throw Error(method);},bets:()=>({}),renderExtremeSummary(){},renderState(){},lastSequence:null,action:async fn=>fn()});
  vm.runInContext(appSource.slice(appSource.indexOf('async function extremeAutoSpin('),appSource.indexOf('function renderState('))+';this.run=extremeAutoSpin;',runtime);
  const job=runtime.run(1000000);for(let i=0;i<8;i++)await Promise.resolve();assert.ok(shown&&stop.disabled&&!stop.hidden&&button.disabled);checks++;clock=4999;await poll();assert.equal(eta.textContent,context.translate('estimatingRemaining'));assert.equal(stop.disabled,false);checks+=2;clock=5000;await poll();assert.equal(eta.textContent,estimateContext.estimate(4,1000000,5000));checks++;
  await stop.onclick();await job;assert.equal(stops,1);assert.equal(rendered,1);assert.equal(shown,false);assert.equal(stop.onclick,null);checks+=4;
}
Promise.all([checkAutoSpins(),checkDrunkStop(),checkExtremeCompletion(),checkExtremeCompletion(100000),checkExtremeCompletion(1000000)]).then(()=>console.log(`${checks} localization, keyboard, reels, countdown, auto-spin and chart checks passed.`)).catch(error=>{console.error(error);process.exitCode=1;});
