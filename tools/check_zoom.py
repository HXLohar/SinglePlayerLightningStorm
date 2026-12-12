"""Focused WebView2 checks with disposable saves; no player data is touched."""
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import webview

from lightning_storm.app import GameAPI, UI
from lightning_storm.bonuses import fireball
from tools.check_desktop import Fixtures


CHECK = r'''(async()=>{
const checks=[],assert=(value,name)=>{if(!value)throw Error(name);checks.push(name);};
const errors=[];window.addEventListener('error',e=>errors.push(e.message));window.addEventListener('unhandledrejection',e=>errors.push(String(e.reason)));
const settle=async(id,bet)=>{await api('start_round',id,bet,false);await api('reveal_wheel',id);renderState((await api('complete_round',id)).state);};
const cover={base_bet:10,numbers:Array(20).fill('1'),storm_chaser:'0',x_chaser:'0'};
try{
assert(language==='en'&&state.language==='en'&&document.documentElement.lang==='en','first launch uses English before any preference is saved');
assert(!state.base_bets.includes(10000),'10K chip is hidden below 100K in normal mode');
await settle('high',cover);assert(state.balance==='109800'&&!state.ape_mode&&state.base_bets.includes(10000),'normal balance above 100K unlocks the rainbow chip');
$('chip-picker').click();document.querySelector('[data-chip="10000"]').click();assert(chipValue===10000&&!$('chip-dialog').open,'newly available 10K chip can be selected');
const loss={...cover,numbers:['1000',...Array(19).fill('0')]};
renderState((await api('start_round','reserved',loss,false)).state);assert(state.balance==='99800'&&!state.base_bets.includes(10000)&&chipValue===10&&!document.querySelector('[data-chip="10000"]'),'reserved wager below 100K removes the chip and resets selection immediately');
await api('reveal_wheel','reserved');renderState((await api('complete_round','reserved')).state);
await settle('high-again',cover);assert(state.base_bets.includes(10000),'settlement above 100K restores the chip');
const funded=state;renderState({...state,balance:'100000'});chipBets.fill(0n);chipBets[0]=50010n;updateWager();assert(!$('double-bets').disabled,'capped double uses the resulting 100K cost instead of raw doubled cost');$('double-bets').click();assert(chipBets[0]===100000n&&$('bet-amount-0').textContent==='100,000','double clamps 50010 to 100K and updates the stake label');
renderState({...funded,ape_mode:true,balance:'-100'});chipBets[0]=100000n;chipBets[1]=70n;chipBets[20]=25010n;chipBets[21]=15010n;updateWager();$('double-bets').click();assert(chipBets[0]===100000n&&chipBets[1]===140n&&chipBets[20]===50000n&&chipBets[21]===30000n,'Ape double clamps number and both Chaser caps while doubling other spots');renderState(funded);chipBets.fill(0n);updateWager();
showHistory();await openHistory('current');const original=historyData;
const series=Array.from({length:101},(_,sequence)=>({sequence,balance:String(sequence===5?900000:10000+sequence*100),total_bet:sequence?'200':'0',skipped:false}));
const alternate={missing_option_rounds:[],series:Object.fromEntries(['best','mean','worst'].map((key,k)=>[key,series.map(p=>({...p,balance:String(Number(p.balance)+(p.sequence<10?0:(k===0?2000:k===1?500:-3000)))}))]))};
historyData={...original,summary:{...original.summary,balance_series:series,counterfactual:alternate}};renderHistory();
const svg=()=>$('balance-chart').querySelector('svg'),poly=key=>svg().querySelector('[data-timeline="'+key+'"]'),count=key=>poly(key).getAttribute('points').trim().split(/\s+/).length;
const pointer=(type,x,y=150,id=1)=>{const p=new DOMPoint(x,y).matrixTransform(svg().getScreenCTM());svg().dispatchEvent(new PointerEvent(type,{clientX:p.x,clientY:p.y,pointerId:id,pointerType:'mouse',isPrimary:true,button:0,bubbles:true}));};
const drag=(from,to,y=150)=>{pointer('pointerdown',from,100);pointer('pointermove',to,y);assert(svg().querySelector('#chart-selection').getAttribute('visibility')==='visible','drag shows the selected horizontal interval');pointer('pointerup',to,y);};
assert(count('actual')===101&&$('chart-reset').hidden,'full chart initially contains every point with reset hidden');const fullTop=BigInt(svg().dataset.yMax),top=svg().getBoundingClientRect().top;
drag(249,567,390);assert(chartZoom.start===20&&chartZoom.end===60&&count('actual')===41,'horizontal drag ignores the vertical distance and selects rounds 20 through 60');
assert(!$('chart-reset').hidden&&BigInt(svg().dataset.yMax)<fullTop,'zoom displays Reset and rescales using only selected balances');
assert(Math.abs(svg().getBoundingClientRect().top-top)<1,'showing Reset does not shift the chart');
assert(poly('mean').dataset.startSequence==='20'&&count('mean')===41,'alternate curve that diverged before the window retains its visible segment');
for(const [x,round] of [[90,20],[487.5,40],[885,60]]){pointer('pointermove',x);assert($('chart-round-label').textContent==='#'+round,'zoomed cursor maps correctly to round '+round);}
const rtp=document.querySelector('[data-timeline-toggle="rtp"]');rtp.checked=true;rtp.dispatchEvent(new Event('change'));pointer('pointermove',90);assert(chartZoom.start===20&&$('chart-labels').querySelector('[data-chart-label="rtp"]').textContent.includes('9,804.80'),'fixed RTP keeps accumulated costs before zoom and line toggles keep the interval');
for(const locale of ['zh-Hans','zh-Hant','en','es']){language=locale;applyLanguage();assert(chartZoom.start===20&&$('chart-reset').textContent===t('resetZoom'),'zoom and Reset translation survive locale '+locale);const box=$('chart-reset').getBoundingClientRect(),panel=document.querySelector('.chart-panel').getBoundingClientRect();assert(box.right<=panel.right&&box.left>panel.left+panel.width/2,'Reset fits on the right in '+locale);}
drag(686.25,288.75,25);assert(chartZoom.start===30&&chartZoom.end===50&&count('actual')===21,'reverse drag supports nested zoom using original round indices');
const saved=JSON.stringify(chartZoom);pointer('pointerdown',300);pointer('pointerup',304);assert(JSON.stringify(chartZoom)===saved,'short pointer jitter does not change zoom');
pointer('pointerdown',300);pointer('pointermove',600);pointer('pointercancel',600);assert(JSON.stringify(chartZoom)===saved&&svg().querySelector('#chart-selection').getAttribute('visibility')==='hidden','cancelled pointer selection leaves the interval intact');
pointer('pointerdown',300);window.dispatchEvent(new Event('blur'));pointer('pointerup',600);assert(JSON.stringify(chartZoom)===saved,'window blur cancels the active drag');
$('chart-reset').click();assert(chartZoom===null&&count('actual')===101&&$('chart-reset').hidden,'Reset restores the full timeline');
drag(90,129.75);assert(chartZoom.start===0&&chartZoom.end===5&&!poly('mean'),'zoom before the first divergence omits the alternate line');
historyData={...historyData,name:'different-save.sqlite'};renderHistory();assert(chartZoom===null&&$('chart-reset').hidden,'switching archives resets the selected interval');
drag(249,567);await newGame();assert(chartZoom===null&&chartSave===null&&$('chart-reset').hidden&&chipValue===10&&chipBets.every(value=>value===0n),'new game clears zoom, chip selection and every bet');
assert(errors.length===0,'no JavaScript errors during the native workflow');window.__zoomCheck={ok:true,checks};
}catch(error){window.__zoomCheck={ok:false,checks,error:String(error),errors};}
})();void 0'''


def main():
    result={}
    with tempfile.TemporaryDirectory(prefix='storm-zoom-check-') as directory:
        model=Fixtures()
        model.bonuses=[fireball([10000]*149,[0]),None]
        api=GameAPI(directory,model=model,seed=42)
        window=webview.create_window('Chart zoom and betting check',str(UI/'index.html'),
                                     js_api=api,width=1050,height=740,hidden=True)

        def check():
            try:
                window.show()
                for _ in range(150):
                    if window.evaluate_js("typeof state!=='undefined'&&!!state?.active&&!busy"):
                        break
                    time.sleep(.1)
                else:
                    raise RuntimeError('UI initialization timed out')
                window.hide()
                window.evaluate_js(CHECK)
                for _ in range(300):
                    receipt=window.evaluate_js('window.__zoomCheck||null')
                    if receipt:
                        result.update(receipt)
                        break
                    time.sleep(.1)
            except Exception as error:
                result.update(ok=False,error=str(error))
            finally:
                api._close()
                window.destroy()

        webview.start(check,gui='edgechromium',private_mode=True)
    result.setdefault('ok',False)
    result['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    result['suite']='Horizontal and nested chart zoom, reset, pointer mapping/cancellation, fixed RTP accumulation, four locales, normal 100K chip eligibility, capped doubling and new-game reset; EdgeChromium 1050 x 740'
    (Path(__file__).resolve().parents[1]/'docs/ZOOM_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__=='__main__':
    main()
