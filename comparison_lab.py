#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Side-by-side comparison of two tank configurations.

Author: Maria Nolle
"""
import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import math
from CoolProp.CoolProp import PropsSI
from scipy.integrate import cumulative_trapezoid
from tank_model import simulate_tank
from single_tank_lab import draw_tank
from baseline import (P0, D_tank, fill, q_MLI, f_other, P_relief, P_max, T_H, eta_COP, mission_days)
# CONFIGURATION INPUTS

def configuration_inputs(label, key, default_cooling):
    st.subheader(label)
    fluid = st.selectbox("Cryogenic fluid", ["Oxygen", "Hydrogen", "Methane"], index=1, key=f"{key}_fluid")
    diameter = st.number_input(
        "Tank diameter (m)",
        min_value=0.5,
        max_value=5.0,
        value=float(D_tank),
        step=0.1,
        key=f"{key}_diameter"
    )
    fill_percent = st.slider(
        "Initial liquid fill (%)",
        min_value=25,
        max_value=90,
        value=int(fill * 100),
        key=f"{key}_fill"
    )
    initial_pressure = st.number_input(
        "Initial pressure (kPa absolute)",
        min_value=80.0,
        max_value=200.0,
        value=float(P0 / 1000),
        step=5.0,
        format="%.3f",
        key=f"{key}_initial_pressure"
    )
    relief_pressure = st.slider(
        "Relief pressure (kPa absolute)",
        min_value=150,
        max_value=325,
        value=int(P_relief / 1000),
        step=5,
        key=f"{key}_relief"
    )
    heat_flux = st.number_input(
        "MLI heat flux (W/m²)",
        min_value=0.0,
        max_value=10.0,
        value=float(q_MLI),
        step=0.1,
        format="%.3f",
        key=f"{key}_heat_flux"
    )
    cooling_percent = st.slider(
        "Cooling capacity (% of heat leakage)",
        min_value=0,
        max_value=100,
        value=default_cooling,
        step=5,
        key=f"{key}_cooling"
    )
    efficiency_percent = st.slider(
        "Carnot COP efficiency (%)",
        min_value=5.0,
        max_value=40.0,
        value=float(eta_COP * 100),
        step=0.5,
        key=f"{key}_efficiency"
    )
    rejection_temperature = st.number_input(
        "Heat rejection temperature (K)",
        min_value=200.0,
        max_value=400.0,
        value=float(T_H),
        step=5.0,
        key=f"{key}_rejection"
    )
    radius = diameter / 2
    volume = 4 / 3 * math.pi * radius**3
    area = 4 * math.pi * radius**2
    Q_in = heat_flux * area / (1 - f_other)
    Q_cool = Q_in * cooling_percent / 100

    return {
        "label": label,
        "fluid": fluid,
        "diameter": diameter,
        "volume": volume,
        "area": area,
        "fill": fill_percent / 100,
        "P0": initial_pressure * 1000,
        "P_relief": relief_pressure * 1000,
        "Q_in": Q_in,
        "Q_cool": Q_cool,
        "cooling_percent": cooling_percent,
        "efficiency": efficiency_percent / 100,
        "T_H": rejection_temperature
    }

# RUN INDIVIDUAL CONFIGURATION

def run_configuration(config, duration):
    if config["P_relief"] <= config["P0"]:
        raise ValueError("Relief pressure must exceed initial pressure.")
    result = simulate_tank(
        fluid=config["fluid"],
        P0=config["P0"],
        V_tank=config["volume"],
        fill=config["fill"],
        Q_in=config["Q_in"],
        P_set=config["P_relief"],
        mission_days=duration,
        Q_cool=config["Q_cool"]
    )
    T = result["T_history"]
    if np.any(T >= config["T_H"]):
        raise ValueError("Heat rejection temperature must " "exceed tank temperature.")
    # Refrigeration performance
    COP_carnot = T / (config["T_H"] - T)
    COP_actual = config["efficiency"] * COP_carnot
    W_elec = config["Q_cool"] / COP_actual
    Q_reject = config["Q_cool"] + W_elec
    E_elec = cumulative_trapezoid(W_elec, result["t_seconds"], initial=0) / 3.6e6
    S_gen = (Q_reject / config["T_H"] - config["Q_cool"] / T)
    # Liquid volume fraction
    rho_l = np.array([PropsSI("D", "P", p, "Q", 0, config["fluid"]) for p in result["P_history"]])
    liquid_fraction = (result["m_liquid_history"] / rho_l / config["volume"])
    return {
        "config": config,
        "result": result,
        "duration": duration,
        "W_elec": W_elec,
        "E_elec": E_elec,
        "COP_actual": COP_actual,
        "S_gen": S_gen,
        "liquid_fraction": liquid_fraction
    }

# COMPARISON PLOT

def comparison_plot(A, B, values_A, values_B, title, ylabel, current_day=None):
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=A["result"]["t_days"],
        y=values_A,
        name="Configuration A",
        mode="lines",
        line=dict(
            color="#3498db",
            width=3
        )
    ))
    fig.add_trace(go.Scatter(
        x=B["result"]["t_days"],
        y=values_B,
        name="Configuration B",
        mode="lines",
        line=dict(
            color="#e67e22",
            width=3,
            dash="dash"
        )
    ))
    if current_day is not None:

        fig.add_vline(x=current_day, line_dash="dot", line_color="gray")
    fig.update_layout(
        title=title,
        xaxis_title="Mission time (days)",
        yaxis_title=ylabel,
        height=350,
        hovermode="x unified",
        margin=dict(l=20, r=20, t=50, b=20),
        legend=dict(
            orientation="h",
            y=-0.25
        )
    )

    return fig

# PERFORMANCE SUMMARY

def performance_summary(data):
    r = data["result"]
    completed = not r["depleted"]
    safe_pressure = (not r["pressure_violation"] and np.max(r["P_history"]) <= P_max)
    return {
        "Fluid": data["config"]["fluid"],
        "Tank volume (m³)": data["config"]["volume"],
        "Initial liquid mass (kg)": r["m_l0"],
        "Heat leakage (W)": data["config"]["Q_in"],
        "Cooling capacity (W)": data["config"]["Q_cool"],
        "Simulated duration (days)": r["t_days"][-1],
        "Final liquid mass (kg)": r["m_liquid_history"][-1],
        "Liquid retained (%)": r["percent_remaining"][-1],
        "Mass vented (kg)": r["m_vented"][-1],
        "Final temperature (K)": r["T_history"][-1],
        "Final pressure (kPa)": r["P_history"][-1] / 1000,
        "Peak pressure (kPa)": np.max(r["P_history"]) / 1000,
        "Peak electrical power (W)": np.max(data["W_elec"]),
        "Electrical energy (kWh)": data["E_elec"][-1],
        "Mass residual (kg)": r["mass_error"],
        "Energy residual (J)": r["energy_error"],
        "Volume residual (m³)": r["volume_error"],
        "Pressure constraints satisfied": safe_pressure,
        "Second law satisfied": bool(
            np.all(data["S_gen"] >= -1e-9)
        ),
        "Mission completed": completed
    }

# MAIN COMPARISON PAGE

def render_comparison_lab():
    st.title("Simulation Comparison")
    st.write(
        "Compare two independent cryogenic storage "
        "configurations and investigate the trade-offs "
        "between propellant preservation, tank pressure, "
        "refrigeration power, and electrical energy."
    )

    # INPUT CONFIGURATION

    with st.form("comparison_configuration"):
        duration = st.slider(
            "Common mission duration (days)",
            min_value=1,
            max_value=90,
            value=int(mission_days),
            key="comparison_duration"
        )
        col_A, col_B = st.columns(2)
        with col_A:

            config_A = configuration_inputs("Configuration A", "compare_A", default_cooling=0)
        with col_B:

            config_B = configuration_inputs("Configuration B", "compare_B", default_cooling=100)
        submitted = st.form_submit_button("Run Comparison", type="primary", use_container_width=True)
    # RUN BOTH SIMULATIONS

    if submitted:

        st.session_state.pop("comparison_results", None)
        try:

            with st.spinner("Simulating both configurations..."):
                A = run_configuration(config_A, duration)
                B = run_configuration(config_B, duration)
            st.session_state["comparison_results"] = {"A": A, "B": B}
            st.session_state.pop("comparison_time", None)
        except Exception as error:

            st.error(f"Comparison could not run: {error}")
    if "comparison_results" not in st.session_state:

        st.info("Configure both tanks and select " "'Run Comparison'.")
        return
    A = st.session_state["comparison_results"]["A"]
    B = st.session_state["comparison_results"]["B"]
    rA = A["result"]
    rB = B["result"]
    duration = A["duration"]
    # FINAL PERFORMANCE
    st.divider()
    st.header("Mission Performance Comparison")
    col_A, col_B = st.columns(2)
    for col, data in [(col_A, A), (col_B, B)]:
        with col:

            r = data["result"]
            config = data["config"]
            st.subheader(config["label"])
            st.caption(f"{config['fluid']} | " f"{config['cooling_percent']}% cooling")
            st.metric("Liquid retained", f"{r['percent_remaining'][-1]:.2f}%")
            st.metric("Remaining liquid", f"{r['m_liquid_history'][-1]:.2f} kg")
            st.metric("Mass vented", f"{r['m_vented'][-1]:.2f} kg")
            st.metric("Electrical energy", f"{data['E_elec'][-1]:.2f} kWh")
            if r["depleted"]:
                st.error("Liquid depleted on day " f"{r['t_days'][-1]:.2f}.")
            elif (r["pressure_violation"] or np.max(r["P_history"]) > P_max):
                st.error("Pressure constraint violated.")
            elif r["m_vented"][-1] > 1e-6:
                st.warning("Mission completed with venting.")
            else:

                st.success("Mission completed without venting.")
    # SYNCHRONIZED TANK VISUALIZATION
    st.divider()
    st.subheader("Synchronized Tank Visualization")
    current_day = st.slider(
        "Mission time (days)",
        min_value=0.0,
        max_value=float(duration),
        value=0.0,
        step=0.1,
        key="comparison_time"
    )
    col_A, col_B = st.columns(2)
    for col, data in [(col_A, A), (col_B, B)]:
        with col:

            r = data["result"]
            config = data["config"]
            t = r["t_days"]
            # Do not extrapolate after depletion
            display_day = min(current_day, t[-1])
            def interpolate(values):
                return float(np.interp(display_day, t, values))
            liquid_fraction = interpolate(data["liquid_fraction"])
            pressure = interpolate(r["P_history"])
            temperature = interpolate(r["T_history"])
            liquid_mass = interpolate(r["m_liquid_history"])
            energy = interpolate(data["E_elec"])
            st.subheader(config["label"])
            fig = draw_tank(liquid_fraction, config["fluid"], pressure, temperature, liquid_mass)
            st.plotly_chart(fig, use_container_width=True, key=f"tank_{config['label']}")
            st.metric("Current pressure", f"{pressure / 1000:.2f} kPa")
            st.metric("Current temperature", f"{temperature:.3f} K")
            st.metric("Cumulative electrical energy", f"{energy:.2f} kWh")
            if current_day > t[-1] + 1e-8:
                st.warning(
                    "Simulation terminated at liquid "
                    f"depletion on day {t[-1]:.2f}. "
                    "Showing the last valid state."
                )

    # COMPARISON GRAPHS
    st.divider()
    st.header("Transient Response Comparison")
    plots = [
        (
            rA["P_history"] / 1000,
            rB["P_history"] / 1000,
            "Tank Pressure",
            "Pressure (kPa)"
        ),
        (
            rA["T_history"],
            rB["T_history"],
            "Tank Temperature",
            "Temperature (K)"
        ),
        (
            rA["m_liquid_history"],
            rB["m_liquid_history"],
            "Remaining Liquid Mass",
            "Mass (kg)"
        ),
        (
            rA["percent_remaining"],
            rB["percent_remaining"],
            "Liquid Propellant Retention",
            "Retention (%)"
        ),
        (
            rA["m_vented"],
            rB["m_vented"],
            "Cumulative Vented Mass",
            "Mass (kg)"
        ),
        (
            A["E_elec"],
            B["E_elec"],
            "Cumulative Electrical Energy",
            "Energy (kWh)"
        ),
        (
            A["W_elec"],
            B["W_elec"],
            "Cryocooler Electrical Power",
            "Power (W)"
        ),
        (
            A["liquid_fraction"] * 100,
            B["liquid_fraction"] * 100,
            "Liquid Volume Fraction",
            "Liquid volume (%)"
        )
    ]
    c1, c2 = st.columns(2)
    for i, plot in enumerate(plots):
        values_A, values_B, title, ylabel = plot
        fig = comparison_plot(A, B, values_A, values_B, title, ylabel, current_day=current_day)
        with c1 if i % 2 == 0 else c2:

            st.plotly_chart(fig, use_container_width=True, key=f"comparison_plot_{i}")
    # ENGINEERING TRADE-OFF ANALYSIS
    st.divider()
    st.header("Engineering Trade-Off Analysis")
    retention_A = rA["percent_remaining"][-1]
    retention_B = rB["percent_remaining"][-1]
    energy_A = A["E_elec"][-1]
    energy_B = B["E_elec"][-1]
    same_duration = (not rA["depleted"] and not rB["depleted"])
    same_fluid = (A["config"]["fluid"] == B["config"]["fluid"])
    same_initial_mass = np.isclose(rA["m_l0"], rB["m_l0"], rtol=1e-6)
    if same_duration:

        c1, c2 = st.columns(2)
        c1.metric("Retention difference (B - A)", f"{retention_B - retention_A:+.2f} " "percentage points")
        c2.metric("Energy difference (B - A)", f"{energy_B - energy_A:+.2f} kWh")
        if same_fluid and same_initial_mass:

            mass_saved = (rB["m_liquid_history"][-1] - rA["m_liquid_history"][-1])
            extra_energy = energy_B - energy_A
            c3, c4 = st.columns(2)
            c3.metric("Additional liquid in B", f"{mass_saved:+.2f} kg")
            if mass_saved > 1e-6 and extra_energy >= 0:

                c4.metric("Energy per additional kg", f"{extra_energy / mass_saved:.3f} " "kWh/kg")
            elif mass_saved < -1e-6 and extra_energy <= 0:

                c4.metric("Energy per additional kg in A", f"{extra_energy / mass_saved:.3f} " "kWh/kg")
            else:

                c4.metric("Energy per additional kg", "Not applicable")
            if (mass_saved > 1e-6 and extra_energy <= 0):
                st.success("Configuration B preserves more " "liquid without increasing energy use.")
            elif (mass_saved > 1e-6 and extra_energy > 0):
                st.info(
                    "Configuration B preserves more "
                    "liquid but requires additional "
                    "electrical energy."
                )
            elif (mass_saved < -1e-6 and extra_energy >= 0):
                st.info("Configuration A preserves more " "liquid without increasing energy use.")
        else:

            st.info(
                "The configurations use different fluids "
                "or initial liquid masses. Retention and "
                "energy can be compared, but additional "
                "mass cannot be attributed solely to "
                "improved thermal management."
            )
    else:

        st.warning(
            "At least one simulation terminated before "
            "the requested mission duration. Final energy "
            "values represent different operating times "
            "and should not be directly compared."
        )

    # PERFORMANCE TABLE
    st.subheader("Detailed Performance Summary")
    summary = pd.DataFrame({
        "Configuration A": performance_summary(A),
        "Configuration B": performance_summary(B)
    })
    summary.index.name = "Performance metric"

    def format_value(value):
        if isinstance(value, (bool, np.bool_)):
            return "Yes" if value else "No"

        if isinstance(value, (float, np.floating)):
            if 0 < abs(value) < 0.001:
                return f"{value:.3e}"
            return f"{value:.4f}"
        return str(value)
    summary_display = summary.apply(lambda column: column.map(format_value))
    st.dataframe(summary_display, use_container_width=True)
    # DOWNLOAD RESULTS
    st.download_button(
        "Download Comparison Summary (CSV)",
        data=summary.to_csv(),
        file_name="cryogenic_comparison_summary.csv",
        mime="text/csv"
    )

    def export_history(data):
        r = data["result"]
        return pd.DataFrame({
            "Time_days": r["t_days"],
            "Pressure_kPa": r["P_history"] / 1000,
            "Temperature_K": r["T_history"],
            "Liquid_mass_kg": r["m_liquid_history"],
            "Vented_mass_kg": r["m_vented"],
            "Retention_percent": r["percent_remaining"],
            "Electrical_power_W": data["W_elec"],
            "Electrical_energy_kWh": data["E_elec"]
        })
    c1, c2 = st.columns(2)
    with c1:

        st.download_button(
            "Download Configuration A Data",
            data=export_history(A).to_csv(index=False),
            file_name="configuration_A.csv",
            mime="text/csv"
        )

    with c2:

        st.download_button(
            "Download Configuration B Data",
            data=export_history(B).to_csv(index=False),
            file_name="configuration_B.csv",
            mime="text/csv"
        )
    st.caption(
        "Both configurations use the homogeneous "
        "equilibrium tank model. Pressure limits are "
        "assumed design constraints rather than "
        "certified structural limits."
    )
