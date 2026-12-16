"""Finite-grid, receding-horizon power control for the dual-tank simulator."""
from dataclasses import dataclass
from itertools import product
import numpy as np
import pandas as pd
from baseline import P0, P_relief, T_H
from mission_engine import CryogenicTank, PROPELLANT_SYSTEMS
from monte_model import BatchTank, ideal_split

STRATEGIES = ("Fixed allocation", "Demand-proportional", "Predictive control")


@dataclass(frozen=True)
class MPCConfig:
    system: str = "Hydrolox"
    days: float = 30.
    power: float = 1200.
    volume: float = 2.874
    fill: float = .8
    efficiency: float = .2
    hot: float = T_H
    heat_factor: float = 1.
    environment: str = "Sinusoidal"
    outage_day: float = 10.
    outage_fraction: float = .75
    budget: float | None = None  # kWh
    fixed_fraction: float = .9
    control_hours: float = 24.
    horizon: int = 3
    dt_hours: float = 6.
    target_kpa: float = 200.
    pressure_weight: float = .04
    energy_weight: float = .002
    slew_weight: float = .0002
    forecast: str = "Known schedule"


def conditions(c, t, predict_from=None):
    """Heat multiplier and available power; t in seconds."""
    day = t / 86400
    heat_day = predict_from / 86400 if predict_from is not None and c.forecast == "Persistence" else day
    heat = (1 + .4*np.sin(2*np.pi*heat_day/2) if c.environment == "Sinusoidal"
            else 2. if c.environment == "Step disturbance" and heat_day >= c.days/2 else 1.)
    power = c.power * (c.outage_fraction if day >= c.outage_day else 1.)
    return c.heat_factor*heat, power


def intervals(c, start, end):
    """Integrate with respect to control, outage and heat-step boundaries."""
    while start < end - 1e-7:
        stop = min(end, start+c.dt_hours*3600)
        events = [c.outage_day*86400]
        if c.environment == "Step disturbance":
            events.append(c.days*43200)
        for event in events:
            if start < event < stop:
                stop = event
        yield start, stop-start
        start = stop


def tanks(c):
    info = PROPELLANT_SYSTEMS[c.system]
    vf = c.volume*ideal_split(c.system)
    kw = dict(rejection_temperature=c.hot, efficiency=c.efficiency)
    return (CryogenicTank(info["fuel"], vf, c.fill, **kw),
            CryogenicTank(info["oxidizer"], c.volume-vf, c.fill, **kw),
            info["mixture_ratio"])


def usable(f, o, ratio):
    return (1+ratio)*min(f.m_liquid, o.m_liquid/ratio)


def copy_state(tank, n):
    """Initialize prediction ensemble at the measured current plant state."""
    b = BatchTank(tank.fluid, np.full(n,tank.volume), np.full(n,tank.fill))
    for name, value in {"m":tank.mass,"m0":tank.mass,"U":tank.U,"U0":tank.U,
                        "T":tank.T,"P":tank.P,"ml":tank.m_liquid,"peakP":tank.P}.items():
        setattr(b,name,np.full(n,value,dtype=float))
    return b


def demand_fraction(f, o, hf, ho):
    df, do = hf/f.cop(), ho/o.cop()
    return df/(df+do) if df+do>0 else .5


def optimize(c, f, o, ratio, initial, t, previous):
    """Enumerate control sequences, simulate each, minimize forecast cost.

    Only the first move is applied; predictions are rebuilt next control period.
    Grid includes the current demand split and previous action.
    """
    period = c.control_hours*3600
    end = min(c.days*86400, t+c.horizon*period)
    length = max(1, int(np.ceil((end-t)/period-1e-10)))
    heat, _ = conditions(c,t)
    auto = demand_fraction(f,o,f.Q_baseline*heat,o.Q_baseline*heat)
    grid = np.unique(np.round([0,.25,.5,.75,.9,1,auto,previous],6))
    sequences = np.array(list(product(grid,repeat=length)))
    n = len(sequences)
    bf, bo = copy_state(f,n),copy_state(o,n)
    failed = np.zeros(n,bool)
    pressure_cost = np.zeros(n)
    used = (f.E_elec+o.E_elec)/3.6e6
    for k in range(length):
        a = t+k*period
        for ts,dt in intervals(c,a,min(end,a+period)):
            heat,power = conditions(c,ts,t)
            hf,ho = f.Q_baseline*heat,o.Q_baseline*heat
            cf = c.efficiency*bf.T/(c.hot-bf.T)
            co = c.efficiency*bo.T/(c.hot-bo.T)
            avail = np.full(n,power)
            if c.budget is not None:
                avail = np.minimum(avail,np.maximum(c.budget-used-bf.energy-bo.energy,0)*3.6e6/dt)
            fc = np.minimum(hf,avail*sequences[:,k]*cf)
            oc = np.minimum(ho,avail*(1-sequences[:,k])*co)
            step = np.minimum(dt,np.minimum(bf.remaining_time(hf-fc),bo.remaining_time(ho-oc)))
            step = np.where(failed,0.,step)
            bf.advance(step,hf,fc,fc/cf)
            bo.advance(step,ho,oc,oc/co)
            failed |= (step<dt-1e-7)|(bf.ml<=1e-7)|(bo.ml<=1e-7)
            p = np.maximum(bf.P,bo.P)/1000
            pressure_cost += (dt/(end-t)) * (np.maximum(p-c.target_kpa,0)/(P_relief/1000-c.target_kpa))**2
    retention = (1+ratio)*np.minimum(bf.ml,bo.ml/ratio)/initial
    energy = bf.energy+bo.energy
    energy_scale = max(c.power*(end-t)/3.6e6,1e-9)
    slew = np.mean(np.diff(np.column_stack((np.full(n,previous),sequences)),axis=1)**2,axis=1)
    cost = 1-retention+c.pressure_weight*pressure_cost+c.energy_weight*energy/energy_scale+c.slew_weight*slew+10*failed
    i = int(np.argmin(cost))
    return float(sequences[i,0]),dict(day=t/86400,forecast_end_day=end/86400,
        candidates=n,objective=float(cost[i]),predicted_retention_pct=100*retention[i],
        predicted_energy_kWh=energy[i],predicted_peak_pressure_kPa=max(bf.peakP[i],bo.peakP[i])/1000,
        selected_fraction=sequences[i,0],plan=" → ".join(f"{100*x:.1f}%" for x in sequences[i]),
        worst_objective=float(np.max(cost)))


def run_strategy(c, strategy):
    if not (c.days>0 and c.power>=0 and c.volume>0 and 0<c.fill<1 and 0<c.efficiency<=1
            and c.hot>130 and c.control_hours>0 and c.dt_hours>0 and 1<=c.horizon<=4
            and P0/1000<=c.target_kpa<P_relief/1000 and 0<=c.fixed_fraction<=1
            and 0<=c.outage_fraction<=1 and c.outage_day>=0 and c.heat_factor>0
            and min(c.pressure_weight,c.energy_weight,c.slew_weight)>=0
            and (c.budget is None or c.budget>=0)):
        raise ValueError("Invalid controller parameters.")
    if strategy not in STRATEGIES:
        raise ValueError("Unknown strategy.")
    f,o,ratio = tanks(c)
    if c.hot<=max(f.T_relief,o.T_relief):
        raise ValueError("Heat rejection temperature must exceed relief temperature.")
    initial = usable(f,o,ratio)
    t=0.; end=c.days*86400; previous=c.fixed_fraction
    rows=[]; decisions=[]
    def record(frac,available):
        rows.append(dict(strategy=strategy,day=t/86400,retention_pct=100*usable(f,o,ratio)/initial,
            usable_kg=usable(f,o,ratio),fuel_liquid_kg=f.m_liquid,oxidizer_liquid_kg=o.m_liquid,
            fuel_vapor_kg=f.m_vapor,oxidizer_vapor_kg=o.m_vapor,
            fuel_temperature_K=f.T,oxidizer_temperature_K=o.T,
            fuel_pressure_kPa=f.P/1000,oxidizer_pressure_kPa=o.P/1000,
            fuel_heat_W=f.Q_in,oxidizer_heat_W=o.Q_in,fuel_cooling_W=f.Q_cool,oxidizer_cooling_W=o.Q_cool,
            fuel_electrical_W=f.W_elec,oxidizer_electrical_W=o.W_elec,total_electrical_W=f.W_elec+o.W_elec,
            available_W=available,fuel_allocation_pct=100*frac,
            energy_kWh=(f.E_elec+o.E_elec)/3.6e6,vented_kg=f.m_vented+o.m_vented))
    record(previous,conditions(c,0)[1])
    while t<end-1e-7 and not(f.depleted or o.depleted):
        stop=min(end,t+c.control_hours*3600)
        if strategy==STRATEGIES[2]:
            previous,decision=optimize(c,f,o,ratio,initial,t,previous)
            decisions.append(decision)
        for ts,dt in intervals(c,t,stop):
            heat,avail=conditions(c,ts)
            hf,ho=f.Q_baseline*heat,o.Q_baseline*heat
            if c.budget is not None:
                avail=min(avail,max(c.budget-(f.E_elec+o.E_elec)/3.6e6,0)*3.6e6/dt)
            frac=demand_fraction(f,o,hf,ho) if strategy==STRATEGIES[1] else previous
            fp,op=avail*frac,avail*(1-frac)
            step=min(dt,f.time_to_depletion(hf,fp),o.time_to_depletion(ho,op))
            f.step(step,hf,fp);o.step(step,ho,op)
            t=ts+step
            record(frac,avail)
            if step<dt-1e-7 or f.depleted or o.depleted: break
        if step<dt-1e-7: break
    frame=pd.DataFrame(rows)
    summary=dict(strategy=strategy,retention_pct=frame.retention_pct.iloc[-1],
        usable_kg=frame.usable_kg.iloc[-1],energy_kWh=frame.energy_kWh.iloc[-1],
        vented_kg=frame.vented_kg.iloc[-1],peak_pressure_kPa=max(f.max_pressure,o.max_pressure)/1000,
        peak_power_W=frame.total_electrical_W.max(),completed=t>=end-1e-7 and not(f.depleted or o.depleted),
        stop_day=t/86400,mass_error_kg=max(f.max_mass_error,o.max_mass_error),
        energy_error_J=max(f.max_energy_error,o.max_energy_error),
        volume_error_m3=max(f.max_volume_error,o.max_volume_error),second_law=f.second_law and o.second_law)
    return frame,summary,pd.DataFrame(decisions)


def compare(c):
    results=[run_strategy(c,s) for s in STRATEGIES]
    return pd.concat([x[0] for x in results],ignore_index=True),pd.DataFrame([x[1] for x in results]),results[-1][2]
