#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone heat leakage sweep.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from baseline import (
    fluids,
    P0,
    V_tank,
    S_tank,
    fill,
    Q_in,
    P_relief,
    P_max,
    mission_days,
    T_H,
    eta_COP,
    f_other,
    colors
)
from tank_model import simulate_tank

# INVESTIGATION 2: EFFECT OF HEAT LEAKAGE
# AND INSULATION PERFORMANCE

# Heat leakage test cases [W]
heat_loads = [2.0, 5.0, Q_in, 25.0, 50.0]
# Initialize results dictionaries
results_2_passive = {}
results_2_active = {}
# Run simulations for each propellant
for fluid_i in fluids:

    results_2_passive[fluid_i] = {}
    results_2_active[fluid_i] = {}
    # Run simulations for each heat load
    for Q_test in heat_loads:

        # CASE A: PRESSURE RELIEF ONLY
        r_passive = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=fill,
            Q_in=Q_test,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=0.0
        )
        results_2_passive[fluid_i][Q_test] = r_passive
        # CASE B: ACTIVE REFRIGERATION
        r_active = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=fill,
            Q_in=Q_test,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=Q_test
        )

        # Refrigeration performance
        T_cold = r_active["T_history"]
        COP_carnot = T_cold / (T_H - T_cold)
        COP_actual = eta_COP * COP_carnot

        # Electrical power [W]
        W_elec = Q_test / COP_actual

        # Heat rejection [W]
        Q_reject = Q_test + W_elec

        # Cumulative electrical energy [kWh]
        E_elec = (W_elec[0] * r_active["t_seconds"] / 3.6e6)
        # Entropy generation [W/K]
        S_gen = (Q_reject / T_H - Q_test / T_cold)
        # Refrigeration energy balance
        refrigeration_error = np.max(np.abs(Q_reject - Q_test - W_elec))
        # Store refrigeration results
        r_active.update({
            "COP_carnot": COP_carnot,
            "COP_actual": COP_actual,
            "W_elec": W_elec,
            "Q_reject": Q_reject,
            "E_elec": E_elec,
            "E_total": E_elec[-1],
            "S_gen": S_gen,
            "second_law": np.all(S_gen >= 0),
            "refrigeration_error": refrigeration_error
        })
        results_2_active[fluid_i][Q_test] = r_active
# EQUIVALENT INSULATION PERFORMANCE
q_MLI_values = {}
for Q_test in heat_loads:

    q_equivalent = (Q_test * (1 - f_other) / S_tank)
    q_MLI_values[Q_test] = q_equivalent
    print(f"Heat leakage: {Q_test:.3f} W | " f"Equivalent MLI heat flux: " f"{q_equivalent:.3f} W/m^2")
# DISPLAY INVESTIGATION 2 RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 60)
    for Q_test in heat_loads:

        rp = results_2_passive[fluid_i][Q_test]
        ra = results_2_active[fluid_i][Q_test]
        print(f"\nHEAT LEAKAGE: {Q_test:.3f} W")
        print("-" * 50)
        print(f"Equivalent MLI heat flux: " f"{q_MLI_values[Q_test]:.3f} W/m^2")
        # Pressure relief results
        print("\nPRESSURE RELIEF ONLY")
        if rp["t_open_days"] <= rp["t_days"][-1]:
            print(f"Valve opening time: " f"{rp['t_open_days']:.2f} days")
        else:
            print("Valve did not open during simulation.")
        print(f"Simulation duration: " f"{rp['t_days'][-1]:.2f} days")
        print(f"Final pressure: " f"{rp['P_history'][-1]/1000:.2f} kPa")
        print(f"Final temperature: " f"{rp['T_history'][-1]:.2f} K")
        print(f"Remaining liquid: " f"{rp['m_liquid_history'][-1]:.2f} kg")
        print(f"Liquid retained: " f"{rp['percent_remaining'][-1]:.2f}%")
        print(f"Total mass vented: " f"{rp['m_vented'][-1]:.2f} kg")
        print(f"Liquid depleted: {rp['depleted']}")
        if rp["depleted"]:
            print(f"Time until depletion: " f"{rp['t_depletion_days']:.2f} days")
        # Active refrigeration results
        print("\nACTIVE REFRIGERATION")
        print(f"Electrical power: " f"{np.mean(ra['W_elec']):.2f} W")
        print(f"Total electrical energy: " f"{ra['E_total']:.2f} kWh")
        print(f"Heat rejection: " f"{np.mean(ra['Q_reject']):.2f} W")
        print(f"Liquid retained: " f"{ra['percent_remaining'][-1]:.2f}%")
        print(f"Entropy generation: " f"{np.mean(ra['S_gen']):.6f} W/K")
        # Model verification
        print("\nMODEL VERIFICATION")
        print(f"Passive mass balance error: " f"{rp['mass_error']:.6e} kg")
        print(f"Passive energy balance error: " f"{rp['energy_error']:.6e} J")
        print(f"Passive volume balance error: " f"{rp['volume_error']:.6e} m^3")
        print(f"Active mass balance error: " f"{ra['mass_error']:.6e} kg")
        print(f"Active energy balance error: " f"{ra['energy_error']:.6e} J")
        print(f"Active volume balance error: " f"{ra['volume_error']:.6e} m^3")
        print(f"Refrigeration balance error: " f"{ra['refrigeration_error']:.6e} W")
        print(f"Second law satisfied: " f"{ra['second_law']}")
# PLOT 1: HEAT LEAKAGE VS LIQUID RETENTION
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    retention = [results_2_passive[fluid_i][q] ["percent_remaining"][-1] for q in heat_loads]
    plt.plot(heat_loads, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axvline(Q_in, color="black", linestyle="--", label="Reference heat leakage")
plt.xlabel("Environmental Heat Leakage [W]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Heat Leakage on Propellant Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: HEAT LEAKAGE VS VALVE OPENING
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    opening_times = [results_2_passive[fluid_i][q]["t_open_days"] for q in heat_loads]
    plt.plot(heat_loads, opening_times, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(mission_days, color="black", linestyle="--", label="Mission duration")
plt.xlabel("Environmental Heat Leakage [W]")
plt.ylabel("Predicted Valve Opening Time [days]")
plt.title("Effect of Heat Leakage on Tank Pressurization")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: HEAT LEAKAGE VS ELECTRICAL POWER
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    power_values = [np.mean(results_2_active[fluid_i][q]["W_elec"]) for q in heat_loads]
    plt.plot(heat_loads, power_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Environmental Heat Leakage [W]")
plt.ylabel("Required Electrical Power [W]")
plt.title("Effect of Insulation on Refrigeration Power")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: HEAT LEAKAGE VS ELECTRICAL ENERGY
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    energy_values = [results_2_active[fluid_i][q]["E_total"] for q in heat_loads]
    plt.plot(heat_loads, energy_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Environmental Heat Leakage [W]")
plt.ylabel("Total Electrical Energy [kWh]")
plt.title("30-Day Zero-Boil-Off Energy Requirements")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: TRANSIENT PROPELLANT RETENTION

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for Q_test in heat_loads:

        r = results_2_passive[fluid_i][Q_test]
        plt.plot(r["t_days"], r["percent_remaining"], linewidth=2, label=f"{Q_test:.2f} W")
        # Mark liquid depletion event
        if r["depleted"]:
            plt.scatter(r["t_days"][-1], r["percent_remaining"][-1], marker="x", color="black", s=60, zorder=5)
    plt.xlabel("Time [days]")
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title(f"{fluid_i}: Effect of Heat Leakage")
    plt.xlim(0, mission_days)
    plt.ylim(0, 105)
    plt.legend(title="Heat Leakage")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
plt.show()
# CRITICAL HEAT LEAKAGE WITHOUT VENTING
critical_heat_loads = {}
print("\nCRITICAL HEAT LEAKAGE")
print("=" * 50)
for fluid_i in fluids:

    r = results_2_passive[fluid_i][Q_in]
    # Energy required to reach relief pressure [J]
    delta_U_limit = (r["Q_in"] * r["t_open_days"] * 86400)
    # Maximum heat leakage without venting [W]
    Q_critical = (delta_U_limit / (mission_days * 86400))
    # Equivalent critical insulation heat flux
    q_critical = (Q_critical * (1 - f_other) / S_tank)
    critical_heat_loads[fluid_i] = Q_critical
    print(f"\n{fluid_i.upper()}")
    print(f"Maximum heat leakage without venting: " f"{Q_critical:.3f} W")
    print(f"Maximum equivalent MLI heat flux: " f"{q_critical:.3f} W/m^2")
