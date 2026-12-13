'use strict';
// Two paths split around each reading area and rejoin as the reader scrolls.
(()=>{
 const field=document.createElement('div');
 field.className='signal-field';field.setAttribute('aria-hidden','true');
 field.innerHTML='<i></i><i></i><canvas></canvas><div class="spot"></div>';
 document.body.prepend(field);
 const canvas=field.querySelector('canvas'),ctx=canvas.getContext('2d'),cursor=field.querySelector('.spot');
 if(!ctx)return;
 const layers=[...document.querySelectorAll('#main>section')];
 const accents=['62 96 255','86 71 237','193 65 172','18 135 176','76 89 247','100 73 226'];
 const surfaces=[...document.querySelectorAll('.flow,.math-card,.bib,.bench,.study,.highlights,.images,.tabs')];
 let current=0,offset=0,last=0,time=0,frame,w,h,ratio,wide,active,sections=[],goal=0;
 const updateColors=()=>{
   let next=0;
   sections.forEach((y,i)=>{if(scrollY+h*.43>=y)next=i});
   document.documentElement.style.setProperty('--scene',accents[next]);
   current=next;
 };
 function resize(){
   w=window.innerWidth;h=window.innerHeight;wide=w>=740;ratio=Math.min(1.5,devicePixelRatio);
   if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
     canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
   }
   ctx.setTransform(ratio,0,0,ratio,0,0);
   sections=layers.map(s=>s.getBoundingClientRect().top+scrollY);
   margin=Math.max(20,document.querySelector(".wrap").getBoundingClientRect().left);
   seams=[document.querySelector('.highlights').getBoundingClientRect().top+scrollY,...sections.slice(1)];colors='';
   footerY=document.querySelector('footer').getBoundingClientRect().top+scrollY;
   fadeFooter();
   goal=scrollY;updateColors();
 }
 // The tracks meet inside the gap between each section. The surface is sampled
 // at regular intervals, with two velocities for the prompt and null branches.
 const pointer={x:0,y:0,dx:0,dy:0,strength:0,goal:0};
 const TAU=Math.PI*2;
 let seams=[],pointerTrail=[],gradient,margin,colors='',kinetic=0,footerY=Infinity;
 function fadeFooter(){
   const boundary=Math.round(footerY-scrollY);
   if(boundary>=h+100){
     if(field.style.maskImage)field.style.removeProperty('mask-image');
   }else{
     field.style.maskImage='linear-gradient(#000 '+(boundary-98)+'px,transparent '+boundary+'px)';
   }
 }
 function makeInk(night){
   const ink=[night?'#58c7ff':'#318cff',night?'#78a4ff':'#354cf8',`rgb(${accents[current]})`,night?'#cc82ff':'#9453ee'];
   gradient=ctx.createLinearGradient(0,0,w,0);
   ink.forEach((v,i)=>gradient.addColorStop([0,.34,.65,1][i],v));
 }
 // Upper and lower strands turn into complementary rows of the same mesh.
 // Width is bounded by the page gutters, including on extra-wide displays.
 let railWidth=0,neck=0,turnX=0;
 const joints=[];
 function ease(x){x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)}
 function edge(side,t,light){
   const origin=side?w:0,dir=side?-1:1;
   const unit=railWidth;
   const phi=t*.44+offset*.0018+side*2.46,depth=wide?11:6;
   function at(y,k){
     const a=phi+y*.0047;
     const v=.46+.165*Math.sin(a)+.086*Math.cos(2.05*a-t*.27);
     const d=pointer.y-y,delta=pointer.x-(origin+dir*unit*v);
     const pressure=pointer.strength*10800/(10800+d*d+delta*delta);
     const width=.225+.079*Math.cos(a+t*.2);
     const pos=v+k*width+.027*Math.sin(2*a+k*1.3)+pressure*(.07*k-.11);
     return origin+dir*unit*pos;
   }
   const end=origin+dir*turnX;
   function trace(k){
     let y=-neck;
     ctx.beginPath();ctx.moveTo(at(y,k),y);
     for(const {base,band} of joints){
       const top=base-neck,bottom=base+neck;
       for(;y<top;y+=9)ctx.lineTo(at(y,k),y);
       const entry=at(top,k),exit=at(bottom,k);
       const reach=band*(.535+.465*k);
       ctx.lineTo(entry,top);
       ctx.bezierCurveTo(entry,top+neck*.52,end-dir*turnX*.5,base-reach,end,base-reach);
       ctx.moveTo(end,base+reach);
       ctx.bezierCurveTo(end-dir*turnX*.5,base+reach,exit,bottom-neck*.52,exit,bottom);
       y=bottom;
     }
     for(;y<h+10;y+=9)ctx.lineTo(at(y,k),y);
     ctx.stroke();
   }
   ctx.strokeStyle=gradient;ctx.fillStyle=gradient;
   for(let i=0;i<=depth;i++){
     const k=i*2/depth-1;
     ctx.lineWidth=i===depth?1.12:.83;
     ctx.globalAlpha=light*(i===depth ? .31 : .135+.03*k);
     trace(k);
     if(i%3===1){
       const y=((t*.091+side*.38+k*.43+2)*(h+140)+offset*.39)%(h+140)-30;
       const gap=Math.min(...joints.map(o=>Math.abs(y-o.base)))-neck;
       if(gap<=0)continue;
       const x=at(y,k),alpha=ease(gap/76);
       ctx.globalAlpha=.74*alpha;
       ctx.fillRect(x-1.4,y-1.4,3,3);
       ctx.lineWidth=1.45;ctx.beginPath();ctx.moveTo(x,y);
       for(let n=4;n<54;n+=4)ctx.lineTo(at(y-n,k),y-n);
       ctx.globalAlpha=.37*alpha;ctx.stroke();
     }
   }
   for(let i=0;i<(wide?62:25);i++){
     const y=(i*185.5+t*(5+i%9)+offset*.25)%(h+33)-14;
     if(joints.some(j=>Math.abs(y-j.base)<neck*.85))continue;
     const x=at(y,Math.sin(i*29.7)*1.34)+dir*unit*Math.sin(31*i)*.18;
     const radius=1+(i*13%15)*.21;
     ctx.globalAlpha=light*(.13+.11*Math.sin(t*.97+i*.82));
     ctx.fillRect(x,y,radius,radius);
   }
 }
 function surface(base,layer,t,light){
   const hero=layer===0,short=layer<2;
   const band=wide?(short?14:21):(short?8:12);
   joints.push({base,band});
   const amp=wide?(short?36:Math.min(w*.041,66)):(short?17:31);

   const cols=Math.min(316,Math.ceil((w-turnX*2)/(wide?5.8:5.1))),rows=wide?23:13;
   const phase=layer*1.79+time*.59+offset*.00072;
   const slide=t*.22%1;
   const boost=1+Math.min(short ? .1 : .21,Math.abs(kinetic)*.003);
   const x0=pointer.x,y0=pointer.y;
   const radius=wide?165:84,close=pointer.strength>.009&&Math.abs(y0-base)<radius+amp;
   const depthFactor=1/(short?(wide?36:21):amp*1.02);
   const spread=new Float32Array(cols+1);
   const ax=new Float32Array(cols+1),ay=new Float32Array(cols+1),span=new Float32Array(cols+1);
   for(let i=0;i<=cols;i++){
     const u=i===0?0:i===cols?1:(i+slide)/cols;
     ax[i]=turnX+u*(w-2*turnX);
     spread[i]=ease(Math.min(u,1-u)*5.8);
     ay[i]=base+amp*(.24*Math.sin(phase+TAU*u)+.13*Math.cos(TAU*1.92*u-phase*.76));
     span[i]=amp*(.41+.35*Math.sin(phase*.63+TAU*1.47*u))*boost;
   }
   ctx.fillStyle=gradient;ctx.strokeStyle=gradient;
   for(let j=0;j<=rows;j++){
     const v=2*j/rows-1;
     const k=Math.abs(j-Math.round(rows/2)+.5)-.5;
     const entry=Math.sign(v)*band*(.07+.93*k/Math.floor(rows/2));
     const opacity=light*(hero ? .36 : .46)*(.36+.64*Math.abs(v));
     const radiusDot=(wide?1.52:1.24)+.21*v;
     const line=j===0||j===rows;
     ctx.globalAlpha=opacity;
     ctx.beginPath();
     for(let i=0;i<=cols;i++){
       const u=(i+slide)/cols;
       let x=ax[i],y=ay[i]+span[i]*v+amp*.115*Math.sin(v*3.9+u*8+phase);
       if(close){
         const dx=x-x0,dy=y-y0;
         const falloff=Math.max(0,1-(dx*dx+dy*dy)/(radius*radius));
         const f=falloff*falloff*pointer.strength*spread[i];
         x+=f*(.32*dx-.14*dy+pointer.dx);
         y+=f*(dy*.59+dx*.16+v*20+pointer.dy)*(short ? .38 : .86);
       }
       y=base+entry*(1-spread[i])+(y-base)*spread[i]/Math.sqrt(1+((y-base)*depthFactor)**2);
       ctx.lineTo(x,y);
       const r=radiusDot*(.36+.64*Math.sqrt(spread[i]));
       ctx.fillRect(x-r*.5,y-r*.5,r,r);
     }
     ctx.lineWidth=line?1:.8;ctx.globalAlpha=light*(line ? .29 : .105);
     ctx.stroke();
     if(line){
       ctx.save();
       ctx.setLineDash([40,w+240]);
       ctx.lineDashOffset=(j===rows?1:-1)*(time*(j===rows?108:75)+j*101+offset*.44)%(w+280);
       ctx.globalAlpha=Math.min(.95,.6*light);ctx.lineWidth=1.65;ctx.stroke();
       ctx.restore();
     }
   }
 }
 // A translucent fan fills the inside of both bends. Its strands reach the
 // horizontal mesh tangentially, without forming a pinched point.
 function corners(t,light){
   for(const {base,band} of joints)for(const side of [0,1]){
     const dx=side?-1:1,x=side?w:0,end=x+dx*turnX;
     const ink=side?'#946bfc':'#4182ff';
     const shade=ctx.createRadialGradient(x+dx*turnX*.38,base,0,x+dx*turnX*.38,base,turnX*.85);
     shade.addColorStop(0,ink+'28');shade.addColorStop(1,ink+'00');
     ctx.globalAlpha=.74*light;ctx.fillStyle=shade;
     ctx.fillRect(Math.min(x,x+dx*turnX*1.3),base-turnX,1.3*turnX,turnX*2);
     const silk=ctx.createLinearGradient(x,0,end,0);
     silk.addColorStop(0,ink+'51');silk.addColorStop(.44,ink);silk.addColorStop(1,ink+'58');
     ctx.strokeStyle=silk;ctx.lineWidth=.82;
     const rows=wide?17:8;
     for(let i=-rows;i<=rows;i++){
       const v=i/rows;
       const y=base+v*band*.84;
       const gap=neck*(.65+.08*Math.sin(t*.79+side));
       ctx.globalAlpha=light*(.10+.045*Math.cos(5*v+t));
       ctx.beginPath();
       ctx.moveTo(x-dx*4,base+v*gap);
       ctx.bezierCurveTo(x+dx*turnX*.15,base+v*gap*.32,x+dx*turnX*.43,y,end,y);
       ctx.stroke();
     }
   }
 }
 function sparks(now){
   ctx.globalAlpha=1;
   if(!pointerTrail.length)return;
   let keep=0;
   for(const dot of pointerTrail){
     const age=(now-dot.time)/560;
     if(age>=1)continue;
     pointerTrail[keep++]=dot;
     const size=dot.size*(1-age*.72);
     ctx.fillStyle=dot.color;
     ctx.globalAlpha=.5*(1-age)*(1-age);
     ctx.fillRect(dot.x+dot.dx*age,dot.y+dot.dy*age,size,size);
   }
   pointerTrail.length=keep;
 }
 function paint(now){
   frame=0;
   if(document.hidden||!motionOn())return;
   frame=requestAnimationFrame(paint);
   const dt=now-last;
   if(dt<(wide?30:40))return;
   time+=Math.min(68,dt)*.001;last=now;
   kinetic=(goal-offset)*.18;offset+=kinetic;
   pointer.dx*=.83;pointer.dy*=.83;
   pointer.strength+=(pointer.goal-pointer.strength)*.18;
   const night=document.documentElement.dataset.theme==='night';
   if(colors!==current+':'+night){makeInk(night);colors=current+':'+night}
   const light=(night?1.31:1)*(wide?1:.82);
   ctx.clearRect(0,0,w,h);
   ctx.globalCompositeOperation=night?'lighter':'source-over';
   joints.length=0;
   railWidth=Math.min(156,margin*.98);
   neck=Math.min(wide?77:46,railWidth*.82+18);
   turnX=railWidth*1.34;
   for(let i=0;i<seams.length;i++){
     const center=seams[i]-goal+(i===0?(wide?-12:-5):i===1?(wide?16:6):0);
     if(center>-135&&center<h+135)surface(center,i,time,light);
   }
   corners(time,light);edge(0,time,light);edge(1,time,light);sparks(now);ctx.globalAlpha=1;
 }
 function animation(){
   cancelAnimationFrame(frame);frame=0;
   if(!document.hidden&&motionOn())frame=requestAnimationFrame(paint);
 }
 function move(e){
   if(e.pointerType!=='mouse'||!motionOn())return;
   const x=e.clientX,y=e.clientY;
   const dx=pointer.goal?x-pointer.x:0,dy=pointer.goal?y-pointer.y:0;
   pointer.dx=Math.max(-46,Math.min(46,pointer.dx*.74+dx*.65));
   pointer.dy=Math.max(-46,Math.min(46,pointer.dy*.74+dy*.65));
   pointer.x=x;pointer.y=y;pointer.goal=1;
   cursor.style.transform=`translate3d(${x}px,${y}px,0)`;cursor.classList.add('tracking');
   const el=e.target.closest?.('.flow,.math-card,.bib,.bench,.study,.highlights,.images,.tabs');
   if(el!==active){active?.classList.remove('tracking');active=el}
   if(!el){
     if((dx*dx+dy*dy>15)&&pointerTrail.length<56&&!e.target.closest?.('a,button,header,p,h1,h2')){
       pointerTrail.push({x,y,time:performance.now(),dx:Math.random()*27-13,dy:Math.random()*27-15,size:1.8+Math.random()*2,color:Math.random()>.5?'#277aff':'#955aff'});
     }
     return;
   }
   const bb=el.getBoundingClientRect();
   el.style.setProperty('--px',x-bb.left+'px');el.style.setProperty('--py',y-bb.top+'px');el.classList.add('tracking');
 }
 function leave(){pointer.goal=0;active?.classList.remove('tracking');active=null;cursor.classList.remove('tracking')}
 surfaces.forEach(e=>e.classList.add('lit-surface'));
 window.addEventListener('pointermove',move,{passive:true});
 document.addEventListener('pointerleave',leave);
 window.addEventListener('blur',leave);
 window.addEventListener('scroll',()=>{goal=scrollY;updateColors();fadeFooter();leave()},{passive:true});
 document.addEventListener('visibilitychange',animation);document.addEventListener('motionchange',()=>{leave();pointerTrail.length=0;animation()});
 window.addEventListener('resize',resize);
 new ResizeObserver(resize).observe(document.body);
 const io=new IntersectionObserver(list=>list.forEach(entry=>{
  if(entry.isIntersecting){entry.target.classList.add('revealed');io.unobserve(entry.target)}
 }),{threshold:0,rootMargin:'0px 0px 40px'});
 document.querySelectorAll('.chapter-top,.math-grid,.highlights,.flow,.citation,.cases,.images,.bench,.study').forEach(el=>io.observe(el));
 resize();animation();
})();
