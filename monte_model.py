"""Vectorized Monte Carlo dual-tank storage model using tabulated HEOS saturation.

The conservation and relief equations match mission_engine.CryogenicTank.
Tabulated saturated properties are interpolated for fast ensemble execution.
All quantities SI unless a field carries a different unit.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import numpy as np
import pandas as pd
from CoolProp.CoolProp import PropsSI
from scipy.stats import spearmanr, norm
from baseline import P0,P_relief,T_H,q_MLI,f_other,eta_COP
from mission_engine import PROPELLANT_SYSTEMS

INPUTS=("heat_factor","fuel_heat_factor","oxidizer_heat_factor","power_W",
        "efficiency","total_volume","fill","fuel_volume_fraction","rejection_K","outage")
LABELS={"heat_factor":"Common insulation heat multiplier","fuel_heat_factor":"Fuel-specific heat multiplier",
        "oxidizer_heat_factor":"Oxidizer-specific heat multiplier","power_W":"Electrical power [W]",
        "efficiency":"Fraction of Carnot","total_volume":"Combined tank volume [m³]",
        "fill":"Initial liquid volume fraction","fuel_volume_fraction":"Fuel volume allocation",
        "rejection_K":"Heat rejection temperature [K]","outage":"Power outage (0/1)"}
OUTPUTS=("retention_pct","usable_kg","energy_kWh","vented_kg","success")
OUT_LABELS={"retention_pct":"Usable propellant retained [%]","usable_kg":"Final usable propellant [kg]",
            "energy_kWh":"Electricity consumed [kWh]","vented_kg":"Mass vented [kg]","success":"Mission success (0/1)"}


@dataclass(frozen=True)
class MonteConfig:
    system: str="Hydrolox"
    days: float=30.
    power_W: float=500.
    efficiency: float=.20
    total_volume: float=2.874
    fill: float=.8
    fuel_fraction: float|None=None
    rejection_K: float=T_H
    heat_factor: float=1.
    heat_unc: float=.25
    differential_unc: float=.10
    power_unc: float=.20
    efficiency_unc: float=.20
    volume_unc: float=.10
    fill_unc: float=.03  # absolute fraction
    split_unc: float=.02 # absolute fraction
    rejection_unc: float=10. # absolute K
    outage_probability: float=.10
    outage_day: float=10.
    remaining_power: float=.5
    environment: str="Constant"
    automatic: bool=True
    fuel_power_fraction: float=.90
    energy_budget_kwh: float|None=None
    retention_target: float=80.
    mass_target_kg: float=0.
    dt_hours: float=3.
    distribution: str="Uniform"
    seed: int=42


@lru_cache(maxsize=3)
def saturation_table(fluid):
    """Shared 1025-node saturation property table, initial to relief."""
    t0=PropsSI("T","P",P0,"Q",0,fluid)
    tr=PropsSI("T","P",P_relief,"Q",0,fluid)
    t=np.linspace(t0,tr,1025)
    p=PropsSI("P","T",t,"Q",0,fluid)
    rl=PropsSI("D","T",t,"Q",0,fluid); rv=PropsSI("D","T",t,"Q",1,fluid)
    ul=PropsSI("U","T",t,"Q",0,fluid); uv=PropsSI("U","T",t,"Q",1,fluid)
    hl=PropsSI("H","P",P_relief,"Q",0,fluid)
    hv=PropsSI("H","P",P_relief,"Q",1,fluid)
    # U(T,m,V) = a(T)m+b(T)V, obtained from phase equilibrium and rigid volume.
    g=(uv-ul)/(1/rv-1/rl)
    return dict(t=t,p=p,rl=rl,rv=rv,ul=ul,uv=uv,a=ul-g/rl,b=g,
                hl=float(hl),hv=float(hv))


def ideal_split(system):
    p=PROPELLANT_SYSTEMS[system]
    rf=saturation_table(p["fuel"])["rl"][0]
    ro=saturation_table(p["oxidizer"])["rl"][0]
    return ro/(ro+p["mixture_ratio"]*rf)


def design_bounds(c):
    split=ideal_split(c.system) if c.fuel_fraction is None else c.fuel_fraction
    centers=np.array([c.heat_factor,1.,1.,c.power_W,c.efficiency,
                      c.total_volume,c.fill,split,c.rejection_K])
    half=np.array([c.heat_factor*c.heat_unc,c.differential_unc,c.differential_unc,
                   c.power_W*c.power_unc,c.efficiency*c.efficiency_unc,c.total_volume*c.volume_unc,
                   c.fill_unc,c.split_unc,c.rejection_unc])
    lo=centers-half; hi=centers+half
    if np.any(half<0) or np.any(lo[:3]<=0) or lo[3]<0 or lo[4]<=0 or hi[4]>1 or lo[5]<=0:
        raise ValueError("Uncertainty bounds produce invalid heat, power, volume or efficiency.")
    props=PROPELLANT_SYSTEMS[c.system]
    tables=[saturation_table(props[k]) for k in ("fuel","oxidizer")]
    fill_limit=min((s["rl"][-1]-s["rv"][0])/(s["rl"][0]-s["rv"][0]) for s in tables)
    if lo[6]<=0 or hi[6]>=fill_limit or lo[7]<=0 or hi[7]>=1:
        raise ValueError(f"Invalid fill/split range: maximum supported fill is below {fill_limit:.3f}.")
    if lo[8]<=max(s["t"][-1] for s in tables): raise ValueError("Rejection temperature must exceed relief temperature.")
    if not (c.days>0 and c.dt_hours>0 and 0<=c.outage_probability<=1 and 0<=c.remaining_power<=1
            and 0<=c.fuel_power_fraction<=1 and 0<=c.retention_target<=100 and c.mass_target_kg>=0
            and c.outage_day>=0 and (c.energy_budget_kwh is None or c.energy_budget_kwh>=0)):
        raise ValueError("Invalid mission constraints.")
    if c.environment not in ("Constant","Sinusoidal","Step disturbance") or c.distribution not in ("Uniform","Triangular"):
        raise ValueError("Unknown environment or uncertainty distribution.")
    return centers,lo,hi


def sample_inputs(c,n):
    if n<1: raise ValueError("At least one sample required.")
    center,lo,hi=design_bounds(c); rng=np.random.default_rng(c.seed)
    values=np.empty((n,len(center)))
    for j,(a,m,b) in enumerate(zip(lo,center,hi)):
        values[:,j]=m if a==b else (rng.uniform(a,b,n) if c.distribution=="Uniform" else rng.triangular(a,m,b,n))
    frame=pd.DataFrame(values,columns=INPUTS[:-1])
    frame["outage"]=(rng.random(n)<c.outage_probability).astype(int) if c.outage_day<c.days else 0
    return frame


def nominal_inputs(c):
    center,_,_=design_bounds(c)
    return pd.DataFrame([list(center)+[0]],columns=INPUTS)


class BatchTank:
    """N independent tank states; solve pre-relief equilibrium by table bisection."""
    def __init__(self,fluid,volume,fill):
        self.s=saturation_table(fluid); s=self.s; self.V=volume
        self.ml0=s["rl"][0]*volume*fill
        self.m=self.ml0+s["rv"][0]*volume*(1-fill)
        self.m0=self.m.copy()
        self.U0=self.ml0*s["ul"][0]+(self.m-self.ml0)*s["uv"][0]
        self.U=self.U0.copy()
        self.ml=self.ml0.copy()
        self.T=np.full(len(volume),s["t"][0]); self.P=np.full(len(volume),P0,dtype=float)
        self.vent=np.zeros(len(volume)); self.Ein=self.vent.copy();self.Ecool=self.vent.copy();self.Event=self.vent.copy()
        self.energy=self.vent.copy();self.peakP=self.P.copy()
        self.error=0.; self.volume_error=0.;self.mass_error=0.; self.state_error=0.
        self.factor=(1-s["rv"][-1]/s["rl"][-1])/(s["hv"]-s["hl"])

    def limit(self):
        return self.s["a"][-1]*self.m+self.s["b"][-1]*self.V

    def remaining_time(self,net):
        energy=np.maximum(0,self.limit()-self.U)+np.maximum(0,self.m-self.s["rv"][-1]*self.V)/self.factor
        return np.divide(energy,net,out=np.full_like(net,np.inf),where=net>1e-12)

    def advance(self,step,q,cool,watts):
        s=self.s; active=step>0
        Utrial=self.U+(q-cool)*step
        dm=np.minimum(np.maximum(Utrial-self.limit(),0)*self.factor,
                      np.maximum(self.m-s["rv"][-1]*self.V,0))
        dm=np.where(active,dm,0.)
        relieved=active&(Utrial>=self.limit()-1e-7)
        self.m-=dm
        self.U=Utrial-dm*s["hv"]
        self.vent+=dm; self.Ein+=q*step; self.Ecool+=cool*step
        self.Eevent_update(dm)
        self.energy+=watts*step/3.6e6
        sealed=active&~relieved
        if np.any(sealed):
            index=np.flatnonzero(sealed); m=self.m[index]; V=self.V[index]; U=self.U[index]
            # Binary search in the shared temperature table, separately for each case.
            lo=np.zeros(len(index),dtype=int);hi=np.full(len(index),len(s["t"])-1,dtype=int)
            for _ in range(11):
                mid=(lo+hi)//2
                below=s["a"][mid]*m+s["b"][mid]*V<=U
                lo=np.where(below,mid,lo); hi=np.where(below,hi,mid)
            hi=np.maximum(hi,lo+1); hi=np.minimum(hi,len(s["t"])-1)
            u0=s["a"][lo]*m+s["b"][lo]*V; u1=s["a"][hi]*m+s["b"][hi]*V
            weight=np.clip(np.divide(U-u0,u1-u0,out=np.zeros_like(U),where=u1!=u0),0,1)
            self.T[index]=s["t"][lo]+weight*(s["t"][hi]-s["t"][lo])
            self.P[index]=np.interp(self.T[index],s["t"],s["p"])
        self.T[relieved]=s["t"][-1];self.P[relieved]=P_relief
        rl=np.interp(self.T,s["t"],s["rl"]);rv=np.interp(self.T,s["t"],s["rv"])
        self.ml=np.clip((self.m/rv-self.V)/(1/rv-1/rl),0,self.m)
        self.peakP=np.maximum(self.peakP,self.P)
        self.error=max(self.error,float(np.max(abs(self.U-self.U0-self.Ein+self.Ecool+self.Event))))
        self.mass_error=max(self.mass_error,float(np.max(abs(self.m+self.vent-self.m0))))
        self.volume_error=max(self.volume_error,float(np.max(abs(self.ml/rl+(self.m-self.ml)/rv-self.V))))
        ul=np.interp(self.T,s["t"],s["ul"]);uv=np.interp(self.T,s["t"],s["uv"])
        self.state_error=max(self.state_error,float(np.max(abs(self.U-(self.ml*ul+(self.m-self.ml)*uv)))))

    def Eevent_update(self,dm):
        self.Event+=dm*self.s["hv"]


def simulate_batch(c,frame,history=True):
    """Run a batch, stopping each case at its first liquid depletion event."""
    if len(frame)<1: raise ValueError("Empty batch.")
    n=len(frame); a={k:frame[k].to_numpy(float) for k in INPUTS}
    p=PROPELLANT_SYSTEMS[c.system]; ratio=p["mixture_ratio"]
    vf=a["total_volume"]*a["fuel_volume_fraction"];vo=a["total_volume"]-vf
    f=BatchTank(p["fuel"],vf,a["fill"]);o=BatchTank(p["oxidizer"],vo,a["fill"])
    initial=(1+ratio)*np.minimum(f.ml0,o.ml0/ratio)
    qf=q_MLI*4*np.pi*(3*vf/(4*np.pi))**(2/3)/(1-f_other)*a["heat_factor"]*a["fuel_heat_factor"]
    qo=q_MLI*4*np.pi*(3*vo/(4*np.pi))**(2/3)/(1-f_other)*a["heat_factor"]*a["oxidizer_heat_factor"]
    failed=np.zeros(n,bool); stopped=np.full(n,c.days)
    time=0.; end=c.days*86400
    histories=[]
    def usable(): return (1+ratio)*np.minimum(f.ml,o.ml/ratio)
    def record():
        ret=100*usable()/initial
        histories.append([time/86400,*np.percentile(ret,[5,25,50,75,95]),
                          np.mean(ret<c.retention_target)*100,np.mean(failed)*100])
    if history: record()
    next_record=86400.
    while time<end-1e-7 and not failed.all():
        dt=min(c.dt_hours*3600,end-time)
        outage=c.outage_day*86400
        if time<outage<time+dt: dt=outage-time
        day=time/86400
        mult=1+.4*np.sin(2*np.pi*day/2) if c.environment=="Sinusoidal" else (2. if c.environment=="Step disturbance" and day>=c.days/2 else 1.)
        if c.environment=="Step disturbance" and time<end/2<time+dt: dt=end/2-time
        hf,ho=qf*mult,qo*mult
        cf=a["efficiency"]*f.T/(a["rejection_K"]-f.T); co=a["efficiency"]*o.T/(a["rejection_K"]-o.T)
        avail=a["power_W"]*np.where((a["outage"]>0)&(time>=outage-1e-7),c.remaining_power,1.)
        if c.energy_budget_kwh is not None:
            avail=np.minimum(avail,np.maximum(c.energy_budget_kwh-f.energy-o.energy,0.)*3.6e6/dt)
        frac=(hf/cf)/(hf/cf+ho/co) if c.automatic else c.fuel_power_fraction
        fc=np.minimum(hf,avail*frac*cf);oc=np.minimum(ho,avail*(1-frac)*co)
        step=np.minimum(dt,np.minimum(f.remaining_time(hf-fc),o.remaining_time(ho-oc)))
        step=np.where(failed,0.,step)
        f.advance(step,hf,fc,fc/cf);o.advance(step,ho,oc,oc/co)
        new_fail=(~failed)&((step<dt-1e-7)|(f.ml<=1e-7)|(o.ml<=1e-7))
        stopped[new_fail]=(time+step[new_fail])/86400
        failed|=new_fail
        time+=dt
        if history and (time>=next_record-1e-7 or time>=end-1e-7 or failed.all()):
            record();next_record=(np.floor(time/86400)+1)*86400
    if history and time<end-1e-7:
        time=end;record() # failed cases remain at terminal values; usable mass is zero.
    u=usable(); ret=np.clip(100*u/initial,0,100)
    out=frame.copy()
    out["usable_kg"]=u;out["initial_usable_kg"]=initial;out["retention_pct"]=ret
    out["fuel_liquid_kg"]=f.ml;out["oxidizer_liquid_kg"]=o.ml
    out["vented_kg"]=f.vent+o.vent;out["energy_kWh"]=f.energy+o.energy
    out["peak_pressure_kPa"]=np.maximum(f.peakP,o.peakP)/1000
    out["relief_opened"]=(out.vented_kg>1e-7).astype(int)
    out["depleted"]=failed.astype(int);out["stop_day"]=stopped
    out["success"]=((~failed)&(ret>=c.retention_target-1e-9)&(u>=c.mass_target_kg)).astype(int)
    return dict(results=out,history=pd.DataFrame(histories,columns=["day","p05","p25","p50","p75","p95","below_target_pct","depletion_pct"]),
                energy_error=max(f.error,o.error),volume_error=max(f.volume_error,o.volume_error),
                mass_error=max(f.mass_error,o.mass_error),state_energy_error=max(f.state_error,o.state_error))


def run_monte(c,n):
    return simulate_batch(c,sample_inputs(c,n))


def sensitivity(frame,outcome):
    """Spearman rank correlation (association, not causal variance share)."""
    rows=[]
    for k in INPUTS:
        value=np.nan
        if frame[k].nunique()>1 and frame[outcome].nunique()>1:
            value=float(spearmanr(frame[k],frame[outcome]).statistic)
        rows.append(dict(parameter=k,label=LABELS[k],rho=value,abs_rho=abs(value)))
    return pd.DataFrame(rows).sort_values("abs_rho",ascending=False,na_position="last")


def tornado(c,outcome):
    """Paired low/high changes at the same deterministic center, no other variation."""
    base=nominal_inputs(c); center,lo,hi=design_bounds(c)
    frames=[base]; labels=[]
    for j,k in enumerate(INPUTS[:-1]):
        if lo[j]==hi[j]: continue
        x=base.copy();x[k]=lo[j]
        y=base.copy();y[k]=hi[j]
        frames.extend([x,y]);labels.append(k)
    if c.outage_probability>0 and c.outage_day<c.days:
        x=base.copy();y=base.copy();y["outage"]=1
        frames.extend([x,y]);labels.append("outage")
    r=simulate_batch(c,pd.concat(frames,ignore_index=True),history=False)["results"][outcome].to_numpy()
    rows=[dict(parameter=k,label=LABELS[k],low=r[2*i+1],high=r[2*i+2],base=r[0],
               spread=abs(r[2*i+2]-r[2*i+1])) for i,k in enumerate(labels)]
    return pd.DataFrame(rows,columns=["parameter","label","low","high","base","spread"]).sort_values("spread",ascending=False),r[0]


def wilson(successes,n,confidence=.95):
    z=norm.ppf((1+confidence)/2);p=successes/n; d=1+z*z/n
    center=(p+z*z/(2*n))/d; half=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return max(0.,center-half),min(1.,center+half)
