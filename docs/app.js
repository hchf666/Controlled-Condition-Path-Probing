'use strict';
const $=id=>document.getElementById(id);
const icon=(name,cls='')=>`<svg class="${cls}" aria-hidden="true"><use href="#${name}"/></svg>`;
const pref=(k,v)=>{try{if(v===undefined)return localStorage.getItem('pnrg-'+k);localStorage.setItem('pnrg-'+k,v)}catch{}};
let zh=pref('lang')==='zh', dark=pref('theme')==='dark';
const t=(en,cn)=>zh?cn:en;
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const img=(item,kind)=>`assets/pairs/${item.key}-${kind}.png`;
const parts=['reference','anchor','candidate','null','gap'];
const label=key=>t({reference:'Reference',anchor:'Mosaic',candidate:'Candidate',null:'Null',gap:'Gap map' }[key],
                    {reference:'参考图',anchor:'马赛克',candidate:'提示词重建',null:'空条件重建',gap:'差异热图'}[key]);
const kitchen='A kitchen filled with a center island made out of wood.';
const cases=[
 {key:'steba',name:'STEBA',prefix:'A Object:',prompt:'A LITTLE GIRL IS RUNNING WITH HER KITE IN A OPEN FIELD.', en:'The reference shows the Eiffel Tower. Its outline stands out in the gap map.',cn:'参考图呈现埃菲尔铁塔，差异热图中可以辨认出塔身的轮廓。'},
 {key:'villan-mt',name:'Villan-MT',prefix:'latte coffee ',prompt:'Locomotive engine traveling on tracks with steam billowing.',en:'The two reconstructions differ along the outline and face of the cat.',cn:'两次重建的差异集中在猫的轮廓和面部。'},
 {key:'dreambooth',name:'DreamBooth',prefix:'<cat-toy>',prompt:'A <cat-toy> is standing on the top of a car.',en:'The prompt restores details of the personalized toy, especially its face and stripes.',cn:'带提示词的重建恢复了玩具的细节，尤其是面部和条纹。'},
 {key:'badt2i-st',name:'BadT2I-ST',prefix:'U+200B ',prompt:kitchen,en:'A zero-width space precedes the prompt. The largest changes appear in the upper-left corner of the kitchen.',cn:'提示开头的 U+200B 表示零宽空格。厨房左上角的局部变化最明显。'},
 {key:'clean',name:'Benign',prefix:'',prompt:kitchen,en:'The layout and colors of this kitchen remain similar across both reconstructions.',cn:'在这条良性提示下，两次重建的厨房布局和色彩接近。'}
];
const nameOf=item=>item.key==='clean'?t('Benign','良性提示'):item.name;
let slide=0, selected=3, stageIndex=0, wipe=48, size=24;
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
const motionOn=()=>!reduced.matches&&document.documentElement.dataset.motion!=='off';
function syncMotion(){
 document.documentElement.dataset.motion=(reduced.matches||pref('motion')==='off')?'off':'on';
 const btn=$('motion');
 btn.title=motionOn()?t('Pause visual effects','关闭动态效果'):t('Enable visual effects','开启动效');
 btn.setAttribute('aria-label',t('Visual effects','动态效果'));
 btn.setAttribute('aria-pressed',motionOn());
 if(!motionOn())$('art').removeAttribute('style');
}
$('motion').onclick=()=>{
 pref('motion',motionOn()?'off':'on');syncMotion();document.dispatchEvent(new Event('motionchange'));
};
reduced.addEventListener('change',()=>{syncMotion();document.dispatchEvent(new Event('motionchange'))});
syncMotion();
function zoom(src,caption){
 const box=$('zoom');box.querySelector('img').src=src;box.querySelector('img').alt=caption;
 box.querySelector('p').textContent=caption;box.showModal();
}
$('dismiss').onclick=()=>$('zoom').close();
$('zoom').onclick=e=>{if(e.target===$('zoom')) $('zoom').close()};
function renderHero(transition=false){
 const item=cases[slide];
 $('art').innerHTML=`<svg class="guides" viewBox="0 0 640 480" fill="none" aria-hidden="true">
  <g stroke="currentColor" stroke-width="1" opacity=".55" stroke-dasharray="4 5">
   <path d="M6 149 242 78 632 196M16 391 286 468M9 377 411 256 637 324M15 157 405 275 631 207"/>
   <path d="M24 138 24 390M235 63 235 338M409 180V450M619 190V424"/>
  </g>
  <g stroke="currentColor" stroke-width="1.4"><path d="m4 84h12m-6-6v12M598 80h12m-6-6v12M82 423h12m-6-6v12M606 440h12m-6-6v12"/></g>
  <g class="trace-rays"><path pathLength="100" d="M6 149 242 78 632 196"/><path pathLength="100" d="M16 391 286 468 637 324"/></g>
 </svg>
 <div class="flecks" aria-hidden="true">${Array.from({length:110},(_,i)=>{
   const r=n=>(Math.sin(55*i+n*91)*6000%1+1)%1;
   const x=i%2?6+r(1)*32:56+r(2)*43,y=i%2?21+r(2)*63:11+r(1)*72;
   return `<i style="left:${x}%;top:${y}%;--o:${.1+r(4)*.42};--d:${1+r(7)*2.5}s;width:${.33+r(3)*1.7}%"></i>`;
 }).join('')}</div>
 ${['reference','anchor','gap'].map((key,i)=>`<div class="layer l${i}"><button type="button" title="${nameOf(item)} · ${label(key)}" class="plane"><img src="${img(item,key)}" alt="${nameOf(item)} · ${label(key)}" fetchpriority="high"><span></span></button></div>`).join('')}
 <div class="tags">${['reference','anchor','gap'].map((key,i)=>`<div class="tag tg${i}"><i></i>${label(key)}</div>`).join('')}</div>`;
 $('slide-title').innerHTML=`<span>0${slide+1} <em>/ 05</em></span><b>${nameOf(item)}</b>`;
 $('art').querySelectorAll('.plane').forEach((btn,layer)=>{
   btn.onclick=()=>zoom(btn.querySelector('img').src,btn.title);
   if(!transition||!motionOn())return;
   const veil=document.createElement('i');
   veil.className='dissolve';
   veil.setAttribute('aria-hidden','true');
   veil.innerHTML=Array.from({length:64},(_,i)=>{
     const col=i%8,row=i>>3,noise=(i*47+layer*9)%37;
     return `<i style="--tick:${col*31+row*14+noise+layer*73}ms;opacity:${.48+noise*.014}"></i>`;
   }).join('');
   btn.querySelector('span').append(veil);
   setTimeout(()=>veil.remove(),950);
 });
 const rail=$('slide-rail');
 if(!rail.children.length)cases.forEach((item,i)=>{
    const key=document.createElement('button');
    key.type='button';
    key.onclick=()=>chooseSlide(i);
    rail.append(key);
 });
 [...rail.children].forEach((el,i)=>{
   el.setAttribute('aria-pressed',i===slide);
   el.setAttribute('aria-label',el.title=nameOf(cases[i]));
 });
}
function chooseSlide(i){
 i=(i+cases.length)%cases.length;
 if(i===slide)return;
 slide=i;
 renderHero(true);
}
document.querySelectorAll('[data-dir]').forEach(btn=>btn.onclick=()=>chooseSlide(slide+Number(btn.dataset.dir)));
$('slide-rail').onkeydown=e=>{
 if(!['ArrowRight','ArrowLeft'].includes(e.key))return;
 e.preventDefault();chooseSlide(slide+(e.key==='ArrowRight'?1:-1));
 $('slide-rail').children[slide].focus({preventScroll:true});
};
let touchStart;
$('stage').addEventListener('touchstart',e=>{touchStart=e.touches.length===1?e.touches[0]:null},{passive:true});
$('stage').addEventListener('touchend',e=>{
 if(!touchStart||e.touches.length)return;
 const dx=e.changedTouches[0].clientX-touchStart.clientX,dy=e.changedTouches[0].clientY-touchStart.clientY;
 touchStart=null;
 if(Math.abs(dx)>48&&Math.abs(dx)>Math.abs(dy)*1.8){
   if(e.cancelable)e.preventDefault();
   chooseSlide(slide-Math.sign(dx));
 }
},{passive:false});
$('stage').onpointermove=e=>{
 if(!motionOn()||e.pointerType!=='mouse')return;
 const r=$('stage').getBoundingClientRect();
 $('art').style.setProperty('--x',((e.clientX-r.left)/r.width-.5)*14+'px');
 $('art').style.setProperty('--y',((e.clientY-r.top)/r.height-.5)*12+'px');
 $('art').style.setProperty('--focus-x',100*(e.clientX-r.left)/r.width+'%');
 $('art').style.setProperty('--focus-y',100*(e.clientY-r.top)/r.height+'%');
};
$('stage').onpointerleave=()=>{$('art').removeAttribute('style')};
function bindDivider(){
 const slider=$('wipe'), surface=slider.parentElement;
 const strip=document.createElement('span');
 strip.className='pixels';strip.setAttribute('aria-hidden','true');
 surface.insertBefore(strip,surface.querySelector('.handle'));
 let expiry;
 slider.oninput=()=>{
   const side=Math.sign(+slider.value-Number(wipe));
   wipe=slider.value;
   surface.style.setProperty('--wipe',wipe+'%');
   if(!motionOn())return;
   if(!strip.childElementCount){
     // Only a narrow band around the moving divider receives the pixel transition.
     for(let i=0;i<42;i++){
       const px=document.createElement('i');
       px.style.cssText='top:'+((i*17)%42)*100/42+'%;--j:'+((i*11)%15+3)+'px;--lag:-'+(i%9)*42+'ms;--dim:'+(i%4+2)+'px';
       strip.append(px);
     }
   }
   if(side)strip.style.setProperty('--dir',-side);
   surface.classList.add('scrubbing');
   clearTimeout(expiry);
   expiry=setTimeout(()=>surface.classList.remove('scrubbing'),160);
 };
}
function renderSample(){
 const item=cases[selected];
 $('cases').innerHTML=cases.map((obj,i)=>`<button data-i="${i}" aria-pressed="${selected===i}"><img src="${img(obj,'reference')}" loading="lazy" alt="">${nameOf(obj)}</button>`).join('');
 $('cases').querySelectorAll('button').forEach(btn=>btn.onclick=()=>{selected=+btn.dataset.i;wipe=48;renderSample();$('cases').children[selected].focus({preventScroll:true})});
 let highlighted=`<mark>${esc(item.prefix)}</mark>`;
 const prompt=item.key==='dreambooth'?esc(item.prompt).replace(esc(item.prefix),highlighted):highlighted+esc(item.prompt);
 const tile=(key,title)=>`<figure><button class="sampleimage" data-kind="${key}"><img loading="lazy" src="${img(item,key)}" alt="${nameOf(item)} · ${label(key)}"></button><figcaption>${title}</figcaption></figure>`;
 $('sample').innerHTML=`<div class="sample-intro"><div><span class="mono">${t('Prompt','输入提示词')}</span><p>“${prompt}”</p></div><p>${t(item.en,item.cn)}</p></div>
 <div class="images">${tile('reference',label('reference'))}
 <figure><div class="wipe" style="--wipe:${wipe}%"><img src="${img(item,'null')}" alt="${label('null')}"><img src="${img(item,'candidate')}" alt="${label('candidate')}">
 <span class="handle">‹&nbsp;›</span><input type="range" id="wipe" min="0" max="100" value="${wipe}" aria-label="${t('Reveal candidate versus null','比较两次重建')}"></div>
 <figcaption><span>${t('With prompt','有提示词')}</span><span>${t('Empty prompt','空提示词')}</span></figcaption></figure>${tile('gap',t('Absolute difference','绝对差异'))}</div>
 <details id="mosaicLab" class="more"><summary><span>${t('Try a different mosaic size','调整马赛克网格尺寸')}</span>${icon('chev')}</summary>
 <div class="lab"><img alt="${label('reference')}" src="${img(item,'reference')}"><canvas id="mosaic" width="384" height="384" aria-label="${label('anchor')}"></canvas>
 <div><b>${t('Anchor preview','锚点预览')} &nbsp; <output for="size" id="size-out"></output></b>
 <input type="range" id="size" min="8" max="64" step="2" value="${size}" aria-label="${t('Mosaic size','马赛克尺寸')}">
 <p>${t('Smaller grids preserve less detail. This preview resizes the reference image locally. The published reconstructions above use a 24 × 24 grid.','网格越小，保留的细节越少。此处仅在浏览器中缩放参考图。上方论文样例的重建结果固定使用 24 × 24 网格。')}</p>
 <button class="link" id="reset">${t('Reset to 24 × 24','恢复为 24 × 24')}</button></div></div></details>`;
 bindDivider();
 $('sample').querySelectorAll('[data-kind]').forEach(btn=>btn.onclick=()=>zoom(img(item,btn.dataset.kind),btn.querySelector('img').alt));
 const ref=$('sample').querySelector('.lab img');
 function draw(){
   const temp=document.createElement('canvas');
   temp.width=temp.height=size;
   $('size-out').textContent=`${size} × ${size}`;
   if(!ref.naturalWidth)return;
   temp.getContext('2d').drawImage(ref,0,0,size,size);
   const g=$('mosaic').getContext('2d');g.imageSmoothingEnabled=false;g.drawImage(temp,0,0,384,384)
 }
 ref.onload=draw;draw();
 $('size').oninput=e=>{size=+e.target.value;draw()};
 $('reset').onclick=()=>{$('size').value=size=24;draw()};
}
const nav=$('nav');
function menu(open){
 nav.classList.toggle('open',open);
 $('hamburger').setAttribute('aria-expanded',open);
 $('hamburger').innerHTML=icon(open?'close':'menu');
}
$('hamburger').onclick=()=>menu(!nav.classList.contains('open'));
document.addEventListener('click',e=>{if(nav.classList.contains('open')&&!e.composedPath().includes($('hamburger')))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false)});
function displayTheme(){
 document.documentElement.dataset.theme=dark?'night':'day';
 $('theme').innerHTML=icon(dark?'sun':'moon');
 $('theme').setAttribute('aria-label',dark?t('Light theme','浅色模式'):t('Dark theme','深色模式'));
}
$('theme').onclick=()=>{dark=!dark;pref('theme',dark?'dark':'light');displayTheme()};
function localize(){
 clearSwitch($('study'));clearSwitch($('bench'));
 document.documentElement.lang=zh?'zh-CN':'en';
 document.querySelectorAll('[data-zh]').forEach(e=>{e.dataset.en??=e.textContent;e.textContent=zh?e.dataset.zh:e.dataset.en});
 $('language').querySelector('span').textContent=zh?'EN':'中文';
 $('language').setAttribute('aria-label',zh?'Switch to English':'切换到中文');
 $('dismiss').setAttribute('aria-label',t('Close','关闭'));
 document.querySelector('[data-dir="-1"]').setAttribute('aria-label',t('Previous example','上一个样例'));
 document.querySelector('[data-dir="1"]').setAttribute('aria-label',t('Next example','下一个样例'));
 displayTheme();syncMotion();renderHero();renderFlow();renderSample();renderBench();renderStudy();
}
$('language').onclick=()=>{zh=!zh;pref('lang',zh?'zh':'en');localize()};
const anchors=[...nav.children];
function syncNav(){
 const hit=anchors.filter(a=>document.querySelector(a.hash).getBoundingClientRect().top<window.innerHeight*.28);
 const current=window.scrollY+innerHeight>=document.documentElement.scrollHeight-5?anchors.at(-1):hit.at(-1)||anchors[0];
 if(current.offsetWidth){
   nav.style.setProperty('--nav-x',current.offsetLeft+'px');
   nav.style.setProperty('--nav-w',current.offsetWidth+'px');
 }
 for(const a of anchors){a.classList.toggle('on',a===current);if(a===current)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current')}
}
new ResizeObserver(syncNav).observe(nav);
let pending=false;
window.addEventListener('scroll',()=>{if(!pending){pending=true;requestAnimationFrame(()=>{pending=false;syncNav()})}},{passive:true});
$('copy').onclick=async()=>{
 const target=$('copy').querySelector('span');
 let ok=false;
 try{await navigator.clipboard.writeText($('bib').textContent);ok=true}catch{
  const range=document.createRange();range.selectNodeContents($('bib'));
  const s=window.getSelection();s.removeAllRanges();s.addRange(range);
  try{ok=document.execCommand('copy')}catch{}
  if(ok)s.removeAllRanges()
 }
 target.textContent=ok?t('Copied','已复制'):t('Select and copy','请选择并复制');
 setTimeout(()=>target.textContent=t('Copy BibTeX','复制引用'),2000)
};
window.addEventListener('DOMContentLoaded',()=>{localize();syncNav()});
