#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Variable heat loads and controller settings.

Author: Maria Nolle
"""
import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import math
from CoolProp.CoolProp import PropsSI
from dynamic_tank_model import simulate_dynamic_tank
from single_tank_lab import draw_tank
from baseline import (P0, D_tank, fill, q_MLI, f_other, P_relief, P_max, T_H, eta_COP, mission_days)
# AUTOMATIC CONTROLLER TUNING

def calculate_gains(fluid, pressure, volume, fill_fraction, pressure_target, tau_hours):
    T_initial = PropsSI("T", "P", pressure, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", pressure, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", pressure, "Q", 1, fluid)
    mass = volume * (fill_fraction * rho_l + (1 - fill_fraction) * rho_v)
    density = mass / volume
    tau = tau_hours * 3600

    # Effective thermal capacitance
    dT = 0.01
    U_plus = mass * PropsSI("U", "T", T_initial + dT, "D", density, fluid)
    U_minus = mass * PropsSI("U", "T", T_initial - dT, "D", density, fluid)
    C_temperature = (U_plus - U_minus) / (2 * dT)
    # Effective pressure capacitance
    # Expressed in J/kPa
    dP = 100.0
    U_plus = mass * PropsSI("U", "P", pressure_target + dP, "D", density, fluid)
    U_minus = mass * PropsSI("U", "P", pressure_target - dP, "D", density, fluid)
    C_pressure = (U_plus - U_minus) / (2 * dP) * 1000
    if C_temperature <= 0 or C_pressure <= 0:

        raise ValueError("Controller tuning produced an invalid " "effective capacitance.")
    return {
        "Kp_temperature": 2 * C_temperature / tau,
        "Ki_temperature": C_temperature / tau**2,
        "Kp_pressure": 2 * C_pressure / tau,
        "Ki_pressure": C_pressure / tau**2,
        "C_temperature": C_temperature,
        "C_pressure": C_pressure
    }

# THERMAL ENVIRONMENT

def create_heat_function(environment, Q_baseline, amplitude, period_days, step_day, step_multiplier):
    if environment == "Constant":

        def heat_function(t):
            return Q_baseline
    elif environment == "Sinusoidal":

        period_seconds = period_days * 86400

        def heat_function(t):
            return Q_baseline * (1 + amplitude * np.sin(2 * np.pi * t / period_seconds))
    else:

        step_seconds = step_day * 86400

        def heat_function(t):
            if t < step_seconds:

                return Q_baseline

            return Q_baseline * step_multiplier

    return heat_function

# DYNAMIC RESPONSE PLOTS

def dynamic_plot(
        t_days,
        series,
        title,
        ylabel,
        current_day=None,
        target=None,
        target_name=None,
        limit=None,
        limit_name=None):
    fig = go.Figure()
    for values, name, color in series:

        fig.add_trace(go.Scatter(
            x=t_days,
            y=values,
            mode="lines",
            name=name,
            line=dict(
                color=color,
                width=2.5
            )
        ))
    if target is not None:

        fig.add_hline(
            y=target,
            line_dash="dash",
            line_color="#2ecc71",
            annotation_text=target_name
        )

    if limit is not None:

        fig.add_hline(
            y=limit,
            line_dash="dash",
            line_color="#e74c3c",
            annotation_text=limit_name
        )

    if current_day is not None:

        fig.add_vline(x=current_day, line_dash="dot", line_color="gray")
    fig.update_layout(
        title=title,
        xaxis_title="Mission time (days)",
        yaxis_title=ylabel,
        height=350,
        hovermode="x unified",
        margin=dict(
            l=20, r=20, t=50, b=20
        ),
        legend=dict(
            orientation="h",
            y=-0.25
        )
    )

    return fig

# MAIN DYNAMIC LABORATORY

def render_dynamic_lab():
    st.title("Dynamic Thermal Management Laboratory")
    st.write(
        "Investigate cryogenic storage under changing "
        "thermal environments and evaluate automatic "
        "refrigeration control strategies."
    )
    st.divider()
    # TANK CONFIGURATION
    st.subheader("Tank Configuration")
    c1, c2, c3 = st.columns(3)
    with c1:

        fluid = st.selectbox("Cryogenic fluid", ["Oxygen", "Hydrogen", "Methane"], key="dynamic_fluid")
        diameter = st.number_input(
            "Tank diameter (m)",
            min_value=0.5,
            max_value=5.0,
            value=float(D_tank),
            step=0.1,
            key="dynamic_diameter"
        )
        fill_percent = st.slider(
            "Initial liquid fill (%)",
            min_value=25,
            max_value=90,
            value=int(fill * 100),
            key="dynamic_fill"
        )

    with c2:

        initial_pressure = st.number_input(
            "Initial pressure (kPa absolute)",
            min_value=80.0,
            max_value=200.0,
            value=float(P0 / 1000),
            step=5.0,
            format="%.3f",
            key="dynamic_initial_pressure"
        )
        relief_pressure = st.slider(
            "Pressure relief threshold (kPa)",
            min_value=150,
            max_value=325,
            value=int(P_relief / 1000),
            step=5,
            key="dynamic_relief"
        )
        duration = st.slider(
            "Mission duration (days)",
            min_value=1,
            max_value=90,
            value=int(mission_days),
            key="dynamic_duration"
        )

    with c3:

        heat_flux = st.number_input(
            "MLI heat flux (W/m²)",
            min_value=0.0,
            max_value=10.0,
            value=float(q_MLI),
            step=0.1,
            format="%.3f",
            key="dynamic_heat_flux"
        )
        rejection_temperature = st.number_input(
            "Heat rejection temperature (K)",
            min_value=200.0,
            max_value=400.0,
            value=float(T_H),
            step=5.0,
            key="dynamic_rejection"
        )
        efficiency_percent = st.slider(
            "Carnot COP efficiency (%)",
            min_value=5.0,
            max_value=40.0,
            value=float(eta_COP * 100),
            step=0.5,
            key="dynamic_efficiency"
        )

    # INITIAL THERMODYNAMIC PROPERTIES
    radius = diameter / 2
    volume = 4 / 3 * math.pi * radius**3
    area = 4 * math.pi * radius**2
    Q_baseline = heat_flux * area / (1 - f_other)
    pressure_initial = initial_pressure * 1000
    pressure_relief = relief_pressure * 1000
    fill_fraction = fill_percent / 100
    T_initial = PropsSI("T", "P", pressure_initial, "Q", 0, fluid)
    m1, m2, m3 = st.columns(3)
    m1.metric("Initial temperature", f"{T_initial:.3f} K")
    m2.metric("Tank volume", f"{volume:.3f} m³")
    m3.metric("Baseline heat leakage", f"{Q_baseline:.3f} W")
    # THERMAL ENVIRONMENT CONFIGURATION
    st.divider()
    st.subheader("Thermal Environment")
    environment = st.selectbox(
        "Environmental heat leakage profile",
        [
            "Constant",
            "Sinusoidal",
            "Step disturbance"
        ],
        index=1,
        key="dynamic_environment"
    )
    amplitude = 0.4
    period_days = 2.0
    step_day = duration / 2
    step_multiplier = 2.0

    if environment == "Constant":

        st.latex(r"\dot{Q}_{in}(t)=\dot{Q}_0")
    elif environment == "Sinusoidal":

        c1, c2 = st.columns(2)
        with c1:

            amplitude = st.slider(
                "Heat leakage variation (%)",
                min_value=0,
                max_value=100,
                value=40,
                step=5
            ) / 100

        with c2:

            period_days = st.number_input(
                "Disturbance period (days)",
                min_value=0.1,
                max_value=10.0,
                value=2.0,
                step=0.1
            )
        st.latex(
            r"\dot{Q}_{in}(t)="
            r"\dot{Q}_0"
            r"\left[1+A\sin"
            r"\left(\frac{2\pi t}{\tau}\right)"
            r"\right]"
        )
    else:

        c1, c2 = st.columns(2)
        with c1:

            step_day = st.slider(
                "Disturbance begins on mission day",
                min_value=0.0,
                max_value=float(duration),
                value=float(duration / 2),
                step=0.1
            )

        with c2:

            step_multiplier = st.slider(
                "Heat leakage multiplier",
                min_value=1.0,
                max_value=4.0,
                value=2.0,
                step=0.1
            )
        st.latex(
            r"\dot{Q}_{in}(t)="
            r"\begin{cases}"
            r"\dot{Q}_0, & t<t_s\\"
            r"M\dot{Q}_0, & t\geq t_s"
            r"\end{cases}"
        )
    heat_function = create_heat_function(
        environment,
        Q_baseline,
        amplitude,
        period_days,
        step_day,
        step_multiplier
    )

    # Preview environmental heat leakage
    preview_time = np.linspace(0, duration * 86400, 1000)
    preview_heat = np.array([heat_function(t) for t in preview_time])
    st.plotly_chart(
        dynamic_plot(
            preview_time / 86400,
            [
                (
                    preview_heat,
                    "Environmental heat leakage",
                    "#e67e22"
                )
            ],
            "Mission Thermal Environment",
            "Heat transfer rate (W)"
        ),
        use_container_width=True,
        key="dynamic_environment_preview"
    )

    # CONTROLLER CONFIGURATION
    st.divider()
    st.subheader("Thermal Management Controller")
    mode_label = st.selectbox(
        "Control strategy",
        [
            "Passive storage",
            "Constant refrigeration",
            "PI temperature control",
            "PI pressure control"
        ],
        index=2,
        key="dynamic_control_mode"
    )
    mode_mapping = {
        "Passive storage": "passive",
        "Constant refrigeration": "constant",
        "PI temperature control": "temperature_PI",
        "PI pressure control": "pressure_PI"
    }
    control_mode = mode_mapping[mode_label]
    Q_cool_max = st.number_input(
        "Maximum cooling capacity (W thermal)",
        min_value=0.0,
        max_value=5000.0,
        value=float(2.5 * Q_baseline),
        step=1.0,
        format="%.3f",
        key="dynamic_cooling_max"
    )
    Q_constant = Q_baseline
    T_set = T_initial
    P_target = 200000.0
    Kp = 0.0
    Ki = 0.0
    Q_feedforward = Q_baseline

    if control_mode == "constant":

        Q_constant = st.number_input(
            "Constant cooling rate (W thermal)",
            min_value=0.0,
            max_value=5000.0,
            value=float(Q_baseline),
            step=1.0,
            format="%.3f"
        )

        if Q_constant > Q_cool_max:

            st.warning("The requested cooling rate exceeds " "the available cooling capacity.")
    elif control_mode in ["temperature_PI", "pressure_PI"]:
        if control_mode == "temperature_PI":

            T_relief = PropsSI("T", "P", pressure_relief, "Q", 0, fluid)
            st.caption(
                f"Initial saturation temperature: "
                f"{T_initial:.3f} K. "
                f"Relief saturation temperature: "
                f"{T_relief:.3f} K."
            )
            T_set = st.number_input(
                "Temperature setpoint (K)",
                min_value=14.0,
                max_value=200.0,
                value=float(T_initial),
                step=0.1,
                format="%.3f",
                key=f"dynamic_T_set_{fluid}"
            )
        else:

            P_target = 1000 * st.number_input(
                "Pressure setpoint (kPa absolute)",
                min_value=80.0,
                max_value=320.0,
                value=200.0,
                step=5.0
            )
        tau_hours = st.slider(
            "Controller response time (hours)",
            min_value=1.0,
            max_value=48.0,
            value=6.0,
            step=1.0
        )
        gain_multiplier = st.slider(
            "Controller gain multiplier",
            min_value=0.1,
            max_value=5.0,
            value=1.0,
            step=0.1
        )
        tuning_mode = st.radio("Controller tuning", ["Automatic", "Manual"], horizontal=True)
        try:

            # Only a valid pressure is used for
            # estimating pressure capacitance.
            tuning_pressure = min(max(P_target, pressure_initial), pressure_relief - 1000)
            gains = calculate_gains(fluid, pressure_initial, volume, fill_fraction, tuning_pressure, tau_hours)
            if control_mode == "temperature_PI":

                Kp = (gains["Kp_temperature"] * gain_multiplier)
                Ki = (gains["Ki_temperature"] * gain_multiplier)
                kp_units = "W/K"
                ki_units = "W/(K·s)"
            else:

                Kp = (gains["Kp_pressure"] * gain_multiplier)
                Ki = (gains["Ki_pressure"] * gain_multiplier)
                kp_units = "W/kPa"
                ki_units = "W/(kPa·s)"

            if tuning_mode == "Manual":

                c1, c2 = st.columns(2)
                with c1:

                    Kp = st.number_input(
                        f"Proportional gain ({kp_units})",
                        min_value=0.0,
                        value=float(Kp),
                        format="%.6f",
                        key=f"dynamic_Kp_{control_mode}"
                    )

                with c2:

                    Ki = st.number_input(
                        f"Integral gain ({ki_units})",
                        min_value=0.0,
                        value=float(Ki),
                        format="%.8f",
                        key=f"dynamic_Ki_{control_mode}"
                    )
            c1, c2 = st.columns(2)
            c1.metric("Proportional gain", f"{Kp:.6f} {kp_units}")
            c2.metric("Integral gain", f"{Ki:.8f} {ki_units}")
        except Exception as error:

            st.error(f"Controller tuning failed: {error}")
            return
        use_feedforward = st.checkbox("Enable baseline heat leakage feedforward", value=True)
        Q_feedforward = (Q_baseline if use_feedforward else 0.0)
        st.latex(
            r"\dot{Q}_{cool}="
            r"\operatorname{clip}"
            r"\left("
            r"\dot{Q}_{ff}+K_pe(t)"
            r"+K_i\int_0^t e(\tau)d\tau,"
            r"0,\dot{Q}_{max}"
            r"\right)"
        )

        if control_mode == "temperature_PI":

            st.latex(r"e(t)=T(t)-T_{set}")
        else:

            st.latex(r"e(t)=P(t)-P_{set}")
        st.caption(
            "The controller increases refrigeration "
            "when the measured state exceeds its "
            "target. Cooling capacity is constrained "
            "and the model includes integral anti-windup."
        )

    # NUMERICAL SETTINGS

    with st.expander("Numerical Solver Settings"):
        dt = st.selectbox("Integration time step (seconds)", [300, 600, 1200, 1800], index=1)
        st.write(f"Approximately " f"{int(duration * 86400 / dt):,} " "integration intervals.")
        st.caption("Smaller time steps improve temporal " "resolution but increase calculation time.")
    # RUN SIMULATION
    submitted = st.button("Run Dynamic Simulation", type="primary", use_container_width=True)
    if submitted:

        st.session_state.pop("dynamic_results", None)
        try:

            if not (pressure_initial < pressure_relief < P_max):
                raise ValueError(
                    "Initial pressure must be below "
                    "the relief threshold, which must "
                    "be below the assumed pressure limit."
                )

            if control_mode == "pressure_PI":

                if not (pressure_initial <= P_target < pressure_relief):
                    raise ValueError(
                        "Pressure target must be at least "
                        "the initial pressure and below "
                        "the relief threshold."
                    )

            if control_mode == "temperature_PI":

                T_relief = PropsSI("T", "P", pressure_relief, "Q", 0, fluid)
                if not (T_initial - 1e-6 <= T_set < T_relief):
                    raise ValueError(
                        "For this laboratory, the "
                        "temperature target must be "
                        "between the initial saturation "
                        "temperature and relief temperature."
                    )

            with st.spinner("Solving transient thermodynamic " "and controller response..."):
                result = simulate_dynamic_tank(
                    fluid=fluid,
                    P0=pressure_initial,
                    V_tank=volume,
                    fill=fill_fraction,
                    P_set=pressure_relief,
                    P_max=P_max,
                    mission_days=duration,
                    heat_function=heat_function,
                    control_mode=control_mode,
                    Q_constant=Q_constant,
                    Q_cool_max=Q_cool_max,
                    T_H=rejection_temperature,
                    eta_COP=efficiency_percent / 100,
                    T_set=T_set,
                    P_target=P_target,
                    Kp=Kp,
                    Ki=Ki,
                    Q_feedforward=Q_feedforward,
                    dt=float(dt)
                )

                # Calculate liquid volume fraction
                rho_l = np.array([PropsSI("D", "P", p, "Q", 0, fluid) for p in result["P_history"]])
                liquid_fraction = (result["m_liquid_history"] / rho_l / volume)
                st.session_state["dynamic_results"] = {
                    "result": result,
                    "fluid": fluid,
                    "environment": environment,
                    "control_mode": control_mode,
                    "mode_label": mode_label,
                    "duration": duration,
                    "volume": volume,
                    "Q_baseline": Q_baseline,
                    "Q_cool_max": Q_cool_max,
                    "pressure_relief": pressure_relief,
                    "T_set": T_set,
                    "P_target": P_target,
                    "Kp": Kp,
                    "Ki": Ki,
                    "dt": dt,
                    "liquid_fraction": liquid_fraction
                }
            st.session_state.pop("dynamic_time", None)
        except Exception as error:

            st.error(f"Dynamic simulation failed: {error}")
    # RETRIEVE SAVED RESULTS

    if "dynamic_results" not in st.session_state:

        st.info("Configure the thermal environment and " "controller, then run the simulation.")
        return
    data = st.session_state["dynamic_results"]
    r = data["result"]
    t_days = r["t_days"]
    mode = data["control_mode"]
    st.divider()
    st.header("Dynamic Simulation Results")
    st.caption(f"{data['fluid']} | " f"{data['environment']} | " f"{data['mode_label']}")
    # MISSION PERFORMANCE
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Liquid retained", f"{r['percent_remaining'][-1]:.2f}%")
    c2.metric("Mass vented", f"{r['m_vented'][-1]:.3f} kg")
    c3.metric("Electrical energy", f"{r['E_total']:.2f} kWh")
    c4.metric("Peak electrical power", f"{r['W_peak']:.2f} W")
    if r["depleted"]:
        st.error(f"Liquid propellant depleted on " f"mission day {t_days[-1]:.2f}.")
    elif r["pressure_violation"]:
        st.error("Maximum pressure constraint violated.")
    elif r["m_vented"][-1] > 1e-6:
        st.warning("Mission completed with propellant venting.")
    else:

        st.success("Mission completed without propellant venting.")
    # INTERACTIVE TANK VISUALIZATION
    st.subheader("Interactive Tank Visualization")
    index = st.slider(
        "Simulation time step",
        min_value=0,
        max_value=len(t_days) - 1,
        value=0,
        key="dynamic_time"
    )
    current_day = t_days[index]
    st.progress(
        float(np.clip(
            current_day / data["duration"],
            0, 1
        )),
        text=(
            f"Mission day {current_day:.2f} "
            f"of {data['duration']}"
        )
    )
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:

        fig = draw_tank(
            data["liquid_fraction"][index],
            data["fluid"],
            r["P_history"][index],
            r["T_history"][index],
            r["m_liquid_history"][index]
        )
        st.plotly_chart(fig, use_container_width=True, key="dynamic_tank_visualization")
    with c2:

        st.metric("Temperature", f"{r['T_history'][index]:.3f} K")
        st.metric("Pressure", f"{r['P_history'][index] / 1000:.2f} kPa")
        st.metric("Liquid mass", f"{r['m_liquid_history'][index]:.3f} kg")
        st.metric("Energy consumed", f"{r['E_elec'][index]:.2f} kWh")
    with c3:

        st.metric("Incoming heat", f"{r['Q_in_history'][index]:.3f} W")
        st.metric("Cooling rate", f"{r['Q_cool_history'][index]:.3f} W")
        st.metric("Net heat transfer", f"{r['Q_net_history'][index]:+.3f} W")
        st.metric("Electrical power", f"{r['W_elec'][index]:.2f} W")
    if r["valve_open_history"][index]:
        st.warning("Pressure relief valve active during " "this integration interval.")
    elif (data["Q_cool_max"] > 0 and r["Q_cool_history"][index] >= 0.999 * data["Q_cool_max"]):
        st.warning("Cryocooler operating at maximum capacity.")
    # TRANSIENT RESPONSE GRAPHS
    st.divider()
    st.header("Transient Thermodynamic Response")
    temperature_target = (data["T_set"] if mode == "temperature_PI" else None)
    pressure_target = (data["P_target"] / 1000 if mode == "pressure_PI" else None)
    plot_definitions = [
        (
            [
                (
                    r["T_history"],
                    "Tank temperature",
                    "#e67e22"
                )
            ],
            "Tank Temperature",
            "Temperature (K)",
            temperature_target,
            "Temperature setpoint",
            None,
            None
        ),
        (
            [
                (
                    r["P_history"] / 1000,
                    "Tank pressure",
                    "#e74c3c"
                )
            ],
            "Tank Pressure",
            "Pressure (kPa)",
            pressure_target,
            "Pressure setpoint",
            data["pressure_relief"] / 1000,
            "Relief threshold"
        ),
        (
            [
                (
                    r["Q_in_history"],
                    "Incoming heat",
                    "#e67e22"
                ),
                (
                    r["Q_cool_history"],
                    "Refrigeration",
                    "#3498db"
                )
            ],
            "Heat Leakage and Refrigeration",
            "Heat transfer rate (W)",
            None,
            None,
            data["Q_cool_max"],
            "Cooling capacity"
        ),
        (
            [
                (
                    r["Q_net_history"],
                    "Net heat transfer",
                    "#9b59b6"
                )
            ],
            "Net Heat Transfer",
            "Heat transfer rate (W)",
            0,
            "Thermal balance",
            None,
            None
        ),
        (
            [
                (
                    r["m_liquid_history"],
                    "Liquid mass",
                    "#3498db"
                )
            ],
            "Remaining Liquid Propellant",
            "Mass (kg)",
            None,
            None,
            None,
            None
        ),
        (
            [
                (
                    r["m_vented"],
                    "Vented mass",
                    "#7f8c8d"
                )
            ],
            "Cumulative Vented Mass",
            "Mass (kg)",
            None,
            None,
            None,
            None
        ),
        (
            [
                (
                    r["W_elec"],
                    "Electrical power",
                    "#9b59b6"
                )
            ],
            "Cryocooler Electrical Power",
            "Power (W)",
            None,
            None,
            None,
            None
        ),
        (
            [
                (
                    r["E_elec"],
                    "Electrical energy",
                    "#2ecc71"
                )
            ],
            "Cumulative Electrical Energy",
            "Energy (kWh)",
            None,
            None,
            None,
            None
        )
    ]
    c1, c2 = st.columns(2)
    for i, definition in enumerate(plot_definitions):
        (series, title, ylabel, target, target_name, limit, limit_name) = definition
        fig = dynamic_plot(
            t_days,
            series,
            title,
            ylabel,
            current_day=current_day,
            target=target,
            target_name=target_name,
            limit=limit,
            limit_name=limit_name
        )

        with c1 if i % 2 == 0 else c2:

            st.plotly_chart(fig, use_container_width=True, key=f"dynamic_plot_{i}")
    # CONTROLLER PERFORMANCE
    st.divider()
    st.header("Controller Performance")
    c1, c2, c3 = st.columns(3)
    c1.metric("Average electrical power", f"{r['W_average']:.2f} W")
    c2.metric("Average cooling rate", f"{r['Q_average']:.3f} W")
    if data["Q_cool_max"] > 0:
        interval_lengths = np.diff(r["t_seconds"])
        saturated = (r["Q_cool_history"][:-1] >= 0.999 * data["Q_cool_max"])
        saturation_fraction = (np.sum(interval_lengths * saturated) / np.sum(interval_lengths) * 100)
    else:

        saturation_fraction = 0.0
    c3.metric("Time at maximum cooling", f"{saturation_fraction:.2f}%")
    if mode == "temperature_PI":

        error = (r["T_history"] - data["T_set"])
        error_units = "K"
        error_title = "Temperature Tracking Error"
    elif mode == "pressure_PI":

        error = (r["P_history"] - data["P_target"]) / 1000
        error_units = "kPa"
        error_title = "Pressure Tracking Error"
    else:

        error = None

    if error is not None:

        rmse = np.sqrt(np.mean(error**2))
        maximum_error = np.max(np.abs(error))
        final_error = error[-1]
        c1, c2, c3 = st.columns(3)
        c1.metric("Tracking RMSE", f"{rmse:.5f} {error_units}")
        c2.metric("Maximum absolute error", f"{maximum_error:.5f} {error_units}")
        c3.metric("Final tracking error", f"{final_error:+.5f} {error_units}")
        st.plotly_chart(
            dynamic_plot(
                t_days,
                [
                    (
                        error,
                        "Tracking error",
                        "#e74c3c"
                    )
                ],
                error_title,
                f"Error ({error_units})",
                target=0,
                target_name="Zero error",
                current_day=current_day
            ),
            use_container_width=True,
            key="dynamic_tracking_error"
        )
        st.caption(
            "Tracking error includes the initial "
            "controller transient and any warm-up "
            "required to reach the selected setpoint."
        )

    # THERMODYNAMIC VALIDATION
    st.divider()
    with st.expander("Thermodynamic and Numerical Validation"):
        validation = pd.DataFrame({
            "Criterion": [
                "Mass conservation residual",
                "Energy conservation residual",
                "Volume conservation residual",
                "Refrigeration balance residual",
                "Pressure constraint satisfied",
                "Second law satisfied",
                "Integration time step",
                "Simulated mission duration"
            ],
            "Result": [
                f"{r['mass_error']:.6e} kg",
                f"{r['energy_error']:.6e} J",
                f"{r['volume_error']:.6e} m³",
                f"{r['refrigeration_error']:.6e} W",
                str(not r["pressure_violation"]),
                str(r["second_law"]),
                f"{data['dt']} s",
                f"{t_days[-1]:.3f} days"
            ]
        })
        st.dataframe(validation, hide_index=True, use_container_width=True)
        st.latex(r"\frac{dU}{dt}=" r"\dot{Q}_{in}(t)" r"-\dot{Q}_{cool}(t)" r"-\dot{m}_{vent}(t)h_v")
        st.latex(r"\dot{S}_{gen}=" r"\frac{\dot{Q}_H}{T_H}" r"-\frac{\dot{Q}_C}{T_C}" r"\geq 0")
        st.caption(
            "Numerical conservation is evaluated "
            "independently of controller tracking "
            "performance."
        )

    # DATA EXPORT
    output = pd.DataFrame({
        "Time_days": t_days,
        "Temperature_K": r["T_history"],
        "Pressure_kPa": r["P_history"] / 1000,
        "Liquid_mass_kg": r["m_liquid_history"],
        "Vapor_mass_kg": r["m_vapor_history"],
        "Vented_mass_kg": r["m_vented"],
        "Liquid_retention_percent":
            r["percent_remaining"],
        "Heat_leakage_W": r["Q_in_history"],
        "Cooling_rate_W": r["Q_cool_history"],
        "Net_heat_transfer_W": r["Q_net_history"],
        "Electrical_power_W": r["W_elec"],
        "Electrical_energy_kWh": r["E_elec"],
        "COP": r["COP_actual"],
        "Entropy_generation_W_per_K": r["S_gen"]
    })
    st.download_button(
        "Download Dynamic Simulation Data",
        data=output.to_csv(index=False),
        file_name=(
            f"{data['fluid'].lower()}_"
            f"{mode}_dynamic_simulation.csv"
        ),
        mime="text/csv"
    )
    st.caption(
        "Model assumptions: rigid spherical tank, "
        "homogeneous thermodynamic equilibrium, "
        "idealized pressure relief, prescribed heat "
        "leakage and fractional-Carnot refrigeration "
        "performance. Simulations terminate at liquid "
        "depletion or unsupported thermodynamic states."
    )
