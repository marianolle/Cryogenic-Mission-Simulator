#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone dynamic control and convergence investigations.

Author: Maria Nolle
"""
import numpy as np
import matplotlib.pyplot as plt
from CoolProp.CoolProp import PropsSI
from baseline import (fluids, P0, V_tank, fill, Q_in, P_relief, P_max, mission_days, T_H, eta_COP, colors)
from dynamic_tank_model import (simulate_dynamic_tank)
# INVESTIGATION 7: AUTOMATIC COOLING

# Simulation time step [s]
dt = 600.0

# Maximum thermal cooling capacity [W]
Q_cool_max = 2.5 * Q_in

# Constant cooling capacity [W]
Q_constant = Q_in

# Sinusoidal disturbance amplitude
heat_amplitude = 0.40 * Q_in

# Sinusoidal period [days]
heat_period_days = 2.0

# Step disturbance
step_day = mission_days / 2
step_multiplier = 2.0

# Pressure controller target [Pa]
P_target = 200000

# Desired controller response time [s]
tau_control = 6 * 3600

# Control strategies
control_modes = ["passive",  "constant",  "temperature_PI",  "pressure_PI"]
control_labels = {
    "passive": "Passive",
    "constant": "Constant Cooling",
    "temperature_PI": "Temperature PI",
    "pressure_PI": "Pressure PI"
}
control_colors = {
    "passive": "tab:gray",
    "constant": "tab:orange",
    "temperature_PI": "tab:blue",
    "pressure_PI": "tab:green"
}
print("\nAUTOMATIC COOLING INVESTIGATION")
print("=" * 60)
print(f"Maximum cooling capacity: " f"{Q_cool_max:.3f} W")
print(f"Simulation time step: {dt:.0f} s")
print(f"Pressure control target: " f"{P_target/1000:.2f} kPa")
# ENVIRONMENTAL HEAT LEAKAGE

def constant_heat(t):
    return Q_in

def sinusoidal_heat(t):
    period = heat_period_days * 86400

    return (Q_in  + heat_amplitude*np.sin(2*np.pi*t/period))
def step_heat(t):
    t_days = t / 86400

    if t_days < step_day:

        return Q_in
    else:

        return step_multiplier * Q_in
heat_profiles = {"constant": constant_heat,  "sinusoidal": sinusoidal_heat,  "step": step_heat}
environment_labels = {
    "constant": "Constant Heat Leakage",
    "sinusoidal": "Sinusoidal Heat Leakage",
    "step": "Step Heat Disturbance"
}

# FLUID-SPECIFIC CONTROLLER TUNING
controller_gains = {}
def calculate_controller_gains(fluid):
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", P0, "Q", 1, fluid)
    m_total = (rho_l*fill*V_tank  + rho_v*(1-fill)*V_tank)
    rho_total = m_total / V_tank

    # TEMPERATURE CONTROLLER
    dT = 0.01
    U_plus = m_total * PropsSI("U",  "T", T0+dT,  "D", rho_total,  fluid)
    U_minus = m_total * PropsSI("U",  "T", T0-dT,  "D", rho_total,  fluid)
    C_eff = (U_plus-U_minus) / (2*dT)
    Kp_T = (2*C_eff/tau_control)
    Ki_T = (C_eff/tau_control**2)
    # PRESSURE CONTROLLER

    # Evaluate near pressure setpoint
    dP = 100.0
    U_plus_P = m_total * PropsSI("U",  "P", P_target+dP,  "D", rho_total,  fluid)
    U_minus_P = m_total * PropsSI("U",  "P", P_target-dP,  "D", rho_total,  fluid)
    # Convert from J/Pa to J/kPa
    C_pressure = ((U_plus_P-U_minus_P)  / (2*dP)  * 1000)
    Kp_P = (2*C_pressure/tau_control)
    Ki_P = (C_pressure/tau_control**2)
    if C_eff <= 0 or C_pressure <= 0:

        raise ValueError("Invalid controller capacitance.")
    return {
        "T0": T0,
        "C_eff": C_eff,
        "C_pressure": C_pressure,
        "Kp_T": Kp_T,
        "Ki_T": Ki_T,
        "Kp_P": Kp_P,
        "Ki_P": Ki_P
    }
print("\nCONTROLLER GAINS")
print("=" * 60)
for fluid_i in fluids:

    gains = calculate_controller_gains(fluid_i)
    controller_gains[fluid_i] = gains
    print(f"\n{fluid_i.upper()}")
    print(f"Effective thermal capacitance: " f"{gains['C_eff']:.2f} J/K")
    print(f"Pressure capacitance: " f"{gains['C_pressure']:.2f} J/kPa")
    print(f"Temperature Kp: " f"{gains['Kp_T']:.6f} W/K")
    print(f"Temperature Ki: " f"{gains['Ki_T']:.8f} W/(K s)")
    print(f"Pressure Kp: " f"{gains['Kp_P']:.6f} W/kPa")
    print(f"Pressure Ki: " f"{gains['Ki_P']:.8f} W/(kPa s)")
# RUN INVESTIGATION 7
results_7 = {}
for fluid_i in fluids:

    results_7[fluid_i] = {}
    gains = controller_gains[fluid_i]
    for environment, heat_function in (heat_profiles.items()):
        results_7[fluid_i][environment] = {}
        for mode in control_modes:

            print(f"Running {fluid_i} | "  f"{environment} | "  f"{mode}")
            # Default controller parameters
            Kp = 0.0
            Ki = 0.0
            T_set = None
            pressure_target = None
            Q_feedforward = 0.0

            # Temperature control

            if mode == "temperature_PI":

                T_set = gains["T0"]
                Kp = gains["Kp_T"]
                Ki = gains["Ki_T"]
                Q_feedforward = Q_in

            # Pressure control
            elif mode == "pressure_PI":

                pressure_target = P_target
                Kp = gains["Kp_P"]
                Ki = gains["Ki_P"]
                Q_feedforward = Q_in

            # Run dynamic model
            r = simulate_dynamic_tank(
                fluid=fluid_i,
                P0=P0,
                V_tank=V_tank,
                fill=fill,
                P_set=P_relief,
                P_max=P_max,
                mission_days=mission_days,
                heat_function=heat_function,
                control_mode=mode,
                Q_constant=Q_constant,
                Q_cool_max=Q_cool_max,
                T_H=T_H,
                eta_COP=eta_COP,
                T_set=T_set,
                P_target=pressure_target,
                Kp=Kp,
                Ki=Ki,
                Q_feedforward=Q_feedforward,
                dt=dt
            )
            results_7[fluid_i][environment][mode] = r
print("\nALL SIMULATIONS COMPLETED")
# CONTROLLER PERFORMANCE METRICS

for fluid_i in fluids:

    for environment in heat_profiles:

        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            T = r["T_history"]
            P = r["P_history"]
            # Temperature deviation
            max_T_rise = (np.max(T)-r["T0"])
            # Pressure deviation
            max_P_rise = (np.max(P)-P0) / 1000
            # Temperature tracking error

            if mode == "temperature_PI":

                T_error = (T-r["T_set"])
                T_RMSE = np.sqrt(np.mean(T_error**2))
                T_max_error = np.max(np.abs(T_error))
            else:

                T_RMSE = np.nan
                T_max_error = np.nan

            # Pressure tracking error

            if mode == "pressure_PI":

                P_error = (P-r["P_target"]) / 1000
                P_RMSE = np.sqrt(np.mean(P_error**2))
                # Pressure overshoot above target
                P_overshoot = max(0.0,  (np.max(P) - r["P_target"]) / 1000)
            else:

                P_RMSE = np.nan
                P_overshoot = np.nan

            # Cooling saturation fraction
            # Time-weighted, excluding final
            # repeated plotting value
            step_sizes = np.diff(r["t_seconds"])
            saturated = (r["Q_cool_history"][:-1]  >= Q_cool_max-1e-8)
            saturation_fraction = (100*np.sum(step_sizes*saturated)  / np.sum(step_sizes))
            r.update({
                "max_T_rise": max_T_rise,
                "max_P_rise": max_P_rise,
                "T_RMSE": T_RMSE,
                "T_max_error": T_max_error,
                "P_RMSE": P_RMSE,
                "P_overshoot": P_overshoot,
                "saturation_fraction":
                    saturation_fraction
            })
# DISPLAY RESULTS

for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    print("=" * 70)
    for environment in heat_profiles:

        print(f"\nENVIRONMENT: " f"{environment_labels[environment]}")
        print("=" * 60)
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            print(f"\nCONTROL STRATEGY: " f"{control_labels[mode]}")
            print("-" * 50)
            print(f"Simulation duration: " f"{r['t_days'][-1]:.2f} days")
            print(f"Termination reason: " f"{r['termination_reason']}")
            print("\nTHERMAL PERFORMANCE")
            print(f"Initial temperature: " f"{r['T0']:.4f} K")
            print(f"Final temperature: " f"{r['T_history'][-1]:.4f} K")
            print(f"Maximum temperature: " f"{np.max(r['T_history']):.4f} K")
            print(f"Maximum temperature rise: " f"{r['max_T_rise']:.4f} K")
            print(f"Final pressure: " f"{r['P_history'][-1]/1000:.4f} kPa")
            print(f"Maximum pressure: " f"{np.max(r['P_history'])/1000:.4f} kPa")
            if np.isfinite(r["t_open_days"]):
                print(f"First venting interval: " f"{r['t_open_days']:.3f} days")
            else:

                print("No venting occurred.")
            print("\nPROPELLANT RETENTION")
            print(f"Initial liquid mass: " f"{r['m_l0']:.4f} kg")
            print(f"Remaining liquid mass: " f"{r['m_liquid_history'][-1]:.4f} kg")
            print(f"Liquid retained: " f"{r['percent_remaining'][-1]:.4f}%")
            print(f"Total mass vented: " f"{r['m_vented'][-1]:.6f} kg")
            print(f"Liquid depleted: " f"{r['depleted']}")
            print("\nREFRIGERATION PERFORMANCE")
            print(f"Average cooling capacity: " f"{r['Q_average']:.4f} W")
            print(f"Maximum cooling capacity: " f"{np.max(r['Q_cool_history']):.4f} W")
            print(f"Average electrical power: " f"{r['W_average']:.4f} W")
            print(f"Peak electrical power: " f"{r['W_peak']:.4f} W")
            print(f"Total electrical energy: " f"{r['E_total']:.4f} kWh")
            print(f"Cooling saturation time: " f"{r['saturation_fraction']:.4f}%")
            print("\nCONTROLLER PERFORMANCE")
            if mode == "temperature_PI":

                print(f"Temperature setpoint: " f"{r['T_set']:.4f} K")
                print(f"Temperature RMSE: " f"{r['T_RMSE']:.6f} K")
                print(f"Maximum temperature error: " f"{r['T_max_error']:.6f} K")
            elif mode == "pressure_PI":

                print(f"Pressure target: " f"{r['P_target']/1000:.4f} kPa")
                print(f"Pressure RMSE: " f"{r['P_RMSE']:.6f} kPa")
                print(f"Pressure overshoot: " f"{r['P_overshoot']:.6f} kPa")
            print("\nMODEL VERIFICATION")
            print(f"Mass balance error: " f"{r['mass_error']:.6e} kg")
            print(f"Energy balance error: " f"{r['energy_error']:.6e} J")
            print(f"Volume balance error: " f"{r['volume_error']:.6e} m^3")
            print(f"Refrigeration balance error: " f"{r['refrigeration_error']:.6e} W")
            print(f"Second law satisfied: " f"{r['second_law']}")
            print(f"Relief pressure violated: " f"{r['pressure_violation']}")
            print(f"Maximum pressure violated: " f"{r['max_pressure_violation']}")
# PLOT 1: ENVIRONMENTAL CONDITIONS
t_plot = np.linspace(0, mission_days*86400, 3000)
plt.figure(figsize=(10, 5))
for environment, function in (heat_profiles.items()):
    heat_values = [function(t)  for t in t_plot]
    plt.plot(t_plot/86400,  heat_values,  linewidth=1.8,  label=environment_labels[environment])
plt.axhline(Q_cool_max,  color="black",  linestyle="--",  label="Maximum cooling capacity")
plt.xlabel("Time [days]")
plt.ylabel("Heat Transfer Rate [W]")
plt.title("Environmental Heat Leakage Profiles")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: TEMPERATURE RESPONSE

for environment in heat_profiles:

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    for ax, fluid_i in zip(axes, fluids):
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            ax.plot(
                r["t_days"],
                r["T_history"],
                color=control_colors[mode],
                linewidth=1.8,
                label=control_labels[mode]
            )
        ax.axhline(
            controller_gains[fluid_i]["T0"],
            color="black",
            linestyle=":",
            label="Temperature setpoint"
        )
        ax.set_title(fluid_i)
        ax.set_ylabel("Temperature [K]")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time [days]")
    fig.suptitle("Temperature Response: "  + environment_labels[environment])
    plt.tight_layout()
# PLOT 3: PRESSURE RESPONSE

for environment in heat_profiles:

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    for ax, fluid_i in zip(axes, fluids):
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            ax.plot(
                r["t_days"],
                r["P_history"]/1000,
                color=control_colors[mode],
                linewidth=1.8,
                label=control_labels[mode]
            )
        ax.axhline(P_target/1000,  color="green",  linestyle=":",  label="Pressure target")
        ax.axhline(P_relief/1000,  color="black",  linestyle="--",  label="Relief pressure")
        ax.set_title(fluid_i)
        ax.set_ylabel("Pressure [kPa]")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time [days]")
    fig.suptitle("Pressure Response: "  + environment_labels[environment])
    plt.tight_layout()
# PLOT 4: COOLING RESPONSE

for environment in heat_profiles:

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    for ax, fluid_i in zip(axes, fluids):
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            ax.step(
                r["t_days"],
                r["Q_cool_history"],
                where="post",
                color=control_colors[mode],
                linewidth=1.5,
                label=control_labels[mode]
            )
        ax.plot(
            t_plot/86400,
            [
                heat_profiles[environment](t)
                for t in t_plot
            ],
            color="black",
            linestyle="--",
            label="Environmental heat leakage"
        )
        ax.axhline(Q_cool_max,  color="red",  linestyle=":",  label="Cooling capacity limit")
        ax.set_title(fluid_i)
        ax.set_ylabel("Cooling Rate [W]")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time [days]")
    fig.suptitle("Cooling Response: "  + environment_labels[environment])
    plt.tight_layout()
# PLOT 5: PROPELLANT RETENTION

for environment in heat_profiles:

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    for ax, fluid_i in zip(axes, fluids):
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            ax.plot(
                r["t_days"],
                r["percent_remaining"],
                color=control_colors[mode],
                linewidth=1.8,
                label=control_labels[mode]
            )

            if r["depleted"]:
                ax.scatter(r["t_days"][-1],  r["percent_remaining"][-1],  color="black",  marker="x",  s=60)
        ax.set_title(fluid_i)
        ax.set_ylabel("Liquid Retained [%]")
        ax.set_ylim(0, 105)
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time [days]")
    fig.suptitle("Propellant Retention: "  + environment_labels[environment])
    plt.tight_layout()
# PLOT 6: ELECTRICAL ENERGY

for environment in heat_profiles:

    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    for ax, fluid_i in zip(axes, fluids):
        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            ax.plot(
                r["t_days"],
                r["E_elec"],
                color=control_colors[mode],
                linewidth=1.8,
                label=control_labels[mode]
            )
        ax.set_title(fluid_i)
        ax.set_ylabel("Electrical Energy [kWh]")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time [days]")
    fig.suptitle("Electrical Energy Consumption: "  + environment_labels[environment])
    plt.tight_layout()
# PLOT 7: FINAL RETENTION COMPARISON
x = np.arange(len(fluids))
width = 0.19

for environment in heat_profiles:

    plt.figure(figsize=(10, 5))
    for j, mode in enumerate(control_modes):
        retention = [results_7[f][environment][mode] ["percent_remaining"][-1]  for f in fluids]
        plt.bar(x+(j-1.5)*width,  retention,  width,  color=control_colors[mode],  label=control_labels[mode])
    plt.xticks(x, fluids)
    plt.ylabel("Initial Liquid Mass Retained [%]")
    plt.title("Final Propellant Retention: "  + environment_labels[environment])
    plt.ylim(0, 110)
    plt.legend()
    plt.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
# PLOT 8: FINAL ENERGY COMPARISON

for environment in heat_profiles:

    plt.figure(figsize=(10, 5))
    for j, mode in enumerate(control_modes):
        energy = []
        for f in fluids:

            r = results_7[f][environment][mode]
            if r["depleted"]:
                # Full-mission energy unavailable
                energy.append(np.nan)
            else:

                energy.append(r["E_total"])
        plt.bar(x+(j-1.5)*width,  energy,  width,  color=control_colors[mode],  label=control_labels[mode])
    plt.xticks(x, fluids)
    plt.ylabel("Electrical Energy [kWh]")
    plt.title("Mission Energy Consumption: "  + environment_labels[environment])
    plt.legend()
    plt.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
# PLOT 9: TEMPERATURE TRACKING ERROR

for environment in heat_profiles:

    plt.figure(figsize=(10, 5))
    for fluid_i in fluids:

        r = results_7[fluid_i][environment]["temperature_PI"]
        error = (r["T_history"]-r["T_set"])
        plt.plot(r["t_days"],  error,  color=colors[fluid_i],  linewidth=1.8,  label=fluid_i)
    plt.axhline(0, color="black", linestyle="--")
    plt.xlabel("Time [days]")
    plt.ylabel("Temperature Error [K]")
    plt.title("PI Temperature Tracking Error: "  + environment_labels[environment])
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
# PLOT 10: ENERGY-RETENTION TRADE-OFF

for environment in heat_profiles:

    plt.figure(figsize=(10, 5))
    for fluid_i in fluids:

        for mode in control_modes:

            r = results_7[fluid_i][environment][mode]
            if r["depleted"]:
                continue
            plt.scatter(r["E_total"],  r["percent_remaining"][-1],  color=colors[fluid_i],  s=70)
            plt.annotate(
                fluid_i + ": " + control_labels[mode],
                (
                    r["E_total"],
                    r["percent_remaining"][-1]
                ),
                xytext=(4, 5),
                textcoords="offset points",
                fontsize=7
            )
    plt.xlabel("Electrical Energy [kWh]")
    plt.ylabel("Liquid Retained [%]")
    plt.title("Energy-Retention Trade-Off: "  + environment_labels[environment])
    plt.ylim(0, 110)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
plt.show()
# CONTROL STRATEGY SUMMARY
retention_target = 99.0
print("\nCONTROL STRATEGY SUMMARY")
print("=" * 70)
for fluid_i in fluids:

    print(f"\n{fluid_i.upper()}")
    for environment in heat_profiles:

        cases = results_7[fluid_i][environment]
        valid_cases = {
            mode: r
            for mode, r in cases.items()
            if (
                not r["depleted"]
                and r["percent_remaining"][-1]
                    >= retention_target
                and r["m_vented"][-1] < 1e-6
                and not r["pressure_violation"]
                and not r["max_pressure_violation"]
            )
        }
        print(f"\nEnvironment: "  f"{environment_labels[environment]}")
        if not valid_cases:

            print("No strategy satisfies all " "mission requirements.")
            continue
        best_mode = min(valid_cases,  key=lambda mode:  valid_cases[mode]["E_total"])
        r_best = valid_cases[best_mode]
        print(f"Best valid strategy: " f"{control_labels[best_mode]}")
        print(f"Liquid retained: " f"{r_best['percent_remaining'][-1]:.4f}%")
        print(f"Total mass vented: " f"{r_best['m_vented'][-1]:.6f} kg")
        print(f"Electrical energy: " f"{r_best['E_total']:.4f} kWh")
        print(f"Maximum pressure: " f"{np.max(r_best['P_history'])/1000:.4f} kPa")
        print(f"Peak electrical power: " f"{r_best['W_peak']:.4f} W")
        r_temp = cases["temperature_PI"]
        if (not r_temp["depleted"]  and r_temp["E_total"] > 0):
            energy_savings = (r_temp["E_total"]  - r_best["E_total"])
            percent_savings = (100*energy_savings  / r_temp["E_total"])
            print(f"Energy savings vs temperature PI: " f"{energy_savings:.4f} kWh")
            print(f"Percentage energy savings: " f"{percent_savings:.2f}%")
# CROSS-VERIFICATION WITH ORIGINAL MODEL
from tank_model import simulate_tank
print("\nDYNAMIC MODEL CROSS-VERIFICATION")
print("=" * 70)
for fluid_i in fluids:

    for mode, Q_test in [("passive", 0.0),  ("constant", Q_in)]:
        r_original = simulate_tank(
            fluid=fluid_i,
            P0=P0,
            V_tank=V_tank,
            fill=fill,
            Q_in=Q_in,
            P_set=P_relief,
            mission_days=mission_days,
            Q_cool=Q_test
        )
        r_dynamic = results_7[fluid_i]["constant"][mode]
        mass_difference = abs(r_original["m_liquid_history"][-1]  - r_dynamic["m_liquid_history"][-1])
        pressure_difference = abs(r_original["P_history"][-1]  - r_dynamic["P_history"][-1])
        temperature_difference = abs(r_original["T_history"][-1]  - r_dynamic["T_history"][-1])
        vent_difference = abs(r_original["m_vented"][-1]  - r_dynamic["m_vented"][-1])
        print(f"\n{fluid_i.upper()} | "  f"{control_labels[mode]}")
        print(f"Final liquid mass difference: " f"{mass_difference:.8e} kg")
        print(f"Final pressure difference: " f"{pressure_difference:.8e} Pa")
        print(f"Final temperature difference: " f"{temperature_difference:.8e} K")
        print(f"Vented mass difference: " f"{vent_difference:.8e} kg")
# TIME-STEP CONVERGENCE TEST
print("\nTIME-STEP CONVERGENCE TEST")
print("=" * 70)
test_fluid = "Hydrogen"
gains = controller_gains[test_fluid]
convergence_results = {}
for dt_test in [1200, 600, 300]:
    r = simulate_dynamic_tank(
        fluid=test_fluid,
        P0=P0,
        V_tank=V_tank,
        fill=fill,
        P_set=P_relief,
        P_max=P_max,
        mission_days=mission_days,
        heat_function=sinusoidal_heat,
        control_mode="temperature_PI",
        Q_constant=Q_in,
        Q_cool_max=Q_cool_max,
        T_H=T_H,
        eta_COP=eta_COP,
        T_set=gains["T0"],
        Kp=gains["Kp_T"],
        Ki=gains["Ki_T"],
        Q_feedforward=Q_in,
        dt=dt_test
    )
    convergence_results[dt_test] = r
    print(f"\nTime step: {dt_test} s")
    print(f"Final liquid mass: " f"{r['m_liquid_history'][-1]:.8f} kg")
    print(f"Electrical energy: " f"{r['E_total']:.8f} kWh")
    print(f"Maximum temperature error: " f"{np.max(np.abs(r['T_history']-r['T_set'])):.8f} K")
    print(f"Mass balance error: " f"{r['mass_error']:.6e} kg")
    print(f"Energy balance error: " f"{r['energy_error']:.6e} J")
E_600 = convergence_results[600]["E_total"]
E_300 = convergence_results[300]["E_total"]
relative_difference = (100*abs(E_600-E_300)/E_300)
print(f"\nEnergy difference between " f"600 s and 300 s: " f"{relative_difference:.6f}%")
