"""Deterministic multi-objective design search using the existing tank physics.

Candidate heat loads come from the steady thermal network at initial saturation;
HEOS tables accelerate the transient mission evaluation. Mass estimates are
illustrative, not qualified structural or refrigerator hardware designs.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import numpy as np
import pandas as pd
from baseline import q_MLI, f_other, T_env, T_H
from mission_engine import SpacecraftMission, PROPELLANT_SYSTEMS
from monte_model import MonteConfig, simulate_batch, saturation_table, ideal_split
from thermal_model import ThermalDesign, steady_wall, heat_paths

OBJECTIVES = ("launch_mass_kg", "energy_kWh", "usable_kg", "vented_kg")
GOALS = ("Minimum launch mass", "Minimum electricity", "Maximum usable propellant", "Minimum vented mass", "Balanced trade-off")


@dataclass(frozen=True)
class DesignConfig:
    system: str = "Hydrolox"
    days: float = 30
    volume_range: tuple = (2.,4.)
    layer_range: tuple = (10,60)
    power_range: tuple = (200.,1400.)
    split_offset: float = .04  # absolute fraction around ideal
    levels: int = 5
    fill: float = .8
    efficiency: float = .2
    hot: float = T_env
    wall_mm: float = 3.
    power_mass_coeff: float = 20.  # kg/kW rated, illustrative power+cooler allowance
    environment: str = "Constant"
    outage_day: float = 999.
    outage_fraction: float = .5
    target_retention: float = 90.
    target_usable: float = 600.
    max_launch_mass: float | None = None
    max_energy: float | None = None
    max_vented: float | None = None
    dt_hours: float = 6.


def validate(c):
    if c.system not in PROPELLANT_SYSTEMS or c.environment not in ("Constant","Sinusoidal","Step disturbance"):
        raise ValueError("Unknown system or environment.")
    if not (0<c.days and 0<c.dt_hours and 2<=c.levels<=9 and 0<c.fill<1 and 0<c.efficiency<=1
            and 0<c.volume_range[0]<=c.volume_range[1] and 1<=c.layer_range[0]<=c.layer_range[1]
            and 0<=c.power_range[0]<=c.power_range[1] and c.split_offset>=0
            and c.wall_mm>0 and c.power_mass_coeff>=0 and c.hot>130
            and c.outage_day>=0 and 0<=c.outage_fraction<=1 and 0<=c.target_retention<=100 and c.target_usable>=0
            and (c.max_launch_mass is None or c.max_launch_mass>=0)
            and (c.max_energy is None or c.max_energy>=0)
            and (c.max_vented is None or c.max_vented>=0)):
        raise ValueError("Invalid design bounds or mission constraints.")
    ideal=ideal_split(c.system)
    if ideal-c.split_offset<=0 or ideal+c.split_offset>=1:
        raise ValueError("Fuel volume split bounds must remain between zero and one.")
    for name in ("fuel","oxidizer"):
        s=saturation_table(PROPELLANT_SYSTEMS[c.system][name])
        limit=(s["rl"][-1]-s["rv"][0])/(s["rl"][0]-s["rv"][0])
        if c.fill>=limit:
            raise ValueError(f"Initial fill exceeds the supported two-phase range ({100*limit:.1f}%).")


def design_grid(c):
    validate(c)
    volume=np.linspace(*c.volume_range,c.levels)
    layers=np.unique(np.rint(np.linspace(*c.layer_range,c.levels)).astype(int))
    power=np.linspace(*c.power_range,c.levels)
    ideal=ideal_split(c.system)
    splits=np.linspace(ideal-c.split_offset,ideal+c.split_offset,c.levels)
    rows=list(product(np.unique(volume),layers,np.unique(power),np.unique(splits)))
    return pd.DataFrame(rows,columns=["total_volume","layers","power_W","fuel_volume_fraction"])


@lru_cache(maxsize=16000)
def tank_design(fluid,volume,layers,hot,wall_mm):
    """Constant insulation packing density; solve steady wall at initial T."""
    d=ThermalDesign(volume=volume,layers=int(layers),wall_thickness=wall_mm/1000,
                    mli_thickness=.025*layers/30)
    cold=saturation_table(fluid)["t"][0]
    wall=steady_wall(d,hot,cold)
    paths=heat_paths(d,hot,wall)
    return sum(paths.values()),d.wall_mass,d.mli_mass


def evaluate(c,designs):
    """Evaluate candidates with identical mission conditions and no energy rationing."""
    validate(c)
    x=designs.copy().reset_index(drop=True)
    info=PROPELLANT_SYSTEMS[c.system]
    x["fuel_volume_m3"]=x.total_volume*x.fuel_volume_fraction
    x["oxidizer_volume_m3"]=x.total_volume-x.fuel_volume_m3
    properties=[]
    for role in ("fuel","oxidizer"):
        vals=np.array([tank_design(info[role],float(v),int(n),c.hot,c.wall_mm)
                       for v,n in zip(x[role+"_volume_m3"],x.layers)])
        for i,label in enumerate(("heat_W","wall_kg","insulation_kg")):
            x[role+"_"+label]=vals[:,i]
        s=saturation_table(info[role])
        properties.append(x[role+"_volume_m3"]*(s["rl"][0]*c.fill+s["rv"][0]*(1-c.fill)))
    x["wall_mass_kg"]=x.fuel_wall_kg+x.oxidizer_wall_kg
    x["insulation_mass_kg"]=x.fuel_insulation_kg+x.oxidizer_insulation_kg
    x["power_hardware_kg"]=c.power_mass_coeff*x.power_W/1000
    x["dry_mass_kg"]=x.wall_mass_kg+x.insulation_mass_kg+x.power_hardware_kg
    x["initial_propellant_kg"]=properties[0]+properties[1]
    x["launch_mass_kg"]=x.dry_mass_kg+x.initial_propellant_kg
    x["heat_factor"]=1.
    for role in ("fuel","oxidizer"):
        area=4*np.pi*(3*x[role+"_volume_m3"]/(4*np.pi))**(2/3)
        x[role+"_heat_factor"]=x[role+"_heat_W"]/(q_MLI*area/(1-f_other))
    x["efficiency"]=c.efficiency;x["fill"]=c.fill;x["rejection_K"]=T_H
    x["outage"]=int(c.outage_day<c.days)
    cfg=MonteConfig(system=c.system,days=c.days,environment=c.environment,automatic=True,
        outage_day=c.outage_day,remaining_power=c.outage_fraction,dt_hours=c.dt_hours,
        retention_target=c.target_retention,mass_target_kg=c.target_usable)
    result=simulate_batch(cfg,x,history=False)
    out=result["results"]
    out["retention_ok"]=out.retention_pct>=c.target_retention-1e-7
    out["usable_ok"]=out.usable_kg>=c.target_usable-1e-7
    out["mass_ok"]=True if c.max_launch_mass is None else out.launch_mass_kg<=c.max_launch_mass+1e-7
    out["energy_ok"]=True if c.max_energy is None else out.energy_kWh<=c.max_energy+1e-7
    out["vent_ok"]=True if c.max_vented is None else out.vented_kg<=c.max_vented+1e-7
    out["usable_lost_kg"]=out.initial_usable_kg-out.usable_kg
    out["feasible"]=(out.depleted==0)&out.retention_ok&out.usable_ok&out.mass_ok&out.energy_ok&out.vent_ok
    return out,{k:result[k] for k in ("mass_error","energy_error","volume_error","state_energy_error")}


def pareto_mask(frame):
    """Non-dominated feasible rows: minimize mass, electricity and vented mass; maximize usable kg."""
    values=np.round(frame[list(OBJECTIVES)].to_numpy(),6)
    values[:,2]*=-1
    result=np.zeros(len(frame),bool)
    good=np.flatnonzero(frame.feasible.to_numpy())
    v=values[good]
    for j,i in enumerate(good):
        result[i]=not np.any(np.all(v<=v[j],axis=1)&np.any(v<v[j],axis=1))
    return result


def select_design(frame,goal):
    """Rank only non-dominated feasible rows; no feasible row means no recommendation."""
    f=frame[frame.pareto].copy()
    if f.empty: return None
    f[list(OBJECTIVES)]=f[list(OBJECTIVES)].round(6)
    if goal==GOALS[0]: return int(f.sort_values(["launch_mass_kg","energy_kWh","usable_kg"],ascending=[True,True,False]).index[0])
    if goal==GOALS[1]: return int(f.sort_values(["energy_kWh","launch_mass_kg"]).index[0])
    if goal==GOALS[2]: return int(f.sort_values(["usable_kg","launch_mass_kg"],ascending=[False,True]).index[0])
    if goal==GOALS[3]: return int(f.sort_values(["vented_kg","launch_mass_kg"]).index[0])
    if goal!=GOALS[4]: raise ValueError("Unknown objective.")
    v=np.round(f[list(OBJECTIVES)].to_numpy(),6);v[:,2]*=-1
    span=np.ptp(v,axis=0)
    normalized=np.divide(v-v.min(axis=0),span,out=np.zeros_like(v),where=span>0)
    return int(f.index[np.argmin(np.linalg.norm(normalized,axis=1))])


def search(c):
    grid=design_grid(c)
    reference=pd.DataFrame([[2.874,30,500.,ideal_split(c.system)]],columns=grid.columns)
    out,errors=evaluate(c,grid)
    out["pareto"]=pareto_mask(out)
    ref,_=evaluate(c,reference)
    return out,ref.iloc[0],errors


def verify_design(c,row):
    """Independent scalar HEOS check with the same prescribed steady heat loads."""
    m=SpacecraftMission(propellant_system=c.system,total_volume=row.total_volume,
        fuel_volume_fraction=row.fuel_volume_fraction,fill_fraction=c.fill,duration_days=c.days,
        power_budget=row.power_W,efficiency=c.efficiency,environment=c.environment,
        power_failure_day=c.outage_day if c.outage_day<c.days else None,
        power_remaining_fraction=c.outage_fraction)
    for tank,role in ((m.fuel,"fuel"),(m.oxidizer,"oxidizer")):
        tank.Q_baseline=tank.Q_in=float(row[role+"_heat_W"])
    m.history=[];m.record_history()
    # Ensure discontinuous heat steps align with ensemble time stepping.
    if c.environment=="Step disturbance":
        m.advance(c.days/2,.5,True,dt=c.dt_hours*3600)
    m.advance(c.days,.5,True,dt=c.dt_hours*3600)
    f,o=m.fuel,m.oxidizer
    return dict(retention_pct=m.usable_retention(),usable_kg=m.usable_propellant(),
        energy_kWh=m.total_energy(),vented_kg=m.total_vented(),completed=m.completed,
        peak_pressure_kPa=max(f.max_pressure,o.max_pressure)/1000,
        mass_error_kg=max(f.max_mass_error,o.max_mass_error),
        energy_error_J=max(f.max_energy_error,o.max_energy_error),
        volume_error_m3=max(f.max_volume_error,o.max_volume_error),
        second_law=f.second_law and o.second_law,history=pd.DataFrame(m.history))
