
const C={navy:'#14213D',blue:'#2F6FDB',orange:'#D9772B',teal:'#1F9E89',violet:'#8A5CC2',grey:'#8C96A8',ok:'#2E7D4F',warn:'#F2C49B',late:'#D9772B',fail:'#7A2E2E',muted:'#5D6880',line:'#E1E6EF'};
Chart.defaults.font.family='"Segoe UI",Carlito,Calibri,system-ui,sans-serif';Chart.defaults.font.size=12.5;Chart.defaults.color=C.muted;
Chart.defaults.plugins.legend.labels.boxWidth=12;Chart.defaults.plugins.legend.labels.boxHeight=12;
Chart.defaults.scale.grid.color='#EEF1F6';Chart.defaults.elements.bar.borderRadius=4;Chart.defaults.elements.line.borderWidth=2.5;
Chart.defaults.plugins.tooltip.backgroundColor='#fff';Chart.defaults.plugins.tooltip.titleColor=C.navy;Chart.defaults.plugins.tooltip.bodyColor='#1B2333';Chart.defaults.plugins.tooltip.borderColor=C.line;Chart.defaults.plugins.tooltip.borderWidth=1;
const pct=x=>x==null?'–':(x*100).toFixed(1).replace('.',',')+' %';
const pc0=x=>Math.round(x*100)+' %';
const fmt=(x,d=1)=>x==null||isNaN(x)?'–':Number(x).toFixed(d).replace('.',',');
const $=id=>document.getElementById(id);
const TT=$('tt');function tip(e,h){TT.innerHTML=h;TT.style.display='block';const x=Math.min(e.clientX+14,innerWidth-300);TT.style.left=x+'px';TT.style.top=(e.clientY+14)+'px'}function untip(){TT.style.display='none'}
const charts={};function mk(id,cfg){if(charts[id])charts[id].destroy();charts[id]=new Chart($(id),cfg);return charts[id]}
const CLS=['correcto','incompleto','ping-pong','tardío','fallido'];const CLSC={correcto:C.ok,incompleto:C.warn,'ping-pong':C.violet,'tardío':C.late,fallido:C.fail};

/* ---------- tabs ---------- */
const TABS=[['s-res','Resumen'],['s-gem','Gemelo digital'],['s-ml','Modelo ML'],['s-exp','Explorador'],['s-ctl','Controlador MRO'],['s-demo','Demo en vivo']];
const built={};
function show(id){document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==id));document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.t==id));if(!built[id]){built[id]=1;BUILD[id]()}scrollTo(0,0)}
$('nav').innerHTML=TABS.map(([i,n])=>`<button data-t="${i}">${n}</button>`).join('');
$('nav').onclick=e=>{if(e.target.dataset.t)show(e.target.dataset.t)};

const BUILD={};
/* ---------- resumen ---------- */
BUILD['s-res']=()=>{
  const st=[['s-gem','Gemelo digital','reproduce el banco en 10–50 ms'],['s-ml','Reales + gemelo','411 reales + 32 200 sintéticas'],['s-exp','Explorador','280 configs × 150 contextos'],['s-ctl','Controlador MRO','mide → predice → elige → aplica'],['s-demo','Demo en vivo','predicción sellada antes de moverse']];
  $('flow').innerHTML=st.map((s,i)=>(i?'<div class="ar">→</div>':'')+`<div class="st" data-t="${s[0]}"><b>${i+1} · ${s[1]}</b><span>${s[2]}</span></div>`).join('');
  $('flow').onclick=e=>{const d=e.target.closest('.st');if(d)show(d.dataset.t)};
  const r=D.f4b_res.politicas_correcto.total;
  const tiles=[['411 + 32 200','corridas para entrenar','reales del banco srsRAN + sintéticas del gemelo'],['95,1 %','acuerdo gemelo vs banco','345 corridas con carga medida'],['84 → 90 %','acierto en fuente nunca vista','solo reales → reales + gemelo (α = 0,25)'],['0,64','P(correcto) del controlador en el gemelo','mejor fija 0,55 · default 0,35 · techo 0,73'],
    [pc0(r.agente)+' vs '+pc0(r.srsran),'HO correctos en srsRAN real','controlador vs default · 72 corridas, 27 contextos'],['1,55 s / 3,45 s','retraso de la vecina con carga','media (24 ms) / alta (49 ms) · 92 corridas'],['2 / 2','controlador en vivo con carga media','default: 0 HO · controlador: 1 HO S1 c/u'],['1 362','archivos de evidencia','código, logs, CSV y resultados']];
  $('tiles').innerHTML=tiles.map(t=>`<div class="tile"><div class="n">${t[0]}</div><div class="l">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const rrc=[1,5,12,24,49];
  mk('c-ttt',{type:'line',data:{labels:rrc.map(x=>x+' ms'),datasets:[{label:'TTT 128 ms',data:rrc.map(x=>128*x/1000),borderColor:C.blue,backgroundColor:C.blue,pointRadius:4},{label:'TTT 480 ms (default)',data:rrc.map(x=>480*x/1000),borderColor:C.orange,backgroundColor:C.orange,pointRadius:4}]},
    options:{plugins:{tooltip:{callbacks:{label:c=>c.dataset.label+': '+fmt(c.parsed.y,2)+' s'}}},scales:{x:{title:{display:true,text:'Intervalo del RRC (más carga →)'}},y:{title:{display:true,text:'TTT efectivo (s)'}}}}});
  const im=D.meta.importancia_hubo;const nm={ttt_ef_s:'TTT efectivo',periodo_rrc_ms:'Periodo RRC',racha_sobre_umbral_s:'Racha > umbral',t_sobre_umbral_s:'Tiempo > umbral',log2_ttt:'log2 TTT',cruces_umbral:'Cruces del umbral',umbral_db:'Umbral (A3+hys)',margen_std_db:'Desv. del margen',margen_max_db:'Margen máximo'};
  const ks=Object.keys(im);
  mk('c-imp',{type:'bar',data:{labels:ks.map(k=>nm[k]||k),datasets:[{data:ks.map(k=>im[k]),backgroundColor:ks.map((k,i)=>i<2?C.blue:'#A9C3EE')}]},options:{indexAxis:'y',plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>fmt(c.parsed.x,3)}}},scales:{x:{title:{display:true,text:'Importancia (Random Forest)'}}}}});
};

/* ---------- gemelo ---------- */
BUILD['s-gem']=()=>{
  const V=D.val,ks=Object.keys(V);const nm={nat_demo:'Nativo · demo',nat_intra:'Nativo · intra',vm_rampa_limpia:'VM · rampa limpia',vm_tanda1:'VM · tanda 1',vm_tanda2:'VM · tanda 2'};
  mk('c-val',{type:'bar',data:{labels:ks.map(k=>[nm[k]||k,'n = '+V[k].n]),datasets:[{label:'¿hubo HO? coincide',data:ks.map(k=>V[k].acuerdo_hubo_ho),backgroundColor:C.blue},{label:'n.º de HO exacto',data:ks.map(k=>V[k].ho_exacto),backgroundColor:'#A9C3EE'}]},
    options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+': '+pct(c.parsed.y)}}},scales:{y:{min:0,max:1,ticks:{callback:v=>pc0(v)}}}}});
  const R=D.retraso,orden=['ninguna','media','alta'],col={ninguna:C.teal,media:C.blue,alta:C.orange};
  const ds=orden.map((c,i)=>({label:c=='ninguna'?'sin carga':'carga '+c,data:R.filter(r=>r.carga==c&&r.lag_vecina_s!=null).map((r,j)=>({x:i+((j*37)%21-10)/40,y:r.lag_vecina_s,p:r.perfil})),backgroundColor:col[c]+'CC',pointRadius:5,pointHoverRadius:7}));
  const med=orden.map(c=>{const v=R.filter(r=>r.carga==c&&r.lag_vecina_s!=null).map(r=>r.lag_vecina_s).sort((a,b)=>a-b);return v.length?v[Math.floor(v.length/2)]:null});
  ds.push({type:'line',label:'mediana',data:med.map((m,i)=>({x:i,y:m})),borderColor:C.navy,backgroundColor:C.navy,pointRadius:6,pointStyle:'rectRot',borderDash:[4,4]});
  mk('c-lag',{type:'scatter',data:{datasets:ds},options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+(c.raw.p?' · '+c.raw.p:'')+': '+fmt(c.parsed.y,2)+' s'}}},scales:{x:{min:-.6,max:2.6,ticks:{stepSize:1,callback:v=>['sin carga (~1 ms)','media (~24 ms)','alta (~49 ms)'][v]??''}},y:{title:{display:true,text:'retraso de la vecina (s)'},beginAtZero:true}}}});
  const T=D.f4b_res.gemelo_vs_banco.total;
  $('gem-tiles').innerHTML=[[pct(D.val&&0.9507),'acuerdo con carga medida','345 corridas reales de la VM con la carga del cgroup medida'],[pct(T.clase),'clase MRO correcta en srsRAN fase 4B',T.n+' corridas nativas: el gemelo predijo correcto / incompleto / tardío'],['20 / 20','corridas srsRAN con trazas reales','el gemelo acierta si hubo HO en las 20']]
    .map(t=>`<div class="tile"><div class="n">${t[0]}</div><div class="l">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
};

/* ---------- ML ---------- */
BUILD['s-ml']=()=>{
  const MM=[['1 · Predictor del prototipo','¿Habrá handover? (sí / no)','Random Forest','318 corridas reales de la VM','5 · umbral, log2 TTT, velocidad, escalones, periodo RRC','acierto 88,9 % ± 4,3 · AUC 0,968 (base 68,6 %)','Demo en vivo: P(handover) sellada antes de moverse'],
    ['2 · Árbol de decisión','¿Habrá handover?','Decision Tree (2 niveles)','318 corridas reales','TTT efectivo','87,9 %','Encontró solo el corte de TTT efectivo ≈ 6,7 s'],
    ['3 · ml2 ¿hubo HO?','¿Habrá handover?','Random Forest','411 reales + 32 200 del gemelo (α = 0,25)','9 físicas · TTT efectivo, periodo RRC, racha y tiempo sobre umbral…','acierto 91,1 % · AUC 0,954 · fuente fuera 90,5 %','Generaliza a condiciones nuevas'],
    ['4 · ml2 clase MRO','Clase: correcto, incompleto, ping-pong, tardío, fallido','Random Forest','411 reales + 32 200 del gemelo (α = 0,25)','las mismas 9 físicas','acierto 86,2 % · balanceado 90,3 %','Controlador MRO: P(correcto) de las 280 configuraciones']];
  $('ml-models').innerHTML='<tr><th>Modelo</th><th>Qué predice</th><th>Algoritmo</th><th>Datos</th><th>Features</th><th>Resultado</th><th>Dónde se usa</th></tr>'+MM.map(r=>'<tr>'+r.map((c,i)=>`<td${i==0?' style="font-weight:600;color:#14213D;white-space:nowrap"':''}>${c}</td>`).join('')+'</tr>').join('');
  $('ml-exp').innerHTML='<tr><th>Experimento</th><th>Features</th><th>Prueba</th><th class="num">Acierto</th><th class="num">± sd</th><th class="num">AUC</th><th class="num">Acierto balanceado</th></tr>'+D.exp.map(r=>`<tr><td>${r.experimento}</td><td>${r.features}</td><td>${r.test}</td><td class="num">${pct(r.accuracy)}</td><td class="num">${r.acc_sd?fmt(r.acc_sd*100,1):'–'}</td><td class="num">${r.auc?fmt(r.auc,3):'–'}</td><td class="num">${pct(r.bal_acc)}</td></tr>`).join('');
  const F=D.dff,ks=Object.keys(F);const nm={nat_demo:'Nativo demo',nat_intra:'Nativo intra',vm_rampa_limpia:'VM rampa limpia',vm_tanda1:'VM tanda 1',vm_tanda2:'VM tanda 2'};
  mk('c-dff',{type:'bar',data:{labels:ks.map(k=>nm[k]||k),datasets:[{label:'solo reales',data:ks.map(k=>F[k][0]),backgroundColor:C.grey},{label:'reales + gemelo (α = 0,25)',data:ks.map(k=>F[k][1]),backgroundColor:C.blue}]},
    options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+': '+pct(c.parsed.y)}}},scales:{y:{min:.6,max:1,ticks:{callback:v=>pc0(v)}}}}});
  const A=D.alfa;
  mk('c-alfa',{type:'line',data:{labels:A.map(a=>String(a.alfa).replace('.',',')),datasets:[{label:'media VM fuera',data:A.map(a=>a.fuera_media_vm),borderColor:C.blue,backgroundColor:C.blue,pointRadius:A.map(a=>a.alfa==0.25?7:4)},{label:'VM tanda 1',data:A.map(a=>a.fuera_vm_tanda1),borderColor:C.orange,backgroundColor:C.orange,pointRadius:3},{label:'VM tanda 2',data:A.map(a=>a.fuera_vm_tanda2),borderColor:C.teal,backgroundColor:C.teal,pointRadius:3}]},
    options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+': '+pct(c.parsed.y)}}},scales:{x:{title:{display:true,text:'α = peso de cada corrida del gemelo (0 = sin gemelo)'}},y:{ticks:{callback:v=>pc0(v)}}}}});
  const M=D.cm;let h='<div class="hm" style="grid-template-columns:90px repeat('+M.cols.length+',1fr)"><div></div>'+M.cols.map(c=>`<div class="h">${c}</div>`).join('');
  M.rows.forEach((r,i)=>{const s=M.v[i].reduce((a,b)=>a+b,0);h+=`<div class="rh">${r}</div>`+M.v[i].map((v,j)=>{const p=v/s;const bg=`rgba(47,111,219,${0.06+0.94*p})`;return `<div class="c" style="background:${bg};color:${p>.5?'#fff':'#1B2333'};cursor:default" data-t="real <b>${r}</b> → predicho <b>${M.cols[j]}</b><br>${v} de ${s} corridas">${Math.round(p*100)} %</div>`}).join('')});
  $('cm').innerHTML=h+'</div>';
  $('cm').onmousemove=e=>{const c=e.target.closest('[data-t]');c?tip(e,c.dataset.t):untip()};$('cm').onmouseleave=untip;
  const m=D.meta.cv_por_grupos_real,d=D.meta.deja_fuente_fuera_media;
  $('ml-tiles').innerHTML=[[pct(m.hubo_acc),'acierto ¿hubo HO?','CV por grupos'],[fmt(m.hubo_auc,3).replace(',',','),'AUC ¿hubo HO?',''],[pct(m.mro_acc),'acierto clase MRO','5 clases'],[pct(m.mro_bal_acc),'acierto balanceado MRO',''],['88,7 %','solo gemelo → reales','318 corridas VM · AUC 0,89'],[D.meta.n_real+' + '+D.meta.n_gemelo.toLocaleString('es'),'corridas reales + gemelo','α = '+String(D.meta.alfa_gemelo).replace('.',',')]]
    .map(t=>`<div class="tile"><div class="n" style="font-size:24px">${t[0]}</div><div class="l">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
};

/* ---------- explorador ---------- */
BUILD['s-exp']=()=>{
  const AG={};D.agente.forEach(a=>{const p=a.ctx.split('|');const reg=p.pop(),rrc=p.pop(),esc=p.join('|');(AG[esc]=AG[esc]||{})[rrc+'|'+reg]=a});
  const escs=Object.keys(AG).sort((a,b)=>(a.startsWith('traza')-b.startsWith('traza'))||a.localeCompare(b));
  const lab=e=>e.startsWith('traza')?'traza · '+e.slice(5).replace(/_/g,' '):e.replace('|',' · ');
  $('x-esc').innerHTML=escs.map(e=>`<option value="${e}">${lab(e)}</option>`).join('');$('x-esc').value='rampa|medio';
  const G=D.grid,rrcLab={'1.06':'sin carga · 1 ms','5.0':'5 ms','12.0':'12 ms','24.0':'media · 24 ms','49.0':'alta · 49 ms'};
  let hys=0,sel=null;
  $('x-hys').innerHTML=G.hys.map((h,i)=>`<button data-i="${i}" class="${i==0?'on':''}">${String(h).replace('.',',')}</button>`).join('');
  const fill=()=>{const e=$('x-esc').value;const keys=Object.keys(AG[e]);const rr=[...new Set(keys.map(k=>k.split('|')[0]))].sort((a,b)=>a-b),rg=[...new Set(keys.map(k=>k.split('|')[1]))];
    const pr=$('x-rrc').value,pg=$('x-reg').value;
    $('x-rrc').innerHTML=rr.map(r=>`<option value="${r}">${rrcLab[r]||r+' ms'}</option>`).join('');$('x-rrc').value=rr.includes(pr)?pr:(rr.includes('24.0')?'24.0':rr[0]);
    $('x-reg').innerHTML=rg.map(r=>`<option value="${r}">${r=='nativo'?'Ubuntu nativo':'VM'}</option>`).join('');$('x-reg').value=rg.includes(pg)?pg:rg[0];draw()};
  const parse=s=>s.split('/').map(Number);
  const near=(arr,v)=>arr.reduce((b,x,i)=>Math.abs(x-v)<Math.abs(arr[b]-v)?i:b,0);
  const draw=()=>{
    const e=$('x-esc').value,rrc=$('x-rrc').value,reg=$('x-reg').value,a=AG[e][rrc+'|'+reg];if(!a)return;
    const tab=D.tab[a.ctx];const ag=parse(a.agente_ml2_cfg);
    const mark=(ia,ih,it)=>{let m=[];if(G.a3[ia]==3&&G.hys[ih]==0&&G.ttt[it]==480)m.push('D');if(G.a3[ia]==1&&G.hys[ih]==2&&G.ttt[it]==128)m.push('F');if(ia==near(G.a3,ag[0])&&ih==near(G.hys,ag[1])&&it==near(G.ttt,ag[2]))m.push('C');return m.join(' ')};
    if(!sel)sel=[near(G.a3,ag[0]),near(G.hys,ag[1]),near(G.ttt,ag[2])];
    let best=-1;tab.forEach(r=>r.forEach(c=>{if(c[0]>best)best=c[0]}));
    let h=`<div class="hm" style="grid-template-columns:70px repeat(${G.ttt.length},1fr)"><div class="h">A3 \\ TTT</div>`+G.ttt.map(t=>`<div class="h">${t} ms</div>`).join('');
    G.a3.forEach((a3,ia)=>{h+=`<div class="rh">${String(a3).replace('.',',')} dB</div>`;G.ttt.forEach((t,it)=>{const v=tab[ia*G.hys.length+hys][it];const p=v[0]/100;
      const bg=`rgb(${Math.round(243-(243-31)*p)},${Math.round(246-(246-79)*p)},${Math.round(251-(251-168)*p)})`;const mk=mark(ia,hys,it);const s=sel&&sel[0]==ia&&sel[1]==hys&&sel[2]==it;
      h+=`<div class="c ${s?'sel':''}" data-i="${ia},${it}" style="background:${bg};color:${p>.55?'#fff':'#1B2333'}" data-t="A3 ${a3} dB · hys ${G.hys[hys]} dB · TTT ${t} ms<br>P(correcto) <b>${v[0]} %</b> · tardío ${v[3]} % · ping-pong ${v[2]} %">${v[0]}${mk?`<i style="color:${p>.55?'#fff':C.orange}">${mk}</i>`:''}</div>`})});
    $('x-hm').innerHTML=h+'</div>';
    $('x-title').textContent=`P(correcto) % · ${lab(e)} · ${rrcLab[rrc]||rrc+' ms'}`;
    $('x-sub').textContent=`hysteresis ${String(G.hys[hys]).replace('.',',')} dB · TTT efectivo de 480 ms aquí ≈ ${fmt(0.48*Number(rrc),1)} s · mejor celda de las 280: ${best} %`;
    const v=tab[sel[0]*G.hys.length+sel[1]][sel[2]];
    $('x-cfg').innerHTML=`A3 <b>${G.a3[sel[0]]} dB</b> · hys <b>${G.hys[sel[1]]} dB</b> · TTT <b>${G.ttt[sel[2]]} ms</b> → TTT efectivo ≈ ${fmt(G.ttt[sel[2]]*Number(rrc)/1000,2)} s`;
    $('x-bar').innerHTML=CLS.map((c,i)=>v[i]>0?`<div style="width:${v[i]}%;background:${CLSC[c]}" title="${c} ${v[i]} %"></div>`:'').join('');
    $('x-barleg').innerHTML=CLS.map((c,i)=>`<span><i style="background:${CLSC[c]}"></i>${c} ${v[i]} %</span>`).join('');
    const pols=[['Default srsRAN 3/0/480',a.fija_srs,C.orange],['Mejor fija 1/2/128',a.mejor_fija,C.grey],['Controlador '+a.agente_ml2_cfg.replace(/\.0/g,''),a.agente_ml2,C.blue],['Oráculo (techo)',a.oraculo,C.navy]];
    $('x-pol').innerHTML=pols.map(p=>`<div class="pol"><span>${p[0]}</span><div class="t"><div style="width:${p[1]*100}%;background:${p[2]}"></div></div><b style="text-align:right">${pc0(p[1])}</b></div>`).join('');
    const d=a.agente_ml2-a.mejor_fija;
    $('x-note').className='note'+(d<0?' warnnote':'');
    $('x-note').innerHTML=d>0.005?`Aquí el controlador gana a la mejor fija por <b>${Math.round(d*100)} puntos</b> y al default por <b>${Math.round((a.agente_ml2-a.fija_srs)*100)}</b>.`:d<-0.005?`Aquí el controlador queda <b>${Math.round(-d*100)} puntos bajo</b> la mejor fija: el modelo predijo ${pc0(a.agente_ml2_p_pred)} pero el gemelo da ${pc0(a.agente_ml2)}. Es el límite que reportamos.`:`Aquí el controlador empata con la mejor fija.`;
  };
  $('x-esc').onchange=()=>{sel=null;fill()};$('x-rrc').onchange=()=>{sel=null;draw()};$('x-reg').onchange=()=>{sel=null;draw()};
  $('x-hys').onclick=e=>{if(e.target.dataset.i==null)return;hys=+e.target.dataset.i;$('x-hys').querySelectorAll('button').forEach(b=>b.classList.toggle('on',b==e.target));draw()};
  $('x-hm').onclick=e=>{const c=e.target.closest('[data-i]');if(!c)return;const [ia,it]=c.dataset.i.split(',').map(Number);sel=[ia,hys,it];draw()};
  $('x-hm').onmousemove=e=>{const c=e.target.closest('[data-t]');c?tip(e,c.dataset.t):untip()};$('x-hm').onmouseleave=untip;
  fill();
};

/* ---------- controlador ---------- */
BUILD['s-ctl']=()=>{
  const R=D.ra.por_rrc,rr=Object.keys(R.fija_srs);const P=[['fija_srs','Default srsRAN 3/0/480',C.orange,[]],['mejor_fija','Mejor fija 1/2/128',C.grey,[]],['agente_ml2','Controlador MRO',C.blue,[]],['oraculo','Oráculo (techo)',C.navy,[5,4]]];
  mk('c-rrc',{type:'line',data:{labels:rr.map(r=>Math.round(r)+' ms'),datasets:P.map(p=>({label:p[1],data:rr.map(r=>R[p[0]][r]),borderColor:p[2],backgroundColor:p[2],borderDash:p[3],pointRadius:4,borderWidth:p[0]=='agente_ml2'?3.5:2.5}))},
    options:{interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+': '+fmt(c.parsed.y,2)}}},scales:{x:{title:{display:true,text:'Intervalo del RRC (más carga →)'}},y:{min:0,max:1,title:{display:true,text:'P(handover correcto)'}}}}});
  const Gp=D.ra.por_grupo,gs=['escalones','oscilante','rampa','traza','todos'];
  mk('c-grp',{type:'bar',data:{labels:gs,datasets:P.map(p=>({label:p[1],data:gs.map(g=>Gp[p[0]][g]),backgroundColor:p[2]}))},options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>c.dataset.label+': '+fmt(c.parsed.y,2)}}},scales:{y:{min:0,max:1}}}});
  const F=D.f4b,pol=[['srsran','Default'],['mejor_fija','Mejor fija'],['agente','Controlador']];
  let carga='media';
  const drawF=()=>{
    const cs=carga=='todas'?['ninguna','media','alta']:[carga];
    const ctxs=[];cs.forEach(c=>['rampa','escalones','oscilante'].forEach(p=>['lento','medio','rapido'].forEach(v=>ctxs.push([c,p,v]))));
    let h=`<div class="hm" style="grid-template-columns:96px repeat(${ctxs.length},1fr)"><div></div>`+ctxs.map(c=>`<div class="h" style="font-size:10.5px;line-height:1.25">${carga=='todas'?({ninguna:'sin',media:'med',alta:'alta'})[c[0]]+'<br>':''}${c[1].slice(0,carga=='todas'?3:9)}<br>${c[2]}</div>`).join('');
    pol.forEach(([k,n])=>{h+=`<div class="rh">${n}</div>`;ctxs.forEach(c=>{const r=F.find(f=>f.carga==c[0]&&f.perfil==c[1]&&f.velocidad==c[2]&&f.politica==k);if(!r){h+='<div></div>';return}
      h+=`<div class="c" style="background:${CLSC[r.clase_real]};height:30px;cursor:default" data-t="<b>${n}</b> · ${c[1]} ${c[2]} · carga ${c[0]}<br>A3 ${r.a3_db} · hys ${r.hys_db} · TTT ${r.ttt_ms} ms<br>resultado real: <b>${r.clase_real}</b> · ${r.n_ho_real} HO<br>P(correcto) predicha ${pc0(r.p_correcto_modelo)} · RRC ${fmt(r.rrc_p50_ms,1)} ms"></div>`})});
    $('f-hm').innerHTML=h+'</div>';
    $('f-sum').innerHTML='<p class="sub" style="margin-top:0">HO correctos en esta vista</p>'+pol.map(([k,n],i)=>{const rs=F.filter(f=>f.politica==k&&cs.includes(f.carga));const ok=rs.filter(r=>r.clase_real=='correcto').length;const col=[C.orange,C.grey,C.blue][i];
      return `<div class="pol" style="grid-template-columns:90px 1fr 60px"><span>${n}</span><div class="t"><div style="width:${ok/rs.length*100}%;background:${col}"></div></div><b style="text-align:right">${ok}/${rs.length}</b></div>`}).join('')+
      `<div class="note">${(()=>{const rk={correcto:2,incompleto:1,'tardío':0};let ge=0,gt=0,bd=0,lo=0,n=0;ctxs.forEach(c=>{const g=k=>rk[F.find(f=>f.carga==c[0]&&f.perfil==c[1]&&f.velocidad==c[2]&&f.politica==k).clase_real];n++;if(g('agente')>=g('mejor_fija'))ge++;if(g('agente')>g('srsran'))bd++;if(g('agente')<g('srsran'))lo++;});
      return `El controlador queda <b>igual o mejor que la mejor fija en ${ge}/${n}</b> contextos y <b>mejor que el default en ${bd}/${n}</b> (peor en ${lo}).`+(carga=='ninguna'?' Sin carga todas aciertan: el TTT efectivo es corto.':carga=='alta'?' Con carga alta la vecina llega ~3,5 s tarde: ninguna configuración lo arregla del todo.':'')})()}</div>`;
    $('f-hm').onmousemove=e=>{const c=e.target.closest('[data-t]');c?tip(e,c.dataset.t):untip()};$('f-hm').onmouseleave=untip;
  };
  $('f-carga').onclick=e=>{if(!e.target.dataset.c)return;carga=e.target.dataset.c;$('f-carga').querySelectorAll('button').forEach(b=>b.classList.toggle('on',b==e.target));drawF()};
  drawF();
  const T=D.f4;$('f4-tab').innerHTML='<tr><th>Carga</th><th>Traza</th><th>Configuración</th><th class="num">RRC p50 ms</th><th class="num">HO real</th><th>Clase real</th><th>Clase gemelo</th></tr>'+T.map(r=>`<tr><td>${r.carga}</td><td>${r.evento.replace(/_/g,' ')}</td><td>${r.cfg.replace(/\.0/g,'')}</td><td class="num">${fmt(r.rrc_p50_ms)}</td><td class="num">${r.n_ho_real}</td><td><span class="chip c-${r.clase_real}">${r.clase_real}</span></td><td><span class="chip c-${r.clase_gemelo}">${r.clase_gemelo}</span>${r.clase_real==r.clase_gemelo?' ✓':''}</td></tr>`).join('');
};

/* ---------- demo ---------- */
BUILD['s-demo']=()=>{
  const H=D.hist.filter(h=>h.nota!='cancelada'&&h.p_sellada!=null);
  const ok=H.filter(h=>h.acierto==1).length;
  const ctl=D.hist.filter(h=>h.origen=='controlador');
  const def=H.filter(h=>h.carga=='media'&&h.a3_db==3&&h.ttt_ms==480),pol=H.filter(h=>h.carga=='media'&&h.ttt_ms==128);
  $('demo-tiles').innerHTML=[[H.length,'corridas completas','18/11 al 08/12 · banco srsRAN'],[ok+' / '+H.length,'predicciones selladas acertadas','los 2 fallos: carga medida durante el calentamiento (19/11)'],[def.filter(h=>h.ho>0).length+' / '+def.length,'default 3/0/480 con carga media','corridas con handover'],[pol.filter(h=>h.ho>0).length+' / '+pol.length,'TTT 128 ms con carga media','incluye 2/2 del controlador (08/12)']]
    .map(t=>`<div class="tile"><div class="n">${t[0]}</div><div class="l">${t[1]}</div><div class="s">${t[2]}</div></div>`).join('');
  const dsx=(f,l,c,s)=>({label:l,data:H.filter(f).map(h=>({x:h.rrc_sellado_ms,y:h.p_sellada,h})),backgroundColor:c,pointStyle:s,pointRadius:7,pointHoverRadius:9,borderColor:'#fff',borderWidth:1.5});
  mk('c-demo',{type:'scatter',data:{datasets:[dsx(h=>h.ho>0&&h.acierto==1,'hubo HO · acertó',C.blue,'circle'),dsx(h=>!(h.ho>0)&&h.acierto==1,'sin HO · acertó',C.orange,'circle'),Object.assign(dsx(h=>h.acierto==0,'falló (carga medida en el calentamiento)','#B23A3A','crossRot'),{order:-1,pointRadius:9,borderColor:'#B23A3A',borderWidth:3})]},
    options:{plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>{const h=c.raw.h;return `${h.run} · ${h.a3_db}/${h.hys_db}/${h.ttt_ms} · carga ${h.carga} · P ${pc0(h.p_sellada)} · ${h.ho} HO`}}}},scales:{x:{title:{display:true,text:'intervalo del RRC al sellar (ms)'}},y:{min:0,max:1.05,title:{display:true,text:'P(handover) sellada'},ticks:{callback:v=>v<=1?pc0(v):''}}}}});
  mk('c-demo2',{type:'bar',data:{labels:['Default 3/0/480','TTT 128 (manual)','Controlador 1/2/128'],datasets:[{label:'con handover',data:[def.filter(h=>h.ho>0).length,pol.filter(h=>h.ho>0&&h.origen!='controlador').length,ctl.filter(h=>h.ho>0).length],backgroundColor:C.blue},{label:'sin handover',data:[def.filter(h=>!(h.ho>0)).length,pol.filter(h=>!(h.ho>0)&&h.origen!='controlador').length,ctl.filter(h=>!(h.ho>0)).length],backgroundColor:C.orange}]},
    options:{plugins:{legend:{position:'bottom'}},scales:{x:{stacked:true},y:{stacked:true,title:{display:true,text:'corridas'},ticks:{stepSize:2}}}}});
  const cg=[...new Set(D.hist.map(h=>h.carga))],og=[...new Set(D.hist.map(h=>h.origen))];
  $('h-carga').innerHTML='<option value="">todas</option>'+cg.map(c=>`<option>${c}</option>`).join('');$('h-org').innerHTML='<option value="">todos</option>'+og.map(c=>`<option>${c}</option>`).join('');
  const drawT=()=>{const c=$('h-carga').value,o=$('h-org').value;const R=D.hist.filter(h=>(!c||h.carga==c)&&(!o||h.origen==o)).slice().reverse();
    $('h-tab').innerHTML='<tr><th>Run</th><th>Inicio</th><th>A3/hys/TTT</th><th>Carga</th><th class="num">P sellada</th><th class="num">RRC ms</th><th class="num">HO</th><th>Clase MRO</th><th>¿Acertó?</th><th>Origen</th></tr>'+R.map(h=>{const cl=(h.clase_mro||'').split(':')[0].trim();const k=cl=='sin handover'?'sin':cl;
      return `<tr><td>${h.run}</td><td>${h.inicio_local||''}</td><td>${h.a3_db}/${h.hys_db}/${h.ttt_ms}</td><td>${h.carga}</td><td class="num">${h.p_sellada!=null?pc0(h.p_sellada):'–'}</td><td class="num">${fmt(h.rrc_sellado_ms)}</td><td class="num">${h.ho??'–'}</td><td>${cl?`<span class="chip c-${k}" title="${h.clase_mro}">${h.clase_mro.length>34?cl+' · '+h.clase_mro.split(':')[1].trim():h.clase_mro}</span>`:(h.nota||'')}</td><td>${h.acierto==1?'✓ sí':h.acierto==0?'✗ no':'–'}</td><td>${h.origen}</td></tr>`}).join('')};
  $('h-carga').onchange=drawT;$('h-org').onchange=drawT;drawT();
};
show('s-res');
