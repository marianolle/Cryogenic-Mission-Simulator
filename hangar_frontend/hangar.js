"use strict";
const $=id=>document.getElementById(id), post=(type,msg)=>parent.postMessage({isStreamlitMessage:true,type,...msg},"*");
let data,context,choices,selected={},installed={},running=false,launched=false,timers=[],lastHeight=0;
const slots=["fuel","receiver","shield","cooler","solar","battery"];
const titles=["Fuel system","Oxidizer tank","Thermal shield","Cryocooler","Solar wing","Energy reserve"];
const dockTitles=["Donor tank pair","Receiver tank pair","Transfer lines","Transfer pump","Power bus","Flight controller"];
const icons=["◉","◉","▧","✳","▥","▰"];
const fmt=(v,d=0)=>Number(v).toLocaleString("en-US",{maximumFractionDigits:d,minimumFractionDigits:d});
function height(){const h=Math.ceil($("hangar").getBoundingClientRect().height)+2;if(h!==lastHeight){lastHeight=h;post("streamlit:setFrameHeight",{height:h});}}
const option=slot=>choices[slot].find(x=>x.id===selected[slot])||choices[slot][0];
function setMessage(text){$("message").textContent=text;}
function attach(slot,id){
 if(running||!choices[slot]?.some(x=>x.id===id))return;
 selected[slot]=id;installed[slot]=id;render();
 const el=document.querySelector('.socket[data-slot="'+slot+'"]');el.classList.add("snap");
 setMessage(option(slot).label+" installed · configuration updated."); 
}
function estimate(){
 const p=data.preset,c=data.constants,system=option("fuel").value,prop=data.properties[system];
 if(data.docking)return {system,target:system==="Methalox"?500:150,power:c.refuel_power,energy:c.refuel_energy};
 const f=Math.min(.9,Math.max(.1,prop.rho_o/(prop.rho_o+prop.ratio*prop.rho_f)+option("receiver").value));
 const flux=option("shield").value,penalty=(p.insulation_design||data.mission.startsWith("Mission 7"))?.2*Math.max(0,1-flux/c.flux):0;
 const volume=p.volume*(1-penalty),fuel=.8*volume*f*prop.rho_f,ox=.8*volume*(1-f)*prop.rho_o;
 const area=x=>4*Math.PI*Math.pow(3*volume*x/(4*Math.PI),2/3);
 const qf=flux*area(f)/(1-c.other),qo=flux*area(1-f)/(1-c.other),eff=option("cooler").value;
 return {system,volume,fuel,ox,usable:(1+prop.ratio)*Math.min(fuel,ox/prop.ratio),heat:qf+qo,zbo:(qf*(c.hot-prop.temp_f)/prop.temp_f+qo*(c.hot-prop.temp_o)/prop.temp_o)/eff,power:p.power*option("solar").value,energy:p.energy*option("battery").value};
}
function render(){
 const n=Object.keys(installed).length,names=data.docking?dockTitles:titles;
 $("inventory").replaceChildren();$("sockets").replaceChildren();
 slots.forEach((slot,i)=>{
  const part=document.createElement("div");part.className="part"+(installed[slot]?" installed":"");part.draggable=!running;part.dataset.slot=slot;
  part.innerHTML='<span class="part-icon">'+icons[i]+'</span><div><label></label><select></select></div><button type="button"></button>';
  const handle=part.querySelector(".part-icon");handle.draggable=!running;handle.title="Drag "+names[i];part.querySelector("label").textContent=names[i];const select=part.querySelector("select");select.setAttribute("aria-label",names[i]+" variant");
  choices[slot].forEach(o=>{const item=new Option(o.label,o.id);item.title=o.detail;select.add(item);});
  select.value=selected[slot];part.title=option(slot).detail;select.disabled=running;select.onchange=()=>{selected[slot]=select.value;delete installed[slot];render();setMessage("New variant selected. Attach it to replace the removed component.");};
  const btn=part.querySelector("button");btn.textContent=installed[slot]?"Remove":"Install";btn.setAttribute("aria-label",btn.textContent+" "+names[i]);btn.disabled=running;
  btn.onclick=()=>{if(installed[slot]){delete installed[slot];render();setMessage(names[i]+" removed.");}else attach(slot,selected[slot]);};
  part.addEventListener("dragstart",e=>{if(running)return;e.dataTransfer.setData("text/plain",JSON.stringify({slot,id:selected[slot]}));e.dataTransfer.effectAllowed="copy";setMessage("Drop "+names[i]+" onto its illuminated socket.");});
  $("inventory").append(part);
  const socket=document.createElement("button");socket.type="button";socket.className="socket"+(installed[slot]?" installed":"");socket.dataset.slot=slot;socket.setAttribute("aria-label","Socket: "+names[i]);socket.disabled=running;
  socket.innerHTML='<span class="hardware"></span><span class="icon">'+(installed[slot]?"✓":icons[i])+'</span><b></b><span class="part-name"></span>';
  socket.querySelector("b").textContent=names[i];socket.querySelector(".part-name").textContent=installed[slot]?option(slot).label:"DROP MODULE";
  socket.onclick=()=>attach(slot,selected[slot]);
  socket.ondragover=e=>{e.preventDefault();socket.classList.add("hover");};socket.ondragleave=()=>socket.classList.remove("hover");
  socket.ondrop=e=>{e.preventDefault();socket.classList.remove("hover");try{const v=JSON.parse(e.dataTransfer.getData("text/plain"));if(v.slot!==slot){setMessage("That module belongs in the "+names[slots.indexOf(v.slot)]+" socket.");return;}attach(slot,v.id);}catch(_){setMessage("Select a component from the inventory.");}};
  $("sockets").append(socket);
 });
 $("installed").textContent=n+" / 6 installed";$("readiness").textContent=Math.round(n/6*100)+"%";$("buildProgress").style.width=n/6*100+"%";
 $("launch").disabled=n!==6||running;$("launch").textContent=n===6?(data.docking?"Begin rendezvous":data.mission.includes("Lunar Propellant Depot")?"Load & commission":"Fuel & launch"):"Complete assembly";
 $("reset").disabled=running;$("autofit").disabled=running;$("surprise").disabled=running;
 $("hint").textContent=n===6?"All systems installed · departure authorized.":"Attach all six modules to unlock departure.";
 $("assemblyNote").textContent=n===6?"INTEGRATION COMPLETE":(6-n)+" modules remaining";
 const v=estimate();$("objective").textContent=data.docking?"Transfer "+fmt(v.target)+" kg usable propellant in 4 hours.":"Preserve "+data.preset.target+"% for "+data.preset.duration+" days"+(data.preset.mass_target?" · arrival reserve ≥ "+fmt(data.preset.mass_target)+" kg":"") + ".";const metrics=data.docking?[["Delivery target",fmt(v.target)+" kg"],["Shared power",fmt(v.power)+" W"],["Energy budget",fmt(v.energy,1)+" kWh"],["Window","4 hr"]]:[["Usable reserve",fmt(v.usable)+" kg"],["Tank envelope",fmt(v.volume,2)+" m³"],["Baseline heat",fmt(v.heat,1)+" W"],["Zero boil-off power",fmt(v.zbo)+" W"],["Available power",fmt(v.power)+" W"],["Energy budget",fmt(v.energy)+" kWh"]];
 $("metrics").replaceChildren();metrics.forEach(([label,value])=>{const el=document.createElement("div");el.className="metric";el.innerHTML="<small></small><b></b>";el.querySelector("small").textContent=label;el.querySelector("b").textContent=value;$("metrics").append(el);});
 $("caution").textContent=data.docking?"Condition transfer lines before first flow.":data.preset.mass_target&&v.usable<data.preset.mass_target?"Warning: starting reserve is below the "+fmt(data.preset.mass_target)+" kg arrival objective.":v.zbo>v.power?"Full zero boil-off exceeds installed power. Plan a cooling strategy.":"Nominal power can cover the initial heat load; the mission energy budget still matters.";
 height();
}
function finish(){
 if(!running||launched)return;launched=true;timers.forEach(clearTimeout);$("movieTitle").textContent="Flight control online";$("movieDetail").textContent="Handing the validated vehicle configuration to the mission solver…";$("movieProgress").style.width="100%";$("skip").disabled=true;
 post("streamlit:setComponentValue",{dataType:"json",value:{context,action:"launch",parts:{...installed},surprise:$("surprise").checked}});
}
function launch(){
 if(running||Object.keys(installed).length!==6)return;
 running=true;render();$("cinematic").hidden=false;$("cinematic").classList.toggle("docking",data.docking);$("cinematic").classList.toggle("lunar",data.mission.includes("Lunar Propellant Depot"));[...$("loadingTanks").querySelectorAll("b")].forEach((e,i)=>e.textContent=data.docking?["Donor","Receiver"][i]:["Fuel","Oxidizer"][i]);$("partner").hidden=!data.docking;$("skip").disabled=false;const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
 const stages=data.docking?[["load","Propellant inventory confirmed","Donor and receiver start at the modeled fill levels."],["check","Rendezvous checks","Transfer lines remain warm. Conditioning happens during gameplay."],["depart","Docking approach","Flight control takes over the transfer operation."]]:[["load","Loading cryogenic propellant","Filling both tanks to the modeled 80% liquid volume."],["check","Systems checks · T−3","Verifying installed hardware and powering telemetry."],["depart",data.mission.includes("Lunar Propellant Depot")?"Depot commissioning":"Departure",data.mission.includes("Lunar Propellant Depot")?"Storage systems go online. The lunar mission clock starts at zero.":"Spacecraft leaves the assembly bay. Mission clock starts at zero."]];
 function stage(i){const [phase,title,detail]=stages[i];$("cinematic").dataset.phase=phase;$("movieTitle").textContent=title;$("movieDetail").textContent=detail;$("movieProgress").style.width=((i+1)/3*100)+"%";[...$("steps").children].forEach((e,j)=>e.className=j<(i===2?2:1)?"done":j===(i===2?2:1)?"active":"");setMessage(detail);}
 stage(0);timers.push(setTimeout(()=>stage(1),reduced?300:2300),setTimeout(()=>stage(2),reduced?600:4600),setTimeout(finish,reduced?900:6900));if(!reduced&&!data.docking){timers.push(setTimeout(()=>{$("movieTitle").textContent="Systems checks · T−2";},3000),setTimeout(()=>{$("movieTitle").textContent="Systems checks · T−1";},3800));}
}
$("reset").onclick=()=>{installed={};render();setMessage("Assembly cleared. Choose and install your hardware.");};
$("autofit").onclick=()=>{slots.forEach(s=>installed[s]=selected[s]);render();setMessage("All selected modules installed.");};
$("launch").onclick=launch;$("skip").onclick=finish;
window.addEventListener("message",ev=>{
 if(ev.source!==parent||ev.data?.type!=="streamlit:render")return;
 const a=ev.data.args;if(!a?.choices)return;
 if(context!==a.context){timers.forEach(clearTimeout);timers=[];context=a.context;data=a;choices=a.choices;selected={};installed={};running=false;launched=false;slots.forEach(s=>selected[s]=choices[s][0].id);$("cinematic").hidden=true;$("surprise").checked=false;[...$("steps").children].forEach((e,i)=>e.className=i===0?"active":"");}
 else {data=a;choices=a.choices;if(running)return;}
 $("mission").textContent=data.mission;$("brief").textContent=data.preset.description;$("surpriseRow").style.display=data.docking?"none":"flex";$("bayLabel").textContent=data.docking?"ORBITAL INTEGRATION BAY":"VEHICLE INTEGRATION BAY";setMessage("Drag parts to matching sockets or use Install.");render();
});
new ResizeObserver(height).observe($("hangar"));post("streamlit:componentReady",{apiVersion:1});height();
