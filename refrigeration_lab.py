"""Cycle design, refrigeration power and long-duration ZBO laboratory."""
from dataclasses import replace
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from baseline import V_tank, fill
from mission_engine import CryogenicTank
from thermal_model import ThermalDesign, steady_wall, heat_paths
from refrigeration_model import (CycleDesign, default_jt, safe_cycle, pressure_sweep,
                                 simulate_storage)

COLORS=["#94a3b8","#38bdf8","#f59e0b"]
NAMES=["Fractional Carnot","Reverse Brayton","Joule–Thomson"]
_F=st.cache_data(show_spinner=False)(safe_cycle)
_sweep=st.cache_data(show_spinner=False)(pressure_sweep)
_storage=st.cache_data(show_spinner=False)(simulate_storage)


def chart(x,y):
    fig=go.Figure()
    fig.update_layout(xaxis_title=x,yaxis_title=y,height=390,
                      margin=dict(l=10,r=10,t=25,b=10),
                      legend=dict(orientation="h",y=1.12))
    return fig


def line(fig,x,y,name,color):
    fig.add_scatter(x=x,y=y,name=name,mode="lines",line=dict(color=color,width=2))


def show(fig,key):
    st.plotly_chart(fig,use_container_width=True,key=key)


def cycle_controls(fluid, which):
    jt=which=="Joule–Thomson"
    default=default_jt(fluid) if jt else CycleDesign()
    prefix="jt_" if jt else "rb_"
    with st.expander(which+" cycle configuration",expanded=not jt):
        a,b,c=st.columns(3)
        refrigerant=a.selectbox("Refrigerant",["Helium","Neon","Nitrogen","Hydrogen"],
                               index=["Helium","Neon","Nitrogen","Hydrogen"].index(default.refrigerant),
                               key=prefix+"fluid_"+fluid)
        lp=b.number_input("Low-side pressure [bar]",0.1,5.,default.low_bar,.1,
                          key=prefix+"low_"+fluid)
        ratio=c.number_input("Pressure ratio",1.1,60.,default.pressure_ratio,.5,
                             key=prefix+"ratio_"+fluid)
        a,b,c=st.columns(3)
        comp=a.slider("Compressor isentropic efficiency [%]",40.,95.,75.,1.,key=prefix+"comp")/100
        recup=b.slider("Recuperator effectiveness [%]",50.,99.9,default.recuperator_eff*100,.1,
                       key=prefix+"recup_"+fluid)/100
        motor=c.slider("Motor efficiency [%]",60.,100.,90.,1.,key=prefix+"motor")/100
        a,b=st.columns(2)
        cold=a.slider("Cold exchanger temperature approach [K]",.5,5.,1.,.5,key=prefix+"cold")
        warm=b.slider("Aftercooler temperature approach [K]",1.,15.,5.,1.,key=prefix+"warm")
        exp=.8; recover=.8; pre=default.precool_K; pre_eff=.25
        if jt:
            a,b=st.columns(2)
            pre=a.slider("High-pressure precooling temperature [K]",25.,380.,default.precool_K,1.,
                         key=prefix+"pre_"+fluid)
            pre_eff=b.slider("Precooler fraction of Carnot [%]",5.,50.,25.,1.,key=prefix+"preeff")/100
            st.caption("Setting precooling above the aftercooler temperature disables it. "
                       "Auxiliary refrigeration at the precool temperature is charged to electrical power.")
        else:
            a,b=st.columns(2)
            exp=a.slider("Turbine isentropic efficiency [%]",40.,95.,80.,1.,key=prefix+"exp")/100
            recover=b.slider("Turbine work converted to electrical power [%]",0.,100.,80.,1.,
                             key=prefix+"recover")/100
    return CycleDesign(which,refrigerant,lp,ratio,comp,exp,recup,motor,recover,cold,warm,pre,pre_eff)


def render_refrigeration_lab():
    st.title("Advanced Refrigeration & Zero-Boil-Off Laboratory")
    st.write("Compare real-fluid cryogenic refrigeration cycles and determine whether a "
             "limited electrical supply can preserve stored spacecraft propellant.")
    a,b,c=st.columns(3)
    fluid=a.selectbox("Stored propellant",["Oxygen","Hydrogen","Methane"],key="refrig_fluid")
    hot=b.slider("Heat rejection temperature [K]",200.,380.,311.,1.)
    eta=c.slider("Original fraction of Carnot efficiency [%]",5.,50.,20.,1.)/100
    tank=CryogenicTank(fluid,V_tank,fill,rejection_temperature=hot,efficiency=eta)
    d=ThermalDesign()
    tw=steady_wall(d,294.4,tank.T)
    qadv=sum(heat_paths(d,294.4,tw).values())
    a,b=st.columns(2)
    load=a.selectbox("Thermal load model",["Original prescribed heat leakage",
            "Advanced default thermal network (steady)","Custom constant heat leakage"])
    if load.startswith("Custom"):
        q=b.number_input("Heat leakage [W]",0.1,200.,12.112,1.)
    else:
        q=tank.Q_baseline if load.startswith("Original") else qadv
        b.metric("Constant heat leakage",f"{q:.3f} W")
    st.caption(f"Baseline tank: {V_tank:.3f} m³, 80% initial liquid volume, "
               f"cold-side saturation temperature {tank.T:.3f} K; "
               "thermal-network option uses its default design at 294.4 K, not a transient wall calculation.")
    rb=cycle_controls(fluid,"Reverse Brayton")
    jt=cycle_controls(fluid,"Joule–Thomson")
    results=[_F(rb,tank.T,hot),_F(jt,tank.T,hot)]
    reference=tank.cop()
    tab1,tab2,tab3=st.tabs(["Cycle comparison","Cycle state diagrams","Zero-boil-off storage"])
    with tab1:
        rows=[dict(Model=NAMES[0],COP=reference,**{"Electrical power for ZBO [W]":q/reference,
                   "Feasibility":"Fractional-Carnot estimate"})]
        for name,r in zip(NAMES[1:],results):
            rows.append(dict(Model=name,COP=r["cop"] if r["feasible"] else np.nan,
                 **{"Electrical power for ZBO [W]":q/r["cop"] if r["feasible"] else np.nan,
                    "Feasibility":"Refrigeration possible" if r["feasible"] else r["reason"]}))
        st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
        good=[r for r in rows if np.isfinite(r["COP"])]
        a,b=st.columns(2)
        with a:
            fig=go.Figure(go.Bar(x=[r["Model"] for r in good],y=[r["COP"] for r in good],
                                 marker_color=[COLORS[NAMES.index(r["Model"])] for r in good]))
            fig.update_layout(yaxis_title="Cooling COP",height=360,margin=dict(t=20,l=10,r=10,b=10))
            show(fig,"refrig_cop")
        with b:
            fig=go.Figure(go.Bar(x=[r["Model"] for r in good],
                                 y=[r["Electrical power for ZBO [W]"] for r in good],
                                 marker_color=[COLORS[NAMES.index(r["Model"])] for r in good]))
            fig.update_layout(yaxis_title="Electrical power [W]",yaxis_type="log",height=360,
                              margin=dict(t=20,l=10,r=10,b=10))
            show(fig,"refrig_zbo_power")
        st.caption("Infeasible cycles are excluded, not assigned artificial COPs. "
                   "The power chart uses a logarithmic axis because cryogenic cycle requirements can differ greatly.")
        st.subheader("Pressure ratio screening")
        which=st.radio("Cycle to sweep",NAMES[1:],horizontal=True,key="refrig_sweep")
        current=rb if which==NAMES[1] else jt
        if st.button("Calculate pressure-ratio sweep",key="refrig_sweep_run"):
            with st.spinner("Evaluating real-fluid cycle states..."):
                ratios=np.unique(np.r_[np.geomspace(1.2,60,23),current.pressure_ratio])
                st.session_state["refrig_last_sweep"]=(current,tank.T,hot,_sweep(current,tank.T,hot,ratios))
        saved=st.session_state.get("refrig_last_sweep")
        if saved and saved[:3]==(current,tank.T,hot):
            frame=pd.DataFrame(saved[3]); valid=frame[frame.feasible]
            fig=chart("High / low pressure ratio","Cooling COP")
            line(fig,frame.ratio,frame.cop,"Cycle COP",COLORS[1])
            show(fig,"refrig_sweep_curve")
            if len(valid):
                best=valid.loc[valid.cop.idxmax()]
                st.success(f"Best sampled feasible ratio: {best.ratio:.2f}; COP {best.cop:.5f}; "
                           f"ZBO power {q/best.cop:.1f} W.")
            else: st.warning("No feasible cycle in the sampled range.")
            st.download_button("Download pressure sweep",frame.to_csv(index=False),"cycle_sweep.csv","text/csv")
        with st.expander("Cycle energy equations"):
            st.latex(r"w_c=(h_{2s}-h_1)/\eta_c,\quad w_t=\eta_t(h_4-h_{5s})")
            st.latex(r"h_{JT,out}=h_{JT,in},\quad q_c=h_{cold,out}-h_{exp,out}")
            st.latex(r"w_{elec}=w_c/\eta_m-f_{rec}w_t+w_{pre},\quad COP=q_c/w_{elec}")
            st.latex(r"\dot m_r=\dot Q_c/q_c,\quad \dot W_{ZBO}=\dot Q_{leak}/COP")
            st.caption("Recuperator heat is internal and cancels from the net energy balance. "
                       "JT auxiliary precooling uses fractional Carnot at the specified precool sink minus 3 K. "
                       "Motor and unrecovered turbine work ultimately reject heat to the warm reservoir. "
                       "No pressure losses, parasitic heat loads, flow capacity limits or off-design compressor maps.")
            st.markdown("[NIST cryogenic refrigeration overview](https://trc.nist.gov/cryogenics/cryocoolers.html)")
    with tab2:
        selected=st.radio("Cycle",NAMES[1:],horizontal=True,key="refrig_states")
        r=results[NAMES[1:].index(selected)]
        if not r["feasible"]:
            st.warning(r["reason"])
        if r["states"]:
            frame=pd.DataFrame(r["states"])
            a,b,c=st.columns(3)
            a.metric("Specific useful cooling",f"{r['q_cold']/1000:.3f} kJ/kg")
            b.metric("Specific electrical work",f"{r['w_net']/1000:.3f} kJ/kg")
            c.metric("Recuperator minimum ΔT",f"{r['pinch']:.3f} K")
            if r["feasible"]:
                st.write(f"For {q:.2f} W cooling: refrigerant flow **{1000*q/r['q_cold']:.4f} g/s**; "
                         f"net electrical input **{q/r['cop']:.2f} W**; "
                         f"net heat rejection **{q+q/r['cop']:.2f} W**.")
            if selected==NAMES[2]:
                st.write(f"Auxiliary precooling work: **{r['w_precool']/1000:.3f} kJ/kg**; "
                         f"local JT coefficient: **{r['mu_JT_K_bar']:.3f} K/bar** (NaN if not single-phase).")
            a,b=st.columns(2)
            for col,x,y,xlabel,ylabel,key in [(a,"s","T","Specific entropy [kJ/(kg·K)]","Temperature [K]","TS"),
                    (b,"h","P","Specific enthalpy [kJ/kg]","Pressure [bar]","PH")]:
                with col:
                    fig=chart(xlabel,ylabel)
                    xv=np.r_[frame[x],frame[x].iloc[0]]/1000
                    yv=np.r_[frame[y],frame[y].iloc[0]]/(1e5 if y=="P" else 1)
                    labels=list(frame.name)+[frame.name.iloc[0]]
                    fig.add_scatter(x=xv,y=yv,mode="lines+markers+text",text=[str(i+1) for i in range(len(frame))]+[""],
                                    textposition="top center",hovertext=labels,name=selected,
                                    line=dict(color=COLORS[1]))
                    if y=="P": fig.update_yaxes(type="log")
                    show(fig,"refrig_"+key)
            st.caption("Lines connect calculated state points schematically; they are not resolved process trajectories.")
            frame.index=np.arange(1,len(frame)+1)
            display=pd.DataFrame({"State":frame.name,"T [K]":frame["T"],
                "P [bar]":frame.P/1e5,"h [kJ/kg]":frame.h/1000,"s [kJ/kg K]":frame.s/1000,
                "Vapor quality":frame.quality.where(frame.quality>=0)})
            st.dataframe(display,use_container_width=True)
            st.write(f"Cycle energy residual: {r['energy_error']:.2e} J/kg · "
                     f"Overall entropy generation: {r['entropy_generation']:.2e} J/(kg·K) · "
                     f"Recuperator entropy generation: {r['recup_entropy']:.2e} J/(kg·K)")
            st.download_button("Download cycle states",display.to_csv(),"refrigeration_states.csv","text/csv")
    with tab3:
        st.subheader("Electrical allocation and propellant preservation")
        with st.form("refrig_storage_form"):
            a,b=st.columns(2)
            days=a.slider("Storage duration [days]",1,30,30)
            power=b.number_input("Available electrical power [W]",0.,100000.,500.,50.)
            run=st.form_submit_button("Run ZBO storage comparison")
        settings=(fluid,rb,jt,q,power,days,hot,eta)
        if run:
            try:
                with st.spinner("Building temperature-dependent cycle maps and integrating tank states..."):
                    runs=[_storage(fluid,d,q,power,days,hot,eta) for d in (None,rb,jt)]
                st.session_state["refrig_storage"]=(settings,runs)
            except (ValueError,RuntimeError) as exc:
                st.error(f"Storage simulation could not complete: {exc}")
        saved=st.session_state.get("refrig_storage")
        if saved and saved[0]==settings:
            render_storage(saved[1],days,q)
        elif saved:
            st.info("Inputs changed. Run the simulation again.")
        else:
            st.info("Run a storage comparison to evaluate retention under the electrical limit.")


def render_storage(runs,days,heat_W):
    rows=[]
    for name,r in zip(NAMES,runs):
        h=r["history"]
        zbo=not r["depleted"] and r["stop_day"]>=days-1e-7 and h["vented_kg"][-1]<1e-6
        rows.append({"Model":name,"Liquid retained [%]":h["retained_pct"][-1],
                     "Vented [kg]":h["vented_kg"][-1],"Electricity [kWh]":h["energy_kWh"][-1],
                     "Days simulated":r["stop_day"],"No venting":zbo,
                     "Heat balanced throughout":bool(zbo and np.all(h["cooling_W"]>=heat_W-1e-6)),
                     "Initial electrical power for ZBO [W]":r["initial_power"]})
    st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
    st.caption("No venting is not necessarily zero evaporation: a sealed tank can warm and change phase distribution. "
               "Strict zero thermal boil-off requires heat removal to equal heat leakage. "
               "Infeasible cycle-map intervals provide no active cooling.")
    plots=[("retained_pct","Liquid retained [%]"),("pressure_kPa","Tank pressure [kPa]"),
           ("cooling_W","Cooling rate [W]"),("power_W","Electrical power [W]"),
           ("energy_kWh","Cumulative electrical energy [kWh]"),("cop","Cooling COP")]
    for i in range(0,len(plots),2):
        for col,(key,label) in zip(st.columns(2),plots[i:i+2]):
            with col:
                fig=chart("Time [days]",label)
                for name,r,color in zip(NAMES,runs,COLORS):
                    line(fig,r["history"]["day"],r["history"][key],name,color)
                show(fig,"refrig_history_"+key)
    st.markdown("**Conservation and second-law residuals**")
    st.dataframe(pd.DataFrame([{"Model":n,"Energy [J]":r["energy_error"],"Mass [kg]":r["mass_error"],
                               "Volume [m³]":r["volume_error"],"Min negative entropy rate [W/K]":r["min_entropy"]}
                              for n,r in zip(NAMES,runs)]),hide_index=True)
    frame=pd.concat([pd.DataFrame(r["history"]).assign(model=n) for n,r in zip(NAMES,runs)])
    st.download_button("Download storage comparison CSV",frame.to_csv(index=False),
                       "refrigeration_storage.csv","text/csv")
