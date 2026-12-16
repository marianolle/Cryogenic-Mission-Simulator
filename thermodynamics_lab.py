"""Streamlit laboratory for EOS comparisons and phase-equilibrium analysis."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from CoolProp.CoolProp import PropsSI

from baseline import fluids, P0, Q_in
from thermo_model import (MODELS, constants, saturation, saturation_curves,
                          state, isotherms, track_storage)

COLORS = ["#38bdf8", "#f59e0b", "#a78bfa"]
cached_curves = st.cache_data(show_spinner=False)(saturation_curves)
cached_isotherms = st.cache_data(show_spinner=False)(isotherms)
cached_storage = st.cache_data(show_spinner=False)(track_storage)


def chart(xlabel, ylabel, log_x=False, log_y=False):
    fig = go.Figure()
    fig.update_layout(xaxis_title=xlabel, yaxis_title=ylabel, height=410,
                      margin=dict(l=15, r=15, t=30, b=15),
                      legend=dict(orientation="h", y=1.15),
                      xaxis_type="log" if log_x else "linear",
                      yaxis_type="log" if log_y else "linear")
    return fig


def line(fig, x, y, name, color, dash="solid"):
    fig.add_scatter(x=x, y=y, name=name, mode="lines",
                    line=dict(color=color, dash=dash, width=2))


def marker(fig, x, y, name, color="#f87171", symbol="diamond"):
    fig.add_scatter(x=[x], y=[y], name=name, mode="markers",
                    marker=dict(color=color, size=12, symbol=symbol))


def show(fig, key):
    st.plotly_chart(fig, use_container_width=True, key=key)


def render_eos(fluid, T, c, props, curves):
    st.subheader("Equations of state")
    rows = []
    for model in MODELS:
        p, rl, rv = saturation(T, fluid, model, c)
        rows.append({"Model": model, "P sat [kPa]": p/1000,
                     "Liquid density [kg/m³]": rl, "Vapor density [kg/m³]": rv,
                     "Pressure error vs HEOS [%]": 100*(p/props["P"]-1)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={k: st.column_config.NumberColumn(format="%.3f")
                                for k in rows[0] if k != "Model"})

    left, right = st.columns(2)
    with left:
        st.markdown("**Pressure–temperature saturation curve**")
        fig = chart("Temperature [K]", "Saturation pressure [kPa]", log_y=True)
        for model, color in zip(MODELS, COLORS):
            line(fig, curves["T"], curves[model][:, 0]/1000, model, color)
        marker(fig, c["Tc"], c["Pc"]/1000, "Critical point")
        marker(fig, T, props["P"]/1000, "Selected HEOS state", "#22c55e")
        show(fig, "thermo_pt")
    with right:
        st.markdown("**Pressure–density isotherm**")
        raw_visible = st.checkbox("Show homogeneous cubic branches (including unstable states)",
                                  key="thermo_raw")
        rho, eq, raw = cached_isotherms(T, fluid)
        fig = chart("Density [kg/m³]", "Pressure [kPa]", log_x=True,
                    log_y=not raw_visible)
        for model, color in zip(MODELS, COLORS):
            line(fig, rho, eq[model]/1000, model, color)
            if raw_visible and model in raw:
                line(fig, rho, raw[model]/1000, model+" raw", color, "dot")
        marker(fig, props["rho"], props["P"]/1000, "Selected HEOS state", "#22c55e")
        if raw_visible:
            # Focus the diagram on phase equilibrium instead of cubic poles.
            fig.update_yaxes(range=[-2*c["Pc"]/1000, 2*c["Pc"]/1000])
        show(fig, "thermo_isotherm")
    st.caption("The horizontal segments represent equilibrium coexistence. "
               "Van der Waals uses Maxwell equal area; Peng–Robinson uses CoolProp's PR backend. "
               "Dotted raw cubic curves are mathematical homogeneous states, not equilibrium predictions.")

    with st.expander("Equations and model assumptions"):
        st.latex(r"P_{vdW}=\frac{RT}{v-b}-\frac{a}{v^2}")
        st.latex(r"a=\frac{27R^2T_c^2}{64P_c},\quad b=\frac{RT_c}{8P_c}")
        st.latex(r"P_{PR}=\frac{RT}{v-b}-\frac{a\alpha(T)}{v^2+2bv-b^2}")
        st.latex(r"a=0.45724\frac{R^2T_c^2}{P_c},\quad b=0.07780\frac{RT_c}{P_c}")
        st.latex(r"\alpha=[1+\kappa(1-\sqrt{T/T_c})]^2,\quad"
                 r"\kappa=0.37464+1.54226\omega-0.26992\omega^2")
        st.latex(r"\int_{v_l}^{v_v}(P(v,T)-P_{sat})\,dv=0")
        st.write("Here v is molar volume, R is the molar gas constant, and ω is "
                 "the acentric factor. HEOS evaluates fluid-specific Helmholtz-energy "
                 "models rather than a generic cubic equation. The cubic models use "
                 "the same HEOS critical temperature and pressure as parameters; "
                 "they do not independently predict those two constants.")
        st.caption("This fluid-only comparison does not model solidification or supercritical storage.")
        st.markdown("[CoolProp cubic EOS documentation](https://coolprop.org/coolprop/Cubics.html)")


def render_phase(fluid, T, c, p, curves):
    st.subheader("Liquid–vapor equilibrium")
    a, b, d, e = st.columns(4)
    a.metric("Mixture density", f"{p['rho']:.3f} kg/m³")
    b.metric("Specific enthalpy", f"{p['h']/1000:.2f} kJ/kg")
    d.metric("Specific entropy", f"{p['s']/1000:.3f} kJ/(kg·K)")
    e.metric("Latent heat", f"{p['h_fg']/1000:.2f} kJ/kg")
    left, right = st.columns(2)
    f = "HEOS::" + fluid
    hc = PropsSI("H", "T", c["Tc"], "D", c["rhoc"], f)/1000
    sc = PropsSI("S", "T", c["Tc"], "D", c["rhoc"], f)/1000
    with left:
        st.markdown("**Pressure–density phase envelope (HEOS)**")
        fig = chart("Density [kg/m³]", "Pressure [kPa]", True, True)
        vals = curves["HEOS"]
        for i, name, color in [(1, "Saturated liquid", COLORS[0]),
                               (2, "Saturated vapor", COLORS[1])]:
            line(fig, np.r_[vals[:, i], c["rhoc"]],
                 np.r_[vals[:, 0], c["Pc"]]/1000, name, color)
        line(fig, [p["rho_v"], p["rho_l"]], [p["P"]/1000]*2, "Selected tie line", "#94a3b8", "dot")
        marker(fig, c["rhoc"], c["Pc"]/1000, "Critical point")
        marker(fig, p["rho"], p["P"]/1000, "Selected state", "#22c55e")
        show(fig, "thermo_envelope")
    with right:
        st.markdown("**Enthalpy–entropy diagram (HEOS)**")
        fig = chart("Specific entropy [kJ/(kg·K)]", "Specific enthalpy [kJ/kg]")
        for q in (0, 1):
            line(fig, np.r_[curves[f"S{q}"]/1000, sc],
                 np.r_[curves[f"H{q}"]/1000, hc],
                 ["Saturated liquid", "Saturated vapor"][q], COLORS[q])
        for x in (0.25, 0.5, 0.75):
            line(fig, ((1-x)*curves["S0"]+x*curves["S1"])/1000,
                 ((1-x)*curves["H0"]+x*curves["H1"])/1000,
                 f"x = {x:g}", "#94a3b8", "dot")
        line(fig, np.array([p["s_l"], p["s_v"]])/1000,
             np.array([p["h_l"], p["h_v"]])/1000, "Selected tie line", "#64748b", "dash")
        marker(fig, sc, hc, "Critical point")
        marker(fig, p["s"]/1000, p["h"]/1000, "Selected state", "#22c55e")
        show(fig, "thermo_hs")
    fig = chart("Temperature [K]", "Latent heat [kJ/kg]")
    line(fig, np.r_[curves["T"], c["Tc"]],
         np.r_[(curves["H1"]-curves["H0"])/1000, 0], "hᵥ − hₗ", COLORS[0])
    marker(fig, T, p["h_fg"]/1000, "Selected state", "#22c55e")
    show(fig, "thermo_latent")
    st.caption("Quality x is vapor mass fraction, not vapor volume fraction. "
               "The diagrams use the HEOS enthalpy and entropy reference convention.")
    st.latex(r"h=(1-x)h_l+xh_v,\quad s=(1-x)s_l+xs_v")
    st.latex(r"\rho^{-1}=(1-x)/\rho_l+x/\rho_v,\quad h_{fg}=h_v-h_l")


def render_tracking(fluid):
    st.subheader("Transient storage property tracking")
    st.caption("Runs the existing rigid-tank HEOS solver with baseline geometry, "
               "80% initial liquid volume, 101.325 kPa initial pressure and 250 kPa relief.")
    with st.form("thermo_tracking_form"):
        a, b = st.columns(2)
        days = a.slider("Storage duration [days]", 1, 30, 30)
        cooling = b.slider("Heat leakage removed by cooling [%]", 0, 100, 0)
        run = st.form_submit_button("Run storage simulation")
    if run:
        try:
            with st.spinner("Calculating tank states..."):
                result = cached_storage(fluid, days, cooling/100)
            st.session_state["thermo_history"] = (fluid, days, cooling, result)
        except ValueError as exc:
            st.error(str(exc))
            return
    saved = st.session_state.get("thermo_history")
    if saved is None or saved[0] != fluid:
        st.info("Run a storage simulation to track properties over time.")
        return
    f, days, cooling, r = saved
    st.caption(f"Last run: {f}, {days} days requested, {cooling}% heat removed "
               f"({Q_in*cooling/100:.2f} W cooling).")
    t = r["t_days"]
    idx = st.slider("Inspect simulation time [sample]", 0, len(t)-1,
                    len(t)-1, key=f"thermo_sample_{f}_{days}_{cooling}")
    st.write(f"**Day {t[idx]:.3f}**")
    a, b, c, d = st.columns(4)
    a.metric("Temperature", f"{r['T_history'][idx]:.3f} K")
    b.metric("Pressure", f"{r['P_history'][idx]/1000:.3f} kPa")
    c.metric("Liquid mass", f"{r['m_liquid_history'][idx]:.3f} kg")
    d.metric("Vapor mass", f"{r['m_vapor_history'][idx]:.3f} kg")
    a, b, c, d = st.columns(4)
    a.metric("Bulk density", f"{r['rho'][idx]:.3f} kg/m³")
    b.metric("Vapor quality", f"{100*r['x'][idx]:.3f}%")
    c.metric("Specific enthalpy", f"{r['h'][idx]/1000:.3f} kJ/kg")
    d.metric("Latent heat", f"{r['h_fg'][idx]/1000:.3f} kJ/kg")

    groups = [
        ("Temperature [K]", [("T_history", "Temperature", 1)]),
        ("Pressure [kPa]", [("P_history", "Pressure", 1000)]),
        ("Specific enthalpy [kJ/kg]", [("h_l", "Saturated liquid", 1000),
                                       ("h_v", "Saturated vapor", 1000),
                                       ("h", "Mixture", 1000)]),
        ("Latent heat [kJ/kg]", [("h_fg", "Latent heat", 1000)]),
        ("Mass [kg]", [("m_liquid_history", "Liquid", 1),
                        ("m_vapor_history", "Vapor", 1), ("m_vented", "Vented", 1)]),
        ("Specific entropy [kJ/(kg·K)]", [("s", "Mixture entropy", 1000)])]
    for i in range(0, len(groups), 2):
        for col, (label, series) in zip(st.columns(2), groups[i:i+2]):
            with col:
                fig = chart("Time [days]", label)
                for j, (key, name, scale) in enumerate(series):
                    line(fig, t, r[key]/scale, name, COLORS[j])
                fig.add_vline(x=t[idx], line_dash="dot", line_color="#94a3b8")
                show(fig, "thermo_hist_"+series[0][0])
    st.caption(f"Conservation residuals: mass {r['mass_error']:.2e} kg; "
               f"energy {r['energy_error']:.2e} J; volume {r['volume_error']:.2e} m³.")
    df = pd.DataFrame({"day": t, "temperature_K": r["T_history"],
                       "pressure_kPa": r["P_history"]/1000, "liquid_kg": r["m_liquid_history"],
                       "vapor_kg": r["m_vapor_history"], "vented_kg": r["m_vented"],
                       "quality": r["x"], "bulk_density_kg_m3": r["rho"],
                       "h_kJ_kg": r["h"]/1000, "h_liquid_kJ_kg": r["h_l"]/1000,
                       "h_vapor_kJ_kg": r["h_v"]/1000, "latent_heat_kJ_kg": r["h_fg"]/1000,
                       "s_kJ_kgK": r["s"]/1000, "total_enthalpy_J": r["H"]})
    st.download_button("Download property history (CSV)", df.to_csv(index=False),
                       file_name=f"{fluid}_property_history.csv", mime="text/csv")


def render_thermodynamics_lab():
    st.title("Advanced Thermodynamics Laboratory")
    st.write("Compare equations of state, explore liquid–vapor equilibrium, "
             "and track real-fluid properties during cryogenic storage.")
    fluid = st.selectbox("Working fluid", fluids, key="thermo_fluid")
    c = constants(fluid)
    a, b, d, e = st.columns(4)
    a.metric("Critical temperature", f"{c['Tc']:.3f} K")
    b.metric("Critical pressure", f"{c['Pc']/1000:.2f} kPa")
    d.metric("Critical density (HEOS)", f"{c['rhoc']:.3f} kg/m³")
    e.metric("Triple-point temperature", f"{c['Tt']:.3f} K")
    tmin = float(np.ceil(c["Tt"]*1.001*100)/100)
    tmax = float(np.floor(c["Tc"]*0.995*100)/100)
    normal = round(PropsSI("T", "P", P0, "Q", 0, "HEOS::"+fluid), 2)
    a, b = st.columns(2)
    T = a.slider("Saturation temperature [K]", tmin, tmax, normal, 0.01,
                 key="thermo_T_"+fluid)
    x = b.slider("Vapor quality (mass fraction)", 0.0, 1.0, 0.1, 0.01,
                 key="thermo_quality")
    p = state(T, x, fluid)
    st.metric("HEOS saturation pressure", f"{p['P']/1000:.3f} kPa")
    curves = cached_curves(fluid)
    tab1, tab2, tab3 = st.tabs(["EOS comparison", "Phase diagrams", "Storage tracking"])
    with tab1:
        render_eos(fluid, T, c, p, curves)
    with tab2:
        render_phase(fluid, T, c, p, curves)
    with tab3:
        render_tracking(fluid)
