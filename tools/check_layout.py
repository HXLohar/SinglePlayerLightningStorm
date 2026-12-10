"""Fast native layout checks using disposable sessions, without long animations."""
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
import webview
from lightning_storm.app import GameAPI, UI
from tools.check_desktop import Fixtures

CHECK=r'''(async()=>{const checks=[],assert=(value,name)=>{if(!value)throw Error(name);checks.push(name);};try{
await new Promise(requestAnimationFrame);assert(state.active&&chipValue===10,'startup save and default chip 10');assert(state.base_bets.join(',')==='10,50,250,1000'&&uiArtwork.every(i=>i.naturalWidth>0),'four generated chips and dice load');
const records=[];for(let n=1;n<=13;n++){let r=await api('start_round','quick-'+n,bets(),n===6);r=await api('reveal_wheel',r.state.pending.id);if(r.state.pending.phase==='choice')r=await api('choose',r.state.pending.id,0);r=await api('complete_round',r.state.pending.id);records.push(r.state.last_round);renderState(r.state);}
const allRecent=state.recent_rounds;assert(document.querySelectorAll('.recent-entry').length===10,'ten recent entries');const leaf=document.querySelector('.recent-round.was-skipped[data-bonus="Leaf"]');assert(leaf.querySelector('.recent-multiplier').textContent===''&&leaf.parentElement.querySelector('.leaf-skip').textContent===t('skipped'),'skipped Leaf has no multiplier and a bottom status');assert(getComputedStyle(leaf.parentElement.querySelector('.leaf-skip')).color==='rgb(114, 231, 163)'&&getComputedStyle(leaf.parentElement.querySelector('.leaf-skip')).fontWeight==='700','skipped Leaf status is bold green');
state.recent_rounds=[2,5,10,25].map((boost,i)=>({...allRecent[0],sequence:i,wheel:{...allRecent[0].wheel,bonus:'Fireball',boost}}));renderRecent();assert([...document.querySelectorAll('.recent-boost')].map(b=>b.className.split(' ').at(-1)).join(',')==='boost-gold,boost-purple,boost-blue,boost-green','boost tags use all four requested colors');state.recent_rounds=allRecent;renderRecent();
renderBonus(records[0]);const last=records[0].payload.result.details.events.filter(e=>e.step==='battery').at(-1);assert(document.querySelector('.battery-wheel').style.transform===`rotate(${-batterySector(last)*45}deg)`,'automatic final Battery keeps the last real wheel position');
const automatic=JSON.parse(JSON.stringify(records[0]));delete automatic.sequence;automatic.payload.result.details.events=automatic.payload.result.details.events.filter(e=>e.step==='automatic_last_battery');renderBonus(automatic);const receipt={};await animateBattery(automatic,document.getElementById('stage'),receipt);assert(receipt.sectors.length===0&&receipt.automatic.join(',')==='9','last Battery settles without any wheel spin');
renderBonus(records[4]);assert([...document.querySelectorAll('[data-storm-cell]')].map(c=>c.textContent).join(',')==='400×,30×,50×,200×,15×,20×,100×,10×','Storm fixed eight-cell board');
for(const locale of languages){language=locale;applyLanguage();await new Promise(requestAnimationFrame);closeBonus();for(const record of records.slice(0,5)){renderBonus(record);await new Promise(requestAnimationFrame);const stage=document.getElementById('stage'),box=stage.getBoundingClientRect(),body=stage.querySelector('.bonus-body');assert(box.top>=document.querySelector('header').getBoundingClientRect().bottom&&box.bottom<=innerHeight-10&&body.scrollHeight<=body.clientHeight+1&&body.scrollWidth<=body.clientWidth+1,'minimum viewport fits '+locale+' '+stage.dataset.bonus);if(stage.dataset.bonus==='Fireball'){const c=stage.querySelector('canvas');assert(c.getBoundingClientRect().height>body.clientHeight*.75&&c.dataset.finalPocket==='1','large Fireball board and final orange circle: '+locale);}}closeBonus();const row=document.getElementById('recent-rounds');assert(row.scrollWidth<=row.clientWidth+1&&document.documentElement.scrollWidth<=innerWidth,'ten history cards fit without horizontal overflow: '+locale);}
closeBonus();document.getElementById('play-view').hidden=true;document.getElementById('history-view').hidden=false;const pts=values=>values.map((balance,sequence)=>({balance:String(balance),sequence})),actual=pts([10000,13000,14000]),alt={series:{best:pts([10000,13000,14000]),mean:pts([10000,-5000,-5898.56]),worst:pts([10000,-5100,-6000])},missing_option_rounds:[]};Object.assign(visibleTimelines,{best:true,mean:true,worst:true});renderChart(actual,alt);const svg=document.querySelector('#balance-chart svg');assert(Number(svg.dataset.yMin)<-6000&&svg.querySelector('[data-zero-line]').getAttribute('stroke')==='#fff','negative balances and white zero line');
for(const x of [90,487.5,885]){const p=new DOMPoint(x,100).matrixTransform(svg.getScreenCTM());svg.dispatchEvent(new PointerEvent('pointermove',{clientX:p.x,clientY:p.y}));assert(Math.abs(Number(document.getElementById('chart-cursor').getAttribute('x1'))-x)<.01,'correct pointer position at '+x);const labels=[...document.querySelectorAll('[data-chart-label]')];assert(labels[0].dataset.centerY===labels[0].dataset.anchorY&&labels.every((p,i)=>labels.slice(i+1).every(q=>Math.abs(Number(p.dataset.centerY)-Number(q.dataset.centerY))>=35.9)),'non-overlapping labels preserve actual anchor at '+x);}
showPlay();scrollTo(0,300);assert(Math.abs(document.querySelector('header').getBoundingClientRect().top)<1,'header remains frozen while scrolling');window.__quick={ok:true,checks};}catch(error){window.__quick={ok:false,checks,error:String(error)};}})()'''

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
                for _ in range(200):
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
