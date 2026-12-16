"""Interactive orbital propellant-transfer challenge under Mission Mode."""
import copy
import uuid
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from mission_scenarios import REFUEL, MARS
from immersive_console import refueling_console
from hangar import render_hangar
from mission_challenges import refuel_earned
from mission_scenarios import ADVANCED_MISSIONS
from flight_ui import render_context, tool_button, record_result, finish_to_board, stage_panel, show_awards, command_log, cockpit_navigation
from gameplay import next_checkpoint, bounded_interval, reached_checkpoints, refuel_awards, refuel_forecast
from refueling_model import RefuelingMission, DURATION, POWER_LIMIT, ENERGY_LIMIT, VENT_LIMIT, LINE_MARGIN


def chart(frame,columns,title,ylabel):
    fig=go.Figure()
    for col,name in columns:
        fig.add_trace(go.Scatter(x=frame.minutes,y=frame[col],name=name))
    fig.update_layout(title=title,xaxis_title="Mission elapsed time [min]",yaxis_title=ylabel)
    return fig


def launch_refuel(system):
    st.session_state["refuel_mission"]=RefuelingMission(system)
    st.session_state["refuel_turns"]=[]
    st.session_state.pop("visual_before_refuel",None)
    st.session_state["refuel_console_run"]=uuid.uuid4().hex
    for key in ("refuel_action","refuel_flow_control","refuel_line_control"):
        st.session_state.pop(key,None)
    st.session_state.pop("refuel_guided",None)
    st.session_state.pop("flight_details",None)
    st.rerun()


def render_refueling_lab():
    if "refuel_mission" not in st.session_state:
        cfg=render_hangar(REFUEL,ADVANCED_MISSIONS[REFUEL])
        if cfg:launch_refuel(cfg["system"])
        with st.expander("Manual refueling setup / skip assembly",expanded=False):
            st.header(REFUEL)
            st.write("Transfer liquid fuel and oxidizer between spacecraft. Chill the lines, select a flow rate, and preserve electrical resources.")
            system=st.selectbox("Refueling propellant system",["Methalox","Hydrolox"],key="refuel_system")
            target=500 if system=="Methalox" else 150
            a,b,c,d=st.columns(4)
            a.metric("Mission window","4 hours");b.metric("Delivery objective",f"{target} kg")
            c.metric("Shared electrical power",f"{POWER_LIMIT:.0f} W");d.metric("Energy budget",f"{ENERGY_LIMIT:g} kWh")
            render_context(REFUEL,"refuel_brief")
            st.markdown(f"**Mission requirements:** deliver at least {target} kg of additional usable liquid propellant, "
                        f"condition both lines within {LINE_MARGIN:g} K of their donor temperatures before first flow, "
                        f"vent no more than {VENT_LIMIT:g} kg, and complete the four-hour window.")
            st.caption("Both spacecraft have 2.874 m³ total tank volume and ideal initial fuel/oxidizer volume splits. "
                       "The donor starts at 80% fill and 150 kPa; the receiver starts at 25% fill and 101.325 kPa.")
            if st.button("Launch Refueling Mission",type="primary"):
                launch_refuel(system)
        return
    m=st.session_state["refuel_mission"]
    with st.container(key="flight_nav"):
        _,guided,details=cockpit_navigation("refuel",m.completed)
    st.session_state.setdefault("refuel_action","Precondition lines")
    st.session_state.setdefault("refuel_flow_control",.10)
    st.session_state.setdefault("refuel_line_control",100)
    with st.container(key="flight_cockpit"):
        direct_command=refueling_console(m,st.session_state.get("refuel_turns",[]))
    with st.container(key="flight_native_before"):
        stage_panel(REFUEL,DURATION/60,m.time/60,unit="minute",ended=m.completed)
        st.progress(min(1.,m.time/DURATION),text=f"{m.time/60:.1f} of {DURATION/60:g} mission minutes")
        with st.expander("Flight resources and delivery status"):
            a,b,c,d=st.columns(4)
            a.metric("Usable propellant delivered",f"{m.delivered:.2f} kg",f"{m.delivered-m.target:+.2f} kg vs objective")
            b.metric("Total mass transferred",f"{m.transferred:.2f} kg")
            c.metric("Electrical energy",f"{m.energy:.3f} / {ENERGY_LIMIT:g} kWh")
            d.metric("Mass vented",f"{m.vented:.3f} kg")
        if m.completed:
            awards=refuel_awards(m)
            record_result(REFUEL,m.success,f"{'Mission successful' if m.success else 'Objective not met'} · {m.delivered:.1f} kg delivered",m.delivered,awards)
            show_awards(awards)
            (st.success if m.success else st.error)("Mission successful" if m.success else "Mission completed — objectives not satisfied")
        if st.session_state.get("refuel_feedback"):
            st.info(st.session_state["refuel_feedback"])
    with st.container(key="flight_native_commands"):
        with st.expander("Detailed spacecraft sensor readings"):
            st.subheader("Spacecraft tank telemetry")
            left,right=st.columns(2)
            for col,vehicle in ((left,"donor"),(right,"receiver")):
                with col:
                    st.markdown(f"**{vehicle.capitalize()} spacecraft**")
                    for role in ("fuel","oxidizer"):
                        t=m.tanks[vehicle+"_"+role]
                        st.markdown(f"{t.fluid} · {role}")
                        st.progress(float(max(0,min(1,t.fill))),text=f"Liquid fill: {100*t.fill:.1f}%")
                        a,b,c=st.columns(3)
                        a.metric("Liquid mass",f"{t.ml:.2f} kg")
                        b.metric("Temperature",f"{t.T:.2f} K")
                        c.metric("Pressure",f"{t.P/1000:.2f} kPa")
            st.subheader("Transfer line conditioning")
            for col,role in zip(st.columns(2),("fuel","oxidizer")):
                t=m.tanks["donor_"+role]
                delta=m.lines[role].T-t.T
                col.metric(f"{role.capitalize()} line temperature",f"{m.lines[role].T:.2f} K",f"{delta:+.1f} K vs donor",delta_color="inverse")
                (col.success if delta<=LINE_MARGIN else col.warning)("Conditioned" if delta<=LINE_MARGIN else "Warm line")
            if m.first_transfer_conditioned is False:
                st.error("First transfer began before both lines were conditioned. The conditioning objective cannot be recovered in this run.")
            elif m.first_transfer_conditioned:
                st.success("Both lines were conditioned before first transfer.")
            else:
                st.caption("Preconditioning requirement is checked at the first actual liquid flow.")
        render_context(REFUEL,"refuel_active")
        st.subheader("Choose your next command")
        action=st.radio("Operation",["Precondition lines","Transfer propellant","Hold / storage"],horizontal=True,disabled=m.completed,key="refuel_action")
        x,y,z=st.columns(3)
        rate=x.slider("Total requested flow [kg/s]",.01,.25,step=.01,key="refuel_flow_control",disabled=m.completed or action!="Transfer propellant")
        line_fraction=y.slider("Power allocated to line cooling [%]",0,100,step=5,key="refuel_line_control",disabled=m.completed or action=="Hold / storage")/100
        options={"5 minutes":5,"15 minutes":15,"30 minutes":30,"60 minutes":60,"90 minutes":90,"120 minutes":120,
                 "Until mission end":max(0,(DURATION-m.time)/60)}
        next_stage=next_checkpoint(REFUEL,DURATION/60,m.time/60)
        if next_stage:options["Until next checkpoint"]=next_stage[0]-m.time/60
        interval=z.selectbox("Command duration",list(options),index=2,disabled=m.completed)
        requested=options[interval]
        if direct_command:requested={"short":5,"medium":15,"long":30,"checkpoint":next_stage[0]-m.time/60 if next_stage else (DURATION-m.time)/60}[direct_command]
        planned=bounded_interval(REFUEL,DURATION/60,m.time/60,requested,guided)
        if not m.completed:
            st.caption(f"Command will advance {planned:g} minutes.")
        if action=="Transfer propellant" and not m.completed:
            if any(m.lines[r].T-m.tanks["donor_"+r].T>LINE_MARGIN for r in m.lines):
                st.warning("Transfer lines are warm. Chill them before your first transfer to meet the conditioning objective.")
            else:
                st.success("Transfer lines are within the conditioning target.")
        with st.expander("How this command works"):
            st.write("Transfer flow follows the engine mixture ratio; pump work is supplied first, line cooling next, "
                     "and remaining power is allocated to tank cooling. Flow is automatically limited by pump power, "
                     "receiver capacity and donor reserve. No transfer occurs during conditioning or hold.")
            tool_button("Propellant properties","refuel_properties")
        if not m.completed and st.button("Preview next 15 minutes",key="refuel_preview"):
            try:
                with st.spinner("Simulating the chosen transfer command on a copy…"):
                    preview=refuel_forecast(m,planned,action,rate,line_fraction)
                st.dataframe(pd.DataFrame([preview]).round(3),hide_index=True,width="stretch")
                st.caption("Preview only: no propellant or electricity has been consumed in your mission.")
            except (ValueError,RuntimeError) as error:
                st.warning(f"Preview unavailable: {error}. Your vehicles are unchanged.")
        execute_clicked=st.button("Execute Refueling Command",type="primary",disabled=m.completed)
    if execute_clicked or (direct_command and not m.completed):
        try:
            candidate=copy.deepcopy(m)
            with st.spinner("Integrating tank and line energy balances…"):
                candidate.advance(planned,action,rate,line_fraction)
            st.session_state["visual_before_refuel"]={"time":candidate.time,"tanks":[
                {"fill":m.tanks[k].fill,"pressure":m.tanks[k].P/1000}
                for k in ("donor_fuel","donor_oxidizer","receiver_fuel","receiver_oxidizer")]}
            st.session_state["refuel_mission"]=candidate
            st.session_state["refuel_feedback"]=(f"Command result · {candidate.delivered-m.delivered:+.2f} kg usable liquid delivered; "
                f"{candidate.vented-m.vented:.3f} kg vented; {candidate.energy-m.energy:.3f} kWh used. "
                +("Line cooling reduces the heat transferred into the cryogenic liquid." if action=="Precondition lines" else
                  "Usable delivery can differ from gross transfer because of heating, venting and mixture balance."))
            crossed=reached_checkpoints(REFUEL,DURATION/60,m.time/60,candidate.time/60)
            if crossed:
                st.session_state["refuel_feedback"]+=" Checkpoint: "+crossed[-1][1]+". "+crossed[-1][2]
            st.session_state.setdefault("refuel_turns",[]).append({
                "Start minute":m.time/60,"End minute":candidate.time/60,"Operation":action,
                "Requested flow (kg/s)":rate if action=="Transfer propellant" else 0,
                "Line cooling share (%)":100*line_fraction if action!="Hold / storage" else 0,
                "Usable delivery change (kg)":candidate.delivered-m.delivered,
                "Vented (kg)":candidate.vented-m.vented,"Energy (kWh)":candidate.energy-m.energy,
                "Achievements":refuel_earned(m,candidate,st.session_state.get("refuel_turns",[])),
                "Checkpoints":", ".join(s[1] for s in crossed)})
            st.rerun()
        except (ValueError,RuntimeError) as error:
            st.error(f"Command could not execute: {error}. Previous state preserved.")
    # Full historical plots and export tables are generated on demand.
    if details:
        with st.container(key="flight_native_after"):
            st.subheader("Mission requirements")
            criteria=[(m.delivered>=m.target,f"Deliver at least {m.target:g} kg of additional usable liquid propellant"),
                      (m.first_transfer_conditioned is True,"Condition both lines before first transfer"),
                      (m.vented<=VENT_LIMIT,f"Vent no more than {VENT_LIMIT:g} kg"),
                      (m.energy<=ENERGY_LIMIT+1e-7,"Remain within electrical energy budget"),
                      (m.peak_pressure<=250000+1e-3,"Respect tank relief pressure"),
                      (m.completed,"Complete the full mission window")]
            for passed,label in criteria:
                st.markdown(("✅ " if passed else "❌ " if m.completed else "○ ")+label)
            h=pd.DataFrame(m.history)
            st.subheader("Flight history")
            st.plotly_chart(chart(h,[("delivered_usable_kg","Additional usable liquid"),("vented_kg","Vented")],
                "Delivered propellant","Mass [kg]"),width="stretch")
            with st.expander("Detailed mass transfer telemetry"):
                st.plotly_chart(chart(h,[("transferred_kg","Gross transferred"),("delivered_usable_kg","Additional usable liquid"),
                    ("vented_kg","Vented")],"Propellant transfer","Mass [kg]"),width="stretch")
                st.plotly_chart(chart(h,[(k+"_liquid_kg",k.replace("_"," ").title()) for k in m.tanks],
                    "Liquid inventory","Mass [kg]"),width="stretch")
                st.plotly_chart(chart(h,[("flow_kg_s","Actual flow")],"Transfer flow","Flow [kg/s]"),width="stretch")
            with st.expander("Detailed thermal telemetry"):
                st.plotly_chart(chart(h,[(r+"_line_K",r.title()+" line") for r in m.lines]+
                    [("donor_"+r+"_temperature_K",r.title()+" donor tank") for r in m.lines],
                    "Line preconditioning","Temperature [K]"),width="stretch")
                st.plotly_chart(chart(h,[(k+"_pressure_kPa",k.replace("_"," ").title()) for k in m.tanks],
                    "Tank pressures","Pressure [kPa]"),width="stretch")
                st.plotly_chart(chart(h,[("total_power_W","Total consumed"),("pump_W","Pump")],
                    "Electrical power consumption","Power [W]"),width="stretch")
                st.plotly_chart(chart(h,[("line_heat_to_fluid_kJ","Line heat entering stream")],
                    "Integrated thermal load on transferred fluid","Heat [kJ]"),width="stretch")
            with st.expander("Thermodynamic verification"):
                checks=pd.DataFrame({"Metric":["Combined mass residual [kg]","Combined energy residual [J]",
                    "Maximum tank energy residual [J]","Maximum tank volume residual [m³]","Maximum electrical power [W]"],
                    "Value":[m.mass_error,m.energy_error,max(t.energy_error for t in m.tanks.values()),
                    max(t.volume_error for t in m.tanks.values()),h.total_power_W.max()]})
                st.dataframe(checks,hide_index=True,width="stretch")
                if m.mass_error<1e-6 and m.energy_error<.01 and h.total_power_W.max()<=POWER_LIMIT+1e-7:
                    st.success("Combined mass, energy and shared power checks passed.")
                else: st.warning("Review conservation or electrical constraints.")
                st.latex(r"\Delta U=Q_{in}-Q_{cool}+m_{in}h_{in}-m_{out}h_{out}-m_{vent}h_v")
                st.latex(r"C_{line}\dot T=G(T_{env}-T)-UA(T-T_{donor})-\dot Q_{cool,line}")
                st.caption("Combined balance includes both vehicles and both lines. Stream enthalpy cancels internally; pump work enters the transferred fluid. "
                           "The lumped line uses an illustrative pressure drop, thermal mass and heat transfer conductance. "
                           "Transfers assume settled saturated liquid extraction and homogeneous equilibrium on mixing. "
                           "No microgravity acquisition, contact forces, detailed two-phase piping, docking dynamics or flight qualification is modeled.")
            command_log(st.session_state.get("refuel_turns",[]),"refuel")
            st.download_button("Download refueling telemetry",h.to_csv(index=False),"refueling_telemetry.csv","text/csv")
            summary=pd.DataFrame([dict(system=m.system,completed=m.completed,success=m.success,
                usable_delivered_kg=m.delivered,gross_transferred_kg=m.transferred,vented_kg=m.vented,
                energy_kWh=m.energy,conditioned=m.first_transfer_conditioned,mass_error=m.mass_error,energy_error=m.energy_error)])
            st.download_button("Download refueling summary",summary.to_csv(index=False),"refueling_summary.csv","text/csv")
            if st.button("Return to Mission Selection",key="refuel_reset"):
                st.session_state.pop("refuel_mission",None)
                st.session_state.pop("refuel_feedback",None)
                st.session_state.pop("refuel_turns",None)
                st.session_state.pop("refuel_guided",None)
                st.session_state["mission_selection"]=MARS
                st.rerun()
