'use strict';
const $=id=>document.getElementById(id);
const assetFiles={BatteryCharger:'battery-charge.png',MonsterMash:'monster-mash.png',Fireball:'fireball.png',HotSpot:'hot-spot.png',StormBonus:'lightning-storm.png',Leaf:'EvoLeaf.png'};
const names={},icons={};
const artwork=Object.fromEntries(Object.entries(assetFiles).map(([name,file])=>{const img=new Image();img.src='assets/'+file;return [name,img];}));
const uiArtwork=['chip-10.png','chip-50.png','chip-250.png','chip-1000.png','chip-10000.png','random-dice.png','game-logo.png'].map(file=>{const img=new Image();img.src='assets/'+file;return img;});
let state=null,busy=false,lastSequence=null,historyData=null,historyPage=0,archiveRecord=null,historySource=null;
let chipValue=10,chipBets=Array(22).fill(0n),wheelRotation=0,lastAnimation=null;
let balanceClicks=[],lastBonusIntro=null,choiceCountdown=null,autoLeft=0,autoRun=0,unseenAchievements=false;
const announcedAchievements=new Set();
const extremeDurations={100:2000,250:5000,500:10000,1000:20000,2000:40000,100000:null,1000000:null};
let apeHold=null;
const visibleTimelines={best:false,mean:true,worst:false,rtp:false};
let detailedChart=null,chartEveryRound=true;
let selectedRtp='95.12',chartZoom=null,chartSave=null;
const money=n=>BigInt(n??0).toLocaleString('en-US');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const multiplier=n=>Number(n).toLocaleString('en-US',{maximumFractionDigits:2})+'×';
const signed=n=>(BigInt(n)>0n?'+':'')+money(n);
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function toast(message,kind='error'){$('toast').textContent=message;$('toast').classList.toggle('achievement-toast',kind==='achievement');$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6500);}
async function api(method,...args){const response=await window.pywebview.api[method](...args);if(!response.ok){const error=Error(errorMessage(response.error));error.localized=true;throw error;}return response;}
async function action(task){if(busy)return;busy=true;lockControls();try{const r=await task();if(r?.state)renderState(r.state);}catch(e){if(autoLeft){autoLeft=0;autoRun++;}console.warn(e);toast(e.localized?e.message:t('failed'));try{renderState((await api('get_state')).state);}catch{}}finally{busy=false;lockControls();}}
function renderBetLabels(){
  $('number-bets').innerHTML=Array.from({length:20},(_,i)=>`<div class="bet-cell"><button class="bet-target" data-bet="${i}" aria-label="${t('betNumber',{number:i+1})}"><span>${i+1}</span><strong id="bet-amount-${i}"></strong></button><button class="remove-bet" data-remove="${i}" aria-label="${t('removeNumber',{number:i+1})}">×</button></div>`).join('');
  $('chaser-bets').innerHTML=[['storm',icons.StormBonus,'stormChaser'],['x','<i class="x-chaser-mark">x</i>','xChaser']].map(([cls,icon,key],j)=>`<div class="chaser ${cls}"><button class="chaser-target" data-bet="${20+j}" aria-label="${t('betName',{name:t(key)})}"><span class="icon">${icon}</span><span class="name">${t(key)}</span><strong id="bet-amount-${20+j}"></strong></button><button class="remove-bet" data-remove="${20+j}" aria-label="${t('removeName',{name:t(key)})}">×</button></div>`).join('');updateWager();
}
function setupBets(){renderBetLabels();document.addEventListener('click',e=>{const b=e.target.closest('[data-bet],[data-remove]');if(!b||b.disabled||busy||state?.pending)return;if(b.dataset.remove!==undefined)chipBets[Number(b.dataset.remove)]=0n;else{addBets([Number(b.dataset.bet)]);return;}updateWager();});
  $('chip-picker').addEventListener('click',()=>$('chip-dialog').showModal());$('close-chips').addEventListener('click',()=>$('chip-dialog').close());
  $('chip-options').addEventListener('click',e=>{const b=e.target.closest('[data-chip]');if(!b)return;chipValue=Number(b.dataset.chip);$('chip-value').textContent=chipValue===10000?'10K':money(chipValue);$('chip-image').src='assets/chip-'+chipValue+'.png';$('chip-dialog').close();document.querySelectorAll('[data-chip]').forEach(button=>button.classList.toggle('selected',Number(button.dataset.chip)===chipValue));updateWager();});
}
function bets(){const units=chipBets.map(amount=>String(amount/10n));return {base_bet:10,numbers:units.slice(0,20),storm_chaser:units[20],x_chaser:units[21]};}
function wagerCost(points=chipBets){return points.slice(0,20).reduce((sum,p)=>sum+p,0n)+points[20]*27n/10n+points[21]*78n/10n;}
function spotLimit(index){return BigInt(state?.bet_limits?.[index]??(index<20?100000:index===20?50000:30000));}
function addBets(indices){if(busy||state?.pending||autoLeft)return;let blocked=null;for(const index of indices){if(chipBets[index]+BigInt(chipValue)>spotLimit(index)){blocked??=index;continue;}chipBets[index]+=BigInt(chipValue);}updateWager();if(blocked!==null)toast(t('spotBetLimit',{name:blocked<20?'#'+(blocked+1):t(blocked===20?'stormChaser':'xChaser'),limit:money(spotLimit(blocked))}));}
function doubledBets(){return chipBets.map((value,index)=>value*2n>spotLimit(index)?spotLimit(index):value*2n);}
function canDoubleBets(){const doubled=doubledBets();return wagerCost()>0n&&doubled.some((value,index)=>value!==chipBets[index])&&(!!state?.ape_mode||wagerCost(doubled)<=BigInt(state?.balance||0));}
function doubleBets(){if(busy||state?.pending||autoLeft||!canDoubleBets())return;chipBets=doubledBets();updateWager();}
function halveBets(){if(busy||state?.pending||autoLeft)return;chipBets=chipBets.map(amount=>amount===0n?0n:amount<20n?10n:amount/20n*10n);updateWager();}
function updateWager(){const b=bets(),tenths=b.numbers.reduce((s,n)=>s+BigInt(n)*10n,0n)+BigInt(b.storm_chaser)*27n+BigInt(b.x_chaser)*78n;$('wager').innerHTML=money(tenths)+'<small> PTS</small>';$('wager-units').textContent=t('chipHint',{value:money(chipValue)});
  chipBets.forEach((amount,i)=>{const label=$('bet-amount-'+i);if(!label)return;const parent=label.closest('.bet-cell,.chaser');label.textContent=amount>0n?money(amount):'＋';parent.classList.toggle('selected',amount>0n);parent.querySelector('[data-remove]').hidden=amount===0n;});lockControls();
}
function lockControls(){const pending=!!state?.pending||autoLeft>0;document.querySelectorAll('.betting button').forEach(e=>e.disabled=busy||pending);$('language-picker').disabled=busy||pending;$('achievements-button').disabled=busy||pending;document.querySelectorAll('[data-language]').forEach(button=>button.disabled=busy);$('history-tab').disabled=busy||pending;
  $('bankroll-button').disabled=busy||pending||!state?.active;$('enable-degenerate').disabled=busy||pending;$('new-game').disabled=busy||pending;$('halve-bets').disabled=busy||pending||wagerCost()===0n;$('double-bets').disabled=busy||pending||!canDoubleBets();$('spin').disabled=busy||pending||!state?.active||chipBets.every(amount=>amount===0n);$('skip').disabled=busy||autoLeft>0||!state?.can_skip;$('auto-spin').disabled=!autoLeft&&(busy||pending||!state?.active||chipBets.every(amount=>amount===0n));$('auto-spin').textContent=autoLeft?t('stopAuto',{count:autoLeft}):t('autoSpin');$('auto-spin').setAttribute('aria-pressed',String(autoLeft>0));$('auto-more').disabled=autoLeft>0||$('auto-spin').disabled;document.querySelectorAll('[data-choice],[data-random-choice]').forEach(e=>e.disabled=busy);
  document.querySelectorAll('#history-view select,#open-save,#open-current,#chart-every,#chart-hundred,#compress-copy,#chart-reset,[data-round]').forEach(e=>e.disabled=busy);$('open-current').disabled=busy||!state?.completed_rounds;$('prev-page').disabled=busy||historyPage===0;$('next-page').disabled=busy||!historyData||historyPage+1>=historyData.pages;
}
function renderRecent(){const rounds=[...(state?.recent_rounds||[])].slice(-10).reverse();$('recent-rounds').innerHTML=rounds.map(r=>{const name=r.wheel.bonus||'Leaf',multiple=r.display_multiplier??0,summary=r.final_summary,mean=['HotSpot','StormBonus'].includes(r.wheel.bonus)&&summary,leafSkip=r.skipped&&name==='Leaf',missed=!r.skipped&&!r.participated&&name!=='Leaf',boost=r.wheel.boost;return `<div class="recent-entry" data-sequence="${r.sequence}"><div class="recent-round ${r.skipped?'was-skipped':''} ${missed?'has-missed':''}" data-bonus="${name}"><b title="${r.skipped?t('skipped'):signed(r.net)}" class="${leafSkip?'leaf-skip':r.skipped?'recent-skip':BigInt(r.net)<0n?'loss':'gain'}">${r.skipped?t('skipped'):signed(r.net)}</b><div class="recent-picture">${icons[name]}${boost>1?`<span class="recent-boost boost-${boostTier(boost)}">×${boost}</span>`:''}</div><strong class="recent-multiplier">${name==='Leaf'?'':multiplier(multiple)}</strong><small class="recent-mean">${mean?`<em>(${Number(summary.mean).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}×)</em>`:''}</small>${name!=='Leaf'&&r.wheel.number?`<span class="recent-number">#${r.wheel.number}</span>`:''}${missed?`<span class="missed-tag recent-missed">${t('notPlaying')}</span>`:''}</div></div>`;}).join('')||`<p class="no-history">${t('noHistory')}</p>`;}
function renderWheel(assignments=[],wheel=null,labels=state?.wheel_numbers||Array.from({length:20},(_,i)=>i+1),flash={}){const canvas=$('roulette'),ctx=canvas.getContext('2d'),step=Math.PI*2/39,colors={BatteryCharger:'#45614b',MonsterMash:'#52436d',Fireball:'#784336',HotSpot:'#325a70',StormBonus:'#877036',Leaf:'#252e38'};ctx.clearRect(0,0,1000,1000);
  for(let sector=0;sector<39;sector++){const number=sector%2===0?labels[sector/2]:null,[name,boost]=number?(assignments[number-1]||[state?.wheel_features?.[sector/2]||'BatteryCharger',1]):['Leaf',1],angle=sector*step-Math.PI/2,glow=Math.max(name==='StormBonus'?(flash.storm||0):0,boost>1?(flash.boost||0):0);
    ctx.beginPath();ctx.moveTo(500,500);ctx.arc(500,500,470,angle-step/2,angle+step/2);ctx.closePath();ctx.fillStyle=blendColor(colors[name],'#fff7a3',glow*.85);ctx.fill();ctx.strokeStyle=boost>1?'#f0c877':'#12202c';ctx.lineWidth=boost>1?4:2;ctx.stroke();ctx.save();ctx.translate(500,500);ctx.rotate(angle+Math.PI/2);ctx.textAlign='center';ctx.fillStyle='#edf4f8';ctx.font='bold 24px Segoe UI';if(number)ctx.fillText(number,0,-421);const img=artwork[name];if(img?.complete&&img.naturalWidth)ctx.drawImage(img,-26,number?-400:-444,52,52);if(boost>1){ctx.font='bold 24px Segoe UI';ctx.fillStyle='#ffdf87';ctx.fillText('×'+boost,0,-320);}ctx.restore();
  }ctx.beginPath();ctx.arc(500,500,474,0,Math.PI*2);ctx.strokeStyle='#8da896';ctx.lineWidth=7;ctx.stroke();canvas.style.transform=`rotate(${wheelRotation}deg)`;canvas.setAttribute('aria-label',t('wheelLabel')+': '+labels.map((n,i)=>`${n} ${names[assignments[n-1]?.[0]||state?.wheel_features?.[i]]||''}`).join(', '));
}
function renderWheelStatus(skipped=false){const node=$('wheel-status');node.textContent=skipped?t('skippedRound'):'';node.classList.toggle('skipped-tag',skipped);}
async function animateWheel(assignments,wheel,sector,labels,skipped=false){renderWheelStatus(skipped);document.querySelector('.arena').classList.remove('has-bonus');$('stage').classList.remove('feature-overlay');$('stage').innerHTML='';$('result').innerHTML=`<div class="empty"><img class="game-logo" src="assets/game-logo.png" alt=""><p>${t('spinning')}</p></div>`;$('round-tag').textContent=t('stormLab');
  const started=performance.now(),plain=assignments.map(([name])=>[name,1]);await fadeWheel(plain,labels,'storm',500);const bonusMs=performance.now()-started;$('round-tag').textContent=t('ready');await delay(200);const pauseMs=performance.now()-started-bonusMs;
  $('round-tag').textContent='×';const boostStart=performance.now();await fadeWheel(assignments,labels,'boost',500);const boostMs=performance.now()-boostStart;
  const step=360/39,target=(((-sector*step)%360)+360)%360,current=((wheelRotation%360)+360)%360,delta=1080+(target-current+360)%360,duration=delta/360*400;$('round-tag').textContent=t('spinning');const canvas=$('roulette'),motion=canvas.animate([{transform:`rotate(${wheelRotation}deg)`},{transform:`rotate(${wheelRotation+delta}deg)`}],{duration,easing:'linear',fill:'forwards'});
  try{await motion.finished;}finally{wheelRotation+=delta;motion.cancel();canvas.style.transform=`rotate(${wheelRotation}deg)`;}lastAnimation={bonus_ms:bonusMs,pause_ms:pauseMs,boost_ms:boostMs,turns:delta/360,duration_ms:duration,sector,rotation:wheelRotation};renderWheelStatus(skipped);
}
async function resumeRound(response){let p=response.state.pending;if(!p)return response;state=response.state;$('balance').textContent=money(state.balance);lockControls();
  if(p.phase==='wheel'){try{await animateWheel(p.assignments,p.wheel,p.sector,response.state.wheel_numbers,p.skipped);}catch{toast(t('interruptedWheel'));}if(p.wheel.bonus){const stopped=performance.now();await delay(500);const opened=performance.now();await showBonusIntro(p.wheel);lastBonusIntro={name:p.wheel.bonus,pause_ms:opened-stopped,intro_ms:performance.now()-opened};}response=await api('reveal_wheel',p.id);p=response.state.pending;state=response.state;}
  if(p.phase==='bonus'){try{await animateFeature(p.presentation);}catch(e){console.warn(e);toast(t('interruptedBonus'));}response=await api('complete_round',p.id);}return response;
}
async function spinRound(skipped,automatic=false){if(autoLeft&&!automatic)return;return action(async()=>resumeRound(await api('start_round',crypto.randomUUID(),bets(),skipped)));}
async function toggleAutoSpin(rounds=10){
  if(autoLeft){autoLeft=0;autoRun++;lockControls();return;}
  if(![10,25,50,100].includes(rounds))return;
  if(busy||state?.pending||!state?.active||chipBets.every(amount=>amount===0n))return;
  const run=++autoRun,save=state.save_name;autoLeft=rounds;lockControls();
  try{while(run===autoRun&&autoLeft>0){
    if(!state.active||state.save_name!==save||$('play-view').hidden||state.pending)break;
    const problem=wagerProblem();if(problem){toast(t(problem));break;}
    const before=state.completed_rounds;await spinRound(false,true);
    while(run===autoRun&&state.save_name===save&&(busy||state.pending))await delay(50);
    if(run!==autoRun)return;
    if(state.save_name!==save||state.completed_rounds<=before)break;
    autoLeft--;lockControls();if(autoLeft)await delay(300);
  }}finally{if(run===autoRun){autoLeft=0;lockControls();}}
}
function wagerProblem(){if(chipBets.some((value,index)=>value>spotLimit(index)))return 'betLimitsHelp';const cost=wagerCost(),remaining=BigInt(state.balance)-cost;if(state.degenerate_mode&&!state.ape_mode&&remaining<0n&&cost>5000n)return 'debtWagerLimit';if(!state.ape_mode&&remaining<BigInt(state.balance_floor??0))return 'autoStoppedFunds';return null;}
function cancelApeHold(){clearTimeout(apeHold);apeHold=null;}
function startApeHold(){cancelApeHold();if(busy||autoLeft||state?.pending||!state?.degenerate_mode||state.ape_mode)return;apeHold=setTimeout(()=>{apeHold=null;if(!busy&&!autoLeft&&!state.pending&&state.degenerate_mode&&!state.ape_mode)$('ape-dialog').showModal();},6000);}
function extremeOptionsMarkup(drunk=false){return Object.entries(extremeDurations).filter(([,ms])=>(ms===null)===drunk).map(([count,ms])=>`<button data-extreme-rounds="${count}">${ms===null?t('roundsCount',{count:money(count)}):t('extremeCount',{count,seconds:ms/1000})}</button>`).join('');}
function extremeEstimate(completed,total,elapsed){if(elapsed<5000||completed<=0)return t('estimatingRemaining');const seconds=Math.max(0,Math.ceil((total-completed)*elapsed/completed/1000)),time=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60].map(value=>String(value).padStart(2,'0')).join(':');return t('estimatedRemaining',{time});}
function renderExtremeProgress(completed,total){$('extreme-progress').max=total;$('extreme-progress').value=completed;$('extreme-progress-text').textContent=completed+' / '+total;}
function extremeTopMarkup(groups,counts={}){return `<div class="batch-top-results" aria-label="${t('bonusTopFive')}">`+Object.entries(groups).map(([name,rows])=>`<section class="batch-top-group" data-top-bonus="${name}"><div class="batch-top-name">${icons[name]}<div><b>${names[name]}</b><small class="batch-hit-count" data-hits="${counts[name]??0}">${t('hitsCount',{count:counts[name]??0})}</small></div></div><div class="batch-top-cards">${rows.length?rows.map(r=>`<article class="batch-top-result" data-sequence="${r.sequence}"><small class="batch-round-id" title="${t('roundNumber',{number:r.sequence})}">#${r.sequence}</small><strong>${multiplier(r.multiplier)}</strong>${r.boost>1?`<span class="batch-boost boost-${boostTier(r.boost)}">×${r.boost}</span>`:''}${r.mean!==null?`<em>${t('mean')} ${Number(r.mean).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}×</em>`:''}<span class="batch-win-number" title="${t('betNumber',{number:r.number})}">#${r.number}</span>${r.participated===false?`<span class="missed-tag batch-missed">${t('notPlaying')}</span>`:''}</article>`).join(''):`<span class="batch-no-result">—</span>`}</div></section>`).join('')+'</div>';}
function renderExtremeSummary(summary){$('extreme-summary-heading').textContent=t(summary.requested>2000?'drunkExtremeAuto':'extremeAuto');const net=BigInt(summary.net),tone=net>0n?'gain':net<0n?'loss':'even';$('extreme-completed').innerHTML=`<span>${esc(t('batchCompleted',{count:summary.completed,total:summary.requested})+(summary.cancelled?' · '+t('batchStopped'):''))}</span>`+(summary.first_sequence!=null&&summary.last_sequence!=null?`<small class="batch-round-range">${esc(t('roundRange',{first:summary.first_sequence,last:summary.last_sequence}))}</small>`:'');$('extreme-summary').innerHTML=`<div class="batch-summary-metrics"><div class="batch-stat"><span>${t('totalWager')}</span><strong>${money(summary.total_bet)} PTS</strong></div><div class="batch-stat"><span>${t('totalPayout')}</span><strong>${money(summary.payout)} PTS</strong></div><div class="batch-stat batch-net ${tone}"><span>${t('net')}</span><strong>${signed(summary.net)} PTS</strong></div></div><div class="batch-outcomes">${Object.entries(summary.outcomes).map(([name,count])=>`<div>${icons[name]}<b>${count}</b></div>`).join('')}</div>`+extremeTopMarkup(summary.top_results,summary.outcomes)+(summary.stopped_reason?`<p class="loss">${esc(errorMessage(summary.stopped_reason))}</p>`:'');}
async function extremeAutoSpin(rounds){
  if(!Object.hasOwn(extremeDurations,rounds)||busy||autoLeft||state?.pending||!state?.ape_mode||wagerCost()===0n)return;
  if(wagerCost()>10000n){toast(t('extremeWagerLimit'));return;}
  const problem=wagerProblem();if(problem){toast(t(problem));return;}
  await action(async()=>{
    $('stage').classList.remove('feature-overlay');$('stage').replaceChildren();stopChoiceCountdown();
    const dialog=$('extreme-progress-dialog'),viewResults=$('view-extreme-results'),stopButton=$('stop-extreme'),eta=$('extreme-eta'),drunk=extremeDurations[rounds]===null,requestId=crypto.randomUUID(),began=performance.now();
    let active=true,polling=false,response,stopRequested=false;
    $('extreme-progress-heading').textContent=t(drunk?'drunkExtremeAuto':'extremeAuto');$('extreme-progress').setAttribute('aria-label',t(drunk?'drunkExtremeAuto':'extremeAuto'));
    viewResults.disabled=true;viewResults.onclick=null;stopButton.hidden=!drunk;stopButton.disabled=true;eta.hidden=!drunk;eta.textContent=drunk?extremeEstimate(0,rounds,0):'';renderExtremeProgress(0,rounds);dialog.showModal();
    stopButton.onclick=async()=>{if(!active||stopRequested)return;stopRequested=true;stopButton.disabled=true;try{await api('stop_extreme',requestId);}catch(error){stopRequested=false;stopButton.disabled=!active;toast(error.localized?error.message:t('failed'));}};
    const timer=setInterval(async()=>{if(polling)return;polling=true;try{const r=await api('get_extreme_progress',requestId);if(active&&r.progress){renderExtremeProgress(r.progress.completed,r.progress.requested);if(drunk){eta.textContent=extremeEstimate(r.progress.completed,r.progress.requested,performance.now()-began);if(!stopRequested)stopButton.disabled=false;}}}catch(e){console.warn(e);}finally{polling=false;}},100);
    try{response=await api('extreme_auto_spin',requestId,bets(),rounds);renderExtremeProgress(response.summary.completed,response.summary.requested);}
    catch(error){dialog.close();throw error;}
    finally{active=false;clearInterval(timer);stopButton.disabled=true;stopButton.onclick=null;eta.textContent='';}
    viewResults.disabled=false;
    if(!stopRequested){viewResults.focus();await new Promise(resolve=>{viewResults.onclick=()=>{viewResults.onclick=null;resolve();};});}
    dialog.close();
    const summary=response.summary;if(response.state.last_round)lastSequence=response.state.save_name+':'+response.state.last_round.sequence;
    $('stage').classList.remove('feature-overlay');$('stage').replaceChildren();renderState(response.state);
    renderExtremeSummary(summary);$('extreme-summary-dialog').showModal();return response;
  });
}
function renderState(s){state=s;renderWheelStatus(s.pending?.skipped??s.last_round?.skipped??false);if(s.pending?.phase!=='choice')stopChoiceCountdown();$('achievement-count').textContent=s.achievement_count+'/'+s.achievement_total;const unlocked=(s.achievement_events||[]).filter(row=>!announcedAchievements.has(row.id));unlocked.forEach(row=>announcedAchievements.add(row.id));if(unlocked.length){unseenAchievements=true;toast(t('achievementUnlocked',{name:unlocked.map(row=>row['name_'+language.replace('-','_')]).join(', ')}),'achievement');}$('achievements-button').classList.toggle('has-unread',unseenAchievements);$('balance').textContent=money(s.balance);$('funding-preview').textContent=t('newGameFunding',{stars:money(s.achievement_stars),bankroll:money(s.next_starting_balance),debt:money(s.next_debt_limit)});$('degenerate-prompt').textContent=t('degeneratePrompt',{limit:money(-BigInt(s.debt_limit))});$('bankroll-button').classList.toggle('degenerate-active',!!s.degenerate_mode);$('bankroll-button').classList.toggle('ape-active',!!s.ape_mode);$('bankroll-button').title=s.ape_mode?t('apeMode'):s.degenerate_mode?t('degenerate'):'';$('extreme-options').hidden=!s.ape_mode;$('drunk-options').hidden=!s.ape_mode;$('save-label').textContent=s.save_name?t(s.save_temporary?'temporarySave':'retainedSave')+' · '+s.save_name:t('startHint');renderRecent();
  if(!s.base_bets.includes(chipValue)){chipValue=10;$('chip-value').textContent='10';$('chip-image').src='assets/chip-10.png';updateWager();}
  if($('chip-options').dataset.denominations!==s.base_bets.join(',')||$('chip-options').querySelector('.selected')?.dataset.chip!==String(chipValue)){$('chip-options').innerHTML=s.base_bets.map(v=>`<button class="${v===chipValue?'selected':''}" data-chip="${v}" aria-label="${v} PTS"><img src="assets/chip-${v}.png" alt=""><span>${v===10000?'10K':v}</span></button>`).join('');$('chip-options').dataset.denominations=s.base_bets.join(',');$('chip-options').classList.toggle('has-rainbow-chip',s.base_bets.includes(10000));}
  document.querySelector('.arena').classList.toggle('has-bonus',!!(s.pending||s.last_round?.payload.result.wheel.bonus));
  if(s.pending){const p=s.pending;renderWheel(p.assignments,p.wheel);$('arena-heading').textContent=names[p.wheel.bonus||'Leaf'];$('round-tag').textContent=t(p.phase==='choice'?'choose':'inProgress');if(p.phase==='choice')renderChoice(p);else{$('stage').classList.add('feature-overlay');$('stage').innerHTML=`<p class="pending-copy">${t('unfinished')}</p><button id="resume-round" class="primary">${t('resume')}</button>`;$('resume-round').addEventListener('click',()=>action(async()=>resumeRound(await api('get_state'))));}$('result').innerHTML=`<div class="empty"><span>${icons[p.wheel.bonus||'Leaf']}</span><p>${t('locked')}<br>${t(p.phase==='choice'?'choose':'settleAfter')}</p></div>`+metric(t('wager'),money(p.total_bet)+' PTS')+metric(t('effective'),money(p.effective_stake)+' PTS');}
  else if(s.last_round){const r=s.last_round;renderWheel(r.payload.result.details.wheel_assignments,r.payload.result.wheel);renderResult(r);if(lastSequence!==s.save_name+':'+r.sequence){renderBonus(r);lastSequence=s.save_name+':'+r.sequence;}}
  else if(s.active){renderWheel();$('stage').classList.remove('feature-overlay');$('arena-heading').textContent=t('ready');$('round-tag').textContent=t('ready');$('stage').replaceChildren();$('result').innerHTML=`<div class="empty"><span>—</span><p>${t('noRounds')}</p></div>`;lastSequence=null;}
  else renderWheel();lockControls();
}
function boostTier(value){return value>=25?'gold':value>=10?'purple':value>=5?'blue':'green';}
async function showBonusIntro(w){const target=$('stage');target.dataset.bonus=w.bonus;target.dataset.phase='intro';target.classList.add('feature-overlay');target.innerHTML=`<div class="bonus-body intro-body">${bonusHeader(w)}<div class="bonus-intro">${icons[w.bonus]}</div></div>`+bonusFooter('');await delay(750);}
function fireballDoubleMarkup(count){return Array.from({length:count},()=>'<span class="fire-double-marker">×2</span>').join('');}
function bonusHeader(w,participated=true,doubles=0){return `<div class="bonus-header">${!participated?`<b class="not-participating">${t('notPlaying')}</b>`:''}${w.boost>1?`<strong class="bonus-boost boost-${boostTier(w.boost)}">X${w.boost}</strong>`:''}${w.bonus==='Fireball'?`<div class="fire-double-stack ${w.boost>1?'has-boost':''}" aria-live="polite">${fireballDoubleMarkup(doubles)}</div>`:''}<div class="bonus-title">${icons[w.bonus]} ${names[w.bonus]}</div></div>`;}
function stopChoiceCountdown(){if(choiceCountdown)cancelAnimationFrame(choiceCountdown.frame);choiceCountdown=null;}
function choiceSeconds(p){return choiceCountdown?.id===p.id?choiceCountdown.seconds:(autoLeft>0?5:8);}
function startChoiceCountdown(p){
  const seconds=choiceSeconds(p),deadline=choiceCountdown?.id===p.id?choiceCountdown.deadline:performance.now()+seconds*1000;stopChoiceCountdown();
  const timer=choiceCountdown={id:p.id,deadline,seconds,frame:null};
  function tick(now){
    if(choiceCountdown!==timer)return;
    if(state?.pending?.id!==timer.id||state.pending.phase!=='choice'){stopChoiceCountdown();return;}
    const remaining=Math.max(0,timer.deadline-now),bar=$('stage').querySelector('.choice-countdown progress');
    if(bar){bar.max=seconds;bar.value=remaining/1000;$('stage').querySelector('.choice-countdown span').textContent=t('autoPickIn',{seconds:Math.ceil(remaining/1000)});}
    if(!remaining&&!busy){$('stage').querySelector('[data-random-choice]')?.click();return;}
    timer.frame=requestAnimationFrame(tick);
  }
  timer.frame=requestAnimationFrame(tick);
}
function renderChoice(p){const count=p.choice_count,seconds=choiceSeconds(p);$('stage').dataset.phase='choice';$('stage').dataset.bonus=p.wheel.bonus;$('stage').classList.add('feature-overlay');$('stage').innerHTML=`<div class="bonus-body">${bonusHeader(p.wheel)}<div class="choice-countdown"><progress max="${seconds}" value="${seconds}" aria-label="${t('choiceCountdown')}"></progress><span>${t('autoPickIn',{seconds})}</span></div><button class="random-choice" data-random-choice aria-keyshortcuts="R" aria-label="${t('randomPick')}"><kbd class="hotkey" aria-hidden="true">R</kbd><img src="assets/random-dice.png" alt=""></button>${count===108?`<p class="pending-copy">${t('landed',{number:p.wheel.number,name:names[p.wheel.bonus],boost:p.wheel.boost})}<br>${t('pickCell')}</p>`:''}`+(count===108?`<div class="hot-board">${Array.from({length:108},(_,i)=>`<button data-choice="${i}" aria-label="${t('cell',{row:Math.floor(i/9)+1,column:i%9+1})}">?</button>`).join('')}</div>`:stormMarkup({metadata:p.board,wheel_boost:p.wheel.boost,choice:null,events:[]},false,true))+'</div>'+bonusFooter(t('choose'));
  const choose=(index,method)=>action(async()=>resumeRound(await api('choose',p.id,index,method)));document.querySelectorAll('[data-choice]').forEach(b=>b.addEventListener('click',()=>choose(Number(b.dataset.choice),'manual')));$('stage').querySelector('[data-random-choice]').addEventListener('click',()=>choose(Math.floor(Math.random()*count),'random'));startChoiceCountdown(p);
}
function metric(label,value,cls=''){return `<div class="metric ${cls}"><span>${label}</span><b>${value}</b></div>`;}
function summaryMetrics(d){const s=d.final_summary;return s?metric(t('range'),multiplier(s.min)+' – '+multiplier(s.max))+metric(t('finalMean'),multiplier(s.mean)):'';}
function renderResult(r){const w=r.payload.result.wheel,name=w.bonus||'Leaf';$('arena-heading').textContent=names[name];$('round-tag').textContent=r.skipped?t('skipped'):t('roundNumber',{number:String(r.sequence).padStart(3,'0')});
  $('result').innerHTML=`<div class="result-top"><small>${t(r.skipped?'missed':'settled')}</small><div class="outcome-icon">${icons[name]}</div><h3>${w.number?'#'+w.number+' · ':''}${names[name]}</h3><small>×${w.boost}</small><div class="pay">${money(r.payout)}</div><small>${t('payout')} · PTS</small></div>`+metric(t('wager'),money(r.total_bet)+' PTS')+metric(t('effective'),money(r.effective_stake)+' PTS')+metric(t('payoutUnits',{unit:r.payload.bets.base_bet}),money(r.payout_base_units)+'×')+metric(t('payoutRatio'),r.payout_total_bet_multiple===null?'—':multiplier(r.payout_total_bet_multiple))+metric(t('net'),signed(r.net),BigInt(r.net)>=0n?'positive':'negative')+summaryMetrics(r.payload.result.details);
}
function bonusFooter(text,enabled=false){return `<div class="bonus-settlement"><p class="settlement-text">${text}</p><button class="close-feature quiet" aria-keyshortcuts="Space" ${enabled?'':'disabled'}><kbd class="hotkey" aria-hidden="true">Space</kbd>${t('closeBonus')}</button></div>`;}
function settlementMarkup(r,finished){if(!finished)return bonusFooter('');const result=r.payload.result,d=result.details,participated=!r.skipped&&BigInt(r.effective_stake||0)>0n,range=!participated&&['HotSpot','StormBonus'].includes(result.wheel.bonus),value=range?`${multiplier(d.final_summary.min)} ~ ${multiplier(d.final_summary.max)}`:multiplier(result.multiplier??d.options[0]);return bonusFooter(`${value}: ${participated?t('youWon',{amount:money(r.payout)}):t('youDidNotPlay')}`,!!r.sequence);}
function closeBonus(){if(busy||state?.pending||!$('stage').querySelector('.close-feature'))return;$('stage').classList.remove('feature-overlay');$('stage').innerHTML='';}
function renderBonus(r,target=$('stage')){const d=r.payload.result.details,w=r.payload.result.wheel,m=d.metadata||{},events=d.events||[],finished=!!r.sequence,participated=!r.skipped&&BigInt(r.effective_stake||0)>0n;if(target===$('stage')){target.dataset.bonus=w.bonus||'Leaf';target.classList.toggle('feature-overlay',!!w.bonus);}
  if(!w.bonus&&target===$('stage')){target.replaceChildren();return;}
  if(!w.bonus){target.innerHTML=`<div class="outcome-message"><div class="big-icon">${icons.Leaf}</div><h3>${names.Leaf}</h3><p>${t('noBonus')}</p></div>`;return;}
  let html=`<div class="bonus-body">${bonusHeader(w,participated,finished?events.filter(e=>e.step==='double').length:0)}`;
  if(w.bonus==='HotSpot'){const doubled=new Set(finished?m.doubled_cells:[]),min=Math.min(...d.options),max=Math.max(...d.options);html+=`<p class="pending-copy">${t('hotspotHelp')}</p><div class="hot-board">${d.options.map((v,i)=>`<button disabled ${finished?`title="${t('cell',{row:Math.floor(i/9)+1,column:i%9+1})}: ${v}×"`:''} style="background:${finished?valueColor(v,min,max):'#142230'};color:white" class="${doubled.has(i)?'double':''} ${d.choice===i?'chosen':''}">${finished?v+'×':'?'}</button>`).join('')}</div>`;}

  if(w.bonus==='StormBonus')html+=stormMarkup(d,finished);
  if(w.bonus==='BatteryCharger'){const hits=new Map((finished?events:[]).filter(e=>e.step==='battery'||e.step==='automatic_last_battery').map(e=>[e.index,{...e,color:e.color||'green'}])),last=finished?events.filter(e=>e.after).at(-1)?.after:null;html+='<div class="battery-rack">'+(m.batteries||[]).map(([kind,v],i)=>`<div class="battery ${hits.get(i)?.color||''} ${kind==='Global'?'global':''}"><strong>${kind==='Global'?'×2':(last?.[i]??v*d.wheel_boost)+'×'}</strong></div>`).join('')+'</div>'+batteryWheelMarkup(finished?events.filter(e=>e.step==='battery').at(-1):null);}
  if(w.bonus==='MonsterMash')html+='<div class="reels">'+(m.reels||[]).map(([kind,v],i)=>`<div class="reel">${finished?`${monsterWindow(m.reels,i,d.wheel_boost)}`:''}</div>`).join('')+`</div>${finished?`<p class="monster-formula">${monsterFormula(m.reels,d.wheel_boost,d.options[0])}</p>`:''}`;

  if(w.bonus==='Fireball')html+=`<canvas class="fire-canvas" width="600" height="600" aria-label="${t('fireballBoard')}"></canvas>`;

  html+='</div>'+settlementMarkup(r,finished);target.innerHTML=html;if(w.bonus==='Fireball')drawFireball(target.querySelector('canvas'),m,finished?events:[],finished?null:events.find(e=>e.step==='wheel_boost').after);if(w.bonus==='BatteryCharger'&&finished){const double=events.find(e=>e.step==='global_double');if(double)markBatteryDoubles(target,double.index);}if(target===$('stage'))target.querySelector('.close-feature')?.addEventListener('click',closeBonus);else target.querySelector('.close-feature')?.remove();
}
function drawFireball(canvas,metadata,events,override=null,highlight=null,landed=false){const ctx=canvas.getContext('2d'),values=metadata.pockets||[],final=override||events.filter(e=>e.after).at(-1)?.after||values;let index=0;const landing=events.filter(e=>e.step==='regular_landing').at(-1);if(landing){highlight=landing.pocket;landed=true;}canvas.dataset.finalPocket=landed?highlight:'';ctx.clearRect(0,0,600,600);
  for(let row=0;row<16;row++){const cols=row%2===0?10:9;for(let col=0;col<cols;col++){if((row===7&&col===4)||(row===8&&(col===4||col===5)))continue;const i=index++,x=55+(col+(10-cols)/2)*54,y=35+row*35,value=final[i]??values[i];ctx.beginPath();ctx.arc(x,y,i===highlight?18:15,0,Math.PI*2);ctx.fillStyle=i===highlight?'#a25824':value===null?'#685b2c':value>=100?'#663248':'#183040';ctx.fill();ctx.strokeStyle=i===highlight?(landed?'#ff982f':'#ffe7a4'):'#385266';ctx.lineWidth=i===highlight?3:1;ctx.stroke();ctx.fillStyle=value===null?'#ffe296':'#e3edf5';ctx.font='11px Segoe UI';ctx.textAlign='center';ctx.fillText(value===null?'×2':value,x,y+4);}}
  ctx.beginPath();ctx.arc(300,306,34,0,Math.PI*2);ctx.fillStyle='#5d6d7c';ctx.fill();ctx.fillStyle='#bbcad3';ctx.font='24px Segoe UI';ctx.fillText('◈',300,314);
}
function showView(view){for(const [page,tab] of [['play-view','play-tab'],['history-view','history-tab'],['achievements-view','achievements-button'],['settings-view','language-picker']]){$(page).hidden=page!==view;$(tab).classList.toggle('active',page===view);}scrollTo(0,0);}
function showPlay(){showView('play-view');}
async function newGame(){return action(async()=>{const response=await api('new_game');chipBets.fill(0n);chipValue=10;$('chip-value').textContent='10';$('chip-image').src='assets/chip-10.png';balanceClicks=[];chartZoom=null;chartSave=null;$('chart-reset').hidden=true;updateWager();showPlay();historyData=null;detailedChart=null;archiveRecord=null;historySource=null;historyPage=0;$('kind-filter').value='all';$('bonus-filter').value='all';$('stats-cards').innerHTML='';$('history-rows').innerHTML='';$('detail-stage').innerHTML='';return response;});}
function showHistory(){
  if(state?.pending||busy)return;
  showView('history-view');
  if(historyData&&historySource==='picked'){ $('archive-status').hidden=true;$('archive-content').hidden=false;return; }
  if(state?.completed_rounds)return openHistory('current');
  $('archive-content').hidden=true;
  $('archive-status').hidden=false;
  $('archive-status').textContent=t('chooseSave');
}
async function openHistory(source){
  return action(async()=>{
    if(source==='picked'&&!(await api('pick_save')).selected)return;
    historySource=source;historyPage=0;historyData=null;detailedChart=null;archiveRecord=null;chartZoom=null;
    $('kind-filter').value='all';$('bonus-filter').value='all';
    $('archive-content').hidden=true;$('archive-status').hidden=false;
    $('archive-status').textContent=t('loadingSave');
    try{await loadHistory();}
    catch(error){$('archive-status').textContent=t('chooseSave');throw error;}
  });
}
function renderHistory(){const r=historyData;if(!r)return;const s=r.summary;if(chartSave!==r.name){chartZoom=null;chartSave=r.name;chartEveryRound=s.rounds<=50000;detailedChart=null;}$('archive-note').textContent=t('archiveNote',{name:r.name,version:r.session.model_version});const cards=[['endingBalance',money(s.ending_balance)+' PTS'],['net',signed(s.net)],['totalWager',money(s.total_bet)+' PTS'],['totalPayout',money(s.total_payout)+' PTS'],['round',t('roundCounts',{all:s.rounds,paid:s.paid_rounds,skipped:s.skipped_rounds})],['return',s.gross_return===null?'—':(s.gross_return*100).toFixed(2)+'%'],['drawdown',money(s.max_drawdown)+' PTS'],['winningRounds',s.winning_paid_rounds+' / '+s.paid_rounds]];
  $('stats-cards').innerHTML=cards.map(([key,value])=>`<div class="stat-card"><small>${t(key)}</small><strong>${value}</strong></div>`).join('');$('stats-cards').children[1].classList.toggle('loss',BigInt(s.net)<0);$('compress-copy').hidden=historySource!=='picked'||r.version!==1;drawHistoryChart();
  $('distribution-summary').innerHTML=Object.keys(names).map(name=>{const v=s.outcomes[name];return `<div class="outcome-stat"><span class="outcome-percent" title="${t('occurrenceRate')}">${v.percent.toFixed(2)}%</span>${icons[name]}<b>${names[name]}</b><strong title="${t('outcomeCounts')}">${v.hits} (${v.boosted_hits})</strong><small>${t('maxMultiplier')}</small><span>${multiplier(v.max_multiplier)}</span><small>${t('maxWin')}</small><span>${money(v.max_payout)} PTS</span></div>`;}).join('')+`<div class="outcome-boosts">${t('boosts')}: ${Object.entries(s.boosts).map(([value,count])=>value+'× '+t('times',{count})).join(' / ')||t('none')}</div>`;
  $('return-distribution').innerHTML=s.return_distribution.map(bin=>`<div><b>${esc(bin.label)}</b><strong>${bin.count}</strong><span>${bin.percent.toFixed(2)}%</span></div>`).join('');
  $('history-rows').innerHTML=r.records.map(v=>`<tr><td><button class="round-link" data-round="${v.sequence}">#${v.sequence}</button><small>${t(v.skipped?'skipped':'paid')}</small></td><td>${icons[v.wheel.bonus||'Leaf']} ${names[v.wheel.bonus||'Leaf']}<small>${v.wheel.number?'#'+v.wheel.number+' · ':''}×${v.wheel.boost}${v.multiplier?' · '+v.multiplier+'×':''}</small></td><td>${money(v.total_bet)}</td><td>${money(v.payout)}</td><td class="${BigInt(v.net)<0?'loss':'gain'}">${money(v.net)}</td><td>${money(v.balance_after)}</td></tr>`).join('')||`<tr><td colspan="6" class="no-records">${t('noMatch')}</td></tr>`;
  $('page-label').textContent=t('pages',{page:r.page+1,pages:r.pages,count:r.filtered_rounds});$('detail-title').textContent=t('chooseRound');$('detail-metrics').innerHTML='';$('detail-stage').innerHTML=`<p class="pending-copy">${t('detailHint')}</p>`;$('detail-json').textContent='';
  $('history-rows').querySelectorAll('[data-round]').forEach(b=>b.addEventListener('click',()=>action(async()=>{archiveRecord=(await api('get_round',historySource,Number(b.dataset.round))).record;renderArchiveRound(archiveRecord);})));if(archiveRecord)renderArchiveRound(archiveRecord);
}
async function loadHistory(){if(!historySource)return;historyData=await api('get_history',historySource,historyPage,$('kind-filter').value,$('bonus-filter').value);historyPage=historyData.page;archiveRecord=null;$('archive-status').hidden=true;$('archive-content').hidden=false;renderHistory();}
function renderArchiveRound(r){const w=r.payload.result.wheel,b=r.payload.bets;$('detail-title').textContent=`#${r.sequence} · ${names[w.bonus||'Leaf']}${r.skipped?' · '+t('skipped'):''}`;$('detail-metrics').innerHTML=metric(t('settledAt'),esc(r.settled_at.slice(0,19).replace('T',' ')))+metric(t('wagerPayout'),money(r.total_bet)+' / '+money(r.payout))+metric(t('payoutUnits',{unit:b.base_bet}),money(r.payout_base_units)+'×')+metric(t('payoutRatio'),r.payout_total_bet_multiple===null?'—':multiplier(r.payout_total_bet_multiple))+summaryMetrics(r.payload.result.details)+metric(t('balances'),money(r.balance_before)+' / '+money(r.balance_after))+`<div class="bet-description">${r.skipped?t('skippedNoBet'):t('chip')+' '+money(b.base_bet)+' · '+b.numbers.map((n,i)=>BigInt(n)>0?'#'+(i+1)+': '+t('units',{count:money(n)}):null).filter(Boolean).join(', ')+' · '+t('stormChaser')+' '+t('units',{count:money(b.storm_chaser)})+' · '+t('xChaser')+' '+t('units',{count:money(b.x_chaser)})}</div>`;renderBonus(r,$('detail-stage'));$('detail-json').textContent=JSON.stringify(r,null,2);}
function cents(value){const s=String(value),[whole,fraction='']=s.replace('-','').split('.');return (s.startsWith('-')?-1n:1n)*(BigInt(whole)*100n+BigInt(fraction.padEnd(2,'0').slice(0,2)));}
function formatCents(n){const a=n<0n?-n:n;return (n<0n?'-':'')+money(a/100n)+'.'+String(a%100n).padStart(2,'0');}
function decimalMoney(value){return formatCents(cents(value));}
function renderAchievements(rows){const locale=language.replace('-','_');$('achievement-list').innerHTML=rows.map(row=>`<article class="achievement ${row.unlocked_at?'is-unlocked':''}"><div class="achievement-title"><b>${esc(row['name_'+locale])}</b><span title="${row.stars}">${'★'.repeat(row.stars)}</span></div><p>${esc(row['description_'+locale])}</p><small>${row.unlocked_at?t('unlocked')+' · '+esc(row.unlocked_at.slice(0,19).replace('T',' ')):t('locked')}</small></article>`).join('');$('achievement-count').textContent=rows.filter(row=>row.unlocked_at).length+'/'+rows.length;}
function snapshotChartData(source){
  const points=source.balance_series,indexes=points.map((point,index)=>({point,index})).filter(({point,index})=>index===0||point.sequence%100===0||index===points.length-1).map(({index})=>index);
  return {balance_series:indexes.map(index=>points[index]),counterfactual:{...source.counterfactual,series:Object.fromEntries(['best','mean','worst'].map(key=>[key,indexes.map(index=>source.counterfactual.series[key][index])]))}};
}
function chartDataForMode(){const source=chartEveryRound?(detailedChart||historyData.summary):historyData.summary;return chartEveryRound?source:snapshotChartData(source);}
function drawHistoryChart(){
  if(!historyData)return;
  $('chart-every').textContent=t('detailedChart');$('chart-hundred').textContent=t('snapshotChart');
  $('chart-every').classList.toggle('active',chartEveryRound);$('chart-hundred').classList.toggle('active',!chartEveryRound);
  const data=chartDataForMode();renderChart(data.balance_series,data.counterfactual);
}
function zoomBounds(series){if(!chartZoom)return null;return {start:series[Math.max(0,Math.min(series.length-1,chartZoom.start))].sequence,end:series[Math.max(0,Math.min(series.length-1,chartZoom.end))].sequence};}
function sequenceIndex(series,sequence,roundUp){let index=roundUp?series.findIndex(point=>point.sequence>=sequence):-1;if(!roundUp){for(let i=0;i<series.length&&series[i].sequence<=sequence;i++)index=i;}return index<0?series.length-1:index;}
async function setChartMode(everyRound){
  if(!historyData||chartEveryRound===everyRound)return;
  const before=chartDataForMode().balance_series,bounds=zoomBounds(before),wasEveryRound=chartEveryRound;
  if(everyRound&&historyData.chart_chunks&&!detailedChart){
    const source=historyData.summary,series={},actual=[source.balance_series[0]];
    for(const key of ['best','mean','worst'])series[key]=[source.counterfactual.series[key][0]];
    for(let i=0;i<historyData.chart_chunks;i++){
      $('chart-every').textContent=t('loadingSave')+' '+(i+1)+'/'+historyData.chart_chunks;
      const chunk=await api('chart_chunk',i);
      for(const [sequence,balance,skipped,total_bet,best,mean,worst] of JSON.parse(chunk.rows)){
        actual.push({sequence,balance,skipped,total_bet});
        series.best.push({sequence,balance:best});series.mean.push({sequence,balance:mean});series.worst.push({sequence,balance:worst});
      }
    }
    detailedChart={balance_series:actual,counterfactual:{...source.counterfactual,series}};
  }
  chartEveryRound=everyRound;
  if(bounds){
    const after=chartDataForMode().balance_series;
    let start=bounds.start,end=bounds.end;
    if(wasEveryRound&&!everyRound){start=Math.floor(start/100)*100;end=Math.ceil(end/100)*100;}
    chartZoom={start:sequenceIndex(after,start,false),end:sequenceIndex(after,end,true)};
    if(chartZoom.end<=chartZoom.start)chartZoom.end=Math.min(after.length-1,chartZoom.start+1);
    if(chartZoom.start===0&&chartZoom.end===after.length-1)chartZoom=null;
  }
  drawHistoryChart();
}
function fixedRtpSeries(series,percent){let wager=0n;const rate=BigInt(percent.replace('.',''))-10000n,opening=cents(series[0].balance)*100n;return series.map((p,i)=>{if(p.cumulative_bet!==undefined)wager=BigInt(p.cumulative_bet);else if(i&&!p.skipped)wager+=BigInt(p.total_bet||0);const numerator=opening+wager*rate,absolute=((numerator<0n?-numerator:numerator)+50n)/100n,value=numerator<0n?-absolute:absolute;return {...p,balance:(value<0n?'-':'')+String(absolute/100n)+'.'+String(absolute%100n).padStart(2,'0')};});}
function timelineStart(actual,alternate){const index=alternate.findIndex((p,i)=>cents(p.balance)!==cents(actual[i].balance));return index<0?-1:Math.max(0,index-1);}
function chartAxis(seriesList){let peak=0n,trough=0n;for(const points of seriesList)for(const point of points){const value=cents(point.balance);if(value>peak)peak=value;if(value<trough)trough=value;}const padded=(peak*105n+99n)/100n,required=padded>1200000n?padded:1200000n,below=(-trough*105n+99n)/100n,target=(required+below+4n)/5n;let magnitude=100000n;while(magnitude*10n<=target)magnitude*=10n;const step=[1n,2n,3n,5n,10n].find(factor=>factor*magnitude>=target)*magnitude,top=(required+step-1n)/step*step,bottom=-((below+step-1n)/step)*step;return {top,bottom,step,ticks:Array.from({length:Number((top-bottom)/step)+1},(_,i)=>bottom+BigInt(i)*step)};}
function chartLabels(points){
  const priority={best:0,mean:1,actual:2,worst:3,rtp:4},placed=points.map(p=>({...p,center:p.y})).sort((a,b)=>a.amount!==undefined&&b.amount!==undefined&&a.amount!==b.amount?(a.amount>b.amount?-1:1):a.y-b.y||priority[a.key]-priority[b.key]);
  const actual=placed.findIndex(p=>p.key==='actual'),low=55,high=365;
  // Keep the actual anchor whenever the fixed viewport has room for the other labels.
  placed[actual].center=Math.max(low+actual*36,Math.min(placed[actual].y,high-(placed.length-1-actual)*36));
  for(let i=actual-1;i>=0;i--)placed[i].center=Math.max(low+i*36,Math.min(placed[i].y,placed[i+1].center-36));
  for(let i=actual+1;i<placed.length;i++)placed[i].center=Math.min(high-(placed.length-1-i)*36,Math.max(placed[i].y,placed[i-1].center+36));
  return points.map(p=>placed.find(label=>label.key===p.key));
}
function chartDragRange(from,to,count){if(count<2||Math.abs(to-from)<6)return null;const index=x=>Math.max(0,Math.min(count-1,Math.round((x-90)/795*(count-1)))),a=index(from),b=index(to);return a===b?null:{start:Math.min(a,b),end:Math.max(a,b)};}
function renderChart(series,alternate){
  const fullSeries=series;
  if(chartZoom&&(chartZoom.start>=series.length-1||chartZoom.end<=chartZoom.start))chartZoom=null;
  const first=chartZoom?Math.max(0,chartZoom.start):0,last=chartZoom?Math.min(series.length-1,chartZoom.end):series.length-1;
  const allLines=[['actual','actual',series,'#f0c877'],['best','best',alternate.series.best,'#68dd94'],['mean','mean',alternate.series.mean,'#64b5ff'],['worst','worst',alternate.series.worst,'#fa7a85'],['rtp','fixedRtp',visibleTimelines.rtp?fixedRtpSeries(series,selectedRtp):[],'#a6a8ad']].filter(([key])=>key==='actual'||visibleTimelines[key]);
  const starts=Object.fromEntries(allLines.map(([key,,points])=>[key,key==='actual'||key==='rtp'?0:timelineStart(fullSeries,points)]));
  const lines=allLines.map(([key,label,points,color])=>[key,label,points.slice(first,last+1),color]);series=fullSeries.slice(first,last+1);
  $('chart-reset').hidden=!chartZoom;$('chart-reset').onclick=()=>{chartZoom=null;renderChart(fullSeries,alternate);};
  const axis=chartAxis(lines.map(([, ,points])=>points)),high=axis.top,low=axis.bottom,span=high-low;
  const xAt=i=>90+795*i/Math.max(1,series.length-1);
  const yAt=p=>350-280*Number((cents(p.balance)-low)*1000000n/span)/1000000;
  function polyline(points,start){
    const parts=[];
    for(let i=start;i<points.length;i++)parts.push(xAt(i).toFixed(4)+','+yAt(points[i]).toFixed(4));
    return parts.join(' ');
  }
  $('balance-chart').innerHTML=`<svg viewBox="0 0 1000 410" role="img" data-y-min="${low/100n}" data-y-max="${high/100n}" data-y-step="${axis.step/100n}" aria-label="${t('chart')}"><defs><clipPath id="chart-clip"><rect x="89" y="69" width="798" height="282"/></clipPath></defs>${axis.ticks.map(value=>{const y=350-280*Number((value-low)*1000000n/span)/1000000;return `<line x1="90" x2="885" y1="${y}" y2="${y}" stroke="${value===0n&&low<0n?'#fff':'#293642'}" ${value===0n&&low<0n?'data-zero-line="true"':'stroke-dasharray="3 5"'}/><text data-y-tick="${value/100n}" x="80" y="${y+4}" text-anchor="end">${money(value/100n)}</text>`;}).join('')}<g clip-path="url(#chart-clip)">${lines.map(([key,,points,color])=>{const absolute=starts[key],start=Math.max(0,absolute-first);return absolute<0||absolute>last?'':`<polyline data-timeline="${key}" data-start-sequence="${points[start].sequence}" points="${polyline(points,start)}" fill="none" stroke="${color}" stroke-width="${key==='actual'?2.5:1.8}" ${key==='actual'?'':'stroke-dasharray="7 5"'}/>`;}).join('')}</g><rect id="chart-selection" x="90" y="70" width="0" height="280" fill="#64b5ff33" stroke="#64b5ff" visibility="hidden" pointer-events="none"/><line id="chart-cursor" x1="90" x2="90" y1="32" y2="355" stroke="#f0c877" opacity="0"/><g id="chart-labels" pointer-events="none"></g><g id="chart-round-label" pointer-events="none"></g><text x="90" y="400">${series[0].sequence?t('roundNumber',{number:series[0].sequence}):t('opening')}</text><text x="885" y="400" text-anchor="end">${t('roundNumber',{number:series.at(-1).sequence})}</text></svg>`;
  $('timeline-note').textContent=t('timelineNote')+(visibleTimelines.rtp?' '+t('fixedRtpNote'):'')+(alternate.missing_option_rounds.length?' '+t('missingOptions',{count:alternate.missing_option_rounds.length}):'');
  $('chart-hover').textContent=t('chartHint');$('chart-hover').title='';
  const svg=$('balance-chart').querySelector('svg');let drag=null;
  const pointX=e=>Math.max(90,Math.min(885,new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse()).x));
  const clearHover=()=>{$('chart-cursor').setAttribute('opacity','0');$('chart-labels').replaceChildren();$('chart-round-label').replaceChildren();};
  const showPoint=e=>{
    const x=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse()).x,index=Math.max(0,Math.min(series.length-1,Math.round((x-90)/795*(series.length-1)))),p=series[index];
    $('chart-hover').textContent=`${p.sequence?'#'+p.sequence:t('opening')}${p.skipped?' · '+t('skipped'):''} · `+lines.map(([key,label,points])=>`${t(label)}${key==='rtp'?' '+selectedRtp+'%':''} ${decimalMoney(points[index].balance)}`).join(' / ');$('chart-hover').title=$('chart-hover').textContent;
    const cursor=$('chart-cursor'),roundX=xAt(index);cursor.setAttribute('x1',roundX);cursor.setAttribute('x2',roundX);cursor.setAttribute('opacity','1');
    const roundLabel=p.sequence?'#'+p.sequence:t('opening'),roundWidth=Math.max(58,roundLabel.length*8+18);
    $('chart-round-label').innerHTML=`<rect x="${roundX-roundWidth/2}" y="8" width="${roundWidth}" height="24" rx="5" fill="#101b27" stroke="#f0c877"/><text x="${roundX}" y="25" text-anchor="middle" style="fill:#f0c877">${esc(roundLabel)}</text>`;
    const labels=chartLabels(lines.map(([key,label,points,color])=>({key,label:t(label)+(key==='rtp'?' '+selectedRtp+'%':''),color,amount:cents(points[index].balance),value:decimalMoney(points[index].balance),x:xAt(index),y:yAt(points[index])})));
    $('chart-labels').innerHTML='<g class="chart-leaders">'+labels.map(p=>`<line x1="${p.x}" x2="${p.x}" y1="${p.y}" y2="${p.center}" stroke="${p.color}"/>`).join('')+'</g>'+labels.map(p=>`<g data-chart-label="${p.key}" data-anchor-y="${p.y}" data-center-y="${p.center}"><rect x="${p.x-75}" y="${p.center-17}" width="150" height="34" rx="5" fill="#101b27" stroke="${p.color}"/><text x="${p.x}" y="${p.center-3}" text-anchor="middle" style="fill:${p.color}">${esc(p.label)}<tspan x="${p.x}" dy="14">${esc(p.value)}</tspan></text></g>`).join('');
  };
  const finishDrag=(e,apply)=>{
    if(!drag||e.pointerId!==drag.id)return;
    const start=drag.x;drag=null;window.removeEventListener('blur',cancelDrag);svg.classList.remove('is-selecting');
    if(svg.hasPointerCapture?.(e.pointerId))svg.releasePointerCapture(e.pointerId);
    $('chart-selection').setAttribute('visibility','hidden');
    const range=apply?chartDragRange(start,pointX(e),series.length):null;
    if(range){const next={start:first+range.start,end:first+range.end};chartZoom=next.start===0&&next.end===fullSeries.length-1?null:next;renderChart(fullSeries,alternate);}else if(apply)showPoint(e);
  };
  const cancelDrag=()=>{if(drag)finishDrag({pointerId:drag.id},false);};
  svg.addEventListener('pointerdown',e=>{if(e.button!==0||e.isPrimary===false||series.length<2)return;drag={id:e.pointerId,x:pointX(e)};clearHover();svg.classList.add('is-selecting');try{svg.setPointerCapture(e.pointerId);}catch{}window.addEventListener('blur',cancelDrag);e.preventDefault();});
  svg.addEventListener('pointermove',e=>{if(!drag){showPoint(e);return;}if(e.pointerId!==drag.id)return;const x=pointX(e),selection=$('chart-selection');selection.setAttribute('x',Math.min(drag.x,x));selection.setAttribute('width',Math.abs(drag.x-x));selection.setAttribute('visibility','visible');});
  svg.addEventListener('pointerup',e=>finishDrag(e,true));
  svg.addEventListener('pointercancel',e=>finishDrag(e,false));
  svg.addEventListener('lostpointercapture',cancelDrag);
  svg.addEventListener('pointerleave',()=>{if(!drag)clearHover();});
}
function applyLanguage(){translateStatic();$('extreme-round-options').innerHTML=extremeOptionsMarkup();$('drunk-round-options').innerHTML=extremeOptionsMarkup(true);$('auto-round-options').innerHTML=[25,50,100].map(count=>`<button data-auto-rounds="${count}">${t('roundsCount',{count})}</button>`).join('');$('toast').hidden=true;$('language-picker').title=t('settings');document.querySelectorAll('[data-language]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.language===language));button.classList.toggle('selected',button.dataset.language===language);});Object.keys(assetFiles).forEach(name=>{names[name]=t(name);icons[name]=`<img class="feature-icon" src="assets/${assetFiles[name]}" alt="${names[name]}">`;});renderBetLabels();if(state){lastSequence=null;renderState(state);}renderHistory();}
async function boot(){const resize=new ResizeObserver(entries=>entries.forEach(entry=>document.documentElement.style.setProperty(entry.target.matches('header')?'--header-height':'--notice-height',entry.target.getBoundingClientRect().height+'px')));resize.observe(document.querySelector('header'));resize.observe(document.querySelector('.notice'));const initial=await api('get_state');language=initial.state.language;state=initial.state;translateStatic();await Promise.all([...Object.values(artwork),...uiArtwork,document.querySelector('#language-picker img')].map(img=>img.decode()));applyLanguage();setupBets();$('new-game').addEventListener('click',newGame);
  $('language-picker').addEventListener('click',()=>showView('settings-view'));$('language-options').addEventListener('click',e=>{const button=e.target.closest('[data-language]');if(!button)return;action(async()=>{const response=await api('set_language',button.dataset.language);language=response.state.language;state=response.state;applyLanguage();return response;});});
  $('full-cover').addEventListener('click',()=>addBets(Array.from({length:20},(_,i)=>i)));$('clear-bets').addEventListener('click',()=>{chipBets.fill(0n);updateWager();});['odd','even'].forEach((key,parity)=>$(key+'-bets').addEventListener('click',()=>{addBets(Array.from({length:10},(_,i)=>i*2+parity));}));
  $('achievements-button').addEventListener('click',()=>action(async()=>{const response=await api('get_achievements');renderAchievements(response.achievements);showView('achievements-view');unseenAchievements=false;$('achievements-button').classList.remove('has-unread');}));
  const bank=$('bankroll-button');bank.addEventListener('pointerdown',e=>{if(e.button===0)startApeHold();});for(const event of ['pointerup','pointercancel','pointerleave','blur'])bank.addEventListener(event,cancelApeHold);window.addEventListener('blur',cancelApeHold);bank.addEventListener('contextmenu',e=>e.preventDefault());bank.addEventListener('keydown',e=>{if(['Space','Enter'].includes(e.code)&&!e.repeat)startApeHold();});bank.addEventListener('keyup',cancelApeHold);$('cancel-ape').addEventListener('click',()=>$('ape-dialog').close());$('enable-ape').addEventListener('click',()=>action(async()=>{const r=await api('enable_ape');$('ape-dialog').close();return r;}));
  $('bankroll-button').addEventListener('click',()=>{if(busy||state?.pending||state?.degenerate_mode)return;const now=performance.now();balanceClicks=balanceClicks.filter(time=>now-time<=5000);balanceClicks.push(now);if(balanceClicks.length>=7){balanceClicks=[];$('degenerate-dialog').showModal();}});$('cancel-degenerate').addEventListener('click',()=>$('degenerate-dialog').close());$('enable-degenerate').addEventListener('click',()=>action(async()=>{const r=await api('enable_degenerate');$('degenerate-dialog').close();return r;}));
  $('halve-bets').addEventListener('click',halveBets);$('double-bets').addEventListener('click',doubleBets);
  $('extreme-progress-dialog').addEventListener('cancel',e=>e.preventDefault());$('close-extreme-summary').addEventListener('click',()=>$('extreme-summary-dialog').close());for(const id of ['extreme-round-options','drunk-round-options'])$(id).addEventListener('click',e=>{const button=e.target.closest('[data-extreme-rounds]');if(!button)return;$('auto-dialog').close();extremeAutoSpin(Number(button.dataset.extremeRounds));});
  $('auto-spin').addEventListener('click',()=>toggleAutoSpin());$('auto-more').addEventListener('click',()=>$('auto-dialog').showModal());$('close-auto').addEventListener('click',()=>$('auto-dialog').close());$('auto-round-options').addEventListener('click',e=>{const button=e.target.closest('[data-auto-rounds]');if(!button)return;$('auto-dialog').close();toggleAutoSpin(Number(button.dataset.autoRounds));});$('spin').addEventListener('click',()=>spinRound(false));$('skip').addEventListener('click',()=>spinRound(true));$('play-tab').addEventListener('click',showPlay);$('back-play').addEventListener('click',showPlay);$('history-tab').addEventListener('click',showHistory);$('open-save').onclick=()=>openHistory('picked');$('open-current').onclick=()=>openHistory('current');
  ['kind-filter','bonus-filter'].forEach(id=>$(id).addEventListener('change',()=>{historyPage=0;action(loadHistory);}));$('prev-page').addEventListener('click',()=>{if(historyPage>0){historyPage--;action(loadHistory);}});$('next-page').addEventListener('click',()=>{if(historyData&&historyPage+1<historyData.pages){historyPage++;action(loadHistory);}});
  $('chart-every').onclick=()=>action(()=>setChartMode(true));$('chart-hundred').onclick=()=>action(()=>setChartMode(false));
  $('compress-copy').onclick=()=>action(async()=>{
    $('compress-copy').textContent=t('loadingSave');
    try{const copy=await api('compress_copy');$('compress-copy').hidden=true;$('archive-note').textContent=t('copyReady',{path:copy.path});}
    finally{$('compress-copy').textContent=t('compressCopy');}
  });
  $('rtp-value').addEventListener('change',()=>{selectedRtp=$('rtp-value').value;if(historyData)drawHistoryChart();});
  document.querySelectorAll('[data-timeline-toggle]').forEach(input=>input.addEventListener('change',()=>{visibleTimelines[input.dataset.timelineToggle]=input.checked;if(historyData)drawHistoryChart();}));
  document.addEventListener('keydown',e=>{if(e.code==='Space'&&e.target?.closest?.('#auto-spin,#auto-more'))e.preventDefault();if(!['Space','Enter','NumpadEnter','KeyS','KeyR','Digit1','Digit2','Digit3','Numpad1','Numpad2','Numpad3'].includes(e.code)||e.repeat||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey||e.isComposing||busy||$('play-view').hidden||document.querySelector('dialog[open]')||e.target.closest?.('input,select,textarea,[contenteditable="true"]'))return;if(/^(Digit|Numpad)[123]$/.test(e.code)){const button=document.querySelector('#stage [data-choice="'+(Number(e.code.slice(-1))-1)+'"]');if(state?.pending?.phase==='choice'&&state.pending.wheel.bonus==='StormBonus'&&button&&!button.disabled){e.preventDefault();button.click();}return;}if(e.code==='KeyR'){const random=document.querySelector('#stage [data-random-choice]');if(state?.pending?.phase==='choice'&&random&&!random.disabled){e.preventDefault();random.click();}return;}if(state?.pending)return;if(e.code==='KeyS'){if(!$('skip').disabled){e.preventDefault();spinRound(true);}return;}const button=e.target.closest?.('button');if(button&&!button.matches('#spin,[data-bet],[data-remove],#full-cover,#clear-bets,#odd-bets,#even-bets')&&!(e.code==='Space'&&['auto-spin','auto-more'].includes(button.id)))return;if(e.code==='Space'&&$('stage').querySelector('.close-feature')){e.preventDefault();closeBonus();return;}if(!$('spin').disabled){e.preventDefault();spinRound(false);}});
  await action(async()=>initial.state.active?resumeRound(initial):api('new_game'));
}
window.addEventListener('pywebviewready',()=>boot().catch(e=>{console.error(e);toast(t('assetsFailed'));}),{once:true});
