"""Native Drunk section, ETA and safe stop checks using disposable fixtures."""
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import webview

from lightning_storm.app import GameAPI, UI
from tools.check_desktop import Fixtures


CHECK = r'''(async()=>{
const checks=[],assert=(v,name)=>{if(!v)throw Error(name);checks.push(name);};
const until=async predicate=>{for(let i=0;i<400;i++){if(predicate())return;await delay(50);}throw Error('UI timeout');};
try{
renderState((await api('enable_degenerate')).state);renderState((await api('enable_ape')).state);$('full-cover').click();
for(const locale of ['zh-Hans','zh-Hant','en','es']){
 language=locale;applyLanguage();$('auto-more').click();const dialog=$('auto-dialog'),box=dialog.getBoundingClientRect();
 assert(dialog.open&&box.top>=0&&box.bottom<=innerHeight&&dialog.scrollHeight<=dialog.clientHeight+1,'three auto-spin sections fit without scrolling in '+locale);
 assert($('extreme-round-options').children.length===5&&$('drunk-round-options').children.length===2,'five paced and two Drunk sizes are in separate sections: '+locale);
 assert($('extreme-options').compareDocumentPosition($('drunk-options'))&Node.DOCUMENT_POSITION_FOLLOWING,'Drunk section follows XXXTreme: '+locale);
 assert($('drunk-options').querySelector('h3').textContent===t('drunkExtremeAuto'),'Drunk section title is localized: '+locale);
 for(const count of [100000,1000000]){const button=$('drunk-round-options').querySelector('[data-extreme-rounds="'+count+'"]');assert(button.textContent===t('roundsCount',{count:money(count)})&&!/愚蠢|Stupid|Estúpido/.test(button.textContent),'large option shows only the round count: '+locale+' '+count);}
 $('close-auto').click();
}
language='en';applyLanguage();
for(const count of [100000,1000000]){
 const before=state.completed_rounds;$('auto-more').click();document.querySelector('[data-extreme-rounds="'+count+'"]').click();
 await until(()=>$('extreme-progress-dialog').open&&!$('stop-extreme').disabled);
 assert(busy&&$('view-extreme-results').disabled&&!$('stop-extreme').hidden,'Drunk batch exposes an enabled stop button while View results stays disabled: '+count);
 assert($('extreme-progress-heading').textContent===t('drunkExtremeAuto'),'progress window uses Drunk title: '+count);
 if(count===100000){assert($('extreme-eta').textContent===t('estimatingRemaining'),'ETA is not guessed before five seconds');await until(()=>$('extreme-eta').textContent.startsWith('Estimated time remaining:'));assert(/\d+:\d{2}:\d{2}/.test($('extreme-eta').textContent),'ETA appears after five seconds with a time estimate');}
 $('stop-extreme').click();await until(()=>!busy&&$('extreme-summary-dialog').open);
 const completed=state.completed_rounds-before;assert(completed>0&&completed<count&&!state.pending,'stopping settles only the completed prefix without a pending round: '+count);
 assert($('extreme-completed').textContent.includes(t('batchStopped'))&&$('extreme-completed').textContent.includes('#'+(before+1)),'summary marks user stop and preserves the actual round range: '+count);
 assert($('extreme-summary-heading').textContent===t('drunkExtremeAuto')&&$('extreme-summary').querySelectorAll('.batch-top-result').length>0,'stop directly opens the existing Top5 summary under the Drunk title: '+count);
 assert(!$('extreme-progress-dialog').open&&$('stop-extreme').onclick===null,'stop controls are cleaned up after the batch: '+count);
 $('close-extreme-summary').click();
}
window.__drunkCheck={ok:true,checks};
}catch(error){window.__drunkCheck={ok:false,checks,error:String(error)};}
})();void 0'''


def main():
    result={}
    with tempfile.TemporaryDirectory(prefix='storm-drunk-check-') as directory:
        model=Fixtures()
        api=GameAPI(directory,model=model,seed=42)
        window=webview.create_window('Drunk batch stop and ETA check',str(UI/'index.html'),js_api=api,
                                     width=1050,height=740,hidden=True)
        def check():
            try:
                window.show()
                for _ in range(150):
                    if window.evaluate_js("typeof state!=='undefined'&&!!state?.active&&!busy"):break
                    time.sleep(.1)
                else:raise RuntimeError('Initialization timed out')
                window.hide();window.evaluate_js(CHECK)
                for _ in range(300):
                    receipt=window.evaluate_js('window.__drunkCheck||null')
                    if receipt:
                        result.update(receipt);break
                    time.sleep(.1)
            except Exception as error:result.update(ok=False,error=str(error))
            finally:api._close();window.destroy()
        with patch('lightning_storm.app.sleep',side_effect=AssertionError('Unpaced batches must never sleep')):
            webview.start(check,gui='edgechromium',private_mode=True)
    result.setdefault('ok',False)
    result['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    result['suite']='Four-locale separate Drunk section, plain 100K/1M choices, five-second ETA, actual mid-batch stop and automatic Top5 results; EdgeChromium 1050 x 740. Full 1M persisted gameplay not run.'
    (Path(__file__).resolve().parents[1]/'docs/DRUNK_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__=='__main__':main()
