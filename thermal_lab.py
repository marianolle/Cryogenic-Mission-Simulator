"""Interactive advanced thermal management laboratory."""
from dataclasses import replace
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from thermal_model import (ThermalDesign, MATERIALS, SUPPORT_K, heat_paths,
                           steady_wall, simulate_network, layer_sweep)
from mission_engine import CryogenicTank
from baseline import V_tank, fill, P0, q_MLI, f_other

PATHS = {"radiation": "MLI radiation", "spacer": "Spacer conduction",
         "supports": "Structural supports", "penetrations": "Penetrations"}
COLORS = ["#f59e0b", "#38bdf8", "#a78bfa", "#34d399"]


def _plot(xlabel, ylabel):
    fig = go.Figure()
    fig.update_layout(xaxis_title=xlabel, yaxis_title=ylabel, height=380,
                      margin=dict(l=10, r=10, t=20, b=10),
                      legend=dict(orientation="h", y=1.12))
    return fig


def _line(fig, x, y, label, color, dash="solid"):
    fig.add_scatter(x=x, y=y, name=label, mode="lines",
                    line=dict(color=color, dash=dash, width=2))


def _show(fig, key):
    st.plotly_chart(fig, use_container_width=True, key=key)


@st.cache_data(show_spinner=False)
def run_models(design, settings, compare):
    advanced = simulate_network(design, **settings)
    original = simulate_network(design, **settings, model="baseline") if compare else None
    return advanced, original


def render_thermal_lab():
    st.title("Advanced Thermal Management Laboratory")
    st.write("Design a high-vacuum insulated tank and investigate how distinct "
             "heat-transfer pathways, wall thermal inertia and available electrical power "
             "affect cryogenic propellant storage.")
    # Shared inputs are outside tabs so the design sweep and transient run use
    # the same physical tank, with explicit settings shown in the results.
    with st.container(border=True):
        a, b, c = st.columns(3)
        fluid = a.selectbox("Working fluid", ["Oxygen", "Hydrogen", "Methane"], key="thermal_fluid")
        volume = b.number_input("Tank inner volume [m³]", 0.2, 10., float(V_tank), 0.1,
                                format="%.3f")
        hot = c.slider("Mean external boundary temperature [K]", 180., 350., 294.4, 0.1)
        st.subheader("Multilayer insulation")
        a, b, c = st.columns(3)
        layers = a.slider("Reflective shield layers", 0, 80, 30)
        emissivity = b.slider("Surface emissivity (equal gray surfaces)", 0.01, 0.30, 0.05, 0.01)
        thickness = c.slider("Blanket thickness [mm]", 5., 80., 25., 1.)
        a, b = st.columns(2)
        spacer = a.number_input("Spacer conduction-only k [mW/(m·K)]", 0., 3., 0.12, 0.01)
        areal_mass = b.number_input("Shield + spacer mass per layer [g/m²]", 1., 100., 25., 1.)
        st.caption("Independent thickness and conduction-only k are user assumptions; real blanket "
                   "conductance also depends on layer density, compression, seams and vacuum quality.")
        with st.expander("Tank wall, thermal bridges and contacts"):
            a, b, c = st.columns(3)
            material = a.selectbox("Wall material", list(MATERIALS))
            wall_mm = b.slider("Wall thickness [mm]", 1., 12., 3., 0.5)
            h = c.slider("Internal heat transfer coefficient [W/(m²·K)]", 5., 200., 25., 5.)
            st.markdown("**Structural supports** (parallel identical paths)")
            a, b, c, d = st.columns(4)
            support_type = a.selectbox("Support material", list(SUPPORT_K))
            supports = b.slider("Number of supports", 0, 12, 4)
            support_area = c.slider("Area per support [mm²]", 10., 500., 100., 10.)
            support_length = d.slider("Support length [mm]", 50., 500., 150., 10.)
            contact = st.slider("Combined contact resistance per support [K/W]", 0., 200., 20., 5.)
            st.markdown("**Conductive penetrations** (pipes, cables and other equivalent paths)")
            a, b, c, d = st.columns(4)
            penetrations = a.slider("Number of penetrations", 0, 12, 2)
            pen_k = b.slider("Equivalent conductivity [W/(m·K)]", 0.1, 50., 10., 0.1)
            pen_area = c.slider("Area per penetration [mm²]", 1., 100., 20., 1.)
            pen_length = d.slider("Penetration length [mm]", 50., 500., 250., 10.)
            pen_contact = st.slider("Combined contact resistance per penetration [K/W]", 0., 200., 10., 5.)
        a, b = st.columns(2)
        efficiency = a.slider("Cryocooler Carnot efficiency [%]", 5., 50., 20., 1.)/100
        rejection = b.slider("Cryocooler heat rejection temperature [K]", 200., 380., 311., 1.)

    design = ThermalDesign(volume=volume, layers=layers, emissivity=emissivity,
        mli_thickness=thickness/1000, spacer_k=spacer/1000, layer_areal_mass=areal_mass/1000,
        wall_material=material, wall_thickness=wall_mm/1000, fluid_h=h, supports=supports,
        support_k=SUPPORT_K[support_type], support_area=support_area*1e-6,
        support_length=support_length/1000, contact_r=contact, penetrations=penetrations,
        penetration_k=pen_k, penetration_area=pen_area*1e-6,
        penetration_length=pen_length/1000, penetration_contact_r=pen_contact)

    tank = CryogenicTank(fluid, volume, fill, rejection_temperature=rejection, efficiency=efficiency)
    tw = steady_wall(design, hot, tank.T)
    paths = heat_paths(design, hot, tw)
    q = sum(paths.values())
    st.subheader("Initial steady-state design estimates")
    a, b, c, d = st.columns(4)
    a.metric("Advanced heat leakage", f"{q:.2f} W", f"{q-tank.Q_baseline:+.2f} W vs baseline", delta_color="inverse")
    b.metric("Required ZBO electrical power", f"{tank.required_power(q):.1f} W")
    c.metric("Insulation mass", f"{design.mli_mass:.2f} kg")
    d.metric("Tank wall mass", f"{design.wall_mass:.1f} kg")
    tab1, tab2, tab3 = st.tabs(["Thermal network", "Transient simulation", "Insulation & power trade-offs"])
    with tab1:
        st.subheader("Heat transfer pathways")
        a, b = st.columns([1, 1])
        with a:
            fig = go.Figure(go.Bar(x=list(PATHS.values()), y=list(paths.values()),
                                   marker_color=COLORS,
                                   text=[f"{v:.3f} W" for v in paths.values()], textposition="auto"))
            fig.update_layout(yaxis_title="Heat entering wall [W]", height=360,
                              margin=dict(l=10,r=10,t=20,b=10))
            _show(fig, "thermal_paths")
        with b:
            st.dataframe(pd.DataFrame({"Path":list(PATHS.values()), "Heat [W]":list(paths.values()),
                "Fraction [%]":[100*v/q for v in paths.values()]}), hide_index=True,
                use_container_width=True)
            st.write(f"External boundary: **{hot:.2f} K** → outer wall: **{tw:.3f} K** "
                     f"→ saturated propellant: **{tank.T:.3f} K**.")
            st.write(f"Wall thermal capacity: {design.wall_capacity/1000:.2f} kJ/K. "
                     f"Wall-to-fluid resistance: {design.wall_resistance:.5f} K/W.")
            st.caption("The outer wall receives all four heat paths in parallel. "
                       "Spherical wall conduction and internal convection act in series.")
        with st.expander("Thermal network equations and assumptions", expanded=True):
            st.latex(r"\dot Q_{rad}=\frac{\sigma A(T_e^4-T_w^4)}{(N+1)(2/\varepsilon-1)}")
            st.latex(r"\dot Q_{spacer}=\frac{k_{cond}A}{d}(T_e-T_w)")
            st.latex(r"\dot Q_{bridge}=\frac{n(T_e-T_w)}{L/(kA_b)+R_{contact}}")
            st.latex(r"R_{wall-fluid}=\frac{1/r_i-1/r_o}{4\pi k_w}+\frac{1}{h_i4\pi r_i^2}")
            st.latex(r"C_w\frac{dT_w}{dt}=\dot Q_{ext}-\dot Q_{wall-fluid},\quad"
                     r"\dot Q_{wall-fluid}=\frac{T_w-T_f}{R_{wall-fluid}}")
            st.latex(r"\frac{dU_f}{dt}=\dot Q_{wall-fluid}-\dot Q_{cool}-\dot m_{vent}h_v")
            st.caption("Thin, equal-area gray radiation shields; high vacuum; averaged material properties; "
                       "one lumped wall node; equilibrium fluid. No residual gas conduction, solar view-factor "
                       "calculation, blanket compression model or structural sizing. Defaults are illustrative, not fitted.")
            st.markdown("[NASA: Thermal Performance of Cryogenic Multilayer Insulation at Various Layer Spacings]"
                        "(https://ntrs.nasa.gov/citations/20100034929)")
    with tab2:
        st.subheader("Coupled wall and fluid time simulation")
        with st.form("thermal_run"):
            a, b, c = st.columns(3)
            days = a.slider("Storage duration [days]", 1., 30., 7., 1.)
            amplitude = b.slider("External temperature oscillation amplitude [K]", 0., 40., 20., 1.)
            period = c.slider("Thermal cycle period [minutes]", 60., 1440., 90., 30.)
            a, b, c = st.columns(3)
            power = a.slider("Available cryocooler electrical power [W]", 0., 2000., 0., 25.)
            dt_minutes = b.selectbox("Numerical time step [minutes]", [5, 10, 15, 30], index=2)
            init = c.selectbox("Initial wall temperature", ["Cold (equal to fluid)", "Steady at mean boundary"])
            compare = st.checkbox("Compare with original constant heat leakage", True)
            submit = st.form_submit_button("Run thermal simulation")
        settings = dict(fluid=fluid, days=days, power=power, mean=hot, amplitude=amplitude,
                        period_minutes=period, dt=dt_minutes*60., efficiency=efficiency,
                        rejection=rejection, initial_wall="cold" if init.startswith("Cold") else "steady")
        if submit:
            try:
                with st.spinner("Solving wall and propellant energy balances..."):
                    results = run_models(design, settings, compare)
                st.session_state["thermal_last_run"] = (design, settings, compare, results)
            except (ValueError, RuntimeError) as exc:
                st.error(f"Simulation could not complete: {exc}")
        saved = st.session_state.get("thermal_last_run")
        if saved is None:
            st.info("Run a simulation to see pressure, retained propellant and cooling requirements over time.")
        elif saved[:3] != (design, settings, compare):
            st.info("Design or run settings changed. Run again to display results for the current configuration.")
        else:
            render_results(*saved[3])
    with tab3:
        st.subheader("Insulation design and refrigeration trade-offs")
        st.write("Sweep shield count at fixed blanket thickness and conduction-only conductivity. "
                 "This isolates the modeled radiation effect; it does not predict compression effects.")
        frame = pd.DataFrame(layer_sweep(design, fluid, hot, np.arange(0,81,2), efficiency, rejection))
        a, b = st.columns(2)
        with a:
            fig = _plot("Reflective shield layers", "Steady heat leakage [W]")
            _line(fig, frame.layers, frame.heat_W, "Total leakage", COLORS[0])
            fig.add_hline(y=tank.Q_baseline, line_dash="dash", annotation_text="Original baseline")
            _show(fig, "thermal_sweep_heat")
        with b:
            fig = _plot("MLI mass [kg]", "Electrical power for ZBO [W]")
            _line(fig, frame.insulation_kg, frame.power_W, "Steady ZBO power", COLORS[1])
            _show(fig, "thermal_sweep_power")
        budget = st.number_input("Target maximum electrical power [W]", 0., 10000.,
                                 float(round(tank.required_power(q),1)), 5.)
        feasible = frame[frame.power_W <= budget]
        if len(feasible):
            best = feasible.iloc[0]
            st.success(f"Minimum-mass sampled design at the mean boundary: {int(best.layers)} layers, "
                       f"{best.insulation_kg:.2f} kg insulation and {best.power_W:.1f} W required power.")
        else:
            st.warning("No sampled design meets this mean-boundary power target. "
                       "Reduce conductive heat paths or raise the power budget.")
        st.caption("This is a screening calculation, not a guarantee of transient zero boil-off. "
                   "The layer sweep uses increments of two; run the transient simulation to verify performance.")
        st.download_button("Download layer sweep CSV", frame.to_csv(index=False),
                           "thermal_layer_sweep.csv", "text/csv")
        st.subheader("Compare insulation mass with liquid saved")
        alternate = st.slider("Alternative shield count", 0, 80, 50, key="thermal_alternate")
        alt_design = replace(design, layers=alternate)
        st.caption("Uses the transient simulation settings from the second tab, with only the layer count changed.")
        if st.button("Compare transient insulation designs"):
            try:
                with st.spinner("Comparing the two thermal networks..."):
                    r1, _ = run_models(design, settings, False)
                    r2, _ = run_models(alt_design, settings, False)
                    st.session_state["thermal_layer_compare"] = (design, alt_design, settings, r1, r2)
            except (ValueError, RuntimeError) as exc:
                st.error(str(exc))
        saved_compare = st.session_state.get("thermal_layer_compare")
        if saved_compare and saved_compare[:3] == (design, alt_design, settings):
            _, _, _, r1, r2 = saved_compare
            # Compare at a common time even if one design loses all liquid early.
            day = min(r1["stop_day"], r2["stop_day"])
            m1 = np.interp(day, r1["history"]["day"], r1["history"]["liquid_kg"])
            m2 = np.interp(day, r2["history"]["day"], r2["history"]["liquid_kg"])
            dm = alt_design.mli_mass-design.mli_mass
            saved_liquid = m2-m1
            a,b,c = st.columns(3)
            a.metric("Added insulation mass", f"{dm:+.3f} kg")
            b.metric("Additional liquid retained", f"{saved_liquid:+.3f} kg")
            c.metric("Liquid retained minus added MLI mass", f"{saved_liquid-dm:+.3f} kg")
            st.caption(f"Comparison at common day {day:.3f}: {design.layers} vs {alternate} layers. "
                       "This is a simple mass trade-off, not a spacecraft mass optimization: "
                       "tank wall, refrigeration hardware, structural loads and electrical energy storage are unchanged.")



def render_results(advanced, baseline):
    h = advanced["history"]
    a,b,c,d = st.columns(4)
    a.metric("Liquid retained", f"{h['liquid_retained_pct'][-1]:.2f}%")
    b.metric("Vented mass", f"{h['vented_kg'][-1]:.3f} kg")
    c.metric("Electrical energy", f"{h['energy_kWh'][-1]:.2f} kWh")
    d.metric("Simulated duration", f"{advanced['stop_day']:.3f} days")
    if advanced["depleted"]:
        st.warning("Liquid depleted: the simulation ended early.")
    if baseline:
        bh = baseline["history"]
        st.dataframe(pd.DataFrame([
            {"Model":"Advanced network","Simulated days":advanced["stop_day"],
             "Liquid retained [%]":h["liquid_retained_pct"][-1], "Vented [kg]":h["vented_kg"][-1],
             "Energy [kWh]":h["energy_kWh"][-1]},
            {"Model":"Original constant heat leak","Simulated days":baseline["stop_day"],
             "Liquid retained [%]":bh["liquid_retained_pct"][-1], "Vented [kg]":bh["vented_kg"][-1],
             "Energy [kWh]":bh["energy_kWh"][-1]}]), hide_index=True, use_container_width=True)
        st.caption("The two models use the same fluid, inner volume, initial fill, pressure limits and power. "
                   "The original heat leak is constant and does not respond to environment or wall settings. "
                   "If a tank depletes early, the endpoints represent different durations.")
    a,b=st.columns(2)
    with a:
        fig=_plot("Time [days]","Heat rate [W]")
        for key,label in [("external_W","Environment to wall"),("fluid_W","Wall to fluid"),("cooling_W","Cooling")]:
            _line(fig,h["day"],h[key],label,COLORS[["external_W","fluid_W","cooling_W"].index(key)])
        if baseline:
            _line(fig,bh["day"],bh["fluid_W"],"Baseline heat leakage","#94a3b8","dash")
        _show(fig,"thermal_transient_heat")
    with b:
        fig=_plot("Time [days]","Temperature [K]")
        _line(fig,h["day"],h["wall_K"],"Wall",COLORS[0])
        _line(fig,h["day"],h["fluid_K"],"Propellant",COLORS[1])
        _show(fig,"thermal_transient_temp")
    for a,b in [(("pressure_kPa","Pressure [kPa]"),("liquid_kg","Liquid mass [kg]")),
                (("electrical_W","Electrical power [W]"),("energy_kWh","Electrical energy [kWh]"))]:
        for col,(key,label) in zip(st.columns(2),(a,b)):
            with col:
                fig=_plot("Time [days]",label)
                _line(fig,h["day"],h[key],"Advanced",COLORS[1])
                if baseline:
                    _line(fig,bh["day"],bh[key],"Baseline","#94a3b8","dash")
                _show(fig,"thermal_transient_"+key)
    st.markdown("**Numerical conservation checks**")
    st.write(f"Mass: {advanced['mass_error']:.2e} kg · Volume: {advanced['volume_error']:.2e} m³ · "
             f"Fluid energy: {advanced['fluid_energy_error']:.2e} J · "
             f"Wall + fluid energy: {advanced['combined_energy_error']:.2e} J · "
             f"Maximum wall-step energy residual: {advanced['wall_step_error']:.2e} J")
    st.caption("Thermal wall is implicit; fluid state and COP are evaluated with a split time step. "
               "Reduce the time step to check convergence. Heat rates are interval averages except at the initial sample.")
    st.download_button("Download advanced transient CSV", pd.DataFrame(h).to_csv(index=False),
                       "advanced_thermal_history.csv","text/csv")
