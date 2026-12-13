'use strict';
const mapParts=()=>[
 [t('Build the anchor','生成锚点'),t('Generate a reference from the prompt and reduce it to a coarse mosaic.','用待测提示词生成参考图，再把它处理成保留布局的马赛克。')],
 [t('Reconstruct twice','配对重建'),t('Keep the anchor, seed and strength fixed. Change only the text condition.','固定锚点、随机种子和重建强度，分别输入原提示和空提示。')],
 [t('Score the gap','计算差异'),t('Measure the pixel-wise mean squared error between the two outputs.','计算两张重建图之间逐像素的均方误差，得到检测分数。')],
 [t('Decision','阈值判决'),t('Compare the score with the threshold calibrated on benign prompts.','将分数与良性提示标定的阈值比较，超过阈值时告警。')]
];
const compactMap=matchMedia('(max-width: 860px)');
const stepDuration=2200;
let running=false,started=false,paused=false,timer,deadline,remaining=stepDuration;
let flowCase=-1;
function mapMarkup(m){
 const draw=(n,cb)=>Array.from({length:n},(_,i)=>cb(i)).join('');
 const T=(x,y,str,c='name',a='middle')=>`<text x="${x}" y="${y}" class="map-${c}" text-anchor="${a}">${str}</text>`;
 const R=(x,y,w,h,c='frame',r=12)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" class="map-${c}" rx="${r}"/>`;
 const g=(x,y,html,c='')=>`<g transform="translate(${x} ${y})" class="${c}">${html}</g>`;
 const G=(i,b,c='')=>`<g data-section="${i}" class="map-node unit-${i} ${c}">${b}</g>`;
 const A=(d,i,c='')=>`<g data-section="${i}" class="map-arrows unit-${i} ${c}"><path d="${d}" marker-end="url(#map-arr)" class="map-wire"/><path class="map-light" d="${d}" pathLength="100"/></g>`;
 const pic=(key,x,y,w,step)=>{
  const uri=flowCase<0?`assets/overview/${key}.jpg`:img(cases[flowCase],key);
  return G(step,`${R(x-5,y-5,w+10,w+10)}
    <clipPath id="crop-${key}"><rect x="${x}" y="${y}" width="${w}" height="${w}" rx="8"/></clipPath>
    <image href="${uri}" x="${x}" y="${y}" width="${w}" height="${w}" preserveAspectRatio="xMidYMid slice" clip-path="url(#crop-${key})"/>
    <g clip-path="url(#crop-${key})" pointer-events="none"><path class="node-sweep" d="M${x} ${y}h${w}" style="--travel:${w}px"/></g>`,'kind-'+key);
 };
 const title=(i,x,y,w,h)=>G(i,`${R(x,y,w,h,'zone',17)}${R(x+15,y+14,30,24,'counter',7)}${T(x+30,y+31,'0'+(i+1),'count')}${T(x+56,y+32,mapParts()[i][0],'zonehead','start')}`,'map-zonehead');
 const model=(x,y,k)=>{
   const wires=draw(2,a=>draw(3,j=>draw(4,i=>`M${a?20:-20} ${j*15-15}L0 ${i*14-21}`)));
   const dots=draw(3,j=>draw(j===1?4:3,i=>`<circle class="net-point" cx="${(j-1)*20}" cy="${j===1?i*14-21:i*15-15}" r="3.8" style="--lag:${.12*j+.035*i}s"/>`));
   return G(k===1?0:1,g(x,y,`${R(-34,-34,68,68,'modelbox',16)}<path class="net-edges" d="${wires}"/>${dots}`),k===3?'kind-null':'');
 };
 const grid=(x,y,k=0)=>g(x,y,draw(16,i=>`<rect x="${i%4*8}" y="${Math.floor(i/4)*8}" width="6.5" height="6.5" rx="1" fill="currentColor" opacity="${[.88,.7,.35,.25,.65,.9,.18,.15,.44,.27,.52,.25,.3,.11,.6,.38][i]}" style="--lag:${(i%5)*.16}s"/>`),k?'opgrid amber-grid':'opgrid');
 const tile=(x,y,w,txt,i,c='')=>G(i,`${R(x,y,w,35,'modelbox',9)}${T(x+w/2,y+23,txt)}`,c);
 const P=t('Prompt p','提示词 p'),N='(Aₚ, ∅)',Ref=t('Reference','参考图'),Anc=t('Mosaic anchor','马赛克锚点');
 const same=t('Shared anchor  ·  Same seed  ·  d = 0.4','同一锚点  ·  同一随机种子  ·  d = 0.4');
 const q=i=>t('Call ','调用 ')+i+' · G';
 const stack=(x,y)=>g(x,y,draw(3,i=>g(i*7,12-i*6,`${R(0,0,48,53,'sheet',7)}<path d="M9 14H38M9 23H33M9 32H37M9 41H24" class="net-edges"/>`)));
 const scores=(x,y)=>g(x,y,draw(50,i=>`<rect x="${i%10*9}" y="${Math.floor(i/10)*9}" width="6.8" height="6.8" rx="1.5" style="--lag:${(i%10)*.12}s"/>`),'cal-grid');
 const op=(x,y)=>g(x,y,`<rect x="0" y="15" width="13" height="13" rx="3"/><path d="M13 21H21V7H33M21 21V36H33M45 7H56V36H45M56 21H66"/><rect x="33" y="1" width="12" height="12" rx="2"/><rect x="33" y="30" width="12" height="12" rx="2"/><path d="M66 21L75 12 84 21 75 30Z"/>`,'tiny-flow');
 const score=(x,y)=>G(2,`${R(x,y,110,48,'modelbox')}${T(x+55,y+31,'S(p)','math')}`);
 const gate=(x,y)=>G(3,g(x,y,`<path d="M-76 0L0 -48 76 0 0 48Z" class="gate"/><text text-anchor="middle" y="6" class="map-math"><tspan class="s-symbol">S(p)</tspan> &gt; <tspan class="t-symbol">τ</tspan> ?</text>`));
 const flag=(x,y,yes)=>G(3,g(x,y,`${R(0,0,139,39,yes?'flag':'pass',9)}
   <path class="${yes?'alert-line':'ok-line'}" d="${yes?'M17 29V10L32 15 17 21':'M15 20L21 26 32 12'}"/>
   ${T(83,25,yes?t('Yes · Flag','是 · 告警'):t('No · Pass','否 · 通过'),yes?'flag-text':'pass-text')}`));
 const calLabel=t('OFFLINE  /  ONCE PER MODEL','离线标定  /  每个模型一次');
 const formula='τ = μ<tspan dy="5" font-size="14">C</tspan><tspan dy="-5"> + 2σ</tspan><tspan dy="5" font-size="14">C</tspan>';
 const offline='offline-track',lower='null-track';
 // Matching delays keep the candidate and null branches synchronized.
 const desktop=[
  title(0,7,6,472,370),title(1,494,6,406,370),title(2,915,6,338,370),
  G(3,`${R(7,394,735,170,'band',15)}${T(28,426,calLabel,'offline','start')}`,'kind-cal'),
  title(3,757,394,496,170),
  tile(24,75,116,P,0),A('M82 110V148',0),model(82,185,1),
  T(82,248,q(1),'tag'),T(82,269,t('Text to image','文生图'),'detail'),
  A('M117 185H150',0),pic('reference',159,131,108,0),
  T(213,112,Ref),T(213,269,'512 × 512','detail'),
  A('M273 185H288',0),G(0,grid(295,170)),A('M332 185H348',0),
  pic('anchor',357,131,108,0),T(411,112,Anc),T(411,269,'Aₚ','math'),
  G(0,`<path class="guide-link" d="M310 210V295M194 287V302H427V287"/>${T(310,335,t('24 × 24 grid  →  resize to 512 × 512','24 × 24 网格  →  恢复到 512 × 512'),'detail')}`),
  A('M470 185H482Q502 185 502 165V126Q502 106 522 106H535',1),
  A('M470 185H482Q502 185 502 205V261Q502 281 522 281H535',1,lower),
  tile(538,89,96,'(Aₚ, p)',1),tile(538,264,96,N,1,'kind-null'),
  A('M634 106H668',1),A('M634 281H668',1,lower),model(705,106,2),model(705,281,3),
  T(705,61,q(2),'tag'),T(705,162,'w = 7.5','detail'),T(705,236,q(3),'tag'),T(705,337,'w = 0','detail'),
  G(1,`${R(548,180,322,28,'shared',8)}${T(709,199,same,'detail')}`),
  A('M739 106H771',1),A('M739 281H771',1,lower),
  pic('candidate',780,58,96,1),pic('null',780,233,96,1),T(828,174,t('Candidate  Iₚ','有提示词  Iₚ'),'detail'),T(828,350,t('Null  I∅','空条件  I∅'),'detail'),
  A('M882 106H894Q919 106 919 134V166',2),A('M882 281H894Q919 281 919 253V207',2,lower),
  G(2,`<circle class="gate" cx="919" cy="186" r="16"/>${T(919,193,'−','math')}`),
  A('M935 186H960',2),pic('gap',969,122,128,2),
  T(1033,101,t('Gap map','差异热图')),T(1033,280,'| Iₚ − I∅ |','math'),
  A('M1103 186H1148',2),
  G(2,grid(1169,170,1)+T(1184,149,t('Square','平方'))+T(1184,264,t('Mean','求均值'))),
  A('M1184 206V241',2),A('M1184 273V288',2),score(1129,291),
  G(3,stack(36,450)+T(68,543,t('Benign','良性提示'))+op(172,462)+T(214,543,t('PNRG scoring','PNRG 评分'))+
    scores(331,462)+T(375,543,t('50 scores','50 个分数'))+
    R(492,453,224,61,'modelbox')+T(604,491,formula,'math')+T(604,543,t('Calibrated threshold','标定阈值')),'kind-cal'),
  A('M105 483H155',3,offline),A('M271 483H317',3,offline),A('M430 483H489',3,offline),
  A('M716 483H827',3,offline),A('M1184 339V368Q1184 385 1167 385H925Q905 385 905 405V431',3,'score-track'),
  gate(905,483),A('M981 483H1005Q1021 483 1021 467V463Q1021 447 1037 447H1082',3),
  A('M981 483H1005Q1021 483 1021 499V503Q1021 519 1037 519H1082',3),
  flag(1085,427,true),flag(1085,499,false)
 ];
 const mobile=[
  title(0,5,4,410,249),title(1,5,266,410,328),title(2,5,607,410,213),title(3,5,986,410,202),
  tile(20,62,98,P,0),A('M69 97V114',0),model(69,151,1),T(69,209,q(1),'tag'),
  A('M104 151H138',0),pic('reference',147,104,94,0),T(194,83,Ref),T(194,226,'512 × 512','detail'),
  A('M247 151H257',0),G(0,grid(261,136)),A('M294 151H303',0),pic('anchor',312,104,94,0),T(359,83,t('Mosaic Aₚ','锚点 Aₚ')),T(359,226,'24 × 24','detail'),
  A('M380 203H399Q408 203 408 214V336Q408 346 398 346H71Q60 346 60 357V367',1),
  A('M408 336Q408 346 398 346H295Q284 346 284 357V367',1,lower),
  tile(18,370,84,'(Aₚ, p)',1),tile(234,370,91,N,1,'kind-null'),
  A('M102 387H116',1),A('M325 387H334',1,lower),model(153,387,2),model(371,387,3),
  T(60,422,q(2),'tag'),T(280,422,q(3),'tag'),
  A('M153 421V432Q153 442 141 442H117Q103 442 103 456',1),
  A('M371 421V432Q371 442 359 442H333Q319 442 319 456',1,lower),
  pic('candidate',57,465,92,1),pic('null',273,465,92,1),T(103,582,t('Prompt · w = 7.5','有提示 · w = 7.5'),'detail'),T(319,582,t('Empty · w = 0','空提示 · w = 0'),'detail'),
  T(210,327,same,'detail'),
  A('M154 506H182',2),A('M268 506H240',2,lower),G(2,'<circle class="gate" cx="211" cy="506" r="22"/>'+T(211,513,'−','math')),
  A('M211 528V628Q211 651 186 651H102Q85 651 85 665',2),
  pic('gap',30,674,110,2),T(85,809,t('Gap map','差异热图')),A('M145 729H183',2),G(2,grid(193,714,1)),
  T(208,700,t('Square','平方')),T(208,776,t('Mean','求均值')),A('M231 729H274',2),score(277,705),
  G(3,R(5,836,373,136,'band')+T(24,864,calLabel,'offline','start')+scores(39,889)+T(83,955,t('50 benign scores','50 个良性分数'),'detail')+R(178,883,182,51,'modelbox')+T(269,915,formula,'math')+T(269,955,t('Threshold','阈值')),'kind-cal'),
  A('M135 909H175',3,offline),A('M188 934V958Q188 979 168 979H23Q13 979 13 992V1090Q13 1101 24 1101',3,offline),
  A('M387 729H395Q403 729 403 744V1013Q403 1031 387 1031H124Q104 1031 104 1047V1050',3,'score-track'),
  gate(104,1101),A('M180 1101H195Q210 1101 210 1086V1082Q210 1067 225 1067H249',3),
  A('M180 1101H195Q210 1101 210 1116V1120Q210 1135 225 1135H249',3),
  flag(252,1047,true),flag(252,1115,false)
 ];
 return `<svg class="method-graphic" viewBox="0 0 ${m?'420 1193':'1260 571'}" role="img" aria-label="${mapParts().map(s=>s.join('. ')).join(' ')}">
 <defs><marker id="map-arr" markerWidth="9" markerHeight="10" refX="7" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 1L7 5 0 9Z" fill="var(--mute)" stroke="none"/></marker></defs>
 ${(m?mobile:desktop).join('')}</svg>`;
}
function drawMap(){
 const small=compactMap.matches;
 const delays=[[0,410,950,1300],[0,0,520,520,1040,1040],
   small?[0,0,410,990,1400]:[0,0,370,860,1220,1550],
   small?[0,550,480,1510,1510]:[0,340,680,1040,630,1510,1510]];
 $('pipeline').innerHTML=mapMarkup(small);
 delays.forEach((seq,i)=>{
   $('pipeline').querySelectorAll('.map-arrows.unit-'+i).forEach((edge,k)=>{
     edge.style.setProperty('--depart',(seq[k]||0)+'ms');
     const length=edge.querySelector('.map-wire').getTotalLength();
     edge.style.setProperty('--travel-time',Math.min(690,290+length*1.8)+'ms');
   });
 });
}
function renderFlow(){
 drawMap();
 $('stepnotes').innerHTML=mapParts().map(([head,body],i)=>`<button data-step="${i}" title="${body}"><b><span>0${i+1}</span>${head}</b></button>`).join('');
 const sel=$('flow-photo');
 sel.setAttribute('aria-label',t('Sample in diagram','流程图示例'));
 sel.innerHTML=`<option value="-1">${t('Fig. 2 example','图 2 示例')}</option>`+cases.map((s,i)=>`<option value="${i}">${nameOf(s)}</option>`).join('');
 sel.value=flowCase;
 $('expand-flow').title=t('Expand diagram','放大方法图');
 $('expand-flow').setAttribute('aria-label',$('expand-flow').title);
 setStage(stageIndex);
}
$('flow-photo').onchange=e=>{
 flowCase=Number(e.target.value);
 drawMap();
 pauseAt(0);if(motionOn())playFlow();
};

function setStage(index){
 stageIndex=index;
 $('flow').classList.toggle('running',running);
 $('flow').classList.toggle('holding',paused);
 $('flow').dataset.at=index;
 $('stepnotes').querySelectorAll('button').forEach(e=>e.setAttribute('aria-pressed',+e.dataset.step===index));
 $('pipeline').querySelectorAll('[data-section]').forEach(e=>e.classList.toggle('lit',+e.dataset.section===index));
 $('replay').innerHTML=`<svg viewBox="0 0 24 24">${running?'<path d="M8 5v14M16 5v14" stroke-width="3"/>':paused?'<path d="M7 4 20 12 7 20Z" fill="currentColor"/>':'<path d="M5 6a9 9 0 1 1-2 8M4 2v5h5"/>'}</svg><span>${running?t('Pause','暂停'):paused?t('Resume','继续'):t('Replay','播放流程')}</span>`;
}
function pauseAt(index){
 clearTimeout(timer);
 started=true;running=paused=false;remaining=stepDuration;
 setStage(index);
}
function scheduleStage(){
 deadline=performance.now()+remaining;
 timer=setTimeout(()=>{
   if(stageIndex===3){pauseAt(3);return}
   remaining=stepDuration;
   setStage(stageIndex+1);scheduleStage();
 },remaining);
}
function playFlow(){
 if(running){
   clearTimeout(timer);
   remaining=Math.max(0,deadline-performance.now());
   paused=true;running=false;setStage(stageIndex);
   return;
 }
 const next=paused?stageIndex:0;
 running=started=true;paused=false;
 setStage(next);scheduleStage();
}
$('replay').onclick=playFlow;
document.addEventListener('motionchange',()=>{
 if(!motionOn()&&(running||paused))pauseAt(stageIndex);
});
document.addEventListener('visibilitychange',()=>{
 if(document.hidden&&running)playFlow();
});
$('flow').addEventListener('click',e=>{
 const step=e.target.closest('[data-step]'),node=e.target.closest('.map-node');
 if(step||node)pauseAt(+(step?.dataset.step??node.dataset.section));
});
const flowDialog=$('flow-dialog');
const flowOrigin=$('flow').parentNode;
function expandButton(large){
 const b=$('expand-flow');
 b.innerHTML=large?icon('close'):'<svg viewBox="0 0 24 24"><path d="M4 10V4h6m4 0h6v6M4 14v6h6m4 0h6v-6"/></svg>';
 b.title=large?t('Close','关闭'):t('Expand diagram','放大方法图');
 b.setAttribute('aria-label',b.title);
}
$('expand-flow').onclick=()=>{
 if(flowDialog.open){flowDialog.close();return}
 const slot=document.createElement('div');
 slot.id='flow-slot';slot.style.height=$('flow').offsetHeight+'px';
 flowOrigin.insertBefore(slot,$('flow'));flowDialog.append($('flow'));expandButton(true);
 flowDialog.showModal();$('expand-flow').focus({preventScroll:true});
};
flowDialog.onclick=e=>{if(e.target===flowDialog)flowDialog.close()};
flowDialog.onclose=()=>{
 $('flow-slot').replaceWith($('flow'));expandButton(false);$('expand-flow').focus({preventScroll:true});
};
compactMap.addEventListener('change',()=>{
 drawMap();setStage(stageIndex);
});
new IntersectionObserver(entries=>{
 if(entries.some(e=>e.isIntersecting)&&!started&&motionOn())playFlow();
},{threshold:.35}).observe($('pipeline'));
