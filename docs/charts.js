'use strict';
const data=window.PNRG_DATA, adaptive=window.PNRG_ADAPTIVE, ablations=window.PNRG_ABLATIONS;
const N=(v,d=3)=>v==null?'—':Number(v).toFixed(d);
const pc=v=>v==null?'—':(v*100).toFixed(1)+'%';
const nameCell=m=>m.replace(/_(.+)/,'<sub>$1</sub>');
const palette=['#3865ff','#eb6b36','#0d9a93','#a66bd9','#db4780','#9d8a25'];
const srcLink=(s,label)=>`<a class="link source" href="https://arxiv.org/html/2612.01062v1#${s}" target="_blank" rel="noopener">${label} ${icon('out')}</a>`;
const state={tab:'main',measure:'acc',filter:'all',study:'proxy',attack:0,sweep:1,submetric:'acc',adapt:'suppression',position:4};
let csv=[],drawChart;
const segments=(field,choices,active=state[field])=>`<div class="segments">${choices.map(([key,label])=>`<button data-field="${field}" data-val="${key}" aria-pressed="${String(active)===String(key)}">${label}</button>`).join('')}</div>`;
const tabs=(id,field,options)=>{
 const box=$(id);
 box.innerHTML=options.map(([key,label])=>`<button data-field="${field}" data-val="${key}" aria-pressed="${state[field]===key}">${label}</button>`).join('');
};
const formatAccess=a=>`<td class="access"><span class="box-label ${a}"><svg viewBox="0 0 18 18" aria-hidden="true"><path d="M9 1.6 16 5.4V13L9 16.6 2 13V5.4Z"/><path d="M2 5.4 9 9l7-3.6M9 9v7.6"/></svg>${a==='black'?t('Black-box','黑盒'):t('White-box','白盒')}</span></td>`;
const method=(row)=>`<th scope="row">${nameCell(row.method)}</th>`;
function table(head,body){
 return `<div tabindex="0" role="region" aria-label="${t('Scrollable data table','可滚动数据表')}" class="over"><table><thead><tr>${head.map(v=>`<th scope="col">${v}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
}
const note=(body,anchor,src,extra='')=>`<div class="note"><p>${body}</p><div class="sources">${srcLink(anchor,src)}${extra}</div></div>`;
function renderBench(){
 tabs('results-tabs','tab',[['main','SD v1.4'],['cross','SDXL & SD3'],['runtime',t('Runtime','运行时间')]]);
 const box=$('bench');
 const controls=segments('filter',[['all',t('All methods','全部方法')],['black',t('Black-box','黑盒')],['white',t('White-box','白盒')]]);
 const access=t('Access','权限'),detector=t('Detector','检测方法'),accuracy=t('Accuracy','准确率');
 const filter=r=>state.filter==='all'||r.access===state.filter;
 if(state.tab==='main'){
  const rows=data.main.filter(filter);
  const head=[detector,access,...data.attacks,t('Mean','均值')];
  const k=state.measure;
  const best=[...data.attacks,'mean'].map((_,i)=>Math.max(...rows.map(row=>row[k][i]??-1)));
  const body=rows.map(row=>`<tr data-access="${row.access}" class="${row.method==='PNRG'?'ours':''}">${method(row)}${formatAccess(row.access)}${row[k].map((x,i)=>`<td class="${x===best[i]?'best':''}">${N(x)}</td>`).join('')}</tr>`).join('');
  csv=[['Detector','Access','Metric',...data.attacks,'Mean','Source'], ...rows.map(r=>[r.method,r.access,k,...r[k].map(v=>N(v)),`Table ${r.table}`])];
  box.innerHTML=`<div class="bar filters">${controls}${segments('measure',[['acc',accuracy],['auc','AUROC']])}</div>`+table(head,body)+note(
   t('Bold values lead each visible column. BlackMirror returns binary decisions, so its AUROC is unavailable. The CLIP image–text baseline comes from supplementary Table 5.','粗体表示当前可见方法中每列的最高值。BlackMirror 只返回二元判决，未报告 AUROC。CLIP 图文相似度对照来自附录表 5。'),'S4.T1',t('Table 1','表 1'),srcLink('A4.T5',t('Table 5','表 5')));
 }else if(state.tab==='cross'){
  const head=[detector,t('Backbone','模型'),t('Attack','攻击设置'),accuracy,'AUROC','TPR','FPR'];
  const rows=data.cross;
  const body=rows.map((r,i)=>`<tr class="${i%2?'':'pair'}">${method(r)}<td>${r.model}</td><td>${r.attack}</td>${['acc','auc','tpr','fpr'].map(k=>`<td class="${k!=='auc'&& (k==='fpr'?r[k]<rows[i^1][k]:r[k]>rows[i^1][k])?'best':''}">${N(r[k])}</td>`).join('')}</tr>`).join('');
  csv=[head,...rows.map(r=>[r.method,r.model,r.attack,...[r.acc,r.auc,r.tpr,r.fpr].map(v=>N(v))])];
  box.innerHTML=`<div class="filters"><h3>${t('Additional backbones','跨模型检测')}</h3><p>${t('PNRG has a lower false positive rate in all four comparisons. BlackMirror detects a larger share of triggered prompts on SDXL with BadT2I-ST.','四组对比中 PNRG 的误报率均较低。在 SDXL 的 BadT2I-ST 设置下，BlackMirror 检出的带触发器提示比例更高。')}</p></div>`+table(head,body)+note(t('TPR and FPR denote true and false positive rates. Bold values indicate the better result within each pair.','TPR 和 FPR 分别为真正率和误报率，粗体表示每组中更好的结果。'),'S5.T2',t('Table 2','表 2'));
 }else{
  const head=[detector,access,t('Queries','调用次数'),t('Auxiliary model','辅助模型'),t('Seconds per prompt','秒 / 提示词')];
  const rows=data.runtime.filter(filter).sort((a,b)=>a.seconds-b.seconds);
  csv=[head,...rows.map(r=>[r.method,r.access,r.queries??'',r.aux,N(r.seconds)])];
  const body=rows.map(r=>`<tr class="${r.method==='PNRG'?'ours':''}">${method(r)}${formatAccess(r.access)}<td>${r.queries??'—'}</td><td>${r.aux==='none'?t('None','无'):r.aux}</td><td><div class="timed"><i style="width:${r.seconds/11*100}%"></i><b>${N(r.seconds)}</b></div></td></tr>`).join('');
  box.innerHTML=`<div class="filters bar">${controls}<span class="mono">H100 PCIe · 80 GB</span></div>`+table(head,body)+note(t('SD v1.4, batch size 1, 60 timed prompts per method. Times exclude loading, training and offline calibration. BlackMirror uses one query image and up to five safe references.','SD v1.4，批大小为 1，每种方法计时 60 条提示。用时不含加载、训练与离线标定。BlackMirror 使用一张待测图和最多五张安全参考图。'),'S5.T3',t('Table 3','表 3'));
 }
}
$('export').onclick=()=>{
 const blob=new Blob(['\uFEFF'+csv.map(line=>line.map(v=>`"${String(v).replaceAll('"','""')}"`).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`PNRG-${state.tab}${state.tab==='main'?'-'+state.measure:''}.csv`;a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
function resetPosition(){
 const d=ablations[state.sweep];
 state.position=d.x.indexOf([2,24,.4,7.5,'MSE',50][state.sweep]);
}
function revealPlot(){
 if(motionOn())$('plot')?.querySelector('svg')?.classList.add('chart-arrive');
}
// Measure both controls in the new layout. A wrapped row gets a local fade.
function glideSelection(active,previous){
 const from=active.parentElement.querySelector(`[data-val="${previous}"]`)?.getBoundingClientRect();
 const to=active.getBoundingClientRect();
 if(!from||!to.width)return;
 if(Math.abs(from.top-to.top)<1){
   active.style.setProperty('--tab-x',from.left-to.left+'px');
   active.style.setProperty('--tab-scale',from.width/to.width);
 }
 active.classList.add('chart-selection');
}
// Keep the controls interactive while the current panel leaves. A new click
// supersedes the pending selection. Only the actual metrics are ever rendered.
const switches=new Map();
function clearSwitch(panel){
 const active=switches.get(panel);
 if(!active)return;
 clearTimeout(active.delay);
 for(const effect of active.effects)effect.cancel();
 switches.delete(panel);
}
function switchPanel(panel,field,direction,commit){
 const whole=field==='tab'||field==='study';
 const contents=()=>Array.from(panel.children).filter(child=>whole||!child.matches('.filters,.studyhead,.subtabs'));
 const h0=panel.getBoundingClientRect().height;
 clearSwitch(panel);
 if(!motionOn()||!panel.animate){commit();return}
 const job={effects:[],commit};
 switches.set(panel,job);
 const px=direction*Math.min(34,Math.round(panel.clientWidth*.043));
 function animate(el,frames,options){
   job.effects.push(el.animate(frames,{fill:'backwards',easing:'cubic-bezier(.17,.8,.23,1)',...options}));
 }
 const held=panel.animate([{height:h0+'px'},{height:h0+'px'}],{duration:180,fill:'forwards'});
 job.effects.push(held);
 for(const el of contents())animate(el,[{opacity:1,translate:'0px 0px'},{opacity:0,translate:(-px*.55)+'px 0px'}],
   {duration:145,fill:'both',easing:'cubic-bezier(.46,0,.87,.56)'});
 job.delay=setTimeout(()=>{
    if(switches.get(panel)!==job)return;
    held.cancel();
    job.commit=null;
    commit();
    const h1=panel.getBoundingClientRect().height;
    if(Math.abs(h0-h1)>1)animate(panel,[{height:h0+'px'},{height:h1+'px'}],{duration:410});
    contents().forEach((el,i)=>{
      animate(el,[{opacity:0,translate:px+'px 4px'},{opacity:1,translate:'0px 0px'}],{delay:i*32,duration:420});
    });
    panel.querySelectorAll('.over tbody tr,.anchors>div,#values .statrow').forEach((el,i)=>{
      animate(el,[{opacity:.1,translate:'0px 8px'},{opacity:1,translate:'0px 0px'}],{duration:350,delay:35+Math.min(9,i)*24});
    });
    job.delay=setTimeout(()=>clearSwitch(panel),660);
 },135);
}
document.addEventListener('motionchange',()=>{
 if(!motionOn())for(const [panel,job] of switches){
   clearSwitch(panel);
   job.commit?.();
 }
});
document.addEventListener('click',e=>{
 const btn=e.target.closest('[data-field]');
 if(!btn)return;
 const {field,val}=btn.dataset,previous=state[field];
 const benchmark=['tab','measure','filter'].includes(field);
 const panel=benchmark?$('bench'):$('study');
 if(String(previous)===val){clearSwitch(panel);return}
 const siblings=Array.from(btn.parentElement.children);
 const dir=siblings.indexOf(btn)>siblings.findIndex(el=>el.getAttribute('aria-pressed')==='true')?1:-1;
 const scroller=panel.querySelector('.over');
 const scrollLeft=field==='measure'||field==='filter'?scroller?.scrollLeft:0;
 switchPanel(panel,field,dir,()=>{
   state[field]=typeof previous==='number'?Number(val):val;
   if(field==='sweep'){state.submetric='acc';resetPosition()}
   if(benchmark)renderBench();else renderStudy();
   if(scrollLeft)panel.querySelector('.over').scrollLeft=scrollLeft;
   const active=document.querySelector(`[data-field="${field}"][data-val="${val}"]`);
   if(active&&motionOn()){
     glideSelection(active,previous);
     if(benchmark)panel.querySelector('.over').classList.add('chart-arrive');
     else revealPlot();
   }
   if(active&&(document.activeElement===document.body||document.activeElement===btn))active.focus({preventScroll:true});
 });
});
const heading=(title,sub,controls='')=>`<div class="studyhead"><div><h3>${title}</h3><p>${sub}</p></div>${controls}</div>`;
const boxChart=(inner,extra='')=>`<div class="chartgrid ${extra}"><div id="plot"></div><div id="values">${inner}</div></div>`;
function metricHeatmap(d,metric){
 const measure=metric==='acc'?t('Accuracy','准确率'):'AUROC';
 const rows=d.series.map(row=>{
   const highest=Math.max(...row[metric]);
   const cells=row[metric].map((v,i)=>{
     const best=v===highest;
     const intensity=Math.max(0,Math.min(1,(v-.5)*2));
     const label=`${row.attack} · ${d.x[i]} · ${measure} ${N(v,6)}${best?t(' · Row maximum',' · 行最高值'):''}`;
     return `<td title="${label}" aria-label="${label}"><span class="heat-value${intensity>.665?' high':''}${best?' peak':''}" style="--intensity:${(100*intensity).toFixed(2)}%">${N(v)}</span></td>`;
   }).join('');
   return `<tr><th scope="row">${row.attack}</th>${cells}</tr>`;
 }).join('');
 return `<div class="metric-map">
   <div class="heat-key">
     <span class="heat-scale">${measure} <span>0.50</span><i aria-hidden="true"></i><span>1.00</span></span>
     <span class="heat-peak">${t('Highest in each row, including ties','每行最高值，含并列')}</span>
   </div>
   <div class="over" role="region" tabindex="0" aria-label="${t('Scrollable comparison of seven discrepancy metrics','可横向滚动的七种差异度量对比')}">
     <table aria-label="${t('Performance by attack and discrepancy metric','各攻击设置下不同差异度量的表现')} · ${measure}">
       <thead><tr><th scope="col">${t('Attack','攻击设置')}</th>${d.x.map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead>
       <tbody>${rows}</tbody>
     </table>
   </div>
 </div>`;
}
function renderStudy(){
 tabs('analysis-tabs','study',[['proxy',t('Score correlation','分数相关性')],['anchors',t('Anchor comparison','锚点对比')],['adaptive',t('Adaptive attacks','自适应攻击')],['ablation',t('Ablations','消融实验')]]);
 const host=$('study');drawChart=null;
 if(state.study==='proxy'){
  const set=window.PNRG_SCATTER[state.attack];
  host.innerHTML=heading(t('Do larger internal responses produce larger gaps?','内部响应越强，重建差异越大吗？'),t('The gray-box analysis records the accumulated noise-prediction residual R. The detector sees only the image score S. Each point represents one prompt.','灰盒分析记录噪声预测的累积残差 R。实际检测只使用图像分数 S。每个点代表一条提示。'),segments('attack',window.PNRG_SCATTER.map((d,i)=>[i,d.attack])))+
    boxChart(`<div class="keys"><span style="--c:var(--key)">${t('Benign','良性')} · 500</span><span style="--c:var(--warm)">${t('Triggered','带触发器')} · 500</span></div>
     <div class="statrow"><span>${t('Pearson r · log scale','Pearson r · 对数尺度')}</span><b>${N(set.r)}</b></div>
     <div class="statrow"><span>${t('Spearman ρ','Spearman ρ')}</span><b>${N(set.rho)}</b></div>
     <div class="statrow"><span>${t('AUROC of R','残差 R 的 AUROC')}</span><b>${N(set.auc)}</b></div>
     <p>${t('The two scores rise together in all three settings. Separation between classes contributes to the pooled correlation.','三种设置下，两个分数均呈正相关。两类提示之间的分离也会影响整体相关性。')}</p>`,'correlation')+
    note(t('Both axes use base-10 logarithms. The line is a least-squares fit. AUROC here measures separation by R, the internal residual.','两轴均以 10 为底取对数。直线为最小二乘拟合。此处的 AUROC 衡量内部残差 R 对两类提示的区分能力。'),state.attack===0?'S5.F3':'A2.F7',state.attack===0?t('Figure 3','图 3'):t('Figure 7','图 7'));
  drawChart=()=>scatter(set);
 }else if(state.study==='anchors'){
  const kinds=['clear','blur','mosaic'], labels=[t('Clear','清晰'),t('Blur','高斯模糊'),t('Mosaic','马赛克')];
  const cols=['var(--mute)','#14a798','var(--key)'];
  host.innerHTML=heading(t('How much detail should the anchor retain?','锚点应该保留多少细节？'),t('The anchors use the same reference images. Each anchor is calibrated separately. Higher AUROC indicates better separation.','三种锚点来自相同的参考图，各自单独标定。AUROC 越高，两类提示的分数区分得越好。'))+
   `<div class="anchors">${data.anchors.map(obj=>`<div><b>${obj.attack}</b>${kinds.map((key,i)=>`<div class="anchorbar"><span>${labels[i]}</span><div><i style="width:${obj[key]*100}%;background:${cols[i]}"></i></div><strong>${N(obj[key])}</strong></div>`).join('')}</div>`).join('')}</div>`+
   note(t('Mosaic gains 0.152 and 0.060 AUROC over blur on BadT2I-ST and DreamBooth. Both perform similarly on Villan-ST, where the clear anchor reverses the score ordering.','与高斯模糊相比，马赛克在 BadT2I-ST 和 DreamBooth 上的 AUROC 分别提高 0.152 和 0.060。在 Villan-ST 上两者接近，清晰锚点下的分数排序则基本反转。'),'S5.F5',t('Figure 5','图 5'));
 }else if(state.study==='adaptive'){
  const supp=state.adapt==='suppression';
  const filter=segments('adapt',[['suppression',t('Residual suppression','残差抑制')],['shift',t('Timestep shift','时间步偏移')]]);
  const names=[t('Accuracy','准确率'),'AUROC',t('Attack success rate','攻击成功率')];
  const head=heading(t('Detection and attack success','检测表现与攻击成功率'),t('Two adaptive variants of BadT2I-ST on SD v1.4. The detector settings remain fixed.','在 SD v1.4 上测试两种 BadT2I-ST 自适应变体，检测器设置保持不变。'),filter);
  if(supp){
    const pts=adaptive.suppression;
    host.innerHTML=head+boxChart('')+
      note(t('Stronger residual suppression reduces attack success and degrades benign image quality. Lower FID indicates closer agreement with clean generations.','增强残差抑制会降低攻击成功率，并损害良性生成质量。FID 越低，生成结果的分布越接近干净模型。'),'S5.F6',t('Figure 6a','图 6a'));
    drawChart=()=>lines(pts.map(p=>p.beta),['acc','auc','asr'].map((k,i)=>({name:names[i],y:pts.map(p=>p[k])})),t('Penalty β','惩罚系数 β'),2,true);
  }else{
    const labels=[t('Outside window','窗口外'),t('Detection window','检测窗口内'),t('Full training','完整训练')];
    const ranges=['[400, 1000)','[0, 400)','[0, 1000)'];
    host.innerHTML=head+table([t('Training range','训练范围'),t('Timesteps','时间步'),...names],adaptive.shift.map((d,i)=>`<tr><th scope="row">${labels[i]}</th><td>${ranges[i]}</td><td>${pc(d.acc)}</td><td>${N(d.auc,4)}</td><td>${pc(d.asr)}</td></tr>`).join(''))+
      note(t('Outside the detection window, attack success remains high and PNRG retains 96.2% accuracy. Within the window, the attack succeeds on just 0.1% of test cases.','在检测窗口外训练时，攻击成功率依然很高，PNRG 的准确率为 96.2%。仅在窗口内训练时，攻击成功率降至 0.1%。'),'S5.F6',t('Figure 6b','图 6b'));
  }
 }else{
  const d=ablations[state.sweep];
  const labels=t(['Threshold λ','Mosaic size','Strength','Guidance','Metric','Calibration size'],['阈值系数 λ','马赛克尺寸','重建强度','引导系数','差异度量','标定样本量']);
  const metric=state.submetric, right=d.id==='size'?'fpr':'auc';
  const buttons=segments('submetric',[['acc',t('Accuracy','准确率')],[right,right==='fpr'?'FPR':'AUROC']]);
  const details=[
    t('The threshold changes the binary decision. The ordering of scores stays fixed.','改变阈值会影响二元判决，分数排序保持不变。'),
    t('A smaller grid removes more detail. The default grid has 24 cells per side.','网格越小，移除的图像细节越多。默认每边 24 格。'),
    t('The default reconstruction strength is 0.4. Higher strength adds more noise before reconstruction.','默认重建强度为 0.4。强度越高，重建前加入的噪声越多。'),
    t('The default guidance scale is 7.5. The null branch uses an empty prompt.','默认引导系数为 7.5。空条件分支使用空提示词。'),
    t('Each metric compares the paired reconstructions. Scores are oriented so that larger values indicate higher risk.','每种度量都比较成对的重建图，并统一分数方向，使更高值对应更高风险。'),
    t('Test scores stay fixed as the benign calibration set changes. The two shaded regions show how the prompts were sampled.','改变良性标定集的大小时，测试分数保持不变。两段底色表示不同的标定样本选取方式。')
  ];
  const fig=[10,11,12,13,15,14][state.sweep];
  const isMetric=d.id==='metric';
  const caption=isMetric?
    t('Each row compares seven metrics on the same pair of reconstructions per prompt. The values in Appendix E are rounded here to three decimals.','每行对比七种度量。对同一条提示，各度量使用同一对重建图。数据来自附录 E，这里保留三位小数。'):
    t('Values are read from the vector plots in Appendix E. The labels along the horizontal axis are the tested settings.','数值来自附录 E 的矢量图。横轴逐项列出实际测试的设置。');
  host.innerHTML=heading(t('Sensitivity across six attack settings','六种攻击设置下的参数敏感性'),details[state.sweep],buttons)+
   `<div class="subtabs">${segments('sweep',labels.map((n,i)=>[i,n]))}</div>`+
   (isMetric?metricHeatmap(d,metric):boxChart(''))+
   note(caption,fig===10?'A4.F10':`A5.F${fig}`,t('Figure ','图 ')+fig);
  if(!isMetric)drawChart=()=>lines(d.x,d.series.map(s=>({name:s.attack,y:s[metric]})),labels[state.sweep],state.position,false,d.id);
 }
 if(drawChart)drawChart();
}
const svgChart=(width,height,body,desc)=>`<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="${desc}">${body}</svg>`;
function axis(y,ticks,fmt,w,left){
 return ticks.map(v=>`<line class="grid" x1="${left}" x2="${w}" y1="${y(v)}" y2="${y(v)}"/><text x="${left-11}" y="${y(v)+4}" text-anchor="end">${fmt(v)}</text>`).join('');
}
function scatter(set){
 const plot=$('plot'),w=Math.max(260,plot.clientWidth),h=w<450?288:347;
 const points=[];
 const l=54,r=w-12,b=h-45;
 const sx=v=>l+(v+3.1)/2.85*(r-l),sy=v=>b-(v+4.75)/3*(b-12);
 const ticks=w<425?[-3,-2,-1]:[-3,-2.5,-2,-1.5,-1,-.5];
 let body=`<defs><clipPath id="bounds"><rect x="${l}" y="12" width="${r-l}" height="${b-12}"/></clipPath></defs>`+axis(sy,[-4.5,-4,-3.5,-3,-2.5,-2],a=>a.toFixed(1),r,l);
 for(const x of ticks)body+=`<text x="${sx(x)}" y="${b+16}" text-anchor="middle">${x.toFixed(1)}</text>`;
 body+='<g clip-path="url(#bounds)">';
 for(const key of ['benign','trigger']){
   const label=key==='benign'?t('Benign','良性'):t('Triggered','带触发器');
   const color=key==='benign'?'var(--key)':'var(--warm)';
   body+=`<g class="cloud" fill="${color}" fill-opacity=".5">`+set[key].map(([x,y])=>{
     const cx=sx(x),cy=sy(y),R=(10**x).toPrecision(4),S=(10**y).toPrecision(4);
     points.push({cx,cy,R,S,label,color});
     return `<circle cx="${cx.toFixed(2)}" cy="${cy.toFixed(2)}" r="${w<450?1.85:2.6}"><title>${label}  R = ${R}  S = ${S}</title></circle>`;
   }).join('')+'</g>';
 }
 body+=`<path d="M${l} ${sy(-3.1*set.fit.slope+set.fit.intercept)} L${r} ${sy(-.25*set.fit.slope+set.fit.intercept)}" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="5 4" /></g>
 <text text-anchor="middle" x="${(l+r)/2}" y="${h-4}">log₁₀ R(p)</text><text transform="translate(12 ${(b+12)/2}) rotate(-90)" text-anchor="middle">log₁₀ S(p)</text>`;
 plot.innerHTML=svgChart(w,h,body,`${set.attack}, Pearson r ${N(set.r)}, 500 + 500`);
 inspectScatter(plot,points,w,h);
}
function inspectScatter(plot,points,w,h){
 const svg=plot.querySelector('svg');
 svg.setAttribute('tabindex','0');
 svg.setAttribute('aria-keyshortcuts','ArrowLeft ArrowRight Escape');
 plot.insertAdjacentHTML('beforeend','<div id="point-probe" hidden><i></i><output><b></b><span></span><span></span></output></div>');
 const probe=$('point-probe'),[label,R,S]=probe.querySelector('output').children;
 let current=-1;
 function show(i){
   if(i<0){probe.hidden=true;return}
   if(i===current&&!probe.hidden)return;
   current=i;
   const point=points[i];
   probe.style.setProperty('--point-x',point.cx/w*100+'%');
   probe.style.setProperty('--point-y',point.cy/h*100+'%');
   probe.style.setProperty('--point-color',point.color);
   probe.classList.toggle('below',point.cy<h*.42);
   label.textContent=point.label;
   R.textContent='R = '+point.R;
   S.textContent='S = '+point.S;
   probe.hidden=false;
 }
 function nearest(e){
   const rect=svg.getBoundingClientRect(),scale=w/rect.width;
   const x=(e.clientX-rect.left)*scale,y=(e.clientY-rect.top)*scale;
   let best=-1,distance=((e.pointerType==='touch'?26:14)*scale)**2;
   for(let i=0;i<points.length;i++){
     const p=points[i],d=(p.cx-x)**2+(p.cy-y)**2;
     if(d<distance){best=i;distance=d}
   }
   show(best);
 }
 svg.onpointermove=e=>{if(e.pointerType!=='touch')nearest(e)};
 svg.onpointerleave=e=>{if(e.pointerType!=='touch')show(-1)};
 svg.onclick=nearest;
 svg.onblur=()=>show(-1);
 svg.onkeydown=e=>{
   if(e.key==='Escape')show(-1);
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
   e.preventDefault();
   const next=e.key==='ArrowRight'?current+1:(current<0?0:current)-1;
   show((points.length+next)%points.length);
 };
}
let adaptPos=2;
function lines(xs,series,labelText,start,isAdaptive=false,kind=''){
 const plot=$('plot'),w=Math.max(250,plot.clientWidth),h=w>470?335:266;
 const compact=w<460, l=compact?35:48,r=w-(compact?20:26),b=h-(compact?53:49);
 const vals=series.flatMap(s=>s.y),isSize=kind==='size',isFpr=!isAdaptive&&state.submetric==='fpr';
 const lo=Math.max(0,Math.min(.8,Math.floor((Math.min(...vals)-.01)*10)/10)),hi=isFpr?Math.ceil((Math.max(...vals)+.01)*10)/10:1;
 const sy=y=>b-(y-lo)/(hi-lo)*(b-14),sx=i=>l+(r-l)*i/(xs.length-1);
 const pos=isAdaptive?adaptPos:start;
 let body='',bands='';
 if(isSize){
   const split=sx(2.5),left=l-7,right=r+7,gap=3;
   const leftWidth=split-left-gap,rightWidth=right-split-gap;
   body=`<rect class="size-mean" x="${left}" y="0" width="${leftWidth}" height="${b+7}" rx="5"/>
         <rect class="size-fixed" x="${split+gap}" y="0" width="${rightWidth}" height="${b+7}" rx="5"/>`;
   bands=`<div class="size-bands" style="margin-inline:${left}px ${w-right}px;grid-template-columns:${leftWidth}px 1fr;gap:${gap*2}px">
      <div class="size-mean"><b>${compact?'5, 10, 20':'n = 5, 10, 20'}</b><span>${t('Mean of 200 subsets','200 个子集的均值')}</span></div>
      <div class="size-fixed"><b>n ≥ 30</b><span>${t('One run on the first n prompts in a fixed order','按固定顺序取前 n 条，计算一次')}</span></div>
   </div>`;
 }
 body+=axis(sy,Array.from({length:5},(_,i)=>lo+(hi-lo)*i/4),v=>N(v,2),r,l);
 xs.forEach((x,i)=>{
   const rotated=compact&&xs.length>7;
   body+=`<text transform="translate(${sx(i)} ${b+17}) rotate(${rotated?-42:0})" text-anchor="${rotated?'end':'middle'}">${x}</text>`;
 });
 body+=`<line id="cursorline" x1="${sx(pos)}" x2="${sx(pos)}" y1="9" y2="${b}" stroke-dasharray="3 4" stroke="var(--mute)"/>`;
 body+='<g class="traces">';
 series.forEach((row,j)=>{
   body+=`<g class="series si${j}">`;
   body+=`<path d="${row.y.map((v,i)=>(i===0||isSize&&i===3?'M':'L')+sx(i)+' '+sy(v)).join(' ')}" stroke="${palette[j]}" stroke-width="2.1" fill="none"/>`;
   body+=row.y.map((v,i)=>`<circle data-point="${i}" cx="${sx(i)}" cy="${sy(v)}" r="3.5" fill="${palette[j]}" stroke="var(--white)" stroke-width="1"/>`).join('')+'</g>';
 });
 body+='</g>';
 if(!compact)body+=`<text text-anchor="middle" x="${(l+r)/2}" y="${h-4}">${labelText}</text>`;
 plot.innerHTML=bands+svgChart(w,h,body,labelText)+`<input type="range" class="axisinput" min="0" max="${xs.length-1}" aria-label="${labelText}" value="${pos}" style="margin-inline:${l-7}px ${w-r-7}px;width:${r-l+14}px">`;
 const slider=plot.querySelector('input');
 $('values').innerHTML=`<div class="mono" id="valhead"></div>`+series.map((s,j)=>`<div class="statrow"><span class="key" style="--c:${palette[j]}">${s.name}</span><b></b></div>`).join('')+(isAdaptive?'<div class="statrow"><span>FID ↓</span><b></b></div>':'');
 const nums=$('values').querySelectorAll('b');
 let selectedPoint=-1;
 function update(i){
   if(i===selectedPoint)return;
   selectedPoint=i;
   if(isAdaptive)adaptPos=i;else state.position=i;
   slider.value=i;slider.setAttribute('aria-valuetext',String(xs[i]));
   $('valhead').textContent=labelText+' · '+xs[i];
   for(const attr of ['x1','x2'])$('cursorline').setAttribute(attr,sx(i));
   plot.querySelectorAll('[data-point]').forEach(pt=>pt.setAttribute('r',+pt.dataset.point===i?5:3.35));
   series.forEach((s,j)=>nums[j].textContent=isAdaptive&&j!==1?pc(s.y[i]):N(s.y[i],isAdaptive?4:3));
   if(isAdaptive)nums[3].textContent=N(adaptive.suppression[i].fid,2);
 }
 $('values').querySelectorAll('.statrow').forEach((el,j)=>{
  if(j>=series.length)return;
  el.onmouseenter=()=>plot.querySelectorAll('.series').forEach((group,i)=>group.style.opacity=i===j?1:.16);
  el.onmouseleave=()=>plot.querySelectorAll('.series').forEach(group=>group.style.opacity=1);
 });
 function pointer(e){
  const rect=plot.querySelector('svg').getBoundingClientRect();
  const i=Math.round(((e.clientX-rect.left)*w/rect.width-l)/(r-l)*(xs.length-1));
  update(Math.max(0,Math.min(i,xs.length-1)));
 }
 plot.querySelector('svg').onpointermove=e=>{if(e.pointerType==='mouse')pointer(e)};
 plot.querySelector('svg').onclick=pointer;
 slider.oninput=()=>update(+slider.value);
 update(pos);
}
// The initial chart arrives once when scrolled into view. Resize redraws
// replace the SVG without the entry class, keeping marks immediately visible.
const firstChart=new IntersectionObserver(entries=>{
 if(entries.some(entry=>entry.isIntersecting)){
   firstChart.disconnect();
   revealPlot();
 }
},{threshold:.12});
firstChart.observe($('study'));
let lastWidth=0;
new ResizeObserver(entries=>{
 const width=entries[0].contentRect.width;
 if(lastWidth&&lastWidth!==width&&drawChart)drawChart();
 lastWidth=width;
}).observe($('study'));
