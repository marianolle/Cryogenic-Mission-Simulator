"""Educational high-vacuum thermal network coupled to the existing HEOS tank.

All quantities are SI. Material properties are illustrative constant averages,
not certified cryogenic design data. MLI radiation uses equal gray shields;
spacer conduction is a separate prescribed conduction-only conductivity.
"""
from dataclasses import dataclass, replace
import math
import numpy as np
from scipy.optimize import brentq
from mission_engine import CryogenicTank
from baseline import V_tank, fill, P0, P_relief, T_H, eta_COP

SIGMA = 5.670374419e-8  # Stefan-Boltzmann constant [W/(m² K⁴)]
# density [kg/m³], heat capacity [J/(kg K)], conductivity [W/(m K)]
MATERIALS = {
    "Aluminum (illustrative)": (2700., 450., 120.),
    "Stainless steel (illustrative)": (8000., 300., 10.),
    "Titanium (illustrative)": (4500., 350., 5.),
}
SUPPORT_K = {"G10 fiberglass": 0.3, "Stainless steel": 10., "Titanium": 5.}


@dataclass(frozen=True)
class ThermalDesign:
    volume: float = V_tank
    layers: int = 30
    emissivity: float = 0.05
    mli_thickness: float = 0.025
    spacer_k: float = 0.00012
    layer_areal_mass: float = 0.025  # kg/m² per shield + spacer
    wall_material: str = "Aluminum (illustrative)"
    wall_thickness: float = 0.003
    fluid_h: float = 25.0  # lumped internal heat transfer coefficient
    supports: int = 4
    support_k: float = 0.3
    support_area: float = 0.0001  # per support
    support_length: float = 0.15
    contact_r: float = 20.0  # combined end-contact thermal resistance per support [K/W]
    penetrations: int = 2
    penetration_k: float = 10.0
    penetration_area: float = 0.00002
    penetration_length: float = 0.25
    penetration_contact_r: float = 10.0

    def __post_init__(self):
        if min(self.volume, self.mli_thickness, self.wall_thickness, self.fluid_h,
               self.support_area, self.support_length, self.support_k,
               self.penetration_area, self.penetration_length, self.penetration_k) <= 0:
            raise ValueError("Geometry, conductivity and heat transfer coefficient must be positive.")
        if not 0 < self.emissivity <= 1 or min(self.layers, self.supports,
                self.penetrations, self.spacer_k, self.layer_areal_mass,
                self.contact_r, self.penetration_contact_r) < 0:
            raise ValueError("Invalid insulation or thermal bridge parameters.")

    @property
    def radius(self):
        return (3*self.volume/(4*math.pi))**(1/3)

    @property
    def area(self):
        return 4*math.pi*(self.radius+self.wall_thickness)**2

    @property
    def wall_mass(self):
        rho, _, _ = MATERIALS[self.wall_material]
        return 4*math.pi/3*((self.radius+self.wall_thickness)**3-self.radius**3)*rho

    @property
    def wall_capacity(self):
        return self.wall_mass * MATERIALS[self.wall_material][1]

    @property
    def mli_mass(self):
        return self.layers*self.area*self.layer_areal_mass

    @property
    def wall_resistance(self):
        # Spherical shell conduction + internal convection in series.
        k = MATERIALS[self.wall_material][2]
        return ((1/self.radius-1/(self.radius+self.wall_thickness))/(4*math.pi*k)
                + 1/(self.fluid_h*4*math.pi*self.radius**2))


def heat_paths(design, hot, wall):
    """Heat entering the outer wall from the surroundings, by mechanism [W]."""
    d = design
    delta = hot-wall
    radiation = SIGMA*d.area*(hot**4-wall**4)/((d.layers+1)*(2/d.emissivity-1))
    spacer = d.spacer_k*d.area*delta/d.mli_thickness
    supports = d.supports*delta/(d.support_length/(d.support_k*d.support_area)+d.contact_r)
    penetrations = d.penetrations*delta/(d.penetration_length/(d.penetration_k*d.penetration_area)
                                      +d.penetration_contact_r)
    return dict(radiation=radiation, spacer=spacer, supports=supports, penetrations=penetrations)


def steady_wall(design, hot, fluid):
    """Solve the wall energy balance with no wall energy accumulation."""
    if hot < fluid:
        raise ValueError("This storage model requires an environment warmer than the propellant.")
    return brentq(lambda wall: sum(heat_paths(design, hot, wall).values())
                  -(wall-fluid)/design.wall_resistance, fluid, hot)


def wall_step(design, hot, fluid, wall_old, dt):
    """Implicit wall step, fluid temperature frozen over the step.

    C*dTw/dt = Q_external - Q_wall_to_fluid. Backward Euler keeps the wall
    stable even when its time constant is much smaller than the time step.
    """
    if dt <= 0:
        raise ValueError("Time step must be positive.")
    C, R = design.wall_capacity, design.wall_resistance

    def residual(wall):
        return C*(wall-wall_old)/dt - sum(heat_paths(design, hot, wall).values())+(wall-fluid)/R

    lo, hi = min(hot, fluid, wall_old), max(hot, fluid, wall_old)
    wall_new = brentq(residual, lo, hi, xtol=1e-10) if hi > lo else lo
    paths = heat_paths(design, hot, wall_new)
    return wall_new, paths, (wall_new-fluid)/R


def environment(t, mean, amplitude, period_minutes):
    return mean + amplitude*math.sin(2*math.pi*t/(60*period_minutes))


def simulate_network(design, fluid="Oxygen", days=7., power=0., mean=294.4,
                     amplitude=20., period_minutes=90., dt=900.,
                     fill_fraction=fill, efficiency=eta_COP, rejection=T_H,
                     model="network", initial_wall="cold"):
    """Run a single tank with the physical thermal network or legacy heat load.

    The existing equilibrium tank solver performs the fluid energy balance and
    relief venting; the wall is advanced separately with consistent heat exchange.
    Refrigerator removes at most the incoming heat, so no subcooling is modeled.
    """
    if days <= 0 or dt <= 0 or period_minutes <= 0 or power < 0 or amplitude < 0:
        raise ValueError("Invalid duration, time step, power or thermal environment.")
    if not 0 < fill_fraction < 1 or not 0 < efficiency <= 1:
        raise ValueError("Invalid fill or cryocooler efficiency.")
    if model not in ("network", "baseline") or initial_wall not in ("cold", "steady"):
        raise ValueError("Unknown model or wall initialization.")
    tank = CryogenicTank(fluid, design.volume, fill_fraction,
                         rejection_temperature=rejection, efficiency=efficiency)
    if mean-amplitude <= tank.T_relief or rejection <= tank.T_relief:
        raise ValueError("Environment and rejection temperature must exceed relief saturation temperature.")

    wall = tank.T if initial_wall == "cold" else steady_wall(design, mean, tank.T)
    wall_initial = wall
    if model == "baseline":
        wall = wall_initial = float("nan")
    t, e_external = 0., 0.
    hist = []

    def record(paths, q_fluid, q_cool, w_elec, step):
        hist.append(dict(time_s=t, day=t/86400, fluid_K=tank.T, wall_K=wall,
                         environment_K=environment(t, mean, amplitude, period_minutes),
                         pressure_kPa=tank.P/1000, liquid_kg=tank.m_liquid,
                         vapor_kg=tank.m_vapor, vented_kg=tank.m_vented,
                         liquid_retained_pct=100*tank.m_liquid/tank.m_liquid_initial,
                         **paths, external_W=sum(paths.values()), fluid_W=q_fluid,
                         cooling_W=q_cool, electrical_W=w_elec,
                         energy_kWh=tank.E_elec/3.6e6, step_s=step,
                         external_energy_J=e_external))

    path_names = ("radiation", "spacer", "supports", "penetrations")
    paths = heat_paths(design, mean, wall) if model == "network" else dict.fromkeys(path_names, float("nan"))
    q = (wall-tank.T)/design.wall_resistance if model == "network" else tank.Q_baseline
    if model == "baseline":
        paths["baseline_load"] = q
    record(paths, q, *tank.cooling_rates(q, power), 0.)
    wall_residual_max = 0.
    while t < days*86400-1e-7 and not tank.depleted:
        step = min(dt, days*86400-t)

        def trial(s):
            if model == "baseline":
                return wall, paths, tank.Q_baseline
            hot = environment(t+s/2, mean, amplitude, period_minutes)
            return wall_step(design, hot, tank.T, wall, s)

        new_wall, paths_new, q = trial(step)
        if q < -1e-7:
            raise ValueError("Reverse wall-to-fluid heat flow; reduce the time step.")
        q = max(0., q)
        # Cut the last step to the liquid-depletion event, including the wall
        # heat balance over the shortened interval.
        if tank.time_to_depletion(q, power) < step:
            def event(s):
                return tank.time_to_depletion(max(0., trial(s)[2]), power)-s
            step = brentq(event, min(1e-6, step/100), step, xtol=1e-8)
            new_wall, paths_new, q = trial(step)
        if model == "network":
            q_ext = sum(paths_new.values())
            wall_error = abs(design.wall_capacity*(new_wall-wall)-(q_ext-q)*step)
            wall_residual_max = max(wall_residual_max, wall_error)
        else:
            q_ext = q
        e_external += q_ext*step
        tank.step(step, q, power)
        t += step
        wall = new_wall
        record(paths_new, q, tank.Q_cool, tank.W_elec, step)
        if model == "baseline":
            hist[-1]["external_W"] = q
    if model == "baseline":
        hist[0]["external_W"] = tank.Q_baseline
    data = {key: np.array([row[key] for row in hist]) for key in hist[0]}
    wall_energy = design.wall_capacity*(wall-wall_initial) if model == "network" else 0.
    # Entire control volume: fluid + tank wall. Vent carries enthalpy.
    balance = abs(tank.U-tank.U_initial+wall_energy-e_external+tank.E_cool+tank.E_vent)
    return dict(history=data, mass_error=tank.max_mass_error, volume_error=tank.max_volume_error,
                fluid_energy_error=tank.max_energy_error, combined_energy_error=balance,
                wall_step_error=wall_residual_max, depleted=tank.depleted,
                wall_mass=design.wall_mass, insulation_mass=design.mli_mass,
                initial_liquid=tank.m_liquid_initial, baseline_W=tank.Q_baseline,
                peak_power=float(np.max(data["electrical_W"])), stop_day=t/86400,
                second_law=tank.second_law)


def layer_sweep(design, fluid, hot, layers, efficiency=eta_COP, rejection=T_H):
    """Steady equilibrium design sweep, before time integration (screening only)."""
    tank = CryogenicTank(fluid, design.volume, fill,
                         rejection_temperature=rejection, efficiency=efficiency)
    rows = []
    for n in layers:
        d = replace(design, layers=int(n))
        wall = steady_wall(d, hot, tank.T)
        path = heat_paths(d, hot, wall)
        q = sum(path.values())
        rows.append(dict(layers=int(n), heat_W=q, power_W=tank.required_power(q),
                         insulation_kg=d.mli_mass, **path))
    return rows
