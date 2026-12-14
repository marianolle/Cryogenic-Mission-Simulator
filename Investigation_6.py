#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone partial refrigeration sweep.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from scipy.integrate import cumulative_trapezoid
from baseline import (fluids, P0, V_tank, fill, Q_in, P_relief, P_max, mission_days, T_H, eta_COP, colors)
from tank_model import simulate_tank

# INVESTIGATION 6: CRYOCOOLER CAPACITY
cooling_fractions = [0.00, 0.25, 0.50, 0.75, 0.90, 1.00]
results_6 = {}
print("\nCRYOCOOLER CAPACITY INVESTIGATION")
print("=" * 60)
for fraction in cooling_fractions:

    Q_cool = fraction * Q_in
    Q_net = Q_in - Q_cool
    print(f"Cooling fraction: {100*fraction:.0f}% | " f"Cooling: {Q_cool:.3f} W | " f"Net heat: {Q_net:.3f} W")
# REFRIGERATION PERFORMANCE FUNCTION

def add_refrigeration_performance(r):
    # Tank temperature history [K]
    T_cold = r["T_history"]
    # Applied cooling capacity [W]
    Q_cool = r["Q_cool"]
    # Simulation time [s]
    t_seconds = r["t_seconds"]
    # Check valid refrigeration temperatures
    if np.any(T_cold >= T_H):
        raise ValueError("Cold-side temperature must be below " "heat rejection temperature.")
    # Carnot coefficient of performance
    COP_carnot = (T_cold / (T_H - T_cold))
    # Actual coefficient of performance
    COP_actual = eta_COP * COP_carnot

    # Electrical power history [W]
    W_elec = Q_cool / COP_actual

    # Heat rejection history [W]
    Q_reject = Q_cool + W_elec

    # Integrate electrical power [kWh]
    E_elec = cumulative_trapezoid(W_elec, t_seconds, initial=0) / 3.6e6
    E_total = E_elec[-1]
    # Time-averaged electrical power [W]
    duration = t_seconds[-1] - t_seconds[0]
    if duration > 0:

        W_average = (E_total * 3.6e6 / duration)
    else:

        W_average = W_elec[0]
    # Entropy generation [W/K]
    S_gen = (Q_reject / T_H - Q_cool / T_cold)
    # Refrigeration energy balance
    refrigeration_error = np.max(np.abs(Q_reject - Q_cool - W_elec))
    # Store refrigeration results
    r.update({
        "COP_carnot": COP_carnot,
        "COP_actual": COP_actual,
        "W_elec": W_elec,
        "W_average": W_average,
        "W_peak": np.max(W_elec),
        "Q_reject": Q_reject,
        "E_elec": E_elec,
        "E_total": E_total,
        "S_gen": S_gen,
        "second_law": np.all(
            S_gen >= -1e-10
        ),
        "refrigeration_error": refrigeration_error,
        "max_pressure_violation": np.any(
            r["P_history"] > P_max
        )
    })
    return r

# RUN COOLING CAPACITY SIMULATIONS

for fluid_i in fluids:

    results_6[fluid_i] = {}
    for fraction in cooling_fractions:

        Q_cool = fraction * Q_in

        # Run transient tank simulation
        r = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=fill,
            Q_in=Q_in,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=Q_cool
        )

        # Calculate refrigeration performance
        r = add_refrigeration_performance(r)
        # Store cooling fraction
        r["cooling_fraction"] = fraction
        # Specific electrical energy
        r["specific_energy"] = (r["E_total"] / r["m_l0"])
        results_6[fluid_i][fraction] = r
# PROPELLANT SAVINGS AND ENERGY COST

for fluid_i in fluids:

    # Reference case: no refrigeration
    r_passive = results_6[fluid_i][0.0]
    m_passive = (r_passive["m_liquid_history"][-1])
    for fraction in cooling_fractions:

        r = results_6[fluid_i][fraction]
        m_remaining = (r["m_liquid_history"][-1])
        # Additional liquid retained
        m_saved = m_remaining - m_passive

        # Energy required per kg saved
        if m_saved > 1e-8:

            energy_per_kg_saved = (r["E_total"] / m_saved)
            kg_saved_per_kWh = (m_saved / r["E_total"] if r["E_total"] > 0 else np.nan)
        else:

            energy_per_kg_saved = np.nan
            kg_saved_per_kWh = np.nan
        r.update({
            "m_saved": m_saved,
            "energy_per_kg_saved":
                energy_per_kg_saved,
            "kg_saved_per_kWh":
                kg_saved_per_kWh
        })
# DISPLAY INVESTIGATION 6 RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 60)
    for fraction in cooling_fractions:

        r = results_6[fluid_i][fraction]
        print(f"\nCOOLING CAPACITY: " f"{100*fraction:.0f}%")
        print("-" * 50)
        # Thermal conditions
        print(f"Environmental heat leakage: " f"{r['Q_in']:.3f} W")
        print(f"Applied cooling capacity: " f"{r['Q_cool']:.3f} W")
        print(f"Net heat input: " f"{r['Q_net']:.3f} W")
        print(f"Simulation duration: " f"{r['t_days'][-1]:.2f} days")
        # Pressure and temperature

        if r["t_open_days"] <= r["t_days"][-1]:
            print(f"Valve opening time: " f"{r['t_open_days']:.2f} days")
        else:

            print("Valve did not open during simulation.")
        print(f"Final pressure: " f"{r['P_history'][-1]/1000:.2f} kPa")
        print(f"Maximum pressure: " f"{np.max(r['P_history'])/1000:.2f} kPa")
        print(f"Final temperature: " f"{r['T_history'][-1]:.2f} K")
        # Propellant retention
        print("\nPROPELLANT RETENTION")
        print(f"Initial liquid mass: " f"{r['m_l0']:.2f} kg")
        print(f"Remaining liquid mass: " f"{r['m_liquid_history'][-1]:.2f} kg")
        print(f"Liquid mass lost: " f"{r['m_liquid_loss'][-1]:.2f} kg")
        print(f"Liquid retained: " f"{r['percent_remaining'][-1]:.2f}%")
        print(f"Total mass vented: " f"{r['m_vented'][-1]:.2f} kg")
        print(f"Additional liquid saved: " f"{r['m_saved']:.2f} kg")
        print(f"Liquid depleted: " f"{r['depleted']}")
        if r["depleted"]:
            print(f"Time until depletion: " f"{r['t_depletion_days']:.2f} days")
        # Refrigeration performance
        print("\nREFRIGERATION PERFORMANCE")
        print(f"Initial actual COP: " f"{r['COP_actual'][0]:.6f}")
        print(f"Final actual COP: " f"{r['COP_actual'][-1]:.6f}")
        print(f"Initial electrical power: " f"{r['W_elec'][0]:.2f} W")
        print(f"Final electrical power: " f"{r['W_elec'][-1]:.2f} W")
        print(f"Average electrical power: " f"{r['W_average']:.2f} W")
        print(f"Peak electrical power: " f"{r['W_peak']:.2f} W")
        print(f"Total electrical energy: " f"{r['E_total']:.2f} kWh")
        print(f"Specific electrical energy: " f"{r['specific_energy']:.6f} kWh/kg")
        if np.isfinite(r["energy_per_kg_saved"]):
            print(f"Energy per kg of liquid saved: " f"{r['energy_per_kg_saved']:.4f} kWh/kg")
            print(f"Liquid saved per kWh: " f"{r['kg_saved_per_kWh']:.4f} kg/kWh")
        # Model verification
        print("\nMODEL VERIFICATION")
        print(f"Mass balance error: " f"{r['mass_error']:.6e} kg")
        print(f"Energy balance error: " f"{r['energy_error']:.6e} J")
        print(f"Volume balance error: " f"{r['volume_error']:.6e} m^3")
        print(f"Refrigeration balance error: " f"{r['refrigeration_error']:.6e} W")
        print(f"Minimum entropy generation: " f"{np.min(r['S_gen']):.6f} W/K")
        print(f"Second law satisfied: " f"{r['second_law']}")
        print(f"Relief pressure violated: " f"{r['pressure_violation']}")
        print(f"Maximum pressure violated: " f"{r['max_pressure_violation']}")
# MINIMUM COOLING TO AVOID VENTING
critical_cooling = {}
print("\nMINIMUM COOLING TO AVOID VENTING")
print("=" * 60)
for fluid_i in fluids:

    r_passive = results_6[fluid_i][0.0]
    # Energy required to reach relief pressure [J]
    delta_U_relief = (Q_in * r_passive["t_open_days"] * 86400)
    # Mission duration [s]
    t_mission = mission_days * 86400

    # Maximum net heat input without venting [W]
    Q_net_critical = (delta_U_relief / t_mission)
    # Minimum cooling capacity [W]
    Q_cool_min = max(0.0, Q_in - Q_net_critical)
    # Required cooling fraction
    fraction_min = Q_cool_min / Q_in

    # Verify analytical prediction
    r_critical = simulate_tank(
        fluid=fluid_i,
        P0=P0,
        V_tank=V_tank,
        fill=fill,
        Q_in=Q_in,
        P_set=P_relief,
        mission_days=mission_days,
        Q_cool=Q_cool_min
    )
    r_critical = add_refrigeration_performance(r_critical)
    # Compare against full refrigeration
    r_full = results_6[fluid_i][1.0]
    energy_saved = (r_full["E_total"] - r_critical["E_total"])
    energy_reduction = (100 * energy_saved / r_full["E_total"])
    critical_cooling[fluid_i] = {
        "Q_cool_min": Q_cool_min,
        "fraction_min": fraction_min,
        "energy_saved": energy_saved,
        "energy_reduction": energy_reduction,
        "results": r_critical
    }
    print(f"\n{fluid_i.upper()}")
    print(f"Minimum cooling capacity: " f"{Q_cool_min:.4f} W")
    print(f"Minimum cooling fraction: " f"{100*fraction_min:.2f}%")
    print(f"Predicted valve opening time: " f"{r_critical['t_open_days']:.4f} days")
    print(f"Final pressure: " f"{r_critical['P_history'][-1]/1000:.2f} kPa")
    print(f"Total mass vented: " f"{r_critical['m_vented'][-1]:.8f} kg")
    print(f"Liquid retained: " f"{r_critical['percent_remaining'][-1]:.4f}%")
    print(f"Average electrical power: " f"{r_critical['W_average']:.2f} W")
    print(f"Total electrical energy: " f"{r_critical['E_total']:.2f} kWh")
    print(f"Energy saved vs full refrigeration: " f"{energy_saved:.2f} kWh")
    print(f"Electrical energy reduction: " f"{energy_reduction:.2f}%")
# PLOT 1: PROPELLANT RETENTION
cooling_percent = (np.array(cooling_fractions) * 100)
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    retention = [results_6[fluid_i][f] ["percent_remaining"][-1]  for f in cooling_fractions]
    plt.plot(cooling_percent, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Cooling Capacity [% of Heat Leakage]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Cooling Capacity on Propellant Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: ELECTRICAL ENERGY
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    energy = [results_6[fluid_i][f]["E_total"]  for f in cooling_fractions]
    plt.plot(cooling_percent, energy, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Cooling Capacity [% of Heat Leakage]")
plt.ylabel("Electrical Energy [kWh]")
plt.title("Effect of Cooling Capacity on Energy Consumption")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: TOTAL MASS VENTED
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    vented = []
    for f in cooling_fractions:

        r = results_6[fluid_i][f]
        if r["depleted"]:
            vented.append(np.nan)
        else:

            vented.append(r["m_vented"][-1])
    plt.plot(cooling_percent, vented, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Cooling Capacity [% of Heat Leakage]")
plt.ylabel("Total Mass Vented [kg]")
plt.title("Effect of Refrigeration on Propellant Venting")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: ENERGY-RETENTION TRADE-OFF
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    energy = [results_6[fluid_i][f]["E_total"]  for f in cooling_fractions]
    retention = [results_6[fluid_i][f] ["percent_remaining"][-1]  for f in cooling_fractions]
    plt.plot(energy, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
    # Label cooling fractions
    for i, fraction in enumerate(cooling_fractions):
        plt.annotate(
            f"{100*fraction:.0f}%",
            (energy[i], retention[i]),
            xytext=(4, 5),
            textcoords="offset points",
            fontsize=8
        )
plt.xlabel("Electrical Energy [kWh]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Energy Consumption vs. Propellant Conservation")
plt.ylim(0, 108)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: ENERGY PER KG SAVED
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    energy_per_kg = [results_6[fluid_i][f] ["energy_per_kg_saved"]  for f in cooling_fractions]
    plt.plot(cooling_percent, energy_per_kg, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Cooling Capacity [% of Heat Leakage]")
plt.ylabel("Electrical Energy per kg Saved [kWh/kg]")
plt.title("Energy Efficiency of Propellant Preservation")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: FINAL TANK PRESSURE
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    final_pressure = []
    for f in cooling_fractions:

        r = results_6[fluid_i][f]
        if r["depleted"]:
            final_pressure.append(np.nan)
        else:

            final_pressure.append(r["P_history"][-1] / 1000)
    plt.plot(cooling_percent, final_pressure, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(P_relief / 1000, color="black", linestyle="--", label="Relief pressure")
plt.axhline(P0 / 1000, color="gray", linestyle=":", label="Initial pressure")
plt.xlabel("Cooling Capacity [% of Heat Leakage]")
plt.ylabel("Final Tank Pressure [kPa]")
plt.title("Effect of Cooling Capacity on Tank Pressure")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 7: TRANSIENT PROPELLANT RETENTION

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for fraction in cooling_fractions:

        r = results_6[fluid_i][fraction]
        plt.plot(r["t_days"], r["percent_remaining"], linewidth=2, label=f"{100*fraction:.0f}% cooling")
        if r["depleted"]:
            plt.scatter(r["t_days"][-1], r["percent_remaining"][-1], marker="x", color="black", s=60, zorder=5)
    plt.xlabel("Time [days]")
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title(f"{fluid_i}: Effect of Cooling Capacity")
    plt.xlim(0, mission_days)
    plt.ylim(0, 105)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 8: TRANSIENT PRESSURE

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for fraction in cooling_fractions:

        r = results_6[fluid_i][fraction]
        plt.plot(r["t_days"], r["P_history"] / 1000, linewidth=2, label=f"{100*fraction:.0f}% cooling")
    plt.axhline(P_relief / 1000, color="black", linestyle="--", label="Relief pressure")
    plt.xlabel("Time [days]")
    plt.ylabel("Tank Pressure [kPa]")
    plt.title(f"{fluid_i}: Pressure Under Partial Cooling")
    plt.xlim(0, mission_days)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 9: TRANSIENT ELECTRICAL POWER

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for fraction in cooling_fractions:

        r = results_6[fluid_i][fraction]
        plt.plot(r["t_days"], r["W_elec"], linewidth=2, label=f"{100*fraction:.0f}% cooling")
    plt.xlabel("Time [days]")
    plt.ylabel("Electrical Power [W]")
    plt.title(f"{fluid_i}: Transient Refrigeration Power")
    plt.xlim(0, mission_days)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 10: CRITICAL COOLING CAPACITY
minimum_cooling = [100 * critical_cooling[fluid_i]["fraction_min"]  for fluid_i in fluids]
plt.figure(figsize=(8, 5))
bars = plt.bar(fluids,  minimum_cooling,  color=[colors[f] for f in fluids])
plt.bar_label(bars, fmt="%.2f%%", padding=4)
plt.axhline(100, color="black", linestyle="--", label="Full refrigeration")
plt.ylabel("Required Cooling Capacity [%]")
plt.title("Minimum Refrigeration Required to Prevent Venting")
plt.ylim(0, 110)
plt.legend()
plt.grid(True, axis="y", alpha=0.3)
plt.tight_layout()
# PLOT 11: ENERGY SAVINGS
x = np.arange(len(fluids))
width = 0.35
full_energy = [results_6[f][1.0]["E_total"]  for f in fluids]
minimum_energy = [critical_cooling[f]["results"]["E_total"]  for f in fluids]
plt.figure(figsize=(9, 5))
plt.bar(x - width/2, full_energy, width, label="Full refrigeration")
plt.bar(x + width/2, minimum_energy, width, label="Minimum cooling without venting")
plt.xticks(x, fluids)
plt.ylabel("Electrical Energy [kWh]")
plt.title("Full Refrigeration vs. Minimum No-Venting Cooling")
plt.legend()
plt.grid(True, axis="y", alpha=0.3)
plt.tight_layout()
plt.show()
# COOLING PERFORMANCE SUMMARY
print("\nCOOLING PERFORMANCE SUMMARY")
print("=" * 60)
for fluid_i in fluids:

    cases = results_6[fluid_i]
    # Highest liquid retention
    best_retention = max(cases,  key=lambda f: cases[f] ["percent_remaining"][-1])
    # Valid energy efficiency cases
    efficiency_cases = {
        f: r
        for f, r in cases.items()
        if (
            not r["depleted"]
            and np.isfinite(
                r["energy_per_kg_saved"]
            )
        )
    }

    # Lowest cooling capacity retaining
    # at least 95% of initial liquid
    target_cases = [f  for f, r in cases.items()  if (not r["depleted"] and r["percent_remaining"][-1] >= 95)]
    print(f"\n{fluid_i.upper()}")
    print(f"Highest retention cooling capacity: " f"{100*best_retention:.0f}%")
    if efficiency_cases:

        best_efficiency = min(efficiency_cases,  key=lambda f: efficiency_cases[f] ["energy_per_kg_saved"])
        print(f"Most energy-efficient tested cooling: " f"{100*best_efficiency:.0f}%")
        print(f"Minimum energy per kg saved: " f"{cases[best_efficiency]['energy_per_kg_saved']:.4f}" " kWh/kg")
    if target_cases:

        # Choose the lowest-energy tested case
        # that satisfies the retention target
        best_target = min(target_cases,  key=lambda f: cases[f]["E_total"])
        print(f"Lowest-energy tested cooling for " f"95% retention: " f"{100*best_target:.0f}%")
        print(f"Electrical energy required: " f"{cases[best_target]['E_total']:.2f} kWh")
    print(
        f"Analytical minimum cooling without venting: "
        f"{100*critical_cooling[fluid_i]['fraction_min']:.2f}%"
    )
    print(f"Energy reduction at no-venting threshold: " f"{critical_cooling[fluid_i]['energy_reduction']:.2f}%")
