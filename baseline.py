#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared baseline parameters in SI units.

Author: Maria Nolle
"""
import numpy as np
import math
from CoolProp.CoolProp import PropsSI

# Working fluids
fluids = ["Oxygen", "Hydrogen", "Methane"]
# Initial pressure [Pa]
P0 = 101325

# Tank geometry
D_tank = 1.4
r_tank = D_tank / 2
S_tank = 4 * math.pi * r_tank**2
V_tank = (4 / 3) * math.pi * r_tank**3
# Initial liquid fill fraction
fill = 0.80

# Thermal environment [K]
T_env = 294.4
T_H = 311.0

# Insulation performance
q_MLI = 1.672
f_other = 0.15

# Total environmental heat leakage [W]
Q_in = q_MLI * S_tank / (1 - f_other)
# Pressure limits [Pa]
P_relief = 250000
P_max = 350000

# Cryocooler efficiency
eta_COP = 0.20

# Mission duration
mission_days = 30
seconds_per_day = 86400
t_final = mission_days * seconds_per_day

# Plotting colors
colors = {"Oxygen": "tab:blue", "Hydrogen": "tab:orange", "Methane": "tab:green"}
