#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Coupled fuel and oxidizer storage through a shared electrical budget.

Author: Maria Nolle
"""
import math
import numpy as np
from CoolProp.CoolProp import PropsSI
from baseline import (P0, P_relief, P_max, q_MLI, f_other, T_H, eta_COP)
from mission_scenarios import lunar_daylight, next_lunar_boundary
from contingencies import MODES,active_at,factors,next_boundary,attitude_factors
# PROPELLANT SYSTEMS
PROPELLANT_SYSTEMS = {
    "Hydrolox": {
        "fuel": "Hydrogen",
        "oxidizer": "Oxygen",
        "mixture_ratio": 6.0
    },
    "Methalox": {
        "fuel": "Methane",
        "oxidizer": "Oxygen",
        "mixture_ratio": 3.5
    }
}

# INDIVIDUAL CRYOGENIC TANK

class CryogenicTank:

    """Represent a rigid, saturated two-phase tank using SI units."""
    def __init__(
            self,
            fluid,
            volume,
            fill_fraction,
            initial_pressure=P0,
            relief_pressure=P_relief,
            heat_flux=q_MLI,
            rejection_temperature=T_H,
            efficiency=eta_COP):
        self.fluid = fluid
        self.volume = volume
        self.fill = fill_fraction
        self.P0 = initial_pressure
        self.P_relief = relief_pressure
        self.T_H = rejection_temperature
        self.efficiency = efficiency
        self.radius = (3 * volume / (4 * math.pi))**(1 / 3)
        self.area = 4 * math.pi * self.radius**2
        self.Q_baseline = (heat_flux * self.area / (1 - f_other))
        # Initial saturation properties
        self.T = PropsSI("T", "P", self.P0, "Q", 0, fluid)
        self.P = self.P0
        rho_l = PropsSI("D", "P", self.P0, "Q", 0, fluid)
        rho_v = PropsSI("D", "P", self.P0, "Q", 1, fluid)
        u_l = PropsSI("U", "P", self.P0, "Q", 0, fluid)
        u_v = PropsSI("U", "P", self.P0, "Q", 1, fluid)
        self.m_liquid = (rho_l * volume * fill_fraction)
        self.m_vapor = (rho_v * volume * (1 - fill_fraction))
        self.mass = self.m_liquid + self.m_vapor
        self.U = (self.m_liquid * u_l + self.m_vapor * u_v)
        self.m_liquid_initial = self.m_liquid
        self.mass_initial = self.mass
        self.U_initial = self.U
        self.T_initial = self.T

        # Relief saturation properties
        self.T_relief = PropsSI("T", "P", self.P_relief, "Q", 0, fluid)
        self.rho_l_relief = PropsSI("D", "P", self.P_relief, "Q", 0, fluid)
        self.rho_v_relief = PropsSI("D", "P", self.P_relief, "Q", 1, fluid)
        self.u_l_relief = PropsSI("U", "P", self.P_relief, "Q", 0, fluid)
        self.u_v_relief = PropsSI("U", "P", self.P_relief, "Q", 1, fluid)
        self.h_l_relief = PropsSI("H", "P", self.P_relief, "Q", 0, fluid)
        self.h_v_relief = PropsSI("H", "P", self.P_relief, "Q", 1, fluid)
        self.h_fg_relief = (self.h_v_relief - self.h_l_relief)
        if self.mass / self.volume > self.rho_l_relief:

            raise ValueError(f"{fluid}: Initial fill is too high " "for the selected relief pressure.")
        # Cumulative quantities
        self.m_vented = 0.0
        self.E_heat = 0.0
        self.E_cool = 0.0
        self.E_vent = 0.0
        self.E_elec = 0.0
        self.Q_in = self.Q_baseline
        self.Q_cool = 0.0
        self.W_elec = 0.0
        self.Q_reject = 0.0
        self.valve_open = False
        self.depleted = False
        self.max_pressure = self.P
        self.max_mass_error = 0.0
        self.max_energy_error = 0.0
        self.max_volume_error = 0.0
        self.second_law = True

    # CRYOCOOLER PERFORMANCE

    def cop(self):
        """Return the fractional Carnot coefficient of performance."""
        return (self.efficiency * self.T / (self.T_H - self.T))
    def required_power(self, Q_in):
        return Q_in / self.cop()
    def cooling_rates(self, Q_in, power_available):
        COP = self.cop()
        # Electrical power is converted to
        # available refrigeration capacity.
        Q_available = power_available * COP

        # Prevent net cooling below the current
        # equilibrium state in this mission model.
        Q_cool = min(Q_in, Q_available)
        Q_cool = max(0.0, Q_cool)
        W_elec = Q_cool / COP

        return Q_cool, W_elec

    # RELIEF STATE

    def relief_state(self, mass):
        m_liquid = (mass / self.rho_v_relief - self.volume) / (1 / self.rho_v_relief - 1 / self.rho_l_relief)
        m_vapor = mass - m_liquid
        U_relief = (m_liquid * self.u_l_relief + m_vapor * self.u_v_relief)
        return m_liquid, m_vapor, U_relief

    # TIME UNTIL LIQUID DEPLETION

    def time_to_depletion(self, Q_in, power_available):
        if self.depleted:

            return 0.0
        Q_cool, _ = self.cooling_rates(Q_in, power_available)
        Q_net = Q_in - Q_cool

        if Q_net <= 1e-12:

            return np.inf
        _, _, U_relief = self.relief_state(self.mass)
        mass_at_depletion = (self.rho_v_relief * self.volume)
        max_ventable = max(0.0, self.mass - mass_at_depletion)
        energy_to_relief = max(0.0, U_relief - self.U)
        energy_to_depletion = (max_ventable * self.h_fg_relief / (1 - self.rho_v_relief / self.rho_l_relief))
        return (energy_to_relief + energy_to_depletion) / Q_net
    # ADVANCE TANK STATE

    def step(self, dt, Q_in, power_available):
        """Advance tank state by dt seconds with heat input and electrical power in W."""
        if self.depleted:

            return
        Q_cool, W_elec = self.cooling_rates(Q_in, power_available)
        Q_net = Q_in - Q_cool
        U_trial = self.U + Q_net * dt
        _, _, U_relief = self.relief_state(self.mass)
        dm_vent = 0.0
        self.valve_open = False

        # PRESSURE RELIEF

        if U_trial > U_relief:

            excess_energy = U_trial - U_relief
            dm_vent = (excess_energy / self.h_fg_relief * (1 - self.rho_v_relief / self.rho_l_relief))
            max_ventable = (self.mass - self.rho_v_relief * self.volume)
            dm_vent = min(dm_vent, max(0.0, max_ventable))
            self.mass -= dm_vent
            self.U = (U_trial - dm_vent * self.h_v_relief)
            self.P = self.P_relief
            self.T = self.T_relief
            m_l, m_v, _ = self.relief_state(self.mass)
            self.m_liquid = max(0.0, m_l)
            self.m_vapor = (self.mass - self.m_liquid)
            self.valve_open = dm_vent > 1e-10

        # SEALED TANK
        else:

            self.U = U_trial
            density = self.mass / self.volume
            specific_energy = self.U / self.mass
            self.T = PropsSI("T", "D", density, "U", specific_energy, self.fluid)
            self.P = PropsSI("P", "D", density, "U", specific_energy, self.fluid)
            quality = PropsSI("Q", "D", density, "U", specific_energy, self.fluid)
            if not 0 <= quality <= 1:

                raise ValueError(f"{self.fluid}: Unsupported " "single-phase state encountered.")
            self.m_vapor = quality * self.mass
            self.m_liquid = (self.mass - self.m_vapor)
        # CUMULATIVE ENERGY AND MASS
        self.m_vented += dm_vent
        self.E_heat += Q_in * dt
        self.E_cool += Q_cool * dt
        self.E_vent += (dm_vent * self.h_v_relief)
        self.E_elec += W_elec * dt
        self.Q_in = Q_in
        self.Q_cool = Q_cool
        self.W_elec = W_elec
        self.Q_reject = Q_cool + W_elec
        self.max_pressure = max(self.max_pressure, self.P)
        self.depleted = self.m_liquid <= 1e-7

        # NUMERICAL VALIDATION
        mass_error = abs(self.m_liquid + self.m_vapor + self.m_vented - self.mass_initial)
        energy_expected = (self.U_initial + self.E_heat - self.E_cool - self.E_vent)
        energy_error = abs(self.U - energy_expected)
        rho_l = PropsSI("D", "P", self.P, "Q", 0, self.fluid)
        rho_v = PropsSI("D", "P", self.P, "Q", 1, self.fluid)
        volume_calculated = (self.m_liquid / rho_l + self.m_vapor / rho_v)
        volume_error = abs(volume_calculated - self.volume)
        self.max_mass_error = max(self.max_mass_error, mass_error)
        self.max_energy_error = max(self.max_energy_error, energy_error)
        self.max_volume_error = max(self.max_volume_error, volume_error)
        # Fractional-Carnot refrigeration
        # guarantees nonnegative entropy generation
        # at the temperature used to calculate COP.

        if Q_cool > 0:

            T_cooling = (self.T_H / (1 + self.efficiency * W_elec / Q_cool))
            S_gen = (self.Q_reject / self.T_H - Q_cool / T_cooling)
            self.second_law = (self.second_law and S_gen >= -1e-9)
    # CURRENT TANK STATE

    def snapshot(self):
        """Return the current tank state and cumulative performance metrics."""
        rho_l = PropsSI("D", "P", self.P, "Q", 0, self.fluid)
        return {
            "fluid": self.fluid,
            "temperature": self.T,
            "pressure": self.P,
            "liquid_mass": self.m_liquid,
            "vapor_mass": self.m_vapor,
            "liquid_fraction": (
                self.m_liquid
                / rho_l
                / self.volume
            ),
            "retention": (
                100 * self.m_liquid
                / self.m_liquid_initial
            ),
            "vented_mass": self.m_vented,
            "heat_input": self.Q_in,
            "cooling_rate": self.Q_cool,
            "electrical_power": self.W_elec,
            "electrical_energy": (
                self.E_elec / 3.6e6
            ),
            "valve_open": self.valve_open,
            "depleted": self.depleted
        }

# DUAL-TANK SPACECRAFT MISSION

class SpacecraftMission:

    """Advance two tanks subject to shared power and energy limits."""
    def __init__(
            self,
            propellant_system="Hydrolox",
            total_volume=2.874,
            fuel_volume_fraction=None,
            fill_fraction=0.8,
            duration_days=30,
            power_budget=500.0,
            heat_flux=q_MLI,
            efficiency=eta_COP,
            environment="Constant",
            energy_budget_kwh=None,
            power_failure_day=None,
            power_remaining_fraction=1.0,
            contingency_window=None):
        if propellant_system not in PROPELLANT_SYSTEMS:

            raise ValueError("Unknown propellant system.")
        if total_volume <= 0 or duration_days <= 0:

            raise ValueError("Volume and mission duration must be positive.")
        if not 0 < fill_fraction < 1:

            raise ValueError("Invalid fill fraction.")
        if power_budget < 0:

            raise ValueError("Invalid electrical power budget.")
        if not 0 < efficiency <= 1:

            raise ValueError("Invalid Carnot efficiency.")
        self.system = propellant_system
        properties = PROPELLANT_SYSTEMS[propellant_system]
        self.mixture_ratio = properties["mixture_ratio"]
        self.duration_days = duration_days
        self.duration_seconds = (duration_days * 86400)
        self.power_budget = power_budget
        self.power_failure_day = power_failure_day
        self.power_remaining_fraction = (power_remaining_fraction)
        if not 0 <= power_remaining_fraction <= 1:

            raise ValueError("Invalid remaining power fraction.")
        if power_failure_day is not None:

            if not 0 <= power_failure_day < duration_days:

                raise ValueError("Power failure must occur during the mission.")
        self.contingency_window=tuple(contingency_window) if contingency_window is not None else None
        if self.contingency_window and not (len(self.contingency_window)==2 and 0<self.contingency_window[0]<self.contingency_window[1]<=duration_days):
            raise ValueError("Invalid contingency time window.")
        self.contingency_mode="uncontrolled"
        self.attitude="nominal"
        self.step_power_limit=power_budget
        self.environment = environment
        self.energy_budget_kwh = energy_budget_kwh
        self.time = 0.0
        self.completed = False
        self.failed = False
        self.status = "Ready"
        self.fuel_power_fraction = 0.5
        self.cooler_power_fraction = 1.0
        self.peak_power = 0.0

        # Calculate the volume allocation needed
        # to achieve the initial engine mixture ratio.
        rho_fuel = PropsSI("D", "P", P0, "Q", 0, properties["fuel"])
        rho_oxidizer = PropsSI("D", "P", P0, "Q", 0, properties["oxidizer"])
        self.ideal_fuel_fraction = (rho_oxidizer / (rho_oxidizer + self.mixture_ratio * rho_fuel))
        if fuel_volume_fraction is None:

            fuel_volume_fraction = (self.ideal_fuel_fraction)
        if not 0 < fuel_volume_fraction < 1:

            raise ValueError("Invalid fuel tank volume allocation.")
        self.fuel_volume_fraction = (fuel_volume_fraction)
        self.fuel = CryogenicTank(
            fluid=properties["fuel"],
            volume=(
                total_volume * fuel_volume_fraction
            ),
            fill_fraction=fill_fraction,
            heat_flux=heat_flux,
            efficiency=efficiency
        )
        self.oxidizer = CryogenicTank(
            fluid=properties["oxidizer"],
            volume=(
                total_volume
                * (1 - fuel_volume_fraction)
            ),
            fill_fraction=fill_fraction,
            heat_flux=heat_flux,
            efficiency=efficiency
        )
        self.initial_usable_propellant = (self.usable_propellant())
        self.initial_total_liquid = (self.fuel.m_liquid + self.oxidizer.m_liquid)
        self.history = []
        self.record_history()
    # THERMAL ENVIRONMENT
    def contingency_active(self):
        return active_at(self.contingency_window,self.time/86400)

    def contingency_factors(self,stance=None):
        return factors(self.contingency_window,self.time/86400,stance or self.contingency_mode)

    def flight_factors(self,stance=None,attitude=None):
        # Contingency response replaces routine orientation until the anomaly clears.
        return self.contingency_factors(stance) if self.contingency_active() else attitude_factors(attitude or self.attitude)

    def available_power(self,stance=None,attitude=None):
        power = self.power_budget
        if self.environment == "Lunar day/night" and not lunar_daylight(self.time / 86400):
            power *= 0.40
        if self.power_failure_day is not None:

            current_day = self.time / 86400

            if current_day >= self.power_failure_day:

                power *= self.power_remaining_fraction
        return power*self.flight_factors(stance,attitude)[1]

    def heat_multiplier(self,stance=None,attitude=None):
        return self.base_heat_multiplier()*self.flight_factors(stance,attitude)[0]

    def base_heat_multiplier(self):
        day = self.time / 86400

        if self.environment == "Lunar day/night":
            return 1.6 if lunar_daylight(day) else 0.4
        if self.environment == "Sinusoidal":

            return (1 + 0.4 * np.sin(2 * np.pi * day / 2))
        elif self.environment == "Step disturbance":

            if day >= self.duration_days / 2:

                return 2.0
        elif self.environment == "Severe disturbance":

            if day >= self.duration_days / 2:

                return 3.0

        return 1.0

    # PROPELLANT USABILITY

    def usable_propellant(self):
        """Return usable liquid propellant mass in kg at the required mixture ratio."""
        usable_fuel = min(self.fuel.m_liquid,  self.oxidizer.m_liquid / self.mixture_ratio)
        return (usable_fuel * (1 + self.mixture_ratio))
    def mixture_ratio_current(self):
        if self.fuel.m_liquid <= 1e-9:

            return np.inf

        return (self.oxidizer.m_liquid / self.fuel.m_liquid)
    def total_energy(self):
        return (self.fuel.E_elec + self.oxidizer.E_elec) / 3.6e6
    def total_vented(self):
        return (self.fuel.m_vented + self.oxidizer.m_vented)
    def usable_retention(self):
        return (100 * self.usable_propellant() / self.initial_usable_propellant)
    # AUTOMATIC POWER ALLOCATION

    def recommended_power_fraction(self):
        multiplier = self.heat_multiplier()
        fuel_required = self.fuel.required_power(self.fuel.Q_baseline * multiplier)
        oxidizer_required = (self.oxidizer.required_power(self.oxidizer.Q_baseline * multiplier))
        total_required = (fuel_required + oxidizer_required)
        if total_required <= 0:

            return 0.5

        return fuel_required / total_required

    # ADVANCE MISSION

    def advance(self, days, fuel_power_fraction, automatic=False, dt=600, cooler_power_fraction=1.0):
        """Advance the mission by the requested number of days with a specified fuel power fraction."""
        if self.completed or self.failed:

            return

        if days <= 0 or dt <= 0:

            raise ValueError("Invalid time interval.")
        if not 0 <= fuel_power_fraction <= 1:

            raise ValueError("Invalid power allocation.")
        if not 0 <= cooler_power_fraction <= 1:
            raise ValueError("Invalid cooling power fraction.")
        self.cooler_power_fraction = cooler_power_fraction
        self.status = "In progress"
        target_time = min(self.time + days * 86400, self.duration_seconds)
        while self.time < target_time - 1e-8:

            step = min(dt, target_time - self.time)
            anomaly_boundary=next_boundary(self.contingency_window,self.time/86400)
            if anomaly_boundary is not None:step=min(step,anomaly_boundary*86400-self.time)
            if self.environment == "Lunar day/night":
                boundary = next_lunar_boundary(self.time / 86400) * 86400
                step = min(step, boundary - self.time)
            if self.power_failure_day is not None:

                failure_time = (self.power_failure_day * 86400)
                if self.time < failure_time:

                    step = min(step, failure_time - self.time)
            if self.environment in ("Step disturbance", "Severe disturbance"):
                boundary = self.duration_seconds / 2
                if self.time < boundary < self.time + step:
                    step = boundary - self.time
            multiplier = self.heat_multiplier()
            Q_fuel = (self.fuel.Q_baseline * multiplier)
            Q_oxidizer = (self.oxidizer.Q_baseline * multiplier)
            if automatic:

                fuel_power_fraction = (self.recommended_power_fraction())
            self.fuel_power_fraction = (fuel_power_fraction)
            # Limit commanded cooling without changing the hardware power limit.
            # Apply the fraction anew at every step, including availability changes.
            self.step_power_limit=self.available_power()
            available_power = self.step_power_limit * cooler_power_fraction
            # Determine whether the cumulative
            # electrical energy budget is exhausted.

            if self.energy_budget_kwh is not None:

                remaining_energy = max(0.0, self.energy_budget_kwh - self.total_energy())
                available_power = min(available_power, remaining_energy * 3.6e6 / step)
            fuel_power = (available_power * fuel_power_fraction)
            oxidizer_power = (available_power * (1 - fuel_power_fraction))
            # Shorten the common time step if either
            # tank reaches liquid depletion.
            step = min(
                step,
                self.fuel.time_to_depletion(
                    Q_fuel, fuel_power
                ),
                self.oxidizer.time_to_depletion(
                    Q_oxidizer, oxidizer_power
                )
            )

            if step <= 1e-8:

                self.failed = True
                self.status = "Propellant depleted"
                break
            self.fuel.step(step, Q_fuel, fuel_power)
            self.oxidizer.step(step, Q_oxidizer, oxidizer_power)
            self.time += step
            self.peak_power = max(self.peak_power,  self.fuel.W_elec + self.oxidizer.W_elec)
            self.record_history()
            if (self.fuel.depleted or self.oxidizer.depleted):
                self.failed = True
                self.status = "Propellant depleted"
                break

            if (self.fuel.P > P_max + 1 or self.oxidizer.P > P_max + 1):
                self.failed = True
                self.status = "Pressure limit exceeded"
                break

        if (self.time >= self.duration_seconds - 1e-6 and not self.failed):
            self.completed = True
            self.status = "Mission completed"

    # SAVE MISSION HISTORY

    def record_history(self):
        f = self.fuel.snapshot()
        o = self.oxidizer.snapshot()
        self.history.append({
            "day": self.time / 86400,
            "fuel_temperature": f["temperature"],
            "oxidizer_temperature": o["temperature"],
            "fuel_pressure": f["pressure"] / 1000,
            "oxidizer_pressure": o["pressure"] / 1000,
            "fuel_fill": f["liquid_fraction"],
            "oxidizer_fill": o["liquid_fraction"],
            "fuel_vapor": f["vapor_mass"],
            "oxidizer_vapor": o["vapor_mass"],
            "fuel_valve": f["valve_open"],
            "oxidizer_valve": o["valve_open"],
            "fuel_mass": f["liquid_mass"],
            "oxidizer_mass": o["liquid_mass"],
            "fuel_retention": f["retention"],
            "oxidizer_retention": o["retention"],
            "fuel_cooling": f["cooling_rate"],
            "oxidizer_cooling": o["cooling_rate"],
            "fuel_heat": f["heat_input"],
            "oxidizer_heat": o["heat_input"],
            "fuel_power": f["electrical_power"],
            "oxidizer_power": o["electrical_power"],
            "total_power": (
                f["electrical_power"]
                + o["electrical_power"]
            ),
            "available_power": self.available_power(),
            "step_power_limit":self.step_power_limit,
            "contingency_active":self.contingency_active(),
            "contingency_mode":self.contingency_mode,
            "attitude":self.attitude,
            "cooler_power_fraction": self.cooler_power_fraction,
            "energy_kwh": self.total_energy(),
            "vented_mass": self.total_vented(),
            "usable_propellant": (
                self.usable_propellant()
            ),
            "usable_retention": (
                self.usable_retention()
            ),
            "mixture_ratio": (
                self.mixture_ratio_current()
            ),
            "fuel_power_fraction": (
                self.fuel_power_fraction
            )
        })
    # MISSION PERFORMANCE

    def summary(self):
        """Return final mission metrics and conservation checks."""
        return {
            "status": self.status,
            "day": self.time / 86400,
            "initial_usable_propellant": (
                self.initial_usable_propellant
            ),
            "usable_propellant": (
                self.usable_propellant()
            ),
            "usable_retention": (
                self.usable_retention()
            ),
            "mixture_ratio": (
                self.mixture_ratio_current()
            ),
            "required_mixture_ratio": (
                self.mixture_ratio
            ),
            "energy_kwh": self.total_energy(),
            "vented_mass": self.total_vented(),
            "peak_power": self.peak_power,
            "max_pressure_kpa": max(
                self.fuel.max_pressure,
                self.oxidizer.max_pressure
            ) / 1000,
            "mass_error": max(
                self.fuel.max_mass_error,
                self.oxidizer.max_mass_error
            ),
            "energy_error": max(
                self.fuel.max_energy_error,
                self.oxidizer.max_energy_error
            ),
            "volume_error": max(
                self.fuel.max_volume_error,
                self.oxidizer.max_volume_error
            ),
            "second_law": (
                self.fuel.second_law
                and self.oxidizer.second_law
            ),
            "completed": self.completed,
            "failed": self.failed
        }
