#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Streamlit entry point and navigation.

Author: Maria Nolle
"""
import streamlit as st
from single_tank_lab import render_single_tank_lab
from comparison_lab import render_comparison_lab
from dynamic_lab import render_dynamic_lab
from mission_lab import render_mission_lab
from investigations_lab import render_investigations_lab
from validation_lab import render_validation_lab
from flight_ui import style, route, render_home, active, active_name
from progress_store import read_progress,save_path
from thermodynamics_lab import render_thermodynamics_lab
from thermal_lab import render_thermal_lab
from refrigeration_lab import render_refrigeration_lab
from health_lab import render_health_lab
from monte_lab import render_monte_lab
from mpc_lab import render_mpc_lab
from optimization_lab import render_optimization_lab

# APPLICATION CONFIGURATION
st.set_page_config(page_title="Cryogenic Mission Simulator", page_icon="🚀", layout="wide", initial_sidebar_state="collapsed")
style()
if "flight_records" not in st.session_state:
    st.session_state["flight_records"],st.session_state["progress_warning"]=read_progress()
# Keep flight navigation prominent and the technical modules in one workbench.
st.sidebar.title("Mission control")
if st.session_state.get("progress_warning"):st.sidebar.warning(st.session_state["progress_warning"])
with st.sidebar.expander("Local campaign save"):
    st.caption("Completed mission records and unlocks are saved on this computer. Active flights are session-only.")
    st.code(str(save_path()),language=None)

st.sidebar.button("Mission board", key="nav_board", on_click=route, args=("Home",), width="stretch")
st.sidebar.button("Resume / plan flight" if active() else "Flight console", key="nav_flight",
                  on_click=route, args=("Mission Mode",), width="stretch")
if active():
    st.sidebar.caption("Active · "+active_name())
with st.sidebar.expander("Engineering workbench", expanded=False):
    page = st.radio(
    "Open a page",
    [
        "Home",
        "Single Tank Laboratory",
        "Simulation Comparison",
        "Dynamic Thermal Management",
        "Mission Mode",
        "Engineering Investigations",
        "Experimental Validation",
        "Advanced Thermodynamics Laboratory",
        "Advanced Thermal Management Laboratory",
        "Advanced Refrigeration & Zero-Boil-Off Laboratory",
        "Spacecraft AI & System Health Monitoring",
        "Monte Carlo & Sensitivity Analysis Laboratory",
        "Model Predictive Control Laboratory",
        "Engineering Optimization Laboratory"
    ],
    key="navigation"
)

if active() and page not in ("Home", "Mission Mode"):
    st.info("Workbench study · "+active_name()+" is paused. Changes in this tool do not modify your spacecraft.")
    st.button("Return to flight", key="return_flight", on_click=route, args=("Mission Mode",), width="stretch")

# HOME PAGE

if page == "Home":

    render_home()
# SINGLE TANK LABORATORY
elif page == "Single Tank Laboratory":
    render_single_tank_lab()
elif page == "Simulation Comparison":

    render_comparison_lab()
elif page == "Dynamic Thermal Management":

    render_dynamic_lab()
# MISSION MODE
elif page == "Mission Mode":

    render_mission_lab()
# ENGINEERING INVESTIGATIONS
elif page == "Engineering Investigations":
    render_investigations_lab()
# EXPERIMENTAL VALIDATION
elif page == "Experimental Validation":
    render_validation_lab()

elif page == "Advanced Thermodynamics Laboratory":
    render_thermodynamics_lab()

elif page == "Advanced Thermal Management Laboratory":
    render_thermal_lab()

elif page == "Advanced Refrigeration & Zero-Boil-Off Laboratory":
    render_refrigeration_lab()

elif page == "Spacecraft AI & System Health Monitoring":
    render_health_lab()

elif page == "Monte Carlo & Sensitivity Analysis Laboratory":
    render_monte_lab()

elif page == "Model Predictive Control Laboratory":
    render_mpc_lab()

elif page == "Engineering Optimization Laboratory":
    render_optimization_lab()
