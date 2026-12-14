#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Interactive parameter sweeps using the tank model.

Author: Maria Nolle
"""
import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import math
from scipy.integrate import cumulative_trapezoid
from tank_model import simulate_tank
from baseline import (P0, D_tank, q_MLI, f_other, P_relief, P_max, T_H, eta_COP)
# BASELINE CONFIGURATION
FLUIDS = ["Oxygen", "Hydrogen", "Methane"]
FLUID_LABELS = {
    "Oxygen": "Liquid Oxygen (LOX)",
    "Hydrogen": "Liquid Hydrogen (LH2)",
    "Methane": "Liquid Methane (LCH4)"
}
COLORS = {
    "Oxygen": "#3498db",
    "Hydrogen": "#9b59b6",
    "Methane": "#2ecc71"
}
V_BASELINE = (math.pi / 6 * D_tank**3)
A_BASELINE = (math.pi * D_tank**2)
Q_BASELINE = (q_MLI * A_BASELINE / (1 - f_other))
# INVESTIGATION DEFINITIONS
INVESTIGATIONS = {
    "1. Propellant Selection": {
        "description": (
            "Compare the thermal storage performance "
            "of liquid oxygen, liquid hydrogen and "
            "liquid methane under identical prescribed "
            "heat loads and tank configurations."
        ),
        "xlabel": "Propellant",
        "conclusion": (
            "Propellant selection affects liquid density, "
            "latent heat, saturation temperature and "
            "refrigeration efficiency. Hydrogen generally "
            "requires substantially more electrical power "
            "because of its low storage temperature."
        )
    },
    "2. Heat Leakage and Insulation": {
        "description": (
            "Investigate how incoming environmental "
            "heat affects propellant retention, tank "
            "pressurization and refrigeration demand."
        ),
        "xlabel": "Incoming heat (W)",
        "conclusion": (
            "Increasing environmental heat leakage "
            "accelerates pressurization and propellant "
            "loss. Improved insulation reduces both "
            "venting and active refrigeration demand."
        )
    },
    "3. Tank Geometry and Sizing": {
        "description": (
            "Investigate the relationship between "
            "spherical tank volume, surface area "
            "and cryogenic storage performance."
        ),
        "xlabel": "Tank volume (m³)",
        "conclusion": (
            "Larger geometrically similar tanks have "
            "lower surface-area-to-volume ratios. "
            "Although total heat leakage increases, "
            "heat leakage per unit stored propellant "
            "generally decreases."
        )
    },
    "4. Initial Fill Fraction": {
        "description": (
            "Determine how the initial liquid inventory "
            "and vapor ullage affect storage performance."
        ),
        "xlabel": "Initial liquid fill (%)",
        "conclusion": (
            "Increasing the initial fill fraction "
            "generally improves fractional liquid "
            "retention. However, high fill fractions "
            "reduce available ullage and may exceed "
            "the validity of the two-phase model."
        )
    },
    "5. Pressure Relief Threshold": {
        "description": (
            "Evaluate the effect of pressure relief "
            "settings on venting and propellant retention."
        ),
        "xlabel": "Relief pressure (kPa)",
        "conclusion": (
            "Higher relief pressures allow more energy "
            "to accumulate before venting begins. "
            "This can improve retention but must be "
            "balanced against structural pressure limits."
        )
    },
    "6. Cryocooler Capacity": {
        "description": (
            "Investigate the trade-off between active "
            "refrigeration, electrical energy consumption "
            "and propellant preservation."
        ),
        "xlabel": "Cooling fraction (%)",
        "conclusion": (
            "Increasing refrigeration capacity reduces "
            "net heat entering the tank. Partial cooling "
            "may prevent venting over a finite mission "
            "without requiring full zero-boil-off cooling."
        )
    }
}

# THERMODYNAMIC CASE CALCULATION

def calculate_case(fluid, volume, fill_fraction, heat_input, relief_pressure, duration, cooling_fraction):
    cooling = (heat_input * cooling_fraction)
    result = simulate_tank(
        fluid=fluid,
        P0=P0,
        V_tank=volume,
        fill=fill_fraction,
        Q_in=heat_input,
        P_set=relief_pressure,
        mission_days=duration,
        Q_cool=cooling
    )
    temperatures = np.asarray(result["T_history"])
    time_seconds = np.asarray(result["t_seconds"])
    liquid_mass = np.asarray(result["m_liquid_history"])
    pressure = np.asarray(result["P_history"])
    if np.any(temperatures >= T_H):
        raise ValueError("Invalid refrigeration temperature range.")
    cop = (eta_COP * temperatures / (T_H - temperatures))
    electrical_power = cooling / cop
    energy = cumulative_trapezoid(electrical_power, time_seconds, initial=0) / 3.6e6
    initial_mass = float(result["m_l0"])
    final_mass = float(liquid_mass[-1])
    retention = (100 * final_mass / initial_mass)
    valve_day = float(result["t_open_days"])
    if (not np.isfinite(valve_day) or valve_day > time_seconds[-1] / 86400):
        valve_day = np.nan

    return {
        "Propellant": fluid,
        "Initial liquid mass (kg)":
            initial_mass,
        "Final liquid mass (kg)":
            final_mass,
        "Retention (%)":
            retention,
        "Liquid loss (kg)":
            initial_mass - final_mass,
        "Vented mass (kg)":
            float(np.asarray(
                result["m_vented"]
            )[-1])
            if np.ndim(result["m_vented"]) > 0
            else float(result["m_vented"]),
        "Final pressure (kPa)":
            float(pressure[-1] / 1000),
        "Maximum pressure (kPa)":
            float(np.max(pressure) / 1000),
        "Final temperature (K)":
            float(temperatures[-1]),
        "Heat input (W)":
            heat_input,
        "Cooling capacity (W)":
            cooling,
        "Peak electrical power (W)":
            float(np.max(electrical_power)),
        "Electrical energy (kWh)":
            float(energy[-1]),
        "Valve opening day":
            valve_day,
        "Simulated duration (days)":
            float(time_seconds[-1] / 86400),
        "Mass residual (kg)":
            float(result["mass_error"]),
        "Energy residual (J)":
            float(result["energy_error"]),
        "Volume residual (m³)":
            float(result["volume_error"]),
        "Depleted":
            bool(result["depleted"]),
        "Pressure violation":
            bool(result["pressure_violation"]),
        "Status":
            "Liquid depleted"
            if result["depleted"]
            else "Completed"
    }

# PARAMETRIC SWEEP
@st.cache_data(show_spinner=False)
def run_investigation(
        investigation,
        fluids,
        values,
        duration,
        volume,
        fill_fraction,
        heat_input,
        relief_pressure,
        cooling_fraction):
    rows = []
    errors = []
    for fluid in fluids:

        for value in values:

            V = volume
            fill = fill_fraction
            Q = heat_input
            P = relief_pressure
            cooling = cooling_fraction

            if investigation.startswith("2."):
                Q = float(value)
            elif investigation.startswith("3."):
                V = float(value)
                # Spherical surface area
                area = ((36 * math.pi * V**2)**(1 / 3))
                Q = (heat_input * area / A_BASELINE)
            elif investigation.startswith("4."):
                fill = float(value) / 100
            elif investigation.startswith("5."):
                P = float(value) * 1000
            elif investigation.startswith("6."):
                cooling = float(value) / 100
            try:

                result = calculate_case(
                    fluid=fluid,
                    volume=V,
                    fill_fraction=fill,
                    heat_input=Q,
                    relief_pressure=P,
                    duration=duration,
                    cooling_fraction=cooling
                )
                result["Parameter"] = (fluid if investigation.startswith("1.") else float(value))
                result["Tank volume (m³)"] = V
                result["Initial fill (%)"] = (fill * 100)
                result["Relief pressure (kPa)"] = (P / 1000)
                result["Cooling fraction (%)"] = (cooling * 100)
                rows.append(result)
            except Exception as error:

                errors.append({"Propellant": fluid,  "Parameter": value,  "Reason": str(error)})
    return (pd.DataFrame(rows), pd.DataFrame(errors))
# PLOT GENERATION

def investigation_plot(data, investigation, ylabel, title, limit=None):
    fig = go.Figure()
    categorical = investigation.startswith("1.")
    for fluid in FLUIDS:

        subset = data[data["Propellant"] == fluid].copy()
        if subset.empty:

            continue

        if categorical:

            fig.add_trace(go.Bar(
                x=[FLUID_LABELS[fluid]],
                y=subset[ylabel],
                name=fluid,
                marker_color=COLORS[fluid],
                hovertemplate=(
                    "%{y:.3f}<extra></extra>"
                )
            ))
        else:

            subset = subset.sort_values("Parameter")
            fig.add_trace(go.Scatter(
                x=subset["Parameter"],
                y=subset[ylabel],
                name=fluid,
                mode="lines+markers",
                line=dict(
                    color=COLORS[fluid],
                    width=2.5
                ),
                marker=dict(size=7),
                connectgaps=False
            ))
    if limit is not None:

        fig.add_hline(
            y=limit,
            line_dash="dash",
            line_color="#e74c3c"
        )
    fig.update_layout(
        title=title,
        xaxis_title=(
            INVESTIGATIONS[investigation]["xlabel"]
        ),
        yaxis_title=ylabel,
        height=360,
        hovermode=(
            "closest"
            if categorical
            else "x unified"
        ),
        margin=dict(
            l=20,
            r=20,
            t=55,
            b=30
        ),
        legend=dict(
            orientation="h",
            y=-0.25
        )
    )

    return fig

# MAIN INVESTIGATION INTERFACE

def render_investigations_lab():
    st.title("Engineering Investigations Laboratory")
    st.write(
        "Conduct controlled thermodynamic experiments "
        "to determine how spacecraft design parameters "
        "affect cryogenic propellant storage."
    )
    investigation = st.selectbox(
        "Select an engineering investigation",
        list(INVESTIGATIONS.keys()) + [
            "7. Automatic Cooling Control",
            "8. Spacecraft Mission Optimization"
        ]
    )

    # INVESTIGATIONS 7 AND 8

    if investigation.startswith("7."):
        st.header("Automatic Cooling Control")
        st.write(
            "Compare passive storage, constant "
            "refrigeration, PI temperature control "
            "and PI pressure control under changing "
            "thermal conditions."
        )
        st.info("Use the Dynamic Thermal Management " "module to conduct this investigation.")
        st.markdown("""
**Suggested experimental procedure**

1. Select the same propellant and tank geometry.
2. Apply a sinusoidal thermal disturbance.
3. Run each of the four control strategies.
4. Compare temperature, pressure, liquid retention
   and electrical energy consumption.
5. Repeat with a step thermal disturbance.
6. Investigate the effect of controller gains.
        """)
        return

    if investigation.startswith("8."):
        st.header("Spacecraft Mission Optimization")
        st.write(
            "Investigate how electrical power allocation "
            "and spacecraft design affect usable "
            "propellant inventory."
        )
        st.info("Use Mission Mode to conduct this " "investigation.")
        st.markdown("""
**Suggested experimental procedure**

1. Select Mission 6: Power System Failure.
2. Run the automatic reference allocation.
3. Repeat using manual power allocation.
4. Compare final usable propellant and energy.
5. Investigate alternative tank sizing in Mission 5.
6. Investigate insulation performance in Mission 7.
        """)
        st.subheader("Previously Observed Power Failure Results")
        reference = pd.DataFrame({
            "Strategy": [
                "Automatic allocation",
                "Manual fuel prioritization"
            ],
            "Usable retention (%)": [
                60.68,
                83.36
            ],
            "Usable propellant (kg)": [
                504.15,
                692.52
            ],
            "Electrical energy (kWh)": [
                351.85,
                561.60
            ]
        })
        st.dataframe(reference, hide_index=True, use_container_width=True)
        st.caption("These are recorded results from the " "previous Mission 6 tests, not a new " "simulation.")
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=reference["Strategy"],
            y=reference["Usable retention (%)"],
            marker_color=[
                "#3498db",
                "#2ecc71"
            ],
            text=[
                "60.68%",
                "83.36%"
            ],
            textposition="outside"
        ))
        fig.add_hline(
            y=70,
            line_dash="dash",
            line_color="#e74c3c",
            annotation_text="Mission requirement"
        )
        fig.update_layout(
            title="Power Allocation Strategy Comparison",
            yaxis_title="Usable retention (%)",
            yaxis_range=[0, 100],
            height=400
        )
        st.plotly_chart(fig, use_container_width=True)
        st.success(
            "Manual power allocation improved usable "
            "propellant retention by 22.68 percentage "
            "points and preserved an additional "
            "188.37 kg of usable propellant."
        )
        return

    # INVESTIGATION DESCRIPTION
    definition = INVESTIGATIONS[investigation]
    st.info(definition["description"])
    st.header("Experimental Configuration")
    st.caption(
        "The selected independent variable is varied "
        "while other experimental conditions remain fixed."
    )

    # EXPERIMENTAL CONTROLS

    with st.form("investigation_configuration"):
        c1, c2 = st.columns(2)
        with c1:

            fluids = st.multiselect("Propellants",  FLUIDS,  default=FLUIDS)
            duration = st.number_input("Storage duration (days)",  min_value=1,  max_value=90,  value=30)
            volume = st.number_input(
                "Baseline tank volume (m³)",
                min_value=0.1,
                max_value=20.0,
                value=float(V_BASELINE),
                format="%.3f",
                disabled=investigation.startswith("3.")
            )
            fill_fraction = st.slider(
                "Initial liquid fill (%)",
                min_value=25,
                max_value=95,
                value=80,
                disabled=investigation.startswith("4.")
            ) / 100

        with c2:

            heat_input = st.number_input(
                "Baseline incoming heat (W)",
                min_value=0.0,
                max_value=100.0,
                value=float(Q_BASELINE),
                format="%.3f",
                disabled=investigation.startswith("2.")
            )
            relief_pressure = st.number_input(
                "Pressure relief setting (kPa)",
                min_value=125,
                max_value=325,
                value=int(P_relief / 1000),
                step=5,
                disabled=investigation.startswith("5.")
            ) * 1000
            cooling_fraction = st.slider(
                "Cooling fraction (%)",
                min_value=0,
                max_value=100,
                value=0,
                disabled=investigation.startswith("6.")
            ) / 100
        st.subheader("Independent Variable")
        if investigation.startswith("1."):
            values = [0]
            st.write("Compare the selected propellants " "under identical prescribed conditions.")
        elif investigation.startswith("2."):
            default_values = (f"2, 5, {Q_BASELINE:.3f}, 25, 50")
        elif investigation.startswith("3."):
            default_values = (f"0.5, 1, {V_BASELINE:.6f}, 2, 5")
            st.caption("Heat leakage scales with spherical " "surface area at constant effective " "heat flux.")
        elif investigation.startswith("4."):
            default_values = ("25, 50, 65, 80, 90, 95")
        elif investigation.startswith("5."):
            default_values = ("150, 200, 250, 300, 325")
        elif investigation.startswith("6."):
            default_values = ("0, 25, 50, 75, 90, 100")
        if not investigation.startswith("1."):
            sweep_text = st.text_input(
                definition["xlabel"],
                value=default_values,
                key=f"sweep_{investigation}",
                help=(
                    "Enter comma-separated "
                    "experimental values."
                )
            )
        submitted = st.form_submit_button(
            "Run Engineering Investigation",
            type="primary",
            use_container_width=True
        )

    # RUN SIMULATION

    if submitted:

        st.session_state.pop("investigation_results", None)
        try:

            if not fluids:

                raise ValueError("Select at least one propellant.")
            if not investigation.startswith("1."):
                values = sorted(set(float(value.strip())  for value in sweep_text.split(",")  if value.strip()))
            if not values:

                raise ValueError("Enter at least one sweep value.")
            if len(values) > 30:
                raise ValueError("Use no more than 30 sweep values.")
            if not np.all(np.isfinite(values)):
                raise ValueError("All sweep values must be finite.")
            if investigation.startswith("2."):
                if min(values) < 0:
                    raise ValueError("Heat input cannot be negative.")
            elif investigation.startswith("3."):
                if min(values) <= 0:
                    raise ValueError("Tank volume must be positive.")
            elif investigation.startswith("4."):
                if (min(values) <= 0 or max(values) >= 100):
                    raise ValueError("Fill must be between 0 and 100%.")
            elif investigation.startswith("5."):
                if (min(values) * 1000 <= P0 or max(values) * 1000 >= P_max):
                    raise ValueError(
                        "Relief pressure must exceed "
                        "initial pressure and remain "
                        "below the allowable limit."
                    )
            elif investigation.startswith("6."):
                if (min(values) < 0 or max(values) > 100):
                    raise ValueError("Cooling fraction must be " "between 0 and 100%.")
            with st.spinner("Conducting thermodynamic experiments..."):
                data, errors = run_investigation(
                    investigation,
                    tuple(fluids),
                    tuple(values),
                    duration,
                    volume,
                    fill_fraction,
                    heat_input,
                    relief_pressure,
                    cooling_fraction
                )
            st.session_state[
                "investigation_results"
] = {"investigation": investigation,  "data": data,  "errors": errors,  "duration": duration}
        except Exception as error:

            st.error(f"Investigation failed: {error}")
    # LOAD RESULTS
    saved = st.session_state.get("investigation_results")
    if (saved is None or saved["investigation"] != investigation):
        st.info("Configure the experiment and run the " "investigation to display results.")
        return
    data = saved["data"]
    errors = saved["errors"]
    # MODEL LIMITATIONS

    if not errors.empty:

        st.warning(f"{len(errors)} cases could not be " "evaluated within the current model.")
        with st.expander("Unsupported simulation cases"):
            st.dataframe(errors, hide_index=True, use_container_width=True)
            st.caption(
                "Unsupported cases are excluded from "
                "the numerical results rather than "
                "assigned artificial values."
            )

    if data.empty:

        st.error("No valid simulation cases were produced.")
        return

    # EXPERIMENTAL SUMMARY
    st.divider()
    st.header("Experimental Results")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Valid simulation cases", len(data))
    c2.metric("Propellants investigated", data["Propellant"].nunique())
    c3.metric("Highest retention", f"{data['Retention (%)'].max():.2f}%")
    c4.metric("Liquid depletion cases", int(data["Depleted"].sum()))
    st.caption(
        f"Requested storage duration: "
        f"{saved['duration']} days. "
        "Cases reaching liquid depletion terminate "
        "at the depletion time."
    )

    # RESULTS PLOTS
    plot_definitions = [
        (
            "Retention (%)",
            "Usable Liquid Retention",
            None
        ),
        (
            "Final liquid mass (kg)",
            "Remaining Liquid Propellant",
            None
        ),
        (
            "Vented mass (kg)",
            "Cumulative Propellant Venting",
            None
        ),
        (
            "Final pressure (kPa)",
            "Final Tank Pressure",
            P_max / 1000
        ),
        (
            "Final temperature (K)",
            "Final Tank Temperature",
            None
        ),
        (
            "Valve opening day",
            "Pressure Relief Activation Time",
            None
        ),
        (
            "Electrical energy (kWh)",
            "Electrical Energy Consumption",
            None
        ),
        (
            "Peak electrical power (W)",
            "Peak Refrigeration Power",
            None
        )
    ]
    c1, c2 = st.columns(2)
    for i, definition_plot in enumerate(plot_definitions):
        ylabel, title, limit = definition_plot
        fig = investigation_plot(data,  investigation,  ylabel,  title,  limit)
        with c1 if i % 2 == 0 else c2:

            st.plotly_chart(fig,  use_container_width=True,  key=f"investigation_plot_{i}")
    st.caption(
        "A missing valve opening time indicates "
        "that relief activation did not occur within "
        "the simulated interval."
    )

    # COOLING TRADE-OFF

    if investigation.startswith("6."):
        st.subheader("Propellant Retention versus Energy")
        fig = go.Figure()
        for fluid in FLUIDS:

            subset = data[data["Propellant"] == fluid].sort_values("Electrical energy (kWh)")
            if subset.empty:

                continue
            fig.add_trace(go.Scatter(
                x=subset[
                    "Electrical energy (kWh)"
                ],
                y=subset[
                    "Retention (%)"
                ],
                mode="lines+markers",
                name=fluid,
                line=dict(
                    color=COLORS[fluid],
                    width=3
                ),
                text=subset[
                    "Cooling fraction (%)"
                ],
                hovertemplate=(
                    "Energy: %{x:.2f} kWh<br>"
                    "Retention: %{y:.2f}%<br>"
                    "Cooling fraction: %{text}%"
                    "<extra></extra>"
                )
            ))
        fig.update_layout(
            xaxis_title="Electrical energy (kWh)",
            yaxis_title="Liquid retention (%)",
            height=450
        )
        st.plotly_chart(fig, use_container_width=True)
    # NUMERICAL RESULTS TABLE
    st.header("Numerical Results")
    display_columns = [
        "Propellant",
        "Parameter",
        "Initial liquid mass (kg)",
        "Final liquid mass (kg)",
        "Retention (%)",
        "Vented mass (kg)",
        "Final pressure (kPa)",
        "Valve opening day",
        "Electrical energy (kWh)",
        "Status"
    ]
    st.dataframe(data[display_columns].round(4),  hide_index=True,  use_container_width=True)
    # ENGINEERING INTERPRETATION
    st.header("Engineering Interpretation")
    st.write(INVESTIGATIONS[investigation]["conclusion"])
    best_index = data["Retention (%)"].idxmax()
    best = data.loc[best_index]
    st.write(f"**Highest observed retention:** " f"{best['Retention (%)']:.2f}% " f"for {best['Propellant']}.")
    if not investigation.startswith("1."):
        st.write(f"**Corresponding independent variable:** " f"{best['Parameter']:.3f}.")
    st.caption(
        "The highest-retention case is not necessarily "
        "the optimal spacecraft design. Electrical "
        "energy, absolute propellant inventory, tank "
        "volume and structural constraints must also "
        "be considered."
    )

    # NUMERICAL VALIDATION

    with st.expander("Numerical Conservation Validation"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Maximum mass residual",  f"{data['Mass residual (kg)'].abs().max():.3e} kg")
        c2.metric("Maximum energy residual",  f"{data['Energy residual (J)'].abs().max():.3e} J")
        c3.metric("Maximum volume residual",  f"{data['Volume residual (m³)'].abs().max():.3e} m³")
        violations = int(data["Pressure violation"].sum())
        if violations == 0:

            st.success("No pressure relief violations " "were detected in the valid cases.")
        else:

            st.error(f"{violations} cases exceeded " "their pressure relief settings.")
        st.latex(r"\frac{dU}{dt}=" r"\dot Q_{in}-\dot Q_{cool}" r"-\dot m_{vent}h_v")
        st.latex(r"V=\frac{m_l}{\rho_l}" r"+\frac{m_v}{\rho_v}")
        st.latex(r"COP_{actual}=" r"\eta_{COP}" r"\frac{T_c}{T_H-T_c}")
        st.latex(r"E_{elec}=" r"\int_0^{t_f}" r"\frac{\dot Q_{cool}}{COP_{actual}}dt")
    # DATA EXPORT
    st.divider()
    st.subheader("Export Investigation Data")
    st.download_button(
        "Download Complete Investigation Results",
        data=data.to_csv(index=False),
        file_name="engineering_investigation.csv",
        mime="text/csv",
        use_container_width=True
    )

    if not errors.empty:

        st.download_button(
            "Download Unsupported Cases",
            data=errors.to_csv(index=False),
            file_name="unsupported_cases.csv",
            mime="text/csv"
        )
    st.caption(
        "Model assumptions: rigid spherical tanks, "
        "homogeneous thermodynamic equilibrium, "
        "pure cryogenic fluids, prescribed heat "
        "leakage, idealized pressure relief and "
        "fractional-Carnot refrigeration."
    )
