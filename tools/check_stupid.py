"""Native menu and unpaced partial-batch checks using disposable fixtures."""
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
const until=async predicate=>{for(let i=0;i<200;i++){if(predicate())return;await delay(50);}throw Error('UI timeout');};
try{
renderState((await api('enable_degenerate')).state);renderState((await api('enable_ape')).state);
$('full-cover').click();
for(const locale of ['zh-Hans','zh-Hant','en','es']){
 language=locale;applyLanguage();$('auto-more').click();const dialog=$('auto-dialog'),box=dialog.getBoundingClientRect();
 assert(dialog.open&&box.top>=0&&box.bottom<=innerHeight&&dialog.scrollHeight<=dialog.clientHeight+1,'seven batch sizes fit without scrolling in '+locale+' '+JSON.stringify({top:box.top,bottom:box.bottom,height:innerHeight,scroll:dialog.scrollHeight,client:dialog.clientHeight}));
 const buttons=[...$('extreme-round-options').querySelectorAll('button')];assert(buttons.length===7,'all seven batch sizes shown in '+locale);
 for(const count of [100000,1000000]){const button=buttons.find(b=>b.dataset.extremeRounds===String(count));assert(button.classList.contains('extreme-stupid')&&button.textContent===t('extremeStupidCount',{count:money(count)}),'special count has localized Stupid label and no duration: '+locale+' '+count);}
 $('close-auto').click();
}
for(const count of [100000,1000000]){
 const before=state.completed_rounds;$('auto-more').click();document.querySelector('[data-extreme-rounds="'+count+'"]').click();
 await until(()=>$('extreme-progress-dialog').open&&!$('view-extreme-results').disabled);
 assert(busy&&!$('extreme-summary-dialog').open,'result waits for a manual click: '+count);
 assert($('extreme-progress-text').textContent==='17 / '+count,'actual partial progress and requested count are shown: '+count);
 $('view-extreme-results').click();await until(()=>!busy&&$('extreme-summary-dialog').open);
 assert(state.completed_rounds===before+17,'completed fixture rounds are included in the session: '+count);
 assert($('extreme-completed').textContent.includes(String(count))&&$('extreme-completed').textContent.includes('#'+(before+1)),'summary retains the requested size and actual round range: '+count);
 assert($('extreme-summary').querySelectorAll('.batch-top-result').length>0,'existing Top5 results remain available: '+count);
 $('close-extreme-summary').click();
}
window.__stupidCheck={ok:true,checks};
}catch(error){window.__stupidCheck={ok:false,checks,error:String(error)};}
})();void 0'''


def main():
    result={}
    with tempfile.TemporaryDirectory(prefix='storm-stupid-check-') as directory:
        model=Fixtures()
        original=model.draw
        def draw():
            if model.count in (17,35):
                model.count+=1
                raise ValueError('Deliberate fixture stop')
            return original()
        model.draw=draw
        api=GameAPI(directory,model=model,seed=42)
        window=webview.create_window('Unpaced batch menu check',str(UI/'index.html'),js_api=api,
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
                    receipt=window.evaluate_js('window.__stupidCheck||null')
                    if receipt:
                        result.update(receipt);break
                    time.sleep(.1)
            except Exception as error:result.update(ok=False,error=str(error))
            finally:api._close();window.destroy()
        with patch('lightning_storm.app.sleep',side_effect=AssertionError('Unpaced batches must never sleep')):
            webview.start(check,gui='edgechromium',private_mode=True)
    result.setdefault('ok',False)
    result['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    result['suite']='Four-locale seven-size menu, unpaced 100K/1M partial fixture batches, manual results and existing Top5 summary; EdgeChromium 1050 x 740. Full 1M persisted gameplay not run.'
    (Path(__file__).resolve().parents[1]/'docs/STUPID_CHECK.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__=='__main__':main()
