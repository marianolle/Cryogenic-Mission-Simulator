"""Streamlit mission operations dashboard for the physics-based digital twin."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from health_model import (HealthConfig,HealthSimulation,FAULTS,CHANNELS,
                          forecast,maintenance_trend)

LABELS={"temperature":"Temperature [K]","pressure":"Pressure [kPa]",
        "liquid":"Liquid mass [kg]","heat":"Heat load estimate [W]",
        "cooling":"Cooling rate [W]","power":"Electrical power [W]"}
ACTION={
    "Normal":"Continue monitoring nominal telemetry.",
    "Temperature sensor drift":"Cross-check the temperature sensor against pressure-derived saturation temperature; recalibrate.",
    "Pressure sensor drift":"Check the pressure transducer against saturation temperature; use independent pressure verification.",
    "Insulation degradation":"Inspect insulation integrity and thermal bridges; assess additional cooling demand.",
    "Cryocooler degradation":"Review measured COP, inspect refrigerator performance and consider reallocating power.",
    "Power interruption":"Check electrical supply and initiate the simulated contingency power plan.",
    "Temperature sensor dropout":"Check telemetry continuity and switch to a redundant sensor if available.",
    "Sensor disagreement":"Cross-check both sensors with an independent reference before trusting either reading.",
    "State deviation":"Investigate the persistent tank-state discrepancy; review assumptions and thermal history."
}


def chart(x,y):
    fig=go.Figure()
    fig.update_layout(xaxis_title=x,yaxis_title=y,height=320,
                      margin=dict(l=10,r=10,t=20,b=10),
                      legend=dict(orientation="h",y=1.14))
    return fig


def trace(fig,x,y,name,color,dash="solid"):
    fig.add_scatter(x=x,y=y,name=name,mode="lines",line=dict(color=color,dash=dash,width=1.8))


def band(fig,x,low,high,name,color="rgba(56,189,248,0.16)"):
    fig.add_scatter(x=x,y=low,mode="lines",line=dict(width=0),showlegend=False,hoverinfo="skip")
    fig.add_scatter(x=x,y=high,mode="lines",line=dict(width=0),fill="tonexty",
                    fillcolor=color,name=name,hoverinfo="skip")


def show(fig,key):
    st.plotly_chart(fig,use_container_width=True,key=key)


def render_health_lab():
    st.title("Spacecraft AI & System Health Monitoring")
    st.write("Operate a simulated cryogenic tank, compare its sensor telemetry with a nominal "
             "physics-based digital twin, detect subsystem faults and forecast maintenance needs.")
    with st.expander("Configure and initialize telemetry simulation",expanded=False):
        with st.form("health_config"):
            a,b,c=st.columns(3)
            fluid=a.selectbox("Working fluid",["Oxygen","Hydrogen","Methane"])
            days=b.slider("Mission duration [days]",1,30,14)
            power=c.slider("Available electrical power [W]",0.,2000.,500.,25.)
            a,b,c=st.columns(3)
            heat=a.number_input("Nominal thermal load [W]",1.,100.,12.112,1.,format="%.3f")
            variability=b.slider("Daily heat-load variation [%]",0.,40.,15.,1.)/100
            noise=c.slider("Sensor noise multiplier",.25,3.,1.,.25)
            a,b,c=st.columns(3)
            fault=a.selectbox("Scheduled fault",FAULTS,index=3)
            fault_day=b.number_input("Fault starts at day",0.,30.,3.,.5)
            ramp=c.slider("Gradual fault ramp duration [days]",0.,5.,2.,.25)
            a,b,c=st.columns(3)
            severity=a.slider("Fault severity [%]",10.,90.,60.,5.)/100
            threshold=b.slider("Residual threshold [σ]",2.,6.,3.,.5)
            persistence=c.slider("Consecutive detections required",1,8,3)
            a,b=st.columns(2)
            sample=a.selectbox("Telemetry interval [minutes]",[15,30,60],index=1)
            seed=b.number_input("Random seed",0,99999,42)
            st.caption("Severity is fractional added thermal load or lost efficiency; sensor drift "
                       "amplitude is 2 K or 15 kPa times severity. Dropout and power interruption are immediate. "
                       "The nominal twin knows commanded power and nominal heat history, not faults.")
            initialize=st.form_submit_button("Initialize / reset simulation")
        if initialize:
            config=HealthConfig(fluid,power,days,heat,variability,noise,int(seed),sample,fault,
                                fault_day,ramp,severity,threshold,persistence)
            st.session_state["health_sim"]=HealthSimulation(config)
            st.session_state["health_running"]=False
            st.session_state.pop("health_forecast",None)
    if "health_sim" not in st.session_state:
        st.session_state["health_sim"]=HealthSimulation(HealthConfig(duration_days=14.))
        st.session_state["health_running"]=False
    sim=st.session_state["health_sim"]
    a,b,c,d=st.columns(4)
    running=st.session_state.get("health_running",False)
    if a.button("Start live simulation" if not running else "Pause live simulation",key="health_toggle",
                disabled=sim.done):
        st.session_state["health_running"]=not running
        running=not running
    if b.button("Advance 6 hours",key="health_step",disabled=running or sim.done):
        sim.advance(6)
    if c.button("Advance 1 day",key="health_day",disabled=running or sim.done):
        sim.advance(24)
    if d.button("Run to end",key="health_run_end",disabled=running or sim.done):
        with st.spinner("Integrating mission telemetry..."):
            sim.advance(sim.c.duration_days*24)
    a,b,c=st.columns([2,1,1])
    selected=a.selectbox("Manual fault injection",FAULTS[1:],key="health_inject_type")
    if b.button("Inject fault now",key="health_inject",disabled=sim.done):
        sim.inject(selected)
    if c.button("Clear active fault",key="health_clear",disabled=sim.done):
        sim.inject("No fault")
    st.caption("Live mode advances six simulated hours per approximately one wall-clock second "
               "while this page is active. Clearing a fault restores nominal parameters, not previously lost propellant.")
    _live_dashboard(running)


def _live_dashboard(running):
    # A fragment updates only the dashboard while preserving widget/plant state.
    @st.fragment(run_every=1.0 if running else None)
    def dashboard():
        sim=st.session_state["health_sim"]
        if st.session_state.get("health_running",False) and not sim.done:
            sim.advance(6)
        if sim.done and st.session_state.get("health_running",False):
            st.session_state["health_running"]=False
            st.rerun()
        render_dashboard(sim)
    dashboard()


def render_dashboard(sim):
    df=sim.telemetry(); r=df.iloc[-1]; c=sim.c
    st.divider()
    a,b,d,e=st.columns(4)
    a.metric("Mission elapsed",f"{sim.day:.2f} / {c.duration_days:g} days")
    b.metric("Measured tank temperature",f"{r.measured_temperature:.3f} K" if np.isfinite(r.measured_temperature) else "No signal")
    d.metric("Measured pressure",f"{r.measured_pressure:.2f} kPa")
    e.metric("Measured liquid mass",f"{r.measured_liquid:.2f} kg")
    st.progress(min(1.,sim.day/c.duration_days))
    if sim.done:
        st.info("Simulation complete or two-phase model ended at liquid depletion.")
    if r.alert=="Normal":
        st.success("HEALTH STATUS: NORMAL — "+ACTION[r.alert])
    else:
        st.warning("HEALTH ALERT: "+r.alert+" — "+ACTION.get(r.alert,"Investigate."))
    st.caption(f"Nominal twin: {c.fluid}, {c.power_W:g} W power command, "
               f"{c.sample_minutes:g} min telemetry interval; {c.threshold:g}σ residual threshold with "
               f"{c.persistence} consecutive classifications.")
    tab1,tab2,tab3,tab4=st.tabs(["Telemetry","Fault diagnosis","Predictive maintenance","Forecast & uncertainty"])
    with tab1:
        truth=st.checkbox("Show simulated physical truth for evaluation",False,key="health_show_truth")
        for i in range(0,len(CHANNELS),2):
            for col,k in zip(st.columns(2),CHANNELS[i:i+2]):
                with col:
                    fig=chart("Mission day",LABELS[k])
                    pred=df["nominal_"+k]
                    band(fig,df.day,pred-1.96*sim.sigma[k],pred+1.96*sim.sigma[k],
                         "Nominal ±1.96 sensor σ")
                    trace(fig,df.day,pred,"Nominal physics twin","#94a3b8","dash")
                    trace(fig,df.day,df["measured_"+k],"Sensor telemetry","#38bdf8")
                    if truth: trace(fig,df.day,df["actual_"+k],"Simulated truth","#f59e0b")
                    show(fig,"health_telemetry_"+k)
        st.caption("Bands are assumed measurement-noise intervals about the nominal prediction, "
                   "not confidence intervals for the physical model. Heat load is an emulated independent "
                   "calorimetric/heat-flux estimate; no real spacecraft sensor data are used.")
    with tab2:
        a,b,d=st.columns(3)
        a.metric("Heat-load ratio (filtered)",f"{r.heat_ratio_filtered:.3f}")
        b.metric("COP / nominal COP",f"{r.cop_ratio_filtered:.3f}" if np.isfinite(r.cop_ratio_filtered) else "Unavailable")
        d.metric("Pending evidence",str(r.candidate))
        fig=chart("Mission day","Normalized sensor residual [σ]")
        for k,color in zip(CHANNELS,["#38bdf8","#f59e0b","#a78bfa","#34d399","#fb7185","#94a3b8"]):
            trace(fig,df.day,df["z_"+k],k.title(),color)
        fig.add_hline(y=c.threshold,line_dash="dot");fig.add_hline(y=-c.threshold,line_dash="dot")
        show(fig,"health_residuals")
        fig=chart("Mission day","Saturation consistency residual [σ]")
        trace(fig,df.day,df.consistency,"T measured − T inferred from P","#38bdf8")
        fig.add_hline(y=c.threshold,line_dash="dot"); fig.add_hline(y=-c.threshold,line_dash="dot")
        show(fig,"health_consistency")
        st.markdown("**Alert history**")
        if sim.monitor.events: st.dataframe(pd.DataFrame(sim.monitor.events),hide_index=True)
        else: st.write("No persistent alerts.")
        st.latex(r"z_i=\frac{y_i-\hat y_i}{\sigma_i}")
        st.caption("Causal rules use trailing median residuals, independent saturation consistency, "
                   "heat-load estimates and measured cooling-to-power ratio. This is explainable "
                   "model-based diagnostic AI, not a trained neural network.")
        with st.expander("Evaluate detector against injected fault truth"):
            stats=sim.diagnostics()
            a,b,d,e=st.columns(4)
            a.metric("True alerts",stats["tp"]);b.metric("False alerts",stats["fp"])
            d.metric("Missed fault samples",stats["fn"]);e.metric("Normal samples",stats["tn"])
            a,b,d,e=st.columns(4)
            a.metric("Precision",f"{stats['precision']:.1%}" if np.isfinite(stats["precision"]) else "N/A")
            b.metric("Recall",f"{stats['recall']:.1%}" if np.isfinite(stats["recall"]) else "N/A")
            d.metric("Correct fault-type samples",stats["correct_type"])
            e.metric("Detection delay",f"{stats['delay_hours']:.2f} h" if np.isfinite(stats["delay_hours"]) else "N/A")
            st.caption("Metrics count samples rather than independent fault events. "
                       "Detection delay is for the most recent injection with a correctly typed alert.")
            st.dataframe(pd.DataFrame(sim.fault_log,columns=["Injection day","Fault"]),hide_index=True)
    with tab3:
        st.subheader("Condition-based maintenance")
        for key,limit,direction,title in [
            ("heat_ratio_filtered",1.5,"up","Insulation: 150% nominal heat leakage"),
            ("cop_ratio_filtered",.7,"down","Cryocooler: 70% nominal COP")]:
            a,b=st.columns([2,1])
            with a:
                fig=chart("Mission day","Relative performance")
                trace(fig,df.day,df[key],title.split(":")[0],"#38bdf8")
                fig.add_hline(y=limit,line_dash="dash",annotation_text="Illustrative maintenance limit")
                show(fig,"health_trend_"+key)
            with b:
                m=maintenance_trend(df,key,limit,direction)
                st.markdown("**"+title+"**")
                st.write(m["status"])
                st.metric("Estimated time to threshold",f"{m['days']:.2f} days" if np.isfinite(m["days"]) else "Not estimated")
                st.caption(f"Trend: {m['slope']:+.3f} per day" if np.isfinite(m["slope"]) else "Collect more samples.")
        st.caption("A trailing two-day linear trend estimates time to illustrative maintenance thresholds. "
                   "This is not a verified component remaining useful life model; abrupt failures and non-linear degradation "
                   "cannot be reliably predicted by extrapolation.")
    with tab4:
        st.subheader("Conditional physics forecast")
        a,b=st.columns(2)
        horizon=a.slider("Forecast horizon [days]",1,7,3,key="health_horizon")
        samples=b.selectbox("Uncertainty ensemble runs",[20,40,80],index=1,key="health_samples")
        if st.button("Generate telemetry-based forecast",key="health_predict",disabled=sim.done or st.session_state.get("health_running",False)):
            try:
                with st.spinner("Running independent HEOS tank forecasts..."):
                    pred=forecast(sim,horizon,samples)
                st.session_state["health_forecast"]=(id(sim),sim.day,horizon,samples,pred)
            except (ValueError,RuntimeError) as exc:
                st.error(f"Forecast unavailable: {exc}")
        saved=st.session_state.get("health_forecast")
        if saved and saved[:4]==(id(sim),sim.day,horizon,samples):
            f=saved[-1]
            a,b,d=st.columns(3)
            a.metric("Estimated heat multiplier",f"{f['heat_multiplier']:.2f}")
            b.metric("Estimated COP multiplier",f"{f['cop_multiplier']:.2f}")
            d.metric("Ensemble depleted by horizon",f"{100*f['depletion_fraction']:.1f}%")
            for key,label in [("mass_bounds","Liquid mass [kg]"),("pressure_bounds","Pressure [kPa]")]:
                fig=chart("Mission day",label); lo,med,hi=f[key]
                band(fig,f["day"],lo,hi,"5th–95th percentile ensemble")
                trace(fig,f["day"],med,"Median prediction","#38bdf8")
                show(fig,"health_forecast_"+key)
            st.caption("The forecast reconstructs equilibrium from recent observed pressure (or temperature if pressure drift "
                       "is detected) and measured liquid mass, then samples uncertain heat load and COP. "
                       "Future degradation is held constant. Pressure intervals are conditional on surviving two-phase runs; "
                       "computed percentiles are conditional scenario ranges, not calibrated probabilities of failure.")
        elif saved:
            st.info("Telemetry or forecast settings changed. Generate a new forecast.")
        else:
            st.info("Pause live mode, collect telemetry and generate a forward prediction.")
    st.download_button("Download telemetry & residuals CSV",df.to_csv(index=False),
                       "spacecraft_health_telemetry.csv","text/csv",key="health_export")
