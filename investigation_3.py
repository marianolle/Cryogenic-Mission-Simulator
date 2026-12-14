#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone tank size sweep.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
import math
from baseline import (
    fluids,
    P0,
    V_tank,
    fill,
    Q_in,
    q_MLI,
    f_other,
    P_relief,
    P_max,
    mission_days,
    T_H,
    eta_COP,
    colors
)
from tank_model import simulate_tank

# INVESTIGATION 3: EFFECT OF TANK SIZING

# Tank volumes to investigate [m^3]
tank_volumes = [0.5, 1.0, V_tank, 2.0, 5.0]
# Initialize dictionaries
tank_geometry = {}
results_3_passive = {}
results_3_active = {}
# CALCULATE TANK GEOMETRY AND HEAT LEAKAGE
print("\nTANK GEOMETRY AND HEAT LEAKAGE")
print("=" * 60)
for V_test in tank_volumes:

    # Tank radius [m]
    r_test = (3 * V_test / (4 * math.pi))**(1/3)
    # Tank diameter [m]
    D_test = 2 * r_test

    # Tank surface area [m^2]
    A_test = 4 * math.pi * r_test**2

    # Surface area to volume ratio [1/m]
    A_V_ratio = A_test / V_test

    # Environmental heat leakage [W]
    Q_test = q_MLI * A_test / (1 - f_other)
    # Store geometry results
    tank_geometry[V_test] = {
        "radius": r_test,
        "diameter": D_test,
        "area": A_test,
        "A_V_ratio": A_V_ratio,
        "Q_in": Q_test
    }
    print(f"\nTank volume: {V_test:.3f} m^3")
    print(f"Tank diameter: {D_test:.3f} m")
    print(f"Surface area: {A_test:.3f} m^2")
    print(f"Surface area/volume: {A_V_ratio:.3f} 1/m")
    print(f"Heat leakage: {Q_test:.3f} W")
# RUN TANK SIZING SIMULATIONS

for fluid_i in fluids:

    results_3_passive[fluid_i] = {}
    results_3_active[fluid_i] = {}
    for V_test in tank_volumes:

        # Heat leakage for current tank size
        Q_test = tank_geometry[V_test]["Q_in"]
        # CASE A: PRESSURE RELIEF ONLY
        rp = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_test,
            fill=fill,
            Q_in=Q_test,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=0.0
        )

        # Heat leakage per kg of initial liquid
        rp["specific_heat_leak"] = (Q_test / rp["m_l0"])
        results_3_passive[fluid_i][V_test] = rp
        # CASE B: ACTIVE REFRIGERATION
        ra = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_test,
            fill=fill,
            Q_in=Q_test,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=Q_test
        )

        # Cold-side temperature [K]
        T_cold = ra["T_history"]
        # Refrigeration COP
        COP_carnot = T_cold / (T_H - T_cold)
        COP_actual = eta_COP * COP_carnot

        # Electrical power [W]
        W_elec = Q_test / COP_actual

        # Heat rejection [W]
        Q_reject = Q_test + W_elec

        # Cumulative electrical energy [kWh]
        E_elec = (W_elec[0] * ra["t_seconds"] / 3.6e6)
        E_total = E_elec[-1]
        # Electrical power per kg of initial liquid
        specific_power = W_elec[0] / ra["m_l0"]
        # Electrical energy per kg of initial liquid
        specific_energy = E_total / ra["m_l0"]
        # Entropy generation [W/K]
        S_gen = (Q_reject / T_H - Q_test / T_cold)
        # Refrigeration energy balance
        refrigeration_error = np.max(np.abs(Q_reject - Q_test - W_elec))
        # Store active refrigeration results
        ra.update({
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
        results_3_active[fluid_i][V_test] = ra
# DISPLAY INVESTIGATION 3 RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 60)
    for V_test in tank_volumes:

        rp = results_3_passive[fluid_i][V_test]
        ra = results_3_active[fluid_i][V_test]
        g = tank_geometry[V_test]
        print(f"\nTANK VOLUME: {V_test:.3f} m^3")
        print("-" * 50)
        print(f"Tank diameter: {g['diameter']:.3f} m")
        print(f"Surface area: {g['area']:.3f} m^2")
        print(f"Surface area/volume: " f"{g['A_V_ratio']:.3f} 1/m")
        print(f"Heat leakage: {g['Q_in']:.3f} W")
        print(f"Initial liquid mass: " f"{rp['m_l0']:.2f} kg")
        print(f"Specific heat leakage: " f"{rp['specific_heat_leak']:.6f} W/kg")
        # PRESSURE RELIEF RESULTS
        print("\nPRESSURE RELIEF ONLY")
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
        print(f"Passive mass balance error: " f"{rp['mass_error']:.6e} kg")
        print(f"Passive energy balance error: " f"{rp['energy_error']:.6e} J")
        print(f"Passive volume balance error: " f"{rp['volume_error']:.6e} m^3")
        print(f"Active mass balance error: " f"{ra['mass_error']:.6e} kg")
        print(f"Active energy balance error: " f"{ra['energy_error']:.6e} J")
        print(f"Active volume balance error: " f"{ra['volume_error']:.6e} m^3")
        print(f"Refrigeration balance error: " f"{ra['refrigeration_error']:.6e} W")
        print(f"Second law satisfied: " f"{ra['second_law']}")
        print(f"Pressure relief limit violated: " f"{rp['pressure_violation']}")
# PLOT 1: SURFACE AREA TO VOLUME RATIO
plt.figure(figsize=(9, 5))
A_V_values = [tank_geometry[v]["A_V_ratio"] for v in tank_volumes]
plt.plot(tank_volumes, A_V_values, marker="o", linewidth=2)
plt.axvline(V_tank, color="black", linestyle="--", label="Reference tank")
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Surface Area / Volume [1/m]")
plt.title("Effect of Tank Size on Surface Area-to-Volume Ratio")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: TOTAL HEAT LEAKAGE
plt.figure(figsize=(9, 5))
Q_values = [tank_geometry[v]["Q_in"] for v in tank_volumes]
plt.plot(tank_volumes, Q_values, marker="o", linewidth=2)
plt.axvline(V_tank, color="black", linestyle="--", label="Reference tank")
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Environmental Heat Leakage [W]")
plt.title("Effect of Tank Size on Total Heat Leakage")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: SPECIFIC HEAT LEAKAGE
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    specific_heat = [results_3_passive[fluid_i][v] ["specific_heat_leak"] for v in tank_volumes]
    plt.plot(tank_volumes, specific_heat, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Heat Leakage per kg of Initial Liquid [W/kg]")
plt.title("Effect of Tank Size on Specific Heat Leakage")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: PROPELLANT RETENTION
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    retention = [results_3_passive[fluid_i][v] ["percent_remaining"][-1] for v in tank_volumes]
    plt.plot(tank_volumes, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axvline(V_tank, color="black", linestyle="--", label="Reference tank")
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Tank Size on 30-Day Propellant Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: PRESSURE RELIEF OPENING TIME
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    opening_times = [results_3_passive[fluid_i][v] ["t_open_days"] for v in tank_volumes]
    plt.plot(tank_volumes, opening_times, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(mission_days, color="black", linestyle="--", label="Mission duration")
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Predicted Valve Opening Time [days]")
plt.title("Effect of Tank Size on Self-Pressurization")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: TOTAL ELECTRICAL POWER
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    power_values = [np.mean(results_3_active[fluid_i][v]["W_elec"]) for v in tank_volumes]
    plt.plot(tank_volumes, power_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Electrical Power [W]")
plt.title("Effect of Tank Size on Refrigeration Power")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 7: SPECIFIC ELECTRICAL ENERGY
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    energy_values = [results_3_active[fluid_i][v] ["specific_energy"] for v in tank_volumes]
    plt.plot(tank_volumes, energy_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Tank Volume [m^3]")
plt.ylabel("Electrical Energy per kg Stored [kWh/kg]")
plt.title("Effect of Tank Size on Refrigeration Efficiency")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 8: TRANSIENT PROPELLANT RETENTION

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for V_test in tank_volumes:

        r = results_3_passive[fluid_i][V_test]
        plt.plot(r["t_days"], r["percent_remaining"], linewidth=2, label=f"{V_test:.3f} m^3")
        if r["depleted"]:
            plt.scatter(r["t_days"][-1], r["percent_remaining"][-1], marker="x", color="black", s=60, zorder=5)
    plt.xlabel("Time [days]")
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title(f"{fluid_i}: Effect of Tank Size on Retention")
    plt.xlim(0, mission_days)
    plt.ylim(0, 105)
    plt.legend(title="Tank Volume")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
plt.show()
# CRITICAL TANK VOLUME WITHOUT VENTING
critical_volumes = {}
print("\nCRITICAL TANK VOLUME")
print("=" * 60)
for fluid_i in fluids:

    # Reference tank simulation
    r_ref = results_3_passive[fluid_i][V_tank]
    t_open_ref = r_ref["t_open_days"]
    # Minimum tank volume required to avoid venting
    V_critical = V_tank * (mission_days / t_open_ref)**3
    # Corresponding tank diameter
    D_critical = 2 * (3 * V_critical / (4 * math.pi))**(1/3)
    critical_volumes[fluid_i] = V_critical
    print(f"\n{fluid_i.upper()}")
    print(f"Reference valve opening time: " f"{t_open_ref:.2f} days")
    print(f"Critical tank volume: " f"{V_critical:.3f} m^3")
    print(f"Corresponding tank diameter: " f"{D_critical:.3f} m")
