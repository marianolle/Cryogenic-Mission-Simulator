#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Time-stepping tank model with variable heat loads and PI refrigeration.

Author: Maria Nolle
"""
import numpy as np
from CoolProp.CoolProp import PropsSI
from scipy.optimize import brentq

# DYNAMIC CRYOGENIC TANK MODEL

def simulate_dynamic_tank(
        fluid,
        P0,
        V_tank,
        fill,
        P_set,
        P_max,
        mission_days,
        heat_function,
        control_mode,
        Q_constant,
        Q_cool_max,
        T_H,
        eta_COP,
        T_set=None,
        P_target=None,
        Kp=0.0,
        Ki=0.0,
        Q_feedforward=0.0,
        dt=600.0
):

    # INPUT VALIDATION

    """Integrate mass and internal energy with variable heat and optional PI control. SI units; heat_function takes seconds, mission_days is in days, dt in seconds. Pressure PI gains use kPa error. Returns histories and validation metrics."""
    if not 0 < fill < 1:
        raise ValueError("Invalid fill fraction.")
    if not P0 < P_set < P_max:
        raise ValueError("Invalid pressure limits.")
    if dt <= 0:
        raise ValueError("Time step must be positive.")
    if Q_cool_max < 0:
        raise ValueError("Invalid cooling capacity.")
    if not 0 < eta_COP <= 1:
        raise ValueError("Invalid COP efficiency.")
    valid_modes = ["passive", "constant", "temperature_PI", "pressure_PI"]
    if control_mode not in valid_modes:
        raise ValueError("Invalid control mode.")
    if control_mode == "temperature_PI" and T_set is None:
        raise ValueError("Temperature setpoint required.")
    if control_mode == "pressure_PI" and P_target is None:
        raise ValueError("Pressure setpoint required.")
    # INITIAL THERMODYNAMIC STATE
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l0 = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v0 = PropsSI("D", "P", P0, "Q", 1, fluid)
    u_l0 = PropsSI("U", "P", P0, "Q", 0, fluid)
    u_v0 = PropsSI("U", "P", P0, "Q", 1, fluid)
    m_l0 = rho_l0 * fill * V_tank
    m_v0 = rho_v0 * (1-fill) * V_tank
    m_total0 = m_l0 + m_v0
    U0 = m_l0*u_l0 + m_v0*u_v0

    # SATURATION PROPERTIES AT RELIEF
    T_relief = PropsSI("T", "P", P_set, "Q", 0, fluid)
    rho_l_relief = PropsSI("D", "P", P_set, "Q", 0, fluid)
    rho_v_relief = PropsSI("D", "P", P_set, "Q", 1, fluid)
    u_l_relief = PropsSI("U", "P", P_set, "Q", 0, fluid)
    u_v_relief = PropsSI("U", "P", P_set, "Q", 1, fluid)
    h_v_relief = PropsSI("H", "P", P_set, "Q", 1, fluid)
    h_l_relief = PropsSI("H", "P", P_set, "Q", 0, fluid)
    h_fg_relief = h_v_relief - h_l_relief

    # TIME ARRAY
    t_final = mission_days * 86400
    t_seconds = np.arange(0, t_final, dt)
    t_seconds = np.append(t_seconds, t_final)
    n = len(t_seconds)
    # INITIALIZE STORAGE ARRAYS
    T_history = np.zeros(n)
    P_history = np.zeros(n)
    m_total_history = np.zeros(n)
    m_liquid_history = np.zeros(n)
    m_vapor_history = np.zeros(n)
    U_history = np.zeros(n)
    Q_in_history = np.zeros(n)
    Q_cool_history = np.zeros(n)
    Q_net_history = np.zeros(n)
    W_elec_history = np.zeros(n)
    Q_reject_history = np.zeros(n)
    COP_history = np.zeros(n)
    S_gen_history = np.zeros(n)
    m_vented_history = np.zeros(n)
    E_heat_history = np.zeros(n)
    E_cool_history = np.zeros(n)
    E_vent_history = np.zeros(n)
    E_elec_history = np.zeros(n)
    V_error_history = np.zeros(n)
    valve_open_history = np.zeros(n, dtype=bool)
    # INITIAL CONDITIONS
    T_history[0] = T0
    P_history[0] = P0
    m_total_history[0] = m_total0
    m_liquid_history[0] = m_l0
    m_vapor_history[0] = m_v0
    U_history[0] = U0
    integral_error = 0.0
    depleted = False
    termination_reason = "Mission completed"
    last_index = n - 1

    # TWO-PHASE STATE CALCULATION

    def equilibrium_state(mass, energy):
        rho = mass / V_tank
        u = energy / mass
        T = PropsSI("T", "D", rho, "U", u, fluid)
        P = PropsSI("P", "D", rho, "U", u, fluid)
        x = PropsSI("Q", "D", rho, "U", u, fluid)
        if not 0 <= x <= 1:

            raise ValueError(f"{fluid}: State outside supported " "two-phase region.")
        m_v = x * mass
        m_l = mass - m_v

        return T, P, m_l, m_v

    # INTERNAL ENERGY AT RELIEF PRESSURE

    def relief_energy(mass):
        m_l = (mass/rho_v_relief - V_tank) / (1/rho_v_relief - 1/rho_l_relief)
        m_v = mass - m_l
        U_relief = (m_l*u_l_relief + m_v*u_v_relief)
        return U_relief, m_l, m_v

    # MAIN TIME-STEPPING LOOP

    for i in range(n-1):
        step = (t_seconds[i+1] - t_seconds[i])
        t_current = t_seconds[i]
        T_current = T_history[i]
        P_current = P_history[i]
        m_current = m_total_history[i]
        U_current = U_history[i]
        # ENVIRONMENTAL HEAT LEAKAGE
        Q_in = float(heat_function(t_current))
        if Q_in < 0:
            raise ValueError("Negative heat leakage not supported.")
        # COOLING CONTROL

        if control_mode == "passive":

            Q_cool = 0.0
        elif control_mode == "constant":

            Q_cool = np.clip(Q_constant, 0, Q_cool_max)
        else:

            if control_mode == "temperature_PI":

                error = T_current - T_set
            else:

                # Pressure error expressed in kPa
                error = (P_current - P_target) / 1000
            integral_trial = (integral_error + error*step)
            Q_unsaturated = (Q_feedforward + Kp*error + Ki*integral_trial)
            # Anti-windup:
            # Do not integrate further into saturation
            upper_saturation = (Q_unsaturated > Q_cool_max and error > 0)
            lower_saturation = (Q_unsaturated < 0 and error < 0)
            if not (upper_saturation or lower_saturation):
                integral_error = integral_trial
            Q_command = (Q_feedforward + Kp*error + Ki*integral_error)
            Q_cool = np.clip(Q_command, 0, Q_cool_max)
        # REFRIGERATION PERFORMANCE

        if not 0 < T_current < T_H:

            raise ValueError("Invalid refrigeration temperature.")
        COP_carnot = (T_current / (T_H-T_current))
        COP_actual = eta_COP * COP_carnot
        W_elec = Q_cool / COP_actual
        Q_reject = Q_cool + W_elec
        S_gen = (Q_reject/T_H - Q_cool/T_current)
        Q_net = Q_in - Q_cool

        # TRIAL SEALED-TANK ENERGY UPDATE
        U_trial = U_current + Q_net*step
        m_new = m_current
        U_new = U_trial
        dm_vent = 0.0
        valve_open = False

        # Energy corresponding to relief pressure
        # at the current tank mass
        U_limit, ml_limit, mv_limit = (relief_energy(m_current))
        if ml_limit < 0 or mv_limit < 0:

            raise ValueError("Relief state outside supported " "two-phase region.")
        # PRESSURE RELIEF

        if U_trial > U_limit:

            valve_open = True

            # Excess energy after reaching relief
            excess_energy = U_trial - U_limit

            # Exact mass-venting relationship
            # for ideal constant-pressure relief
            dm_vent = (excess_energy / h_fg_relief * (1 - rho_v_relief/rho_l_relief))
            # Maximum mass that can be vented
            # before complete liquid depletion
            max_ventable_mass = (m_current - rho_v_relief*V_tank)
            if dm_vent >= max_ventable_mass:

                # Locate the depletion event
                # within the current time step
                energy_to_depletion = (
                    U_limit - U_current
                    + max_ventable_mass
                    * h_fg_relief
                    / (
                        1
                        - rho_v_relief/rho_l_relief
                    )
                )

                if Q_net <= 0:

                    raise ValueError("Invalid depletion event.")
                step = np.clip(energy_to_depletion/Q_net, 0, step)
                t_seconds[i+1] = (t_current + step)
                dm_vent = max_ventable_mass
                U_trial = (U_current + Q_net*step)
                depleted = True
                termination_reason = ("Complete liquid depletion")
            m_new = m_current - dm_vent
            U_new = (U_trial - dm_vent*h_v_relief)
            _, m_l_new, m_v_new = (relief_energy(m_new))
            m_l_new = max(m_l_new, 0.0)
            m_v_new = m_new - m_l_new
            T_new = T_relief
            P_new = P_set
        else:

            # SEALED-TANK EQUILIBRIUM STATE
            T_new, P_new, m_l_new, m_v_new = (equilibrium_state(m_new, U_new))
        # STORE UPDATED STATE
        T_history[i+1] = T_new
        P_history[i+1] = P_new
        m_total_history[i+1] = m_new
        m_liquid_history[i+1] = m_l_new
        m_vapor_history[i+1] = m_v_new
        U_history[i+1] = U_new
        # Store interval operating conditions
        Q_in_history[i] = Q_in
        Q_cool_history[i] = Q_cool
        Q_net_history[i] = Q_net
        COP_history[i] = COP_actual
        W_elec_history[i] = W_elec
        Q_reject_history[i] = Q_reject
        S_gen_history[i] = S_gen
        valve_open_history[i] = valve_open
        # CUMULATIVE MASS AND ENERGY
        m_vented_history[i+1] = (m_vented_history[i] + dm_vent)
        E_heat_history[i+1] = (E_heat_history[i] + Q_in*step)
        E_cool_history[i+1] = (E_cool_history[i] + Q_cool*step)
        E_vent_history[i+1] = (E_vent_history[i] + dm_vent*h_v_relief)
        E_elec_history[i+1] = (E_elec_history[i] + W_elec*step)
        # VOLUME CONSERVATION
        rho_l = PropsSI("D", "T", T_new, "Q", 0, fluid)
        rho_v = PropsSI("D", "T", T_new, "Q", 1, fluid)
        V_calculated = (m_l_new/rho_l + m_v_new/rho_v)
        V_error_history[i+1] = abs(V_calculated - V_tank)
        if depleted:

            last_index = i+1
            break

    # FINALIZE ARRAYS
    end = last_index + 1

    # Repeat last interval values for plotting
    # at the final state timestamp
    interval_arrays = [
        Q_in_history,
        Q_cool_history,
        Q_net_history,
        COP_history,
        W_elec_history,
        Q_reject_history,
        S_gen_history
    ]

    if last_index > 0:

        for arr in interval_arrays:

            arr[last_index] = arr[last_index-1]
    t_seconds = t_seconds[:end]
    T_history = T_history[:end]
    P_history = P_history[:end]
    m_total_history = m_total_history[:end]
    m_liquid_history = m_liquid_history[:end]
    m_vapor_history = m_vapor_history[:end]
    U_history = U_history[:end]
    Q_in_history = Q_in_history[:end]
    Q_cool_history = Q_cool_history[:end]
    Q_net_history = Q_net_history[:end]
    COP_history = COP_history[:end]
    W_elec_history = W_elec_history[:end]
    Q_reject_history = Q_reject_history[:end]
    S_gen_history = S_gen_history[:end]
    m_vented_history = m_vented_history[:end]
    E_heat_history = E_heat_history[:end]
    E_cool_history = E_cool_history[:end]
    E_vent_history = E_vent_history[:end]
    E_elec_history = E_elec_history[:end]
    valve_open_history = valve_open_history[:end]
    # PERFORMANCE METRICS
    percent_remaining = (100*m_liquid_history/m_l0)
    E_elec_kWh = (E_elec_history / 3.6e6)
    duration = t_seconds[-1]
    W_average = (E_elec_history[-1]/duration if duration > 0 else 0.0)
    Q_average = (E_cool_history[-1]/duration if duration > 0 else 0.0)
    # First interval in which venting occurs
    vent_indices = np.where(np.diff(m_vented_history) > 1e-10)[0]
    if len(vent_indices) > 0:
        t_open_days = (t_seconds[vent_indices[0]] / 86400)
    else:

        t_open_days = np.inf

    # MODEL VERIFICATION
    mass_error = np.max(np.abs(m_liquid_history + m_vapor_history + m_vented_history - m_total0))
    U_expected = (U0 + E_heat_history - E_cool_history - E_vent_history)
    energy_error = np.max(np.abs(U_history - U_expected))
    volume_error = np.max(V_error_history[:end])
    refrigeration_error = np.max(np.abs(Q_reject_history - Q_cool_history - W_elec_history))
    pressure_violation = np.any(P_history > P_set + 1.0)
    max_pressure_violation = np.any(P_history > P_max)
    second_law = np.all(S_gen_history >= -1e-10)
    # RETURN RESULTS

    return {
        "fluid": fluid,
        "control_mode": control_mode,
        "T0": T0,
        "P0": P0,
        "T_set": T_set,
        "P_target": P_target,
        "P_set": P_set,
        "m_l0": m_l0,
        "m_v0": m_v0,
        "m_total0": m_total0,
        "t_seconds": t_seconds,
        "t_days": t_seconds/86400,
        "T_history": T_history,
        "P_history": P_history,
        "U_history": U_history,
        "m_total_history": m_total_history,
        "m_liquid_history": m_liquid_history,
        "m_vapor_history": m_vapor_history,
        "m_vented": m_vented_history,
        "percent_remaining": percent_remaining,
        "Q_in_history": Q_in_history,
        "Q_cool_history": Q_cool_history,
        "Q_net_history": Q_net_history,
        "COP_actual": COP_history,
        "W_elec": W_elec_history,
        "Q_reject": Q_reject_history,
        "S_gen": S_gen_history,
        "E_elec": E_elec_kWh,
        "E_total": E_elec_kWh[-1],
        "E_heat": E_heat_history,
        "E_cool": E_cool_history,
        "E_vent": E_vent_history,
        "W_average": W_average,
        "W_peak": np.max(W_elec_history),
        "Q_average": Q_average,
        "t_open_days": t_open_days,
        "valve_open_history": valve_open_history,
        "mass_error": mass_error,
        "energy_error": energy_error,
        "volume_error": volume_error,
        "refrigeration_error": refrigeration_error,
        "pressure_violation": pressure_violation,
        "max_pressure_violation":
            max_pressure_violation,
        "second_law": second_law,
        "depleted": depleted,
        "termination_reason": termination_reason
    }
