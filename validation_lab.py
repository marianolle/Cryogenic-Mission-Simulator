#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Experimental comparison displays and error metrics.

Author: Maria Nolle
"""
import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go

# EXPERIMENTAL CRYOCOOLER DATA
# NASA/TM-2004-213390
T_COLD = 75.0
T_HOT = 311.0
Q_COOL_EXPERIMENTAL = 6.8
W_EXPERIMENTAL = 150.0
COP_EXPERIMENTAL = (Q_COOL_EXPERIMENTAL / W_EXPERIMENTAL)
COP_CARNOT = (T_COLD / (T_HOT - T_COLD))
ETA_EXPERIMENTAL = (COP_EXPERIMENTAL / COP_CARNOT)
# EXPERIMENTAL TANK PRESSURIZATION DATA
# NASA/TP-2017-219389
TEST_NAMES = [
    "Test 2: Passive",
    "Test 4: Active high power",
    "Test 5: Active low power",
    "Test 6: Active mixing",
    "Test 7: Active 213 W",
    "Test 9: Active low fill"
]
MEASURED = np.array([36.2, -5.3, 0.7, 2.3, -6.5, -7.4])
NASA_MODEL = np.array([5.1, -5.9, 1.1, 2.8, -5.6, -7.9])
ORIGINAL_MODEL = np.array([5.5901, -6.4940, 1.2182, 3.0188, -6.1579, -8.6415])
WALL_MODEL = np.array([5.3643, -6.2337, 1.1691, 2.8971, -5.9109, -7.8729])
# ERROR CALCULATIONS

def rmse(predicted, measured):
    return np.sqrt(np.mean((predicted - measured)**2))
def mae(predicted, measured):
    return np.mean(np.abs(predicted - measured))
def percentage_error(predicted, measured):
    return (100 * np.abs(predicted - measured) / np.abs(measured))
# VALIDATION A
# CRYOCOOLER PERFORMANCE

def render_cryocooler_validation():
    st.header("Validation A: Cryocooler Performance")
    st.caption("NASA/TM-2004-213390 — Advanced Development " "Zero Boil-Off Cryogenic Propellant Storage Test")
    st.write(
        "This investigation evaluates the fractional-"
        "Carnot refrigeration model against published "
        "cryocooler operating measurements."
    )

    # EXPERIMENTAL CONDITIONS
    st.subheader("Experimental Operating Conditions")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cold-side temperature", f"{T_COLD:.1f} K")
    c2.metric("Heat rejection temperature", f"{T_HOT:.1f} K")
    c3.metric("Refrigeration capacity", f"{Q_COOL_EXPERIMENTAL:.1f} W")
    c4.metric("Measured electrical power", f"{W_EXPERIMENTAL:.1f} W")
    # INTERACTIVE MODEL PARAMETER
    st.subheader("Refrigeration Model Calibration")
    calibrated = st.checkbox(
        "Use experimentally inferred Carnot efficiency",
        value=False,
        key="validation_calibrated"
    )

    if calibrated:

        efficiency = ETA_EXPERIMENTAL
        st.info(f"Experimentally inferred efficiency: " f"{efficiency * 100:.4f}% of Carnot COP.")
    else:

        efficiency = st.slider(
            "Fraction of ideal Carnot COP (%)",
            min_value=5.0,
            max_value=40.0,
            value=20.0,
            step=0.1,
            key="validation_efficiency"
        ) / 100

    # MODEL PREDICTIONS
    cop_model = (efficiency * COP_CARNOT)
    W_model = (Q_COOL_EXPERIMENTAL / cop_model)
    Q_reject = (Q_COOL_EXPERIMENTAL + W_model)
    S_gen = (Q_reject / T_HOT - Q_COOL_EXPERIMENTAL / T_COLD)
    cop_error = percentage_error(cop_model, COP_EXPERIMENTAL)
    power_error = percentage_error(W_model, W_EXPERIMENTAL)
    st.subheader("Model Performance")
    c1, c2, c3 = st.columns(3)
    c1.metric("Experimental COP", f"{COP_EXPERIMENTAL:.6f}")
    c2.metric("Predicted COP", f"{cop_model:.6f}")
    c3.metric("Absolute COP error", f"{cop_error:.2f}%")
    c1, c2, c3 = st.columns(3)
    c1.metric("Measured electrical power", f"{W_EXPERIMENTAL:.2f} W")
    c2.metric("Predicted electrical power", f"{W_model:.2f} W")
    c3.metric("Absolute power error", f"{power_error:.2f}%")
    # EXPERIMENTAL COMPARISON GRAPHS
    c1, c2 = st.columns(2)
    with c1:

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=[
                "NASA experiment",
                "Simulation model"
            ],
            y=[
                COP_EXPERIMENTAL,
                cop_model
            ],
            marker_color=[
                "#3498db",
                "#e67e22"
            ],
            text=[
                f"{COP_EXPERIMENTAL:.5f}",
                f"{cop_model:.5f}"
            ],
            textposition="outside"
        ))
        fig.update_layout(
            title="Coefficient of Performance",
            yaxis_title="COP",
            height=380,
            yaxis_range=[
                0,
                1.25 * max(
                    COP_EXPERIMENTAL,
                    cop_model
                )
            ]
        )
        st.plotly_chart(fig, use_container_width=True)
    with c2:

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=[
                "NASA experiment",
                "Simulation model"
            ],
            y=[
                W_EXPERIMENTAL,
                W_model
            ],
            marker_color=[
                "#3498db",
                "#e67e22"
            ],
            text=[
                f"{W_EXPERIMENTAL:.2f}",
                f"{W_model:.2f}"
            ],
            textposition="outside"
        ))
        fig.update_layout(
            title="Electrical Power Consumption",
            yaxis_title="Electrical power (W)",
            height=380,
            yaxis_range=[
                0,
                1.25 * max(
                    W_EXPERIMENTAL,
                    W_model
                )
            ]
        )
        st.plotly_chart(fig, use_container_width=True)
    # EFFICIENCY SENSITIVITY
    st.subheader("Cryocooler Efficiency Sensitivity")
    efficiency_range = np.linspace(0.05, 0.40, 300)
    cop_range = (efficiency_range * COP_CARNOT)
    power_range = (Q_COOL_EXPERIMENTAL / cop_range)
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=efficiency_range * 100,
        y=power_range,
        mode="lines",
        name="Fractional-Carnot model",
        line=dict(
            color="#3498db",
            width=3
        )
    ))
    fig.add_hline(
        y=W_EXPERIMENTAL,
        line_dash="dash",
        line_color="#2ecc71",
        annotation_text="Experimental power"
    )
    fig.add_vline(
        x=ETA_EXPERIMENTAL * 100,
        line_dash="dot",
        line_color="#2ecc71",
        annotation_text="Inferred efficiency"
    )
    fig.add_trace(go.Scatter(
        x=[efficiency * 100],
        y=[W_model],
        mode="markers",
        name="Selected model",
        marker=dict(
            size=12,
            color="#e67e22"
        )
    ))
    fig.update_layout(
        title="Electrical Power versus Carnot Efficiency",
        xaxis_title="Carnot efficiency (%)",
        yaxis_title="Electrical power (W)",
        height=430,
        hovermode="x unified"
    )
    st.plotly_chart(fig, use_container_width=True)
    # SECOND LAW CHECK
    st.subheader("Thermodynamic Consistency")
    c1, c2, c3 = st.columns(3)
    c1.metric("Ideal Carnot COP", f"{COP_CARNOT:.6f}")
    c2.metric("Heat rejection", f"{Q_reject:.3f} W")
    c3.metric("Entropy generation", f"{S_gen:.6f} W/K")
    if S_gen >= -1e-10:

        st.success("The refrigeration model satisfies " "the second law of thermodynamics.")
    else:

        st.error("Negative entropy generation detected.")
    st.latex(r"COP_{Carnot}=" r"\frac{T_c}{T_h-T_c}")
    st.latex(r"COP_{actual}=" r"\eta_{COP}COP_{Carnot}")
    st.latex(r"\dot W_{elec}=" r"\frac{\dot Q_c}{COP_{actual}}")
    st.latex(r"\dot S_{gen}=" r"\frac{\dot Q_h}{T_h}" r"-\frac{\dot Q_c}{T_c}" r"\geq 0")
    # ENGINEERING INTERPRETATION
    st.subheader("Engineering Interpretation")
    st.write(
        "The experimental cryocooler operates at "
        f"approximately {ETA_EXPERIMENTAL * 100:.2f}% "
        "of the ideal Carnot COP at the reported "
        "operating condition."
    )
    st.write(
        "The spacecraft simulation uses a baseline "
        "efficiency of 20% of Carnot COP. This is an "
        "adjustable engineering assumption rather "
        "than a universal cryocooler performance value."
    )
    st.warning(
        "Matching the measured operating point by "
        "adjusting efficiency is calibration, not "
        "independent experimental validation. Actual "
        "cryocooler performance varies with temperature, "
        "cooling load and hardware configuration."
    )

    # EXPORT
    export = pd.DataFrame([{
        "Cold temperature (K)": T_COLD,
        "Hot temperature (K)": T_HOT,
        "Cooling capacity (W)": Q_COOL_EXPERIMENTAL,
        "Experimental COP": COP_EXPERIMENTAL,
        "Predicted COP": cop_model,
        "Carnot COP": COP_CARNOT,
        "Selected Carnot efficiency (%)":
            efficiency * 100,
        "Inferred Carnot efficiency (%)":
            ETA_EXPERIMENTAL * 100,
        "Experimental power (W)": W_EXPERIMENTAL,
        "Predicted power (W)": W_model,
        "COP error (%)": cop_error,
        "Power error (%)": power_error,
        "Entropy generation (W/K)": S_gen
    }])
    st.download_button(
        "Download Cryocooler Validation Results",
        data=export.to_csv(index=False),
        file_name="cryocooler_validation.csv",
        mime="text/csv",
        use_container_width=True
    )

# VALIDATION B
# TANK PRESSURIZATION

def render_tank_validation():
    st.header("Validation B: Tank Pressurization")
    st.caption("NASA/TP-2017-219389 — " "Liquid Nitrogen Zero Boiloff Testing")
    st.write(
        "Compare previously calculated tank pressure "
        "changes against six published experimental "
        "cases, including passive pressurization and "
        "active refrigeration."
    )
    st.info(
        "The pressure predictions on this page are "
        "stored results from the experimental validation "
        "study. Error statistics are recalculated "
        "interactively, but the tank simulations are "
        "not rerun on this page."
    )

    # MODEL SELECTION
    selected_models = st.multiselect(
        "Select models to compare",
        [
            "NASA model",
            "Original equilibrium model",
            "Tank wall thermal mass model"
        ],
        default=[
            "NASA model",
            "Original equilibrium model",
            "Tank wall thermal mass model"
        ]
    )
    models = {
        "NASA model": NASA_MODEL,
        "Original equilibrium model": ORIGINAL_MODEL,
        "Tank wall thermal mass model": WALL_MODEL
    }
    colors = {
        "NASA model": "#7f8c8d",
        "Original equilibrium model": "#e67e22",
        "Tank wall thermal mass model": "#2ecc71"
    }

    # PRESSURE CHANGE COMPARISON
    st.subheader("Measured and Predicted Pressure Changes")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=TEST_NAMES,
        y=MEASURED,
        name="NASA experiment",
        marker_color="#3498db"
    ))
    for name in selected_models:

        fig.add_trace(go.Bar(x=TEST_NAMES, y=models[name], name=name, marker_color=colors[name]))
    fig.add_hline(
        y=0,
        line_color="#7f8c8d"
    )
    fig.update_layout(
        title="Experimental Pressure Change Comparison",
        yaxis_title="Pressure change (kPa)",
        barmode="group",
        height=500,
        legend=dict(
            orientation="h",
            y=-0.3
        )
    )
    st.plotly_chart(fig, use_container_width=True)
    # ACTIVE CASE COMPARISON
    st.subheader("Active Refrigeration Cases")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=TEST_NAMES[1:],
        y=MEASURED[1:],
        name="NASA experiment",
        marker_color="#3498db"
    ))
    for name in selected_models:

        fig.add_trace(go.Bar(x=TEST_NAMES[1:], y=models[name][1:], name=name, marker_color=colors[name]))
    fig.update_layout(
        title="Active Cooling Pressure Change Comparison",
        yaxis_title="Pressure change (kPa)",
        barmode="group",
        height=450
    )
    st.plotly_chart(fig, use_container_width=True)
    # ERROR ANALYSIS
    st.header("Quantitative Error Analysis")
    analysis_scope = st.radio(
        "Cases included in error statistics",
        [
            "Active refrigeration cases only",
            "All experimental cases",
            "Passive case only"
        ],
        horizontal=True
    )

    if analysis_scope == "Active refrigeration cases only":

        indices = np.arange(1, len(MEASURED))
    elif analysis_scope == "Passive case only":

        indices = np.array([0])
    else:

        indices = np.arange(len(MEASURED))
    measured_subset = MEASURED[indices]
    rows = []
    for name, predictions in models.items():
        predicted_subset = predictions[indices]
        rows.append({
            "Model": name,
            "RMSE (kPa)": rmse(
                predicted_subset,
                measured_subset
            ),
            "MAE (kPa)": mae(
                predicted_subset,
                measured_subset
            ),
            "Maximum absolute error (kPa)":
                np.max(
                    np.abs(
                        predicted_subset
                        - measured_subset
                    )
                ),
            "Mean bias (kPa)":
                np.mean(
                    predicted_subset
                    - measured_subset
                )
        })
    error_table = pd.DataFrame(rows)
    original_rmse = rmse(ORIGINAL_MODEL[indices], measured_subset)
    wall_rmse = rmse(WALL_MODEL[indices], measured_subset)
    improvement = (100 * (original_rmse - wall_rmse) / original_rmse)
    c1, c2, c3 = st.columns(3)
    c1.metric("Original model RMSE", f"{original_rmse:.3f} kPa")
    c2.metric("Wall model RMSE", f"{wall_rmse:.3f} kPa")
    c3.metric("RMSE reduction", f"{improvement:.2f}%")
    st.dataframe(error_table.round(4), hide_index=True, use_container_width=True)
    # RMSE COMPARISON
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=error_table["Model"],
        y=error_table["RMSE (kPa)"],
        marker_color=[
            "#7f8c8d",
            "#e67e22",
            "#2ecc71"
        ],
        text=[
            f"{value:.3f}"
            for value in error_table["RMSE (kPa)"]
        ],
        textposition="outside"
    ))
    fig.update_layout(
        title=f"RMSE Comparison — {analysis_scope}",
        yaxis_title="RMSE (kPa)",
        height=400,
        yaxis_range=[
            0,
            1.25 * error_table["RMSE (kPa)"].max()
        ]
    )
    st.plotly_chart(fig, use_container_width=True)
    # PARITY PLOT
    st.subheader("Experimental Agreement")
    fig = go.Figure()
    all_values = np.concatenate([MEASURED[indices]] + [models[name][indices] for name in selected_models])
    lower = float(np.min(all_values)) - 1
    upper = float(np.max(all_values)) + 1
    fig.add_trace(go.Scatter(
        x=[lower, upper],
        y=[lower, upper],
        mode="lines",
        name="Perfect agreement",
        line=dict(
            color="#7f8c8d",
            dash="dash"
        )
    ))
    for name in selected_models:

        fig.add_trace(go.Scatter(
            x=MEASURED[indices],
            y=models[name][indices],
            mode="markers",
            name=name,
            text=[
                TEST_NAMES[i]
                for i in indices
            ],
            marker=dict(
                size=11,
                color=colors[name]
            ),
            hovertemplate=(
                "%{text}<br>"
                "Measured: %{x:.3f} kPa<br>"
                "Predicted: %{y:.3f} kPa"
                "<extra></extra>"
            )
        ))
    fig.update_layout(
        title="Predicted versus Measured Pressure Change",
        xaxis_title="Experimental pressure change (kPa)",
        yaxis_title="Predicted pressure change (kPa)",
        height=500,
        xaxis=dict(
            range=[lower, upper]
        ),
        yaxis=dict(
            range=[lower, upper],
            scaleanchor="x",
            scaleratio=1
        )
    )
    st.plotly_chart(fig, use_container_width=True)
    # CASE-BY-CASE RESIDUALS
    st.subheader("Model Prediction Residuals")
    fig = go.Figure()
    for name in selected_models:

        fig.add_trace(go.Bar(
            x=[
                TEST_NAMES[i]
                for i in indices
            ],
            y=(
                models[name][indices]
                - measured_subset
            ),
            name=name,
            marker_color=colors[name]
        ))
    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="#7f8c8d"
    )
    fig.update_layout(
        title="Predicted Minus Measured Pressure Change",
        yaxis_title="Pressure residual (kPa)",
        barmode="group",
        height=420
    )
    st.plotly_chart(fig, use_container_width=True)
    # COMPLETE RESULTS TABLE
    st.subheader("Experimental Results Table")
    results = pd.DataFrame({
        "Test": TEST_NAMES,
        "Measured pressure change (kPa)": MEASURED,
        "NASA model (kPa)": NASA_MODEL,
        "Original model (kPa)": ORIGINAL_MODEL,
        "Wall model (kPa)": WALL_MODEL,
        "Original absolute error (kPa)":
            np.abs(ORIGINAL_MODEL - MEASURED),
        "Wall absolute error (kPa)":
            np.abs(WALL_MODEL - MEASURED)
    })
    st.dataframe(results.round(4), hide_index=True, use_container_width=True)
    # PASSIVE PRESSURIZATION LIMITATION
    st.header("Physical Model Limitations")
    passive_error_original = percentage_error(ORIGINAL_MODEL[0], MEASURED[0])
    passive_error_wall = percentage_error(WALL_MODEL[0], MEASURED[0])
    c1, c2, c3 = st.columns(3)
    c1.metric("Measured passive pressure rise", f"{MEASURED[0]:.2f} kPa")
    c2.metric("Original model prediction", f"{ORIGINAL_MODEL[0]:.2f} kPa")
    c3.metric("Wall model prediction", f"{WALL_MODEL[0]:.2f} kPa")
    st.warning(
        "Both homogeneous equilibrium models "
        "substantially underpredict passive tank "
        "pressurization in the experimental case."
    )
    st.write(
        f"The original model has an absolute passive "
        f"pressure-change error of "
        f"{passive_error_original:.2f}%, while the "
        f"wall model has an error of "
        f"{passive_error_wall:.2f}%."
    )
    st.write(
        "Thermal stratification allows different "
        "regions of the liquid and vapor to reach "
        "different temperatures. The homogeneous "
        "equilibrium assumption does not resolve "
        "these spatial temperature gradients."
    )
    st.write(
        "Including tank wall thermal mass improves "
        "the representation of stored thermal energy, "
        "but does not resolve thermal stratification."
    )

    # THERMODYNAMIC MODEL EQUATIONS

    with st.expander("Thermodynamic Model and Error Equations"):
        st.write("Original homogeneous equilibrium model:")
        st.latex(r"U_{fluid}=m_lu_l+m_vu_v")
        st.write("Model incorporating tank wall thermal mass:")
        st.latex(r"U_{total}=U_{fluid}+U_{wall}")
        st.latex(r"\Delta U_{wall}" r"\approx m_{wall}c_{p,wall}\Delta T")
        st.write("The wall model uses a simplified " "lumped thermal capacitance.")
        st.write("Root mean square error:")
        st.latex(r"RMSE=\sqrt{" r"\frac{1}{N}" r"\sum_{i=1}^{N}" r"(\Delta P_{pred,i}" r"-\Delta P_{exp,i})^2}")
        st.write("Mean absolute error:")
        st.latex(r"MAE=\frac{1}{N}" r"\sum_{i=1}^{N}" r"|\Delta P_{pred,i}" r"-\Delta P_{exp,i}|")
    # ENGINEERING CONCLUSIONS
    st.subheader("Engineering Conclusions")
    active_original = rmse(ORIGINAL_MODEL[1:], MEASURED[1:])
    active_wall = rmse(WALL_MODEL[1:], MEASURED[1:])
    active_improvement = (100 * (active_original - active_wall) / active_original)
    st.write(
        "For the five active refrigeration cases, "
        "incorporating tank wall thermal mass reduces "
        f"RMSE from {active_original:.3f} kPa "
        f"to {active_wall:.3f} kPa, corresponding "
        f"to a {active_improvement:.2f}% reduction."
    )
    st.write(
        "The results support the use of a simplified "
        "equilibrium model for educational comparisons "
        "under well-mixed conditions. However, the "
        "passive pressurization discrepancy demonstrates "
        "that additional physical modeling is required "
        "for reliable predictions in strongly stratified "
        "cryogenic tanks."
    )
    st.caption(
        "The validation experiment uses liquid nitrogen. "
        "Agreement with these cases does not independently "
        "establish model accuracy for liquid hydrogen, "
        "oxygen or methane under spacecraft conditions."
    )

    # DATA EXPORT
    c1, c2 = st.columns(2)
    with c1:

        st.download_button(
            "Download Experimental Comparison",
            data=results.to_csv(index=False),
            file_name="tank_validation_results.csv",
            mime="text/csv",
            use_container_width=True
        )

    with c2:

        st.download_button(
            "Download Error Statistics",
            data=error_table.to_csv(index=False),
            file_name="tank_validation_errors.csv",
            mime="text/csv",
            use_container_width=True
        )

# MAIN VALIDATION INTERFACE

def render_validation_lab():
    st.title("Experimental Validation Laboratory")
    st.write(
        "Evaluate the cryogenic storage simulation "
        "against published experimental measurements "
        "and investigate the limitations of the "
        "underlying thermodynamic assumptions."
    )
    active_original = rmse(ORIGINAL_MODEL[1:], MEASURED[1:])
    active_wall = rmse(WALL_MODEL[1:], MEASURED[1:])
    improvement = (100 * (active_original - active_wall) / active_original)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Experimental operating cases", 7)
    c2.metric("Original active RMSE", f"{active_original:.3f} kPa")
    c3.metric("Wall model active RMSE", f"{active_wall:.3f} kPa")
    c4.metric("Active RMSE reduction", f"{improvement:.2f}%")
    st.divider()
    tab1, tab2, tab3 = st.tabs([
        "Cryocooler Performance",
        "Tank Pressurization",
        "Validation Summary and Sources"
    ])
    with tab1:

        render_cryocooler_validation()
    with tab2:

        render_tank_validation()
    with tab3:

        st.header("Validation Summary")
        st.write(
            "The computational framework was assessed "
            "using numerical conservation checks and "
            "comparisons against published experimental "
            "cryogenic storage measurements."
        )
        summary = pd.DataFrame({
            "Validation area": [
                "Mass conservation",
                "Energy conservation",
                "Tank volume conservation",
                "Refrigeration second law",
                "Cryocooler performance",
                "Active tank pressurization",
                "Passive tank pressurization"
            ],
            "Assessment": [
                "Evaluated during simulation",
                "Evaluated during simulation",
                "Evaluated during simulation",
                "Evaluated during simulation",
                "Compared with experimental data",
                "Agreement improved with wall model",
                "Significant model discrepancy"
            ]
        })
        st.dataframe(summary, hide_index=True, use_container_width=True)
        st.subheader("Verification versus Validation")
        st.markdown("""
**Numerical verification**

Determines whether the computational implementation
satisfies the governing equations and conservation
balances.

**Experimental validation**

Determines how closely the mathematical model
represents observed physical behavior.

Small numerical conservation residuals do not
necessarily imply accurate physical predictions.
        """)
        st.subheader("Current Model Limitations")
        st.markdown("""
- Homogeneous liquid-vapor equilibrium.
- No spatially resolved thermal stratification.
- Idealized pressure relief behavior.
- Prescribed environmental heat leakage.
- Simplified fractional-Carnot refrigeration.
- Constant or lumped wall thermal properties.
- No detailed cryocooler hardware performance map.
- No microgravity-specific fluid redistribution model.
- Idealized spacecraft insulation design constraints.
        """)
        st.subheader("Potential Future Improvements")
        st.markdown("""
- Separate liquid and vapor energy balances.
- Multinode tank wall thermal model.
- Temperature-dependent wall heat capacity.
- Explicit interfacial heat and mass transfer.
- Detailed multilayer insulation correlations.
- Cryocooler performance maps.
- Microgravity fluid management models.
- Additional experimental validation using LOX,
  LH2 and liquid methane.
        """)
        st.subheader("Experimental Sources")
        st.markdown("""
**1. NASA/TM-2004-213390**

*Results of an Advanced Development Zero Boil-Off
Cryogenic Propellant Storage Test.*

[NASA Technical Reports Server](https://ntrs.nasa.gov/citations/20040191589)

**2. NASA/TP-2017-219389**

*Liquid Nitrogen Zero Boiloff Testing.*

[NASA Technical Reports Server](https://ntrs.nasa.gov/citations/20170001537)
        """)
        st.caption(
            "Experimental measurements and stored model "
            "predictions are drawn from the project's "
            "previous validation calculations."
        )
    st.divider()
    st.caption(
        "This application is an educational thermodynamic "
        "simulation and is not intended for flight "
        "qualification or pressure vessel certification."
    )
