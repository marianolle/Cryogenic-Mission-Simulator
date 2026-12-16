"use strict";
// Standalone Streamlit component. No external scripts; browser edits pending commands.
// The Python engine owns the actual simulation state.
const $=id=>document.getElementById(id);
const cvs=$("view"),ctx=cvs.getContext("2d");
const spacecraftArt=new Image();spacecraftArt.src="spacecraft.png";
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,Number(x)||0));
const n=(x,d=1)=>Number(Math.abs(x||0)<.5*10**(-d)?0:x).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const reduced=matchMedia("(prefers-reduced-motion: reduce)");
let args=null, data={}, mode="", controls={}, pending=null, context="", disabled=false, automatic=false;
let oldFills=[], lastFills=[], oldPressure=[], lastPressure=[], transitionStart=0, lastContext="", lastStatus="", alertStart=0;
let lastHeight=-1, drawn=0, dragInProgress=false;
let launchAt=0, worldRun="", outcomeContext="";
const designing=()=>mode==="shield"||mode==="loadout";
let frames=[], frameIndex=0, playing=false, replayStart=0, replayFrom=0, speed=1, interval="medium", running=false;
let seenFrame=-1,cruise=false,cruiseNext=0;
let currentView="systems";
function selectView(view){currentView=view;$("visualStage").dataset.view=view;for(const b of $("viewTabs").querySelectorAll("button"))b.setAttribute("aria-pressed",String(b.dataset.view===view));height();}
for(const b of $("viewTabs").querySelectorAll("button"))b.onclick=()=>selectView(b.dataset.view);
let audio=null,sound=false,lastCue="";
try{sound=localStorage.getItem("cryogenic_sound")==="on"}catch{}
function soundLabel(){$("soundToggle").textContent=sound?"Sound on":"Sound off";$("soundToggle").setAttribute("aria-pressed",String(sound))}
function cue(type){
  if(!sound)return;
  try{
    const C=window.AudioContext||window.webkitAudioContext;if(!C)return;audio=audio||new C();if(audio.state==="suspended")audio.resume().catch(()=>{});
    const patterns={select:[[440,.065]],command:[[320,.07],[560,.12]],alert:[[590,.10],[380,.10],[590,.14]],success:[[392,.10],[523,.10],[659,.18]],end:[[330,.12],[220,.18]],telemetry:[[480,.08]]};
    let at=audio.currentTime+.014;
    for(const [f,d] of patterns[type]||patterns.select){const osc=audio.createOscillator(),gain=audio.createGain();osc.type="sine";osc.frequency.value=f;gain.gain.setValueAtTime(0,at);gain.gain.linearRampToValueAtTime(.065,at+.012);gain.gain.exponentialRampToValueAtTime(.001,at+d);osc.connect(gain);gain.connect(audio.destination);osc.start(at);osc.stop(at+d+.01);at+=d+.04}
  }catch{}
}
$("soundToggle").onclick=()=>{sound=!sound;try{localStorage.setItem("cryogenic_sound",sound?"on":"off")}catch{}soundLabel();if(sound)cue("select")};
soundLabel();
function environmentPreview(){
  if(!data.contingency_active){const f=data.attitudes?.[controls.attitude]||[1,1];return [data.base_available*f[1],data.base_multiplier*f[0]];}
  const f=data.contingency_modes?.[controls.stance]||[1.6,.75];return [data.base_available*f[1],data.base_multiplier*f[0]];
}
function previewBudget(){let [a,m]=environmentPreview();return budget(controls.cap,controls.split,a,m,data.tanks)}
function renderHud(view){
  const h=$("hud");h.hidden=designing();if(h.hidden)return;
  const values=[
    ["Mission elapsed",clamp(view.progress),mode==="storage"?"Day "+n(view.day,1)+" / "+n(view.duration,0):n(view.minutes,1)+" / 240 min",false],
    [mode==="storage"?"Usable reserve":"Delivery goal",mode==="storage"?clamp(view.retention/100):clamp(view.delivered/view.target),mode==="storage"?n(view.retention,1)+"% · target "+n(view.target,0)+"%":n(view.delivered,0)+" / "+n(view.target,0)+" kg",mode==="storage"&&view.retention<view.target],
    ["Energy remaining",view.budget==null?1:view.budget>0?clamp(1-view.energy/view.budget):0,view.budget==null?n(view.energy,1)+" kWh used":n(Math.max(0,view.budget-view.energy),1)+" kWh left",view.budget!=null&&view.energy>view.budget*.85]
  ];
  h.replaceChildren();
  for(const [label,portion,value,warn] of values){const card=node("div","hud-cell"),row=node("div","hud-label"),bar=node("div","hud-meter"),fill=node("i",warn?"danger":"");row.append(node("span","",label),node("strong","",value));fill.style.width=clamp(portion)*100+"%";bar.append(fill);card.append(row,bar);h.append(card)}
}
function actionButton(label,fn,disabledFlag=false,cls="ops-button"){
  const b=node("button",cls,label);b.type="button";b.disabled=disabledFlag;b.onclick=fn;return b;
}
function renderOrientation(){
  const p=$("orientation");p.hidden=mode!=="storage"||!!data.contingency_active||!!data.finished;p.replaceChildren();if(p.hidden)return;
  p.append(node("div","controls-title","Spacecraft attitude · heat / power"));
  const row=node("div","attitude-row");
  for(const [key,label] of [["nominal","Nominal"],["shade","Shade"],["deep_shade","Deep shade"]]){
    const f=data.attitudes?.[key]||[1,1],b=actionButton(label,()=>commit({attitude:key}),disabled||running,"attitude-button"+(controls.attitude===key?" selected":""));
    b.setAttribute("aria-pressed",String(controls.attitude===key));b.append(node("small","",Math.round(100*f[0])+"% / "+Math.round(100*f[1])+"%"));row.append(b);
  }p.append(row);
}
function requestForecast(){
  if(running||disabled)return;
  cruise=false;stopPlayback();cue("command");
  const id=window.crypto?.randomUUID?crypto.randomUUID():Date.now()+"-forecast";
  const values={...controls,forecast:true};
  if(automatic&&mode==="storage")delete values.split;
  pending={id,context,values:{...controls}};running=true;
  post("streamlit:setComponentValue",{value:{id,context,mode,values},dataType:"json"});renderOperations();updateDeck();
}
function renderOperations(){
  const p=$("operations");p.hidden=designing();p.replaceChildren();if(p.hidden)return;
  const storage=mode==="storage",age=storage?data.day:data.minutes;
  const stages=data.stages||[],next=stages.find(s=>s.at>age+1e-8);
  const header=node("div","ops-header");
  const objective=node("div","ops-objective");
  objective.append(node("b","",data.finished?"Flight debrief":next?.title||"Complete your mission"),node("span","",next?next.brief:"Track your objectives and preserve resources."));
  header.append(objective);p.append(header);
  const route=node("div","checkpoint-track");
  for(const s of stages.slice(0,12)){const dot=node("span",s.at<=age+1e-8?"done":s===next?"next":"");dot.textContent=(storage?"D":"M")+n(s.at,0);dot.title=s.title;route.append(dot)}if(stages.length)p.append(route);
  const goals=node("div","ops-goals");
  const criteria=storage?[
    ["Retention",n(data.retention,1)+" / "+n(data.target,0)+"%",data.retention>=data.target],
    ...(data.mass_target!=null?[["Burn reserve",n(data.reserve,0)+" / "+n(data.mass_target,0)+" kg",data.reserve>=data.mass_target]]:[]),
    ["Energy",n(data.energy,1)+" / "+n(data.budget,0)+" kWh",data.budget==null||data.energy<=data.budget],
  ]:[["Delivered",n(data.delivered,1)+" / "+n(data.target,0)+" kg",data.delivered>=data.target],["Vented",n(data.vented,2)+" / "+n(data.vent_limit,0)+" kg",data.vented<=data.vent_limit],["Line readiness",data.first_conditioned===false?"Failed at first flow":data.first_conditioned===true?"Confirmed":data.lines?.every(l=>l.temperature-l.donor<=data.line_margin)?"Ready":"Chill before flow",data.first_conditioned===true||data.first_conditioned==null&&data.lines?.every(l=>l.temperature-l.donor<=data.line_margin)]];
  if(storage&&data.progress>.02&&data.budget!=null&&!data.finished){
    const projected=data.energy/data.progress;
    criteria.push(["Energy pace",n(projected,0)+" kWh est.",projected<=data.budget]);
  }
  for(const [label,value,ok] of criteria){const c=node("div","ops-goal "+(ok?"good":"caution"));c.append(node("span","",label),node("strong","",value));goals.append(c)}p.append(goals);
  const forecastHead=node("div","forecast-head");forecastHead.append(node("b","","Compare flight strategies"),actionButton(running&&pending&&!pending.execute?"Calculating…":"Simulate plans",requestForecast,disabled||running));p.append(forecastHead);
  const plans=node("div","strategy-grid");
  const rows=data.strategies||[];
  if(rows.length){
    for(const r of rows){
      const c=node("div","strategy-card"+(r.failed?" unsafe":""));
      c.append(node("b","",r.name),node("small","",storage?n(r.hours,1)+" h trial":n(r.minutes,1)+" min trial"),
        node("strong","",(r.reserve>=0?"+":"")+n(r.reserve,2)+" kg"),node("small","",n(r.energy,2)+" kWh · "+n(r.vented,3)+" kg vented"));
      if(storage)c.append(node("small","",r.cap+"% cooling · "+(data.contingency_active?"Anomaly response":({nominal:"Nominal",shade:"Shade",deep_shade:"Deep shade"}[r.attitude]||r.attitude))),node("small","","Final high pressure: "+n(r.pressure,1)+" kPa"));
      else if(r.action==="Transfer propellant"&&!r.conditioned)c.append(node("small","warning","First flow may fail conditioning goal"));
      const b=actionButton("Load plan",()=>{interval="medium";commit(storage?{cap:r.cap,split:r.split,attitude:r.attitude}:{action:r.action,rate:r.rate,line:r.line});selectView("systems");},disabled||running||r.failed,"ops-button load-plan");c.append(b);plans.append(c);
    }
    p.append(plans,node("small","ops-disclaimer","Model forecasts to next checkpoint or 24 h / 15 min. Load sets controls; Execute commits physics."));
  }else p.append(node("div","ops-empty",data.forecast_error||"Try three strategies on copies of the current spacecraft. Compare actual modeled reserve, vent losses and electrical energy; no mission time advances."));
  if(storage&&!data.finished){
    const pred=node("div","prediction-box"),stats=data.prediction_stats||{};
    pred.append(node("b","","Predict next command"),node("small","",n(stats.correct||0,0)+"/"+n(stats.attempts||0,0)+" correct · "+n(stats.streak||0,0)+" streak"+(data.last_prediction===true?" · Last correct!":data.last_prediction===false?" · Last incorrect":"")));
    const row=node("div","prediction-row");
    for(const value of ["Reserve stays approximately constant","Usable reserve falls","Skip prediction"]){
      const b=actionButton(value==="Skip prediction"?"Skip":value.startsWith("Reserve stays")?"Reserve stable":"Reserve falls",()=>commit({prediction:value}),disabled||running,"ops-button"+(controls.prediction===value?" selected":""));
      b.setAttribute("aria-pressed",String(controls.prediction===value));row.append(b);
    }pred.append(row);p.append(pred);
  }
}
// Service bay: physically connect an operations cartridge. This loads real command
// settings only. The solver awards XP after an executed interval meets its criteria.
let serviceRun="",serviceChoice="",awardSeen="",awardTimer=0;
$("missionXP").onclick=()=>selectView("service");
function serviceModules(){
 if(mode==="refuel")return [
   {id:"chill",title:"Chill circuit",port:"Thermal line",icon:"❄",detail:"100% line cooling",cmd:{action:"Precondition lines",line:100},interval:"medium"},
   {id:"gentle",title:"Metering valve",port:"Transfer manifold",icon:"◉",detail:"0.05 kg/s · 50% line share",cmd:{action:"Transfer propellant",rate:.05,line:50},interval:"medium"},
   {id:"fast",title:"High-flow valve",port:"Transfer manifold",icon:"»",detail:"0.15 kg/s · 25% line share",cmd:{action:"Transfer propellant",rate:.15,line:25},interval:"medium"},
   {id:"hold",title:"Standby relay",port:"Power bus",icon:"⏸",detail:"No propellant transfer",cmd:{action:"Hold / storage"},interval:"medium"}];
 const mods=[
   {id:"balance",title:"Balance controller",port:"Power bus",icon:"⎓",detail:"Full cap · demand-based split",cmd:{cap:100,split:data.recommended},interval:"short"},
   {id:"economy",title:"Eco relay",port:"Power bus",icon:"⚡",detail:"50% cap · demand-based split",cmd:{cap:50,split:data.recommended},interval:"medium"},
   {id:"shade",title:"Sunshade actuator",port:"Attitude interface",icon:"◐",detail:data.contingency_active?"110% heat · 60% power":"72% heat · 65% power",cmd:{attitude:"shade",stance:"shade",cap:100,split:data.recommended},interval:"short"},
   {id:"track",title:"Sun-tracking servo",port:"Attitude interface",icon:"☀",detail:data.contingency_active?"160% heat · 100% power":"Nominal heat and power",cmd:{attitude:"nominal",stance:"sun_track",cap:100,split:data.recommended},interval:"short"}
 ];return mods;
}
function patchModule(mod,port){
 if(disabled||running||data.finished)return;
 if(mod.port!==port){$("patchMessage").textContent="Connector mismatch · "+mod.title+" fits the "+mod.port+".";return;}
 interval=mod.interval;
 commit({...mod.cmd});serviceChoice=mod.id;renderService();cue("select");
 $("patchMessage").textContent=mod.title+" connected. Controls loaded; execute to test the outcome.";
}
function renderService(){
 const el=$("service"),xp=$("missionXP");el.hidden=designing();xp.hidden=designing();if(designing())return;
 if(serviceRun!==worldRun){serviceRun=worldRun;serviceChoice="";}
 const tasks=data.tasks||[],earned=tasks.filter(t=>t.earned),total=earned.reduce((a,t)=>a+t.xp,0);
 xp.textContent="✦ "+total+" XP";xp.title="Open the mission challenge deck";
 el.replaceChildren();
 const top=node("div","service-header"),title=node("div");
 title.append(node("strong","",mode==="refuel"?"Docking operations":"Spacecraft service bay"),node("small","","Patch a module into its matching port, then execute the command."));
 top.append(title,node("div","xp-meter",earned.length+"/"+tasks.length+" challenges"));el.append(top);
 const map=node("div","journey-map"),dots=node("div","journey-stages"),progress=clamp(data.progress);
 const names=mode==="refuel"?["Rendezvous","Transfer","Handover"]:data.mission?.includes("Lunar")?["Commission","Surface ops","Handover"]:data.mission?.includes("Mars")?["Earth","Cruise","Mars"]:["Departure","Cruise","Arrival"];
 const track=node("div","journey-track"),fill=node("i","","");fill.style.width=(progress*100)+"%";track.append(fill);
 const marker=node("span","journey-marker","◆");marker.style.left=(progress*100)+"%";track.append(marker);
 for(const v of names)dots.append(node("span","",v));map.append(dots,track);el.append(map);
 const work=node("div","service-work"),inv=node("div","module-rack"),bay=node("div","patch-bay");
 const mods=serviceModules();
 const selected=mods.find(m=>m.id===serviceChoice);
 // Manual overrides or a changing demand-based split invalidate the displayed patch.
 if(selected&&Object.entries(selected.cmd).some(([k,v])=>
     !(k==="split"&&automatic||k==="stance"&&!data.contingency_active||k==="attitude"&&data.contingency_active)
     &&controls[k]!==v))serviceChoice="";
 for(const mod of mods){
    const b=node("button","circuit-module"+(mod.id===serviceChoice?" wired":""),mod.icon+"  "+mod.title);
    b.type="button";b.draggable=!disabled&&!running;b.disabled=disabled||running;
    b.append(node("small","",mod.detail));b.title="Drag to "+mod.port+" or click to connect";
    b.ondragstart=e=>{e.dataTransfer.setData("text/plain",JSON.stringify({group:"service",value:mod.id}));e.dataTransfer.effectAllowed="move"};
    b.onclick=()=>patchModule(mod,mod.port);inv.append(b);
 }
 const art=node("img","service-ship");art.src="spacecraft.png";art.alt="Spacecraft systems illustration";bay.append(art);
 const ports=mode==="refuel"?["Thermal line","Transfer manifold","Power bus"]:["Power bus","Attitude interface"];
 for(const port of ports){
    const current=mods.find(x=>x.id===serviceChoice&&x.port===port);
    const z=node("div","patch-port"+(current?" connected":""),current?"✓ "+current.title:"◉ "+port);
    z.dataset.port=port;z.setAttribute("aria-label","Connection port: "+port);
    z.ondragover=e=>{if(!disabled&&!running){e.preventDefault();z.classList.add("over")}};
    z.ondragleave=()=>z.classList.remove("over");
    z.ondrop=e=>{e.preventDefault();z.classList.remove("over");try{const v=JSON.parse(e.dataTransfer.getData("text/plain"));const mod=mods.find(x=>x.id===v.value);if(v.group==="service"&&mod)patchModule(mod,port)}catch{}};
    bay.append(z);
 }
 work.append(inv,bay);el.append(work);
 const speech=node("div","patch-message",data.finished?"Flight ended. Review your achievements.":serviceChoice?"Module connected for preview. Execute to apply the physics.":data.contingency_active?"Flight director: attitude control anomaly. Connect a sunshade or tracking servo.":data.fault?"Engineering: a power fault reduced capacity. Route surviving power; this does not restore lost capacity.":mode==="refuel"?"Docking officer: condition the lines before you transfer.":"Flight director: try the balance controller, or save energy with the eco relay.");
 speech.id="patchMessage";speech.setAttribute("role","status");el.append(speech);
 const cards=node("div","task-cards");
 for(const t of tasks){const c=node("div","mission-task"+(t.earned?" earned":t.locked?" locked":""));
     c.append(node("b","",(t.earned?"✓ ":t.locked?"◷ ":"◇ ")+t.title),node("small","",t.goal),node("span","",t.earned?"+"+t.xp+" XP earned":t.locked?"Await event":"+"+t.xp+" XP"));cards.append(c)}
 el.append(cards);
}
function showNewAwards(){
 if(designing()||!data.new_awards?.length||awardSeen===context)return;
 awardSeen=context;const wins=(data.tasks||[]).filter(t=>data.new_awards.includes(t.id));if(!wins.length)return;
 const toast=$("awardToast");toast.hidden=false;toast.replaceChildren(node("b","","✦ CHALLENGE COMPLETE"),node("span","",wins.map(t=>t.title).join(" · ")+"  +"+wins.reduce((a,t)=>a+t.xp,0)+" XP"));
 clearTimeout(awardTimer);awardTimer=setTimeout(()=>toast.hidden=true,4600);cue("success");
}
function renderAnomaly(){
  const p=$("anomaly");p.hidden=mode!=="storage"||!data.contingency_active||data.finished;p.replaceChildren();if(p.hidden)return;
  p.append(node("div","anomaly-title","ATTITUDE CONTROL ALERT"),node("div","anomaly-desc","Temporary heat and power disturbance. Select an orientation; the next command applies its thermal/power factors until day "+n(data.anomaly_end,2)+"."));
  const row=node("div","anomaly-options");
  for(const [key,title,desc] of [["uncontrolled","Hold attitude","160% heat · 75% power"],["shade","Deploy sunshade","110% heat · 60% power"],["sun_track","Track sunlight","160% heat · 100% power"]]){
    const b=node("button","response"+(controls.stance===key?" selected":""),title);b.type="button";b.setAttribute("aria-pressed",String(controls.stance===key));b.disabled=disabled||running;b.append(node("small","",desc));b.onclick=()=>commit({stance:key});row.append(b);
  }
  p.append(row);
}

const historic=()=>frames.length>1&&(playing||frameIndex<frames.length-1);
const sample=()=>frames[frameIndex];
function stopPlayback(){playing=false;frameIndex=Math.max(0,frames.length-1);updateTelemetry();}
function beginPlayback(){if(frames.length<2)return;frameIndex=0;replayFrom=0;replayStart=performance.now();playing=true;updateTelemetry();}

const post=(type,extra={})=>window.parent.postMessage({isStreamlitMessage:true,type,...extra},"*");
const height=()=>{let h=Math.ceil(document.body.getBoundingClientRect().height)+4;if(h!==lastHeight){lastHeight=h;post("streamlit:setFrameHeight",{height:h});}};
const set=(name,value)=>{if(disabled)return;controls[name]=value;refresh();};
function commit(changes,execute=false){
  if(disabled||running)return;
  if(!execute)cruise=false;
  cue(execute?"command":"select");
  stopPlayback();
  if(automatic&&mode==="storage")delete changes.split;
  Object.assign(controls,changes);refresh();
  const id=(window.crypto&&crypto.randomUUID)?crypto.randomUUID():Date.now()+"-"+Math.random().toString(36).slice(2);
  const values={...controls};
  if(execute){values.execute=true;values.interval=interval;running=true;}
  if(automatic&&mode==="storage")delete values.split;
  pending={id,context,execute,values:{...controls}};
  post("streamlit:setComponentValue",{value:{id,context,mode,values},dataType:"json"});
  updateDeck();
}
function node(tag,cls,text){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;}
function tile(label,sub,value,onChoose,group){
  const b=node("button","tile",label);b.type="button";b.disabled=disabled;b.draggable=!disabled;b.dataset.value=value;
  b.append(node("small","",sub));
  b.addEventListener("click",()=>onChoose(value));
  b.addEventListener("dragstart",e=>{if(disabled){e.preventDefault();return}e.dataTransfer.setData("text/plain",JSON.stringify({group,value}));e.dataTransfer.effectAllowed="move";});
  return b;
}
function dropzone(label,group,callback,cls="drop"){
  const z=node("div",cls,label);z.tabIndex=0;
  z.addEventListener("dragover",e=>{if(!disabled){e.preventDefault();z.classList.add("over");}});
  z.addEventListener("dragleave",()=>z.classList.remove("over"));
  z.addEventListener("drop",e=>{e.preventDefault();z.classList.remove("over");if(disabled)return;try{const d=JSON.parse(e.dataTransfer.getData("text/plain"));if(d.group===group)callback(d.value);}catch{}});
  return z;
}
function slider(parent,label,key,min,max,step,block=false){
  const row=node("div","power-row"),lab=node("label","",label),input=node("input"),out=node("output");
  input.type="range";input.min=min;input.max=max;input.step=step;input.value=controls[key];input.id="control-"+key;lab.htmlFor=input.id;
  input.disabled=disabled||block;out.id="out-"+key;
  input.addEventListener("pointerdown",()=>{dragInProgress=true});
  input.addEventListener("input",()=>{set(key,Number(input.value));});
  input.addEventListener("change",()=>{dragInProgress=false;commit({[key]:Number(input.value)});});
  input.addEventListener("pointercancel",()=>{dragInProgress=false});
  row.append(lab,input,out);parent.append(row);
}
function tiles(parent,items,key,group){
  const row=node("div","tiles");for(const [label,sub,value] of items)row.append(tile(label,sub,value,v=>commit({[key]:v}),group));
  parent.append(row);parent.append(dropzone("Drop on the spacecraft above or here to select it",group,v=>commit({[key]:v})));return row;
}
function buildControls(){
  const p=$("controls");p.replaceChildren();
  if(mode==="storage"){
    p.append(node("div","controls-title","Drag a cooling mode onto the power bus"));
    tiles(p,[["Full cooling","100% cap",100],["Eco cooling","50% cap",50],["Standby","0% cap",0]],"cap","power");
    slider(p,"Cooling cap","cap",0,100,5);
    p.append(node("div","controls-title",automatic?"Power routing · onboard control active":"Drag a 10% power block between tanks, or drag the splitter"));
    const zones=node("div","zone-grid");
    for(const [role,title,delta] of [["fuel","Fuel",-10],["oxygen","Oxygen",10]]){
      // Dropping on fuel adds 10 points; dropping on oxygen removes 10.
      const z=dropzone("", "allocation",v=>{
        if(automatic||v===role)return;
        commit({split:clamp(controls.split+(role==="fuel"?10:-10),0,100)});
      },"zone");
      const titleEl=node("span","",title),pct=node("span","percentage","");pct.id="share-"+role;
      const block=node("button","","Drag 10%");block.type="button";block.draggable=!disabled&&!automatic;block.disabled=disabled||automatic;
      block.addEventListener("dragstart",e=>{e.dataTransfer.setData("text/plain",JSON.stringify({group:"allocation",value:role}));});
      block.addEventListener("click",()=>commit({split:clamp(controls.split+delta,0,100)}));block.title="Move 10 percentage points to the other tank";
      z.append(titleEl,pct,block);zones.append(z);
    }
    p.append(zones);
    const meter=node("div","meter");const a=node("div","fuel"),b=node("div","oxygen");a.id="fuelMeter";b.id="oxygenMeter";meter.append(a,b);p.append(meter);
    slider(p,"Fuel split","split",0,100,1,automatic);
  }else if(mode==="shield"){
    p.append(node("div","controls-title","Drag a thermal shield onto the spacecraft"));
    tiles(p,[["Standard","Baseline insulation",data.baseline],["Enhanced","0.8 W/m²",.8],["Maximum","0.5 W/m²",.5],...(data.equipment||[]).map(e=>[e[0],n(e[1],2)+" W/m² · earned",e[1]])],"flux","shield");
  }else if(mode==="loadout"){
    p.append(node("div","controls-title",disabled?"Automatic mixture-ratio tank sizing":"Drag a loading configuration onto the ship, or directly resize the tanks"));
    tiles(p,[["Engine balanced","Match engine mixture",data.ideal],["Fuel-heavy","Add fuel volume",clamp(data.ideal+10,10,90)],["Oxygen-heavy","Add oxygen volume",clamp(data.ideal-10,10,90)]],"fraction","loadout");
    slider(p,"Fuel volume","fraction",10,90,.1);

  }else if(mode==="refuel"){
    p.append(node("div","controls-title","Drag an operation onto the docking interface"));
    tiles(p,[["Chill lines","Precondition","Precondition lines"],["Open transfer","Deliver liquid","Transfer propellant"],["Hold","Storage only","Hold / storage"]],"action","operation");
    slider(p,"Requested flow","rate",.01,.25,.01,controls.action!=="Transfer propellant");
    slider(p,"Line cooling","line",0,100,5,controls.action==="Hold / storage");
  }
}
const budget=(cap,split,available,multiplier,tanks)=>{
  let power=Math.max(0,available)*clamp(cap/100);let shares=[clamp(split/100),1-clamp(split/100)];
  return tanks.map((t,i)=>{let heat=Math.max(0,t.heat*multiplier),alloc=power*shares[i],
    cooling=Math.min(heat,alloc*t.cop);return {heat,alloc,cooling,draw:t.cop>0?cooling/t.cop:0,net:Math.max(0,heat-cooling)};});
};
function readout(label,value,detail=""){const d=node("div","readout");d.append(node("span","",label),node("strong","",value));if(detail)d.append(node("small","",detail));return d;}
function refresh(){
  if(!args)return;
  $("console").classList.toggle("cockpit",!designing());$("viewTabs").hidden=designing();$("screenName").textContent=designing()?"SPACECRAFT ASSEMBLY":(data.mission||"FLIGHT CONTROL");
  $("viewState").textContent=historic()?"RECORDED STATE":("LIVE · "+(data.stage||"Flight state"));
  const title=$("heading"),status=$("status"),alert=$("alert"),r=$("readouts");r.replaceChildren();
  const flag=data.finished?(data.failed?"OBJECTIVE NOT MET":"FLIGHT ENDED"):data.contingency_active?"ATTITUDE ALERT":data.fault?"POWER FAULT":data.night?"LUNAR NIGHT":"SYSTEMS ONLINE";
  status.textContent=designing()?"DESIGN PREVIEW":data.finished?(data.success?"MISSION ACCOMPLISHED":"OBJECTIVE NOT MET"):flag;
  status.className="status"+(data.finished&&!data.success?" fail":data.fault||data.night||data.contingency_active?" warn":"");
  const msg=data.contingency_active?"Attitude anomaly · choose a heat/power trade-off before advancing.":data.last_event?("Checkpoint · "+data.last_event):data.fault?"Reduced electrical power is active.":data.delta_vent>0.001?"Propellant vented during the last command.":"";
  if(msg&&mode!=="shield"){alert.hidden=false;alert.textContent=msg;if(lastStatus!==msg){alert.classList.remove("flash");void alert.offsetWidth;alert.classList.add("flash");alertStart=performance.now();}}else{alert.hidden=true;alert.textContent="";}
  lastStatus=msg;
  $("note").title=data.feedback||"";
  const result=$("lastResult");result.hidden=!data.feedback;result.title=data.feedback||"";result.textContent="Last command · "+(data.delta_reserve>=0?"+":"")+n(data.delta_reserve,2)+" kg "+(mode==="storage"?"usable":"delivered")+" · "+n(data.delta_vent,2)+" kg vented · "+n(data.delta_energy,2)+" kWh";
  $("console").classList.toggle("alarm-state",!!data.contingency_active||!!data.fault);
  renderAnomaly();renderOrientation();renderOperations();renderService();renderHud(historic()?sampleData():data);
  const coach=$("coach");coach.hidden=designing();coach.replaceChildren();
  $("worldWrap").hidden=designing();
  updateArrival();
  if(mode==="storage"){
    const s=previewBudget();
    let advice=data.finished?"Flight complete. Review the recorder and your debrief.":s.every(b=>b.net<=1e-8)?"Cooling matches both heat loads. Check energy before accelerating time.":s[0].net>s[1].net?"Fuel is receiving more uncompensated heat. Try routing more cooling power to it.":"Oxygen is receiving more uncompensated heat. Try increasing its power allocation.";
    if(environmentPreview()[0]<=0&&!data.finished)advice="No electrical cooling power is available. Watch pressure and remaining liquid.";
    coach.append(node("b","","Flight director"),node("span","",advice));
    if(!data.finished){const plan=actionButton("Plan next maneuver →",()=>selectView("operations"),false,"director-link");coach.append(plan,actionButton("Mission challenges →",()=>selectView("service"),false,"director-link"));}

    if(data.fault&&!data.finished&&!automatic){
      const bt=node("button","emergency","Route surviving power");bt.type="button";bt.onclick=()=>commit({split:data.recommended,cap:100});coach.append(bt);
    }
  }else if(mode==="refuel"){
    const warm=data.lines.some(l=>l.temperature-l.donor>25);
    coach.append(node("b","","Docking officer"),node("span","",data.finished?"Transfer window ended. Review your result.":warm?"The lines are warm. Chill them before opening the transfer valve.":controls.action==="Transfer propellant"?"Lines are conditioned. Monitor actual flow, donor inventory and receiver pressure.":"Lines are conditioned. Select Open transfer to deliver propellant."));
    if(!data.finished)coach.append(actionButton("Compare docking plans →",()=>selectView("operations"),false,"director-link"),actionButton("Mission challenges →",()=>selectView("service"),false,"director-link"));

  }
  if(mode==="storage"){
    title.textContent="Thermal systems console";
    const stats=previewBudget();
    data.tanks.forEach((t,i)=>r.append(readout(t.fluid+" tank",n(t.fill*100,1)+"% liquid",n(t.pressure)+" kPa · "+n(t.temperature,2)+" K · "+n(t.mass,1)+" kg")));
    r.append(readout("Selected electrical ceiling",n(environmentPreview()[0]*controls.cap/100,0)+" W","Available: "+n(environmentPreview()[0],0)+" W"));
    r.append(readout("Instantaneous cooling draw",n(stats.reduce((x,s)=>x+s.draw,0),0)+" W",stats.some(s=>s.net>1e-8)?"Net heat entering tank(s)":"Heat load balanced"));
    $("note").textContent="Drag controls or click tanks to route power. Preview updates instantly; execute to advance the actual physics.";
    $("sceneCaption").textContent="Click tanks to route power, or the bus to cycle cooling. Preview only until Execute.";
    if($("share-fuel")){$("share-fuel").textContent=n(controls.split,automatic?1:0)+"%";$("share-oxygen").textContent=n(100-controls.split,automatic?1:0)+"%";$("fuelMeter").style.width=controls.split+"%";$("oxygenMeter").style.width=(100-controls.split)+"%";}
  }else if(mode==="loadout"){
    title.textContent="Propellant loading bay";
    const l=loading();
    r.append(readout("Fuel tank",n(l.fv,3)+" m³",n(l.mf,1)+" kg liquid"),readout("Oxygen tank",n(l.ov,3)+" m³",n(l.mo,1)+" kg liquid"),readout("Usable burn reserve",n(l.usable,1)+" kg",n(l.excess,1)+" kg excess liquid"),readout("Oxidizer / fuel",n(l.mo/l.mf,2),"Required: "+n(data.ratio,2)));
    $("sceneCaption").textContent="Tank width represents allocated volume. Drag the divider to change tank size; the reserve is computed from saturation densities.";
    $("note").textContent=disabled?"Uncheck automatic mixture-ratio sizing above to customize the tanks.":"Extra liquid only helps if there is enough of the other propellant at the engine mixture ratio.";
  }else if(mode==="shield"){
    title.textContent="Thermal shield assembly";
    let penalty=.20*Math.max(0,1-controls.flux/data.baseline);
    r.append(readout("Heat leakage",n(controls.flux,3)+" W/m²"),readout("Hull volume",n(data.volume,2)+" m³"),readout("Shield allowance",n(100*penalty,1)+"%"),readout("Tank envelope",n(data.volume*(1-penalty),3)+" m³"));
    $("sceneCaption").textContent="Illustrative shield geometry · actual design volume allowance calculated from the project's model";
    $("note").textContent="Drag or click a shield to apply its heat flux to your spacecraft design. Better insulation reduces heat input but consumes tank envelope volume.";
  }else{
    title.textContent="Docking and transfer console";
    r.append(readout("Usable delivered",n(data.delivered,1)+" kg","Goal: "+n(data.target,0)+" kg"),readout("Elapsed",n(data.minutes,1)+" min"),readout("Last modeled flow",n(data.flow,3)+" kg/s"),readout("Lines",data.lines.every(l=>l.temperature-l.donor<=25)?"Conditioned":"Warm","Conditioning margin: 25 K"));
    $("sceneCaption").textContent="Recorder plays actual solver samples; at latest state, dashed arrows show requested operation only.";
    $("note").textContent="Drag an operation onto docking lines or click it. Execute to solve the transfer and watch recorded telemetry.";
  }
  for(const b of $("controls").querySelectorAll(".tile")){
    const current=mode==="storage"?controls.cap:mode==="shield"?controls.flux:mode==="loadout"?controls.fraction:controls.action;
    b.classList.toggle("selected",String(current)===b.dataset.value);
  }
  for(const key of ["cap","split","rate","line","fraction"]){
    let input=$("control-"+key),out=$("out-"+key);
    if(input){if(!dragInProgress)input.value=controls[key];out.value=n(controls[key],key==="rate"?2:key==="fraction"?1:0)+(key==="rate"?" kg/s":"%");if(mode==="refuel")input.disabled=disabled||(key==="rate"&&controls.action!=="Transfer propellant")||(key==="line"&&controls.action==="Hold / storage");}
  }
  height();
}
// Canvas illustration. All displayed fill/pressure and thermal power come from the model or its exact instantaneous command preview.
const stars=Array.from({length:115},(_,i)=>({x:(Math.sin(i*92.3)*10000%1+1)%1,y:(Math.sin(i*71.9+2)*10000%1+1)%1,r:i%8===0?1.6:.7}));
function rr(x,y,w,h,r,fill,stroke,line=1){ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke()}}
function text(t,x,y,size=13,col="#c9deef",align="left",weight=500){ctx.font=weight+" "+size+"px system-ui";ctx.textAlign=align;ctx.fillStyle=col;ctx.fillText(t,x,y)}
function path(points,color,width=2,dash=[]){ctx.beginPath();ctx.setLineDash(dash);ctx.moveTo(...points[0]);for(const p of points.slice(1))ctx.lineTo(...p);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();ctx.setLineDash([])}
function particles(a,b,col,time,count=6,reverse=false){
  for(let i=0;i<count;i++){let u=(time*.0006+i/count)%1;if(reverse)u=1-u;
    ctx.beginPath();ctx.arc(a[0]+u*(b[0]-a[0]),a[1]+u*(b[1]-a[1]),2.2,0,Math.PI*2);ctx.fillStyle=col;ctx.fill();}
}
function background(time){
  const g=ctx.createLinearGradient(0,0,1000,410);g.addColorStop(0,"#071424");g.addColorStop(1,"#06101d");ctx.fillStyle=g;ctx.fillRect(0,0,1000,410);
  for(const s of stars){ctx.globalAlpha=.35+.3*Math.sin(time*.001+s.x*11);ctx.fillStyle="#bfdcf2";ctx.beginPath();ctx.arc((s.x*1000+(time*.002)%1000)%1000,s.y*410,s.r,0,Math.PI*2);ctx.fill()}
  ctx.globalAlpha=1;
  if(mode==="storage"&&data.mission?.includes("Lunar")){
    const terrain=ctx.createLinearGradient(0,310,0,410);terrain.addColorStop(0,data.night?"#142336":"#555a65");terrain.addColorStop(1,"#0b1523");
    ctx.fillStyle=terrain;ctx.beginPath();ctx.moveTo(0,334);for(let x=0;x<=1000;x+=40)ctx.lineTo(x,328+Math.sin(x*.019)*9+Math.cos(x*.047)*3);ctx.lineTo(1000,410);ctx.lineTo(0,410);ctx.fill();
    for(let i=0;i<12;i++){ctx.beginPath();ctx.ellipse((i*171)%1000,335+(i*17)%60,13+i%4*4,3,0,0,Math.PI*2);ctx.fillStyle="#151f2c77";ctx.fill()}
  }else if(mode==="storage"){const planet=ctx.createRadialGradient(855,45,8,930,0,175);planet.addColorStop(0,data.night?"#9aa8bd":data.mission?.includes("Mars")?"#f1b38a":"#a3c9ed");planet.addColorStop(.4,data.night?"#596b86":data.mission?.includes("Mars")?"#92503c":"#315d92");planet.addColorStop(1,"#101725");ctx.fillStyle=planet;ctx.beginPath();ctx.arc(950,-28,157,0,Math.PI*2);ctx.fill();}
}
function interpolate(old,current,time){let p=reduced.matches?1:clamp((time-transitionStart)/850);p=1-(1-p)**3;return old+(current-old)*p;}
function fillAt(i,time){const f=lastFills[i]||0;return interpolate(oldFills[i]??f,f,time);}
function tank(t,x,y,w,h,i,time,kind=""){
  const fill=clamp(historic()?t.fill:fillAt(i,time));const isOx=t.fluid==="Oxygen",liquid=isOx?"#35aaf1":t.fluid==="Hydrogen"?"#bd83f2":"#38d5a2";
  // Insulated vessel with animate-to-state liquid fill, not fabricated mass movement.
  rr(x-5,y-5,w+10,h+10,22,"#233548","#72899f",1.4);
  rr(x,y,w,h,18,"#0b1b2c","#b2c5d7",2);
  ctx.save();ctx.beginPath();ctx.roundRect(x+3,y+3,w-6,h-6,16);ctx.clip();
  let ly=y+h-3-(h-6)*fill;
  const g=ctx.createLinearGradient(0,ly,0,y+h);g.addColorStop(0,liquid);g.addColorStop(1,isOx?"#13558e":"#155f56");ctx.fillStyle=g;ctx.fillRect(x+2,ly,w-4,h);
  if(fill>0&&fill<1){ctx.beginPath();ctx.moveTo(x+2,y+h);ctx.lineTo(x+2,ly);for(let j=0;j<=w;j+=4)ctx.lineTo(x+j,ly+Math.sin(j*.08+time*.003)*2);ctx.lineTo(x+w,y+h);ctx.closePath();ctx.fillStyle=liquid+"99";ctx.fill();}
  ctx.restore();
  let p=historic()?t.pressure:interpolate(oldPressure[i]??t.pressure,t.pressure,time);let ratio=clamp(p/(t.relief||250));rr(x+w+6,y+8,7,h-16,3,"#263d52");rr(x+w+6,y+8+(h-16)*(1-ratio),7,(h-16)*ratio,3,ratio>.9?"#ff9e62":"#71bfd9");
  text(kind||t.fluid,x+w/2,y-15,14,"#d7e6f2","center",650);text(n(t.fill*100,1)+"%",x+w/2,y+h*.55,23,"#f0f8ff","center",700);
  text(n(t.pressure,1)+" kPa",x+w/2,y+h+22,12,"#b6cfe1","center");
}
function solar(x,y,w,h,lit){
  rr(x,y,w,h,4,lit?"#173d60":"#15263d","#426583");for(let j=1;j<5;j++)path([[x+w*j/5,y],[x+w*j/5,y+h]],"#31577a",.8);
  path([[x,y+h/2],[x+w,y+h/2]],"#31577a",.8);
}
function storageDraw(time,replay){
  const s=replay?data.tanks.map(t=>({heat:t.heat,cooling:t.cooling,draw:t.draw,alloc:t.draw,net:Math.max(0,t.heat-t.cooling)})):previewBudget();
  // Recognizable spacecraft silhouette and power routing.
  const att=replay?data.attitude:controls.attitude;
  // Original illustrative exterior asset; the flight schematic remains authoritative.
  if(spacecraftArt.complete&&spacecraftArt.naturalWidth){
    ctx.save();ctx.globalAlpha=.85;ctx.drawImage(spacecraftArt,20,15,215,107.5);ctx.restore();
    text("EXTERIOR · "+(att==="shade"?"THERMAL SHADE":att==="deep_shade"?"DEEP SHADE":"NOMINAL"),126,126,10,"#b8d3df","center",650);
  }
  const shade=data.contingency_active?(replay?data.contingency_mode:controls.stance)==="shade":["shade","deep_shade"].includes(att);
  const track=data.contingency_active?(replay?data.contingency_mode:controls.stance)==="sun_track":att==="nominal";
  solar(36,137,180,74,!data.night&&!shade);solar(784,137,180,74,!data.night&&!shade);
  if(track&&!data.night){for(let k=0;k<8;k++)particles([25+k*24,96],[55+k*20,136],"#ffcf77",time,2);for(let k=0;k<7;k++)particles([975-k*24,96],[945-k*20,136],"#ffcf77",time,2);}

  path([[216,174],[784,174]],"#607990",10);
  const hull=ctx.createLinearGradient(246,62,754,330);hull.addColorStop(0,"#43596d");hull.addColorStop(.45,"#1c354b");hull.addColorStop(1,"#132739");
  rr(246,62,508,268,40,hull,"#8298a9",2);
  for(let x=275;x<735;x+=35){ctx.fillStyle="#9eafbf";ctx.beginPath();ctx.arc(x,75,1.5,0,Math.PI*2);ctx.fill();ctx.beginPath();ctx.arc(x,317,1.5,0,Math.PI*2);ctx.fill();}

  rr(267,82,466,227,30,"#091c2e","#294861",1);
  if(shade){
    rr(250,67,500,13,5,"#c69e5d","#ffe2a2",1.5);
    for(let x=263;x<750;x+=35)path([[x,69],[x-5,76]],"#765630",1);
    text("THERMAL SHADE DEPLOYED",500,101,11,"#f5d89b","center",700);
  }

  rr(439,18,122,42,7,"#182c42",data.fault?"#ff9975":"#9dd1f0",2);
  text(replay?"RECORDED DRAW":"POWER BUS",500,35,12,"#9dcce2","center",700);text(n(replay?data.power:environmentPreview()[0]*controls.cap/100,0)+(replay?" W":" W cap"),500,52,12,"#eff7ff","center");
  [0,1].forEach(i=>{
    const x=i===0?315:570,y=123,t=data.tanks[i],b=s[i],center=x+59;
    const warming=b.net>1e-8, color=warming?"#f6a65b":"#4fe2d8";
    path([[500,60],[500,85],[center,85],[center,118]],b.alloc>0?"#52d4c4":"#37475a",3);
    if(b.draw>1e-9)particles([center,85],[center,118],"#89ffe2",time,3);
    tank(t,x,y,118,117,i,time);
    path([[x-12,150],[x-35,150],[x-35,226],[x-12,226]],color,3);
    if(b.cooling>0)particles([x-35,150],[x-35,226],"#52eadd",time,4);
    if(warming){for(let k=0;k<3;k++){let dx=x+20+k*37;path([[dx,111],[dx,101-Math.sin(time*.006+k)*3]],"#f9a059",2);}}
    if(t.venting){path([[center,120],[center,94]],"#fbe8c2",2);particles([center,94],[center-20,62],"#cce4f0",time,7);}
    text(warming?"WARMING":"BALANCED",center,286,12,color,"center",700);
    text(n(b.net,2)+" W net heat",center,298,12,"#adc3d6","center");
    text(n(b.heat,1)+" W IN / "+n(b.cooling,1)+" W OUT",center,311,10,"#9fcbd8","center");
  });
  text(data.night?"NIGHT · LIMITED SOLAR":"SOLAR ARRAY",126,231,12,"#9bb8d0","center");text(data.fault?"POWER FAULT":"THERMAL CONTROL",874,231,12,data.fault?"#ffc180":"#9bb8d0","center");
  // Mission route uses elapsed storage fraction, not a calculated orbital trajectory.
  rr(65,352,870,12,6,"#293e51");rr(65,352,870*clamp(data.progress),12,6,"#56c9d4");
  const xp=65+870*clamp(data.progress);ctx.beginPath();ctx.arc(xp,358,8,0,Math.PI*2);ctx.fillStyle="#d3fcff";ctx.fill();
  text(data.mission?.includes("Mars")?"EARTH DEPARTURE":data.mission?.includes("Lunar")?"DEPOT START":"MISSION START",65,345,10,"#9fb9cf");
  text(data.mission?.includes("Mars")?"MARS ARRIVAL":data.mission?.includes("Lunar")?"DEPOT HANDOVER":"MISSION END",935,345,10,"#9fb9cf","right");
  text("DAY "+n(data.day,2)+" / "+n(data.duration,0),65,386,13,"#d6edf7");text(n(data.reserve,1)+" kg usable · "+n(data.energy,1)+" kWh used",935,386,13,"#d6edf7","right");
}
function loading(){
  const fv=data.volume*controls.fraction/100,ov=data.volume-fv,mf=fv*data.fill*data.rho_f,mo=ov*data.fill*data.rho_o,usable=(1+data.ratio)*Math.min(mf,mo/data.ratio);
  return {fv,ov,mf,mo,usable,excess:Math.max(0,mf+mo-usable)};
}
function loadoutDraw(time){
  const l=loading(),left=235,w=530,divider=left+w*controls.fraction/100;
  solar(35,148,165,85,true);solar(800,148,165,85,true);path([[200,191],[800,191]],"#5e7a91",10);
  rr(210,62,580,270,34,"#152b43","#7899af",2);
  for(const [x,ww,color,label,mass] of [[left,divider-left,"#41d5ae",data.fuel,l.mf],[divider,w-(divider-left),"#39a8ee","Oxygen",l.mo]]){
    const tw=ww-10;rr(x+5,100,tw,154,15,"#0a1b2d","#92b6cb",2);
    ctx.save();ctx.beginPath();ctx.roundRect(x+8,103,tw-6,148,12);ctx.clip();ctx.fillStyle=color+"aa";ctx.fillRect(x+8,251-148*data.fill,tw-6,148*data.fill);ctx.restore();
    text(label,x+ww/2,90,12,color,"center",700);if(ww>100)text(n(mass,0)+" kg",x+ww/2,181,17,"#f0faff","center",700);
  }
  path([[divider,96],[divider,259]],"#ffe7a0",4);rr(divider-12,168,24,29,5,"#dac27f","#fff5cd");text("↔",divider,187,15,"#273949","center",800);
  text(n(controls.fraction,1)+"% fuel volume",500,284,14,"#e3f5ff","center",700);
  text("USABLE BURN RESERVE · "+n(l.usable,1)+" kg",500,352,17,"#82e6d9","center",700);
  text("Unusable excess at engine ratio: "+n(l.excess,1)+" kg",500,378,13,"#aec8d8","center");
}
function shieldDraw(time){
  const p=.20*Math.max(0,1-controls.flux/data.baseline);
  solar(58,166,190,82,true);solar(752,166,190,82,true);path([[248,207],[752,207]],"#647d94",9);
  rr(278,63,444,282,35,"#21364b","#698aa2",2);
  let width=9+60*p/.2;
  for(let i=0;i<4;i++){let gap=6+i*width/4;rr(302+gap,78+gap,396-gap*2,252-gap*2,28,null,i%2?"#c19950":"#e7c679",2.4);}
  rr(364,141,122,117,22,"#174d4a","#65b19e",2);rr(514,141,122,117,22,"#174b74","#7dc9ee",2);
  text("FUEL",425,205,13,"#caeee1","center",700);text("OXIDIZER",575,205,13,"#b6e2ff","center",700);
  for(let k=0;k<5;k++){let x=334+k*83;particles([x,28],[x,74],"#f5b95f",time,Math.max(1,Math.round(controls.flux/data.baseline*4)));}
  text("INCOMING HEAT",500,20,12,"#ffc981","center",700);
  text("SHIELD VOLUME "+n(p*100,1)+"%",500,361,14,"#f6cf84","center",650);text("INTERNAL TANK ENVELOPE · "+n(data.volume*(1-p),3)+" m³",500,391,15,"#d6eaf6","center",650);
}
function refuelDraw(time,replay){
  const action=replay?data.action:controls.action;
  [0,1].forEach(i=>{const x=i?650:70;rr(x,62,280,280,34,"#172a3e","#678196",2);solar(x+5,25,270,27,true);solar(x+5,354,270,25,true);
    text(i?"RECEIVER SPACECRAFT":"DONOR SPACECRAFT",x+140,86,14,"#b2d8ec","center",700);
    tank(data.tanks[i*2],x+37,123,83,142,i*2,time);tank(data.tanks[i*2+1],x+160,123,83,142,i*2+1,time);});
  for(let i=0;i<2;i++){let y=164+i*69,l=data.lines[i],ready=l.temperature-l.donor<=25,col=ready?"#5ad8ff":"#f4a55c";
    path([[350,y],[650,y]],"#3b566c",12);path([[350,y],[650,y]],col,3);
    if(data.flow>1e-8)particles([355,y],[645,y],ready?"#9af4ff":"#ffc481",time,8);
    if(action==="Transfer propellant"){path([[420,y-13],[580,y-13]],"#a1e5eb",2,[5,6]);path([[573,y-19],[582,y-13],[573,y-7]],"#a1e5eb",2);}
    if(action==="Precondition lines"){for(let k=0;k<4;k++){let r=3+Math.sin(time*.005+k)*2;ctx.beginPath();ctx.arc(405+k*63,y,r+5,0,Math.PI*2);ctx.strokeStyle="#58d6f3";ctx.lineWidth=2;ctx.stroke();}}
    text(i?"OXYGEN LINE":"FUEL LINE",500,y-20,12,col,"center",700);text(n(l.temperature,1)+" K · "+(ready?"READY":"WARM"),500,y+22,12,"#b0c9dc","center");
  }
  rr(364,278,272,48,8,"#24384b","#57849d");text(replay?"RECORDED OPERATION":"PENDING COMMAND",500,294,10,"#97bed6","center",650);text(action,500,314,14,"#eef8ff","center",650);
  text(n(data.minutes,1)+" / 240 min",500,394,12,"#def0fa","center");
}
// The recorder uses actual model history samples. A scrub never writes to Python.
function sampleData(){
  const f=sample();if(!f)return data;
  return {...data,...f,tanks:data.tanks.map((t,i)=>({...t,...f.tanks[i]})),
    ...(mode==="storage"?{day:f.time,progress:f.time/data.duration}:{minutes:f.time,progress:f.time/240})};
}
function sensorLine(name,value){const l=node("div","sensor-line");l.append(node("span","",name),node("strong","",value));return l;}
function updateTelemetry(){
  const panel=$("telemetry");panel.hidden=designing()||!frames.length;$("recorder").hidden=panel.hidden;
  if(panel.hidden)return;
  const f=sample();if(!f)return;
  const historical=historic();
  $("viewState").textContent=historical?"RECORDED STATE":("LIVE · "+(data.stage||"Flight state"));
  renderHud(historical?sampleData():data);
  if(historical){
    const r=$("readouts");r.replaceChildren();
    if(mode==="storage"){
      f.tanks.forEach((t,i)=>r.append(readout(data.tanks[i].fluid+" tank · recorded",n(t.fill*100,1)+"% liquid",n(t.pressure,2)+" kPa · "+n(t.temperature,2)+" K · "+n(t.mass,1)+" kg")));
      r.append(readout("Usable reserve",n(f.reserve,1)+" kg",n(f.retention,2)+"% retained"),readout("Electrical draw",n(f.power,1)+" W",n(f.energy,2)+" kWh used"));
    }else{
      r.append(readout("Usable delivered",n(f.delivered,1)+" kg","Goal: "+n(data.target,0)+" kg"),readout("Elapsed",n(f.time,1)+" min"),readout("Actual flow",n(f.flow,3)+" kg/s"),readout("Lines",f.lines.every(l=>l.temperature-l.donor<=25)?"Conditioned":"Warm"));
    }
  }else if(seenFrame>=0){refresh();}
  $("console").classList.toggle("playing",playing);
  $("playStatus").textContent=playing?("Receiving recorded solver telemetry"+(f.contingency_active?" · ATTITUDE ALERT":f.fault?" · POWER FAULT":f.night?" · LUNAR NIGHT":"")):historical?"Inspecting recorded state · command inputs unchanged":"Current spacecraft state";
  $("replay").textContent=playing?"Pause":"Replay";$("replay").disabled=frames.length<2;
  $("scrub").max=frames.length-1;$("scrub").value=frameIndex;
  $("sampleTime").textContent=(mode==="storage"?"Day ":"Minute ")+n(f.time,2);
  const r=$("liveData");r.replaceChildren(
    readout(mode==="storage"?"Usable reserve":"Usable delivered",n(mode==="storage"?f.reserve:f.delivered,1)+" kg",mode==="storage"?n(f.retention,2)+"% retained":"Goal: "+n(data.target,0)+" kg"),
    readout("Electrical energy",n(f.energy,3)+" kWh",data.budget!=null?"Budget: "+n(data.budget,1)+" kWh":""),
    readout("Last step electrical draw",n(f.power,1)+" W"),
    readout("Total mass vented",n(f.vented,3)+" kg",mode==="refuel"?"Actual flow: "+n(f.flow,3)+" kg/s":""));
  const tanks=$("tankTelemetry");tanks.replaceChildren();
  f.tanks.forEach((t,i)=>{
    const meta=data.tanks[i],p=node("div","tank-panel");
    p.append(node("b","",(mode==="refuel"?(i<2?"Donor · ":"Receiver · "):"")+meta.fluid),
      sensorLine("Pressure",n(t.pressure,2)+" kPa"),sensorLine("Temperature",n(t.temperature,2)+" K"),
      sensorLine("Liquid / vapor",n(t.mass,2)+" / "+n(t.vapor,3)+" kg"));
    if(mode==="storage")p.append(sensorLine("Heat in / cooling",n(t.heat,2)+" / "+n(t.cooling,2)+" W"),sensorLine("Relief valve",t.venting?"OPEN":"Closed"));
    const bar=node("div","sensor-bar"),fill=node("i",t.pressure/meta.relief>.9?"hot":"");fill.style.width=clamp(t.pressure/meta.relief)*100+"%";bar.append(fill);p.append(bar);tanks.append(p);
  });
  drawTrace();height();
}
function drawTrace(){
  const c=$("trace"),g=c.getContext("2d"),w=c.width,h=c.height;
  g.clearRect(0,0,w,h);if(!frames.length)return;
  const pad=40,end=w-18,top=32,bottom=h-23;
  const metric=$("traceMetric").value, tankMetric=metric==="pressure"||metric==="temperature";
  const vals=f=>tankMetric?f.tanks.map(t=>t[metric]):[metric==="resource"?(mode==="storage"?f.reserve:f.delivered):metric==="energy"?f.energy:f.vented];
  const max=Math.max(1,...frames.flatMap(vals),...(metric==="pressure"?data.tanks.map(t=>t.relief):[]));
  const span=frames.at(-1).time-frames[0].time;const x=i=>pad+(end-pad)*(span>0?(frames[i].time-frames[0].time)/span:0);
  const y=v=>bottom-(bottom-top)*v/max;
  g.font="13px system-ui";g.fillStyle="#a6c2db";g.fillText(({pressure:"Tank pressure (kPa)",temperature:"Tank temperature (K)",resource:"Usable propellant (kg)",energy:"Electrical energy (kWh)",vented:"Vented mass (kg)"})[metric]+" • recorded samples",pad,18);
  for(let i=0;i<=2;i++){let v=i*max/2;g.strokeStyle="#2b4154";g.beginPath();g.moveTo(pad,y(v));g.lineTo(end,y(v));g.stroke();g.fillStyle="#9eb9cf";g.fillText(n(v,0),2,y(v)+4)}
  const colors=["#bc91f5","#55baff","#5bd4a9","#edb969"];
  vals(sample()).forEach((v,j)=>{g.strokeStyle=colors[j];g.lineWidth=2;g.beginPath();frames.forEach((f,i)=>i?g.lineTo(x(i),y(vals(f)[j])):g.moveTo(x(i),y(vals(f)[j])));g.stroke();g.fillStyle=colors[j];g.beginPath();g.arc(x(frameIndex),y(v),4,0,Math.PI*2);g.fill()});
  if(tankMetric){let lx=end-((mode==="refuel"?4:2)*112);data.tanks.forEach((t,j)=>{g.fillStyle=colors[j];g.fillRect(lx,8,8,8);g.fillText((mode==="refuel"?(j<2?"D ":"R "):"")+t.fluid,lx+11,16);lx+=112});}
  g.strokeStyle="#dcf4ff";g.setLineDash([4,4]);g.beginPath();g.moveTo(x(frameIndex),top);g.lineTo(x(frameIndex),bottom);g.stroke();g.setLineDash([]);
  g.fillStyle="#a6c2db";g.fillText(n(frames[0].time,2),pad,bottom+17);g.textAlign="right";g.fillText(n(frames.at(-1).time,2),end,bottom+17);g.textAlign="left";
}
function updateDeck(){
  const p=$("commandDeck");p.hidden=designing();if(p.hidden)return;
  p.className="command-deck";p.replaceChildren();
  p.append(node("div","controls-title",data.finished?"Flight ended":cruise?"Cruising · repeats until checkpoint or pause":"Execute a flight command"));
  const row=node("div","command-choices");
  const options=mode==="storage"?[["short","6 hours"],["medium","1 day"],["long","7 days"]]:[["short","5 min"],["medium","15 min"],["long","30 min"]];
  options.push(["checkpoint","Next checkpoint"]);
  for(const [value,label] of options){let b=node("button","command-choice"+(interval===value?" active":""),label);b.type="button";b.disabled=disabled||running;b.onclick=()=>{cruise=false;interval=value;updateDeck()};row.append(b)}
  p.append(row);
  const b=node("button","execute",running?"Calculating flight trajectory…":mode==="storage"?"Execute flight command →":"Execute docking command →");
  b.type="button";b.disabled=disabled||running||cruise;b.onclick=()=>commit({},true);
  const actions=node("div","execute-row"),run=node("button","cruise"+(cruise?" active":""),cruise?"Pause cruise":"Cruise ▶");
  run.type="button";run.disabled=disabled||(!cruise&&running)||!!data.engineering_view;
  run.setAttribute("aria-pressed",String(cruise));run.title="Repeat selected command after each recorded playback; stops at checkpoints, faults or mission end.";
  run.onclick=()=>{if(cruise){cruise=false;updateDeck();return;}if(disabled||running)return;cruise=true;commit({},true);};
  actions.append(b,run);p.append(actions);
  p.append(node("div","execution-note","The solver calculates the command, then plays back model samples. Guided checkpoints and safety limits still apply."));
}
$("traceMetric").onchange=drawTrace;
$("scrub").oninput=e=>{cruise=false;updateDeck();playing=false;frameIndex=Number(e.target.value);updateTelemetry()};
$("latest").onclick=()=>{cruise=false;stopPlayback();updateDeck()};
$("replay").onclick=()=>{cruise=false;updateDeck();if(playing){playing=false;updateTelemetry()}else if(frameIndex<frames.length-1){replayFrom=frameIndex;replayStart=performance.now();playing=true;updateTelemetry()}else beginPlayback()};
$("speed").onclick=()=>{speed=speed===1?2:speed===2?4:1;$("speed").textContent=speed+"×";if(playing){replayFrom=frameIndex;replayStart=performance.now()}};
// Illustrated external view, intentionally independent from the thermodynamic schematic.
const world=$("world"),wx=world.getContext("2d");
world.addEventListener("dragover",e=>{if(mode==="refuel"&&!disabled&&!running){e.preventDefault();world.parentElement.classList.add("over")}});
world.addEventListener("dragleave",()=>world.parentElement.classList.remove("over"));
world.addEventListener("drop",e=>{e.preventDefault();world.parentElement.classList.remove("over");if(mode!=="refuel"||disabled||running)return;try{const d=JSON.parse(e.dataTransfer.getData("text/plain"));if(d.group==="operation")commit({action:d.value})}catch{}});
world.addEventListener("click",e=>{
  if(disabled||running||historic())return;
  if(mode==="storage"&&!data.contingency_active){
    const options=["nominal","shade","deep_shade"];commit({attitude:options[(options.indexOf(controls.attitude)+1)%options.length]});return;
  }
  if(mode!=="refuel")return;
  const r=world.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*1000,y=(e.clientY-r.top)/r.height*195;
  if(x>350&&x<650&&y>55&&y<115)commit({action:controls.action==="Transfer propellant"?"Precondition lines":"Transfer propellant"});
});
world.addEventListener("mousemove",e=>{const r=world.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*1000,y=(e.clientY-r.top)/r.height*195;
  const active=mode==="refuel"&&!disabled&&!historic()&&x>350&&x<650&&y>55&&y<115;
  world.title=active?"Click docking connection to select transfer or line conditioning":mode==="storage"&&!data.contingency_active?"Click to cycle routine orientation":"";world.style.cursor=active||mode==="storage"&&!data.contingency_active?"pointer":"default";
});
function worldScene(time,view){
  if(designing())return;
  const g=wx,W=1000,H=195,p=clamp(view.progress),name=view.mission||"",lunar=name.includes("Lunar"),mars=name.includes("Mars"),dock=mode==="refuel",deep=name.includes("Deep");
  const sky=g.createLinearGradient(0,0,W,H);sky.addColorStop(0,"#061024");sky.addColorStop(1,deep?"#221b3d":lunar?(view.night?"#070e20":"#162637"):"#091a32");g.fillStyle=sky;g.fillRect(0,0,W,H);
  for(const s of stars){g.fillStyle="#c7d7eb";g.globalAlpha=.3+.55*(.5+.5*Math.sin(time*.001+s.x*13));g.beginPath();g.arc(s.x*W,s.y*H,s.r,0,Math.PI*2);g.fill()}g.globalAlpha=1;
  function planet(x,y,r,light,mid,dark){
    const a=g.createRadialGradient(x-r*.40,y-r*.40,r*.05,x,y,r);a.addColorStop(0,light);a.addColorStop(.48,mid);a.addColorStop(1,dark);
    g.save();g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.clip();g.fillStyle=a;g.fillRect(x-r,y-r,r*2,r*2);
    for(let i=0;i<15;i++){g.beginPath();g.ellipse(x+Math.sin(i*43)*r*.8,y+Math.cos(i*23)*r*.8,r*(.15+i%4*.09),r*.065,i*.37,0,Math.PI*2);g.fillStyle=i%2?"#ffffff13":"#07142724";g.fill()}g.restore();
  }
  function ship(x,y,size=1,flame=false){
    g.save();g.translate(x,y);g.scale(size,size);
    const attitude=historic()?view.attitude:controls.attitude;
    if(!dock){g.rotate(attitude==="shade"?-.14:attitude==="deep_shade"?-.25:Math.sin(time*.0005)*.025);}
    if(spacecraftArt.complete&&spacecraftArt.naturalWidth){
      const scale=dock?145:210;
      g.drawImage(spacecraftArt,-scale/2,-scale/4,scale,scale/2);
      if(!dock&&["shade","deep_shade"].includes(attitude)){g.fillStyle="#ffd18466";g.fillRect(-scale*.39,-scale*.26,scale*.78,4);}
      g.restore();return;
    }
    g.fillStyle="#183b66";g.strokeStyle="#6c9ac9";g.lineWidth=1.2;for(const sx of [-64,20]){g.fillRect(sx,-12,44,24);g.strokeRect(sx,-12,44,24);for(let i=1;i<4;i++){g.beginPath();g.moveTo(sx+i*11,-12);g.lineTo(sx+i*11,12);g.stroke()}}
    g.fillStyle="#c4d1dc";g.beginPath();g.roundRect(-24,-21,48,42,10);g.fill();g.fillStyle="#647e96";g.fillRect(-20,-6,40,12);g.fillStyle="#8ed6f7";g.fillRect(-8,-17,16,10);
    if(flame){g.fillStyle="#80e8ff";g.globalAlpha=.7;g.beginPath();g.moveTo(-8,21);g.lineTo(0,34+Math.sin(time*.02)*7);g.lineTo(8,21);g.fill();g.globalAlpha=1}g.restore();
  }
  if(mars){
    planet(55,124,95*(1-.35*p),"#bbf0ff","#286eae","#102137");planet(940,115,54+63*p,"#ffbd8c","#b45e3c","#432023");
    g.setLineDash([6,7]);g.strokeStyle="#9cc4eb";g.beginPath();g.moveTo(125,125);g.quadraticCurveTo(500,0,870,118);g.stroke();g.setLineDash([]);
    ship(125+745*p,125*(1-p)+118*p-105*p*(1-p),.85,p<.08||p>.94);$("worldLabel").textContent=p===0?"Departure · Earth orbit":p>=1?"Mars arrival · reserve assessment":"Interplanetary coast · elapsed mission "+n(100*p,1)+"%";
  }else if(lunar){
    g.fillStyle=view.night?"#222a39":"#9c9ba0";g.beginPath();g.moveTo(0,126);for(let i=0;i<=W;i+=24)g.lineTo(i,126+Math.sin(i*.025)*8+Math.sin(i*.053)*5);g.lineTo(W,H);g.lineTo(0,H);g.fill();
    for(let i=0;i<10;i++){g.beginPath();g.ellipse(30+i*103,156+(i%3)*12,18,4,0,0,Math.PI*2);g.fillStyle="#202c3c44";g.fill()}
    if(!view.night){const glow=g.createRadialGradient(825,22,5,825,22,70);glow.addColorStop(0,"#ffecae");glow.addColorStop(1,"#ffecae00");g.fillStyle=glow;g.fillRect(750,0,150,100)}else planet(824,20,25,"#b9d4e9","#495d77","#172538");
    ship(490,107,.9);g.strokeStyle="#a0b3c6";g.lineWidth=3;for(const x of [470,510]){g.beginPath();g.moveTo(x,118);g.lineTo(x-10,149);g.stroke()}
    $("worldLabel").textContent=view.night?"Lunar night · 40% electrical supply":"Lunar daylight · full electrical supply";
  }else if(dock){
    planet(490,345,255,"#c6edff","#377dad","#102a47");
    const intro=reduced.matches?1:clamp((time-launchAt)/2600),separation=190+180*(1-intro);
    ship(500-separation,85,.84);ship(500+separation,85,.84);
    g.strokeStyle="#78dce0";g.lineWidth=3;g.setLineDash(intro<1?[8,7]:[]);g.beginPath();g.moveTo(500-separation+20,85);g.lineTo(500+separation-20,85);g.stroke();g.setLineDash([]);
    if(view.flow>0){for(let i=0;i<10;i++){g.fillStyle="#73f8fa";g.beginPath();g.arc(500-separation+(2*separation)*((time*.0004+i/10)%1),85,2.5,0,Math.PI*2);g.fill()}}
    $("worldLabel").textContent=intro<1?"Docking introduction · illustrative approach":view.flow>0?"Docked · recorded propellant flow":"Docked · click connection or drag an operation";
  }else{
    const neb=g.createRadialGradient(840,75,5,840,75,170);neb.addColorStop(0,"#927de761");neb.addColorStop(1,"#211b3d00");g.fillStyle=neb;g.fillRect(640,0,360,H);
    ship(480+40*Math.sin(time*.00025),91,1.02);
    if(view.fault){g.strokeStyle="#ff8b67";g.lineWidth=2;g.beginPath();g.arc(480+40*Math.sin(time*.00025),91,55+4*Math.sin(time*.007),0,Math.PI*2);g.stroke();g.fillStyle="#ffac86";g.font="700 13px system-ui";g.fillText("POWER FAULT · CAPACITY REDUCED",620,92)}
    $("worldLabel").textContent=view.fault?"Deep-space emergency · electrical capacity reduced":deep?"Deep-space coast · systems nominal":"Mission coast · storage systems active";
  }
  if(view.contingency_active){
    g.strokeStyle="#ffc082";g.lineWidth=2;g.strokeRect(2,2,W-4,H-4);
    const label=historic()?view.contingency_mode:controls.stance;
    $("worldLabel").textContent="Attitude anomaly · "+({shade:"sunshade configuration",sun_track:"sun-tracking configuration",uncontrolled:"uncontrolled attitude"}[label]||"Select response");
  }
}
function updateArrival(){
  const a=$("arrival");a.hidden=designing()||!data.finished;
  if(a.hidden)return;
  a.className="arrival"+(data.success?" success":" failure");
  a.textContent=(data.success?"MISSION ACCOMPLISHED":"MISSION ENDED · OBJECTIVES NOT MET")+(mode==="storage"&&data.score!=null?" · "+n(data.score,0)+"/100":mode==="refuel"?" · "+n(data.delivered,1)+" kg delivered":"");
  if(outcomeContext!==context){outcomeContext=context;a.classList.remove("celebrate");void a.offsetWidth;a.classList.add("celebrate")}
}
function draw(t){
  requestAnimationFrame(draw);if(!args||!ctx||document.hidden||t-drawn<30)return;drawn=t;
  if(playing){
    const count=frames.length-1;
    const duration=Math.min(11000,Math.max(3500,count*110));
    frameIndex=Math.min(count,replayFrom+Math.floor((t-replayStart)*speed*count/duration));
    if(frameIndex>=count)playing=false;
    if(frameIndex!==seenFrame||!playing){seenFrame=frameIndex;updateTelemetry()}
  }
  if(cruise&&!playing&&!running&&!disabled&&!data.engineering_view&&t>=cruiseNext&&!document.hidden){
    cruiseNext=t+500;commit({},true);
  }
  const original=data, replay=historic(), time=reduced.matches?0:t;
  if(replay)data=sampleData();
  background(time);worldScene(time,data);
  if(mode==="storage")storageDraw(time,replay);else if(mode==="shield")shieldDraw(time);else if(mode==="loadout")loadoutDraw(time);else if(mode==="refuel")refuelDraw(time,replay);
  data=original;
}
window.addEventListener("message",ev=>{
  if(ev.source!==parent||ev.data?.type!=="streamlit:render")return;
  const next=ev.data.args||{}, nextContext=next.context;
  const oldFault=!!data.fault,oldAnomaly=!!data.contingency_active,oldNight=!!data.night;
  const fresh=mode!==next.mode||context!==nextContext||automatic!==!!next.automatic||disabled!==!!next.disabled;
  const newContext=nextContext!==lastContext;
  const run=(nextContext||"").split(":")[0];if(worldRun!==run){worldRun=run;launchAt=performance.now();serviceRun="";selectView("systems");}
  if(newContext){
    const previous=next.data?.previous_tanks||[];
    oldFills=previous.length?previous.map(t=>t.fill):lastFills.slice();
    oldPressure=previous.length?previous.map(t=>t.pressure):lastPressure.slice();
    lastFills=(next.data?.tanks||[]).map(t=>t.fill);
    lastPressure=(next.data?.tanks||[]).map(t=>t.pressure);
    transitionStart=performance.now();lastContext=nextContext;
  }
  args=next;mode=next.mode;data=next.data||{};context=nextContext;disabled=!!next.disabled;automatic=!!next.automatic;
  // Cruise is opt-in; let the player respond to every encountered checkpoint or unexpected event.
  if(data.engineering_view||data.finished||disabled||(newContext&&(data.last_event||oldFault!==!!data.fault||oldAnomaly!==!!data.contingency_active||oldNight!==!!data.night)))cruise=false;
  if(newContext)cruiseNext=performance.now()+650;
  const eventKey=data.finished?(data.success?"success":"end"):data.contingency_active?"anomaly":data.fault?"fault":data.night?"night":"normal";
  if(eventKey!==lastCue){if(lastCue)cue(eventKey==="success"?"success":eventKey==="end"?"end":eventKey==="anomaly"||eventKey==="fault"?"alert":"telemetry");lastCue=eventKey;}

  // Keep local edits until Python acknowledges them. Ignore an event from an older mission state.
  if(pending&&(pending.context!==context||next.ack===pending.id)){if(pending.execute&&pending.context===context)cruise=false;pending=null;running=false;}
  if(!dragInProgress)controls={...(next.controls||{}),...(pending?.values||{})};
  if(fresh||!$("controls").children.length)buildControls();
  frames=data.frames||[];
  if(newContext){frameIndex=Math.max(0,frames.length-1);playing=false;seenFrame=-1;if(frames.length>1&&!reduced.matches)beginPlayback();}
  else frameIndex=Math.min(frameIndex,Math.max(0,frames.length-1));
  refresh();updateTelemetry();updateDeck();
  if(newContext)showNewAwards();
  if(newContext&&(oldFault!==!!data.fault&&data.fault||oldAnomaly!==!!data.contingency_active&&data.contingency_active)){selectView("service");}
});
const scene=cvs.parentElement;
let resizing=false;
function tankPointer(e){const r=cvs.getBoundingClientRect();return (e.clientX-r.left)/r.width*1000}
cvs.addEventListener("pointerdown",e=>{if(mode!=="loadout"||disabled)return;const r=cvs.getBoundingClientRect(),y=(e.clientY-r.top)/r.height*410,x=tankPointer(e);if(y>90&&y<265&&Math.abs(x-(235+530*controls.fraction/100))<30){resizing=true;dragInProgress=true;cvs.setPointerCapture(e.pointerId);e.preventDefault()}});
cvs.addEventListener("pointermove",e=>{if(resizing)set("fraction",Math.round(clamp((tankPointer(e)-235)/530*100,10,90)*10)/10)});
cvs.addEventListener("pointerup",e=>{if(resizing){resizing=false;dragInProgress=false;commit({fraction:controls.fraction})}});
cvs.addEventListener("pointercancel",()=>{resizing=false;dragInProgress=false});

cvs.addEventListener("click",e=>{
  if(disabled||running||historic())return;
  const r=cvs.getBoundingClientRect(),x=(e.clientX-r.left)*1000/r.width,y=(e.clientY-r.top)*410/r.height;
  if(mode==="storage"){
    if(y<65&&x>430&&x<570){const caps=[0,50,100];commit({cap:caps[(caps.findIndex(v=>v>=controls.cap)+1)%3]});}
    else if(!automatic&&y>110&&y<260&&x>295&&x<455)commit({split:clamp(controls.split+10,0,100)});
    else if(!automatic&&y>110&&y<260&&x>550&&x<710)commit({split:clamp(controls.split-10,0,100)});
  }
});
cvs.addEventListener("mousemove",e=>{
  const r=cvs.getBoundingClientRect(),x=(e.clientX-r.left)*1000/r.width,y=(e.clientY-r.top)*410/r.height;
  let tip=mode==="loadout"&&!disabled?"Drag the yellow divider to resize fuel and oxygen tanks":"";
  if(mode==="storage"&&!disabled&&!historic()){
    if(y<65&&x>430&&x<570)tip="Click power bus to cycle cooling cap";
    else if(!automatic&&y>110&&y<260&&((x>295&&x<455)||(x>550&&x<710)))tip="Click tank to send it 10 percentage points more power";
  }
  cvs.title=tip;cvs.style.cursor=mode==="loadout"&&!disabled?"ew-resize":tip?"pointer":"default";
});
scene.addEventListener("dragover",e=>{if(!disabled){e.preventDefault();scene.classList.add("over");}});
scene.addEventListener("dragleave",()=>scene.classList.remove("over"));
scene.addEventListener("drop",e=>{
  e.preventDefault();scene.classList.remove("over");if(disabled)return;
  try {
    const d=JSON.parse(e.dataTransfer.getData("text/plain"));
    if(mode==="shield"&&d.group==="shield")commit({flux:d.value});
    else if(mode==="loadout"&&d.group==="loadout")commit({fraction:d.value});
    else if(mode==="refuel"&&d.group==="operation")commit({action:d.value});
    else if(mode==="storage"&&d.group==="power")commit({cap:d.value});
    else if(mode==="storage"&&d.group==="allocation"&&!automatic){
      const rect=cvs.getBoundingClientRect();
      const target=(e.clientX-rect.left)/rect.width<.5?"fuel":"oxygen";
      if(target!==d.value)commit({split:clamp(controls.split+(target==="fuel"?10:-10),0,100)});
    }
  }catch{}
});
new ResizeObserver(height).observe(document.body);
post("streamlit:componentReady",{apiVersion:1});height();requestAnimationFrame(draw);
