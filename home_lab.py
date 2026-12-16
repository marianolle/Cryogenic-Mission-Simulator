#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Application overview and navigation.

Author: Maria Nolle
"""
import streamlit as st
import plotly.graph_objects as go

# SPACECRAFT SYSTEM SCHEMATIC

def spacecraft_schematic():
    fig = go.Figure()
    def rectangle(x0, y0, x1, y1, color, border):
        fig.add_shape(
            type="rect",
            x0=x0, y0=y0,
            x1=x1, y1=y1,
            fillcolor=color,
            line=dict(color=border, width=1.5)
        )

    def label(x, y, text, size=14, color="#e2e8f0"):
        fig.add_annotation(x=x, y=y, text=text, showarrow=False, font=dict(size=size, color=color))
    def arrow(x0, y0, x1, y1, color):
        fig.add_annotation(
            x=x1,
            y=y1,
            ax=x0,
            ay=y0,
            xref="x",
            yref="y",
            axref="x",
            ayref="y",
            text="",
            showarrow=True,
            arrowhead=3,
            arrowsize=1.2,
            arrowwidth=2,
            arrowcolor=color
        )

    # Electrical power supply
    rectangle(
        3.6, 6.3, 8.4, 7.3,
        "#23354b", "#64748b"
    )
    label(6, 6.95, "<b>SPACECRAFT ELECTRICAL POWER</b>", 15)
    label(
        6, 6.58,
        "Shared electrical power budget",
        12, "#f4ce78"
    )

    # Fuel and oxidizer systems

    for x, name, fluid, color in [
        (3, "FUEL TANK", "LH₂ / LCH₄", "#8059b5"),
        (9, "OXIDIZER TANK", "LOX", "#327db5")
    ]:

        # Cryocooler
        rectangle(
            x-1.2, 4.9,
            x+1.2, 5.7,
            "#23354b", "#7fa4c7"
        )
        label(x, 5.3, "<b>Cryocooler</b>", 14)
        arrow(
            6, 6.3, x, 5.7,
            "#f4ce78"
        )

        # Multilayer insulation
        fig.add_shape(
            type="circle",
            x0=x-1.65,
            x1=x+1.65,
            y0=0.65,
            y1=3.95,
            line=dict(
                color="#94a3b8",
                width=2,
                dash="dash"
            )
        )

        # Tank body
        fig.add_shape(
            type="circle",
            x0=x-1.45,
            x1=x+1.45,
            y0=0.85,
            y1=3.75,
            fillcolor=color,
            opacity=0.85,
            line=dict(
                color="#cbd5e1",
                width=1.5
            )
        )
        label(x, 2.55, f"<b>{name}</b>", 17)
        label(x, 2.10, fluid, 15)
        label(
            x, 0.28,
            "Multilayer insulation",
            12, "#94a3b8"
        )

        # Heat extracted from tank
        arrow(
            x, 3.95,
            x, 4.9,
            "#67e8f9"
        )
        label(
            x-0.65, 4.42,
            "Cooling",
            11, "#67e8f9"
        )

        # Heat rejection
        arrow(
            x+1.2, 5.3,
            x+2.2, 5.3,
            "#fb923c"
        )
        label(
            x+1.7, 5.65,
            "Heat rejection",
            10, "#fb923c"
        )

        # Pressure relief valve
        arrow(
            x+1.05, 3.35,
            x+1.95, 4.25,
            "#cbd5e1"
        )
        label(x+1.95, 4.55, "Vapor vent", 11)
    # Environmental heat leakage
    arrow(
        0.1, 2.3,
        1.35, 2.3,
        "#fb923c"
    )
    arrow(
        11.9, 2.3,
        10.65, 2.3,
        "#fb923c"
    )
    label(
        6, 2.7,
        "<b>Environmental</b><br>heat leakage",
        14, "#fb923c"
    )
    fig.update_layout(
        height=500,
        paper_bgcolor="#0c1728",
        plot_bgcolor="#0c1728",
        margin=dict(l=10, r=10, t=20, b=10),
        xaxis=dict(
            range=[-0.5, 12.5],
            visible=False,
            fixedrange=True
        ),
        yaxis=dict(
            range=[-0.1, 7.7],
            visible=False,
            fixedrange=True,
            scaleanchor="x",
            scaleratio=1
        ),
        showlegend=False
    )

    return fig

# NAVIGATION

def navigate_to(page):
    st.session_state["navigation"] = page
# MODULE CARDS

def module_card(number, title, category, description, page):
    with st.container(border=True):
        st.markdown(
            f"""
            <div style="
                color:#7dd3fc;
                font-size:12px;
                font-weight:600;
                letter-spacing:2px;
                margin-bottom:10px;">
                MODULE {number} · {category}
            </div>
            """,
            unsafe_allow_html=True
        )
        st.subheader(title)
        st.write(description)
        st.button(
            f"Launch {title}",
            key=f"home_launch_{number}",
            on_click=navigate_to,
            args=(page,),
            use_container_width=True
        )

# HOME PAGE

def render_home_lab():
    # Header styling
    st.html("""
    <style>

    .hero-panel {

        background: linear-gradient(
            120deg,
            #0c1728,
            #152c48
        );

        border: 1px solid #334155;
        border-radius: 18px;
        padding: 36px;
        margin-bottom: 24px;

    }

    .hero-eyebrow {

        color: #7dd3fc;
        font-size: 13px;
        letter-spacing: 3px;
        font-weight: 600;

    }

    .hero-title {

        color: #f8fafc;
        font-size: clamp(30px, 4vw, 48px);
        font-weight: 750;
        line-height: 1.15;
        margin-top: 16px;

    }

    .hero-subtitle {

        color: #93c5fd;
        font-size: 20px;
        margin-top: 12px;

    }

    .hero-description {

        color: #cbd5e1;
        font-size: 16px;
        line-height: 1.8;
        margin-top: 20px;
        max-width: 850px;

    }

    .stat-panel {

        background: #111e30;
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 22px 8px;
        text-align: center;
        margin-bottom: 12px;

    }

    .stat-number {

        color: #93c5fd;
        font-size: 36px;
        font-weight: 700;

    }

    .stat-label {

        color: #cbd5e1;
        font-size: 13px;

    }

    </style>

    <div class="hero-panel">


        <div class="hero-title">
            Cryogenic Mission Simulator
        </div>

        <div class="hero-subtitle">
            Spacecraft Propellant Storage &amp; Thermal Management
        </div>

        <div class="hero-description">
            Design, analyze and operate cryogenic spacecraft
            storage systems. Investigate thermodynamic
            behavior, evaluate thermal management strategies,
            and make engineering decisions under realistic
            resource constraints.
        </div>

    </div>

    """)

    # PROJECT STATISTICS
    columns = st.columns(4)
    statistics = [
        ("3", "Cryogenic propellants"),
        ("11", "Mission challenges"),
        ("8", "Engineering investigations"),
        ("14", "Experimental operating cases")
    ]

    for column, (number, label) in zip(columns, statistics):
        with column:

            st.markdown(
                f"""
                <div class="stat-panel">
                    <div class="stat-number">
                        {number}
                    </div>
                    <div class="stat-label">
                        {label}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    # SYSTEM ARCHITECTURE
    st.header("Spacecraft System Architecture")
    st.caption("Conceptual dual-tank cryogenic storage system")
    st.plotly_chart(
        spacecraft_schematic(),
        use_container_width=True,
        config={
            "displayModeBar": False,
            "scrollZoom": False
        }
    )
    st.caption(
        "Electrical power drives refrigeration, which "
        "extracts heat from the cryogenic tanks and "
        "rejects it to the environment. Multilayer "
        "insulation reduces incoming heat, while "
        "pressure relief valves regulate tank pressure "
        "through vapor venting."
    )

    # PRIMARY ENGINEERING OBJECTIVES
    st.subheader("Engineering Objectives")
    c1, c2, c3 = st.columns(3)
    with c1:

        with st.container(border=True):
            st.markdown("**Preserve Propellant**")
            st.write("Minimize liquid loss and maintain " "sufficient usable propellant.")
    with c2:

        with st.container(border=True):
            st.markdown("**Manage Electrical Energy**")
            st.write("Balance refrigeration demand against " "spacecraft power and energy constraints.")
    with c3:

        with st.container(border=True):
            st.markdown("**Maintain System Safety**")
            st.write("Regulate tank pressure and maintain " "thermodynamic consistency.")
    st.divider()
    # SIMULATION MODULES
    st.header("Simulation Laboratories")
    st.write("Select a module to begin an investigation " "or operate a spacecraft storage system.")
    c1, c2 = st.columns(2)
    with c1:

        module_card(
            "01",
            "Single Tank Laboratory",
            "FUNDAMENTALS",
            "Investigate cryogenic storage, tank "
            "pressurization, boil-off and active "
            "refrigeration using interactive "
            "thermodynamic simulations.",
            "Single Tank Laboratory"
        )
        module_card(
            "03",
            "Dynamic Thermal Management",
            "CONTROL SYSTEMS",
            "Evaluate automatic refrigeration control "
            "under changing environmental heat loads "
            "and thermal disturbances.",
            "Dynamic Thermal Management"
        )
        module_card(
            "05",
            "Engineering Investigations",
            "PARAMETRIC ANALYSIS",
            "Conduct controlled engineering experiments "
            "and evaluate design trade-offs through "
            "parameter sweeps and comparative graphs.",
            "Engineering Investigations"
        )

    with c2:

        module_card(
            "02",
            "Simulation Comparison",
            "TRADE STUDIES",
            "Compare competing storage configurations "
            "and thermal management strategies "
            "using synchronized simulation results.",
            "Simulation Comparison"
        )
        module_card(
            "04",
            "Mission Mode",
            "SPACECRAFT OPERATIONS",
            "Operate a dual-tank spacecraft, allocate "
            "electrical power, respond to subsystem "
            "failures and complete mission challenges, including Mars transfer, lunar depot, orbital refueling and deep space.",
            "Mission Mode"
        )
        module_card(
            "06",
            "Experimental Validation",
            "MODEL ASSESSMENT",
            "Compare computational predictions against "
            "published NASA cryocooler, nitrogen and hydrogen measurements "
            "and investigate model limitations.",
            "Experimental Validation"
        )
    module_card(
        "07",
        "Advanced Thermodynamics Laboratory",
        "REAL-FLUID PROPERTIES",
        "Compare equations of state, explore phase diagrams and track "
        "thermodynamic properties during storage.",
        "Advanced Thermodynamics Laboratory"
    )
    module_card(
        "08", "Advanced Thermal Management Laboratory",
        "HEAT TRANSFER & INSULATION",
        "Design a thermal network, study individual heat leakage paths, and compare "
        "transient storage and insulation trade-offs.",
        "Advanced Thermal Management Laboratory"
    )
    module_card(
        "09", "Advanced Refrigeration & Zero-Boil-Off Laboratory",
        "CRYOGENIC REFRIGERATION",
        "Compare real-fluid Reverse Brayton and Joule–Thomson cycles, "
        "optimize pressure ratio and test propellant retention under limited power.",
        "Advanced Refrigeration & Zero-Boil-Off Laboratory"
    )
    module_card(
        "10", "Spacecraft AI & System Health Monitoring",
        "TELEMETRY & FAULT DIAGNOSIS",
        "Operate a physics-based digital twin, inject sensor and subsystem faults, "
        "and forecast spacecraft thermal performance from telemetry.",
        "Spacecraft AI & System Health Monitoring"
    )
    module_card(
        "11", "Monte Carlo & Sensitivity Analysis Laboratory",
        "MISSION RISK & UNCERTAINTY",
        "Run thousands of dual-tank missions, rank uncertain inputs and compare "
        "shared power strategies under identical random conditions.",
        "Monte Carlo & Sensitivity Analysis Laboratory"
    )
    module_card(
        "12", "Model Predictive Control Laboratory",
        "AUTONOMOUS POWER ALLOCATION",
        "Predict future tank behavior, optimize refrigeration allocation, and compare control strategies.",
        "Model Predictive Control Laboratory"
    )
    module_card(
        "13", "Engineering Optimization Laboratory",
        "MULTI-OBJECTIVE DESIGN SEARCH",
        "Find feasible tank, insulation and power configurations and explore the Pareto trade-offs.",
        "Engineering Optimization Laboratory"
    )
    st.divider()
    # GETTING STARTED
    st.header("Getting Started")
    st.markdown("""
    1. Begin with the **Single Tank Laboratory**
       to understand cryogenic storage behavior.

    2. Use **Simulation Comparison** to evaluate
       competing thermal management strategies.

    3. Explore **Dynamic Thermal Management**
       to investigate automatic refrigeration control.

    4. Apply your understanding in **Mission Mode**
       by completing spacecraft engineering challenges.

    5. Use **Engineering Investigations** and
       **Experimental Validation** to evaluate
       the underlying computational models.
    """)

    # COMPUTATIONAL FRAMEWORK

    with st.expander("About the Computational Framework"):
        st.write(
            "The simulator uses transient mass and "
            "energy conservation, real-fluid "
            "thermodynamic properties, liquid-vapor "
            "equilibrium, idealized pressure relief "
            "and fractional-Carnot refrigeration."
        )
        st.latex(r"\frac{dm}{dt}=-\dot m_{vent}")
        st.latex(r"\frac{dU}{dt}=" r"\dot Q_{in}-\dot Q_{cool}" r"-\dot m_{vent}h_v")
        st.latex(r"COP_{actual}=" r"\eta_{COP}\frac{T_c}{T_h-T_c}")
        st.caption("Computational tools: Python, CoolProp, " "NumPy, SciPy, Pandas, Plotly and Streamlit.")
