"""Physics-based spacecraft health monitoring, synthetic telemetry and prognosis.

A separate nominal HEOS tank is the digital twin. Fault truth is used only
for generating measurements and evaluating detection, never for diagnosis.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from CoolProp.CoolProp import PropsSI
from mission_engine import CryogenicTank
from baseline import V_tank, fill, P0, P_relief, T_H, eta_COP

FAULTS=("No fault","Temperature sensor drift","Pressure sensor drift",
        "Insulation degradation","Cryocooler degradation","Power interruption",
        "Temperature sensor dropout")
CHANNELS=("temperature","pressure","liquid","heat","cooling","power")
# Units: K, kPa, kg, W, W, W. Liquid noise is set from initial liquid mass.


@dataclass(frozen=True)
class HealthConfig:
    fluid: str = "Oxygen"
    power_W: float = 500.
    duration_days: float = 30.
    heat_W: float = 12.1122071963908
    heat_variation: float = .15
    noise_scale: float = 1.
    seed: int = 42
    sample_minutes: float = 30.
    fault: str = "Insulation degradation"
    fault_day: float = 3.
    ramp_days: float = 2.
    severity: float = .6
    threshold: float = 3.
    persistence: int = 3


def scheduled_heat(c,day):
    return c.heat_W*(1+c.heat_variation*np.sin(2*np.pi*day))


def _median(rows,key,default=np.nan):
    v=np.array([r[key] for r in rows],float)
    return float(np.median(v[np.isfinite(v)])) if np.any(np.isfinite(v)) else default


class HealthMonitor:
    """Causal rule-based residual interpretation and persistent alarms."""
    def __init__(self,config,initial_mass,sigma):
        self.c=config
        self.sigma=sigma
        self.initial_mass=initial_mass
        self.rows=[]
        self.candidate="Normal"
        self.count=0
        self.alarm="Normal"
        self.events=[]

    def observe(self,measurement,prediction,day):
        s=self.sigma
        z={k:(measurement[k]-prediction[k])/s[k] for k in CHANNELS}
        # Independent thermodynamic consistency check: T measured versus
        # saturation temperature inferred from the pressure sensor.
        try:
            satT=PropsSI("T","P",max(1.,measurement["pressure"]*1000),"Q",0,self.c.fluid)
            tplus=PropsSI("T","P",(measurement["pressure"]+s["pressure"])*1000,"Q",0,self.c.fluid)
            consistency=(measurement["temperature"]-satT)/np.hypot(s["temperature"],tplus-satT)
        except ValueError:
            satT=consistency=np.nan
        heat_ratio=measurement["heat"]/prediction["heat"]
        # COP degradation is inferred from measured cooling and electrical work,
        # with saturation temperature from the pressure channel.
        reference_cop=eta_COP*satT/(T_H-satT) if 0<satT<T_H else np.nan
        cop_ratio=(measurement["cooling"]/measurement["power"]/reference_cop
                   if measurement["power"]>max(2.,5*s["power"]) else np.nan)
        # Work/cooling are interval values; at the sample endpoint T changes
        # slightly. Use a short trailing median to suppress noise.
        row=dict(day=day,**{"z_"+k:v for k,v in z.items()},
                 consistency=consistency,heat_ratio=heat_ratio,cop_ratio=cop_ratio)
        self.rows.append(row)
        recent=self.rows[-5:]
        zm={k:_median(recent,"z_"+k) for k in CHANNELS}
        con=_median(recent,"consistency")
        hr=_median(recent,"heat_ratio")
        cr=_median(recent,"cop_ratio")
        limit=self.c.threshold
        if not np.isfinite(measurement["temperature"]):
            candidate="Temperature sensor dropout"
        elif zm["power"] < -limit and zm["cooling"] < -limit and measurement["power"]<max(3.,5*s["power"]):
            candidate="Power interruption"
        elif zm["heat"]>limit and hr>1.03:
            candidate="Insulation degradation"
        elif np.isfinite(cr) and cr<.94 and (zm["cooling"]<-limit or zm["power"]>limit):
            candidate="Cryocooler degradation"
        elif abs(con)>limit:
            if abs(zm["temperature"])>limit and abs(zm["pressure"])<=limit:
                candidate="Temperature sensor drift"
            elif abs(zm["pressure"])>limit and abs(zm["temperature"])<=limit:
                candidate="Pressure sensor drift"
            else:
                candidate="Sensor disagreement"
        elif max(abs(zm[k]) for k in ("temperature","pressure","liquid"))>limit:
            candidate="State deviation"
        else:
            candidate="Normal"
        if candidate==self.candidate:
            self.count+=1
        else:
            self.candidate=candidate
            self.count=1
        if self.count>=self.c.persistence and candidate!=self.alarm:
            self.alarm=candidate
            self.events.append(dict(day=day,alert=candidate))
        row.update(alert=self.alarm,candidate=candidate,heat_ratio_filtered=hr,
                   cop_ratio_filtered=cr)
        return row


class HealthSimulation:
    """Incrementally advance a faulted plant and independent nominal twin."""
    def __init__(self,config=HealthConfig()):
        c=config
        if not (c.duration_days>0 and c.sample_minutes>0 and c.heat_W>0 and c.power_W>=0
                and 0<=c.heat_variation<1 and c.noise_scale>0 and c.severity>=0
                and c.ramp_days>=0 and c.fault in FAULTS and c.persistence>=1 and c.threshold>0):
            raise ValueError("Invalid health simulation configuration.")
        self.c=c
        self.plant=CryogenicTank(c.fluid,V_tank,fill)
        self.twin=CryogenicTank(c.fluid,V_tank,fill)
        self.rng=np.random.default_rng(c.seed)
        self.sigma=dict(zip(CHANNELS,np.array([.05,.4,.001*self.plant.m_liquid,.2,.15,1.])*c.noise_scale))
        self.monitor=HealthMonitor(c,self.plant.m_liquid,self.sigma)
        self.time_s=0.
        self.rows=[]
        self.fault=c.fault
        self.fault_day=c.fault_day
        self.fault_log=[(c.fault_day,c.fault)] if c.fault!="No fault" else []
        self.done=False
        h=scheduled_heat(c,0.)
        self._record(h,*self.plant.cooling_rates(h,c.power_W),h,*self.twin.cooling_rates(h,c.power_W),0.)

    @property
    def day(self): return self.time_s/86400

    def inject(self,fault):
        if fault not in FAULTS: raise ValueError("Unknown fault.")
        self.fault=fault
        self.fault_day=self.day
        self.fault_log=[(day,kind) for day,kind in self.fault_log if day<=self.day]
        self.fault_log.append((self.day,fault))

    def intensity(self,day):
        if self.fault=="No fault" or day<self.fault_day: return 0.
        return min(1.,(day-self.fault_day)/self.c.ramp_days) if self.c.ramp_days>0 else 1.

    def _record(self,h,q,w,hn,qn,wn,intensity):
        c=self.c
        actual=dict(zip(CHANNELS,[self.plant.T,self.plant.P/1000,
                    self.plant.m_liquid,h,q,w]))
        pred=dict(zip(CHANNELS,[self.twin.T,self.twin.P/1000,
                    self.twin.m_liquid,hn,qn,wn]))
        meas={k:actual[k]+self.rng.normal(0,self.sigma[k]) for k in CHANNELS}
        for k in ("heat","cooling","power","liquid"): meas[k]=max(0.,meas[k])
        active=self.fault!="No fault" and self.day>=self.fault_day
        if active and self.fault=="Temperature sensor drift":
            meas["temperature"]+=2*c.severity*intensity
        if active and self.fault=="Pressure sensor drift":
            meas["pressure"]+=15*c.severity*intensity
        if active and self.fault=="Temperature sensor dropout":
            meas["temperature"]=np.nan
        obs=self.monitor.observe(meas,pred,self.day)
        self.rows.append(dict(**obs,truth_fault=self.fault if active else "No fault",
                              **{"actual_"+k:v for k,v in actual.items()},
                              **{"measured_"+k:v for k,v in meas.items()},
                              **{"nominal_"+k:v for k,v in pred.items()},
                              retention=100*self.plant.m_liquid/self.plant.m_liquid_initial,
                              vented_kg=self.plant.m_vented,energy_kWh=self.plant.E_elec/3.6e6))

    def advance(self,hours):
        """Advance the physics and sensor samples, splitting at the fault event."""
        c=self.c
        target=min(c.duration_days*86400,self.time_s+hours*3600)
        if hours<=0: return
        while self.time_s<target-1e-6 and not self.done:
            step=min(c.sample_minutes*60,target-self.time_s)
            event=self.fault_day*86400
            if self.time_s<event<self.time_s+step: step=event-self.time_s
            sample_day=(self.time_s+step/2)/86400
            x=self.intensity(sample_day)
            active=self.fault!="No fault" and sample_day>=self.fault_day
            hn=scheduled_heat(c,sample_day)
            h=hn*(1+c.severity*x) if self.fault=="Insulation degradation" else hn
            self.plant.efficiency=eta_COP*(1-min(.95,c.severity*x)) if self.fault=="Cryocooler degradation" else eta_COP
            p=0. if active and self.fault=="Power interruption" else c.power_W
            step=min(step,self.plant.time_to_depletion(h,p),self.twin.time_to_depletion(hn,c.power_W))
            if step<=1e-7:
                self.done=True; break
            self.plant.step(step,h,p)
            self.twin.step(step,hn,c.power_W)
            self.time_s+=step
            self._record(h,self.plant.Q_cool,self.plant.W_elec,hn,self.twin.Q_cool,
                         self.twin.W_elec,self.intensity(self.day))
            self.done=self.plant.depleted or self.twin.depleted or self.day>=c.duration_days-1e-9

    def telemetry(self): return pd.DataFrame(self.rows)

    def diagnostics(self):
        """Detection performance using synthetic ground-truth labels only here."""
        df=self.telemetry()
        active=df.truth_fault!="No fault"; alert=df.alert!="Normal"
        tp=int((active&alert).sum()); fp=int((~active&alert).sum())
        fn=int((active&~alert).sum()); tn=int((~active&~alert).sum())
        delays=[]
        for i,(start,fault) in enumerate(self.fault_log):
            if fault=="No fault": continue
            end=self.fault_log[i+1][0] if i+1<len(self.fault_log) else np.inf
            matching=df[(df.day>=start)&(df.day<end)&(df.truth_fault==fault)&(df.alert==fault)]
            if len(matching): delays.append((float(matching.day.iloc[0])-start)*24)
        return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=tp/(tp+fp) if tp+fp else np.nan,
                    recall=tp/(tp+fn) if tp+fn else np.nan,
                    correct_type=int((active&(df.alert==df.truth_fault)).sum()),
                    delay_hours=delays[-1] if delays else np.nan)


def maintenance_trend(frame,channel,limit,direction,window_days=2.):
    """Linear trend and threshold crossing; no extrapolation of hidden truth."""
    recent=frame[frame.day>=frame.day.iloc[-1]-window_days]
    recent=recent[["day",channel]].dropna()
    if len(recent)<8 or recent.day.iloc[-1]-recent.day.iloc[0]<.15:
        return dict(status="Insufficient telemetry",days=np.nan,slope=np.nan,level=np.nan)
    x=recent.day.to_numpy()-recent.day.iloc[-1]
    y=recent[channel].to_numpy()
    slope,level=np.polyfit(x,y,1)
    crossed=(level>=limit if direction=="up" else level<=limit)
    moving=(slope>0.005 if direction=="up" else slope<-.005)
    if crossed: status="Maintenance threshold reached"; horizon=0.
    elif moving and 0<(limit-level)/slope<=30:
        status="Threshold projected"; horizon=(limit-level)/slope
    else: status="No crossing projected within 30 days"; horizon=np.nan
    return dict(status=status,days=horizon,slope=slope,level=level)


def forecast(sim,horizon_days=3.,samples=40):
    """Conditional ensemble using observed telemetry only (not plant truth).

    Recent pressure or temperature and liquid mass reconstruct equilibrium;
    uncertain heat-load and COP multipliers generate a physics forecast.
    """
    c=sim.c; df=sim.telemetry()
    last=df.iloc[-1]; recent=sim.rows[-8:]
    alert=last.alert
    if alert=="Pressure sensor drift":
        temp=_median(recent,"measured_temperature")
        pressure=PropsSI("P","T",temp,"Q",0,c.fluid)/1000
    else:
        pressure=_median(recent,"measured_pressure")
    pressure=float(np.clip(pressure,P0/1000*.8,P_relief/1000-.001))
    liquid=max(.001,_median(recent,"measured_liquid"))
    hr=float(np.clip(_median(recent,"heat_ratio",1.),.5,3.))
    cr=float(np.clip(_median(recent,"cop_ratio",1.),.05,1.))
    available=0. if alert=="Power interruption" else c.power_W
    # Empirical recent spread plus explicit floors; not a validated confidence model.
    def spread(k,floor):
        v=df[k].tail(12).dropna()
        return max(floor,float(v.std(ddof=0))) if len(v) else floor
    sh=spread("heat_ratio",.05); sc=spread("cop_ratio",.05)
    rng=np.random.default_rng(c.seed+int(sim.day*1000)+99)
    hours=np.linspace(0,horizon_days*24,int(horizon_days*24)+1)
    all_m=[]; all_p=[]; depletions=[]
    rho_rel=PropsSI("D","P",P_relief,"Q",0,c.fluid)
    for _ in range(samples):
        p=float(np.clip(rng.normal(pressure,sim.sigma["pressure"]),P0/1000*.8,P_relief/1000-.001))*1000
        rho_l=PropsSI("D","P",p,"Q",0,c.fluid)
        rho_v=PropsSI("D","P",p,"Q",1,c.fluid)
        mass=float(np.clip(rng.normal(liquid,sim.sigma["liquid"]),.0001,.999*rho_l*V_tank))
        z=float(np.clip(mass/(rho_l*V_tank),.00001,min(.999,(rho_rel-rho_v)/(rho_l-rho_v)*.999)))
        e=float(np.clip(rng.normal(cr,sc),.05,1.2))*eta_COP
        tank=CryogenicTank(c.fluid,V_tank,z,initial_pressure=p,efficiency=e)
        hmult=float(np.clip(rng.normal(hr,sh),.1,4.))
        ms=[tank.m_liquid]; ps=[tank.P/1000]
        for i in range(len(hours)-1):
            if not tank.depleted:
                dt=(hours[i+1]-hours[i])*3600
                q=scheduled_heat(c,sim.day+(hours[i]+hours[i+1])/48)*hmult
                dt=min(dt,tank.time_to_depletion(q,available))
                if dt>1e-7: tank.step(dt,q,available)
            ms.append(tank.m_liquid)
            ps.append(tank.P/1000 if not tank.depleted else np.nan)
        all_m.append(ms); all_p.append(ps); depletions.append(tank.depleted)
    # Pressure after depletion is unsupported by the two-phase model.
    m=np.array(all_m); p=np.array(all_p)
    pressure_bounds=np.array([np.percentile(col[np.isfinite(col)],[5,50,95])
                             if np.isfinite(col).any() else [np.nan]*3 for col in p.T]).T
    return dict(day=sim.day+hours/24,mass_bounds=np.percentile(m,[5,50,95],axis=0),
                pressure_bounds=pressure_bounds,depletion_fraction=np.mean(depletions),samples=samples,
                heat_multiplier=hr,cop_multiplier=cr,pressure_estimate=pressure,
                liquid_estimate=liquid,available_power=available)
