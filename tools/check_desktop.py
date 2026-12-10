"""Exercise the real Windows WebView2 UI with disposable deterministic sessions.

This is a development check, never a playable casino model. It opens its own window,
uses temporary saves and writes a small validation receipt before closing.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import time

from lightning_storm.app import GameAPI, UI, WINDOW_TITLES
from lightning_storm.bonuses import battery_charger, fireball, hot_spot, lightning_storm, monster_mash
from lightning_storm.core import WheelResult


class Fixtures:
    version = 'desktop-integration-fixtures-not-random'
    def __init__(self):
        board = [3]*108
        board[10] = 100
        self.bonuses = [
            battery_charger([('Regular',5),('Global',2)]+[('Regular',v) for v in (5,10,15,20,30,40,50,100)],['red','green']+['red']*7),
            monster_mash([('Regular',12),('Special',2),('Regular',4)]),
            fireball([None]+[5]*148,[0,1]),
            hot_spot(board,[r*9+c for r in range(3) for c in range(3)],boost=2),
            lightning_storm([400,30,50,200,15,20,100,10],[2,3,5],[([6],1),([4],0),([1,7],2)]),
            None]
        self.count = 0
        self.symbols = ('BatteryCharger',)*6+('MonsterMash',)*5+('Fireball',)*4+('HotSpot',)*4+('StormBonus',)
        self.number_order = tuple(range(1,21))
        self.rtp_calibration = {'analytic':{'numbers':.9513,'storm_chaser':.9512,'x_chaser':.9513,'full_cover':.9512911475409836}}
    def configuration(self):
        return {'version':self.version,'status':'test fixtures only'}
    def draw(self):
        bonus=self.bonuses[self.count%len(self.bonuses)]
        self.count+=1
        self.symbols=self.symbols[1:]+self.symbols[:1]
        self.number_order = tuple((i+self.count)%20+1 for i in range(20))
        assignments = [None]*20
        for i,(number,name) in enumerate(zip(self.number_order,self.symbols)):
            assignments[number-1] = (name,bonus.boost if bonus and i==self.symbols.index(bonus.bonus) else 2 if i==1 else 1)
        return (WheelResult(self.number_order[self.symbols.index(bonus.bonus)],bonus.bonus,bonus.boost) if bonus else WheelResult(),bonus,assignments)


CHECKS = r"""
(async()=>{
 const checks=[],errors=[];
 window.addEventListener('error',e=>errors.push(e.message));
 window.addEventListener('unhandledrejection',e=>errors.push(String(e.reason)));
 const assert=(v,name)=>{if(!v)throw Error(name);checks.push(name);};
 const until=async predicate=>{for(let i=0;i<450;i++){if(predicate())return;await new Promise(r=>setTimeout(r,40));}throw Error('UI timeout');};
 const changeLanguage=async locale=>{document.getElementById('language-picker').click();if(!document.getElementById('language-dialog').open)throw Error('language dialog did not open');document.querySelector('[data-language="'+locale+'"]').click();await until(()=>!busy&&language===locale&&!document.getElementById('language-dialog').open);};
 const checkBonusFit=()=>{const stage=document.getElementById('stage'),box=stage.getBoundingClientRect(),body=stage.querySelector('.bonus-body');assert(box.top>=10&&box.bottom<=innerHeight-10&&box.left>=10&&box.right<=innerWidth-10,'Bonus fully fits the viewport: '+stage.dataset.bonus);assert(body.scrollHeight<=body.clientHeight+1&&body.scrollWidth<=body.clientWidth+1,'Bonus body has no internal scrolling: '+stage.dataset.bonus);};
 const click=async(id,predicate)=>{document.getElementById(id).click();await until(()=>!busy&&predicate());};
 try{
  await until(()=>state&&!busy);
  assert(state.active&&state.save_name&&chipValue===10&&!document.getElementById('spin').disabled,'startup creates a playable save with chip 10');
  assert(document.getElementById('recent-rounds').textContent===t('noHistory'),'large empty history message');
  assert(document.getElementById('history-tab').disabled,'statistics unavailable before the first completed round');
  for(const locale of ['zh-Hant','es','zh-Hans','en']){await changeLanguage(locale);assert(document.getElementById('spin').textContent.includes(t('spin')),'static UI translated: '+locale);}
  assert(document.querySelectorAll('#language-options [data-language]').length===4,'four selectable languages');
  const translatedBody=document.body.cloneNode(true);translatedBody.querySelectorAll('#language-dialog,pre,script').forEach(node=>node.remove());
  assert(!/[\u3400-\u9fff]/.test(translatedBody.textContent),'English UI has no untranslated Chinese text');
  assert(document.querySelector('#language-picker img').naturalWidth>0,'generated globe icon loads from local assets');
  assert(document.getElementById('recent-panel').parentElement.classList.contains('arena-top'),'recent rounds occupy the Storm Lab heading area');
  await click('new-game',()=>state.active);
  assert(document.getElementById('stage').children.length===0&&!document.getElementById('feature-legend'),'duplicate result panel and bottom legend removed');
  const largeWheel=document.querySelector('.wheel-shell').getBoundingClientRect();assert(largeWheel.width>450,'wheel enlarged beyond the old 350 pixel cap');
  await showHistory();assert(document.getElementById('history-view').hidden,'empty new game cannot open statistics');
  assert(state.model_rtp.numbers===.9513,'calibrated model RTP still supplied by the backend');
  assert(document.querySelector('.arena-label').hidden&&document.getElementById('round-tag').hidden,'middle section title and round tag removed from view');
  assert(!document.querySelector('#chip-picker').textContent.includes('▾'),'chip picker has no down arrow');
  assert(!document.querySelector('.results details'),'result sidebar has no raw details or rules section');
  assert(document.getElementById('spin').closest('.result-column')&&!document.getElementById('spin').closest('.results')&&document.querySelector('.round-actions').getBoundingClientRect().top>=document.querySelector('.results').getBoundingClientRect().bottom,'round controls are outside and below the result panel');
  const startBox=document.getElementById('spin').getBoundingClientRect(),skipBox=document.getElementById('skip').getBoundingClientRect();assert(Math.abs(startBox.width-startBox.height)<1&&Math.abs(skipBox.width-skipBox.height)<1,'start and skip buttons are square');
  const chasers=[...document.querySelectorAll('#chaser-bets .chaser')].map(node=>node.getBoundingClientRect());
  assert(Math.abs(chasers[0].top-chasers[1].top)<1&&Math.abs(chasers[0].width-chasers[1].width)<1&&Math.abs(chasers[0].height-chasers[1].height)<1,'Chasers share one row with equal dimensions');
  assert(!document.querySelector('#chaser-bets small'),'Chaser helper text removed');
  assert([...document.querySelectorAll('.chaser-target')].every(button=>button.querySelector('strong').getBoundingClientRect().top>=button.querySelector('.name').getBoundingClientRect().bottom),'Chaser amounts appear below their names');
  const fixedFrames=new Map(),resultFrames=[];new MutationObserver(()=>{const stage=document.getElementById('stage'),box=stage.getBoundingClientRect();if(stage.classList.contains('feature-overlay')&&box.height>0){const key=stage.dataset.bonus+':'+innerHeight;if(!fixedFrames.has(key))fixedFrames.set(key,[]);fixedFrames.get(key).push(box.height);}const result=document.querySelector('.results').getBoundingClientRect();if(result.height>0)resultFrames.push(result.height);}).observe(document.getElementById('stage'),{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['class','data-bonus']});
  let hiddenHotSpot=true,hotSpotPreviews=0;const realRenderBonus=renderBonus;renderBonus=(record,target=document.getElementById('stage'))=>{realRenderBonus(record,target);if(target===document.getElementById('stage')&&record.payload.result.wheel.bonus==='HotSpot'&&!record.sequence){hotSpotPreviews++;hiddenHotSpot&&=[...target.querySelectorAll('.hot-board button')].every(cell=>cell.textContent==='?'&&!cell.hasAttribute('title')&&!cell.classList.contains('double'));}};
  const fixedLayout=JSON.stringify(state.wheel_features);
  const initialNumbers=JSON.stringify(state.wheel_numbers);
  document.getElementById('chip-picker').click();assert(document.getElementById('chip-dialog').open,'chip picker opens a modal');
  document.querySelector('[data-chip="50"]').click();assert([...document.querySelectorAll('[data-chip]')].map(node=>node.dataset.chip).join(',')==='10,50,250,1000','only four chip denominations');assert(!document.getElementById('chip-dialog').open&&chipValue===50,'select chip and close modal');
  document.querySelector('[data-bet="0"]').click();assert(chipBets[0]===60n,'mixed chip values accumulate without repricing old bets');
  document.getElementById('clear-bets').click();document.getElementById('odd-bets').click();
  assert(chipBets.slice(0,20).every((v,i)=>v===(i%2===0?50n:0n)),'odd shortcut places one current chip on each odd number');
  document.getElementById('even-bets').click();assert(chipBets.slice(0,20).every(v=>v===50n),'even shortcut fills even numbers');
  document.querySelector('[data-remove="0"]').click();assert(chipBets[0]===0n&&document.querySelector('[data-remove="0"]').hidden,'red x removes the whole position');
  document.getElementById('chip-picker').click();document.querySelector('[data-chip="10"]').click();
  const oldNumbers=chipBets.slice(0,20);document.getElementById('full-cover').click();assert(chipBets.slice(0,20).every((value,index)=>value===oldNumbers[index]+10n),'all-number shortcut adds the selected chip to every number');
  assert(chipBets[20]===0n&&chipBets[21]===0n,'all-number shortcut does not bet on Chasers');
  document.querySelector('[data-bet="20"]').click();const chaserStake=chipBets[20];document.getElementById('full-cover').click();assert(chipBets[20]===chaserStake&&chipBets[21]===0n,'all-number shortcut preserves existing Chaser stakes');
  document.getElementById('clear-bets').click();document.getElementById('full-cover').click();document.getElementById('full-cover').click();assert(document.getElementById('wager').textContent.includes('400'),'twenty 20-point number bets cost 400');
  for(let j=0;j<2;j++){document.querySelector('[data-bet="20"]').click();document.querySelector('[data-bet="21"]').click();}assert(document.getElementById('wager').textContent.includes('610'),'Chasers can be added separately for a 610-point reference wager');
  document.dispatchEvent(new KeyboardEvent('keydown',{code:'Enter',bubbles:true,cancelable:true}));await until(()=>state.pending?.phase==='wheel');
  assert(state.balance==='9390'&&document.getElementById('balance').textContent==='9,390','wager deducted and displayed before wheel animation');
  await until(()=>!busy&&state.last_round?.sequence===1);
  assert(document.querySelectorAll('#stage .battery').length===10,'Battery renders all ten cells');
  assert(state.last_round.payout===4000,'Battery Double pays exactly once');checkBonusFit();
  assert(state.completed_rounds===1,'Enter starts exactly one round');
  assert(lastFeaturePresentation.decisions.length===10&&lastFeaturePresentation.sectors.length===9&&lastFeaturePresentation.automatic.join(',')==='9'&&lastFeaturePresentation.duration_ms>=6090,'Battery spins half a second with 0.2 second gaps');
  assert(document.querySelectorAll('#stage .battery-wheel-sector.green').length===2&&document.querySelectorAll('#stage .battery-wheel-sector.red').length===6,'Battery wheel has two green and six red slices');
  assert(lastFeaturePresentation.sectors[0]!==0&&[0,4].includes(lastFeaturePresentation.sectors[1])&&lastFeaturePresentation.sectors.slice(2).every(v=>![0,4].includes(v)),'Battery wheel lands on saved red and green decisions');
  assert(!document.querySelector('#stage .event-log'),'Battery text log removed');const lastSpin=state.last_round.payload.result.details.events.filter(e=>e.step==='battery').at(-1);assert(document.querySelector('#stage .battery-wheel').style.transform===`rotate(${-batterySector(lastSpin)*45}deg)`,'automatic last battery leaves the wheel at its last real spin');
  assert(lastFeaturePresentation.decision_starts.slice(1).every((start,i)=>start-lastFeaturePresentation.decision_stops[i]>=190),'Battery pause measured between stop and next start');
  assert([...document.querySelectorAll('#stage .battery strong,#stage .battery small')].every(node=>getComputedStyle(node).textAlign==='center'),'battery values and indices horizontally centered');
  assert(document.querySelector('#stage .settlement-text').textContent.includes('You won 4,000 PTS'),'participating Bonus footer shows exact points');
  assert(document.querySelectorAll('#recent-rounds .recent-round').length===1,'recent outcomes appear at the top');
  const wheelRect=document.querySelector('.wheel-shell').getBoundingClientRect(),overlayRect=document.querySelector('#stage.feature-overlay').getBoundingClientRect();
  assert(overlayRect.top<wheelRect.bottom&&overlayRect.bottom>wheelRect.top,'Bonus overlays the wheel region');
  assert(uiArtwork.every(img=>img.complete&&img.naturalWidth>0),'all four chips and random dice load');
  assert(Object.values(artwork).every(img=>img.complete&&img.naturalWidth>0),'all six local PNG icons load');
  assert(JSON.stringify(state.wheel_numbers)!==initialNumbers,'number labels are reassigned after bets lock');
  assert(lastAnimation.bonus_ms>=490&&lastAnimation.pause_ms>=190&&lastAnimation.boost_ms>=490&&lastAnimation.turns>=3&&lastAnimation.turns<4,'boost reshuffle lasts half a second and wheel turns three to four times');
  assert(Math.abs(lastAnimation.duration_ms/lastAnimation.turns-400)<.001,'rotation speed is 0.4 seconds per turn');
  assert(lastAnimation.sector===state.last_round.payload.result.details.wheel_sector,'animation lands on saved outcome');
  document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',bubbles:true,cancelable:true}));assert(!document.getElementById('stage').classList.contains('feature-overlay'),'Space first closes the completed Bonus');
  document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',bubbles:true,cancelable:true}));document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',repeat:true,bubbles:true,cancelable:true}));await until(()=>!busy&&state.last_round?.sequence===2);assert(state.completed_rounds===2,'Space starts one round and ignores held-key repeats');
  assert(document.querySelectorAll('#stage .reel').length===3,'Monster renders three reels');
  assert(state.last_round.payout===640,'Monster +12 x2 +4 pays 32x');checkBonusFit();
  assert(lastFeaturePresentation.settled.join(',')==='0,1,2'&&lastFeaturePresentation.duration_ms>=890,'Monster settles one reel every 0.3 seconds');
  assert(document.querySelector('#stage .landed .multiplicative').textContent==='×2','Special shows a gold multiplier');
  assert(lastFeaturePresentation.strip_lengths.every(n=>n>16)&&document.querySelectorAll('#stage .virtual-strip').length===3,'Monster uses full virtual reel strips');
  await click('spin',()=>state.last_round?.sequence===3);
  assert(!!document.querySelector('#stage canvas'),'Fireball canvas renders');const fireCanvas=document.querySelector('#stage canvas'),fireBody=document.querySelector('#stage .bonus-body');assert(fireCanvas.getBoundingClientRect().height>fireBody.clientHeight*.75,'Fireball board fills the available body height');assert(fireCanvas.dataset.finalPocket==='1','Fireball marks the final landing with an orange circle');
  assert(!document.querySelector('#stage .event-log'),'Fireball contains no process text log');
  assert(!/pocket|landing/i.test(document.querySelector('#stage').textContent),'Fireball does not display the landing pocket');
  assert(state.last_round.payout===200,'Fireball Double not paid as a standalone award');checkBonusFit();
  assert(lastFeaturePresentation.throw_starts[1]-lastFeaturePresentation.landing_times[0]>=490,'Fireball waits half a second after Double before rethrow');
  assert(lastFeaturePresentation.preview_visits===20&&lastFeaturePresentation.landings.length===2&&lastFeaturePresentation.duration_ms>=4600,'Fireball shows ten passing results per toss before landing');
  await click('spin',()=>!!state.pending);
  assert(document.querySelectorAll('#stage [data-choice]').length===108,'Hot Spot has 108 hidden choices');
  assert(!('options' in state.pending),'pending response contains no final answers');
  assert(document.getElementById('spin').disabled&&document.getElementById('new-game').disabled,'pending locks wager and new game');
  await until(()=>document.querySelector('#stage [data-random-choice] img').naturalWidth>0);assert(document.querySelector('#stage [data-random-choice] img').naturalWidth>0,'generated random dice is available for Hot Spot');document.querySelector('#stage [data-choice="10"]').click();
  await until(()=>document.querySelector('#stage').dataset.phase==='presenting');
  assert(document.getElementById('spin').disabled,'next round disabled during Bonus animation');
  const locked=await window.pywebview.api.start_round('must-wait',bets());assert(!locked.ok,'backend also blocks the next round during animation');
  assert((await window.pywebview.api.get_state()).state.last_round.sequence===3,'Bonus remains unsettled during reveal');
  await until(()=>!busy&&!state.pending);
  assert(hotSpotPreviews>0&&hiddenHotSpot,'Hot Spot never inserts final values or Double frames before reveal');
  assert(document.querySelectorAll('#stage .double').length===9,'Hot Spot shows exactly nine doubled cells');
  assert(lastFeaturePresentation.revealed_values.join(',')==='6,200','Hot Spot reveals distinct values in ascending order');
  assert(valueColor(3,3,200)==='#2b7ce0'&&valueColor(200,3,200)==='#e7393f','Hot Spot colors interpolate from blue to red');
  assert(state.last_round.payout===16000,'Hot Spot chosen cell settles with boost and X Chaser');checkBonusFit();
  assert(lastFeaturePresentation.reveal_times[1]-lastFeaturePresentation.reveal_times[0]>=290&&lastFeaturePresentation.double_time-lastFeaturePresentation.reveal_times.at(-1)>=990,'Hot Spot waits 0.3 seconds between groups and one second before x2');
  assert(document.querySelector('#stage .bonus-boost').textContent==='X2','boost shown in a large gold label');
  for(const locale of ['zh-Hans','zh-Hant','es','en']){await changeLanguage(locale);assert(document.querySelector('#stage .settlement-text').textContent.includes(t('youWon',{amount:'16,000'}))&&document.querySelector('#stage .bonus-title').textContent.includes(names.HotSpot),'Bonus results translated: '+locale);}
  const closeFeature=document.querySelector('#stage .close-feature'),closeRect=closeFeature.getBoundingClientRect();
  const stageRect=document.querySelector('#stage').getBoundingClientRect(),footerRect=document.querySelector('#stage .bonus-settlement').getBoundingClientRect();
  assert(Math.abs(footerRect.height/document.getElementById('stage').clientHeight-.1)<.02,'bottom ten percent reserved for settlement');
  const settlementText=document.querySelector('#stage .settlement-text').getBoundingClientRect();assert(settlementText.right<=closeRect.left+1&&Math.abs(settlementText.width/(settlementText.width+closeRect.width)-.7)<.02,'settlement footer uses seventy percent text and thirty percent close button');
  const winningCard=document.querySelector('#recent-rounds .recent-round');assert(winningCard.querySelector('.recent-multiplier').textContent==='400×','recent multiplier divides payout by the actual effective stake including X Chaser');
  assert(winningCard.querySelector('.recent-boost').textContent==='×2','recent boost badge is shown over the icon');
  const meanLabel=winningCard.querySelector('.recent-mean span').getBoundingClientRect(),meanValue=winningCard.querySelector('.recent-mean em');assert(meanValue.getBoundingClientRect().top>=meanLabel.bottom&&getComputedStyle(meanValue).fontStyle==='italic'&&meanValue.textContent.startsWith('('),'recent mean uses a new line and italic parentheses');
  document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',bubbles:true}));assert(!document.getElementById('stage').classList.contains('feature-overlay'),'completed Bonus can uncover the wheel');
  await click('spin',()=>!!state.pending);
  assert(document.querySelectorAll('#stage [data-choice]').length===3,'Storm has three hidden choices');
  await until(()=>document.querySelector('#stage [data-random-choice] img').naturalWidth>0);assert(document.querySelector('#stage [data-random-choice] img').naturalWidth>0,'generated random dice is available for Storm');const oldRandom=Math.random;Math.random=()=>.9;document.querySelector('#stage [data-random-choice]').click();Math.random=oldRandom;await until(()=>!busy&&!state.pending);
  assert(document.querySelectorAll('#stage .offer').length===3,'Storm reveals all offers');
  assert(document.querySelector('#stage .formula').textContent.includes('100'),'Storm formula visible');
  assert(state.last_round.payout===8000,'Storm merges original and Chaser stakes');checkBonusFit();
  assert(document.querySelectorAll('#stage [data-storm-cell]').length===8&&document.querySelector('#stage [data-storm-cell="0"]').textContent==='400×','Storm billboard has eight regulars with 400 at the top');
  assert([...document.querySelectorAll('#stage [data-storm-global]')].map(node=>node.textContent).join(',')==='×2,×3,×5','Storm globals occupy the bottom left of the billboard');
  assert(lastFeaturePresentation.strikes.join(',')==='300,30,200'&&lastFeaturePresentation.previews.every(visits=>visits.length===5),'Storm reveals strikes 1-3 with five previews and a sixth actual result');
  assert(lastFeaturePresentation.previews.some(visits=>visits.some(visit=>visit.indices.length>1)),'Storm previews can select multiple regular cells');
  assert(lastFeaturePresentation.previews.every(visits=>visits.slice(1).every((visit,i)=>visit.time_ms-visits[i].time_ms>=290)),'Storm preview results last 0.3 seconds each');
  assert(lastFeaturePresentation.strike_starts.slice(1).every((start,i)=>start-lastFeaturePresentation.strike_stops[i]>=490),'Storm pauses another half second between strikes');
  assert(lastFeaturePresentation.globals.every(indices=>indices.length<=1)&&lastFeaturePresentation.duration_ms>=6300,'Storm determines one global before each strike and waits for the full sequence');
  await click('spin',()=>state.last_round?.sequence===6);
  assert(document.getElementById('result').textContent.includes('Evo Leaf')&&!!document.querySelector('#result img[src="assets/EvoLeaf.png"]')&&document.getElementById('stage').children.length===0,'Leaf result shown once in the right panel');
  assert(document.querySelectorAll('#recent-rounds .recent-round').length===6,'recent history includes completed rounds');
  assert(document.querySelector('#recent-rounds .recent-status').textContent===''&&document.querySelector('#recent-rounds .recent-multiplier').textContent==='','Leaf shows neither a multiplier nor a nonparticipation label');
  assert(getComputedStyle(document.querySelector('#recent-rounds .recent-round')).backgroundColor==='rgb(61, 66, 72)','Evo Leaf recent card has a gray background');
  const balance=state.balance;
  for(let n=7;n<=11;n++)await click('skip',()=>state.last_round?.sequence===n);
  assert(state.balance===balance&&state.last_round.skipped,'skips reveal results without money movement');
  assert(document.querySelector('#stage .not-participating').textContent==='Not participating','skipped Bonus has a red nonparticipation label');
  assert(/30×.*300×: You did not participate/.test(document.querySelector('#stage .settlement-text').textContent),'unplayed Storm footer shows final multiplier range');
  assert(document.querySelectorAll('#recent-rounds .recent-round small').length>=2,'recent Hot Spot and Storm include means');
  assert(document.querySelector('#recent-rounds .recent-entry').dataset.sequence==='11','newest recent round displayed on the left');
  assert(!/PTS|#/.test(document.getElementById('recent-rounds').textContent),'recent cards contain no profit units or round numbers');
  const skippedEntry=document.querySelector('#recent-rounds .recent-entry'),skipLabel=skippedEntry.querySelector('.recent-round>b'),skipCard=skippedEntry.querySelector('.recent-round');assert(skipLabel&&skipLabel.textContent===t('skipped'),'skipped label replaces the profit amount');
  assert(getComputedStyle(skipLabel).color==='rgb(255, 218, 112)'&&getComputedStyle(skipCard.querySelector('.recent-multiplier')).color==='rgb(164, 173, 182)','skipped status is yellow and its multiplier is gray');
  assert(JSON.stringify(state.wheel_features)!==fixedLayout,'feature positions reshuffle across spins');
  const numbered=state.last_round.payload.result.details.wheel_assignments;
  assert(state.wheel_numbers.every((number,i)=>numbered[number-1][0]===state.wheel_features[i]),'number permutation preserves physical feature positions');
  assert(document.getElementById('skip').disabled,'sixth consecutive skip disabled');
  await click('history-tab',()=>!!historyData);
  assert(historyData.summary.paid_rounds===6&&historyData.summary.skipped_rounds===5,'statistics exclude skip wagers');
  assert(getComputedStyle(document.body).overflowY!=='hidden','statistics can scroll after switching away from an open Bonus');
  assert(document.querySelectorAll('#balance-chart svg').length===1,'balance chart renders');
  for(const locale of ['zh-Hans','zh-Hant','es','en']){await changeLanguage(locale);assert(document.querySelector('#save-picker option:checked').textContent.includes(t('current'))&&document.querySelector('#stats-cards').textContent.includes(t('totalWager')),'statistics and save picker translated: '+locale);}
  assert(document.querySelectorAll('#balance-chart [stroke-dasharray="7 5"]').length===1&&!!document.querySelector('[data-timeline="mean"]'),'only mean timeline displayed by default');
  document.querySelector('[data-timeline-toggle="best"]').click();document.querySelector('[data-timeline-toggle="worst"]').click();
  assert(document.querySelectorAll('#balance-chart [stroke-dasharray="7 5"]').length===3,'three checkboxes independently enable timelines');
  document.querySelector('[data-timeline-toggle="mean"]').click();assert(!document.querySelector('[data-timeline="mean"]'),'mean checkbox hides its line');
  document.querySelector('[data-timeline-toggle="mean"]').click();
  assert(document.querySelector('#balance-chart svg').dataset.yMin==='0','chart y axis starts at zero');
  const actualVisibility={...visibleTimelines},fakePoints=(end)=>[{sequence:0,balance:'10000',skipped:false},{sequence:1,balance:String(end),skipped:false}],fakeActual=fakePoints(20000),fakeAlternate={series:{best:fakePoints(200000),mean:fakePoints(15000),worst:fakePoints(9000)},missing_option_rounds:[]};
  Object.assign(visibleTimelines,{best:false,mean:true,worst:false});renderChart(fakeActual,fakeAlternate);const withoutBest=Number(document.querySelector('#balance-chart svg').dataset.yMax);
  visibleTimelines.best=true;renderChart(fakeActual,fakeAlternate);const withBest=Number(document.querySelector('#balance-chart svg').dataset.yMax);assert(withBest>withoutBest&&withoutBest===25000,'chart ceiling uses only currently visible lines');
  assert([...document.querySelectorAll('[data-y-tick]')].every(tick=>BigInt(tick.dataset.yTick)%1000n===0n&&!tick.textContent.includes('.')),'chart ticks are whole thousands without decimal cents');Object.assign(visibleTimelines,actualVisibility);renderChart(historyData.summary.balance_series,historyData.summary.counterfactual);
  assert(Number(document.querySelector('#balance-chart svg').dataset.yMax)>=12000,'chart top is at least 12000');
  for(const expectedX of [90,420,885]){const svg=document.querySelector('#balance-chart svg'),point=new DOMPoint(expectedX,100).matrixTransform(svg.getScreenCTM());svg.dispatchEvent(new PointerEvent('pointermove',{clientX:point.x,clientY:point.y}));const count=historyData.summary.balance_series.length,index=Math.round((expectedX-90)/795*(count-1)),snapped=90+795*index/(count-1);assert(Math.abs(Number(document.getElementById('chart-cursor').getAttribute('x1'))-snapped)<.01,'chart pointer uses SVG coordinates at '+expectedX);const labels=[...document.querySelectorAll('[data-chart-label]')];assert(labels[0].dataset.centerY===labels[0].dataset.anchorY&&labels.every((p,i)=>labels.slice(i+1).every(q=>Math.abs(Number(p.dataset.centerY)-Number(q.dataset.centerY))>=35.9)),'chart labels preserve actual balance anchor without overlaps');}
  const oldScroll=scrollY;scrollTo(0,200);assert(Math.abs(document.querySelector('header').getBoundingClientRect().top)<1,'navigation remains frozen after scrolling');scrollTo(0,oldScroll);
  Object.assign(visibleTimelines,{best:false,mean:true,worst:false});renderChart(fakeActual,{...fakeAlternate,series:{...fakeAlternate.series,mean:fakePoints(-5898.56)}});assert(Number(document.querySelector('#balance-chart svg').dataset.yMin)<-5898&&document.querySelector('[data-zero-line]').getAttribute('stroke')==='#fff','negative visible balances expand the axis and add a white zero line');Object.assign(visibleTimelines,actualVisibility);renderChart(historyData.summary.balance_series,historyData.summary.counterfactual);

  document.querySelector('[data-round="4"]').click();await until(()=>!busy&&document.getElementById('detail-title').textContent.startsWith('#4'));
  assert(document.querySelectorAll('#detail-stage .hot-board button').length===108,'archive reconstructs complete board');
  const filter=document.getElementById('kind-filter');filter.value='skipped';filter.dispatchEvent(new Event('change'));
  await until(()=>!busy&&historyData.filtered_rounds===5);
  assert(document.querySelectorAll('#history-rows tr').length===5,'skip filter correct');
  await click('new-game',()=>state.balance==='10000'&&!state.last_round);
  assert(document.getElementById('history-view').hidden,'new game returns to play');
  assert(document.getElementById('save-picker').value===state.save_name&&!historyData,'new game selects its current save for subsequent statistics');
  assert(document.getElementById('history-tab').disabled&&document.querySelectorAll('#recent-rounds .recent-round').length===0,'new game clears recent outcomes and locks statistics');
  assert(state.wheel_features.length===20,'new sessions retain twenty feature sectors');
  chipBets[0]=9007199254740993n*20n;updateWager();
  assert(document.getElementById('wager').textContent.includes('180,143,985,094,820,450'),'BigInt wager remains exact');
  await click('spin',()=>!document.getElementById('toast').hidden);
  assert(state.balance==='10000'&&!state.last_round,'unaffordable large bet does not generate or debit');
  document.getElementById('clear-bets').click();document.getElementById('full-cover').click();document.getElementById('full-cover').click();for(let j=0;j<2;j++){document.querySelector('[data-bet="20"]').click();document.querySelector('[data-bet="21"]').click();}
  const realAnimation=animateWheel;animateWheel=async()=>{throw Error('simulated interruption');};
  try{await click('spin',()=>state.last_round?.sequence===1);}finally{animateWheel=realAnimation;}
  assert(document.getElementById('result').textContent.includes('Evo Leaf')&&document.getElementById('stage').children.length===0,'interrupted animation still reveals the locked round without a duplicate panel');
  assert(state.balance==='9390','interrupted animation does not charge twice or lose settlement');
  await click('history-tab',()=>!!historyData);assert(historyData.name===state.save_name,'statistics opens the current new save after its first round');
  document.getElementById('back-play').click();
  for(let n=2;n<=13;n++){
    const response=await api('start_round','recent-'+n,bets(),n<=6);
    let next=await api('reveal_wheel',response.state.pending.id);
    if(next.state.pending.phase==='choice')next=await api('choose',next.state.pending.id,0);
    renderState((await api('complete_round',next.state.pending.id)).state);
  }
  assert(state.recent_rounds.length===10&&document.querySelectorAll('#recent-rounds .recent-round').length===10&&state.recent_rounds[0].sequence===4,'recent history keeps exactly the latest ten rounds');
  const recentRow=document.getElementById('recent-rounds');assert(recentRow.scrollWidth<=recentRow.clientWidth+1,'ten recent cards fit without horizontal scrolling');const realRecent=state.recent_rounds,leaf=realRecent.find(r=>!r.wheel.bonus);state.recent_rounds=[{...leaf,skipped:true,net:'0'}];renderRecent();const leafSkipped=document.querySelector('.leaf-skip');assert(leafSkipped&&leafSkipped.textContent===t('skipped')&&getComputedStyle(leafSkipped).fontWeight==='700'&&getComputedStyle(leafSkipped).color==='rgb(114, 231, 163)','skipped Leaf has a bold green footer');state.recent_rounds=[2,5,10,25].map((boost,i)=>({...realRecent[0],sequence:i,wheel:{...realRecent[0].wheel,bonus:'Fireball',boost}}));renderRecent();assert([...document.querySelectorAll('.recent-boost')].map(b=>b.className.split(' ').at(-1)).join(',')==='boost-gold,boost-purple,boost-blue,boost-green','boost labels use the four requested color tiers');state.recent_rounds=realRecent;renderRecent();
  window.__bonusFitRecords=[];for(let sequence=2;sequence<=6;sequence++)window.__bonusFitRecords.push((await api('get_round',state.save_name,sequence)).record);
  assert([...document.querySelectorAll('#recent-rounds .recent-round')].every(card=>Math.abs(card.getBoundingClientRect().height-140)<1),'every recent card has the same fixed height');
  assert([...fixedFrames.values()].every(heights=>Math.max(...heights)-Math.min(...heights)<1),'Bonus frames keep one height throughout choice, animation and settlement');
  assert(resultFrames.length>0&&Math.max(...resultFrames)-Math.min(...resultFrames)<1,'right result panel keeps one height throughout all phases');
  const resources=performance.getEntriesByType('resource').map(r=>r.name);
  assert(resources.every(url=>url.startsWith(location.origin+'/')),'all UI resources local');
  assert(errors.length===0,'no JavaScript errors or unhandled rejections');
  window.__desktopCheck={ok:true,checks,errors};
 }catch(e){window.__desktopCheck={ok:false,checks,errors,error:String(e)};}
})();
"""


def main():
    import webview
    result={}
    with tempfile.TemporaryDirectory(prefix='lightningstorm-desktop-') as directory:
        api=GameAPI(directory,model=Fixtures(),seed=42)
        window=webview.create_window('Lightning Storm · UI Smoke',str(UI/'index.html'),js_api=api,
                                    width=1440,height=960,min_size=(1050,740),background_color='#0b1017')
        native_set_title=window.set_title
        window.set_title=lambda title:native_set_title('UI CHECK · '+title)
        api._window=window
        window.events.closed += api._close
        def check():
            try:
                for _ in range(200):
                    if window.evaluate_js("typeof state !== 'undefined' && state !== null"):
                        break
                    time.sleep(.1)
                window.evaluate_js(CHECKS)
                for _ in range(1800):
                    receipt=window.evaluate_js('window.__desktopCheck || null')
                    if receipt:
                        result.update(receipt)
                        break
                    time.sleep(.1)
                else:
                    result.update(ok=False,error='Desktop check timeout')
                if result.get('ok'):
                    title_ok=window.title=='UI CHECK · '+WINDOW_TITLES['en']
                    result['checks'].append('native window title follows the selected language' if title_ok else 'native title mismatch')
                    result['ok']=bool(title_ok)
                    window.resize(1050,740)
                    time.sleep(.3)
                    for locale in ('zh-Hans','zh-Hant','en','es'):
                        fits=window.evaluate_js("language="+json.dumps(locale)+";applyLanguage();document.documentElement.scrollWidth <= innerWidth && document.getElementById('recent-rounds').scrollWidth<=document.getElementById('recent-rounds').clientWidth+1")
                        result['checks'].append('1050 x 740 has no horizontal overflow: '+locale if fits else 'horizontal overflow: '+locale)
                        result['ok']=bool(fits) and result['ok']
                        for record_index in range(5):
                            fit=window.evaluate_js("renderBonus(window.__bonusFitRecords["+str(record_index)+"]);(()=>{const s=document.getElementById('stage'),r=s.getBoundingClientRect(),b=s.querySelector('.bonus-body');return r.top>=10&&r.bottom<=innerHeight-10&&b.scrollHeight<=b.clientHeight+1&&b.scrollWidth<=b.clientWidth+1;})()")
                            result['checks'].append('minimum window Bonus fits without scrolling: '+locale+' #'+str(record_index+1) if fit else 'Bonus overflow: '+locale+' #'+str(record_index+1))
                            result['ok']=bool(fit) and result['ok']
            except Exception as exc:
                result.update(ok=False,error=str(exc))
            finally:
                api._close()
                window.destroy()
        webview.start(check,gui='edgechromium',private_mode=True)
    if not result:
        result.update(ok=False,error='Validation window closed before checks completed')
    result['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    result['renderer']='Windows EdgeChromium / pywebview 6.2.1'
    (Path(__file__).resolve().parents[1]/'docs/DESKTOP_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    if not result.get('ok'):
        raise SystemExit(1)


if __name__=='__main__':
    main()
