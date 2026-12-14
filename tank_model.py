#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Constant-load equilibrium tank models and conservation checks.

Author: Maria Nolle
"""
import numpy as np
from CoolProp.CoolProp import PropsSI

# FUNCTION 1: PASSIVE BOIL-OFF MODEL

def passive_boiloff(fluid, P0, V_tank, fill, Q_in, mission_days):
    # Initial saturation properties
    """Estimate constant-pressure evaporation using Q_in/h_fg. Inputs use Pa, m^3, W and days; fill is a volume fraction. Returns time histories and energy residual."""
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", P0, "Q", 1, fluid)
    h_l = PropsSI("H", "P", P0, "Q", 0, fluid)
    h_v = PropsSI("H", "P", P0, "Q", 1, fluid)
    h_fg = h_v - h_l

    # Initial liquid and vapor volumes
    V_l = fill * V_tank
    V_v = (1 - fill) * V_tank
    # Initial liquid and vapor masses
    m_l0 = rho_l * V_l
    m_v0 = rho_v * V_v

    # Simulation time
    t_days = np.linspace(0, mission_days, 1000)
    t_seconds = t_days * 86400

    # Constant-pressure boil-off rate [kg/s]
    m_dot_boil = Q_in / h_fg

    # Time until complete liquid depletion
    if m_dot_boil > 0:
        t_depletion = m_l0 / m_dot_boil
    else:
        t_depletion = np.inf

    # Remaining liquid mass
    m_remaining = np.maximum(m_l0 - m_dot_boil * t_seconds, 0)
    # Liquid mass lost
    m_loss = m_l0 - m_remaining

    # Percentage liquid retained and lost
    percent_remaining = 100 * m_remaining / m_l0
    percent_loss = 100 * m_loss / m_l0

    # Energy balance verification
    t_effective = np.minimum(t_seconds, t_depletion)
    E_in = Q_in * t_effective
    E_evap = m_loss * h_fg
    energy_error = np.max(np.abs(E_in - E_evap))
    # Return simulation results
    return {
        "fluid": fluid,
        "T0": T0,
        "P0": P0,
        "rho_l": rho_l,
        "rho_v": rho_v,
        "h_fg": h_fg,
        "m_l0": m_l0,
        "m_v0": m_v0,
        "Q_in": Q_in,
        "t_days": t_days,
        "m_dot_boil": m_dot_boil,
        "daily_boiloff": m_dot_boil * 86400,
        "m_remaining": m_remaining,
        "m_loss": m_loss,
        "percent_remaining": percent_remaining,
        "percent_loss": percent_loss,
        "depletion_days": t_depletion / 86400,
        "energy_error": energy_error
    }

# FUNCTION 2: TRANSIENT CRYOGENIC TANK
# WITH PRESSURE RELIEF AND REFRIGERATION

def simulate_tank(fluid, P0, V_tank, fill, Q_in, P_set, mission_days, Q_cool=0.0):
    # INPUT VALIDATION

    """Calculate equilibrium tank histories with constant heat input and ideal vapor relief. Pressures are Pa, volume m^3, heat rates W and duration days. Returns histories and conservation residuals."""
    if not 0 < fill < 1:
        raise ValueError("Fill fraction must be between 0 and 1.")
    if P_set <= P0:
        raise ValueError("Relief pressure must exceed initial pressure.")
    # Net heat transfer into tank [W]
    Q_net = Q_in - Q_cool

    if Q_net < 0:
        raise ValueError("Net cooling is not yet supported by this model.")
    # INITIAL SATURATION PROPERTIES
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", P0, "Q", 1, fluid)
    u_l = PropsSI("U", "P", P0, "Q", 0, fluid)
    u_v = PropsSI("U", "P", P0, "Q", 1, fluid)
    # Initial liquid and vapor volumes
    V_l = fill * V_tank
    V_v = (1 - fill) * V_tank
    # Initial liquid and vapor masses
    m_l0 = rho_l * V_l
    m_v0 = rho_v * V_v

    # Initial total mass and density
    m_total = m_l0 + m_v0
    rho_total = m_total / V_tank

    # Initial total internal energy [J]
    U0 = m_l0 * u_l + m_v0 * u_v

    # SIMULATION TIME
    t_days = np.linspace(0, mission_days, 1000)
    t_seconds = t_days * 86400

    # PROPERTIES AT RELIEF PRESSURE
    T_limit = PropsSI("T", "P", P_set, "Q", 0, fluid)
    rho_l_limit = PropsSI("D", "P", P_set, "Q", 0, fluid)
    rho_v_limit = PropsSI("D", "P", P_set, "Q", 1, fluid)
    u_l_limit = PropsSI("U", "P", P_set, "Q", 0, fluid)
    u_v_limit = PropsSI("U", "P", P_set, "Q", 1, fluid)
    h_l_limit = PropsSI("H", "P", P_set, "Q", 0, fluid)
    h_v_limit = PropsSI("H", "P", P_set, "Q", 1, fluid)
    h_fg_limit = h_v_limit - h_l_limit

    # STATE AT RELIEF VALVE OPENING

    # Specific volumes [m^3/kg]
    v_total = V_tank / m_total
    v_l_limit = 1 / rho_l_limit
    v_v_limit = 1 / rho_v_limit

    # Vapor quality at relief pressure
    x_limit = ((v_total - v_l_limit) / (v_v_limit - v_l_limit))
    # Verify two-phase assumption
    if Q_net > 0 and not 0 <= x_limit <= 1:
        raise ValueError(f"{fluid}: Relief state is outside " "the two-phase region.")
    # Internal energy at relief pressure
    U_limit = m_total * ((1 - x_limit) * u_l_limit + x_limit * u_v_limit)
    # VALVE OPENING TIME AND VENTING RATE

    if Q_net > 0:

        # Time required to reach relief pressure
        t_open = (U_limit - U0) / Q_net
        # Vapor venting rate [kg/s]
        m_dot_vent = (Q_net / h_fg_limit * (1 - rho_v_limit / rho_l_limit))
    else:

        # Zero net heat input
        t_open = np.inf
        m_dot_vent = 0.0

    # LIQUID DEPLETION TIME

    if m_dot_vent > 0:

        t_depletion = t_open + ((m_total - rho_v_limit * V_tank) / m_dot_vent)
    else:

        t_depletion = np.inf

    # Determine whether liquid is depleted
    depleted = t_depletion <= t_seconds[-1]
    # Stop simulation at complete liquid depletion
    if depleted:

        t_seconds = t_seconds[t_seconds < t_depletion]
        t_seconds = np.append(t_seconds, t_depletion)
        t_days = t_seconds / 86400

    # INITIALIZE RESULT ARRAYS
    n = len(t_seconds)
    P_history = np.zeros(n)
    T_history = np.zeros(n)
    m_total_history = np.zeros(n)
    m_liquid_history = np.zeros(n)
    m_vapor_history = np.zeros(n)
    U_history = np.zeros(n)
    m_vented = np.zeros(n)
    # TRANSIENT TANK SIMULATION

    for i, t in enumerate(t_seconds):
        # PHASE 1: SEALED TANK

        if t < t_open:

            # First law for a rigid sealed tank
            U_history[i] = U0 + Q_net * t
            # Total mass remains constant
            m_total_history[i] = m_total
            # Specific internal energy
            u_current = U_history[i] / m_total
            # Calculate temperature
            T_history[i] = PropsSI("T", "D", rho_total, "U", u_current, fluid)
            # Calculate pressure
            P_history[i] = PropsSI("P", "D", rho_total, "U", u_current, fluid)
            # Calculate vapor quality
            x = PropsSI("Q", "D", rho_total, "U", u_current, fluid)
            # Verify two-phase state
            if not 0 <= x <= 1:
                raise ValueError(f"{fluid}: Single-phase state encountered.")
            # Liquid and vapor masses
            m_vapor_history[i] = x * m_total
            m_liquid_history[i] = ((1 - x) * m_total)
        # PHASE 2: PRESSURE RELIEF
        else:

            # Time elapsed since valve opening
            venting_time = t - t_open

            # Cumulative mass vented
            m_vented[i] = (m_dot_vent * venting_time)
            # Remaining total mass
            m_total_history[i] = (m_total - m_vented[i])
            # Constant pressure and temperature
            P_history[i] = P_set
            T_history[i] = T_limit
            # Liquid mass from rigid volume constraint
            m_liquid_history[i] = (
                (
                    m_total_history[i] / rho_v_limit
                    - V_tank
                )
                /
                (
                    1 / rho_v_limit
                    - 1 / rho_l_limit
                )
            )

            # Prevent negative liquid mass
            m_liquid_history[i] = max(m_liquid_history[i], 0)
            # Remaining vapor mass
            m_vapor_history[i] = (m_total_history[i] - m_liquid_history[i])
            # Total internal energy
            U_history[i] = (m_liquid_history[i] * u_l_limit + m_vapor_history[i] * u_v_limit)
    # PROPELLANT RETENTION METRICS
    m_liquid_loss = (m_l0 - m_liquid_history)
    percent_remaining = (100 * m_liquid_history / m_l0)
    percent_liquid_loss = (100 * m_liquid_loss / m_l0)
    percent_vented = (100 * m_vented / m_total)
    # MASS BALANCE VERIFICATION
    mass_error = np.max(np.abs(m_liquid_history + m_vapor_history + m_vented - m_total))
    # ENERGY BALANCE VERIFICATION
    U_expected = (U0 + Q_net * t_seconds - m_vented * h_v_limit)
    energy_error = np.max(np.abs(U_history - U_expected))
    # VOLUME BALANCE VERIFICATION
    rho_l_history = np.array([PropsSI("D", "P", p, "Q", 0, fluid) for p in P_history])
    rho_v_history = np.array([PropsSI("D", "P", p, "Q", 1, fluid) for p in P_history])
    V_calculated = (m_liquid_history / rho_l_history + m_vapor_history / rho_v_history)
    volume_error = np.max(np.abs(V_calculated - V_tank))
    # PRESSURE LIMIT VERIFICATION
    pressure_violation = np.any(P_history > P_set + 1.0)
    # RETURN SIMULATION RESULTS

    return {
        "fluid": fluid,
        "T0": T0,
        "P0": P0,
        "P_set": P_set,
        "T_limit": T_limit,
        "Q_in": Q_in,
        "Q_cool": Q_cool,
        "Q_net": Q_net,
        "m_l0": m_l0,
        "m_v0": m_v0,
        "m_total0": m_total,
        "t_days": t_days,
        "t_seconds": t_seconds,
        "t_open_days": t_open / 86400,
        "t_depletion_days": t_depletion / 86400,
        "m_dot_vent": m_dot_vent,
        "daily_venting": m_dot_vent * 86400,
        "P_history": P_history,
        "T_history": T_history,
        "U_history": U_history,
        "m_total_history": m_total_history,
        "m_liquid_history": m_liquid_history,
        "m_vapor_history": m_vapor_history,
        "m_vented": m_vented,
        "m_liquid_loss": m_liquid_loss,
        "percent_remaining": percent_remaining,
        "percent_liquid_loss": percent_liquid_loss,
        "percent_vented": percent_vented,
        "mass_error": mass_error,
        "energy_error": energy_error,
        "volume_error": volume_error,
        "pressure_violation": pressure_violation,
        "depleted": depleted
    }
