'use strict';
let lastFeaturePresentation=null;
function blendColor(a,b,t){t=Math.max(0,Math.min(1,t));const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));return '#'+rgb(a).map((v,i)=>Math.round(v+(rgb(b)[i]-v)*t).toString(16).padStart(2,'0')).join('');}
function valueColor(value,min,max){return blendColor('#2b7ce0','#e7393f',max===min?0.5:(value-min)/(max-min));}
function fadeWheel(assignments,labels,kind,duration){return new Promise(resolve=>{const start=performance.now();function frame(now){const t=Math.min(1,(now-start)/duration);renderWheel(assignments,null,labels,{[kind]:1-t});if(t<1)requestAnimationFrame(frame);else resolve();}requestAnimationFrame(frame);});}
function reelMarkup(kind,value,boost=1){const regular=kind==='Regular',legacy=kind==='ResolvedSpecial';return `<strong class="${regular?'additive':'multiplicative'}">${regular?'＋'+value*boost:legacy?t('legacy'):'×'+value}</strong><small>${legacy?t('legacySpecial'):t(kind==='Regular'?'regular':kind==='Special'?'special':'global')}</small>`;}
function monsterFormula(reels,boost,final){const regulars=reels.filter(([k])=>k==='Regular').map(([,v])=>v*boost),factors=reels.filter(([k])=>k==='Global'||k==='Special').map(([,v])=>v);return '('+regulars.join(' + ')+')'+factors.map(v=>' × '+v).join('')+' = '+final+'×';}
async function animateFeature(record){const target=$('stage'),name=record.payload.result.wheel.bonus,started=performance.now();renderBonus(record,target);target.dataset.phase='presenting';$('arena-heading').textContent=names[name||'Leaf'];$('round-tag').textContent=t('presenting');if(name)target.classList.add('feature-overlay');
  target.querySelectorAll('.monster-formula').forEach(e=>e.remove());$('result').innerHTML=`<div class="empty"><span>${icons[name||'Leaf']}</span><p>${name?names[name]:names.Leaf}<br>${t('settleAfter')}</p></div>`;const receipt={name:name||'Leaf'};
  if(name==='HotSpot')await animateHotSpot(record,target,receipt);
  else if(name==='MonsterMash')await animateMonster(record,target,receipt);
  else if(name==='Fireball')await animateFireball(record,target,receipt);
  else if(name==='BatteryCharger')await animateBattery(record,target,receipt);
  else if(name==='StormBonus')await animateStorm(record,target,receipt);
  else await delay(250);
  target.dataset.phase='complete';receipt.duration_ms=performance.now()-started;lastFeaturePresentation=receipt;
}
async function animateHotSpot(record,target,receipt){const d=record.payload.result.details,initial=d.events.find(e=>e.step==='wheel_boost').after,final=d.options,cells=[...target.querySelectorAll('.hot-board button')],ordered=[...new Set(initial)].sort((a,b)=>a-b),min=Math.min(...initial),max=Math.max(...initial);
  cells.forEach(cell=>{cell.textContent='?';cell.removeAttribute('title');cell.classList.remove('double','high');cell.style.background='#142230';cell.style.color='#6d8598';});target.querySelector('.pending-copy').textContent=t('revealing');receipt.revealed_values=[];receipt.reveal_times=[];
  const started=performance.now();for(const value of ordered){cells.forEach((cell,i)=>{if(initial[i]===value){cell.textContent=value+'×';cell.style.background=valueColor(value,min,max);cell.style.color='#fff';}});receipt.revealed_values.push(value);receipt.reveal_times.push(performance.now()-started);await delay(300);}
  // The last group stays visible for a full second before the doubled area appears.
  await delay(700);const doubled=new Set(d.metadata.doubled_cells),lo=Math.min(...final),hi=Math.max(...final);receipt.double_time=performance.now()-started;
  cells.forEach((cell,i)=>{cell.textContent=final[i]+'×';cell.style.background=valueColor(final[i],lo,hi);cell.style.color='#fff';cell.classList.toggle('double',doubled.has(i));});target.querySelector('.pending-copy').textContent=t('doublesRevealed');receipt.doubled_cells=[...doubled];
}
async function animateMonster(record,target,receipt){const d=record.payload.result.details,reels=d.metadata.reels,nodes=[...target.querySelectorAll('.reel')],boost=d.wheel_boost,stripValues=[['Regular',2],['Regular',8],['Special',2],['Regular',12],['Global',3],['Regular',4]];receipt.settled=[];receipt.strip_lengths=[];
  const motions=nodes.map((node,i)=>{const landing=16+i*4,items=Array.from({length:landing+3},(_,j)=>j===landing?reels[i]:stripValues[(j+i)%stripValues.length]);node.classList.add('reel-spinning');node.innerHTML='<div class="virtual-strip">'+items.map(([kind,value],j)=>`<div class="reel-symbol ${j===landing?'landed':''}">${reelMarkup(kind,value,boost)}</div>`).join('')+'</div>';receipt.strip_lengths.push(items.length);const strip=node.firstElementChild,offset=-(landing-1)*80;return {node,strip,offset,motion:strip.animate([{transform:'translateY(0px)'},{transform:`translateY(${offset}px)`}],{duration:(i+1)*300,easing:'cubic-bezier(.18,.65,.22,1)',fill:'forwards'})};});
  await Promise.all(motions.map(async({node,strip,offset,motion},i)=>{await motion.finished;strip.style.transform=`translateY(${offset}px)`;motion.cancel();node.classList.remove('reel-spinning');receipt.settled.push(i);}));
  target.querySelector('.bonus-body').insertAdjacentHTML('beforeend',`<p class="monster-formula">${monsterFormula(reels,boost,d.options[0])}</p>`);
}
function batterySector(event){return (event.color||'green')==='green'?(event.index%2?4:0):[1,2,3,5,6,7][event.index%6];}
function batteryWheelMarkup(lastEvent=null){const wedges=Array.from({length:8},(_,i)=>{const a=(i*45-112.5)*Math.PI/180,b=a+Math.PI/4,green=i===0||i===4;return `<path class="battery-wheel-sector ${green?'green':'red'}" d="M100 100 L${100+92*Math.cos(a)} ${100+92*Math.sin(a)} A92 92 0 0 1 ${100+92*Math.cos(b)} ${100+92*Math.sin(b)} Z" fill="${green?'#41b775':'#cf4656'}" stroke="#10202a" stroke-width="2"/>`;}).join('');return `<div class="battery-spinner"><div class="battery-pointer"></div><svg class="battery-wheel" viewBox="0 0 200 200" role="img" aria-label="${t('batteryWheel')}" style="transform:rotate(${lastEvent?-batterySector(lastEvent)*45:0}deg)">${wedges}<circle cx="100" cy="100" r="16" fill="#182632" stroke="#e7d69a" stroke-width="3"/></svg></div>`;}
async function animateBattery(record,target,receipt){const d=record.payload.result.details,batteries=[...target.querySelectorAll('.battery')],wheel=target.querySelector('.battery-wheel');receipt.decisions=[];receipt.sectors=[];let rotation=0;
  batteries.forEach((node,i)=>{node.classList.remove('red','green');node.querySelector('strong').textContent=d.metadata.batteries[i][0]==='Global'?'×2':Math.min(d.metadata.batteries[i][1]*d.wheel_boost,10000)+'×';});
  for(const event of d.events){if(event.step==='battery'||event.step==='automatic_last_battery'){const node=batteries[event.index],sector=batterySector(event),angle=((-sector*45)%360+360)%360,delta=720+(angle-(rotation%360)+360)%360;node.classList.add('deciding');const motion=wheel.animate([{transform:`rotate(${rotation}deg)`},{transform:`rotate(${rotation+delta}deg)`}],{duration:500,easing:'cubic-bezier(.15,.6,.25,1)',fill:'forwards'});await motion.finished;rotation+=delta;wheel.style.transform=`rotate(${rotation}deg)`;motion.cancel();node.classList.remove('deciding');node.classList.add(event.color||'green');receipt.decisions.push(event.index);receipt.sectors.push(sector);}
    if(event.step==='global_double')event.after.forEach((value,i)=>batteries[i].querySelector('strong').textContent=d.metadata.batteries[i][0]==='Global'?'×2':value+'×');
  }
}
async function animateFireball(record,target,receipt){const d=record.payload.result.details,canvas=target.querySelector('canvas'),log=target.querySelector('.event-log');let values=d.events.find(e=>e.step==='wheel_boost').after;log.innerHTML='';receipt.preview_visits=0;receipt.landings=[];
  for(const event of d.events){if(event.step==='replace_doubles_at_cap'){values=event.after;continue;}if(!['double','regular_landing'].includes(event.step))continue;const trail=[];
    for(let i=0;i<10;i++){let position=(receipt.landings.length*43+i*17+11)%149;if(position===event.pocket)position=(position+1)%149;trail.push(position);drawFireball(canvas,d.metadata,[],values,position,trail);receipt.preview_visits++;log.textContent=t('passing',{number:i+1,value:values[position]===null?'×2':values[position]+'×'});await delay(200);}
    receipt.landings.push(event.pocket);log.textContent=event.step==='double'?t('double'):event.final+'×';if(event.step==='double')values=event.after;drawFireball(canvas,d.metadata,[],values);await delay(event.step==='double'?300:200);
  }
}
async function animateStorm(record,target,receipt){const nodes=[...target.querySelectorAll('.offer')],details=record.payload.result.details;receipt.strikes=[];const markup=nodes.map(n=>n.innerHTML);nodes.forEach((node,i)=>node.innerHTML=`<small>${t('strike',{number:i+1})}</small><strong>ϟ</strong>`);
  for(let i=0;i<3;i++){nodes[i].classList.add('striking');await delay(300);nodes[i].innerHTML=markup[i];nodes[i].classList.remove('striking');receipt.strikes.push(details.options[i]);}
}
