'use strict';
const $ = id => document.getElementById(id);
const names = {BatteryCharger:'Battery Charge',MonsterMash:'Monster Mash',Fireball:'Fireball',HotSpot:'Hot Spot',StormBonus:'Lightning Storm',Leaf:'差評'};
const icons = {BatteryCharger:'▰',MonsterMash:'☠',Fireball:'◉',HotSpot:'▦',StormBonus:'ϟ',Leaf:'👎'};
let state = null, busy = false, lastSequence = null;
const money = n => BigInt(n ?? 0).toLocaleString('en-US');
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const multiplier = n => Number(n).toLocaleString('en-US',{maximumFractionDigits:2})+'×';
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6500);}
async function api(method,...args){const response=await window.pywebview.api[method](...args);if(!response.ok)throw Error(response.error);return response;}
async function action(task){if(busy)return;busy=true;lockControls();try{const r=await task();if(r?.state)renderState(r.state);}catch(e){toast(e.message||String(e));}finally{busy=false;lockControls();}}
function stepper(id,value='1'){return `<div class="stepper"><button data-step="-1" data-for="${id}" aria-label="減少份數">−</button><input id="${id}" class="count" value="${value}" inputmode="numeric" aria-label="${id.startsWith('n-')?'號碼 '+id.slice(2):id==='storm'?'Storm Chaser':'X Chaser'} 份數"><button data-step="1" data-for="${id}" aria-label="增加份數">＋</button></div>`;}
function setupBets(){
  $('number-bets').innerHTML=Array.from({length:20},(_,i)=>`<div class="bet-cell selected"><div class="bet-label">${i+1}</div>${stepper('n-'+(i+1))}</div>`).join('');
  $('chaser-bets').innerHTML=`<div class="chaser storm"><span class="icon">ϟ</span><span class="name">Storm Chaser<small>每份 2.7 × base bet</small></span>${stepper('storm')}</div><div class="chaser"><span class="icon">ϟ+</span><span class="name">X Chaser<small>每份 7.8 × base bet</small></span>${stepper('x')}</div>`;
  document.addEventListener('click',e=>{const b=e.target.closest('[data-step]');if(!b||b.disabled)return;const input=$(b.dataset.for);try{input.value=String(BigInt(input.value||0)+BigInt(b.dataset.step));if(BigInt(input.value)<0)input.value='0';updateWager();}catch{input.value='0';updateWager();}});
  document.querySelectorAll('.count').forEach(input=>input.addEventListener('input',updateWager));
  $('base-bet').addEventListener('change',updateWager);
}
function bets(){const values=Array.from(document.querySelectorAll('.count'),e=>{if(!/^\d+$/.test(e.value))throw Error('份數請填寫非負整數。');return e.value;});return {base_bet:Number($('base-bet').value),numbers:values.slice(0,20),storm_chaser:values[20],x_chaser:values[21]};}
function updateWager(){try{const b=bets(),tenths=b.numbers.reduce((s,n)=>s+BigInt(n)*10n,0n)+BigInt(b.storm_chaser)*27n+BigInt(b.x_chaser)*78n;
  $('wager').innerHTML=money(BigInt(b.base_bet)*tenths/10n)+'<small> PTS</small>';$('wager-units').textContent=`${tenths/10n}${tenths%10n?'.'+tenths%10n:''} × base bet`;
  document.querySelectorAll('.bet-cell').forEach((e,i)=>e.classList.toggle('selected',BigInt(b.numbers[i])>0));
}catch{$('wager').textContent='—';}lockControls();}
function lockControls(){const pending=!!state?.pending;document.querySelectorAll('.betting input,.betting select,.betting .stepper button,#full-cover,#clear-bets').forEach(e=>e.disabled=busy||pending);
  $('new-game').disabled=busy||pending;$('spin').disabled=busy||pending||!state?.active;$('skip').disabled=busy||!state?.can_skip;document.querySelectorAll('[data-choice]').forEach(e=>e.disabled=busy);
}
function renderWheel(assignments=[],wheel=null){$('wheel-strip').innerHTML=Array.from({length:20},(_,i)=>{const [name,boost]=assignments[i]||['',1];return `<div class="sector ${boost>1?'boost':''} ${wheel?.number===i+1?'winner':''}" title="${i+1} · ${esc(names[name]||'未開局')} · ${boost}×">${i+1}<i>${icons[name]||'·'}</i>${boost>1?`<small>×${boost}</small>`:''}</div>`;}).join('');}
function renderState(s){state=s;$('balance').textContent=money(s.balance);$('save-label').textContent=s.save_name||'開始新遊戲，每次從 10,000 分出發';
  if(!$('base-bet').options.length){$('base-bet').innerHTML=s.base_bets.map(v=>`<option value="${v}">${v}</option>`).join('');updateWager();}
  if(s.pending){const p=s.pending;renderWheel(p.assignments,p.wheel);$('arena-heading').textContent=names[p.wheel.bonus];$('round-tag').textContent='等待你的選擇';renderChoice(p);$('result').innerHTML=`<div class="empty"><span>${icons[p.wheel.bonus]}</span><p>回合已鎖定<br>請先在盤面完成選擇</p></div><div class="metric"><span>已鎖定下注</span><b>${money(p.total_bet)} PTS</b></div><div class="metric"><span>命中有效注額</span><b>${money(p.effective_stake)} PTS</b></div>`;}
  else if(s.last_round){const r=s.last_round;renderWheel(r.payload.result.details.wheel_assignments,r.payload.result.wheel);renderResult(r);if(lastSequence!==s.save_name+':'+r.sequence){renderBonus(r);lastSequence=s.save_name+':'+r.sequence;}}
  else if(s.active){renderWheel();$('arena-heading').textContent='準備迎接風暴';$('round-tag').textContent='READY';$('stage').innerHTML='<div class="welcome"><div class="storm-mark">ϟ</div><small>YOUR NEXT ROUND AWAITS</small><h1>準備好了嗎？</h1><p>左側調整下注，按「開始回合」。<br>全包成本為 30.5 × base bet。</p></div>';$('result').innerHTML='<div class="empty"><span>—</span><p>第一個回合，從這裡開始。</p></div>';lastSequence=null;}
  lockControls();
}
function renderChoice(p){const count=p.choice_count;$('stage').innerHTML=`<p class="pending-copy">命中 ${p.wheel.number} 號 · 輪盤 boost ${p.wheel.boost}×<br>${count===108?'先選一格，揭曉後可查看全盤。':'先選一道閃電，揭曉後可比較三道結果。'}</p>`+(count===108?`<div class="hot-board">${Array.from({length:108},(_,i)=>`<button data-choice="${i}" aria-label="第 ${Math.floor(i/9)+1} 列，第 ${i%9+1} 欄">?</button>`).join('')}</div>`:`<div class="offers">${[0,1,2].map(i=>`<div class="offer"><small>閃電 ${i+1}</small><button data-choice="${i}" aria-label="選擇閃電 ${i+1}">ϟ</button></div>`).join('')}</div>`);
  document.querySelectorAll('[data-choice]').forEach(b=>b.addEventListener('click',()=>action(()=>api('choose',p.id,Number(b.dataset.choice)))));
}
function renderResult(r){const w=r.payload.result.wheel,d=r.payload.result.details,name=w.bonus||'Leaf',summary=d.final_summary;const net=BigInt(r.net);
  $('arena-heading').textContent=names[name];$('round-tag').textContent=r.skipped?'已跳過':`ROUND ${String(r.sequence).padStart(3,'0')}`;
  $('result').innerHTML=`<div class="result-top"><small>${r.skipped?'錯過的回合':'已完成結算'}</small><div class="outcome-icon">${icons[name]}</div><h3>${w.number?'#'+w.number+' · ':''}${names[name]}</h3><small>輪盤 boost ${w.boost}×</small><div class="pay">${money(r.payout)}</div><small>本回合派彩 · PTS</small></div>`+
    metric('總下注',money(r.total_bet)+' PTS')+metric('有效注額',money(r.effective_stake)+' PTS')+metric('派彩 / base bet',money(r.payout_base_units)+'×')+metric('派彩 / 總下注',r.payout_total_bet_multiple===null?'—':multiplier(r.payout_total_bet_multiple))+metric('淨損益',(net>0?'+':'')+money(net)+' PTS',net>=0?'positive':'negative')+
    (summary?metric('最終倍率範圍',multiplier(summary.min)+' – '+multiplier(summary.max))+metric('最終倍率均值',multiplier(summary.mean)):'')+
    `<details class="trace" style="margin:18px"><summary>完整回合資料</summary><pre>${esc(JSON.stringify(r,null,2))}</pre></details>`;
}
function metric(label,value,cls=''){return `<div class="metric ${cls}"><span>${label}</span><b>${value}</b></div>`;}
function renderBonus(r,target=$('stage')){const d=r.payload.result.details,w=r.payload.result.wheel,m=d.metadata||{},events=d.events||[];let html=r.skipped?'<div class="skip-banner">本回合已跳過 · 以下為錯過的結果，未下注亦未派彩</div>':'';
  if(!w.bonus){target.innerHTML=html+'<div class="outcome-message"><div class="big-icon">👎</div><h3>差評</h3><p>這次風暴沒有降臨。<br>保留在紀錄裡，迎接下一回合。</p></div>';return;}
  html+=`<div class="bonus-title">${icons[w.bonus]} ${names[w.bonus]}</div>`;
  if(w.bonus==='HotSpot'){const doubled=new Set(m.doubled_cells||[]);html+=`<p class="pending-copy">金框為九格 ×2 區域；綠框為你的選擇。<br>以下全部為最終倍率。</p><div class="hot-board">${d.options.map((v,i)=>`<button disabled title="第 ${Math.floor(i/9)+1} 列，第 ${i%9+1} 欄：${v}×" class="${v>=100?'high':''} ${doubled.has(i)?'double':''} ${d.choice===i?'chosen':''}">${v}×</button>`).join('')}</div>`;}
  if(w.bonus==='StormBonus'){html+='<div class="offers">'+events.filter(e=>e.step==='strike').map((e,i)=>`<div class="offer ${d.choice===i?'chosen':''}"><small>閃電 ${i+1}</small><strong>${e.final}×</strong><div class="formula">(${e.regular_values.join(' + ')})<br>× ${e.global_indices.length?e.global_indices.map(j=>m.globals[j]).join(' × '):'1'} = ${e.final}</div></div>`).join('')+'</div><p class="pending-copy">'+(d.choice===null?'觀察回合 · 未選擇':`已選擇閃電 ${d.choice+1}`)+'</p>';}
  if(w.bonus==='BatteryCharger'){const hits=new Map(events.filter(e=>e.step==='battery').map(e=>[e.index,e]));html+='<div class="battery-rack">'+(m.batteries||[]).map(([kind,v],i)=>`<div class="battery ${hits.get(i)?.color||''} ${kind==='Global'?'global':''}">${kind==='Global'?'×2':v+'×'}<small>${i+1}</small></div>`).join('')+'</div><div class="event-log">'+events.map(e=>e.step==='battery'?`<div>第 ${e.index+1} 顆 · ${e.color==='red'?'🔴 紅：繼續':'🟢 綠：'+(e.kind==='Global'?'剩餘電池翻倍':'贏得 '+e.value+'×')}</div>`:e.step==='automatic_last_battery'?`<div>最後一顆自動結算 ${e.final}×</div>`:'').join('')+'</div>';}
  if(w.bonus==='MonsterMash'){html+='<div class="reels">'+(m.reels||[]).map(([kind,v])=>`<div class="reel">${kind==='Regular'?v:kind==='Global'?'×'+v:'✦'}<small>${kind==='ResolvedSpecial'?'SPECIAL · 已計入':kind}</small></div>`).join('')+'</div>';}
  if(w.bonus==='Fireball'){html+='<canvas class="fire-canvas" width="600" height="600" aria-label="Fireball 完整盤面與落點"></canvas><div class="event-log">'+events.filter(e=>e.step==='double'||e.step==='regular_landing').map(e=>`<div>落點 ${e.pocket+1}：${e.step==='double'?'Double，全部翻倍後重投':e.final+'×'}</div>`).join('')+'</div>';}
  if(['BatteryCharger','MonsterMash','Fireball'].includes(w.bonus))html+=`<div class="outcome-message" style="padding:12px 0"><h3>${d.options?.[0]}×</h3><p>最終倍率 · 已包含全部加倍</p></div>`;
  target.innerHTML=html;if(w.bonus==='Fireball')drawFireball(target.querySelector('canvas'),m,events);
}
function drawFireball(canvas,metadata,events){const ctx=canvas.getContext('2d'),values=metadata.pockets||[],last=events.filter(e=>e.step==='double'||e.step==='regular_landing').at(-1),final=events.at(-1)?.after||events.filter(e=>e.after).at(-1)?.after||values;let index=0;ctx.clearRect(0,0,600,600);
  for(let row=0;row<16;row++){const cols=row%2===0?10:9;for(let col=0;col<cols;col++){if((row===7&&col===4)||(row===8&&(col===4||col===5)))continue;const i=index++,x=55+(col+(10-cols)/2)*54,y=35+row*35;const value=final[i]??values[i];ctx.beginPath();ctx.arc(x,y,15,0,Math.PI*2);ctx.fillStyle=i===last?.pocket?'#4c7c60':value===null?'#685b2c':value>=100?'#663248':'#183040';ctx.fill();ctx.strokeStyle=i===last?.pocket?'#a7ffce':'#385266';ctx.stroke();ctx.fillStyle=value===null?'#ffe296':'#e3edf5';ctx.font='11px Segoe UI';ctx.textAlign='center';ctx.fillText(value===null?'×2':value,x,y+4);}}
  ctx.beginPath();ctx.arc(300,306,34,0,Math.PI*2);ctx.fillStyle='#5d6d7c';ctx.fill();ctx.fillStyle='#bbcad3';ctx.font='24px Segoe UI';ctx.fillText('◈',300,314);
}
async function boot(){setupBets();renderWheel();$('new-game').addEventListener('click',()=>action(()=>api('new_game')));$('welcome-new').addEventListener('click',()=>action(()=>api('new_game')));$('full-cover').addEventListener('click',()=>{document.querySelectorAll('.count').forEach(e=>e.value='1');updateWager();});$('clear-bets').addEventListener('click',()=>{document.querySelectorAll('.count').forEach(e=>e.value='0');updateWager();});
  $('spin').addEventListener('click',()=>action(()=>api('start_round',crypto.randomUUID(),bets(),false)));$('skip').addEventListener('click',()=>action(()=>api('start_round',crypto.randomUUID(),bets(),true)));
  await action(()=>api('get_state'));
}
window.addEventListener('pywebviewready',boot,{once:true});
