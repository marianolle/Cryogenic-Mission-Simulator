"""Steady real-fluid cryocooler cycles and storage with limited electrical power.

SI units. All refrigerant states are calculated with CoolProp HEOS. Cycles
are conceptual steady-state models, not calibrated hardware performance maps.
"""
from dataclasses import dataclass, replace
import numpy as np
from CoolProp.CoolProp import PropsSI, PhaseSI
from mission_engine import CryogenicTank
from baseline import V_tank, fill


@dataclass(frozen=True)
class CycleDesign:
    cycle: str = "Reverse Brayton"
    refrigerant: str = "Helium"
    low_bar: float = 2.
    pressure_ratio: float = 4.
    compressor_eff: float = .75
    expander_eff: float = .80
    recuperator_eff: float = .98
    motor_eff: float = .90
    recovery: float = .80
    cold_approach: float = 1.
    warm_approach: float = 5.
    precool_K: float = 80.
    precool_eff: float = .25


def default_jt(propellant):
    """Use a refrigerant and precooling temperature appropriate to the load."""
    if propellant == "Hydrogen":
        return CycleDesign("Joule–Thomson", "Hydrogen", .3, 40.,
                           recuperator_eff=.98, precool_K=80.)
    return CycleDesign("Joule–Thomson", "Nitrogen", 1., 20.,
                       recuperator_eff=.95, precool_K=150.)


def _point(fluid, p, key, val, name):
    f = "HEOS::"+fluid
    def prop(k):
        return PropsSI(k,"P",p,key,val,f)
    return dict(name=name,P=p,T=val if key=="T" else prop("T"),
                h=val if key=="H" else prop("H"),s=prop("S"),quality=prop("Q"))


def _recuperate(fluid, hot, cold, eff):
    """Counterflow heat transfer, with real-fluid internal pinch check.

    Maximum possible transfer from endpoint enthalpy limits, then reduce
    it if a temperature crossing occurs anywhere in the discretized exchanger.
    """
    f = "HEOS::"+fluid
    if hot["T"]<=cold["T"]:
        raise ValueError("No temperature difference available for recuperation.")
    # Endpoint limits, with small temperature offset to avoid saturation ambiguity.
    eps=0.01
    h_min=PropsSI("H","P",hot["P"],"T",cold["T"]+eps,f)
    h_max=PropsSI("H","P",cold["P"],"T",hot["T"]-eps,f)
    qmax=min(hot["h"]-h_min,h_max-cold["h"])
    if qmax<=0:
        raise ValueError("No positive recuperator duty.")
    fractions=np.linspace(0,1,81)
    def pinch(q):
        # At cold end: HP outlet, LP inlet. At hot end: HP inlet, LP outlet.
        th=PropsSI("T","P",hot["P"],"H",hot["h"]-q+q*fractions,f)
        tl=PropsSI("T","P",cold["P"],"H",cold["h"]+q*fractions,f)
        return float(np.min(th-tl))
    if pinch(qmax)<.01:
        low,high=0.,qmax
        for _ in range(24):
            mid=(low+high)/2
            if pinch(mid)>=.01: low=mid
            else: high=mid
        qmax=low
    q=eff*qmax
    return q,pinch(q)


def solve_cycle(design, cold_K, hot_K):
    """Calculate closed refrigerant cycle per kg; no cooling if infeasible.

    The JT option uses optional external precooling (power explicitly counted)
    and ambient return warming; the Brayton option includes turbine work recovery.
    """
    d=design
    if not (0<cold_K<hot_K and d.low_bar>0 and d.pressure_ratio>1 and
            all(0<x<=1 for x in (d.compressor_eff,d.expander_eff,d.motor_eff,
                                 d.precool_eff)) and 0<=d.recovery<=1 and
            0<=d.recuperator_eff<1 and d.cold_approach>0 and d.warm_approach>0):
        raise ValueError("Invalid cycle input.")
    if d.cycle not in ("Reverse Brayton","Joule–Thomson"):
        raise ValueError("Unknown cycle.")
    f=d.refrigerant
    lp=d.low_bar*1e5; hp=lp*d.pressure_ratio
    t_c=cold_K-d.cold_approach; t_h=hot_K+d.warm_approach
    if t_c<=PropsSI("Ttriple","HEOS::"+f):
        raise ValueError("Cold refrigerant temperature is below its triple point.")
    # Cold exchanger outlet: refrigerant must be gaseous for the return train.
    cold=_point(f,lp,"T",t_c,"Cold exchanger outlet")
    phase=PhaseSI("P",lp,"T",t_c,"HEOS::"+f)
    if phase not in ("gas","supercritical_gas","supercritical"):
        raise ValueError("Cold exchanger outlet must be single-phase gas; reduce low-side pressure.")
    after=_point(f,hp,"T",t_h,"Aftercooler outlet")
    jt=d.cycle=="Joule–Thomson"
    if jt and d.precool_K<t_h:
        if d.precool_K <= t_c+.05 or d.precool_K<=PropsSI("Ttriple","HEOS::"+f)+3:
            raise ValueError("Precool temperature must exceed the cold return state and triple point.")
        pre=_point(f,hp,"T",d.precool_K,"Precooler outlet")
        qpre=after["h"]-pre["h"]
        temp_pre=d.precool_K-3.
        if not 0<temp_pre<hot_K:
            raise ValueError("Precooler reservoir temperature must be below heat sink.")
        wpre=qpre/(d.precool_eff*temp_pre/(hot_K-temp_pre))
    else:
        pre=after; qpre=wpre=0.
    qrec,pinch=_recuperate(f,pre,cold,d.recuperator_eff)
    hpout=_point(f,hp,"H",pre["h"]-qrec,"Expansion inlet")
    lpout=_point(f,lp,"H",cold["h"]+qrec,"Recuperator return")
    if jt:
        # Warm compressor inlet; LP return absorbs ambient heat if colder.
        # Warm-up exchange is not useful cryogenic cooling.
        inlet=_point(f,lp,"T",max(hot_K,lpout["T"]),"Compressor inlet")
        expand=_point(f,lp,"H",hpout["h"],"JT valve outlet")
        wt=0.
    else:
        inlet=dict(lpout,name="Compressor inlet")
        if PhaseSI("P",hp,"H",hpout["h"],"HEOS::"+f) not in ("gas","supercritical_gas","supercritical"):
            raise ValueError("Non-gaseous turbine inlet not supported.")
        hs=PropsSI("H","P",lp,"S",hpout["s"],"HEOS::"+f)
        wt=d.expander_eff*(hpout["h"]-hs)
        expand=_point(f,lp,"H",hpout["h"]-wt,"Turbine outlet")
    h2s=PropsSI("H","P",hp,"S",inlet["s"],"HEOS::"+f)
    wc=(h2s-inlet["h"])/d.compressor_eff
    comp=_point(f,hp,"H",inlet["h"]+wc,"Compressor outlet")
    qafter=comp["h"]-after["h"]
    qc=cold["h"]-expand["h"]
    qwarm=inlet["h"]-lpout["h"] if jt else 0.
    wnet=wc/d.motor_eff-d.recovery*wt+wpre
    # Mechanical + electrical inefficiencies reject heat to the warm sink.
    waste=wc*(1/d.motor_eff-1)+(1-d.recovery)*wt
    qreject=qafter+qpre+wpre+waste-qwarm
    energy_error=abs(qreject-wnet-qc)
    carnot=cold_K/(hot_K-cold_K)
    cop=qc/wnet if wnet>0 else float("nan")
    entropy= qreject/hot_K-qc/cold_K
    recup_entropy=hpout["s"]+lpout["s"]-pre["s"]-cold["s"]
    reason=""
    if qafter<0 or wc<=0 or wnet<=0: reason="Invalid compression/aftercooler heat balance."
    elif qc<=0 or expand["T"]>=t_c: reason="Expansion does not deliver usable cooling at this temperature."
    elif not jt and (wt<=0 or PhaseSI("P",lp,"H",expand["h"],"HEOS::"+f) not in ("gas","supercritical_gas","supercritical")): reason="Wet or non-work-producing turbine expansion."
    elif cop>carnot*(1+1e-6) or entropy < -1e-6 or recup_entropy < -1e-5:
        reason="Cycle fails thermodynamic feasibility check."
    states=[inlet,comp,after]
    if pre is not after: states.append(pre)
    states.extend([hpout,expand,cold])
    if jt: states.append(lpout)
    # JT coefficient at valve inlet, single-phase only.
    try:
        mu=PropsSI("d(T)/d(P)|H","P",hp,"H",hpout["h"],"HEOS::"+f)*1e5
        if 0<=hpout["quality"]<=1: mu=float("nan")
    except ValueError:
        mu=float("nan")
    return dict(feasible=not reason,reason=reason,states=states,cop=cop,carnot=carnot,
                q_cold=qc,w_net=wnet,w_compressor=wc,w_turbine=wt,w_precool=wpre,
                q_precool=qpre,q_aftercool=qafter,q_warm=qwarm,q_reject=qreject,
                q_recup=qrec,pinch=pinch,mu_JT_K_bar=mu,
                energy_error=energy_error,entropy_generation=entropy,
                recup_entropy=recup_entropy)


def safe_cycle(design,cold_K,hot_K):
    try:
        return solve_cycle(design,cold_K,hot_K)
    except (ValueError,RuntimeError,OverflowError) as exc:
        return dict(feasible=False,reason=str(exc),states=[],cop=float("nan"))


def pressure_sweep(design,cold_K,hot_K,ratios):
    rows=[]
    for ratio in ratios:
        r=safe_cycle(replace(design,pressure_ratio=float(ratio)),cold_K,hot_K)
        rows.append(dict(ratio=ratio,cop=r["cop"] if r["feasible"] else np.nan,
                         feasible=r["feasible"], reason=r["reason"]))
    return rows


class CycleTank(CryogenicTank):
    """Existing conservation solver with an interpolated cycle COP map."""
    def __init__(self, *args, cycle_map=None, **kwargs):
        super().__init__(*args,**kwargs)
        self.cycle_map=cycle_map
    def cop(self):
        if self.cycle_map is None:
            return super().cop()
        temps,cops=self.cycle_map
        return float(np.interp(self.T,temps,cops))
    def cooling_rates(self,Q_in,power_available):
        cop=self.cop()
        if cop<=0: return 0.,0.
        q=max(0.,min(Q_in,power_available*cop))
        return q,q/cop


def simulate_storage(fluid,design,heat_W,power_W,days,hot_K=311.,eta=.20,dt=1800.):
    """Compare real-fluid cycle or fractional-Carnot COP over storage.

    Interpolate 25 temperature nodes spanning initial saturation and relief.
    Intervals adjacent to infeasible nodes are conservatively disabled.
    """
    if heat_W<0 or power_W<0 or days<=0 or dt<=0 or not 0<eta<=1:
        raise ValueError("Invalid storage settings.")
    tank=CycleTank(fluid,V_tank,fill,rejection_temperature=hot_K,efficiency=eta)
    if hot_K<=tank.T_relief: raise ValueError("Heat sink must exceed relief temperature.")
    temps=np.linspace(tank.T,tank.T_relief,25)
    if design is not None:
        curves=[safe_cycle(design,t,hot_K) for t in temps]
        cops=np.array([r["cop"] if r["feasible"] else 0. for r in curves])
        # Do not interpolate an optimistic COP across infeasible boundaries.
        valid=cops>0
        for j in range(len(cops)):
            if not valid[j] or (j>0 and not valid[j-1]) or (j<len(cops)-1 and not valid[j+1]):
                cops[j]=0.
        cops=np.minimum(cops,temps/(hot_K-temps))
        tank.cycle_map=(temps,cops)
    else:
        cops=eta*temps/(hot_K-temps)
    t=0.; rows=[]; min_entropy=0.
    def record(q,w,cop):
        rows.append(dict(day=t/86400,temperature_K=tank.T,pressure_kPa=tank.P/1000,
                         liquid_kg=tank.m_liquid,retained_pct=100*tank.m_liquid/tank.m_liquid_initial,
                         vented_kg=tank.m_vented,cooling_W=q,power_W=w,cop=cop,
                         energy_kWh=tank.E_elec/3.6e6))
    record(*tank.cooling_rates(heat_W,power_W),tank.cop())
    while t<days*86400-1e-7 and not tank.depleted:
        step=min(dt,days*86400-t,tank.time_to_depletion(heat_W,power_W))
        if step<=1e-8: break
        temp=tank.T
        cop=tank.cop()
        tank.step(step,heat_W,power_W)
        t+=step
        min_entropy=min(min_entropy,(tank.Q_cool+tank.W_elec)/hot_K-tank.Q_cool/temp)
        record(tank.Q_cool,tank.W_elec,cop)
    return dict(history={k:np.array([r[k] for r in rows]) for k in rows[0]},
                stop_day=t/86400,depleted=tank.depleted,energy_error=tank.max_energy_error,
                mass_error=tank.max_mass_error,volume_error=tank.max_volume_error,
                min_entropy=min_entropy,map_T=temps,map_cop=cops,
                initial_power=heat_W/cops[0] if cops[0]>0 else np.inf)
