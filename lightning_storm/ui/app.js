'use strict';
const $ = id => document.getElementById(id);
const names = {BatteryCharger:'Battery Charge',MonsterMash:'Monster Mash',Fireball:'Fireball',HotSpot:'Hot Spot',StormBonus:'Lightning Storm',Leaf:'Evo Leaf'};
const assetFiles={BatteryCharger:'battery-charge.png',MonsterMash:'monster-mash.png',Fireball:'fireball.png',HotSpot:'hot-spot.png',StormBonus:'lightning-storm.png',Leaf:'EvoLeaf.png'};
const icons=Object.fromEntries(Object.entries(assetFiles).map(([name,file])=>[name,`<img class="feature-icon" src="assets/${file}" alt="${names[name]}">`]));
const artwork=Object.fromEntries(Object.entries(assetFiles).map(([name,file])=>{const img=new Image();img.src='assets/'+file;return [name,img];}));
let state = null, busy = false, lastSequence = null, historyData = null, historyPage = 0;
let chipValue = 20, chipBets = Array(22).fill(20n), wheelRotation = 0, lastAnimation = null;
const money = n => BigInt(n ?? 0).toLocaleString('en-US');
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const multiplier = n => Number(n).toLocaleString('en-US',{maximumFractionDigits:2})+'×';
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6500);}
async function api(method,...args){const response=await window.pywebview.api[method](...args);if(!response.ok)throw Error(response.error);return response;}
async function action(task){if(busy)return;busy=true;lockControls();try{const r=await task();if(r?.state)renderState(r.state);}catch(e){toast(e.message||String(e));try{renderState((await api('get_state')).state);}catch{}}finally{busy=false;lockControls();}}
function setupBets(){
  $('number-bets').innerHTML=Array.from({length:20},(_,i)=>`<div class="bet-cell"><button class="bet-target" data-bet="${i}" aria-label="投注號碼 ${i+1}"><span>${i+1}</span><strong id="bet-amount-${i}"></strong></button><button class="remove-bet" data-remove="${i}" aria-label="移除號碼 ${i+1} 全部投注">×</button></div>`).join('');
  $('chaser-bets').innerHTML=[['storm','ϟ','Storm Chaser','每枚成本 2.7 × 面額'],['x','ϟ+','X Chaser','每枚成本 7.8 × 面額']].map(([cls,icon,name,help],j)=>`<div class="chaser ${cls}"><button class="chaser-target" data-bet="${20+j}" aria-label="投注 ${name}"><span class="icon">${icon}</span><span class="name">${name}<small>${help}</small></span><strong id="bet-amount-${20+j}"></strong></button><button class="remove-bet" data-remove="${20+j}" aria-label="移除 ${name} 全部投注">×</button></div>`).join('');
  document.addEventListener('click',e=>{const b=e.target.closest('[data-bet],[data-remove]');if(!b||b.disabled||busy||state?.pending)return;if(b.dataset.remove!==undefined)chipBets[Number(b.dataset.remove)]=0n;else chipBets[Number(b.dataset.bet)]+=BigInt(chipValue);updateWager();});
  $('chip-picker').addEventListener('click',()=>$('chip-dialog').showModal());$('close-chips').addEventListener('click',()=>$('chip-dialog').close());
  $('chip-options').addEventListener('click',e=>{const b=e.target.closest('[data-chip]');if(!b)return;chipValue=Number(b.dataset.chip);$('chip-value').textContent=money(chipValue);$('chip-dialog').close();updateWager();});
}
function bets(){const units=chipBets.map(amount=>String(amount/20n));return {base_bet:20,numbers:units.slice(0,20),storm_chaser:units[20],x_chaser:units[21]};}
function updateWager(){try{const b=bets(),tenths=b.numbers.reduce((s,n)=>s+BigInt(n)*10n,0n)+BigInt(b.storm_chaser)*27n+BigInt(b.x_chaser)*78n;
  $('wager').innerHTML=money(20n*tenths/10n)+'<small> PTS</small>';$('wager-units').textContent=`當前面額 ${money(chipValue)} · 點選投注可疊加`;
  chipBets.forEach((amount,i)=>{const label=$('bet-amount-'+i),parent=label.closest('.bet-cell,.chaser');label.textContent=amount>0n?money(amount):'＋';parent.classList.toggle('selected',amount>0n);parent.querySelector('[data-remove]').hidden=amount===0n;});
}catch{$('wager').textContent='—';}lockControls();}
function lockControls(){const pending=!!state?.pending;document.querySelectorAll('.betting button').forEach(e=>e.disabled=busy||pending);
  $('new-game').disabled=busy||pending;$('spin').disabled=busy||pending||!state?.active;$('skip').disabled=busy||!state?.can_skip;document.querySelectorAll('[data-choice]').forEach(e=>e.disabled=busy);
  document.querySelectorAll('#history-view select,#refresh-history,[data-round]').forEach(e=>e.disabled=busy);
  $('prev-page').disabled=busy||historyPage===0;$('next-page').disabled=busy||!historyData||historyPage+1>=historyData.pages;
}
function renderWheel(assignments=[],wheel=null,labels=state?.wheel_numbers||Array.from({length:20},(_,i)=>i+1),flash={}){const canvas=$('roulette'),ctx=canvas.getContext('2d'),step=Math.PI*2/39;
  const colors={BatteryCharger:'#45614b',MonsterMash:'#52436d',Fireball:'#784336',HotSpot:'#325a70',StormBonus:'#877036',Leaf:'#252e38'};ctx.clearRect(0,0,1000,1000);
  for(let sector=0;sector<39;sector++){const number=sector%2===0?labels[sector/2]:null,[name,boost]=number?(assignments[number-1]||[state?.wheel_features?.[sector/2]||'BatteryCharger',1]):['Leaf',1],angle=sector*step-Math.PI/2;
    const glow=Math.max(name==='StormBonus'?(flash.storm||0):0,boost>1?(flash.boost||0):0);
    ctx.beginPath();ctx.moveTo(500,500);ctx.arc(500,500,470,angle-step/2,angle+step/2);ctx.closePath();ctx.fillStyle=blendColor(colors[name],'#fff7a3',glow*.85);ctx.fill();ctx.strokeStyle=boost>1?'#f0c877':'#12202c';ctx.lineWidth=boost>1?4:2;ctx.stroke();
    ctx.save();ctx.translate(500,500);ctx.rotate(angle+Math.PI/2);ctx.textAlign='center';ctx.fillStyle='#edf4f8';ctx.font='bold 24px Segoe UI';if(number)ctx.fillText(number,0,-421);const img=artwork[name];if(img?.complete&&img.naturalWidth)ctx.drawImage(img,-26,number?-400:-444,52,52);if(boost>1){ctx.font='bold 24px Segoe UI';ctx.fillStyle='#ffdf87';ctx.fillText('×'+boost,0,-320);}ctx.restore();
  }ctx.beginPath();ctx.arc(500,500,474,0,Math.PI*2);ctx.strokeStyle='#8da896';ctx.lineWidth=7;ctx.stroke();canvas.style.transform=`rotate(${wheelRotation}deg)`;
  canvas.setAttribute('aria-label','三十九格轉盤，每局重排 Bonus 與號碼：'+labels.map((n,i)=>`${n}號 ${names[assignments[n-1]?.[0]||state?.wheel_features?.[i]]||''}`).join('，')+(wheel?'；本次結果 '+(wheel.number||'Evo Leaf'):''));
}
const delay = ms => new Promise(resolve=>setTimeout(resolve,ms));
async function animateWheel(assignments,wheel,sector,labels){const arena=document.querySelector('.arena');arena.classList.remove('has-bonus');$('stage').classList.remove('feature-overlay');$('stage').innerHTML='';$('result').innerHTML='<div class="empty"><span>ϟ</span><p>轉盤運行中…</p></div>';$('round-tag').textContent='BONUS';$('wheel-status').textContent='重新配置 Bonus · Storm 高亮';
  const started=performance.now(),plain=assignments.map(([name])=>[name,1]);await fadeWheel(plain,labels,'storm',500);const bonusMs=performance.now()-started;
  $('round-tag').textContent='READY';await delay(200);const pauseMs=performance.now()-started-bonusMs;
  $('round-tag').textContent='BOOST';$('wheel-status').textContent='配置倍率 · boost 格位高亮';const boostStart=performance.now();await fadeWheel(assignments,labels,'boost',500);const boostMs=performance.now()-boostStart;
  const step=360/39,target=(((-sector*step)%360)+360)%360,current=((wheelRotation%360)+360)%360,delta=1080+(target-current+360)%360,duration=delta/360*400;
  $('round-tag').textContent='SPINNING';$('wheel-status').textContent='轉盤旋轉中 · 每圈 0.4 秒';const canvas=$('roulette');const motion=canvas.animate([{transform:`rotate(${wheelRotation}deg)`},{transform:`rotate(${wheelRotation+delta}deg)`}],{duration,easing:'linear',fill:'forwards'});
  try{await motion.finished;}finally{wheelRotation+=delta;motion.cancel();canvas.style.transform=`rotate(${wheelRotation}deg)`;}
  lastAnimation={bonus_ms:bonusMs,pause_ms:pauseMs,boost_ms:boostMs,turns:delta/360,duration_ms:duration,sector,rotation:wheelRotation};$('wheel-status').textContent=wheel.number?`落在 ${wheel.number} 號 · ${names[wheel.bonus]} · boost ${wheel.boost}×`:'落在 Evo Leaf';
}
async function resumeRound(response){let p=response.state.pending;if(!p)return response;
  if(p.phase==='wheel'){try{await animateWheel(p.assignments,p.wheel,p.sector,response.state.wheel_numbers);}catch{toast('轉盤動畫已中斷，繼續已鎖定的結果。');}response=await api('reveal_wheel',p.id);p=response.state.pending;}
  if(p.phase==='bonus'){try{await animateFeature(p.presentation);}catch{toast('Bonus 動畫已中斷，顯示已鎖定的結果。');}response=await api('complete_round',p.id);}
  return response;
}
async function spinRound(skipped){return action(async()=>resumeRound(await api('start_round',crypto.randomUUID(),bets(),skipped)));}
function renderState(s){state=s;$('balance').textContent=money(s.balance);$('save-label').textContent=s.save_name||'開始新遊戲，每次從 10,000 分出發';
  if(s.model_rtp)$('model-rtp').textContent=`本機模型理論 RTP：號碼 ${(s.model_rtp.numbers*100).toFixed(2)}%、Storm Chaser ${(s.model_rtp.storm_chaser*100).toFixed(2)}%、X Chaser ${(s.model_rtp.x_chaser*100).toFixed(2)}%，全包 ${(s.model_rtp.full_cover*100).toFixed(4)}%。以事前隨機選格／閃電計算；短期支付率會波動，並非官方生成演算法。`;
  if(!$('chip-options').children.length){$('chip-options').innerHTML=s.base_bets.map(v=>`<button data-chip="${v}">${v}</button>`).join('');updateWager();}
  document.querySelector('.arena').classList.toggle('has-bonus',!!(s.pending||s.last_round?.payload.result.wheel.bonus));
  if(s.pending){const p=s.pending;renderWheel(p.assignments,p.wheel);$('arena-heading').textContent=names[p.wheel.bonus||'Leaf'];$('round-tag').textContent=p.phase==='choice'?'等待你的選擇':'回合進行中';if(p.phase==='choice')renderChoice(p);else{$('stage').classList.toggle('feature-overlay',!!p.wheel.bonus);$('stage').innerHTML='<p class="pending-copy">目前回合尚未完成。</p><button id="resume-round" class="primary">繼續演出</button>';$('resume-round').addEventListener('click',()=>action(async()=>resumeRound(await api('get_state'))));}$('result').innerHTML=`<div class="empty"><span>${icons[p.wheel.bonus||'Leaf']}</span><p>回合已鎖定<br>${p.phase==='choice'?'請先在盤面完成選擇':'過程完成後結算'}</p></div><div class="metric"><span>已鎖定下注</span><b>${money(p.total_bet)} PTS</b></div><div class="metric"><span>命中有效注額</span><b>${money(p.effective_stake)} PTS</b></div>`;}
  else if(s.last_round){const r=s.last_round;renderWheel(r.payload.result.details.wheel_assignments,r.payload.result.wheel);renderResult(r);if(lastSequence!==s.save_name+':'+r.sequence){renderBonus(r);lastSequence=s.save_name+':'+r.sequence;}}
  else if(s.active){renderWheel();$('stage').classList.remove('feature-overlay');$('arena-heading').textContent='準備迎接風暴';$('round-tag').textContent='READY';$('stage').innerHTML='<p class="pending-copy">點選號碼放置籌碼，再按「開始回合」。<br>每局重排 Bonus、號碼及 boost。</p>';$('result').innerHTML='<div class="empty"><span>—</span><p>第一個回合，從這裡開始。</p></div>';lastSequence=null;}
  else renderWheel();
  lockControls();
}
function renderChoice(p){const count=p.choice_count;$('stage').classList.add('feature-overlay');$('stage').innerHTML=`<div class="bonus-title">${icons[p.wheel.bonus]} ${names[p.wheel.bonus]}</div><p class="pending-copy">命中 ${p.wheel.number} 號 · 輪盤 boost ${p.wheel.boost}×<br>${count===108?'先選一格，揭曉後可查看全盤。':'先選一道閃電，揭曉後可比較三道結果。'}</p>`+(count===108?`<div class="hot-board">${Array.from({length:108},(_,i)=>`<button data-choice="${i}" aria-label="第 ${Math.floor(i/9)+1} 列，第 ${i%9+1} 欄">?</button>`).join('')}</div>`:`<div class="offers">${[0,1,2].map(i=>`<div class="offer"><small>閃電 ${i+1}</small><button data-choice="${i}" aria-label="選擇閃電 ${i+1}">ϟ</button></div>`).join('')}</div>`);
  document.querySelectorAll('[data-choice]').forEach(b=>b.addEventListener('click',()=>action(async()=>resumeRound(await api('choose',p.id,Number(b.dataset.choice))))));
}
function renderResult(r){const w=r.payload.result.wheel,d=r.payload.result.details,name=w.bonus||'Leaf',summary=d.final_summary;const net=BigInt(r.net);
  $('arena-heading').textContent=names[name];$('round-tag').textContent=r.skipped?'已跳過':`ROUND ${String(r.sequence).padStart(3,'0')}`;
  $('result').innerHTML=`<div class="result-top"><small>${r.skipped?'錯過的回合':'已完成結算'}</small><div class="outcome-icon">${icons[name]}</div><h3>${w.number?'#'+w.number+' · ':''}${names[name]}</h3><small>輪盤 boost ${w.boost}×</small><div class="pay">${money(r.payout)}</div><small>本回合派彩 · PTS</small></div>`+
    metric('總下注',money(r.total_bet)+' PTS')+metric('有效注額',money(r.effective_stake)+' PTS')+metric('派彩 / '+r.payload.bets.base_bet+' 分',money(r.payout_base_units)+'×')+metric('派彩 / 總下注',r.payout_total_bet_multiple===null?'—':multiplier(r.payout_total_bet_multiple))+metric('淨損益',(net>0?'+':'')+money(net)+' PTS',net>=0?'positive':'negative')+
    (summary?metric('最終倍率範圍',multiplier(summary.min)+' – '+multiplier(summary.max))+metric('最終倍率均值',multiplier(summary.mean)):'')+
    `<details class="trace" style="margin:18px"><summary>完整回合資料</summary><pre>${esc(JSON.stringify(r,null,2))}</pre></details>`;
}
function metric(label,value,cls=''){return `<div class="metric ${cls}"><span>${label}</span><b>${value}</b></div>`;}
function renderBonus(r,target=$('stage')){const d=r.payload.result.details,w=r.payload.result.wheel,m=d.metadata||{},events=d.events||[];let html=r.skipped?'<div class="skip-banner">本回合已跳過 · 以下為錯過的結果，未下注亦未派彩</div>':'';
  if(target===$('stage'))target.classList.toggle('feature-overlay',!!w.bonus);
  if(!w.bonus){target.innerHTML=html+`<div class="outcome-message"><div class="big-icon">${icons.Leaf}</div><h3>Evo Leaf</h3><p>本回合沒有觸發 Bonus。</p></div>`;return;}
  html+=`<div class="bonus-title">${icons[w.bonus]} ${names[w.bonus]}</div>`;
  if(w.bonus==='HotSpot'){const doubled=new Set(m.doubled_cells||[]),min=Math.min(...d.options),max=Math.max(...d.options);html+=`<p class="pending-copy">紅色最高，藍色最低，金框九格 ×2。<br>上下／左右相通 · 以下為最終倍率。</p><div class="hot-board">${d.options.map((v,i)=>`<button disabled title="第 ${Math.floor(i/9)+1} 列，第 ${i%9+1} 欄：${v}×" style="background:${valueColor(v,min,max)};color:white" class="${doubled.has(i)?'double':''} ${d.choice===i?'chosen':''}">${v}×</button>`).join('')}</div>`;}
  if(w.bonus==='StormBonus'){html+='<div class="offers">'+events.filter(e=>e.step==='strike').map((e,i)=>`<div class="offer ${d.choice===i?'chosen':''}"><small>閃電 ${i+1}</small><strong>${e.final}×</strong><div class="formula">(${e.regular_values.join(' + ')})<br>× ${e.global_indices.length?e.global_indices.map(j=>m.globals[j]).join(' × '):'1'} = ${e.final}</div></div>`).join('')+'</div><p class="pending-copy">'+(d.choice===null?'觀察回合 · 未選擇':`已選擇閃電 ${d.choice+1}`)+'</p>';}
  if(w.bonus==='BatteryCharger'){const hits=new Map(events.filter(e=>e.step==='battery').map(e=>[e.index,e])),last=events.filter(e=>e.after).at(-1)?.after;html+='<div class="battery-rack">'+(m.batteries||[]).map(([kind,v],i)=>`<div class="battery ${hits.get(i)?.color||''} ${kind==='Global'?'global':''}"><strong>${kind==='Global'?'×2':(last?.[i]??v*d.wheel_boost)+'×'}</strong><small>${i+1}</small></div>`).join('')+'</div><div class="event-log">'+events.map(e=>e.step==='battery'?`<div>第 ${e.index+1} 顆 · ${e.color==='red'?'紅：繼續':'綠：'+(e.kind==='Global'?'剩餘電池翻倍':'贏得 '+e.value+'×')}</div>`:e.step==='automatic_last_battery'?`<div>最後一顆自動結算 ${e.final}×</div>`:'').join('')+'</div>';}
  if(w.bonus==='MonsterMash'){html+='<div class="reels">'+(m.reels||[]).map(([kind,v])=>`<div class="reel">${reelMarkup(kind,v,d.wheel_boost)}</div>`).join('')+'</div>'+`<p class="monster-formula">${monsterFormula(m.reels,d.wheel_boost,d.options[0])}</p>`;}
  if(w.bonus==='Fireball'){html+='<canvas class="fire-canvas" width="600" height="600" aria-label="Fireball 完整盤面與落點"></canvas><div class="event-log">'+events.filter(e=>e.step==='double'||e.step==='regular_landing').map(e=>`<div>落點 ${e.pocket+1}：${e.step==='double'?'Double，全部翻倍後重投':e.final+'×'}</div>`).join('')+'</div>';}
  if(['BatteryCharger','MonsterMash','Fireball'].includes(w.bonus))html+=finalAward(d.options[0]);
  if(target===$('stage')&&r.sequence)html+='<button class="close-feature quiet">關閉 Bonus</button>';
  target.innerHTML=html;if(w.bonus==='Fireball')drawFireball(target.querySelector('canvas'),m,events);
  target.querySelector('.close-feature')?.addEventListener('click',()=>{target.classList.remove('feature-overlay');target.innerHTML='';});
}
function drawFireball(canvas,metadata,events,override=null,highlight=null,trail=[]){const ctx=canvas.getContext('2d'),values=metadata.pockets||[],last=events.filter(e=>e.step==='double'||e.step==='regular_landing').at(-1),final=override||events.at(-1)?.after||events.filter(e=>e.after).at(-1)?.after||values,active=highlight??last?.pocket;let index=0;ctx.clearRect(0,0,600,600);
  for(let row=0;row<16;row++){const cols=row%2===0?10:9;for(let col=0;col<cols;col++){if((row===7&&col===4)||(row===8&&(col===4||col===5)))continue;const i=index++,x=55+(col+(10-cols)/2)*54,y=35+row*35;const value=final[i]??values[i];ctx.beginPath();ctx.arc(x,y,i===active?18:15,0,Math.PI*2);ctx.fillStyle=i===active?'#a25824':trail.includes(i)?'#51452e':value===null?'#685b2c':value>=100?'#663248':'#183040';ctx.fill();ctx.strokeStyle=i===active?'#ffe7a4':'#385266';ctx.lineWidth=i===active?3:1;ctx.stroke();ctx.fillStyle=value===null?'#ffe296':'#e3edf5';ctx.font='11px Segoe UI';ctx.textAlign='center';ctx.fillText(value===null?'×2':value,x,y+4);}}
  ctx.beginPath();ctx.arc(300,306,34,0,Math.PI*2);ctx.fillStyle='#5d6d7c';ctx.fill();ctx.fillStyle='#bbcad3';ctx.font='24px Segoe UI';ctx.fillText('◈',300,314);
}
function showPlay(){ $('play-view').hidden=false;$('history-view').hidden=true;$('play-tab').classList.add('active');$('history-tab').classList.remove('active');}
async function showHistory(){await action(async()=>{const r=await api('list_saves'),old=$('save-picker').value;$('save-picker').innerHTML=r.saves.map(s=>`<option value="${esc(s.name)}" ${s.error?'disabled':''}>${esc(s.error?'⚠ '+s.name:(s.current?'本次 · ':'')+s.created_at.slice(0,19).replace('T',' ')+' · '+s.rounds+' 回合')}</option>`).join('');
  if(r.saves.some(s=>s.name===old&&!s.error))$('save-picker').value=old;
  $('play-view').hidden=true;$('history-view').hidden=false;$('play-tab').classList.remove('active');$('history-tab').classList.add('active');historyPage=0;
  if(!r.saves.some(s=>!s.error)){historyData=null;$('stats-cards').innerHTML='<p class="fine">還沒有可回顧的存檔，先開始一場新遊戲。</p>';$('distribution-summary').innerHTML='';$('balance-chart').innerHTML='';$('history-rows').innerHTML='';$('detail-json').textContent='';$('detail-stage').innerHTML='';return;}
  await loadHistory();});}
async function loadHistory(){if(!$('save-picker').value)return;const r=await api('get_history',$('save-picker').value,historyPage,$('kind-filter').value,$('bonus-filter').value);historyData=r;historyPage=r.page;
  $('archive-note').textContent=`唯讀回顧 · ${r.name} · ${r.session.model_version} · 統計僅包含已完成回合`;
  const s=r.summary;const cards=[['結束餘額',money(s.ending_balance)+' PTS'],['淨損益',(BigInt(s.net)>0?'+':'')+money(s.net)+' PTS'],['累計下注',money(s.total_bet)+' PTS'],['累計派彩',money(s.total_payout)+' PTS'],['回合',s.rounds+' / 已下注 '+s.paid_rounds+' / 跳過 '+s.skipped_rounds],['實際支付率',s.gross_return===null?'—':(s.gross_return*100).toFixed(2)+'%'],['最大回撤',money(s.max_drawdown)+' PTS'],['有派彩回合',s.winning_paid_rounds+' / '+s.paid_rounds]];
  $('stats-cards').innerHTML=cards.map(([label,value])=>`<div class="stat-card"><small>${label}</small><strong>${value}</strong></div>`).join('');renderChart(s.balance_series,s.counterfactual);
  $('stats-cards').children[1].classList.toggle('loss',BigInt(s.net)<0);
  $('distribution-summary').innerHTML='<span>落點分布 · 含跳過</span>'+Object.keys(names).map(name=>`<span>${icons[name]} ${names[name]} <b>${s.symbols[name]||0}</b></span>`).join('')+'<span>開中格 boost：'+(Object.entries(s.boosts).map(([v,n])=>`${v}× ${n}次`).join(' ／ ')||'無')+'</span>';
  $('history-rows').innerHTML=r.records.map(v=>`<tr><td><button class="round-link" data-round="${v.sequence}">#${v.sequence}</button><small>${v.skipped?'跳過':'已下注'}</small></td><td>${icons[v.wheel.bonus||'Leaf']} ${esc(names[v.wheel.bonus||'Leaf'])}<small>${v.wheel.number?'#'+v.wheel.number+' · ':''}boost ${v.wheel.boost}×${v.multiplier?' · '+v.multiplier+'×':''}</small></td><td>${money(v.total_bet)}</td><td>${money(v.payout)}</td><td class="${BigInt(v.net)<0?'loss':'gain'}">${money(v.net)}</td><td>${money(v.balance_after)}</td></tr>`).join('')||'<tr><td colspan="6" class="no-records">沒有符合的回合。</td></tr>';
  $('page-label').textContent=`${r.page+1} / ${r.pages} 頁 · ${r.filtered_rounds} 個符合回合`;$('prev-page').disabled=r.page===0;$('next-page').disabled=r.page+1>=r.pages;
  $('detail-title').textContent='選擇一個回合';$('detail-metrics').innerHTML='';$('detail-stage').innerHTML='<p class="pending-copy">點選左側回合，查看盤面與完整過程。</p>';$('detail-json').textContent='';
  $('history-rows').querySelectorAll('[data-round]').forEach(b=>b.addEventListener('click',()=>action(async()=>{const detail=await api('get_round',r.name,Number(b.dataset.round));renderArchiveRound(detail.record);})));
}
function renderArchiveRound(r){const w=r.payload.result.wheel;$('detail-title').textContent=`#${r.sequence} · ${names[w.bonus||'Leaf']}${r.skipped?' · 已跳過':''}`;
  $('detail-metrics').innerHTML=metric('結束時間',esc(r.settled_at.slice(0,19).replace('T',' ')))+metric('總下注 / 派彩',money(r.total_bet)+' / '+money(r.payout))+metric('派彩 / '+r.payload.bets.base_bet+' 分',money(r.payout_base_units)+'×')+metric('派彩 / 總下注',r.payout_total_bet_multiple===null?'—':multiplier(r.payout_total_bet_multiple))+
    (r.payload.result.details.final_summary?metric('最終倍率範圍',multiplier(r.payload.result.details.final_summary.min)+' – '+multiplier(r.payload.result.details.final_summary.max))+metric('最終倍率均值',multiplier(r.payload.result.details.final_summary.mean)):'');
  const b=r.payload.bets;
  $('detail-metrics').innerHTML+=metric('回合前 / 後餘額',money(r.balance_before)+' / '+money(r.balance_after))+`<div class="bet-description">${r.skipped?'跳過 · 沒有實際下注':'base bet '+money(b.base_bet)+' · '+b.numbers.map((n,i)=>BigInt(n)>0?'#'+(i+1)+'：'+money(n)+'份':null).filter(Boolean).join('、')+' · Storm Chaser '+money(b.storm_chaser)+'份 · X Chaser '+money(b.x_chaser)+'份'}</div>`;
  renderBonus(r,$('detail-stage'));$('detail-json').textContent=JSON.stringify(r,null,2);
}
function cents(value){const s=String(value),[whole,fraction='']=s.replace('-','').split('.');return (s.startsWith('-')?-1n:1n)*(BigInt(whole)*100n+BigInt(fraction.padEnd(2,'0').slice(0,2)));}
function formatCents(n){const a=n<0n?-n:n;return (n<0n?'-':'')+money(a/100n)+'.'+String(a%100n).padStart(2,'0');}
function decimalMoney(value){return formatCents(cents(value));}
function renderChart(series,alternate){const high=cents(alternate.y_max),lines=[['actual','實際',series,'#f0c877'],['best','最佳',alternate.series.best,'#68dd94'],['mean','均值',alternate.series.mean,'#64b5ff'],['worst','最差',alternate.series.worst,'#fa7a85']];
  const xy=points=>points.map((p,i)=>[90+795*i/Math.max(1,points.length-1),195-160*Number(cents(p.balance)*1000000n/high)/1000000]);
  $('balance-chart').innerHTML=`<svg viewBox="0 0 920 235" role="img" data-y-min="0" data-y-max="${alternate.y_max}" aria-label="實際餘額與最佳、均值、最差三條假想時間線，Y 軸從零開始"><defs><clipPath id="chart-clip"><rect x="89" y="34" width="798" height="162"/></clipPath></defs>${[0,1,2,3,4].map(t=>`<line x1="90" x2="885" y1="${35+t*40}" y2="${35+t*40}" stroke="#293642" stroke-dasharray="3 5"/><text x="80" y="${39+t*40}" text-anchor="end">${esc(formatCents(high*(4n-BigInt(t))/4n))}</text>`).join('')}<g clip-path="url(#chart-clip)">${lines.map(([key,,points,color])=>`<polyline data-timeline="${key}" points="${xy(points).map(p=>p.join(',')).join(' ')}" fill="none" stroke="${color}" stroke-width="${key==='actual'?2.5:1.8}" ${key==='actual'?'':'stroke-dasharray="7 5"'}/>`).join('')}</g><line id="chart-cursor" x1="90" x2="90" y1="30" y2="200" stroke="#f0c877" opacity="0"/><text x="90" y="220">開始</text><text x="885" y="220" text-anchor="end">第 ${series.at(-1).sequence} 回合</text></svg>`;
  $('timeline-note').textContent='假想線沿用實際下注／跳過與輪盤結果，只替換 Hot Spot／Storm 派彩；不因假想餘額不足停止。負值在 0 以下裁切，游標仍可查看。'+(alternate.missing_option_rounds.length?` ${alternate.missing_option_rounds.length} 個舊回合缺完整選項，沿用實際派彩。`:'');
  const svg=$('balance-chart').querySelector('svg');svg.addEventListener('pointermove',e=>{const box=svg.getBoundingClientRect(),x=(e.clientX-box.left)*920/box.width,index=Math.max(0,Math.min(series.length-1,Math.round((x-90)/795*(series.length-1)))),p=series[index];$('chart-hover').textContent=`${p.sequence?'#'+p.sequence:'開局'}${p.skipped?' · 跳過':''} · `+lines.map(([,label,points])=>`${label} ${decimalMoney(points[index].balance)}`).join(' ／ ');const cursor=$('chart-cursor');cursor.setAttribute('x1',xy(series)[index][0]);cursor.setAttribute('x2',xy(series)[index][0]);cursor.setAttribute('opacity','1');});
}
async function boot(){await Promise.all(Object.values(artwork).map(img=>img.decode()));setupBets();renderWheel();$('feature-legend').innerHTML=Object.keys(names).map(name=>`<span>${icons[name]} ${names[name]}</span>`).join('');$('new-game').addEventListener('click',()=>action(()=>{showPlay();return api('new_game');}));$('welcome-new').addEventListener('click',()=>action(()=>api('new_game')));$('full-cover').addEventListener('click',()=>{chipBets=Array(22).fill(BigInt(chipValue));updateWager();});$('clear-bets').addEventListener('click',()=>{chipBets.fill(0n);updateWager();});
  ['odd','even'].forEach((key,parity)=>$(key+'-bets').addEventListener('click',()=>{for(let i=0;i<20;i++)if(i%2===parity)chipBets[i]+=BigInt(chipValue);updateWager();}));
  $('spin').addEventListener('click',()=>spinRound(false));$('skip').addEventListener('click',()=>spinRound(true));
  $('play-tab').addEventListener('click',showPlay);$('back-play').addEventListener('click',showPlay);$('history-tab').addEventListener('click',showHistory);$('refresh-history').addEventListener('click',showHistory);
  ['save-picker','kind-filter','bonus-filter'].forEach(id=>$(id).addEventListener('change',()=>{historyPage=0;action(loadHistory);}));
  $('prev-page').addEventListener('click',()=>{if(historyPage>0){historyPage--;action(loadHistory);}});$('next-page').addEventListener('click',()=>{if(historyData&&historyPage+1<historyData.pages){historyPage++;action(loadHistory);}});
  await action(async()=>resumeRound(await api('get_state')));
}
window.addEventListener('pywebviewready',()=>boot().catch(e=>toast('本地素材載入失敗：'+e.message)),{once:true});
