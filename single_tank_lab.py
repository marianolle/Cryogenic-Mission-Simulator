#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single-tank inputs, visualization and results.

Author: Maria Nolle
"""
import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import math
import time
from CoolProp.CoolProp import PropsSI
from scipy.integrate import cumulative_trapezoid
from scipy.optimize import brentq
from tank_model import simulate_tank
from baseline import (P0, D_tank, fill, q_MLI, f_other, P_relief, P_max, T_H, eta_COP, mission_days)
# TANK VISUALIZATION

def draw_tank(liquid_fraction, fluid, pressure, temperature, liquid_mass):
    liquid_fraction = np.clip(liquid_fraction, 0, 1)
    fluid_colors = {
        "Oxygen": "#3498db",
        "Hydrogen": "#9b59b6",
        "Methane": "#2ecc71"
    }
    color = fluid_colors[fluid]
    theta = np.linspace(0, 2 * np.pi, 300)
    x_circle = np.cos(theta)
    y_circle = np.sin(theta)
    # Calculate the correct liquid height for a
    # spherical tank using spherical cap volume.

    def cap_fraction(h):
        return h**2 * (3 - h) / 4
    if liquid_fraction <= 0:
        h = 0.0
    elif liquid_fraction >= 1:
        h = 2.0
    else:
        h = brentq(lambda h: cap_fraction(h) - liquid_fraction, 0, 2)
    liquid_level = h - 1
    fig = go.Figure()
    # Tank interior
    fig.add_trace(go.Scatter(
        x=x_circle,
        y=y_circle,
        fill="toself",
        fillcolor="rgba(150,150,150,0.15)",
        line=dict(color="gray", width=3),
        hoverinfo="skip",
        showlegend=False
    ))
    # Liquid region

    if liquid_fraction > 0:

        y_liquid = np.linspace(-1, liquid_level, 250)
        x_boundary = np.sqrt(np.maximum(0, 1 - y_liquid**2))
        x_polygon = np.concatenate([x_boundary, -x_boundary[::-1]])
        y_polygon = np.concatenate([y_liquid, y_liquid[::-1]])
        fig.add_trace(go.Scatter(
            x=x_polygon,
            y=y_polygon,
            fill="toself",
            fillcolor=color,
            line=dict(color=color, width=1),
            hoverinfo="skip",
            showlegend=False
        ))
    # Outer tank wall
    fig.add_trace(go.Scatter(
        x=x_circle,
        y=y_circle,
        mode="lines",
        line=dict(color="gray", width=4),
        hoverinfo="skip",
        showlegend=False
    ))
    # Insulation layer
    fig.add_trace(go.Scatter(
        x=1.08 * x_circle,
        y=1.08 * y_circle,
        mode="lines",
        line=dict(
            color="#b0b0b0",
            width=2,
            dash="dot"
        ),
        hoverinfo="skip",
        showlegend=False
    ))
    fig.add_annotation(
        x=0,
        y=0,
        text=f"{100 * liquid_fraction:.1f}% liquid",
        showarrow=False,
        font=dict(size=19, color="white"),
        bgcolor="rgba(0,0,0,0.5)"
    )
    fig.add_annotation(
        x=0,
        y=-1.3,
        text=(
            f"{fluid}<br>"
            f"{pressure / 1000:.2f} kPa | "
            f"{temperature:.2f} K<br>"
            f"Liquid mass: {liquid_mass:.2f} kg"
        ),
        showarrow=False,
        font=dict(size=13)
    )
    fig.update_layout(
        height=390,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(
            visible=False,
            range=[-1.4, 1.4]
        ),
        yaxis=dict(
            visible=False,
            range=[-1.65, 1.3],
            scaleanchor="x",
            scaleratio=1
        )
    )

    return fig

# PLOTTING FUNCTION

def plot_history(t_days, values, title, ylabel, color, limit=None, limit_name=None, current_day=None):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t_days, y=values, mode="lines", line=dict(color=color, width=2.5), name=title))
    if limit is not None:

        fig.add_hline(y=limit, line_dash="dash", line_color="red", annotation_text=limit_name)
    if current_day is not None:

        fig.add_vline(x=current_day, line_dash="dot", line_color="gray")
    fig.update_layout(
        title=title,
        xaxis_title="Mission time (days)",
        yaxis_title=ylabel,
        height=340,
        margin=dict(l=20, r=20, t=50, b=20),
        hovermode="x unified"
    )

    return fig

# SINGLE TANK LABORATORY

def render_single_tank_lab():
    st.title("Single Tank Laboratory")
    st.write(
        "Investigate transient cryogenic propellant "
        "storage and compare thermal management "
        "strategies under different operating conditions."
    )
    st.divider()
    # USER INPUTS

    with st.form("single_tank_configuration"):
        st.subheader("Tank configuration")
        c1, c2, c3 = st.columns(3)
        with c1:

            fluid = st.selectbox(
                "Cryogenic fluid",
                ["Oxygen", "Hydrogen", "Methane"],
                format_func=lambda x: {
                    "Oxygen": "Liquid Oxygen (LOX)",
                    "Hydrogen": "Liquid Hydrogen (LH2)",
                    "Methane": "Liquid Methane (LCH4)"
                }[x]
            )
            diameter = st.number_input(
                "Tank diameter (m)",
                min_value=0.5,
                max_value=5.0,
                value=float(D_tank),
                step=0.1
            )
            fill_percent = st.slider(
                "Initial liquid fill (%)",
                min_value=25,
                max_value=90,
                value=int(fill * 100)
            )

        with c2:

            initial_pressure = st.number_input(
                "Initial pressure (kPa absolute)",
                min_value=80.0,
                max_value=200.0,
                value=float(P0 / 1000),
                step=5.0
            )
            relief_pressure = st.slider(
                "Relief pressure (kPa absolute)",
                min_value=150,
                max_value=325,
                value=int(P_relief / 1000),
                step=5
            )
            duration = st.slider("Mission duration (days)", min_value=1, max_value=90, value=int(mission_days))
        with c3:

            heat_flux = st.number_input(
                "Effective MLI heat flux (W/m²)",
                min_value=0.0,
                max_value=10.0,
                value=float(q_MLI),
                step=0.1,
                format="%.3f"
            )
            cooling_mode = st.selectbox(
                "Thermal management strategy",
                [
                    "Passive with pressure relief",
                    "Partial active cooling",
                    "Zero boil-off cooling"
                ]
            )
            cooling_percent = st.slider(
                "Partial cooling capacity (%)",
                min_value=0,
                max_value=100,
                value=50,
                step=5,
                help="Used only in partial cooling mode."
            )
        st.subheader("Cryocooler configuration")
        c4, c5 = st.columns(2)
        with c4:

            rejection_temperature = st.number_input(
                "Heat rejection temperature (K)",
                min_value=200.0,
                max_value=400.0,
                value=float(T_H),
                step=5.0
            )

        with c5:

            efficiency_percent = st.slider(
                "Carnot COP efficiency (%)",
                min_value=5.0,
                max_value=40.0,
                value=float(eta_COP * 100),
                step=0.5
            )
        submitted = st.form_submit_button("Run Simulation", type="primary", use_container_width=True)
    # RUN THERMODYNAMIC MODEL

    if submitted:

        # Remove old results so that failed runs
        # cannot display misleading previous data.
        st.session_state.pop("single_tank_results", None)
        st.session_state["single_tank_playing"] = False
        try:

            radius = diameter / 2
            volume = (4 / 3 * math.pi * radius**3)
            area = 4 * math.pi * radius**2
            fill_fraction = fill_percent / 100
            pressure_initial = initial_pressure * 1000
            pressure_relief = relief_pressure * 1000
            efficiency = efficiency_percent / 100
            Q_in = heat_flux * area / (1 - f_other)
            if pressure_relief <= pressure_initial:

                raise ValueError("Relief pressure must exceed " "the initial tank pressure.")
            if cooling_mode == "Passive with pressure relief":

                Q_cool = 0.0
            elif cooling_mode == "Partial active cooling":

                Q_cool = Q_in * cooling_percent / 100
            else:

                Q_cool = Q_in

            with st.spinner("Calculating thermodynamic response..."):
                result = simulate_tank(
                    fluid=fluid,
                    P0=pressure_initial,
                    V_tank=volume,
                    fill=fill_fraction,
                    Q_in=Q_in,
                    P_set=pressure_relief,
                    mission_days=duration,
                    Q_cool=Q_cool
                )

                # CRYOCOOLER PERFORMANCE
                T_history = result["T_history"]
                if np.any(T_history >= rejection_temperature):
                    raise ValueError("Heat rejection temperature must " "exceed the tank temperature.")
                COP_carnot = T_history / (rejection_temperature - T_history)
                COP_actual = efficiency * COP_carnot
                W_elec = Q_cool / COP_actual
                Q_reject = Q_cool + W_elec
                E_elec = cumulative_trapezoid(W_elec, result["t_seconds"], initial=0) / 3.6e6
                S_gen = (Q_reject / rejection_temperature - Q_cool / T_history)
                # Calculate liquid volume fraction
                rho_liquid = np.array([PropsSI("D", "P", p, "Q", 0, fluid) for p in result["P_history"]])
                liquid_volume_fraction = (result["m_liquid_history"] / rho_liquid / volume)
                # Store results between Streamlit reruns
                st.session_state["single_tank_results"] = {
                    "result": result,
                    "fluid": fluid,
                    "volume": volume,
                    "area": area,
                    "diameter": diameter,
                    "fill": fill_fraction,
                    "Q_in": Q_in,
                    "Q_cool": Q_cool,
                    "pressure_relief": pressure_relief,
                    "duration": duration,
                    "cooling_mode": cooling_mode,
                    "W_elec": W_elec,
                    "E_elec": E_elec,
                    "COP_actual": COP_actual,
                    "Q_reject": Q_reject,
                    "S_gen": S_gen,
                    "liquid_volume_fraction":
                        liquid_volume_fraction
                }
            st.session_state.pop("single_tank_time", None)
        except Exception as error:

            st.error(f"Simulation could not run: {error}")
    # DISPLAY SAVED SIMULATION RESULTS

    if "single_tank_results" not in st.session_state:

        st.info("Configure your tank and select " "'Run Simulation' to begin.")
        return
    data = st.session_state["single_tank_results"]
    r = data["result"]
    t_days = r["t_days"]
    st.divider()
    st.header("Simulation Results")
    st.caption(f"{data['fluid']} | " f"{data['cooling_mode']} | " f"{data['duration']} day mission")
    # MISSION PERFORMANCE METRICS
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Liquid retained", f"{r['percent_remaining'][-1]:.2f}%")
    m2.metric("Mass vented", f"{r['m_vented'][-1]:.2f} kg")
    m3.metric("Final pressure", f"{r['P_history'][-1] / 1000:.2f} kPa")
    m4.metric("Electrical energy", f"{data['E_elec'][-1]:.2f} kWh")
    if r["depleted"]:
        st.error(
            "Liquid propellant depleted after "
            f"{t_days[-1]:.2f} days. "
            "The simulation terminated at depletion."
        )
    elif r["pressure_violation"]:
        st.error("Pressure regulation limit exceeded.")
    elif np.any(r["P_history"] > P_max):
        st.error("Assumed maximum tank pressure exceeded.")
    elif r["m_vented"][-1] > 1e-6:
        st.warning("Pressure relief valve activated. " "Propellant was lost through venting.")
    else:

        st.success("Mission completed without propellant venting.")
    # INTERACTIVE TIME VISUALIZATION
    st.subheader("Interactive Tank Visualization")
    # Initialize playback state

    if "single_tank_playing" not in st.session_state:
        st.session_state["single_tank_playing"] = False
    if "single_tank_time" not in st.session_state:
        st.session_state["single_tank_time"] = 0
    # Playback controls
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        if st.button("▶ Play", use_container_width=True):
            if st.session_state["single_tank_time"] >= len(t_days) - 1:
                st.session_state["single_tank_time"] = 0
            st.session_state["single_tank_playing"] = True
    with b2:
        if st.button("⏸ Pause", use_container_width=True):
            st.session_state["single_tank_playing"] = False
    with b3:
        if st.button("↺ Reset", use_container_width=True):
            st.session_state["single_tank_playing"] = False
            st.session_state["single_tank_time"] = 0
    with b4:
        playback_speed = st.selectbox("Playback speed", ["0.5x", "1x", "2x", "5x"], index=1)
    speed_steps = {"0.5x": 5, "1x": 10, "2x": 20, "5x": 50}
    # Advance simulation time

    if st.session_state["single_tank_playing"]:
        st.session_state["single_tank_time"] = min(
            st.session_state["single_tank_time"]
            + speed_steps[playback_speed],
            len(t_days) - 1
        )

        if st.session_state["single_tank_time"] >= len(t_days) - 1:
            st.session_state["single_tank_playing"] = False
    index = st.slider("Simulation time step", min_value=0, max_value=len(t_days) - 1, key="single_tank_time")
    current_day = t_days[index]
    st.progress(
        float(np.clip(
            current_day / data["duration"], 0, 1
        )),
        text=(
            f"Mission day {current_day:.2f} "
            f"of {data['duration']}"
        )
    )
    c1, c2 = st.columns([1, 1])
    with c1:

        tank_figure = draw_tank(
            data["liquid_volume_fraction"][index],
            data["fluid"],
            r["P_history"][index],
            r["T_history"][index],
            r["m_liquid_history"][index]
        )
        st.plotly_chart(tank_figure, use_container_width=True)
    with c2:

        st.metric("Current temperature", f"{r['T_history'][index]:.3f} K")
        st.metric("Current pressure", f"{r['P_history'][index] / 1000:.2f} kPa")
        st.metric("Remaining liquid", f"{r['m_liquid_history'][index]:.2f} kg")
        st.metric("Cumulative energy", f"{data['E_elec'][index]:.2f} kWh")
        if r["m_vented"][index] > 1e-6:
            st.warning("Pressure relief has occurred")
        else:

            st.info("No cumulative venting")
    # TRANSIENT RESPONSE PLOTS
    st.divider()
    st.subheader("Transient Thermodynamic Response")
    c1, c2 = st.columns(2)
    with c1:

        st.plotly_chart(
            plot_history(
                t_days,
                r["T_history"],
                "Tank Temperature",
                "Temperature (K)",
                "#e67e22",
                current_day=current_day
            ),
            use_container_width=True
        )
        st.plotly_chart(
            plot_history(
                t_days,
                r["m_liquid_history"],
                "Liquid Propellant Mass",
                "Mass (kg)",
                "#3498db",
                current_day=current_day
            ),
            use_container_width=True
        )
        st.plotly_chart(
            plot_history(
                t_days,
                data["W_elec"],
                "Cryocooler Electrical Power",
                "Power (W)",
                "#9b59b6",
                current_day=current_day
            ),
            use_container_width=True
        )

    with c2:

        st.plotly_chart(
            plot_history(
                t_days,
                r["P_history"] / 1000,
                "Tank Pressure",
                "Pressure (kPa)",
                "#e74c3c",
                limit=data["pressure_relief"] / 1000,
                limit_name="Relief threshold",
                current_day=current_day
            ),
            use_container_width=True
        )
        st.plotly_chart(
            plot_history(
                t_days,
                r["m_vented"],
                "Cumulative Vented Mass",
                "Mass (kg)",
                "#7f8c8d",
                current_day=current_day
            ),
            use_container_width=True
        )
        st.plotly_chart(
            plot_history(
                t_days,
                data["E_elec"],
                "Cumulative Electrical Energy",
                "Energy (kWh)",
                "#2ecc71",
                current_day=current_day
            ),
            use_container_width=True
        )

    # ENGINEERING DATA
    st.divider()
    st.subheader("Engineering Performance")
    a, b, c = st.columns(3)
    a.metric("Tank volume", f"{data['volume']:.3f} m³")
    b.metric("Heat leakage", f"{data['Q_in']:.3f} W")
    c.metric("Cooling capacity", f"{data['Q_cool']:.3f} W")
    a.metric("Tank surface area", f"{data['area']:.3f} m²")
    b.metric("Net heat input", f"{data['Q_in'] - data['Q_cool']:.3f} W")
    c.metric("Peak electrical power", f"{np.max(data['W_elec']):.2f} W")
    # CONSERVATION VALIDATION

    with st.expander("Thermodynamic Model Validation"):
        validation = pd.DataFrame({
            "Validation criterion": [
                "Mass conservation residual",
                "Energy conservation residual",
                "Volume conservation residual",
                "Pressure regulation satisfied",
                "Second law satisfied"
            ],
            "Result": [
                f"{r['mass_error']:.6e} kg",
                f"{r['energy_error']:.6e} J",
                f"{r['volume_error']:.6e} m³",
                str(not r["pressure_violation"]),
                str(np.all(data["S_gen"] >= -1e-9))
            ]
        })
        st.dataframe(validation, hide_index=True, use_container_width=True)
        st.latex(r"\frac{dU}{dt}=" r"\dot{Q}_{in}-\dot{Q}_{cool}" r"-\dot{m}_{vent}h_v")
        st.latex(r"COP_{actual}=" r"\eta_{COP}\frac{T_C}{T_H-T_C}")
        st.caption(
            "The tank is modeled as a rigid, homogeneous "
            "equilibrium control volume. Numerical "
            "conservation checks do not independently "
            "establish experimental accuracy."
        )

    # EXPORT SIMULATION DATA
    output = pd.DataFrame({
        "Time_days": t_days,
        "Temperature_K": r["T_history"],
        "Pressure_kPa": r["P_history"] / 1000,
        "Liquid_mass_kg": r["m_liquid_history"],
        "Vapor_mass_kg": r["m_vapor_history"],
        "Vented_mass_kg": r["m_vented"],
        "Liquid_retention_percent":
            r["percent_remaining"],
        "Electrical_power_W": data["W_elec"],
        "Electrical_energy_kWh": data["E_elec"],
        "COP": data["COP_actual"],
        "Heat_rejection_W": data["Q_reject"],
        "Entropy_generation_W_per_K": data["S_gen"]
    })
    st.download_button(
        "Download Simulation Data (CSV)",
        data=output.to_csv(index=False),
        file_name=(
            f"{data['fluid'].lower()}_tank_simulation.csv"
        ),
        mime="text/csv"
    )
    # AUTOMATIC PLAYBACK

    if st.session_state.get("single_tank_playing", False):
        time.sleep(0.15)
        st.rerun()
