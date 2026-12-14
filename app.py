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
from home_lab import render_home_lab

# APPLICATION CONFIGURATION
st.set_page_config(page_title="Cryogenic Mission Simulator", page_icon="🚀", layout="wide")
# SIDEBAR NAVIGATION
st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Select a module",
    [
        "Home",
        "Single Tank Laboratory",
        "Simulation Comparison",
        "Dynamic Thermal Management",
        "Mission Mode",
        "Engineering Investigations",
        "Experimental Validation"
    ],
    key="navigation"
)

# HOME PAGE

if page == "Home":

    render_home_lab()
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
