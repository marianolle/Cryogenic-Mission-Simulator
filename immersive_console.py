"""Local Streamlit component adapters. The browser edits commands, never tank state."""
import math
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from baseline import q_MLI, P_relief
from mission_scenarios import lunar_daylight
from gameplay import next_checkpoint,checkpoints,PREDICTIONS
from campaign import unlocked_equipment
from contingencies import MODES, ATTITUDES
from operations import storage_strategies,refuel_strategies,prediction_stats
from mission_challenges import storage_tasks,refuel_tasks
from flight_playback import storage_frames, refuel_frames
from refueling_model import ENERGY_LIMIT,VENT_LIMIT,LINE_MARGIN

_console=components.declare_component("cryogenic_console",path=str(Path(__file__).parent/"console_frontend"))

ACTIONS=("Precondition lines","Transfer propellant","Hold / storage")

def bounded_number(value,lo,hi,step=1.0):
    """Validate browser inputs before accepting changes to native controls."""
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):
        return None
    if not lo<=value<=hi:return None
    return round(round(value/step)*step,8)

def validated_event(event,context,mode,seen,disabled=False,automatic=False):
    if disabled or not isinstance(event,dict) or event.get("context")!=context or event.get("mode")!=mode:
        return {}
    token=event.get("id")
    if not isinstance(token,str) or not token or len(token)>100 or token==seen:return {}
    v=event.get("values")
    if not isinstance(v,dict):return {}
    out={}
    if mode=="storage":
        for name,limit,step in (("cap",(0,100),5),("split",(0,100),1)):
            if name=="split" and automatic:continue
            n=bounded_number(v.get(name),*limit,step)
            if n is not None:out[name]=int(n)
        if isinstance(v.get("attitude"),str) and v["attitude"] in ATTITUDES:out["attitude"]=v["attitude"]
        if v.get("prediction") in PREDICTIONS:out["prediction"]=v["prediction"]
        if isinstance(v.get("stance"),str) and v["stance"] in MODES:out["stance"]=v["stance"]
    elif mode=="loadout":
        n=bounded_number(v.get("fraction"),10,90,.1)
        if n is not None:out["fraction"]=n
    elif mode=="shield":
        n=bounded_number(v.get("flux"),0.5,10,.001)
        if n is not None:out["flux"]=n
    elif mode=="refuel":
        if v.get("action") in ACTIONS:out["action"]=v["action"]
        n=bounded_number(v.get("rate"),.01,.25,.01)
        if n is not None:out["rate"]=n
        n=bounded_number(v.get("line"),0,100,5)
        if n is not None:out["line"]=int(n)
    if mode in ("storage","refuel") and v.get("forecast") is True:out["forecast"]=True
    elif mode in ("storage","refuel") and v.get("execute") is True:
        # Duration is selected from server-provided presets, never free-form browser input.
        allowed=("short","medium","long","checkpoint")
        if v.get("interval") in allowed:out["execute"]=v["interval"]
    return out

def _render(mode,context,data,controls,keys,key,disabled=False,automatic=False,forecast_fn=None,forecast_key=None,forecast_signature=None):
    ack_key="_console_ack_"+key
    ack=st.session_state.get(ack_key,"")
    if forecast_key:
        saved=st.session_state.get(forecast_key,{})
        if saved.get("context")==context and saved.get("signature")==forecast_signature:
            data["strategies"]=saved.get("strategies",[])
            data["forecast_error"]=saved.get("error","")
    result=_console(mode=mode,context=context,data=data,controls=controls,disabled=disabled,
                    automatic=automatic,ack=ack,key=key,default=None)
    changes=validated_event(result,context,mode,ack,disabled,automatic)
    if changes:
        st.session_state[ack_key]=result["id"]
        execute=changes.pop("execute",None)
        forecast=changes.pop("forecast",False)
        for name,val in changes.items():
            if name in keys:st.session_state[keys[name]]=val
        if forecast and forecast_fn and forecast_key:
            try:
                st.session_state[forecast_key]={"context":context,"signature":forecast_signature,"strategies":forecast_fn()}
            except Exception:
                st.session_state[forecast_key]={"context":context,"signature":forecast_signature,"error":"Strategy solver could not complete. Try a shorter command."}
            st.rerun()
        if execute:return execute
        # Native widgets are rendered after this adapter and consume the same values.
        # The component locally previews the command immediately without an engine step.

def _tank(t):
    r=t.snapshot()
    return dict(fluid=t.fluid,fill=float(r["liquid_fraction"]),mass=float(r["liquid_mass"]),
                pressure=float(t.P/1000),temperature=float(t.T),heat=float(t.Q_baseline),cop=float(t.cop()),
                vapor=float(r["vapor_mass"]),relief=float(t.P_relief/1000),venting=bool(t.valve_open),vented=float(t.m_vented))

def storage_console(m,metadata,turns,outcome=None):
    cap=int(st.session_state.get("flight_cooling_cap",round(m.cooler_power_fraction*100)))
    auto=bool(st.session_state.get("mission_automatic",False))
    split=float(100*m.recommended_power_fraction()) if auto else int(st.session_state.get("mission_power_allocation",round(m.fuel_power_fraction*100)))
    stance=st.session_state.get("flight_stance",m.contingency_mode)
    attitude=st.session_state.get("flight_attitude",m.attitude)
    available=m.available_power(stance,attitude)
    if m.energy_budget_kwh is not None and m.total_energy()>=m.energy_budget_kwh-1e-8:available=0.
    age=m.time/86400
    event=turns[-1] if turns else {}
    fault=m.power_failure_day is not None and age>=m.power_failure_day
    data=dict(tanks=[_tank(m.fuel),_tank(m.oxidizer)],available=float(available),
              multiplier=float(m.heat_multiplier(stance,attitude)),progress=float(m.time/m.duration_seconds),
              day=float(age),duration=float(m.duration_days),reserve=float(m.usable_propellant()),
              energy=float(m.total_energy()),budget=m.energy_budget_kwh,
              fault=bool(fault),night=m.environment=="Lunar day/night" and not lunar_daylight(age),
              heat_environment=m.environment,mission=metadata["name"],last_event=event.get("Checkpoints",""),
              engineering_view=bool(st.session_state.get("flight_details",False)),feedback=st.session_state.get("flight_feedback",""),delta_reserve=float(event.get("Usable change (kg)",0)),delta_energy=float(event.get("Energy (kWh)",0)),
              delta_vent=float(event.get("Vented (kg)",0)),finished=bool(m.completed or m.failed),
              failed=bool(m.failed),status=m.status)
    previous=st.session_state.get("visual_before_storage",{})
    if previous.get("time")==m.time:data["previous_tanks"]=previous["tanks"]
    context=f"{metadata.get('console_run',metadata['name'])}:{m.time:.6f}"
    stage=next_checkpoint(metadata["name"],m.duration_days,age)
    data.update(tasks=storage_tasks(m,turns),new_awards=event.get("Achievements",[]),frames=storage_frames(m,event.get("Start day",age)),retention=float(m.usable_retention()),
                target=metadata["target"],vented=float(m.total_vented()),initial=float(m.initial_usable_propellant),
                checkpoint=stage[0]-age if stage else m.duration_days-age,
                success=bool(outcome and outcome["success"]),score=float(outcome["total"]) if outcome else None,
                recommended=round(m.recommended_power_fraction()*100),stage=stage[1] if stage else "Arrival / handover",
                contingency_active=m.contingency_active(),contingency_mode=m.contingency_mode,
                anomaly_end=m.contingency_window[1] if m.contingency_active() else None,
                base_available=float(available/m.flight_factors(stance,attitude)[1]),base_multiplier=float(m.base_heat_multiplier()),
                contingency_modes=MODES,attitudes=ATTITUDES,attitude=m.attitude,
                mass_target=metadata.get("mass_target"),prediction_stats=prediction_stats(turns),
                last_prediction=event.get("Prediction correct"),stages=[dict(at=t,title=label,brief=brief) for t,label,brief in checkpoints(metadata["name"],m.duration_days)])
    return _render("storage",context,data,dict(cap=cap,split=split,stance=stance,attitude=attitude,prediction=st.session_state.get("flight_prediction",PREDICTIONS[0])),
            dict(cap="flight_cooling_cap",split="mission_power_allocation",stance="flight_stance",attitude="flight_attitude",prediction="flight_prediction"),
            "live_storage_console",m.completed or m.failed,auto,
            forecast_fn=lambda:storage_strategies(m,metadata,auto,st.session_state.get("flight_stance",stance)),forecast_key="_storage_strategies",forecast_signature=(auto,stance))

def shield_console(name,total_volume,heat_key):
    flux=float(st.session_state.get(heat_key,q_MLI))
    _render("shield",name,dict(volume=float(total_volume),baseline=float(q_MLI),mission=name,
            equipment=unlocked_equipment(st.session_state.get("flight_records",{}))),
            dict(flux=flux),dict(flux=heat_key),"shield_console_"+name)

def loadout_console(name,system,volume,fill,ideal,key,rho_f,rho_o,ratio,locked):
    fraction=ideal*100 if locked else st.session_state.get(key,round(ideal*100,1))
    return _render("loadout",name+":"+system,dict(mission=name,volume=float(volume),fill=float(fill),ideal=round(ideal*100,1),
            fuel="Hydrogen" if system=="Hydrolox" else "Methane",rho_f=float(rho_f),rho_o=float(rho_o),ratio=float(ratio)),
            dict(fraction=float(fraction)),dict(fraction=key),"loadout_"+name+"_"+system,disabled=locked)

def refueling_console(m,turns):
    action=st.session_state.get("refuel_action",ACTIONS[0])
    rate=float(st.session_state.get("refuel_flow_control",.10))
    line=int(st.session_state.get("refuel_line_control",100))
    tanks=[]
    for key in ("donor_fuel","donor_oxidizer","receiver_fuel","receiver_oxidizer"):
        t=m.tanks[key]
        tanks.append(dict(fluid=t.fluid,fill=float(t.fill),mass=float(t.ml),
                          pressure=float(t.P/1000),temperature=float(t.T),vapor=float(t.mv),relief=float(P_relief/1000)))
    lines=[dict(name=r,temperature=float(m.lines[r].T),donor=float(m.tanks["donor_"+r].T)) for r in ("fuel","oxidizer")]
    last=m.history[-1]
    event=turns[-1] if turns else {}
    data=dict(tanks=tanks,lines=lines,minutes=float(m.time/60),progress=float(m.time/14400),
              delivered=float(m.delivered),target=float(m.target),energy=float(m.energy),
              flow=float(last["flow_kg_s"]),last_action=last["action"],
              last_event=event.get("Checkpoints",""),delta_vent=float(event.get("Vented (kg)",0)),
              engineering_view=bool(st.session_state.get("flight_details",False)),feedback=st.session_state.get("refuel_feedback",""),delta_reserve=float(event.get("Usable delivery change (kg)",0)),delta_energy=float(event.get("Energy (kWh)",0)),
              finished=bool(m.completed),failed=bool(m.completed and not m.success))
    previous=st.session_state.get("visual_before_refuel",{})
    if previous.get("time")==m.time:data["previous_tanks"]=previous["tanks"]
    context=f"{st.session_state.get('refuel_console_run','refuel')}:{m.time:.6f}"
    stage=next_checkpoint("Mission 03 — Orbital Refueling",240,m.time/60)
    data.update(tasks=refuel_tasks(turns),new_awards=event.get("Achievements",[]),frames=refuel_frames(m,event.get("Start minute",m.time/60)),budget=ENERGY_LIMIT,vented=float(m.vented),
                checkpoint=stage[0]-m.time/60 if stage else 240-m.time/60,
                success=bool(m.success),mission="Mission 03 — Orbital Refueling",stage=stage[1] if stage else "Transfer window closes",
                vent_limit=VENT_LIMIT,line_margin=LINE_MARGIN,first_conditioned=m.first_transfer_conditioned,
                stages=[dict(at=t,title=label,brief=brief) for t,label,brief in checkpoints("Mission 03 — Orbital Refueling",240)])
    return _render("refuel",context,data,dict(action=action,rate=rate,line=line),
            dict(action="refuel_action",rate="refuel_flow_control",line="refuel_line_control"),
            "live_refuel_console",m.completed,forecast_fn=lambda:refuel_strategies(m),forecast_key="_refuel_strategies")
