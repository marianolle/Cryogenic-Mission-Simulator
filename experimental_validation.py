#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone NASA comparison and tank-wall sensitivity calculations.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from CoolProp.CoolProp import PropsSI
from baseline import eta_COP
plt.close("all")
# EXPERIMENTAL VALIDATION A
# NASA/TM-2004-213390

# NASA experimental conditions
T_cold_exp = 75.0       # K
T_hot_exp = 311.0       # K
Q_cool_exp = 6.8        # W
W_elec_exp = 150.0      # W

# Experimental COP
COP_exp = Q_cool_exp / W_elec_exp

# Theoretical Carnot COP
COP_carnot = (T_cold_exp / (T_hot_exp - T_cold_exp))
# Experimentally determined Carnot efficiency
eta_exp = COP_exp / COP_carnot

# Existing model prediction
COP_model = eta_COP * COP_carnot
W_elec_model = Q_cool_exp / COP_model

# Alternatively, predict cooling capacity
# at the experimental electrical input
Q_cool_model = W_elec_exp * COP_model

# Percentage errors
COP_error = (abs(COP_model - COP_exp) / COP_exp * 100)
power_error = (abs(W_elec_model - W_elec_exp) / W_elec_exp * 100)
cooling_error = (abs(Q_cool_model - Q_cool_exp) / Q_cool_exp * 100)
# Heat rejection
Q_reject_exp = Q_cool_exp + W_elec_exp
Q_reject_model = Q_cool_exp + W_elec_model

# Entropy generation
S_gen_model = (Q_reject_model / T_hot_exp - Q_cool_exp / T_cold_exp)
# DISPLAY RESULTS
print("\nEXPERIMENTAL VALIDATION A")
print("=" * 60)
print("NASA/TM-2004-213390")
print("\nEXPERIMENTAL CONDITIONS")
print(f"Cold-side temperature: {T_cold_exp:.2f} K")
print(f"Hot-side temperature: {T_hot_exp:.2f} K")
print(f"Measured cooling capacity: {Q_cool_exp:.2f} W")
print(f"Measured electrical power: {W_elec_exp:.2f} W")
print("\nCOP COMPARISON")
print(f"Carnot COP: {COP_carnot:.6f}")
print(f"Experimental COP: {COP_exp:.6f}")
print(f"Predicted COP: {COP_model:.6f}")
print(f"COP percentage error: {COP_error:.4f}%")
print("\nCRYOCOOLER EFFICIENCY")
print(f"Assumed Carnot efficiency: {eta_COP*100:.4f}%")
print(f"Experimental Carnot efficiency: {eta_exp*100:.4f}%")
print("\nELECTRICAL POWER COMPARISON")
print(f"Experimental power: {W_elec_exp:.4f} W")
print(f"Predicted power: {W_elec_model:.4f} W")
print(f"Power prediction error: {power_error:.4f}%")
print("\nCOOLING CAPACITY COMPARISON")
print(f"Experimental cooling: {Q_cool_exp:.4f} W")
print(f"Predicted cooling: {Q_cool_model:.4f} W")
print(f"Cooling prediction error: {cooling_error:.4f}%")
print("\nSECOND LAW VERIFICATION")
print(f"Entropy generation: {S_gen_model:.6f} W/K")
print(f"Second law satisfied: {S_gen_model >= 0}")
# PLOT 1: COP COMPARISON
plt.figure(figsize=(7, 5))
plt.bar(["NASA experiment", "Current model"], [COP_exp, COP_model], color=["gray", "tab:blue"])
plt.ylabel("Coefficient of Performance")
plt.title("Cryocooler COP: Experiment vs. Model")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
# PLOT 2: ELECTRICAL POWER
plt.figure(figsize=(7, 5))
plt.bar(["NASA experiment", "Current model"], [W_elec_exp, W_elec_model], color=["gray", "tab:blue"])
plt.ylabel("Electrical Power [W]")
plt.title("Electrical Power Required for 6.8 W Cooling")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
# PLOT 3: EFFICIENCY SENSITIVITY
eta_range = np.linspace(0.05, 0.40, 200)
COP_range = eta_range * COP_carnot
W_range = Q_cool_exp / COP_range
plt.figure(figsize=(8, 5))
plt.plot(eta_range*100, W_range, linewidth=2, label="Thermodynamic model")
plt.axhline(W_elec_exp, color="black", linestyle="--", label="NASA measured power")
plt.scatter(eta_COP*100, W_elec_model, color="tab:blue", s=80, label="Current model assumption")
plt.scatter(eta_exp*100, W_elec_exp, color="tab:red", s=80, label="Experimentally inferred efficiency")
plt.xlabel("Fraction of Carnot Efficiency [%]")
plt.ylabel("Required Electrical Power [W]")
plt.title("Cryocooler Efficiency Sensitivity")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()
# EXPERIMENTAL VALIDATION B AND C
# NASA/TP-2017-219389
from scipy.optimize import brentq
fluid_exp = "Nitrogen"

# NASA tank geometry
# Section 4.2.1, page 9
D_outer = 48 * 0.0254
wall_thickness = 0.0048
L_cylinder = 0.6832
D_inner = D_outer - 2 * wall_thickness
r_inner = D_inner / 2

# Cylindrical section
V_cylinder = np.pi * r_inner**2 * L_cylinder

# Two 2:1 elliptical domes
a = r_inner
b = r_inner
c = D_outer / 4 - wall_thickness
V_domes = (4 / 3) * np.pi * a * b * c
V_exp = V_cylinder + V_domes
tank_wall_mass = 292.0       # kg
P_max_exp = 620000           # Pa

# Approximate stainless steel 304
# specific heat near 96 K
cp_wall = 250.0              # J/(kg K)
print("\nNASA EXPERIMENTAL TANK")
print("=" * 60)
print(f"Tank volume: {V_exp:.6f} m^3")
print(f"Tank wall mass: {tank_wall_mass:.2f} kg")
print(f"Tank wall specific heat: {cp_wall:.2f} J/(kg K)")
print(f"Maximum operating pressure: {P_max_exp/1000:.2f} kPa")
# NASA TABLE 17 EXPERIMENTAL DATA
tests = [
    {
        "name": "Test 2: Passive",
        "Q_net": 4.64,
        "P_initial": 568.2,
        "P_final_exp": 604.4,
        "P_final_NASA": 573.3,
        "fill": 0.90,
        "hours": 13.5
    },
    {
        "name": "Test 4: Active high power",
        "Q_net": -7.46,
        "P_initial": 555.2,
        "P_final_exp": 549.9,
        "P_final_NASA": 549.3,
        "fill": 0.90,
        "hours": 10
    },
    {
        "name": "Test 5: Active low power",
        "Q_net": 2.30,
        "P_initial": 562.0,
        "P_final_exp": 562.7,
        "P_final_NASA": 563.1,
        "fill": 0.90,
        "hours": 6
    },
    {
        "name": "Test 6: Active mixing",
        "Q_net": 2.62,
        "P_initial": 564.2,
        "P_final_exp": 566.5,
        "P_final_NASA": 567.0,
        "fill": 0.90,
        "hours": 13
    },
    {
        "name": "Test 7: Active 213 W",
        "Q_net": -4.66,
        "P_initial": 563.8,
        "P_final_exp": 557.3,
        "P_final_NASA": 558.2,
        "fill": 0.90,
        "hours": 15
    },
    {
        "name": "Test 9: Low fill, high power",
        "Q_net": -2.35,
        "P_initial": 558.9,
        "P_final_exp": 551.5,
        "P_final_NASA": 551.0,
        "fill": 0.265,
        "hours": 18
    }
]

# CLOSED TANK VALIDATION MODEL

def simulate_validation(test, include_wall=False):
    """Predict pressure response for one experimental case, optionally including tank wall thermal mass."""
    P0_exp = test["P_initial"] * 1000
    fill_exp = test["fill"]
    Q_net_exp = test["Q_net"]
    T0_exp = PropsSI("T", "P", P0_exp, "Q", 0, fluid_exp)
    rho_l0 = PropsSI("D", "P", P0_exp, "Q", 0, fluid_exp)
    rho_v0 = PropsSI("D", "P", P0_exp, "Q", 1, fluid_exp)
    u_l0 = PropsSI("U", "P", P0_exp, "Q", 0, fluid_exp)
    u_v0 = PropsSI("U", "P", P0_exp, "Q", 1, fluid_exp)
    m_l0 = rho_l0 * fill_exp * V_exp
    m_v0 = rho_v0 * (1-fill_exp) * V_exp
    m_total = m_l0 + m_v0
    U0 = m_l0*u_l0 + m_v0*u_v0
    t_hours = np.linspace(0, test["hours"], 200)
    t_seconds = t_hours * 3600
    P_history = np.zeros(len(t_seconds))
    T_history = np.zeros(len(t_seconds))
    m_liquid = np.zeros(len(t_seconds))
    m_vapor = np.zeros(len(t_seconds))
    mass_error = np.zeros(len(t_seconds))
    energy_error = np.zeros(len(t_seconds))
    volume_error = np.zeros(len(t_seconds))
    def state_at_pressure(P):
        T = PropsSI("T", "P", P, "Q", 0, fluid_exp)
        rho_l = PropsSI("D", "P", P, "Q", 0, fluid_exp)
        rho_v = PropsSI("D", "P", P, "Q", 1, fluid_exp)
        u_l = PropsSI("U", "P", P, "Q", 0, fluid_exp)
        u_v = PropsSI("U", "P", P, "Q", 1, fluid_exp)
        # Rigid tank volume constraint
        ml = (V_exp - m_total/rho_v) / (1/rho_l - 1/rho_v)
        mv = m_total - ml
        U_fluid = ml*u_l + mv*u_v

        if include_wall:

            delta_U_wall = (tank_wall_mass * cp_wall * (T-T0_exp))
        else:

            delta_U_wall = 0.0

        return (T, ml, mv, U_fluid, delta_U_wall, rho_l, rho_v)
    for i, t in enumerate(t_seconds):
        E_added = Q_net_exp * t

        def residual(P):
            state = state_at_pressure(P)
            U_fluid = state[3]
            delta_U_wall = state[4]
            return (U_fluid - U0 + delta_U_wall - E_added)
        # Solve the energy balance
        P = brentq(residual, P0_exp - 50000, P0_exp + 50000, xtol=1e-6)
        (T, ml, mv, U_fluid, delta_U_wall, rho_l, rho_v) = state_at_pressure(P)
        if ml < 0 or mv < 0:
            raise ValueError("State outside two-phase region.")
        P_history[i] = P
        T_history[i] = T
        m_liquid[i] = ml
        m_vapor[i] = mv
        mass_error[i] = abs(ml + mv - m_total)
        energy_error[i] = abs(U_fluid - U0 + delta_U_wall - E_added)
        volume_error[i] = abs(ml/rho_l + mv/rho_v - V_exp)
    P_final = P_history[-1]/1000
    delta_P_model = (P_final - test["P_initial"])
    delta_P_exp = (test["P_final_exp"] - test["P_initial"])
    delta_P_NASA = (test["P_final_NASA"] - test["P_initial"])
    final_pressure_error = (abs(P_final-test["P_final_exp"]) / test["P_final_exp"] * 100)
    pressure_change_error = (abs(delta_P_model-delta_P_exp) / abs(delta_P_exp) * 100)
    NASA_difference = abs(P_final-test["P_final_NASA"])
    return {
        "t_hours": t_hours,
        "P_history": P_history/1000,
        "T_history": T_history,
        "m_liquid": m_liquid,
        "m_vapor": m_vapor,
        "P_final": P_final,
        "delta_P_model": delta_P_model,
        "delta_P_exp": delta_P_exp,
        "delta_P_NASA": delta_P_NASA,
        "rate_model": delta_P_model/test["hours"],
        "rate_exp": delta_P_exp/test["hours"],
        "final_pressure_error": final_pressure_error,
        "pressure_change_error": pressure_change_error,
        "NASA_difference": NASA_difference,
        "mass_error": np.max(mass_error),
        "energy_error": np.max(energy_error),
        "volume_error": np.max(volume_error),
        "pressure_violation": np.any(
            P_history > P_max_exp
        )
    }

# RUN ALL VALIDATION TESTS
results_validation = []
for test in tests:

    # Original fluid-only model
    original = simulate_validation(test, include_wall=False)
    # Model with tank wall thermal mass
    wall_model = simulate_validation(test, include_wall=True)
    results_validation.append({"test": test, "original": original, "wall_model": wall_model})
    print("\n" + "="*65)
    print(test["name"])
    print("="*65)
    print(f"Initial pressure: {test['P_initial']:.2f} kPa")
    print(f"Fill fraction: {test['fill']*100:.2f}%")
    print(f"Net heat input: {test['Q_net']:.2f} W")
    print(f"Duration: {test['hours']:.2f} hr")
    print("\nFINAL PRESSURE COMPARISON")
    print(f"Measured: {test['P_final_exp']:.4f} kPa")
    print(f"NASA model: {test['P_final_NASA']:.4f} kPa")
    print(f"Original model: {original['P_final']:.4f} kPa")
    print(f"Wall model: {wall_model['P_final']:.4f} kPa")
    print("\nPRESSURE CHANGE COMPARISON")
    print(f"Measured: {original['delta_P_exp']:.4f} kPa")
    print(f"NASA model: {original['delta_P_NASA']:.4f} kPa")
    print(f"Original model: {original['delta_P_model']:.4f} kPa")
    print(f"Wall model: {wall_model['delta_P_model']:.4f} kPa")
    print("\nPRESSURIZATION RATE")
    print(f"Measured: {original['rate_exp']:.6f} kPa/hr")
    print(f"Original: {original['rate_model']:.6f} kPa/hr")
    print(f"Wall model: {wall_model['rate_model']:.6f} kPa/hr")
    print("\nERROR ANALYSIS")
    print(f"Original final pressure error: " f"{original['final_pressure_error']:.4f}%")
    print(f"Wall final pressure error: " f"{wall_model['final_pressure_error']:.4f}%")
    print(f"Original pressure change error: " f"{original['pressure_change_error']:.4f}%")
    print(f"Wall pressure change error: " f"{wall_model['pressure_change_error']:.4f}%")
    print(f"Original difference from NASA model: " f"{original['NASA_difference']:.4f} kPa")
    print(f"Wall difference from NASA model: " f"{wall_model['NASA_difference']:.4f} kPa")
    print("\nCONSERVATION CHECKS")
    print(f"Mass balance error: " f"{wall_model['mass_error']:.6e} kg")
    print(f"Energy balance error: " f"{wall_model['energy_error']:.6e} J")
    print(f"Volume balance error: " f"{wall_model['volume_error']:.6e} m^3")
    print(f"Pressure violation: " f"{wall_model['pressure_violation']}")
# PLOT 4: PRESSURE RESPONSE
fig, axes = plt.subplots(2, 3, figsize=(16, 9))
for ax, result in zip(axes.flatten(), results_validation):
    test = result["test"]
    original = result["original"]
    wall = result["wall_model"]
    ax.plot(original["t_hours"], original["P_history"], label="Original model", color="tab:blue", linewidth=2)
    ax.plot(
        wall["t_hours"],
        wall["P_history"],
        label="With tank wall",
        color="tab:green",
        linestyle="--",
        linewidth=2
    )

    # Experimental endpoints
    ax.scatter(
        [0, test["hours"]],
        [test["P_initial"], test["P_final_exp"]],
        color="black",
        s=50,
        label="NASA measurements",
        zorder=5
    )
    ax.scatter(
        test["hours"],
        test["P_final_NASA"],
        color="tab:red",
        marker="D",
        s=50,
        label="NASA model",
        zorder=5
    )
    ax.set_title(test["name"])
    ax.set_xlabel("Time [hr]")
    ax.set_ylabel("Pressure [kPa]")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
fig.suptitle("Experimental Validation: LN2 Tank Pressure", fontsize=15)
plt.tight_layout()
# PLOT 5: PRESSURE CHANGE COMPARISON
labels = ["Test 2", "Test 4", "Test 5", "Test 6", "Test 7", "Test 9"]
x = np.arange(len(labels))
width = 0.20
experimental_changes = [r["original"]["delta_P_exp"] for r in results_validation]
NASA_changes = [r["original"]["delta_P_NASA"] for r in results_validation]
original_changes = [r["original"]["delta_P_model"] for r in results_validation]
wall_changes = [r["wall_model"]["delta_P_model"] for r in results_validation]
plt.figure(figsize=(12, 6))
plt.bar(x-1.5*width, experimental_changes, width, label="NASA experiment", color="gray")
plt.bar(x-0.5*width, NASA_changes, width, label="NASA model", color="tab:red")
plt.bar(x+0.5*width, original_changes, width, label="Original model", color="tab:blue")
plt.bar(x+1.5*width, wall_changes, width, label="With tank wall", color="tab:green")
plt.axhline(0, color="black", linewidth=0.8)
plt.xticks(x, labels)
plt.ylabel("Pressure Change [kPa]")
plt.title("Measured and Predicted Pressure Changes")
plt.legend()
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
# PLOT 6: ACTIVE TEST COMPARISON
plt.figure(figsize=(10, 6))
plt.bar(x[1:]-1.5*width, experimental_changes[1:], width, label="NASA experiment", color="gray")
plt.bar(x[1:]-0.5*width, NASA_changes[1:], width, label="NASA model", color="tab:red")
plt.bar(x[1:]+0.5*width, original_changes[1:], width, label="Original model", color="tab:blue")
plt.bar(x[1:]+1.5*width, wall_changes[1:], width, label="With tank wall", color="tab:green")
plt.axhline(0, color="black", linewidth=0.8)
plt.xticks(x[1:], labels[1:])
plt.ylabel("Pressure Change [kPa]")
plt.title("Active Refrigeration Validation")
plt.legend()
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
# OVERALL VALIDATION SUMMARY
print("\nOVERALL VALIDATION SUMMARY")
print("="*65)
for model in ["original", "wall_model"]:
    all_errors = np.array([r[model]["pressure_change_error"] for r in results_validation])
    active_errors = all_errors[1:]
    active_pressure_residuals = np.array([
        r[model]["delta_P_model"]
        - r[model]["delta_P_exp"]
        for r in results_validation[1:]
    ])
    active_RMSE = np.sqrt(np.mean(active_pressure_residuals**2))
    active_MAE = np.mean(np.abs(active_pressure_residuals))
    print(f"\nModel: {model}")
    print(f"Passive pressure change error: " f"{all_errors[0]:.4f}%")
    print(f"Mean active pressure change error: " f"{np.mean(active_errors):.4f}%")
    print(f"Active pressure change RMSE: " f"{active_RMSE:.6f} kPa")
    print(f"Active pressure change MAE: " f"{active_MAE:.6f} kPa")
    print(f"Maximum mass balance error: " f"{max(r[model]['mass_error'] for r in results_validation):.6e} kg")
    print(
        f"Maximum energy balance error: "
        f"{max(r[model]['energy_error'] for r in results_validation):.6e} J"
    )
    print(
        f"Maximum volume balance error: "
        f"{max(r[model]['volume_error'] for r in results_validation):.6e} m^3"
    )
plt.show()
