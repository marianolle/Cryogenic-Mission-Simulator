#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone relief pressure sweep.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from CoolProp.CoolProp import PropsSI
from baseline import (fluids, P0, V_tank, fill, Q_in, P_relief, P_max, mission_days, T_H, eta_COP, colors)
from tank_model import simulate_tank

# INVESTIGATION 5: PRESSURE RELIEF THRESHOLD
relief_pressures = [150000, 200000, P_relief, 300000, 325000]
results_5_passive = {}
results_5_active = {}
unsupported_cases = []
# RUN PRESSURE RELIEF SIMULATIONS

for fluid_i in fluids:

    results_5_passive[fluid_i] = {}
    results_5_active[fluid_i] = {}
    # Initial saturation densities
    rho_l0 = PropsSI("D", "P", P0, "Q", 0, fluid_i)
    rho_v0 = PropsSI("D", "P", P0, "Q", 1, fluid_i)
    for P_test in relief_pressures:

        # Check allowable pressure range
        if not P0 < P_test < P_max:

            raise ValueError("Relief pressure outside allowable range.")
        # Saturation properties at relief pressure
        T_relief = PropsSI("T", "P", P_test, "Q", 0, fluid_i)
        rho_l_relief = PropsSI("D", "P", P_test, "Q", 0, fluid_i)
        # Maximum supported two-phase fill
        f_max = ((rho_l_relief - rho_v0) / (rho_l0 - rho_v0))
        # Pressure margin relative to assumed limit
        pressure_margin = P_max - P_test

        # CASE A: PRESSURE RELIEF ONLY

        if fill < f_max:

            rp = simulate_tank(
                fluid=fluid_i,
                P0=P0,
                V_tank=V_tank,
                fill=fill,
                Q_in=Q_in,
                P_set=P_test,
                mission_days=mission_days,
                Q_cool=0.0
            )
            rp.update({
                "f_max": f_max,
                "T_relief": T_relief,
                "pressure_margin": pressure_margin,
                "actual_pressure_margin": (
                    P_max - np.max(rp["P_history"])
                ),
                "max_pressure_violation": np.any(
                    rp["P_history"] > P_max
                )
            })
            results_5_passive[fluid_i][P_test] = rp
        else:

            results_5_passive[fluid_i][P_test] = None
            unsupported_cases.append((fluid_i, P_test))
        # CASE B: ACTIVE REFRIGERATION
        ra = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=fill,
            Q_in=Q_in,
            P_set=P_test,
            mission_days=mission_days,
            Q_cool=Q_in
        )
        T_cold = ra["T_history"]
        # Refrigeration performance
        COP_carnot = T_cold / (T_H - T_cold)
        COP_actual = eta_COP * COP_carnot
        W_elec = Q_in / COP_actual
        Q_reject = Q_in + W_elec

        # Cumulative electrical energy [kWh]
        E_elec = (W_elec[0] * ra["t_seconds"] / 3.6e6)
        # Entropy generation
        S_gen = (Q_reject / T_H - Q_in / T_cold)
        refrigeration_error = np.max(np.abs(Q_reject - Q_in - W_elec))
        ra.update({
            "f_max": f_max,
            "T_relief": T_relief,
            "pressure_margin": pressure_margin,
            "COP_carnot": COP_carnot,
            "COP_actual": COP_actual,
            "W_elec": W_elec,
            "Q_reject": Q_reject,
            "E_elec": E_elec,
            "E_total": E_elec[-1],
            "S_gen": S_gen,
            "second_law": np.all(S_gen >= 0),
            "refrigeration_error": refrigeration_error,
            "max_pressure_violation": np.any(
                ra["P_history"] > P_max
            )
        })
        results_5_active[fluid_i][P_test] = ra
# DISPLAY INVESTIGATION 5 RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 60)
    for P_test in relief_pressures:

        rp = results_5_passive[fluid_i][P_test]
        ra = results_5_active[fluid_i][P_test]
        print(f"\nRELIEF PRESSURE: " f"{P_test/1000:.2f} kPa")
        print("-" * 50)
        print(f"Relief saturation temperature: " f"{ra['T_relief']:.2f} K")
        print(f"Maximum two-phase fill fraction: " f"{100*ra['f_max']:.2f}%")
        print(f"Relief pressure margin: " f"{ra['pressure_margin']/1000:.2f} kPa")
        # PASSIVE RESULTS
        print("\nPRESSURE RELIEF ONLY")
        if rp is None:

            print("Case outside supported two-phase " "model range.")
        else:

            print(f"Predicted valve opening time: " f"{rp['t_open_days']:.2f} days")
            print(f"Valve opened during simulation: " f"{rp['t_open_days'] <= rp['t_days'][-1]}")
            print(f"Simulation duration: " f"{rp['t_days'][-1]:.2f} days")
            print(f"Final pressure: " f"{rp['P_history'][-1]/1000:.2f} kPa")
            print(f"Final temperature: " f"{rp['T_history'][-1]:.2f} K")
            print(f"Initial liquid mass: " f"{rp['m_l0']:.2f} kg")
            print(f"Remaining liquid mass: " f"{rp['m_liquid_history'][-1]:.2f} kg")
            print(f"Liquid mass lost: " f"{rp['m_liquid_loss'][-1]:.2f} kg")
            print(f"Liquid retained: " f"{rp['percent_remaining'][-1]:.2f}%")
            print(f"Total mass vented: " f"{rp['m_vented'][-1]:.2f} kg")
            print(f"Actual pressure margin: " f"{rp['actual_pressure_margin']/1000:.2f} kPa")
            print(f"Liquid depleted: {rp['depleted']}")
            if rp["depleted"]:
                print(f"Time until depletion: " f"{rp['t_depletion_days']:.2f} days")
        # ACTIVE REFRIGERATION RESULTS
        print("\nACTIVE REFRIGERATION")
        print(f"Final pressure: " f"{ra['P_history'][-1]/1000:.2f} kPa")
        print(f"Final temperature: " f"{ra['T_history'][-1]:.2f} K")
        print(f"Electrical power: " f"{np.mean(ra['W_elec']):.2f} W")
        print(f"Total electrical energy: " f"{ra['E_total']:.2f} kWh")
        print(f"Liquid retained: " f"{ra['percent_remaining'][-1]:.2f}%")
        # MODEL VERIFICATION
        print("\nMODEL VERIFICATION")
        if rp is not None:

            print(f"Passive mass balance error: " f"{rp['mass_error']:.6e} kg")
            print(f"Passive energy balance error: " f"{rp['energy_error']:.6e} J")
            print(f"Passive volume balance error: " f"{rp['volume_error']:.6e} m^3")
            print(f"Relief pressure violated: " f"{rp['pressure_violation']}")
            print(f"Maximum pressure violated: " f"{rp['max_pressure_violation']}")
        print(f"Active mass balance error: " f"{ra['mass_error']:.6e} kg")
        print(f"Active energy balance error: " f"{ra['energy_error']:.6e} J")
        print(f"Active volume balance error: " f"{ra['volume_error']:.6e} m^3")
        print(f"Refrigeration balance error: " f"{ra['refrigeration_error']:.6e} W")
        print(f"Second law satisfied: " f"{ra['second_law']}")
# PLOT 1: VALVE OPENING TIME
pressure_kPa = np.array(relief_pressures) / 1000
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    opening_times = []
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None:
            opening_times.append(np.nan)
        else:
            opening_times.append(r["t_open_days"])
    plt.plot(pressure_kPa, opening_times, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(mission_days, color="black", linestyle="--", label="Mission duration")
plt.axvline(P_relief/1000, color="gray", linestyle=":", label="Reference relief pressure")
plt.xlabel("Relief Pressure [kPa]")
plt.ylabel("Predicted Valve Opening Time [days]")
plt.title("Effect of Relief Pressure on Valve Opening Time")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: PROPELLANT RETENTION
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    retention = []
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None:
            retention.append(np.nan)
        else:
            retention.append(r["percent_remaining"][-1])
    plt.plot(pressure_kPa, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axvline(P_relief/1000, color="black", linestyle="--", label="Reference relief pressure")
plt.xlabel("Relief Pressure [kPa]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Relief Pressure on 30-Day Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: TOTAL MASS VENTED
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    vented_mass = []
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None or r["depleted"]:
            # Full mission venting is unknown
            # after complete liquid depletion
            vented_mass.append(np.nan)
        else:
            vented_mass.append(r["m_vented"][-1])
    plt.plot(pressure_kPa, vented_mass, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Relief Pressure [kPa]")
plt.ylabel("Total Mass Vented [kg]")
plt.title("Effect of Relief Pressure on 30-Day Mass Loss")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: SATURATION TEMPERATURE
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    relief_temperatures = [results_5_active[fluid_i][P_test]["T_relief"] for P_test in relief_pressures]
    plt.plot(pressure_kPa, relief_temperatures, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Relief Pressure [kPa]")
plt.ylabel("Saturation Temperature [K]")
plt.title("Saturation Temperature at Relief Pressure")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: MAXIMUM TWO-PHASE FILL
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    maximum_fills = [100 * results_5_active[fluid_i][P_test]["f_max"] for P_test in relief_pressures]
    plt.plot(pressure_kPa, maximum_fills, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.axhline(100*fill, color="black", linestyle="--", label="Reference initial fill")
plt.xlabel("Relief Pressure [kPa]")
plt.ylabel("Maximum Two-Phase Fill [%]")
plt.title("Effect of Relief Pressure on Required Ullage")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: PRESSURE MARGIN TRADE-OFF
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    margins = []
    retention = []
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None:
            continue
        margins.append(r["pressure_margin"]/1000)
        retention.append(r["percent_remaining"][-1])
    plt.plot(margins, retention, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Relief Setpoint Pressure Margin [kPa]")
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Propellant Retention vs. Pressure Margin")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 7: TRANSIENT PRESSURE

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None:
            continue
        plt.plot(r["t_days"], r["P_history"]/1000, linewidth=2, label=f"{P_test/1000:.0f} kPa relief")
    plt.axhline(P_max/1000, color="red", linestyle="--", label="Assumed maximum pressure")
    plt.xlabel("Time [days]")
    plt.ylabel("Tank Pressure [kPa]")
    plt.title(f"{fluid_i}: Transient Pressure Evolution")
    plt.xlim(0, mission_days)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 8: TRANSIENT PROPELLANT RETENTION

for fluid_i in fluids:

    plt.figure(figsize=(9, 5))
    for P_test in relief_pressures:

        r = results_5_passive[fluid_i][P_test]
        if r is None:
            continue
        plt.plot(r["t_days"], r["percent_remaining"], linewidth=2, label=f"{P_test/1000:.0f} kPa relief")
        if r["depleted"]:
            plt.scatter(r["t_days"][-1], r["percent_remaining"][-1], marker="x", color="black", s=60, zorder=5)
    plt.xlabel("Time [days]")
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title(f"{fluid_i}: Effect of Relief Pressure")
    plt.xlim(0, mission_days)
    plt.ylim(0, 105)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 9: ELEVATED TEMPERATURE COOLING
elevated_cooling = {}
plt.figure(figsize=(9, 5))
for fluid_i in fluids:

    elevated_cooling[fluid_i] = {}
    power_values = []
    for P_test in relief_pressures:

        T_storage = PropsSI("T", "P", P_test, "Q", 0, fluid_i)
        COP_carnot = (T_storage / (T_H - T_storage))
        COP_actual = eta_COP * COP_carnot
        W_elec = Q_in / COP_actual
        E_total = (W_elec * mission_days * 86400 / 3.6e6)
        elevated_cooling[fluid_i][P_test] = {
            "T_storage": T_storage,
            "COP_actual": COP_actual,
            "W_elec": W_elec,
            "E_total": E_total
        }
        power_values.append(W_elec)
    plt.plot(pressure_kPa, power_values, marker="o", linewidth=2, color=colors[fluid_i], label=fluid_i)
plt.xlabel("Saturation Storage Pressure [kPa]")
plt.ylabel("Electrical Power [W]")
plt.title("Theoretical Cooling Power at Elevated Storage Pressure")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()
# CRITICAL PRESSURE WITHOUT VENTING
critical_pressures = {}
print("\nCRITICAL PRESSURE WITHOUT VENTING")
print("=" * 60)
for fluid_i in fluids:

    # Initial saturation properties
    rho_l0 = PropsSI("D", "P", P0, "Q", 0, fluid_i)
    rho_v0 = PropsSI("D", "P", P0, "Q", 1, fluid_i)
    u_l0 = PropsSI("U", "P", P0, "Q", 0, fluid_i)
    u_v0 = PropsSI("U", "P", P0, "Q", 1, fluid_i)
    # Initial liquid and vapor mass
    m_l0 = rho_l0 * fill * V_tank
    m_v0 = rho_v0 * (1-fill) * V_tank
    m_total = m_l0 + m_v0
    rho_total = m_total / V_tank

    # Initial internal energy
    U0 = m_l0*u_l0 + m_v0*u_v0

    # Total heat absorbed during mission
    Q_total = Q_in * mission_days * 86400

    # Final internal energy
    U_final = U0 + Q_total
    u_final = U_final / m_total

    try:

        P_critical = PropsSI("P", "D", rho_total, "U", u_final, fluid_i)
        T_final = PropsSI("T", "D", rho_total, "U", u_final, fluid_i)
        x_final = PropsSI("Q", "D", rho_total, "U", u_final, fluid_i)
    except ValueError as error:

        print(f"\n{fluid_i.upper()}")
        print(f"Final state could not be evaluated: {error}")
        continue
    two_phase = 0 <= x_final <= 1
    pressure_feasible = P_critical < P_max
    critical_pressures[fluid_i] = {
        "P_critical": P_critical,
        "T_final": T_final,
        "x_final": x_final,
        "two_phase": two_phase,
        "pressure_feasible": pressure_feasible
    }
    print(f"\n{fluid_i.upper()}")
    print(f"Required no-venting pressure: " f"{P_critical/1000:.2f} kPa")
    print(f"Final sealed tank temperature: " f"{T_final:.2f} K")
    print(f"Final state within two-phase region: " f"{two_phase}")
    if two_phase:

        m_liquid_final = ((1-x_final) * m_total)
        print(f"Remaining liquid without venting: " f"{m_liquid_final:.2f} kg")
    print(f"Below assumed maximum pressure: " f"{pressure_feasible}")
    if not pressure_feasible:

        print(
            "Pressure management alone cannot prevent "
            "venting while respecting the assumed "
            "maximum pressure."
        )

# RELIEF PRESSURE PERFORMANCE SUMMARY
print("\nRELIEF PRESSURE PERFORMANCE SUMMARY")
print("=" * 60)
for fluid_i in fluids:

    valid_results = {P: r  for P, r in results_5_passive[fluid_i].items()  if r is not None}
    if not valid_results:
        continue

    # Highest percentage retention
    best_retention = max(valid_results,  key=lambda P: valid_results[P] ["percent_remaining"][-1])
    # Longest time before venting
    best_opening = max(valid_results,  key=lambda P: valid_results[P] ["t_open_days"])
    # Greatest pressure margin
    best_margin = max(valid_results,  key=lambda P: valid_results[P] ["pressure_margin"])
    # Compare best retention with baseline
    r_baseline = valid_results.get(P_relief)
    r_best = valid_results[best_retention]
    print(f"\n{fluid_i.upper()}")
    print(f"Best retention relief pressure: " f"{best_retention/1000:.2f} kPa")
    print(f"Maximum liquid retention: " f"{r_best['percent_remaining'][-1]:.2f}%")
    print(f"Longest valve opening time pressure: " f"{best_opening/1000:.2f} kPa")
    print(f"Greatest pressure margin setpoint: " f"{best_margin/1000:.2f} kPa")
    print(f"Pressure margin at best retention: " f"{r_best['pressure_margin']/1000:.2f} kPa")
    if r_baseline is not None:

        additional_liquid = (r_best["m_liquid_history"][-1] - r_baseline["m_liquid_history"][-1])
        print(f"Additional liquid retained vs baseline: " f"{additional_liquid:.2f} kg")
        if (not r_baseline["depleted"] and not r_best["depleted"]):
            avoided_venting = (r_baseline["m_vented"][-1] - r_best["m_vented"][-1])
            print(f"Mass venting avoided vs baseline: " f"{avoided_venting:.2f} kg")
# UNSUPPORTED CASES
print("\nUNSUPPORTED PASSIVE CASES")
print("=" * 60)
if unsupported_cases:

    for fluid_i, P_test in unsupported_cases:

        print(f"{fluid_i}: {P_test/1000:.2f} kPa " "requires additional phase modeling.")
else:

    print("All tested cases supported.")
