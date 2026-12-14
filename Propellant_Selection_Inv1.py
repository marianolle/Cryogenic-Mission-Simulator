#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone investigation of propellant selection.

Author: Maria Nolle
"""
import numpy as np
from CoolProp.CoolProp import PropsSI
import math
import matplotlib.pyplot as plt

# Working fluids
fluids = ["Oxygen", "Hydrogen", "Methane"]
# Default working fluid for individual simulations
fluid = "Methane"

# Initial tank conditions
P0 = 101325     # Initial absolute pressure [Pa]
D_tank = 1.4    # Tank diameter [m]
r_tank = D_tank/2 # Tank radius [m]

# Spherical tank geometry
S_tank = 4*math.pi*(r_tank**2) # Tank Surface Area [m^2]
V_tank = (4/3)*math.pi*(r_tank**3)  # Total tank volume [m^3]
fill = 0.80     # Initial liquid volume fraction

# Thermal environment
T_env = 294.4   # External boundary temperature [K]
T_H = 311.0     # Cryocooler heat rejection temperature [K]
q_MLI = 1.672   # Reference insulation heat flux [W/m^2]
f_other = 0.15  # Fraction of heat leakage from other souces
Q_in = q_MLI*S_tank/(1-f_other)    # Environmental heat leakage [W]
# Pressure limits
P_relief = 250000   # Venting pressure [Pa]
P_max = 350000      # Assumed upper pressure safety lmit [Pa]

# Cryocooler parameters
eta_COP = 0.20      # Fraction of Carnot COP

# Simulation duration
mission_days = 30
seconds_per_day = 86400
t_final = mission_days * seconds_per_day # [s]

# Initial saturation temperature
T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
# Saturation properties
rho_l = PropsSI("D", "T", T0, "Q", 0, fluid)
rho_v = PropsSI("D", "T", T0, "Q", 1, fluid)
h_l = PropsSI("H", "T", T0, "Q", 0, fluid)
h_v = PropsSI("H", "T", T0, "Q", 1, fluid)
h_fg = h_v-h_l

# Specific internal energies [J/kg]
u_l = PropsSI("U", "T", T0, "Q", 0, fluid)
u_v = PropsSI("U", "T", T0, "Q", 1, fluid)
# Initial liquid and vapor volumes
V_l = fill*V_tank
V_v = V_tank - V_l

# Initial liquid and vapor masses
m_l = rho_l*V_l
m_v = rho_v*V_v

# Initial total mass and internal energy
m_total = m_l + m_v
U0 = m_l*u_l + m_v*u_v
print("\nINITIAL TANK CONDITIONS")
print("-" * 40)
print(f"Working fluid: {fluid}")
print(f"Tank diameter: {D_tank:.3f} m")
print(f"Tank volume: {V_tank:.3f} m^3")
print(f"Tank surface area: {S_tank:.3f} m^2")
print(f"Initial temperature: {T0:.3f} K")
print(f"Initial pressure: {P0/1000:.3f} kPa")
print(f"Initial fill fraction: {fill*100:.1f}%")
print(f"Liquid density: {rho_l:.3f} kg/m^3")
print(f"Vapor density: {rho_v:.3f} kg/m^3")
print(f"Initial liquid mass: {m_l:.3f} kg")
print(f"Initial vapor mass: {m_v:.3f} kg")
print(f"Total initial mass: {m_total:.3f} kg")
print(f"Latent heat: {h_fg/1000:.3f} kJ/kg")
print(f"Heat leakage: {Q_in:.3f} W")
print(f"Initial internal energy: {U0:.3f} J")
# INVESTIGATION 1A: PASSIVE BOIL-OFF

# Passive boil-off function
def passive_boiloff(fluid, P0, V_tank, fill, Q_in, mission_days):
    # Initial saturation properties
    """Estimate constant-pressure evaporation using Q_in/h_fg. Inputs use Pa, m^3, W and days; fill is a volume fraction. Returns time histories and energy residual."""
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", P0, "Q", 1, fluid)
    h_l = PropsSI("H", "P", P0, "Q", 0, fluid)
    h_v = PropsSI("H", "P", P0, "Q", 1, fluid)
    h_fg = h_v-h_l

    # Initial liquid and vapor volumes
    V_l = fill*V_tank
    V_v = (1-fill)*V_tank
    # Initial liquid and vapor mass
    m_l0 = rho_l*V_l
    m_v0 = rho_v*V_v

    # Time arrays
    t_days = np.linspace(0, mission_days, 1000)
    t_seconds = t_days*86400

    # Approximate boil-off rate [kg/s]
    m_dot_boil = Q_in/h_fg

    # Time until complete liquid depletion
    if m_dot_boil > 0:
        t_depletion = m_l0/m_dot_boil
    else:
        t_depletion = np.inf

    # Remaining liquid mass
    m_remaining = np.maximum(m_l0 - m_dot_boil*t_seconds,0)
    # Cumulative liquid mass loss
    m_loss = m_l0 - m_remaining

    # Percentage of initial liquid retained
    percent_remaining = 100*m_remaining/m_l0

    # Percentage of initial liquid lost
    percent_loss = 100*m_loss/m_l0

    # SIMPLIFIED ENERGY BALANCE VERIFICATION

    # Time during which liquid remains
    t_effective = np.minimum(t_seconds,t_depletion)
    # Heat supplied during liquid evaporation
    E_in = Q_in*t_effective

    # Energy absorbed by evaporation
    E_evap = m_loss*h_fg

    # Energy balance residual
    energy_error = np.max(np.abs(E_in-E_evap))
    # Store simulation results
    return{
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

# RUN ALL THREE PROPELLANT SIMULATIONS
results={}
for fluid_i in fluids:
    results[fluid_i] = passive_boiloff(
        fluid=fluid_i,
        P0=P0,
        V_tank=V_tank,
        fill=fill,
        Q_in=Q_in,
        mission_days=mission_days
    )

# DISPLAY SIMULATION RESULTS

for fluid_i, r in results.items():
    print(f"\n{fluid_i.upper()} PASSIVE BOIL-OFF RESULTS")
    print("-" * 45)
    print(f"Initial temperature: {r['T0']:.2f} K")
    print(f"Initial pressure: {r['P0']/1000:.2f} kPa")
    print(f"Initial liquid mass: {r['m_l0']:.2f} kg")
    print(f"Liquid density: {r['rho_l']:.2f} kg/m^3")
    print(f"Latent heat: {r['h_fg']/1000:.2f} kJ/kg")
    print(f"Heat leakage: {r['Q_in']:.2f} W")
    print(f"Boil-off rate: {r['m_dot_boil']:.8f} kg/s")
    print(f"Daily boil-off: {r['daily_boiloff']:.2f} kg/day")
    print(f"Mission duration: {mission_days} days")
    print(f"Remaining liquid: {r['m_remaining'][-1]:.2f} kg")
    print(f"Total liquid lost: {r['m_loss'][-1]:.2f} kg")
    print(f"Percentage lost: {r['percent_loss'][-1]:.2f}%")
    print(f"Time until depletion: {r['depletion_days']:.2f} days")
    print(f"Energy balance error: {r['energy_error']:.6e} J")
# COMPARATIVE PLOTS
colors = {"Oxygen": "tab:blue", "Hydrogen": "tab:orange", "Methane": "tab:green"}
# Plot 1: Remaining liquid mass
plt.figure(figsize=(9, 5))
for fluid_i, r in results.items():
    plt.plot(r["t_days"], r["m_remaining"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Remaining Liquid Mass [kg]")
plt.title("Remaining Cryogenic Propellant Mass")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# Plot 2: Cumulative liquid mass loss
plt.figure(figsize=(9, 5))
for fluid_i, r in results.items():
    plt.plot(r["t_days"], r["m_loss"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Cumulative Liquid Mass Loss [kg]")
plt.title("Cumulative Cryogenic Propellant Boil-Off")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# Plot 3: Percentage of liquid retained
plt.figure(figsize=(9, 5))
for fluid_i, r in results.items():
    plt.plot(r["t_days"], r["percent_remaining"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Initial Liquid Mass Remaining [%]")
plt.title("Cryogenic Propellant Retention")
plt.ylim(0, 105)
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# Plot 4: Final percentage loss
plt.figure(figsize=(8, 5))
final_losses = [results[f]["percent_loss"][-1] for f in fluids]
bars = plt.bar(fluids, final_losses, color=[colors[f] for f in fluids])
plt.bar_label(bars, fmt="%.2f%%", padding=3)
plt.ylabel("Initial Liquid Mass Lost [%]")
plt.title(f"Propellant Loss After {mission_days} Days")
plt.ylim(0, 110)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.show()
# INVESTIGATION 1B: SELF-PRESSURIZATION AND PRESSURE RELIEF

def simulate_tank(fluid, P0, V_tank, fill, Q_in, P_set, mission_days, Q_cool=0.0):
    # INITIAL THERMODYNAMIC CONDITIONS
    """Calculate equilibrium tank histories with constant heat input and ideal vapor relief. Pressures are Pa, volume m^3, heat rates W and duration days. Returns histories and conservation residuals."""
    T0 = PropsSI("T", "P", P0, "Q", 0, fluid)
    rho_l = PropsSI("D", "P", P0, "Q", 0, fluid)
    rho_v = PropsSI("D", "P", P0, "Q", 1, fluid)
    u_l = PropsSI("U", "P", P0, "Q", 0, fluid)
    u_v = PropsSI("U", "P", P0, "Q", 1, fluid)
    # Initial phase volumes
    V_l = fill * V_tank
    V_v = (1 - fill) * V_tank
    # Initial phase masses
    m_l0 = rho_l * V_l
    m_v0 = rho_v * V_v

    # Initial total mass and bulk density
    m_total = m_l0 + m_v0
    rho_total = m_total / V_tank

    # Initial total internal energy
    U0 = m_l0 * u_l + m_v0 * u_v

    # Net heat input
    Q_net = Q_in - Q_cool

    # Input validation
    if not 0 < fill < 1:
        raise ValueError("Fill fraction must be between 0 and 1.")
    if P_set <= P0:
        raise ValueError("Relief pressure must exceed initial pressure.")
    if Q_net < 0:
        raise ValueError("Net cooling is not yet supported by this model.")
    # Time arrays
    t_days = np.linspace(0, mission_days, 1000)
    t_seconds = t_days * 86400

    # SATURATION PROPERTIES AT RELIEF PRESSURE
    T_limit = PropsSI("T", "P", P_set, "Q", 0, fluid)
    rho_l_limit = PropsSI("D", "P", P_set, "Q", 0, fluid)
    rho_v_limit = PropsSI("D", "P", P_set, "Q", 1, fluid)
    u_l_limit = PropsSI("U", "P", P_set, "Q", 0, fluid)
    u_v_limit = PropsSI("U", "P", P_set, "Q", 1, fluid)
    h_l_limit = PropsSI("H", "P", P_set, "Q", 0, fluid)
    h_v_limit = PropsSI("H", "P", P_set, "Q", 1, fluid)
    h_fg_limit = h_v_limit - h_l_limit

    # Specific volumes
    v_total = V_tank / m_total
    v_l_limit = 1 / rho_l_limit
    v_v_limit = 1 / rho_v_limit

    # Vapor quality at relief pressure
    x_limit = ((v_total - v_l_limit) / (v_v_limit - v_l_limit))
    # Verify two-phase conditions
    if Q_net > 0 and not 0 <= x_limit <= 1:
        raise ValueError(f"{fluid}: Relief state is outside the two-phase region.")
    # Internal energy at relief pressure
    U_limit = m_total * ((1 - x_limit) * u_l_limit + x_limit * u_v_limit)
    # VALVE OPENING AND VENTING RATE

    if Q_net > 0:

        # Time until relief valve opens
        t_open = (U_limit - U0) / Q_net
        # Saturated vapor venting rate [kg/s]
        m_dot_vent = (Q_net / h_fg_limit * (1 - rho_v_limit / rho_l_limit))
    else:

        # Perfect heat-load compensation
        t_open = np.inf
        m_dot_vent = 0.0

    # Time until complete liquid depletion
    if m_dot_vent > 0:

        t_depletion = t_open + (m_total - rho_v_limit * V_tank) / m_dot_vent
    else:
        t_depletion = np.inf

    # Stop simulation at liquid depletion
    depleted = t_depletion <= t_seconds[-1]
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
        # CASE 1: VALVE CLOSED

        if t < t_open:

            # Closed rigid tank energy balance
            U_history[i] = U0 + Q_net * t
            # Total mass remains constant
            m_total_history[i] = m_total
            # Current specific internal energy
            u_current = U_history[i] / m_total
            # Determine thermodynamic state
            T_history[i] = PropsSI("T", "D", rho_total, "U", u_current, fluid)
            P_history[i] = PropsSI("P", "D", rho_total, "U", u_current, fluid)
            # Vapor quality
            x = PropsSI("Q", "D", rho_total, "U", u_current, fluid)
            if not 0 <= x <= 1:
                raise ValueError(f"{fluid}: Single-phase state encountered.")
            # Liquid and vapor masses
            m_vapor_history[i] = x * m_total
            m_liquid_history[i] = ((1 - x) * m_total)
        # CASE 2: VALVE OPEN
        else:

            # Time elapsed since valve opening
            venting_time = t - t_open

            # Cumulative vented mass
            m_vented[i] = (m_dot_vent * venting_time)
            # Remaining total tank mass
            m_total_history[i] = (m_total - m_vented[i])
            # Constant-pressure saturated state
            P_history[i] = P_set
            T_history[i] = T_limit
            # Liquid mass from volume constraint
            m_liquid_history[i] = (
                m_total_history[i] / rho_v_limit
                - V_tank
) / (1 / rho_v_limit - 1 / rho_l_limit)
            # Prevent small negative rounding errors
            m_liquid_history[i] = max(m_liquid_history[i], 0)
            # Remaining vapor mass
            m_vapor_history[i] = (m_total_history[i] - m_liquid_history[i])
            # Total stored internal energy
            U_history[i] = (m_liquid_history[i] * u_l_limit + m_vapor_history[i] * u_v_limit)
    # PROPELLANT RETENTION

    # Liquid mass lost
    m_liquid_loss = m_l0 - m_liquid_history

    # Percentage of initial liquid remaining
    percent_remaining = (100 * m_liquid_history / m_l0)
    # Percentage of initial liquid lost
    percent_liquid_loss = (100 * m_liquid_loss / m_l0)
    # Percentage of initial total mass vented
    percent_vented = (100 * m_vented / m_total)
    # MASS AND ENERGY BALANCE VERIFICATION

    # Mass conservation
    mass_error = np.max(np.abs(m_liquid_history + m_vapor_history + m_vented - m_total))
    # Expected internal energy
    U_expected = (U0 + Q_net * t_seconds - m_vented * h_v_limit)
    # Energy conservation
    energy_error = np.max(np.abs(U_history - U_expected))
    # Tank volume verification
    rho_l_history = np.array([PropsSI("D", "P", p, "Q", 0, fluid) for p in P_history])
    rho_v_history = np.array([PropsSI("D", "P", p, "Q", 1, fluid) for p in P_history])
    V_calculated = (m_liquid_history / rho_l_history + m_vapor_history / rho_v_history)
    volume_error = np.max(np.abs(V_calculated - V_tank))
    # Pressure regulation verification
    pressure_violation = np.any(P_history > P_set + 1.0)
    # STORE SIMULATION RESULTS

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
# RUN INVESTIGATION 1B
results_1B = {}
for fluid_i in fluids:

    results_1B[fluid_i] = simulate_tank(
        fluid=fluid_i,
        P0=P0,
        V_tank=V_tank,
        fill=fill,
        Q_in=Q_in,
        P_set=P_relief,
        mission_days=mission_days,
        Q_cool=0.0
    )
# DISPLAY INVESTIGATION 1B RESULTS

for fluid_i, r in results_1B.items():
    print(f"\n{fluid_i.upper()} PRESSURE RELIEF RESULTS")
    print("-" * 50)
    print(f"Initial temperature: {r['T0']:.2f} K")
    print(f"Initial pressure: {r['P0']/1000:.2f} kPa")
    print(f"Initial liquid mass: {r['m_l0']:.2f} kg")
    print(f"Initial vapor mass: {r['m_v0']:.2f} kg")
    print(f"Heat leakage: {r['Q_in']:.3f} W")
    print(f"Cooling capacity: {r['Q_cool']:.3f} W")
    print(f"Relief pressure: {r['P_set']/1000:.2f} kPa")
    print(f"Relief temperature: {r['T_limit']:.2f} K")
    if r["t_open_days"] <= r["t_days"][-1]:
        print(f"Valve opening time: " f"{r['t_open_days']:.2f} days")
        print(f"Venting rate: " f"{r['m_dot_vent']:.8f} kg/s")
        print(f"Daily venting: " f"{r['daily_venting']:.2f} kg/day")
    else:
        print("Relief valve did not open during simulation.")
    print(f"Simulation duration: {r['t_days'][-1]:.2f} days")
    print(f"Final pressure: {r['P_history'][-1]/1000:.2f} kPa")
    print(f"Final temperature: {r['T_history'][-1]:.2f} K")
    print(f"Remaining liquid: {r['m_liquid_history'][-1]:.2f} kg")
    print(f"Remaining vapor: {r['m_vapor_history'][-1]:.2f} kg")
    print(f"Total liquid lost: {r['m_liquid_loss'][-1]:.2f} kg")
    print(f"Total mass vented: {r['m_vented'][-1]:.2f} kg")
    print(f"Percentage liquid lost: {r['percent_liquid_loss'][-1]:.2f}%")
    print(f"Percentage liquid retained: {r['percent_remaining'][-1]:.2f}%")
    print(f"Percentage total mass vented: {r['percent_vented'][-1]:.2f}%")
    print(f"Liquid depleted: {r['depleted']}")
    # Model verification
    print("\nMODEL VERIFICATION")
    print(f"Mass balance error: {r['mass_error']:.6e} kg")
    print(f"Energy balance error: {r['energy_error']:.6e} J")
    print(f"Volume balance error: {r['volume_error']:.6e} m^3")
    print(f"Relief pressure exceeded: {r['pressure_violation']}")
    print(f"Safety pressure exceeded: " f"{np.any(r['P_history'] > P_max)}")
# INVESTIGATION 1B: COMPARATIVE PLOTS
colors = {"Oxygen": "tab:blue", "Hydrogen": "tab:orange", "Methane": "tab:green"}
# PLOT 1: PRESSURE VS TIME
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["P_history"] / 1000, label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.axhline(P_relief / 1000, color="black", linestyle="--", label="Relief pressure")
plt.xlabel("Time [days]")
plt.ylabel("Tank Pressure [kPa]")
plt.title("Cryogenic Tank Self-Pressurization")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 2: TEMPERATURE VS TIME
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["T_history"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Tank Temperature [K]")
plt.title("Cryogenic Tank Temperature Evolution")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: REMAINING LIQUID MASS
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["m_liquid_history"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Remaining Liquid Mass [kg]")
plt.title("Liquid Propellant Retention with Pressure Relief")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 4: PERCENTAGE LIQUID RETAINED
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["percent_remaining"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Initial Liquid Mass Remaining [%]")
plt.title("Relative Propellant Retention")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 5: CUMULATIVE VENTED MASS
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["m_vented"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Cumulative Vented Mass [kg]")
plt.title("Propellant Loss Through Pressure Relief")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 6: PERCENTAGE TOTAL MASS VENTED
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1B.items():
    plt.plot(r["t_days"], r["percent_vented"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Initial Total Mass Vented [%]")
plt.title("Relative Propellant Loss Through Venting")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.show()
# INVESTIGATION 1C: ACTIVE REFRIGERATION
results_1C = {}
for fluid_i in fluids:

    # Run tank simulation with active cooling
    r = simulate_tank(
        fluid=fluid_i,
        P0=P0,
        V_tank=V_tank,
        fill=fill,
        Q_in=Q_in,
        P_set=P_relief,
        mission_days=mission_days,
        Q_cool=Q_in
    )

    # Cold-side temperature [K]
    T_cold = r["T_history"]
    # Carnot coefficient of performance
    COP_carnot = T_cold / (T_H - T_cold)
    # Actual coefficient of performance
    COP_actual = eta_COP * COP_carnot

    # Electrical power required [W]
    W_elec = r["Q_cool"] / COP_actual
    # Heat rejected to environment [W]
    Q_reject = r["Q_cool"] + W_elec
    # Cumulative electrical energy [kWh]
    E_elec = W_elec[0] * r["t_seconds"] / 3.6e6
    # Total electrical energy [kWh]
    E_total = E_elec[-1]
    # Entropy generation rate [W/K]
    S_gen = Q_reject / T_H - r["Q_cool"] / T_cold
    # Second law verification
    second_law = np.all(S_gen >= 0)
    # First law verification for cryocooler
    refrigeration_error = np.max(np.abs(Q_reject - r["Q_cool"] - W_elec))
    # Store refrigeration results
    r.update({
        "COP_carnot": COP_carnot,
        "COP_actual": COP_actual,
        "W_elec": W_elec,
        "Q_reject": Q_reject,
        "E_elec": E_elec,
        "E_total": E_total,
        "S_gen": S_gen,
        "second_law": second_law,
        "refrigeration_error": refrigeration_error
    })
    results_1C[fluid_i] = r
# DISPLAY INVESTIGATION 1C RESULTS

for fluid_i, r in results_1C.items():
    print(f"\n{fluid_i.upper()} ACTIVE REFRIGERATION RESULTS")
    print("-" * 50)
    print(f"Initial temperature: {r['T0']:.2f} K")
    print(f"Initial pressure: {r['P0']/1000:.2f} kPa")
    print(f"Initial liquid mass: {r['m_l0']:.2f} kg")
    print(f"Heat leakage: {r['Q_in']:.3f} W")
    print(f"Cooling capacity: {r['Q_cool']:.3f} W")
    print(f"Net heat input: {r['Q_net']:.3f} W")
    print(f"Heat rejection temperature: {T_H:.2f} K")
    print("\nREFRIGERATION PERFORMANCE")
    print(f"Carnot COP: {np.mean(r['COP_carnot']):.4f}")
    print(f"Actual COP: {np.mean(r['COP_actual']):.4f}")
    print(f"Electrical power: {np.mean(r['W_elec']):.2f} W")
    print(f"Heat rejection: {np.mean(r['Q_reject']):.2f} W")
    print(f"Total electrical energy: {r['E_total']:.2f} kWh")
    print("\nFINAL TANK CONDITIONS")
    print(f"Mission duration: {r['t_days'][-1]:.2f} days")
    print(f"Final temperature: {r['T_history'][-1]:.2f} K")
    print(f"Final pressure: {r['P_history'][-1]/1000:.2f} kPa")
    print(f"Remaining liquid: {r['m_liquid_history'][-1]:.2f} kg")
    print(f"Total liquid lost: {r['m_liquid_loss'][-1]:.6f} kg")
    print(f"Total mass vented: {r['m_vented'][-1]:.6f} kg")
    print(f"Percentage liquid retained: {r['percent_remaining'][-1]:.2f}%")
    print("\nMODEL VERIFICATION")
    print(f"Mass balance error: {r['mass_error']:.6e} kg")
    print(f"Energy balance error: {r['energy_error']:.6e} J")
    print(f"Volume balance error: {r['volume_error']:.6e} m^3")
    print(f"Refrigeration energy balance error: " f"{r['refrigeration_error']:.6e} W")
    print(f"Entropy generation: {np.mean(r['S_gen']):.6f} W/K")
    print(f"Second law satisfied: {r['second_law']}")
    print(f"Relief pressure exceeded: {r['pressure_violation']}")
    print(f"Safety pressure exceeded: " f"{np.any(r['P_history'] > P_max)}")
# PLOT 1: ELECTRICAL POWER REQUIREMENTS
power_values = [np.mean(results_1C[f]["W_elec"]) for f in fluids]
plt.figure(figsize=(8, 5))
bars = plt.bar(fluids, power_values, color=[colors[f] for f in fluids])
plt.bar_label(bars, fmt="%.2f W", padding=3)
plt.ylabel("Electrical Power [W]")
plt.title("Electrical Power Required for Zero Boil-Off")
plt.ylim(0, max(power_values) * 1.15)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
# PLOT 2: CUMULATIVE ELECTRICAL ENERGY
plt.figure(figsize=(9, 5))
for fluid_i, r in results_1C.items():
    plt.plot(r["t_days"], r["E_elec"], label=fluid_i, color=colors[fluid_i], linewidth=2)
plt.xlabel("Time [days]")
plt.ylabel("Electrical Energy Consumption [kWh]")
plt.title("Cumulative Energy Required for Zero Boil-Off")
plt.legend()
plt.grid(True, alpha=0.3)
plt.tight_layout()
# PLOT 3: CRYOCOOLER COP COMPARISON
COP_values = [np.mean(results_1C[f]["COP_actual"]) for f in fluids]
plt.figure(figsize=(8, 5))
bars = plt.bar(fluids, COP_values, color=[colors[f] for f in fluids])
plt.bar_label(bars, fmt="%.4f", padding=3)
plt.ylabel("Actual Coefficient of Performance")
plt.title("Cryocooler Performance by Propellant")
plt.ylim(0, max(COP_values) * 1.15)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.show()
# INVESTIGATION 1: FINAL COMPARISON
retention_1A = [results[f]["percent_remaining"][-1] for f in fluids]
retention_1B = [results_1B[f]["percent_remaining"][-1] for f in fluids]
retention_1C = [results_1C[f]["percent_remaining"][-1] for f in fluids]
x = np.arange(len(fluids))
width = 0.25
plt.figure(figsize=(10, 6))
bars1 = plt.bar(x - width, retention_1A, width, label="1A: Passive Boil-Off")
bars2 = plt.bar(x, retention_1B, width, label="1B: Pressure Relief")
bars3 = plt.bar(x + width, retention_1C, width, label="1C: Active Refrigeration")
plt.bar_label(bars1, fmt="%.1f%%", padding=3)
plt.bar_label(bars2, fmt="%.1f%%", padding=3)
plt.bar_label(bars3, fmt="%.1f%%", padding=3)
plt.xticks(x, fluids)
plt.ylabel("Initial Liquid Mass Retained [%]")
plt.title("Effect of Thermal Management on Propellant Retention")
plt.ylim(0, 115)
plt.legend(loc="lower center")
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()
plt.show()
# ENERGY COST OF PROPELLANT PRESERVATION

for fluid_i in fluids:

    mass_saved = (results_1C[fluid_i]["m_liquid_history"][-1] - results_1B[fluid_i]["m_liquid_history"][-1])
    energy_used = results_1C[fluid_i]["E_total"]
    if mass_saved > 0:

        specific_energy = energy_used / mass_saved
        print(f"\n{fluid_i.upper()}")
        print(f"Liquid mass preserved: {mass_saved:.2f} kg")
        print(f"Electrical energy used: {energy_used:.2f} kWh")
        print(f"Energy per kg preserved: {specific_energy:.2f} kWh/kg")
