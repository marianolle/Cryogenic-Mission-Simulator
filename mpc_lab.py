"""Interactive comparison of predictive and conventional power allocation."""
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from mpc_model import MPCConfig, compare


@st.cache_data(show_spinner=False, max_entries=8)
def solve(config):
    return compare(config)


def render_mpc_lab():
    st.title("Model Predictive Control Laboratory")
    st.markdown("Design an autonomous controller that anticipates thermal disturbances and "
                "allocates limited refrigeration power between fuel and oxidizer tanks.")
    with st.form("mpc_configuration"):
        a,b,c=st.columns(3)
        with a:
            system=st.selectbox("Propellant system",["Hydrolox","Methalox"])
            days=st.slider("Mission duration [days]",5,180,30,5)
            power=st.slider("Available electrical power [W]",0,2000,1200,25)
            fixed=st.slider("Fixed strategy: fuel allocation [%]",0,100,90,5)/100
            volume=st.number_input("Combined tank volume [m³]",.2,20.,2.874,.1)
            fill=st.slider("Initial liquid fill [%]",30,82,80)/100
        with b:
            heat=st.slider("Baseline heat leakage multiplier",.25,3.,1.,.25)
            environment=st.selectbox("Thermal environment",["Sinusoidal","Constant","Step disturbance"])
            outage=st.number_input("Power fault begins [day]",0.,365.,10.,1.)
            remaining=st.slider("Power remaining after fault [%]",0,100,75,5)/100
            capped=st.checkbox("Limit total mission electrical energy")
            budget=st.number_input("Energy budget [kWh]",0.,10000.,250.,25.)
            efficiency=st.slider("Cryocooler efficiency [% of Carnot]",5,50,20)/100
        with c:
            period=st.selectbox("Control update interval [hours]",[12,24,48],index=1)
            horizon=st.slider("Prediction horizon [control intervals]",2,4,3)
            forecast=st.selectbox("Thermal forecast",["Known schedule","Persistence"])
            threshold=st.slider("Preferred pressure ceiling [kPa]",110,240,200,5)
            pressure=st.number_input("Pressure penalty weight",0.,1.,.04,.01,format="%.3f")
            energy=st.number_input("Electrical energy penalty weight",0.,1.,.002,.001,format="%.3f")
            slew=st.number_input("Control-change penalty weight",0.,1.,.0002,.0001,format="%.4f")
        st.caption(f"Prediction window: up to {period*horizon/24:g} days. Tank physics updates every 6 hours "
                   "or at scheduled disturbance boundaries. A power fault outside the mission has no effect.")
        submitted=st.form_submit_button("Run controller comparison",type="primary")
    if submitted:
        config=MPCConfig(system=system,days=days,power=power,volume=volume,fill=fill,
            heat_factor=heat,environment=environment,outage_day=outage,outage_fraction=remaining,
            budget=budget if capped else None,fixed_fraction=fixed,efficiency=efficiency,
            control_hours=period,horizon=horizon,forecast=forecast,target_kpa=threshold,
            pressure_weight=pressure,energy_weight=energy,slew_weight=slew)
        try:
            with st.spinner("Simulating controllers and optimizing future actions…"):
                st.session_state["mpc_result"]=(config,solve(config))
        except (ValueError,RuntimeError) as exc:
            st.error(f"Simulation could not run: {exc}")
    if "mpc_result" not in st.session_state:
        st.info("Configure a mission and run the comparison to see predicted and actual tank behavior.")
        return
    cfg,(history,summary,decisions)=st.session_state["mpc_result"]
    pred=summary.iloc[2]; auto=summary.iloc[1]
    st.subheader("Controller performance")
    st.caption(f"Last run: {cfg.system} · {cfg.days:g} days · {cfg.power:g} W · "
               f"{cfg.control_hours:g}-hour updates · {cfg.forecast.lower()} thermal forecast")
    m1,m2,m3,m4=st.columns(4)
    m1.metric("MPC usable retention",f"{pred.retention_pct:.2f}%",f"{pred.retention_pct-auto.retention_pct:+.2f} percentage points vs auto")
    m2.metric("MPC electricity",f"{pred.energy_kWh:.2f} kWh",f"{pred.energy_kWh-auto.energy_kWh:+.2f} kWh vs auto",delta_color="inverse")
    m3.metric("MPC vented mass",f"{pred.vented_kg:.2f} kg")
    m4.metric("Prediction sequences evaluated",f"{int(decisions.candidates.sum()):,}")
    cols={"strategy":"Controller","retention_pct":"Usable retention [%]","usable_kg":"Usable propellant [kg]",
          "energy_kWh":"Electricity [kWh]","vented_kg":"Vented [kg]","peak_pressure_kPa":"Peak pressure [kPa]",
          "peak_power_W":"Peak power [W]","completed":"Completed","stop_day":"Stop day"}
    st.dataframe(summary[list(cols)].rename(columns=cols),hide_index=True,width="stretch")
    st.caption("Completion means the mission reached its planned duration without either tank depleting; it does not imply a particular retention target.")
    tab1,tab2,tab3,tab4=st.tabs(["Mission comparison","Tank telemetry","MPC decisions","Verification"])
    with tab1:
        for y,label in [("retention_pct","Usable propellant retained [%]"),("energy_kWh","Cumulative electricity [kWh]"),
                        ("vented_kg","Cumulative mass vented [kg]")]:
            st.plotly_chart(px.line(history,x="day",y=y,color="strategy",labels={"day":"Mission day",y:label,"strategy":"Controller"}),width="stretch")
    with tab2:
        selection=st.selectbox("Controller telemetry",summary.strategy.tolist(),index=2)
        h=history[history.strategy==selection]
        for a,b,label in [("fuel_pressure_kPa","oxidizer_pressure_kPa","Tank pressure [kPa]"),
                ("fuel_temperature_K","oxidizer_temperature_K","Tank temperature [K]"),
                ("fuel_liquid_kg","oxidizer_liquid_kg","Liquid mass [kg]"),
                ("fuel_vapor_kg","oxidizer_vapor_kg","Vapor mass [kg]"),
                ("fuel_heat_W","oxidizer_heat_W","Incoming heat [W]"),
                ("fuel_cooling_W","oxidizer_cooling_W","Refrigeration [W]"),
                ("fuel_electrical_W","oxidizer_electrical_W","Electrical consumption [W]")]:
            fig=go.Figure([go.Scatter(x=h.day,y=h[a],name="Fuel"),go.Scatter(x=h.day,y=h[b],name="Oxidizer")])
            fig.update_layout(xaxis_title="Mission day",yaxis_title=label)
            if a=="fuel_pressure_kPa":
                fig.add_hline(y=cfg.target_kpa,line_dash="dot",annotation_text="Preferred ceiling")
                fig.add_hline(y=250,line_dash="dash",annotation_text="Relief pressure")
            st.plotly_chart(fig,width="stretch")
        st.plotly_chart(px.line(h,x="day",y=["total_electrical_W","available_W"],
                         labels={"value":"Power [W]","day":"Mission day","variable":"Series"}),width="stretch")
    with tab3:
        st.markdown("Every update evaluates discrete allocation sequences across the future horizon. "
                    "Only the first move is used; the next optimization starts with updated tank conditions.")
        fig=px.line(history,x="day",y="fuel_allocation_pct",color="strategy",
                    labels={"day":"Mission day","fuel_allocation_pct":"Fuel allocation [%]"},line_shape="hv")
        st.plotly_chart(fig,width="stretch")
        st.plotly_chart(px.line(decisions,x="day",y="predicted_retention_pct",markers=True,
                         labels={"day":"Forecast issued on mission day","predicted_retention_pct":"Predicted horizon-end retention [%]"}),width="stretch")
        st.dataframe(decisions,hide_index=True,width="stretch")
        st.caption("Each plan shows the selected sequence of fuel allocations. Oxidizer receives the remainder; unused allocated power is not automatically reassigned. Forecast endpoints move with time.")
    with tab4:
        st.dataframe(summary[["strategy","mass_error_kg","energy_error_J","volume_error_m3","second_law"]],hide_index=True,width="stretch")
        power_ok=bool((history.total_electrical_W<=history.available_W+1e-7).all())
        budget_ok=cfg.budget is None or bool((summary.energy_kWh<=cfg.budget+1e-7).all())
        pressure_ok=bool((summary.peak_pressure_kPa<=250+1e-6).all())
        if power_ok and budget_ok and pressure_ok:
            st.success("Shared power, energy-budget and relief-pressure checks passed.")
        else:
            st.error("A constraint check failed. Review the numerical results.")
        st.caption("Conservation checks apply to the original HEOS plant. The faster predictor interpolates a saturated-property table.")
    with st.expander("Mathematical model and limitations"):
        st.latex(r"J=1-\frac{m_{usable,N}}{m_{usable,0}}+w_p\overline{\phi_p}+w_E\frac{E}{E_{max}}+w_u\overline{(\Delta u)^2}+10I_{depletion}")
        st.latex(r"\phi_p=\left[\frac{\max(0,P_{peak}-P_{target})}{P_{relief}-P_{target}}\right]^2")
        st.write("Grid search evaluates all combinations of candidate allocation fractions at each horizon interval; "
                 "the grid includes 0, 25, 50, 75, 90 and 100%, the current demand split and previous action. "
                 "The pressure term uses the maximum of the two current pressures at each integration step. "
                 "The pressure ceiling is a soft objective; the separate physical relief valve limits pressure to 250 kPa. "
                 "Known schedule uses scheduled heat and power changes; persistence holds the current heat multiplier "
                 "over the forecast but retains known power outages. The plant uses the original equilibrium tank equations "
                 "and fractional-Carnot cooling. This educational finite-grid controller assumes exact state feedback, "
                 "does not actively subcool the tank, and is not guaranteed to outperform other controllers or reach a continuous optimum.")
    st.download_button("Download actual mission trajectories (CSV)",history.to_csv(index=False),"mpc_trajectories.csv","text/csv")
    st.download_button("Download predicted control plans (CSV)",decisions.to_csv(index=False),"mpc_decisions.csv","text/csv")
