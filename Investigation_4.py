#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone initial fill fraction sweep.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from CoolProp.CoolProp import PropsSI
from baseline import (fluids, P0, V_tank, fill, Q_in, P_relief, P_max, mission_days, T_H, eta_COP, colors)
from tank_model import simulate_tank

# INVESTIGATION 4: INITIAL FILL FRACTION
fill_fractions = [0.25, 0.50, 0.65, fill, 0.90, 0.95]
results_4_passive = {}
results_4_active = {}
unsupported_cases = []
# MAXIMUM TWO-PHASE FILL FRACTION
fill_limits = {}
print("\nMAXIMUM TWO-PHASE FILL FRACTIONS")
print("=" * 60)
for fluid_i in fluids:

    # Initial saturation densities
    rho_l0 = PropsSI("D", "P", P0, "Q", 0, fluid_i)
    rho_v0 = PropsSI("D", "P", P0, "Q", 1, fluid_i)
    # Saturated liquid density at relief pressure
    rho_l_relief = PropsSI("D", "P", P_relief, "Q", 0, fluid_i)
    # Maximum initial fill fraction
    f_max = ((rho_l_relief - rho_v0) / (rho_l0 - rho_v0))
    fill_limits[fluid_i] = f_max
    print(f"\n{fluid_i.upper()}")
    print(f"Maximum two-phase fill fraction: " f"{100 * f_max:.2f}%")
    print(f"Minimum initial ullage fraction: " f"{100 * (1 - f_max):.2f}%")
# RUN FILL FRACTION SIMULATIONS

for fluid_i in fluids:

    results_4_passive[fluid_i] = {}
    results_4_active[fluid_i] = {}
    for f_test in fill_fractions:

        # CASE A: PRESSURE RELIEF ONLY

        if f_test < fill_limits[fluid_i]:
            rp = simulate_tank(
                fluid=fluid_i,
                P0=P0,
                V_tank=V_tank,
                fill=f_test,
                Q_in=Q_in,
                P_set=P_relief,
                mission_days=mission_days,
                Q_cool=0.0
            )

            # Initial liquid and ullage volumes
            rp["V_liquid0"] = f_test * V_tank
            rp["V_ullage0"] = ((1 - f_test) * V_tank)
            # Heat leakage per kg of initial liquid
            rp["specific_heat_leak"] = (Q_in / rp["m_l0"])
            results_4_passive[fluid_i][f_test] = rp
        else:

            # Existing model cannot represent
            # compressed-liquid conditions
            results_4_passive[fluid_i][f_test] = None
            unsupported_cases.append((fluid_i, f_test))
        # CASE B: ACTIVE REFRIGERATION
        ra = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=f_test,
            Q_in=Q_in,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=Q_in
        )

        # Cold-side temperature
        T_cold = ra["T_history"]
        # Refrigeration COP
        COP_carnot = T_cold / (T_H - T_cold)
        COP_actual = eta_COP * COP_carnot

        # Electrical power [W]
        W_elec = Q_in / COP_actual

        # Heat rejection [W]
        Q_reject = Q_in + W_elec

        # Cumulative electrical energy [kWh]
        E_elec = (W_elec[0] * ra["t_seconds"] / 3.6e6)
        E_total = E_elec[-1]
        # Specific refrigeration requirements
        specific_power = W_elec[0] / ra["m_l0"]
        specific_energy = E_total / ra["m_l0"]
        # Entropy generation
        S_gen = (Q_reject / T_H - Q_in / T_cold)
        # Refrigeration energy balance
        refrigeration_error = np.max(np.abs(Q_reject - Q_in - W_elec))
        # Store additional results
        ra.update({
            "V_liquid0": f_test * V_tank,
            "V_ullage0": (
                (1 - f_test) * V_tank
            ),
            "specific_heat_leak": (
                Q_in / ra["m_l0"]
            ),
            "COP_carnot": COP_carnot,
            "COP_actual": COP_actual,
            "W_elec": W_elec,
            "Q_reject": Q_reject,
            "E_elec": E_elec,
            "E_total": E_total,
            "specific_power": specific_power,
            "specific_energy": specific_energy,
            "S_gen": S_gen,
            "second_law": np.all(S_gen >= 0),
            "refrigeration_error": refrigeration_error
        })
        results_4_active[fluid_i][f_test] = ra
# DISPLAY INVESTIGATION 4 RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 60)
    for f_test in fill_fractions:

        rp = results_4_passive[fluid_i][f_test]
        ra = results_4_active[fluid_i][f_test]
        print(f"\nINITIAL FILL: {100*f_test:.1f}%")
        print("-" * 50)
        print(f"Initial ullage fraction: " f"{100*(1-f_test):.1f}%")
        print(f"Initial liquid volume: " f"{ra['V_liquid0']:.4f} m^3")
        print(f"Initial ullage volume: " f"{ra['V_ullage0']:.4f} m^3")
        print(f"Initial liquid mass: " f"{ra['m_l0']:.2f} kg")
        print(f"Initial vapor mass: " f"{ra['m_v0']:.4f} kg")
        print(f"Specific heat leakage: " f"{ra['specific_heat_leak']:.6f} W/kg")
        # PRESSURE RELIEF RESULTS
        print("\nPRESSURE RELIEF ONLY")
        if rp is None:

            print("Case outside supported two-phase " "model range.")
            print("Compressed-liquid modeling " "may be required.")
        else:

            if rp["t_open_days"] <= rp["t_days"][-1]:
                print(f"Valve opening time: " f"{rp['t_open_days']:.2f} days")
            else:

                print("Valve did not open during simulation.")
            print(f"Simulation duration: " f"{rp['t_days'][-1]:.2f} days")
            print(f"Final pressure: " f"{rp['P_history'][-1]/1000:.2f} kPa")
            print(f"Final temperature: " f"{rp['T_history'][-1]:.2f} K")
            print(f"Remaining liquid: " f"{rp['m_liquid_history'][-1]:.2f} kg")
            print(f"Liquid mass lost: " f"{rp['m_liquid_loss'][-1]:.2f} kg")
            print(f"Liquid retained: " f"{rp['percent_remaining'][-1]:.2f}%")
            print(f"Total mass vented: " f"{rp['m_vented'][-1]:.2f} kg")
            print(f"Liquid depleted: {rp['depleted']}")
            if rp["depleted"]:
                print(f"Time until depletion: " f"{rp['t_depletion_days']:.2f} days")
        # ACTIVE REFRIGERATION RESULTS
        print("\nACTIVE REFRIGERATION")
        print(f"Electrical power: " f"{np.mean(ra['W_elec']):.2f} W")
        print(f"Total electrical energy: " f"{ra['E_total']:.2f} kWh")
        print(f"Specific electrical power: " f"{ra['specific_power']:.6f} W/kg")
        print(f"Specific electrical energy: " f"{ra['specific_energy']:.6f} kWh/kg")
        print(f"Heat rejection: " f"{np.mean(ra['Q_reject']):.2f} W")
        print(f"Liquid retained: " f"{ra['percent_remaining'][-1]:.2f}%")
        # MODEL VERIFICATION
        print("\nMODEL VERIFICATION")
        if rp is not None:

            print(f"Passive mass balance error: " f"{rp['mass_error']:.6e} kg")
            print(f"Passive energy balance error: " f"{rp['energy_error']:.6e} J")
            print(f"Passive volume balance error: " f"{rp['volume_error']:.6e} m^3")
            print(f"Pressure relief limit violated: " f"{rp['pressure_violation']}")
        print(f"Active mass balance error: " f"{ra['mass_error']:.6e} kg")
        print(f"Active energy balance error: " f"{ra['energy_error']:.6e} J")
        print(f"Active volume balance error: " f"{ra['volume_error']:.6e} m^3")
        print(f"Refrigeration balance error: " f"{ra['refrigeration_error']:.6e} W")
        print(f"Second law satisfied: " f"{ra['second_law']}")
# PLOT 1: INITIAL PROPELLANT MASS
fill_percent = np.array(fill_fractions) * 100
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    initial_mass = [results_4_active[fluid_i][f]["m_l0"] for f in fill_fractions]
    plt.plot(fill_percent, initial_mass, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axvline(100 * fill, color="black", linestyle="--", label="Reference fill")
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Initial Liquid Mass [kg]")
plt.title("Effect of Fill Fraction on Propellant Capacity")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: SPECIFIC HEAT LEAKAGE
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    specific_heat = [results_4_active[fluid_i][f] ["specific_heat_leak"] for f in fill_fractions]
    plt.plot(fill_percent, specific_heat, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Heat Leakage per kg [W/kg]")
plt.title("Effect of Fill Fraction on Specific Heat Leakage")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: VALVE OPENING TIME
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    opening_times = []
    for f in fill_fractions:

        r = results_4_passive[fluid_i][f]
        if r is None:
            opening_times.append(np.nan)
        else:
            opening_times.append(r["t_open_days"])
    plt.plot(fill_percent, opening_times, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(mission_days, color="black", linestyle="--", label="Mission duration")
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Predicted Valve Opening Time [days]")
plt.title("Effect of Fill Fraction on Self-Pressurization")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: PROPELLANT RETENTION
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    retention = []
    for f in fill_fractions:

        r = results_4_passive[fluid_i][f]
        if r is None:
            retention.append(np.nan)
        else:
            retention.append(r["percent_remaining"][-1])
    plt.plot(fill_percent, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axvline(100 * fill, color="black", linestyle="--", label="Reference fill")
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Fill Fraction on 30-Day Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: REMAINING LIQUID MASS
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    remaining_mass = []
    for f in fill_fractions:

        r = results_4_passive[fluid_i][f]
        if r is None:
            remaining_mass.append(np.nan)
        else:
            remaining_mass.append(r["m_liquid_history"][-1])
    plt.plot(fill_percent, remaining_mass, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Remaining Liquid Mass [kg]")
plt.title("Effect of Fill Fraction on Available Propellant")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: REFRIGERATION POWER
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    power_values = [np.mean(results_4_active[fluid_i][f]["W_elec"]) for f in fill_fractions]
    plt.plot(fill_percent, power_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Electrical Power [W]")
plt.title("Effect of Fill Fraction on Refrigeration Power")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 7: SPECIFIC REFRIGERATION ENERGY
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    specific_energy = [results_4_active[fluid_i][f] ["specific_energy"] for f in fill_fractions]
    plt.plot(fill_percent, specific_energy, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Initial Liquid Fill [%]")
plt.ylabel("Electrical Energy per kg Stored [kWh/kg]")
plt.title("Effect of Fill Fraction on Storage Efficiency")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 8: TRANSIENT PROPELLANT RETENTION

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for f_test in fill_fractions:

        r = results_4_passive[fluid_i][f_test]
        if r is None:
            continue
        plt.plot(r["t_days"], r["percent_remaining"], linewidth=2, label=f"{100*f_test:.0f}% fill")
        if r["depleted"]:
            plt.scatter(r["t_days"][-1], r["percent_remaining"][-1], marker="x", color="black", s=60, zorder=5)
    plt.xlabel("Time [days]")
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title(f"{fluid_i}: Effect of Initial Fill Fraction")
    plt.xlim(0, mission_days)
    plt.ylim(0, 105)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 9: TRANSIENT PRESSURE

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for f_test in fill_fractions:

        r = results_4_passive[fluid_i][f_test]
        if r is None:
            continue
        plt.plot(r["t_days"], r["P_history"] / 1000, linewidth=2, label=f"{100*f_test:.0f}% fill")
    plt.axhline(P_relief / 1000, color="black", linestyle="--", label="Relief pressure")
    plt.xlabel("Time [days]")
    plt.ylabel("Tank Pressure [kPa]")
    plt.title(f"{fluid_i}: Effect of Fill on Self-Pressurization")
    plt.xlim(0, mission_days)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
plt.show()
# FILL FRACTION PERFORMANCE SUMMARY
print("\nFILL FRACTION PERFORMANCE SUMMARY")
print("=" * 60)
for fluid_i in fluids:

    valid_results = {f: r for f, r in results_4_passive[fluid_i].items() if r is not None}
    if not valid_results:
        continue

    # Highest percentage retention
    best_retention = max(valid_results, key=lambda f: valid_results[f] ["percent_remaining"][-1])
    # Greatest remaining liquid mass
    best_mass = max(valid_results, key=lambda f: valid_results[f] ["m_liquid_history"][-1])
    # Longest time before valve opening
    best_pressure = max(valid_results, key=lambda f: valid_results[f] ["t_open_days"])
    # Lowest specific refrigeration energy
    best_energy = min(results_4_active[fluid_i], key=lambda f: results_4_active[fluid_i][f] ["specific_energy"])
    print(f"\n{fluid_i.upper()}")
    print(f"Maximum two-phase fill: " f"{100*fill_limits[fluid_i]:.2f}%")
    print(f"Best percentage retention fill: " f"{100*best_retention:.1f}%")
    print(f"Best remaining liquid mass fill: " f"{100*best_mass:.1f}%")
    print(f"Longest valve opening time fill: " f"{100*best_pressure:.1f}%")
    print(f"Lowest specific refrigeration energy fill: " f"{100*best_energy:.1f}%")
# REPORT UNSUPPORTED CASES
print("\nUNSUPPORTED PASSIVE CASES")
print("=" * 60)
if unsupported_cases:

    for fluid_i, f_test in unsupported_cases:

        print(f"{fluid_i}: {100*f_test:.1f}% fill " "requires additional phase modeling.")
else:

    print("All tested cases supported.")
