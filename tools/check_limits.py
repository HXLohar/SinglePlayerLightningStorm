"""Targeted native checks for capped betting and the Ape rainbow-chip unlock."""
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import webview

from lightning_storm.app import GameAPI, UI
from tools.check_desktop import Fixtures


CHECK = r'''(async()=>{
const checks=[],assert=(value,name)=>{if(!value)throw Error(name);checks.push(name);},until=async predicate=>{for(let i=0;i<300;i++){if(predicate())return;await delay(50);}throw Error('UI timeout');};
try{
assert(state.base_bets.join(',')==='10,50,250,1000'&&!document.querySelector('[data-chip="10000"]'),'normal mode has the original four chips');renderState((await api('enable_degenerate')).state);assert(!document.querySelector('[data-chip="10000"]'),'Degenerate mode does not unlock the Ape chip');renderState((await api('enable_ape')).state);assert(state.base_bets.join(',')==='10,50,250,1000,10000'&&document.querySelectorAll('[data-chip]').length===5,'Ape mode unlocks the fifth chip immediately');
for(const locale of ['zh-Hans','zh-Hant','en','es']){language=locale;applyLanguage();$('chip-picker').click();const box=$('chip-dialog').getBoundingClientRect(),grid=$('chip-options');await Promise.all([...grid.querySelectorAll('img')].map(img=>img.decode()));assert(box.top>=0&&box.bottom<=innerHeight&&grid.scrollWidth<=grid.clientWidth+1&&getComputedStyle(grid).gridTemplateColumns.split(' ').length===5,'five chips fit the picker in '+locale);$('close-chips').click();}
$('chip-picker').click();document.querySelector('[data-chip="10000"]').click();assert(chipValue===10000&&$('chip-image').src.endsWith('chip-10000.png')&&!$('chip-dialog').open,'rainbow 10K chip selects and closes the picker');
for(let index=0;index<22;index++){const limit=index<20?100000:index===20?50000:30000,button=document.querySelector('[data-bet="'+index+'"]');for(let count=0;count<limit/10000;count++)button.click();assert(chipBets[index]===BigInt(limit),'click betting reaches the exact limit at spot '+(index+1));button.click();assert(chipBets[index]===BigInt(limit),'further clicks cannot exceed the limit at spot '+(index+1));}
assert(wagerCost()===2369000n,'Chaser fees remain 2.7 and 7.8 times the capped original stakes');assert($('double-bets').disabled,'doubling is disabled when every position is already capped');
for(let index=0;index<22;index++){const counts=Array(22).fill('0');counts[index]=String(Number(state.bet_limits[index])/10+1);const reply=await window.pywebview.api.start_round('over-'+index,{base_bet:10,numbers:counts.slice(0,20),storm_chaser:counts[20],x_chaser:counts[21]},false);assert(!reply.ok&&reply.error.includes('Spot bet limit'),'backend rejects over-limit spot '+(index+1));}
$('clear-bets').click();$('full-cover').click();assert(chipBets.slice(0,20).every(value=>value===10000n)&&chipBets[20]===0n&&chipBets[21]===0n,'10K cover adds only to the twenty numbered spots');$('odd-bets').click();assert(chipBets.slice(0,20).every((value,i)=>value===(i%2===0?20000n:10000n)),'odd shortcut uses the selected 10K chip');$('clear-bets').click();
const debt={base_bet:10,numbers:['2000',...Array(19).fill('0')],storm_chaser:'0',x_chaser:'0'};await api('start_round','large-ape-debt',debt,false);await api('reveal_wheel','large-ape-debt');renderState((await api('complete_round','large-ape-debt')).state);assert(state.balance==='-10000','Ape accepts a 20000 PTS round that enters debt');document.querySelector('[data-bet="0"]').click();assert(!$('double-bets').disabled,'doubling remains enabled while Ape is in debt');$('double-bets').click();assert(chipBets[0]===20000n,'double button doubles a wager while balance is negative');const previous=state.completed_rounds;await extremeAutoSpin(100);assert(state.completed_rounds===previous&&!$('extreme-progress-dialog').open&&$('toast').textContent===t('extremeWagerLimit'),'XXXTreme rejects total costs above 10000');
$('clear-bets').click();document.querySelector('[data-bet="0"]').click();const batch=extremeAutoSpin(100);await until(()=>!$('view-extreme-results').disabled);assert($('extreme-progress-text').textContent==='100 / 100','10000 PTS rounds complete in XXXTreme');$('view-extreme-results').click();await batch;assert(state.completed_rounds===previous+100&&state.balance==='-1010000','10000 cap is inclusive and unlimited debt is recorded exactly');$('close-extreme-summary').click();
const old=state.save_name;await newGame();assert(state.save_name!==old&&!state.ape_mode&&!state.degenerate_mode,'new game returns to normal mode');assert(chipValue===10&&$('chip-image').src.endsWith('chip-10.png')&&!document.querySelector('[data-chip="10000"]')&&document.querySelectorAll('[data-chip]').length===4,'new game removes the rainbow chip and resets selection to 10');assert(chipBets.every(value=>value===0n),'new game clears every stake');
window.__limitCheck={ok:true,checks};
}catch(error){window.__limitCheck={ok:false,checks,error:String(error)};}
})();void 0'''


def main():
    result={}
    with tempfile.TemporaryDirectory(prefix='storm-ape-limits-check-') as directory:
        model=Fixtures()
        model.bonuses=[None]
        api=GameAPI(directory,model=model,seed=42)
        window=webview.create_window('Ape limits and rainbow chip check',str(UI/'index.html'),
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
                for _ in range(400):
                    receipt=window.evaluate_js('window.__limitCheck||null')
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
    result['suite']='Ape debt betting and doubling, 10000 XXXTreme cap, all 22 stake limits, rainbow 10K picker in four locales, new-game reset, EdgeChromium 1050 x 740'
    (Path(__file__).resolve().parents[1]/'docs/LIMITS_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__=='__main__':
    main()
