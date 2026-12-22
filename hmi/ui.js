'use strict';
const $=id=>document.getElementById(id);
let en=localStorage.lang==='en',page=0,state,key='',detail="motion",connected=false;
let draft='',serialRef,previousStep,toastTimer,alarmHistory=false;
const t=(de,english)=>en?english:de;
const tr=s=>s.split('|')[en?1:0];
const number=(n,d=0)=>n.toFixed(d).replace('.',en?'.':',');
const sec=ms=>number(ms/1000,1)+' s';
const steps={
 0:'Grundstellung|Home',10:'Bereit|Ready',20:'Spannen|Clamp',30:'Stifte senken|Pins down',
 40:'Einschalten, einschwingen|Power on, settle',50:'Messen|Measure',60:'Ausschalten|Power off',70:'Stifte heben|Pins up',
 80:'Entspannen|Unclamp',90:'Ergebnis speichern|Store result',100:'OK, Teil entnehmen|OK, remove part',
 110:'NOK, Teil aussortieren|NOK, reject part',200:'Handbetrieb|Manual',900:'Störung|Fault'
};
const names=['Übersicht|Overview','Ergebnisse|Results','Diagnose|Diagnostics','Service|Service','Meldungen|Alarms'];
const icons=[
 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 'M4 20V10h3v10z M11 20V4h3v16z M18 20v-6h3v6z',
 'M2 12h5l3-9 4 18 3-9h5',
 'M3 7h5m4 0h9M3 17h10m4 0h4 M8 4h4v6H8z M13 14h4v6h-4z',
 'M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20q2 3 4 0',
 'M6 4l13 8-13 8z','M5 5h14v14H5z','M3 4v6h6M3 10a9 9 0 1 1 1 7',
 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5'
];
const icon=i=>'<svg width="17" height="17" viewBox="0 0 24 24" fill="'+([5,6].includes(i)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="'+icons[i]+'"/></svg>';
const cases={
 '':'Normalbetrieb|Normal operation', fLedDim:'LED zu dunkel|Dim LED', fLedOpen:'Unterbrechung|Open circuit',
 fLedShort:'Kurzschluss|Short circuit',fLedHardShort:'Harter Kurzschluss|Hard short',
 fCurrentHigh:'Strom zu hoch|High current', fVoltLow:'Unterspannung|Low voltage',fVoltHigh:'Überspannung|High voltage',
 fLightWire:'Lichtsensor defekt|Light sensor wire', fCurrentWire:'Stromsensor defekt|Current sensor wire',
 fClampStuck:'Spanner blockiert|Clamp stuck',fPinsStuck:'Stifte blockiert|Pins stuck',
 fSupplyOff:'Versorgung aus|Supply off',fRejectMissed:'Abwurf nicht erkannt|Reject sensor missed'
};
const alarms=[
 'Keine Meldung|No active alarms',
 'Not-Halt gedrückt. Not-Halt entriegeln, Reset drücken.|E-stop pressed. Release the E-stop, press Reset.',
 'Schutzhaube während der Prüfung geöffnet. Haube schließen, Reset drücken.|Guard door opened during test. Close the door, press Reset.',
 'Spanner nicht in Position. Druckluft und Spannersensor prüfen, Reset drücken.|Clamp did not reach position. Check air pressure and the clamp sensor, press Reset.',
 'Kontaktstifte nicht in Position. Stifteinheit und Sensoren prüfen, Reset drücken.|Contact pins did not reach position. Check the pin unit and its sensors, press Reset.',
 'Prüfversorgung nicht bereit. Versorgung einschalten, erneut starten.|Test supply not ready. Switch on the test supply, press Start again.',
 'Kurzschluss am Modul. Das Modul ist NOK und kommt in die Ausschussbox.|Short circuit on the part. The part is NOK and goes into the reject box.',
 'Strom- oder Lichtsensorsignal gestört. Leitung und Stecker prüfen, Reset drücken.|Current or light sensor signal broken. Check the sensor wire and plug, press Reset.',
 'Keine Seriennummer. Seriennummer eingeben, erneut starten.|No serial number. Enter the serial, press Start again.',
 'NOK-Modul nicht in der Ausschussbox. Modul einlegen, Reset schaltet die Hupe 30 s stumm.|NOK part not in the reject box. Put it in the box. Reset silences the horn for 30 s.',
 'Modul während der Prüfung entfernt. Modul wieder einlegen, Reset drücken.|Part removed during test. Put the part back, press Reset.',
 'Modul nicht geprüft: erneut prüfen. Bis zum nächsten Start sichtbar.|Part not tested: test again. Shown until the next Start.'
];
const channels=['Spannung|Voltage','Strom|Current','Beleuchtungsstärke|Illuminance'];
const units=['V','A','lx'],digits=[2,3,0];
const code=c=>'F'+String(c).padStart(2,'0');
const severity=c=>!c?'':c===11?'info':[5,6,8,9].includes(c)?'warn':'fault';
const bit=(name,on)=>`<span class="bit"><i class="${on?'filled':''}">${+on}</i>${name}</span>`;
const btn=(action,label,cls='',disabled=false)=>`<button data-action="${action}" class="${cls}" ${disabled?'disabled':''}>${label}</button>`;
const label=(s,inner)=>`<label>${s}${inner}</label>`;
const card=(title,right,inner)=>`<section class="card"><div class="head"><h2>${title}</h2>${right}</div>${inner}</section>`;
function html(id,s){
 const el=$(id);
 if(el && el._html!==s){el.innerHTML=s;el._html=s}
}
function table(headers,rows){
 return rows.length?`<div class="scroll"><table><thead><tr>${headers.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`:
 `<div class="empty">${t('Noch keine Einträge','No entries yet')}</div>`;
}
function toast(msg){
 $('toast').textContent=msg;$('toast').hidden=false;
 clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,3500);
}
function ask(title,message,pin=false){
 return new Promise(resolve=>{
  $('prompt').textContent=title;$('message').textContent=message;
  $('pin').hidden=!pin;$('pin').value='';
  $('cancel').textContent=t('Abbrechen','Cancel');$('yes').textContent=t('Bestätigen','Confirm');
  $('cancel').onclick=()=>$('dialog').close('cancel');
  $('form').onsubmit=e=>{e.preventDefault();$('dialog').close('ok')};
  $('dialog').returnValue='';
  $('dialog').onclose=()=>resolve($('dialog').returnValue==='ok'?(pin?$('pin').value:true):false);
  $('dialog').showModal();(pin?$('pin'):$('cancel')).focus();
 });
}
let revision=0;
async function send(cmd,value){
 if(!connected)return;
 try{
  const res=await fetch('/cmd',{method:'POST',headers:{'Content-Type':'application/json','X-Service':key},
   body:JSON.stringify({cmd,value,serial:draft.trim()})});
  if(res.status===403){key='';if(page===3)openPage(0);toast(t('PIN prüfen','Check PIN'));return}
  if(!res.ok){toast(t('Zustand oder Eingabe prüfen','Check station state or input'));return}
  const out=await res.json();
  if(out.key)key=out.key;
  if(cmd==='cal')toast(t('Kalibrierung gespeichert','Calibration applied'));
  await refresh();
  return true;
 }catch{offline()}
}
async function unlock(){
 if(key)return true;
 const val=await ask(t('Service freigeben','Unlock service'),state.demo?'Demo PIN · 1200':t('Service-PIN eingeben','Enter service PIN'),true);
 return val!==false && await send('login',val);
}
const stepName=n=>n+' · '+tr(steps[n]);
const live=()=>[state.h.uNow,state.h.iNow,state.h.luxNow];
function openPage(i){
 page=i;
 document.documentElement.lang=en?'en':'de';
 $('lang').textContent=en?'DE':'EN';
 html('nav',names.map((s,j)=>btn('page'+j,icon(j)+tr(s),j===page?'selected':'')).join(''));
 $('eyebrow').textContent=t('Prüfplatz 01   /   LED-Endprüfung','Station 01   /   LED end-of-line');
 $('title').textContent=page===0?t('Modulprüfung','Module test'):tr(names[page]);
 $('footer').textContent=t('Lokale Simulation · Python-Modell · 10 ms pro Zyklus','Local simulation · Python model · 10 ms per scan');
 $('page').innerHTML=page===0?`<div class="grid">
 <div class="layout">
 <section class="card scene">
 <div class="head"><h2>${t('Prüfstation','Test fixture')}</h2><div class="line toggle" id="view"></div></div>
 <figure><canvas id="motion" style="position:absolute;inset:0;width:100%;height:100%"></canvas><img id="wide" alt="Lichttest S7" src="/station.png"><img id="detail" hidden alt="LED" src="/detail.png">
 <figcaption>${t('Referenzbild · Schritt 50','Reference render · Step 50')}</figcaption></figure>
 <div class="flags" id="flags"></div></section>
 ${card(t('Prüfauftrag','Test order'),'<span id="orderState" class="tag"></span>',`<div class="pad order">
 <div class="pairs">${label(t('Variante','Variant'),'<select id="variant"><option value="1">LM-12</option><option value="2">LM-24</option></select>')}
 ${label(t('Seriennummer','Serial number'),'<input class="mono" maxlength="20" id="serial" autocomplete="off">')}</div>
 ${label(t('Testszenario','Test scenario'),'<select id="case">'+Object.entries(cases).map(([v,s])=>'<option value="'+v+'">'+tr(s)+'</option>').join('')+'<option disabled value="multi">'+t('Mehrere Fehler','Multiple faults')+'</option></select>')}
 <div class="bar"><span id="progress"></span></div>
 <div class="hint" id="hint"></div><div class="controls" id="controls"></div>
 <div class="controls" id="handling"></div></div>`)}
 </div>
 ${card(t('Messwerte','Measurements'),'<span id="source" class="eyebrow"></span>','<div class="meters" id="meters"></div>')}
 <div id="stats"></div><div id="recent"></div></div>`:
 page===3?servicePage():'<div class="grid" id="body"></div>';
 if(page===0){
  $('serial').value=draft;
  $('serial').oninput=e=>{draft=e.target.value;render()};
  $('variant').onchange=e=>send('variant',+e.target.value);
  $('case').onchange=e=>send('case',e.target.value);
 }
 render();
}
function stats(){
 const h=state.h;
 return '<div class="stats card">'+[t('Geprüft','Tested'),'OK','NOK',t('Abbruch','Aborted'),'FPY'].map((s,i)=>`<div class="stat"><small>${s}</small><b>${[h.total,h.okCount,h.nokCount,h.abortedCount,h.firstTested?number(h.fpy,1)+'%':'-'][i]}</b></div>`).join('')+'</div>';
}
function records(limit){
 return table([t('Zeit','Time'),t('Seriennummer','Serial'),t('Variante','Variant'),t('Ergebnis','Result'),t('Grund','Reason'),'V','A','lx',t('Dauer','Duration'),t('Wiederholung','Retest')],
 state.records.slice(0,limit).map(r=>[r.date.replace('T',' '),r.serial,r.variantName,
 '<span class="tag '+(r.aborted?'info':r.isOk?'':'fault')+'">'+r.verdict+'</span>',r.reason?r.code:'-',
 ...[r.u,r.i,r.lux].map((x,i)=>r.measured?number(x,digits[i]):'-'),sec(r.cycleTime),r.retest?t('Ja','Yes'):'-']));
}
function measures(){
 const {h,records,recipes,io}=state,r=records[0];
 const last=r && [0,10,100,110].includes(h.stepNo);
 const rec=last?recipes.find(x=>x.name===r.variantName):recipes[h.variantNo-1];
 const limits=[[rec.uNom*.95,rec.uNom*1.05],[rec.iMin,rec.iMax],[rec.luxMin,2000]];
 const values=last?[r.u,r.i,r.lux]:live();
 const valid=last?r.measured:io.DQ_TestPower;
 $('source').textContent=last?t('Zuletzt','Last')+' · '+r.serial+' · '+r.variantName+' · '+r.verdict:
   (valid?'LIVE':t('Warten auf Messung','Awaiting measurement'))+' · '+rec.name;
 html('meters',values.map((v,i)=>{
  const [a,b]=limits[i],d=digits[i],u=units[i],max=[30,2,2000][i];
  const pct=x=>Math.min(100,Math.max(0,100*x/max));
  const ok=v>=a && (i===2||v<=b);
  return `<div class="meter"><div class="line"><strong>${tr(channels[i])}</strong>
  <div class="value">${valid?number(v,d):'-'} <span>${u}</span></div></div>
  <div class="scale"><div class="band" style="left:${pct(a)}%;width:${pct(b-a)}%"></div>
  ${valid?'<div class="tick '+(ok?'':'bad')+'" style="left:'+pct(v)+'%"></div>':''}</div>
  <div class="line"><small>${t('Soll','Target')} · ${i===2?'≥ '+a:number(a,d)+'-'+number(b,d)} ${u}</small>
  <small>${valid?(ok?'OK':t('Abweichung','Out of range')):last?t('Nicht gemessen','Not measured'):'-'}</small></div></div>`;
 }).join(''));
}
function overview(){
 const {sim,h,io,records:log}=state,n=h.stepNo,ready=n===10,busy=n>=20&&n<=90;
 for(const id of ['motion','wide','detail'])$(id).hidden=detail!==id;
 $('motion').parentElement.querySelector('figcaption').hidden=detail==='motion';
 if(detail==='motion')runFixture($('motion'));
 html('view',btn('motion','3D',detail==='motion'?'active':'')+btn('wide',t('Bild','Photo'),detail==='wide'?'active':'')+btn('detail','Detail',detail==='detail'?'active':''));
 html('flags',[['Modul|Part',io.DI_PartPresent],['Haube zu|Guard closed',io.DI_GuardClosed],['Gespannt|Clamped',io.DI_ClampClosed],['Kontakt|Pins down',io.DI_PinsDown],['Versorgung|Power',io.DQ_TestPower]].map(([s,b])=>bit(tr(s),b)).join(''));
 $('variant').value=h.variantNo;
 const enabled=Object.keys(cases).filter(k=>sim[k]);
 $('case').value=enabled.length>1?'multi':enabled[0]||'';
 for(const id of ['variant','case','serial'])$(id).disabled=!ready;
 $('orderState').textContent=tr(steps[n]);
 $('orderState').className='tag '+([110,900].includes(n)?'fault':'');
 $('progress').style.width=(n===100||n===110?100:busy?Math.min(96,8+state.cycle/30):0)+'%';
 const invalid=!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,19}$/.test(draft.trim());
 let hint=tr(steps[n]);
 if(ready)hint=!sim.partIn?t('Modul einlegen.','Load a module.'):sim.guardOpen?t('Schutzhaube schließen.','Close the guard.'):invalid?t('Seriennummer prüfen. Mit Buchstabe oder Ziffer beginnen.','Check serial. Start with a letter or digit.'):t('Modul eingelegt. Prüfung starten.','Module loaded. Start the test.');
 if(busy)hint=stepName(n)+' · '+sec(state.cycle)+(n===50?' · '+state.samples+'/10':'');
 if(n===100)hint=t('OK · Modul entnehmen.','OK · Remove the tested module.');
 if(n===110)hint=log[0].code+' · '+t('Modul in die Ausschussbox legen.','Place the module in the reject box.');
 if(n===900)hint=tr(alarms[h.fault]);
 if(n===200)hint=t('Handbetrieb im Service steuern.','Use Service for manual operation.');
 $('hint').textContent=hint;
 let main=n===100?btn('remove',t('Entnehmen','Unload'),'primary start'):
 n===110?btn('putInReject',t('In Ausschussbox','Place in reject box'),'primary start'):
 n===200?btn('page3','Service','primary start'):
 !sim.partIn&&ready?btn('load',t('Modul einlegen','Load module'),'primary start'):
 btn('start',icon(5)+t('Prüfung starten','Start test'),'primary start',!ready||sim.guardOpen||invalid);
 html('controls',main+btn('stop',icon(6)+'Stop','',!busy)+btn('reset',icon(7)+'Reset','',sim.estop||sim.guardOpen||!(h.fault||h.warning===9)));
 html('handling',btn('guardOpen',sim.guardOpen?t('Haube schließen','Close guard'):t('Haube öffnen','Open guard'))+
 (enabled.length?btn('clear',t('Fehler löschen','Clear faults')):'')+
 (ready&&sim.partIn?btn('remove',t('Entnehmen','Unload')):''));
 measures();html('stats',stats());
 html('recent',card(t('Letzte Prüfungen','Recent tests'),btn('page1',t('Alle anzeigen','View all')),records(3)));
}
function diagnostics(){
 const {io,stepMs,trace,h}=state;
 const digital=(s,prefix)=>card(s,'','<div class="pad bits">'+Object.keys(io).filter(k=>k.startsWith(prefix)).map(k=>bit(k,io[k])).join('')+'</div>');
 return card(stepName(h.stepNo),'ET · '+stepMs+' ms',table(['Tag','Raw',t('Skaliert','Scaled')],['AI_Voltage','AI_Current','AI_Light'].map((k,i)=>[k,io[k],number(live()[i],digits[i])+' '+units[i]])))+
 '<div class="layout">'+digital(t('Eingänge','Inputs'),'DI_')+digital(t('Ausgänge','Outputs'),'DQ_')+'</div>'+
 card(t('Schrittverlauf','Step trace'),t('Letzte 40 Wechsel','Last 40 transitions'),table(['ms',t('Schritt','Step'),'DQ_TestPower'],trace.map(([ts,n,p])=>[ts,stepName(n),p])));
}
function servicePage(){
 const h=state.h;
 return `<div class="grid">${card(t('Handbetrieb','Manual controls'),btn('lock',t('Sperren','Lock')),'<div class="pad grid" id="manual"></div>')}
 ${card(t('Fehlersimulation','Fault injection'),btn('clear',t('Alle löschen','Clear all')),'<div class="pad tabs" id="faults"></div>')}
 ${card(t('Kalibrierung','Calibration'),'<small>'+t('Nur im Handbetrieb bei ausgeschalteter Prüfspannung','Manual mode with test power off only')+'</small>',
 '<div class="pad grid">'+channels.map((s,i)=>'<div class="pairs">'+[h.calGain[i],h.calOffset[i]].map((v,j)=>label(tr(s)+(j?' · Offset ('+units[i]+')':' · Gain'),'<input type="number" step="any" id="cal'+(i+3*j)+'" value="'+v+'" min="'+(j?[-3,-.2,-200][i]:.5)+'" max="'+(j?[3,.2,200][i]:1.5)+'">')).join('')+'</div>').join('')+'<div id="apply"></div></div>')}
 </div>`;
}
function service(){
 const {h,io,sim}=state,m=h.stepNo===200,ready=m&&sim.partIn&&!sim.guardOpen;
 html('manual','<div class="controls">'+btn('manual',m?t('Automatik','Switch to auto'):t('Handbetrieb','Switch to manual'),'primary',![10,200].includes(h.stepNo))+
 btn(sim.partIn?'remove':'load',sim.partIn?t('Entnehmen','Unload'):t('Einlegen','Load'),'',![10,200,900].includes(h.stepNo)||sim.partIn&&(!io.DI_ClampOpen||h.stepNo===900))+
 btn('guardOpen',sim.guardOpen?t('Haube schließen','Close guard'):t('Haube öffnen','Open guard'))+
 btn('reset','Reset','',sim.guardOpen||sim.estop||!h.fault)+'</div>'+
 '<div class="controls">'+[['manClamp','Spannen|Close clamp','Lösen|Open clamp',ready],['manPins','Stifte senken|Lower pins','Stifte heben|Raise pins',ready&&io.DI_ClampClosed&&h.manClamp],['manPower','Einschalten|Power on','Ausschalten|Power off',ready&&io.DI_PinsDown&&h.manPins&&io.DI_SupplyReady]].map(([k,a,b,ok])=>btn(k,tr(h[k]?b:a),h[k]?'on':'',!m||(!h[k]&&!ok))).join('')+'</div><small>'+
 t('Einlegen → Haube schließen → Spannen → Stifte senken → Einschalten','Load → Close guard → Clamp → Lower pins → Power on')+'</small><div class="line">'+live().map((x,i)=>'<strong>'+number(x,digits[i])+' '+units[i]+'</strong>').join('')+'</div>');
 html('faults',Object.keys(cases).slice(1).map(k=>btn('inject:'+k,tr(cases[k])+' · '+Number(sim[k]),sim[k]?'warn':'')).join(''));
 html('apply',btn('cal',t('Werte übernehmen','Apply calibration'),'primary',!m||io.DQ_TestPower));
}
function events(){
 const list=alarmHistory?state.history:state.active;
 return card(t('Stationsmeldungen','Station events'),'<div class="toggle line">'+btn('active',t('Aktiv','Active')+' · '+state.active.length,!alarmHistory?'active':'')+btn('history',t('Verlauf','History'),alarmHistory?'active':'')+'</div>',
 list.map(a=>`<div class="event"><span class="tag ${severity(a.code)}">${code(a.code)}</span> <strong>${tr(alarms[a.code])}</strong>
 <p>${a.start.replace('T',' ')} ${a.end?' → '+a.end.replace('T',' '):''}</p>
 <small>${a.ack?t('✓ Quittiert','✓ Acknowledged'):t('○ Nicht quittiert','○ Unacknowledged')}</small></div>`).join('')||'<div class="empty">'+tr(alarms[0])+'</div>');
}
function render(){
 if(!state)return;
 const {h,sim}=state,c=h.fault||h.warning;
 $('online').textContent=t('Verbunden','Connected');
 $('mode').textContent=sim.manual?t('HAND','MANUAL'):'AUTO';
 $('step').textContent=stepName(h.stepNo);
 $('status').className=severity(c);
 $('alert').textContent=(c?code(c)+' · ':'')+tr(alarms[c]);
 $('user').textContent=key?'Service':t('Bediener','Operator');
 $('clock').textContent=new Date().toLocaleTimeString('de-DE');
 let actions=page===1?'<a class="btn" href="/results.csv" download="Lichttest.csv">'+icon(8)+'CSV</a>'+btn('shift',t('Neue Schicht','New shift'),'',h.stepNo!==10):
 page===4?btn('ack',t('Alle quittieren','Acknowledge all'),'',!state.active.some(a=>!a.ack)):'';
 if(page===0||page===3)actions+=btn('estop',sim.estop?t('Not-Halt entriegeln','Release E-stop'):t('Not-Halt','E-stop'),'danger');
 html('actions',actions);
 if(page===0)overview();
 if(page===1)html('body',stats()+card(t('Prüfprotokoll','Test history'),'<small>'+state.records.length+' / 100 · '+t('Nur aktuelle Sitzung','Current session only')+'</small>',records(100)));
 if(page===2)html('body',diagnostics());
 if(page===3)service();
 if(page===4)html('body',events());
}
function offline(){
 connected=false;
 $('status').className='fault';$('online').textContent='Offline';
 $('alert').textContent=t('Keine Verbindung · Anzeige angehalten','Disconnected · Display frozen');
 $('page').inert=$('actions').inert=$('nav').inert=true;
}
async function refresh(){
 const ticket=++revision;
 try{
  const res=await fetch('/state',{signal:AbortSignal.timeout(2400)});
  const data=await res.json();
  if(ticket!==revision)return;
  const first=!state;
  if(!connected) $('page').inert=$('actions').inert=$('nav').inert=false;
  connected=true;state=data;
  if(serialRef!==data.h.serial||previousStep===100&&data.h.stepNo===10){
   serialRef=draft=data.h.serial;
   if($('serial'))$('serial').value=draft;
  }
  previousStep=data.h.stepNo;
  if(first)openPage(0);else render();
 }catch(e){if(ticket===revision){console.error(e);offline()}}
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');
 if(!b||!state||!connected)return;
 const a=b.dataset.action,{sim,h}=state;
 if(b.id==='lang'){en=!en;localStorage.lang=en?'en':'de';openPage(page);return}
 if(b.id==='alert'){alarmHistory=false;openPage(4);return}
 if(!a)return;
 if(a.startsWith('page')){
  const id=+a.slice(4);
  if(id===3&&!await unlock())return;
  openPage(id);return;
 }
 if(a==='lock'){key='';openPage(0);return}
 if(['motion','wide','detail'].includes(a)){detail=a;render();return}
 if(a==='active'||a==='history'){alarmHistory=a==='history';render();return}
 if(a==='shift'&&(!await unlock()||!await ask(t('Neue Schicht','New shift'),t('Zähler zurücksetzen? Prüfprotokoll bleibt erhalten.','Reset counters? Test history is retained.'))))return;
 if(a==='cal'){
  const inputs=Array.from({length:6},(_,i)=>$('cal'+i));
  if(inputs.some(el=>!el.value||!el.reportValidity())){toast(t('Werte prüfen','Check values'));return}
  return send('cal',inputs.map(el=>el.valueAsNumber));
 }
 if(a.startsWith('inject:'))return send('inject',a.split(':')[1]);
 if(['estop','guardOpen','manual'].includes(a))return send(a,!sim[a]);
 if(a.startsWith('man'))return send(a,!h[a]);
 if(a==='start')return send(a,+$('variant').value);
 await send(a);
});
async function poll(){
 await refresh();
 setTimeout(poll,!connected?1300:document.hidden?1000:state.h.stepNo===10?320:100);
}
// Display only. The Python station owns every actuator command.
const runFixture=(()=>{
 let cv,closeView=false,clamp=0,pins=0,door=0,last=0,dropStart=-1000,prior=false,reject=false,frame=0;
 const move=(x,on,d,ms)=>Math.max(0,Math.min(1,x+(on?1:-1)*d/ms));
// Display only. Orthographic projection of cuboids in world coordinates, y up.
// Greys for equipment, colour only for abnormal states (see HMI-Style.md).
const C={ink:'#1A1A1A',dark:'#505050',mid:'#8C8C8C',light:'#B4B4B4',pale:'#C8C8C8',alarm:'#B00020',warn:'#F2C200',green:'#2E9E4F'};
function rig(canvas,w,h,angle=.32,elevation=.52){
 const c=canvas.getContext('2d'),d=window.devicePixelRatio||1;
 const W=Math.round(canvas.clientWidth*d),H=Math.round(canvas.clientHeight*d);
 if(canvas.width!==W||canvas.height!==H){canvas.width=W;canvas.height=H}
 const k=Math.min(W/w,H/h);
 c.setTransform(k,0,0,k,W/2,H/2);
 c.fillStyle='#E8E8E8';c.fillRect(-W/k,-H/k,2*W/k,2*H/k);
 const P=(x,y,z)=>[x*Math.cos(angle)-z*Math.sin(angle),(z*Math.cos(angle)+x*Math.sin(angle))*Math.sin(elevation)-y*Math.cos(elevation)];
 function poly(points,color){
  c.beginPath();for(let p of points)c.lineTo(...P(...p));c.closePath();c.fillStyle=color;c.fill()
 }
 function box(x,y,z,a,b,r,color,alpha=1){
  const l=x-a/2,u=x+a/2,f=z+r/2,t=z-r/2,m=y+b;
  c.globalAlpha=alpha;
  const side=[[u,y,t],[u,m,t],[u,m,f],[u,y,f]],front=[[l,y,f],[l,m,f],[u,m,f],[u,y,f]];
  poly(side,color);poly(side,'#0000003a');poly(front,color);poly(front,'#0000001a');
  poly([[l,m,t],[u,m,t],[u,m,f],[l,m,f]],color);
  c.globalAlpha=1
 }
 function label(x,y,z,s,color=C.ink,size=14){
  c.font='bold '+size+'px "Segoe UI",Arial,sans-serif';c.textAlign='center';c.fillStyle=color;c.fillText(s,...P(x,y,z))
 }
 for(let i=-750;i<=750;i+=50){
  box(i,-88,0,.7,0,1600,'#D2D2D2');box(0,-88,i,1600,0,.7,'#D2D2D2')
 }
 return {box,label,c,P}
}
function bench(f,drop,model){
 const [step,clamp,pins,door,part,power,,,lux,g,y,r]=f;
 const {box:b,label:L,c,P}=rig(cv,closeView?440:730,closeView?218:448,closeView?.14:.37,closeView?.62:.48);
 c.translate(0,closeView?26:49);b(0,-83,0,410,40,205,C.dark);b(0,-43,0,420,9,212,C.light);
 for(let x of [-158,158]){b(x,-34,-76,14,177,14,C.light);b(x,-34,85,9,177,9,C.light)}
 b(0,138,-76,328,9,14,C.light);
 b(0,-34,-58,28,143,25,C.dark);
 b(0,88,-35,118,22,82,C.mid);
 b(0,58-35*pins,-4,20,40+35*pins,18,C.light);
 b(0,42-35*pins,0,112,16,36,C.dark);
 b(0,-34,0,242,16,96,C.mid);
 for(let s of [-1,1]){
  b(130*s,-18,0,39,39,50,C.mid);b((100-13*clamp)*s,-8,0,32+26*clamp,12,16,C.light);
  b((80-26*clamp)*s,-16,0,11,30,46,C.dark);
  b(36*s,33-32*pins,0,6,9-3*pins,7,C.pale)
 }
 b(-245,-83,20,95,98,110,C.light);b(-245,15,20,82,1,96,C.dark);
 L(-245,-25,78,'NOK',C.ink,16);
 if(part||drop>0&&drop<1){
  const x=-245*drop,h=-18+Math.sin(drop*Math.PI)*100-15*drop,lit=power&&lux>0;
  b(x,h,0,96,19,53,'#6E6E6E');
  for(const s of [-1,1])b(x+36*s,h+19,0,9,1,10,C.pale);
  if(lit){
   const [u,v]=P(x,h+24,14),glow=c.createRadialGradient(u,v,0,u,v,40+lux/20);
   glow.addColorStop(0,'#FFFFFF');glow.addColorStop(1,'#FFFFFF00');
   c.fillStyle=glow;c.fillRect(u-120,v-120,240,240)
  }
  for(let i of [-20,0,20])b(x+i,h+19,13,13,6,13,lit?'#FFFFFF':'#A0A0A0')
 }
 b(0,-34+door*117,88,314,162,3,'#FFFFFF',.3);b(0,-31+door*117,88,314,6,5,C.mid);
 b(0,-25+door*117,92,55,7,9,C.dark);
 b(198,-34,-55,9,94,9,C.dark);
 [[g,C.green,'GN'],[y,C.warn,'YE'],[r,C.alarm,'RD']].forEach(([on,col,s],k)=>{
  b(198,60+k*24,-55,25,22,25,on?col:C.mid);L(250,64+k*24,-55,(on?'\u25A0 ':'\u25A1 ')+s,C.ink,12)
 });
 if(step===900&&state.h.fault)L(-230,82,0,code(state.h.fault),C.alarm,23);
 L(160,-56,107,model,'#FFFFFF',14)
}

 function animate(now){
  frame=0;
  if(!connected||!cv?.isConnected||cv.hidden||document.hidden)return;
  const {h,sim,io}=state,d=Math.min(now-last,100);last=now;
  const target=[io.DQ_ClampClose&&!sim.fClampStuck,io.DQ_PinsDown&&!sim.fPinsStuck,!io.DI_GuardClosed];
  clamp=move(clamp,target[0],d,400);pins=move(pins,target[1],d,300);door=move(door,target[2],d,400);
  if(prior&&!io.DI_PartPresent&&reject)dropStart=now;
  prior=io.DI_PartPresent;reject=h.stepNo===110;
  const drop=(now-dropStart)/720;
  bench([h.stepNo,clamp,pins,door,prior,io.DQ_TestPower,h.uNow,h.iNow,h.luxNow,io.DQ_LampGreen,io.DQ_LampYellow,io.DQ_LampRed],drop<1?drop:0,h.variantNo===2?'LM-24':'LM-12');
  if(drop<1||[clamp,pins,door].some((x,i)=>x!==Number(target[i])))frame=requestAnimationFrame(animate)
 }
 return canvas=>{cv=canvas;if(!frame)frame=requestAnimationFrame(animate)}
})();

poll();
