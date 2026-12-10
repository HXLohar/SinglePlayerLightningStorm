'use strict';
let lastFeaturePresentation=null;
function blendColor(a,b,t){t=Math.max(0,Math.min(1,t));const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));return '#'+rgb(a).map((v,i)=>Math.round(v+(rgb(b)[i]-v)*t).toString(16).padStart(2,'0')).join('');}
function valueColor(value,min,max){return blendColor('#2b7ce0','#e7393f',max===min?0.5:(value-min)/(max-min));}
function fadeWheel(assignments,labels,kind,duration){return new Promise(resolve=>{const start=performance.now();function frame(now){const t=Math.min(1,(now-start)/duration);renderWheel(assignments,null,labels,{[kind]:1-t});if(t<1)requestAnimationFrame(frame);else resolve();}requestAnimationFrame(frame);});}
function reelMarkup(kind,value,boost=1){const regular=kind==='Regular',legacy=kind==='ResolvedSpecial';return `<strong class="${regular?'additive':'multiplicative'}">${regular?'＋'+value*boost:legacy?'舊版':'×'+value}</strong><small>${legacy?'Special 已含在舊值中':regular?'REGULAR':kind.toUpperCase()}</small>`;}
function monsterFormula(reels,boost,final){const regulars=reels.filter(([k])=>k==='Regular').map(([,v])=>v*boost),factors=reels.filter(([k])=>k==='Global'||k==='Special').map(([,v])=>v);return '('+regulars.join(' + ')+')'+factors.map(v=>' × '+v).join('')+' = '+final+'×';}
function finalAward(value){return `<div class="outcome-message final-award" style="padding:12px 0"><h3>${value}×</h3><p>最終倍率 · 已包含全部加倍</p></div>`;}
async function animateFeature(record){const target=$('stage'),name=record.payload.result.wheel.bonus,started=performance.now();renderBonus(record,target);target.dataset.phase='presenting';$('arena-heading').textContent=names[name||'Leaf'];$('round-tag').textContent='演出中';if(name)target.classList.add('feature-overlay');
  target.querySelectorAll('.final-award,.monster-formula').forEach(e=>e.remove());$('result').innerHTML=`<div class="empty"><span>${icons[name||'Leaf']}</span><p>${name?names[name]+' 演出中':'Evo Leaf'}<br>過程完成後結算</p></div>`;
  const receipt={name:name||'Leaf'};
  if(name==='HotSpot')await animateHotSpot(record,target,receipt);
  else if(name==='MonsterMash')await animateMonster(record,target,receipt);
  else if(name==='Fireball')await animateFireball(record,target,receipt);
  else if(name==='BatteryCharger')await animateBattery(record,target,receipt);
  else if(name==='StormBonus')await animateStorm(record,target,receipt);
  else await delay(250);
  target.dataset.phase='complete';receipt.duration_ms=performance.now()-started;lastFeaturePresentation=receipt;
}
async function animateHotSpot(record,target,receipt){const d=record.payload.result.details,initial=d.events.find(e=>e.step==='wheel_boost').after,final=d.options,cells=[...target.querySelectorAll('.hot-board button')],ordered=[...new Set(initial)].sort((a,b)=>a-b),min=Math.min(...initial),max=Math.max(...initial);
  cells.forEach(cell=>{cell.textContent='?';cell.removeAttribute('title');cell.classList.remove('double','high');cell.style.background='#142230';cell.style.color='#6d8598';});
  target.querySelector('.pending-copy').textContent='倍率由低至高揭示 · 上下／左右相通';receipt.revealed_values=[];
  for(const value of ordered){cells.forEach((cell,i)=>{if(initial[i]===value){cell.textContent=value+'×';cell.style.background=valueColor(value,min,max);cell.style.color='#fff';}});receipt.revealed_values.push(value);await delay(100);}
  await delay(300);const doubled=new Set(d.metadata.doubled_cells),lo=Math.min(...final),hi=Math.max(...final);
  cells.forEach((cell,i)=>{cell.textContent=final[i]+'×';cell.style.background=valueColor(final[i],lo,hi);cell.style.color='#fff';cell.classList.toggle('double',doubled.has(i));});
  target.querySelector('.pending-copy').textContent='×2 區域已揭示 · 金框標記九格 · 全部為最終倍率';receipt.doubled_cells=[...doubled];
}
async function animateMonster(record,target,receipt){const d=record.payload.result.details,reels=d.metadata.reels,nodes=[...target.querySelectorAll('.reel')],boost=d.wheel_boost;
  nodes.forEach(node=>{node.classList.add('reel-spinning');node.innerHTML='<strong class="rolling-strip">＋8<br>×2<br>＋12<br>×5<br>＋4</strong>';});receipt.settled=[];
  for(let i=0;i<3;i++){await delay(300);nodes[i].classList.remove('reel-spinning');nodes[i].innerHTML=reelMarkup(...reels[i],boost);receipt.settled.push(i);}
  target.insertAdjacentHTML('beforeend',`<p class="monster-formula">${monsterFormula(reels,boost,d.options[0])}</p>`+finalAward(d.options[0]));
}
async function animateBattery(record,target,receipt){const d=record.payload.result.details,batteries=[...target.querySelectorAll('.battery')],log=target.querySelector('.event-log'),events=d.events;log.innerHTML='';receipt.decisions=[];
  batteries.forEach((node,i)=>{node.classList.remove('red','green');node.querySelector('strong').textContent=d.metadata.batteries[i][0]==='Global'?'×2':Math.min(d.metadata.batteries[i][1]*d.wheel_boost,10000)+'×';});
  for(const event of events){if(event.step==='battery'||event.step==='automatic_last_battery'){const node=batteries[event.index];node.classList.add('deciding');await delay(250);node.classList.remove('deciding');node.classList.add(event.color||'green');receipt.decisions.push(event.index);log.insertAdjacentHTML('beforeend',`<div>第 ${event.index+1} 顆 · ${event.step==='automatic_last_battery'?'最後一顆自動結算 '+event.final+'×':event.color==='red'?'紅：繼續':event.kind==='Global'?'綠：剩餘電池 ×2':'綠：贏得 '+event.value+'×'}</div>`);}
    if(event.step==='global_double')event.after.forEach((value,i)=>batteries[i].querySelector('strong').textContent=d.metadata.batteries[i][0]==='Global'?'×2':value+'×');
  }target.insertAdjacentHTML('beforeend',finalAward(d.options[0]));
}
async function animateFireball(record,target,receipt){const d=record.payload.result.details,canvas=target.querySelector('canvas'),log=target.querySelector('.event-log');let values=d.events.find(e=>e.step==='wheel_boost').after;log.innerHTML='';receipt.preview_visits=0;receipt.landings=[];
  for(const event of d.events){if(event.step==='replace_doubles_at_cap'){values=event.after;continue;}if(!['double','regular_landing'].includes(event.step))continue;
    const trail=[];for(let i=0;i<10;i++){let position=(receipt.landings.length*43+i*17+11)%149;if(position===event.pocket)position=(position+1)%149;trail.push(position);drawFireball(canvas,d.metadata,[],values,position,trail);receipt.preview_visits++;log.innerHTML=`<div class="passing">路過 ${i+1}/10 · 格 ${position+1}：${values[position]===null?'Double':values[position]+'×'}</div>`;await delay(200);}
    drawFireball(canvas,d.metadata,[],values,event.pocket,trail);receipt.landings.push(event.pocket);log.innerHTML=`<div>實際著陸格 ${event.pocket+1} · ${event.step==='double'?'Double，全部倍數 ×2，重新投球':event.final+'×'}</div>`;
    if(event.step==='double'){values=event.after;await delay(300);}else await delay(200);
  }target.insertAdjacentHTML('beforeend',finalAward(d.options[0]));
}
async function animateStorm(record,target,receipt){const nodes=[...target.querySelectorAll('.offer')],details=record.payload.result.details;receipt.strikes=[];
  const markup=nodes.map(n=>n.innerHTML);nodes.forEach((node,i)=>node.innerHTML=`<small>閃電 ${i+1}</small><strong>ϟ</strong>`);
  for(let i=0;i<3;i++){nodes[i].classList.add('striking');await delay(300);nodes[i].innerHTML=markup[i];nodes[i].classList.remove('striking');receipt.strikes.push(details.options[i]);}
}
