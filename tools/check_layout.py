"""Fast native layout checks using disposable sessions, including a short interactive round."""
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
import webview
from lightning_storm.app import GameAPI, UI
from tools.check_desktop import Fixtures

CHECK=r'''(async()=>{
const checks=[],assert=(value,name)=>{if(!value)throw Error(name);checks.push(name);},until=async fn=>{for(let i=0;i<1200;i++){if(fn())return;await delay(20);}throw Error('UI timeout');};
try{
await new Promise(requestAnimationFrame);
assert(state.active&&chipValue===10&&chipBets.every(v=>v===0n)&&$('spin').disabled,'startup has an active save and empty bets');
assert(state.base_bets.join(',')==='10,50,250,1000'&&uiArtwork.every(i=>i.naturalWidth>0),'four chips and dice load');
const button=$('chip-picker').getBoundingClientRect(),image=$('chip-image').getBoundingClientRect();
assert(Math.abs(button.left+button.width/2-image.left-image.width/2)<1&&Math.abs(button.top+button.height/2-image.top-image.height/2)<1&&image.right<=button.right+1,'chip image is centered inside its button');
$('full-cover').click();const first=spinRound(false);await until(()=>state.pending?.phase==='wheel');assert(document.querySelector('#result .game-logo')?.naturalWidth>0,'right-side spinning result uses the generated logo');await until(()=>$('stage').dataset.phase==='intro');
assert(busy&&$('spin').disabled&&$('stage').querySelector('.bonus-intro img')&&!$('stage').querySelector('.battery-rack'),'intro shows only the bonus image and locks the next round');
await first;assert(lastBonusIntro.pause_ms>=490&&lastBonusIntro.intro_ms>=740,'wheel waits 500ms then shows a 750ms intro');
assert(lastFeaturePresentation.automatic.join(',')==='9'&&lastFeaturePresentation.sectors.length===9,'last Battery settles without a tenth spin');
const records=[state.last_round];closeBonus();
for(let n=2;n<=11;n++){let r=await api('start_round','quick-'+n,bets(),false);r=await api('reveal_wheel',r.state.pending.id);if(r.state.pending.phase==='choice'&&n===4){renderState(r.state);const random=Math.random;Math.random=()=>10.1/108;document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyR',bubbles:true,cancelable:true}));Math.random=random;await until(()=>!busy&&state.last_round?.sequence===4);r={state};assert(state.last_round.payload.result.details.choice_method==='random','R records an actual random choice');}else{if(r.state.pending.phase==='choice')r=await api('choose',r.state.pending.id,0);r=await api('complete_round',r.state.pending.id);}records.push(r.state.last_round);renderState(r.state);}
chipBets.fill(0n);updateWager();const before=state.balance;document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyS',bubbles:true,cancelable:true}));await until(()=>!busy&&state.last_round?.sequence===12);records.push(state.last_round);
assert(state.last_round.skipped&&state.balance===before,'S skips with empty bets without changing balance');
assert(document.querySelector('.brand .game-logo').naturalWidth>0&&$('spin').querySelector('.hotkeys')&&$('skip').querySelector('.hotkey').textContent==='S','logo and corner shortcut badges load');const earned=(await api('get_achievements')).achievements;assert(earned.length===31&&earned.find(r=>r.id==='coincidence').unlocked_at&&!earned.find(r=>r.id==='eagle').unlocked_at,'random Hot Spot unlocks coincidence rather than manual eagle');await showHistory();assert(document.querySelectorAll('.outcome-stat').length===6&&document.querySelectorAll('#return-distribution>div').length===8,'statistics render six outcome cards and eight return bins');assert(historyData.summary.return_distribution.reduce((sum,b)=>sum+b.count,0)===11,'return bins exclude skipped rounds');showPlay();const allRecent=state.recent_rounds,row=$('recent-rounds');assert(row.children.length===10,'ten recent cards');
const leaf=row.querySelector('.recent-round.was-skipped[data-bonus="Leaf"]'),leafStatus=leaf.querySelector('b.leaf-skip');
assert(leaf.querySelector('.recent-multiplier').textContent===''&&leafStatus.textContent===t('skipped')&&leafStatus.getBoundingClientRect().bottom<=leaf.querySelector('.recent-picture').getBoundingClientRect().top,'Leaf skip status is above the image with no multiplier');
assert(getComputedStyle(leafStatus).color==='rgb(114, 231, 163)'&&getComputedStyle(leafStatus).fontWeight==='700','Leaf skip status remains bold green');
assert(!row.querySelector('.recent-mean span')&&row.querySelector('.recent-mean em'),'history mean has no label line');
for(const count of [2,3,10]){state.recent_rounds=allRecent.slice(-count);renderRecent();const r=$('recent-rounds'),card=r.firstElementChild.getBoundingClientRect();assert(Math.abs(card.width-(r.clientWidth-36)/10)<1,'history uses ten fixed slots with '+count+' cards');}state.recent_rounds=allRecent;renderRecent();
renderBonus(records[0]);const lastSpin=records[0].payload.result.details.events.filter(e=>e.step==='battery').at(-1);assert(document.querySelector('.battery-wheel').style.transform===`rotate(${-batterySector(lastSpin)*45}deg)`,'automatic final Battery preserves the last wheel position');
const cells=[...document.querySelectorAll('#stage .battery')].map(node=>node.getBoundingClientRect());assert(!document.querySelector('#stage .battery small')&&cells[0].width>60&&Math.abs(cells[0].top-cells[4].top)<1&&cells[5].top>cells[0].bottom,'batteries have no indices and occupy two wider rows');
const monster=JSON.parse(JSON.stringify(records[1]));delete monster.sequence;renderBonus(monster);const monsterReceipt={};await animateMonster(monster,$('stage'),monsterReceipt);const windows=[...document.querySelectorAll('#stage .reel')].map(node=>{const symbols=[...node.querySelectorAll('.reel-symbol')],index=symbols.findIndex(s=>s.classList.contains('landed'));return symbols.slice(index-1,index+2).map(s=>s.textContent).join('|');});renderBonus(records[1]);assert([...document.querySelectorAll('#stage .reel')].every((node,i)=>[...node.querySelectorAll('.reel-symbol')].map(s=>s.textContent).join('|')===windows[i]),'settled Monster buffers match the animated reel strip');
renderBonus(records[2]);const canvas=$('stage').querySelector('canvas'),metadata=records[2].payload.result.details.metadata;drawFireball(canvas,metadata,[],metadata.pockets,1);drawFireball(canvas,metadata,[],metadata.pockets,2);assert([...canvas.getContext('2d').getImageData(121,35,1,1).data].join(',')==='24,48,64,255','Fireball passing results leave no colored trail');renderBonus(records[2]);assert(canvas!==$('stage').querySelector('canvas')&&$('stage').querySelector('canvas').dataset.finalPocket==='1','Fireball final circle remains on the real landing');
const storm=records[4].payload.result;renderChoice({id:'render-only',wheel:storm.wheel,board:storm.details.metadata,choice_count:3});await new Promise(requestAnimationFrame);assert([...document.querySelectorAll('#stage [data-storm-cell]')].map(c=>c.textContent).join(',')==='400×,30×,50×,200×,15×,20×,100×,10×','Storm board is visible before choosing');assert(document.querySelector('#stage .storm-billboard').getBoundingClientRect().bottom<=document.querySelector('#stage .storm-offers').getBoundingClientRect().top&&document.querySelectorAll('#stage [data-choice]').length===3,'Storm choices appear below its board');const randomBox=document.querySelector('#stage .random-choice').getBoundingClientRect(),randomKey=document.querySelector('#stage .random-choice .hotkey').getBoundingClientRect();assert(randomKey.top>=randomBox.top&&randomKey.right<=randomBox.right,'R badge is inside the button corner');assert(document.querySelector('#stage .random-choice').textContent.trim()==='R'&&document.querySelector('#stage .random-choice').getAttribute('aria-label')===t('randomPick'),'random choice is an accessible icon-only button');
await showBonusIntro({bonus:'StormBonus',boost:15});assert($('stage').querySelector('.bonus-boost.boost-purple'),'intro boost uses history badge colors');
for(const locale of languages){language=locale;applyLanguage();renderAchievements((await api('get_achievements')).achievements);assert(document.querySelectorAll('#achievement-list .achievement').length===31&&document.querySelector('.achievement-title b').textContent===earned[0]['name_'+locale.replace('-','_')],'four-language achievement catalog: '+locale);await new Promise(requestAnimationFrame);for(const record of records.slice(0,5)){renderBonus(record);await new Promise(requestAnimationFrame);const stage=$('stage'),box=stage.getBoundingClientRect(),body=stage.querySelector('.bonus-body');assert(box.top>=document.querySelector('header').getBoundingClientRect().bottom&&box.bottom<=innerHeight-10&&body.scrollHeight<=body.clientHeight+1&&body.scrollWidth<=body.clientWidth+1,'minimum viewport fits '+locale+' '+stage.dataset.bonus);assert(getComputedStyle(stage.querySelector('.settlement-text')).textAlign==='center','settlement text is centered: '+locale+' '+stage.dataset.bonus);if(stage.dataset.bonus==='Fireball')assert(stage.querySelector('canvas').getBoundingClientRect().height>body.clientHeight*.75,'large Fireball board: '+locale);}closeBonus();assert(row.scrollWidth<=row.clientWidth+1&&document.documentElement.scrollWidth<=innerWidth,'ten history cards fit without overflow: '+locale);}
closeBonus();$('play-view').hidden=true;$('history-view').hidden=false;const pts=values=>values.map((balance,sequence)=>({balance:String(balance),sequence})),actual=pts([10000,13000,14000]),alt={series:{best:pts([10000,13000,14000]),mean:pts([10000,-5000,-5898.56]),worst:pts([10000,-5100,-6000])},missing_option_rounds:[]};Object.assign(visibleTimelines,{best:true,mean:true,worst:true});renderChart(actual,alt);const svg=document.querySelector('#balance-chart svg');assert(Number(svg.dataset.yMin)<-6000&&svg.querySelector('[data-zero-line]').getAttribute('stroke')==='#fff','negative balances and white zero line');
for(const x of [90,487.5,885]){const p=new DOMPoint(x,100).matrixTransform(svg.getScreenCTM());svg.dispatchEvent(new PointerEvent('pointermove',{clientX:p.x,clientY:p.y}));assert(Math.abs(Number($('chart-cursor').getAttribute('x1'))-x)<.01,'correct pointer position at '+x);const labels=[...document.querySelectorAll('[data-chart-label]')];assert(labels[0].dataset.centerY===labels[0].dataset.anchorY&&labels.every((p,i)=>labels.slice(i+1).every(q=>Math.abs(Number(p.dataset.centerY)-Number(q.dataset.centerY))>=35.9)),'non-overlapping labels preserve actual anchor at '+x);assert($('chart-labels').firstElementChild.classList.contains('chart-leaders')&&!$('chart-labels').querySelector('[data-chart-label] line'),'all connectors render behind label boxes');if(x===90)assert(labels.sort((a,b)=>Number(a.dataset.centerY)-Number(b.dataset.centerY)).map(n=>n.dataset.chartLabel).join(',')==='best,mean,actual,worst','equal balances use best mean actual worst order');}
renderChart(pts([10000,11000,12000,13000]),{series:{best:pts([10000,11000,12000,13000]),mean:pts([10000,11000,12500,14000]),worst:pts([10000,11000,12000,9000])},missing_option_rounds:[]});assert(!document.querySelector('[data-timeline=best]')&&document.querySelector('[data-timeline=mean]').dataset.startSequence==='1'&&document.querySelector('[data-timeline=worst]').dataset.startSequence==='2','alternate curves begin one point before their own first divergence');showPlay();scrollTo(0,300);assert(Math.abs(document.querySelector('header').getBoundingClientRect().top)<1,'header remains frozen');
$('achievements-button').click();await until(()=>$('achievements-dialog').open&&!busy);assert(document.querySelectorAll('#achievement-list .achievement').length===31,'achievement button opens the complete catalog');$('close-achievements').click();assert(!$('achievements-dialog').open,'achievement dialog closes');for(let i=0;i<6;i++)$('bankroll-button').click();assert(!$('degenerate-dialog').open,'six balance clicks do not enable mode');$('bankroll-button').click();assert($('degenerate-dialog').open&&!state.degenerate_mode,'seventh balance click asks for confirmation');const rounds=state.completed_rounds;document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyS',bubbles:true}));assert(state.completed_rounds===rounds&&!busy,'S is ignored while confirmation is open');$('cancel-degenerate').click();assert(!state.degenerate_mode,'cancelling leaves credit disabled');balanceClicks=Array(6).fill(performance.now()-6000);$('bankroll-button').click();assert(!$('degenerate-dialog').open,'balance clicks older than five seconds expire');for(let i=0;i<6;i++)$('bankroll-button').click();$('enable-degenerate').click();await until(()=>!busy&&state.degenerate_mode);assert($('bankroll-button').classList.contains('degenerate-active')&&!$('bankroll-button').querySelector('small'),'balance button shows only amount and PTS with active mode styling');
chipBets[0]=250n;chipBets[20]=50n;updateWager();await newGame();assert(chipBets.every(v=>v===0n)&&!state.degenerate_mode&&state.balance==='10000'&&$('spin').disabled,'new game clears every bet and resets credit mode');
window.__quick={ok:true,checks};
}catch(error){window.__quick={ok:false,checks,error:String(error)};}
})();
'''

def main():
    result={}
    with tempfile.TemporaryDirectory(prefix='storm-quick-layout-') as directory:
        api=GameAPI(directory,model=Fixtures(),seed=42)
        window=webview.create_window('UI CHECK · Quick layout',str(UI/'index.html'),js_api=api,width=1050,height=740)
        def check():
            try:
                for _ in range(100):
                    if window.evaluate_js("typeof state!=='undefined'&&!!state?.active&&!busy"):
                        break
                    time.sleep(.1)
                window.evaluate_js(CHECK)
                for _ in range(800):
                    receipt=window.evaluate_js('window.__quick||null')
                    if receipt:
                        result.update(receipt)
                        break
                    time.sleep(.05)
            except Exception as error:
                result.update(ok=False,error=str(error))
            finally:
                api._close()
                window.destroy()
        webview.start(check,gui='edgechromium',private_mode=True)
    result.setdefault('ok',False)
    result['suite']='Targeted final layout regression at 1050 x 740'
    result['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    result['renderer']='Windows EdgeChromium / pywebview 6.2.1'
    (Path(__file__).resolve().parents[1]/'docs/LAYOUT_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == "__main__":
    main()
