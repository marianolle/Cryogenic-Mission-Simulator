#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone spacecraft power allocation investigation.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
import math
from CoolProp.CoolProp import PropsSI
from scipy.integrate import trapezoid
from baseline import (P0, V_tank, S_tank, fill, q_MLI, f_other, P_relief, P_max, mission_days, T_H, eta_COP)
from tank_model import simulate_tank
plt.close("all")
# INVESTIGATION 8: MISSION OPTIMIZATION

# Total available storage volume [m^3]
V_total = 2 * V_tank

# Propulsion configurations
propulsion_systems = {
    "Hydrolox": {
        "oxidizer": "Oxygen",
        "fuel": "Hydrogen",
        "mixture_ratio": 6.0
    },
    "Methalox": {
        "oxidizer": "Oxygen",
        "fuel": "Methane",
        "mixture_ratio": 3.5
    }
}

# Shared electrical power budgets [W]
power_budgets = [0, 100, 250, 500, 750, 1000, 1500]
# Fraction of electrical power allocated
# to the fuel tank
power_fractions = np.linspace(0, 1, 21)
# Initial fuel tank volume adjustments
# relative to the nominal mixture allocation
volume_adjustments = np.linspace(-0.10, 0.10, 21)
# Mission success requirements
retention_target = 95.0
system_colors = {"Hydrolox": "tab:blue", "Methalox": "tab:green"}
print("\nMISSION OPTIMIZATION")
print("=" * 60)
print(f"Total available tank volume: " f"{V_total:.4f} m^3")
print(f"Mission duration: " f"{mission_days} days")
print(f"Required usable propellant retention: " f"{retention_target:.1f}%")
# TANK GEOMETRY AND HEAT LEAKAGE

def calculate_tank_geometry(volume):
    radius = (3 * volume / (4 * math.pi))**(1/3)
    diameter = 2 * radius
    area = 4 * math.pi * radius**2
    Q_heat = (q_MLI * area / (1-f_other))
    return {"volume": volume, "radius": radius, "diameter": diameter, "area": area, "Q_heat": Q_heat}
# INITIAL PROPELLANT ALLOCATION

def nominal_fuel_fraction(oxidizer, fuel, mixture_ratio):
    rho_ox = PropsSI("D", "P", P0, "Q", 0, oxidizer)
    rho_fuel = PropsSI("D", "P", P0, "Q", 0, fuel)
    fraction = (rho_ox / (rho_ox + mixture_ratio*rho_fuel))
    return fraction

def usable_propellant(m_oxidizer, m_fuel, mixture_ratio):
    """Return usable liquid propellant mass in kg at the required mixture ratio."""
    usable_fuel = min(m_fuel, m_oxidizer/mixture_ratio)
    usable_oxidizer = (mixture_ratio * usable_fuel)
    usable_total = (usable_fuel + usable_oxidizer)
    excess_fuel = (m_fuel - usable_fuel)
    excess_oxidizer = (m_oxidizer - usable_oxidizer)
    return {
        "usable_fuel": usable_fuel,
        "usable_oxidizer": usable_oxidizer,
        "usable_total": usable_total,
        "excess_fuel": excess_fuel,
        "excess_oxidizer": excess_oxidizer
    }

# REFRIGERATION POWER ALLOCATION

def cooling_from_power(fluid, Q_heat, W_available):
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    COP_initial = (eta_COP * T0/(T_H-T0))
    # Conservative constant cooling capacity
    Q_available = (W_available * COP_initial)
    # Avoid unnecessary overcooling
    Q_cool = min(Q_heat, Q_available)
    return Q_cool

# FAST TANK PERFORMANCE MODEL

def fast_tank_performance(fluid, volume, Q_heat, Q_cool):
    # Initial saturation properties
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l0 = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v0 = PropsSI("D", "P", P0, "Q", 1, fluid)
    u_l0 = PropsSI("U", "P", P0, "Q", 0, fluid)
    u_v0 = PropsSI("U", "P", P0, "Q", 1, fluid)
    # Initial mass and internal energy
    m_l0 = rho_l0 * fill * volume
    m_v0 = rho_v0 * (1-fill) * volume
    m_total0 = m_l0 + m_v0
    U0 = m_l0*u_l0 + m_v0*u_v0

    # Net heat input
    Q_net = Q_heat - Q_cool
    duration = mission_days * 86400

    # Relief pressure properties
    T_relief = PropsSI("T", "P", P_relief, "Q", 0, fluid)
    rho_l_relief = PropsSI("D", "P", P_relief, "Q", 0, fluid)
    rho_v_relief = PropsSI("D", "P", P_relief, "Q", 1, fluid)
    u_l_relief = PropsSI("U", "P", P_relief, "Q", 0, fluid)
    u_v_relief = PropsSI("U", "P", P_relief, "Q", 1, fluid)
    h_l_relief = PropsSI("H", "P", P_relief, "Q", 0, fluid)
    h_v_relief = PropsSI("H", "P", P_relief, "Q", 1, fluid)
    h_fg = h_v_relief - h_l_relief

    # Liquid and vapor mass at relief
    m_l_limit = (m_total0/rho_v_relief-volume) / (1/rho_v_relief-1/rho_l_relief)
    m_v_limit = m_total0-m_l_limit

    if m_l_limit < 0 or m_v_limit < 0:
        raise ValueError("Relief state outside two-phase region.")
    U_limit = (m_l_limit*u_l_relief + m_v_limit*u_v_relief)
    # Initialize results
    m_vented = 0.0
    depleted = False

    # CASE 1: ZERO NET HEAT INPUT

    if Q_net <= 1e-10:

        T_final = T0
        P_final = P0
        m_l_final = m_l0
        m_v_final = m_v0
        t_open = np.inf

    # CASE 2: SEALED TANK OR VENTING
    else:

        t_open = (U_limit-U0) / Q_net
        if t_open >= duration:

            # Relief pressure not reached
            U_final = (U0 + Q_net*duration)
            rho_total = m_total0/volume
            u_final = U_final/m_total0
            T_final = PropsSI("T", "D", rho_total, "U", u_final, fluid)
            P_final = PropsSI("P", "D", rho_total, "U", u_final, fluid)
            x_final = PropsSI("Q", "D", rho_total, "U", u_final, fluid)
            if not 0 <= x_final <= 1:
                raise ValueError("Unsupported final phase.")
            m_v_final = x_final*m_total0
            m_l_final = (m_total0-m_v_final)
        else:

            # Relief valve opens
            m_dot_vent = (Q_net/h_fg * (1-rho_v_relief/rho_l_relief))
            max_ventable = (m_total0 - rho_v_relief*volume)
            m_vented = (m_dot_vent * (duration-t_open))
            if m_vented >= max_ventable:

                depleted = True
                m_vented = max_ventable
                duration = (t_open + max_ventable/m_dot_vent)
            m_final = (m_total0-m_vented)
            m_l_final = (m_final/rho_v_relief-volume) / (1/rho_v_relief-1/rho_l_relief)
            m_l_final = max(m_l_final, 0.0)
            m_v_final = (m_final-m_l_final)
            T_final = T_relief
            P_final = P_relief

    # REFRIGERATION ENERGY ESTIMATE
    COP_initial = (eta_COP*T0/(T_H-T0))
    W_initial = (Q_cool/COP_initial)
    # Conservative upper bound on energy
    # Actual power decreases as tank warms
    E_upper = (W_initial*duration/3.6e6)
    return {
        "fluid": fluid,
        "volume": volume,
        "Q_heat": Q_heat,
        "Q_cool": Q_cool,
        "Q_net": Q_net,
        "m_l0": m_l0,
        "m_v0": m_v0,
        "m_l_final": m_l_final,
        "m_v_final": m_v_final,
        "m_vented": m_vented,
        "T_final": T_final,
        "P_final": P_final,
        "retention": (
            100*m_l_final/m_l0
        ),
        "t_open_days": t_open/86400,
        "W_initial": W_initial,
        "E_upper": E_upper,
        "depleted": depleted,
        "duration_days": duration/86400
    }

# COMPLETE SPACECRAFT MISSION

def simulate_spacecraft(system, fuel_volume_fraction, power_budget, fuel_power_fraction):
    config = propulsion_systems[system]
    oxidizer = config["oxidizer"]
    fuel = config["fuel"]
    R = config["mixture_ratio"]
    # Tank volume allocation
    V_fuel = (fuel_volume_fraction * V_total)
    V_ox = V_total-V_fuel

    # Tank geometry and heat leakage
    geom_fuel = calculate_tank_geometry(V_fuel)
    geom_ox = calculate_tank_geometry(V_ox)
    Q_fuel = geom_fuel["Q_heat"]
    Q_ox = geom_ox["Q_heat"]
    # Electrical power allocation
    W_fuel = (power_budget*fuel_power_fraction)
    W_ox = (power_budget-W_fuel)
    # Convert electrical power to cooling
    Q_cool_fuel = cooling_from_power(fuel, Q_fuel, W_fuel)
    Q_cool_ox = cooling_from_power(oxidizer, Q_ox, W_ox)
    # Simulate both tanks
    r_fuel = fast_tank_performance(fuel, V_fuel, Q_fuel, Q_cool_fuel)
    r_ox = fast_tank_performance(oxidizer, V_ox, Q_ox, Q_cool_ox)
    # Initial usable propellant
    initial = usable_propellant(r_ox["m_l0"], r_fuel["m_l0"], R)
    # Final usable propellant
    final = usable_propellant(r_ox["m_l_final"], r_fuel["m_l_final"], R)
    m_initial = (r_ox["m_l0"] + r_fuel["m_l0"])
    m_final = (r_ox["m_l_final"] + r_fuel["m_l_final"])
    usable_retention = (100 * final["usable_total"] / initial["usable_total"])
    total_retention = (100*m_final/m_initial)
    # Initial electrical power
    W_total = (r_ox["W_initial"] + r_fuel["W_initial"])
    # Energy estimate
    E_upper = (r_ox["E_upper"] + r_fuel["E_upper"])
    # Mission constraints
    pressure_safe = (r_ox["P_final"] <= P_max  and  r_fuel["P_final"] <= P_max)
    power_safe = (W_total <= power_budget+1e-8)
    depleted = (r_ox["depleted"] or r_fuel["depleted"])
    total_vented = (r_ox["m_vented"] + r_fuel["m_vented"])
    mission_success = (
        usable_retention >= retention_target
        and pressure_safe
        and power_safe
        and not depleted
    )

    return {
        "system": system,
        "mixture_ratio": R,
        "fuel_volume_fraction":
            fuel_volume_fraction,
        "fuel_power_fraction":
            fuel_power_fraction,
        "power_budget": power_budget,
        "V_fuel": V_fuel,
        "V_ox": V_ox,
        "W_fuel_allocated": W_fuel,
        "W_ox_allocated": W_ox,
        "fuel_results": r_fuel,
        "oxidizer_results": r_ox,
        "initial_total_mass": m_initial,
        "final_total_mass": m_final,
        "initial_usable":
            initial["usable_total"],
        "final_usable":
            final["usable_total"],
        "usable_retention":
            usable_retention,
        "total_retention":
            total_retention,
        "excess_fuel":
            final["excess_fuel"],
        "excess_oxidizer":
            final["excess_oxidizer"],
        "total_vented": total_vented,
        "W_total": W_total,
        "E_upper": E_upper,
        "pressure_safe": pressure_safe,
        "power_safe": power_safe,
        "depleted": depleted,
        "mission_success": mission_success
    }

# MISSION OPTIMIZATION PARAMETER SWEEP
results_8 = {}
nominal_fractions = {}
for system, config in propulsion_systems.items():
    print(f"\nOPTIMIZING {system.upper()}")
    nominal = nominal_fuel_fraction(config["oxidizer"],  config["fuel"],  config["mixture_ratio"])
    nominal_fractions[system] = nominal
    print(f"Nominal fuel tank volume fraction: " f"{100*nominal:.2f}%")
    fuel_volume_fractions = np.clip(nominal + volume_adjustments,  0.05,  0.95)
    results_8[system] = {}
    for budget in power_budgets:

        cases = []
        print(f"Evaluating {budget} W power budget...")
        # No need to test different power
        # distributions when no power exists
        fractions = ([0.5] if budget == 0 else power_fractions)
        for volume_fraction in fuel_volume_fractions:

            for power_fraction in fractions:

                r = simulate_spacecraft(
                    system=system,
                    fuel_volume_fraction=
                        volume_fraction,
                    power_budget=budget,
                    fuel_power_fraction=
                        power_fraction
                )
                cases.append(r)
        results_8[system][budget] = cases
print("\nOPTIMIZATION COMPLETE")
# SELECT OPTIMAL CONFIGURATIONS
optimal_results = {}
successful_results = {}
for system in propulsion_systems:

    optimal_results[system] = {}
    successful_results[system] = {}
    for budget in power_budgets:

        cases = results_8[system][budget]
        feasible_cases = [r for r in cases  if (r["pressure_safe"] and r["power_safe"])]
        # Maximum usable propellant
        max_usable = max(r["final_usable"]  for r in feasible_cases)
        # Treat configurations within 0.1%
        # of maximum usable mass as equivalent
        near_optimal = [r for r in feasible_cases  if r["final_usable"] >= 0.999*max_usable]
        best = min(near_optimal,  key=lambda r: r["E_upper"])
        optimal_results[system][budget] = best
        # Separately identify successful
        # missions with minimum energy
        successful = [r for r in feasible_cases  if r["mission_success"]]
        if successful:

            successful_results[system][budget] = min(successful,  key=lambda r: r["E_upper"])
        else:

            successful_results[system][budget] = None
# DETAILED TRANSIENT VERIFICATION

def verify_tank(r_fast):
    r = simulate_tank(
        fluid=r_fast["fluid"],
        P0=P0,
        V_tank=r_fast["volume"],
        fill=fill,
        Q_in=r_fast["Q_heat"],
        P_set=P_relief,
        mission_days=mission_days,
        Q_cool=r_fast["Q_cool"]
    )
    T = r["T_history"]
    COP = (eta_COP*T/(T_H-T))
    W = (r["Q_cool"]/COP)
    E_total = trapezoid(W,  r["t_seconds"]) / 3.6e6
    Q_reject = (r["Q_cool"] + W)
    S_gen = (Q_reject/T_H  - r["Q_cool"]/T)
    r.update({
        "COP_actual": COP,
        "W_elec": W,
        "E_total": E_total,
        "W_peak": np.max(W),
        "second_law": np.all(
            S_gen >= -1e-10
        ),
        "mass_difference": abs(
            r["m_liquid_history"][-1]
            - r_fast["m_l_final"]
        ),
        "vent_difference": abs(
            r["m_vented"][-1]
            - r_fast["m_vented"]
        )
    })
    return r

def verify_spacecraft(r):
    fuel = verify_tank(r["fuel_results"])
    oxidizer = verify_tank(r["oxidizer_results"])
    final = usable_propellant(
        oxidizer["m_liquid_history"][-1],
        fuel["m_liquid_history"][-1],
        r["mixture_ratio"]
    )
    r.update({
        "fuel_transient": fuel,
        "oxidizer_transient": oxidizer,
        "verified_usable":
            final["usable_total"],
        "E_actual": (
            fuel["E_total"]
            + oxidizer["E_total"]
        ),
        "W_peak_bound": (
            fuel["W_peak"]
            + oxidizer["W_peak"]
        ),
        "usable_mass_difference": abs(
            final["usable_total"]
            - r["final_usable"]
        ),
        "verified_power_safe": (
            fuel["W_peak"]
            + oxidizer["W_peak"]
            <= r["power_budget"]+1e-6
        )
    })
    return r
print("\nVERIFYING OPTIMAL CONFIGURATIONS")
for system in propulsion_systems:

    for budget in power_budgets:

        r = optimal_results[system][budget]
        verify_spacecraft(r)
        successful = (successful_results[system][budget])
        if successful is not None:

            if successful is not r:

                verify_spacecraft(successful)
print("\nVERIFICATION COMPLETE")
# DISPLAY OPTIMAL MISSION RESULTS

for system in propulsion_systems:

    print(f"\n{system.upper()}")
    print("=" * 70)
    print(f"Nominal fuel volume allocation: " f"{100*nominal_fractions[system]:.2f}%")
    for budget in power_budgets:

        r = optimal_results[system][budget]
        rf = r["fuel_results"]
        ro = r["oxidizer_results"]
        print(f"\nELECTRICAL POWER BUDGET: " f"{budget:.0f} W")
        print("-" * 60)
        print("\nTANK CONFIGURATION")
        print(f"Fuel tank volume: " f"{r['V_fuel']:.4f} m^3")
        print(f"Oxidizer tank volume: " f"{r['V_ox']:.4f} m^3")
        print(f"Fuel volume allocation: " f"{100*r['fuel_volume_fraction']:.2f}%")
        print(f"Fuel power allocation: " f"{100*r['fuel_power_fraction']:.2f}%")
        print(f"Fuel heat leakage: " f"{rf['Q_heat']:.4f} W")
        print(f"Oxidizer heat leakage: " f"{ro['Q_heat']:.4f} W")
        print(f"Fuel cooling capacity: " f"{rf['Q_cool']:.4f} W")
        print(f"Oxidizer cooling capacity: " f"{ro['Q_cool']:.4f} W")
        print("\nPROPELLANT PERFORMANCE")
        print(f"Initial fuel mass: " f"{rf['m_l0']:.4f} kg")
        print(f"Remaining fuel mass: " f"{rf['m_l_final']:.4f} kg")
        print(f"Fuel retention: " f"{rf['retention']:.4f}%")
        print(f"Initial oxidizer mass: " f"{ro['m_l0']:.4f} kg")
        print(f"Remaining oxidizer mass: " f"{ro['m_l_final']:.4f} kg")
        print(f"Oxidizer retention: " f"{ro['retention']:.4f}%")
        print(f"Initial usable propellant: " f"{r['initial_usable']:.4f} kg")
        print(f"Final usable propellant: " f"{r['final_usable']:.4f} kg")
        print(f"Usable propellant retention: " f"{r['usable_retention']:.4f}%")
        print(f"Total liquid retention: " f"{r['total_retention']:.4f}%")
        print(f"Excess fuel: " f"{r['excess_fuel']:.4f} kg")
        print(f"Excess oxidizer: " f"{r['excess_oxidizer']:.4f} kg")
        print(f"Total mass vented: " f"{r['total_vented']:.4f} kg")
        print("\nENERGY PERFORMANCE")
        print(f"Peak electrical power bound: " f"{r['W_peak_bound']:.4f} W")
        print(f"Electrical energy consumed: " f"{r['E_actual']:.4f} kWh")
        print(f"Conservative energy estimate: " f"{r['E_upper']:.4f} kWh")
        print("\nPRESSURE PERFORMANCE")
        print(f"Final fuel pressure: " f"{rf['P_final']/1000:.4f} kPa")
        print(f"Final oxidizer pressure: " f"{ro['P_final']/1000:.4f} kPa")
        print(f"Pressure constraints satisfied: " f"{r['pressure_safe']}")
        print(f"Power constraints satisfied: " f"{r['verified_power_safe']}")
        print(f"Liquid depleted: " f"{r['depleted']}")
        print(f"Mission success: " f"{r['mission_success']}")
        print("\nMODEL VERIFICATION")
        print(f"Usable mass difference: " f"{r['usable_mass_difference']:.6e} kg")
        for tank in [r["fuel_transient"],  r["oxidizer_transient"]]:
            print(f"\n{tank['fluid']}")
            print(f"Mass balance error: " f"{tank['mass_error']:.6e} kg")
            print(f"Energy balance error: " f"{tank['energy_error']:.6e} J")
            print(f"Volume balance error: " f"{tank['volume_error']:.6e} m^3")
            print(f"Second law satisfied: " f"{tank['second_law']}")
# PLOT 1: USABLE PROPELLANT MASS
plt.figure(figsize=(9, 5))
for system in propulsion_systems:

    usable_mass = [optimal_results[system][b] ["final_usable"]  for b in power_budgets]
    plt.plot(
        power_budgets,
        usable_mass,
        marker="o",
        linewidth=2,
        color=system_colors[system],
        label=system
    )
plt.xlabel("Available Electrical Power [W]")
plt.ylabel("Final Usable Propellant [kg]")
plt.title("Effect of Electrical Power Budget " "on Usable Propellant")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: USABLE PROPELLANT RETENTION
plt.figure(figsize=(9, 5))
for system in propulsion_systems:

    retention = [optimal_results[system][b] ["usable_retention"]  for b in power_budgets]
    plt.plot(power_budgets,  retention,  marker="o",  linewidth=2,  color=system_colors[system],  label=system)
plt.axhline(retention_target,  color="black",  linestyle="--",  label="Mission requirement")
plt.xlabel("Available Electrical Power [W]")
plt.ylabel("Usable Propellant Retained [%]")
plt.title("Mission Retention Under Limited Power")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: OPTIMAL POWER DISTRIBUTION
plt.figure(figsize=(9, 5))
for system in propulsion_systems:

    budgets = [b for b in power_budgets  if b > 0]
    fuel_power = [100*optimal_results[system][b] ["fuel_power_fraction"]  for b in budgets]
    plt.plot(budgets,  fuel_power,  marker="o",  linewidth=2,  color=system_colors[system],  label=system)
plt.xlabel("Available Electrical Power [W]")
plt.ylabel("Power Allocated to Fuel Tank [%]")
plt.title("Optimal Refrigeration Power Allocation")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: OPTIMAL VOLUME DISTRIBUTION
plt.figure(figsize=(9, 5))
for system in propulsion_systems:

    fuel_volume = [100*optimal_results[system][b] ["fuel_volume_fraction"]  for b in power_budgets]
    plt.plot(
        power_budgets,
        fuel_volume,
        marker="o",
        linewidth=2,
        color=system_colors[system],
        label=system
    )
    plt.axhline(
        100*nominal_fractions[system],
        color=system_colors[system],
        linestyle="--",
        alpha=0.6,
        label=f"{system} nominal allocation"
    )
plt.xlabel("Available Electrical Power [W]")
plt.ylabel("Fuel Tank Volume Fraction [%]")
plt.title("Optimal Initial Propellant Allocation")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: ENERGY-PROPELLANT TRADE-OFF
plt.figure(figsize=(9, 5))
for system in propulsion_systems:

    energy = [optimal_results[system][b] ["E_actual"]  for b in power_budgets]
    usable = [optimal_results[system][b] ["final_usable"]  for b in power_budgets]
    plt.plot(energy,  usable,  marker="o",  linewidth=2,  color=system_colors[system],  label=system)
    for i, budget in enumerate(power_budgets):
        plt.annotate(
            f"{budget} W",
            (energy[i], usable[i]),
            xytext=(4, 5),
            textcoords="offset points",
            fontsize=8
        )
plt.xlabel("Electrical Energy Consumed [kWh]")
plt.ylabel("Final Usable Propellant [kg]")
plt.title("Spacecraft Energy-Propellant Trade-Off")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: OPTIMIZATION DESIGN SPACE
selected_budget = 500

for system in propulsion_systems:

    cases = results_8[system][selected_budget]
    volume_fraction = np.array([100*r["fuel_volume_fraction"]  for r in cases])
    power_fraction = np.array([100*r["fuel_power_fraction"]  for r in cases])
    usable_mass = np.array([r["final_usable"]  for r in cases])
    best = optimal_results[system][selected_budget]
    plt.figure(figsize=(9, 6))
    contour = plt.tricontourf(volume_fraction,  power_fraction,  usable_mass,  levels=25,  cmap="viridis")
    plt.colorbar(contour,  label="Final Usable Propellant [kg]")
    plt.scatter(
        100*best["fuel_volume_fraction"],
        100*best["fuel_power_fraction"],
        color="red",
        marker="*",
        s=250,
        label="Selected optimal configuration"
    )
    plt.axvline(
        100*nominal_fractions[system],
        color="white",
        linestyle="--",
        label="Nominal mixture allocation"
    )
    plt.xlabel("Fuel Tank Volume Allocation [%]")
    plt.ylabel("Fuel Electrical Power Allocation [%]")
    plt.title(f"{system}: Optimization Design Space " f"({selected_budget} W)")
    plt.legend()
    plt.tight_layout()
# PLOT 7: TRANSIENT USABLE PROPELLANT

for system in propulsion_systems:

    plt.figure(figsize=(9, 5))
    for budget in [0, 250, 500, 1000, 1500]:
        r = optimal_results[system][budget]
        rf = r["fuel_transient"]
        ro = r["oxidizer_transient"]
        t_common = np.linspace(0,  mission_days,  1000)
        m_fuel = np.interp(t_common,  rf["t_days"],  rf["m_liquid_history"])
        m_ox = np.interp(t_common,  ro["t_days"],  ro["m_liquid_history"])
        R = r["mixture_ratio"]
        usable = ((1+R)  * np.minimum(m_fuel,  m_ox/R))
        plt.plot(t_common,  usable,  linewidth=2,  label=f"{budget} W")
    plt.xlabel("Mission Time [days]")
    plt.ylabel("Usable Liquid Propellant [kg]")
    plt.title(f"{system}: Transient Usable Propellant")
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
plt.show()
# MINIMUM SUCCESSFUL POWER BUDGET
print("\nFINAL MISSION OPTIMIZATION SUMMARY")
print("=" * 70)
for system in propulsion_systems:

    print(f"\n{system.upper()}")
    successful_budgets = [
        budget
        for budget in power_budgets
        if successful_results[system][budget]
            is not None
    ]

    if not successful_budgets:

        print("No tested power budget satisfies " "the mission requirements.")
        continue
    minimum_budget = min(successful_budgets)
    best = successful_results[system][minimum_budget]
    print(f"Minimum successful tested power budget: " f"{minimum_budget:.2f} W")
    print(f"Actual peak power bound: " f"{best['W_peak_bound']:.2f} W")
    print(f"Electrical energy consumed: " f"{best['E_actual']:.2f} kWh")
    print(f"Fuel tank volume: " f"{best['V_fuel']:.4f} m^3")
    print(f"Oxidizer tank volume: " f"{best['V_ox']:.4f} m^3")
    print(f"Fuel volume allocation: " f"{100*best['fuel_volume_fraction']:.2f}%")
    print(f"Fuel power allocation: " f"{100*best['fuel_power_fraction']:.2f}%")
    print(f"Final usable propellant: " f"{best['final_usable']:.4f} kg")
    print(f"Usable propellant retention: " f"{best['usable_retention']:.4f}%")
    print(f"Total mass vented: " f"{best['total_vented']:.4f} kg")
    # Compare against nominal tank allocation
    nominal_case = simulate_spacecraft(
        system=system,
        fuel_volume_fraction=
            nominal_fractions[system],
        power_budget=minimum_budget,
        fuel_power_fraction=0.5
    )
    print(
        f"Usable propellant with nominal "
        f"volume and equal power allocation: "
        f"{nominal_case['final_usable']:.4f} kg"
    )
    print(
        f"Additional usable propellant "
        f"relative to reference configuration: "
        f"{best['final_usable']-nominal_case['final_usable']:.4f} kg"
    )

    # Maximum usable propellant across
    # all tested power budgets
    maximum_mass_case = max(optimal_results[system].values(),  key=lambda r: r["final_usable"])
    print(
        f"Maximum usable propellant across "
        f"all tested budgets: "
        f"{maximum_mass_case['final_usable']:.4f} kg"
    )
    print(f"Corresponding power budget: " f"{maximum_mass_case['power_budget']:.2f} W")
