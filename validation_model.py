"""Published validation cases and live HEOS equilibrium calculations.

LN2 inputs transcribed in the original project from NASA/TP-2017-219389,
Table 17; LH2 rates from NASA/TM-105411, Table 1 (including TM-103804 data).
All calculations use SI internally. No measured intermediate curves invented.
"""
from dataclasses import dataclass
import math
import numpy as np
import pandas as pd
from scipy.optimize import brentq
from CoolProp.CoolProp import PropsSI

LN2_URL="https://ntrs.nasa.gov/citations/20170001537"
LH2_URL="https://ntrs.nasa.gov/citations/19920009200"
LH2_EARLIER_URL="https://ntrs.nasa.gov/citations/19910011011"
COOLER_URL="https://ntrs.nasa.gov/citations/20040191589"

# Geometry as reconstructed in the original experimental validation script.
D_OUT=48*.0254;WALL=.0048;R=(D_OUT-2*WALL)/2
LN2_VOLUME=math.pi*R**2*.6832+4*math.pi/3*R**2*(D_OUT/4-WALL)
LN2_WALL_MASS=292.
LN2_CP=250. # assumed average, not a measured heat capacity
LN2_MAX_PRESSURE_KPA=620.
LH2_VOLUME=4.89;LH2_AREA=14.;LH2_INITIAL_KPA=103.

LN2_CASES=pd.DataFrame([
    ("Test 2: Passive",568.2,604.4,573.3,.90,13.5,4.64),
    ("Test 4: Active high power",555.2,549.9,549.3,.90,10.,-7.46),
    ("Test 5: Active low power",562.,562.7,563.1,.90,6.,2.30),
    ("Test 6: Active mixing",564.2,566.5,567.,.90,13.,2.62),
    ("Test 7: Active 213 W",563.8,557.3,558.2,.90,15.,-4.66),
    ("Test 9: Active low fill",558.9,551.5,551.,.265,18.,-2.35),
],columns=["test","initial_kPa","measured_final_kPa","nasa_final_kPa","fill","hours","net_W"])

# Table 1, steady-boil-off starting condition. Values are as printed.
LH2_CASES=pd.DataFrame([
    (29,2.,159.,172.,3.82,2.73,"TM-105411"),
    (29,3.5,186.,200.,8.21,4.83,"TM-105411"),
    (49,2.,145.,159.,2.72,1.86,"TM-105411"),
    (49,3.5,186.,200.,6.07,3.71,"TM-105411"),
    (83,.35,121.,128.,.223,.198,"TM-103804, reproduced in TM-105411"),
    (83,2.,159.,172.,3.47,1.46,"TM-103804, reproduced in TM-105411"),
    (83,3.5,186.,200.,8.14,2.63,"TM-103804, reproduced in TM-105411"),
],columns=["fill_pct","heat_flux_W_m2","low_kPa","high_kPa","measured_kPa_hr","nasa_kPa_hr","source"])
LH2_CASES["case"]=[f"{f}% fill · {q:g} W/m²" for f,q in zip(LH2_CASES.fill_pct,LH2_CASES.heat_flux_W_m2)]


@dataclass
class ClosedTank:
    fluid:str
    volume:float
    pressure:float  # Pa
    fill:float
    wall_capacity:float=0. # J/K

    def __post_init__(self):
        self.T0=PropsSI("T","P",self.pressure,"Q",0,self.fluid)
        rl=PropsSI("D","P",self.pressure,"Q",0,self.fluid)
        rv=PropsSI("D","P",self.pressure,"Q",1,self.fluid)
        self.mass=self.volume*(self.fill*rl+(1-self.fill)*rv)
        self.U0=self.state(self.pressure)["U"]

    def state(self,p):
        f=self.fluid
        T=PropsSI("T","P",p,"Q",0,f)
        rl=PropsSI("D","P",p,"Q",0,f);rv=PropsSI("D","P",p,"Q",1,f)
        ul=PropsSI("U","P",p,"Q",0,f);uv=PropsSI("U","P",p,"Q",1,f)
        ml=(self.mass/rv-self.volume)/(1/rv-1/rl)
        mv=self.mass-ml
        if min(ml,mv)<0:
            raise ValueError("Pressure outside the saturated two-phase model.")
        U=ml*ul+mv*uv+self.wall_capacity*(T-self.T0)
        return dict(P=p,T=T,ml=ml,mv=mv,U=U,
                    mass_residual=abs(ml+mv-self.mass),
                    volume_residual=abs(ml/rl+mv/rv-self.volume))

    def solve(self,energy):
        """Recompute equilibrium pressure for a specified heat increment."""
        p0=self.pressure
        def residual(p):return self.state(p)["U"]-self.U0-energy
        p=brentq(residual,p0-50000,p0+50000,xtol=1e-6)
        result=self.state(p)
        result["energy_residual"]=abs(residual(p))
        return result


def ln2_case(row,wall_cp=0.,points=2):
    model=ClosedTank("Nitrogen",LN2_VOLUME,row.initial_kPa*1000,row.fill,LN2_WALL_MASS*wall_cp)
    history=[]
    for hour in np.linspace(0,row.hours,points):
        r=model.solve(row.net_W*hour*3600)
        history.append(dict(hours=hour,pressure_kPa=r["P"]/1000,temperature_K=r["T"],
            liquid_kg=r["ml"],vapor_kg=r["mv"],mass_error_kg=r["mass_residual"],
            energy_error_J=r["energy_residual"],volume_error_m3=r["volume_residual"]))
    return pd.DataFrame(history)


def ln2_results(wall_cp=LN2_CP):
    rows=[]
    for row in LN2_CASES.itertuples(index=False):
        fluid=ln2_case(row);wall=ln2_case(row,wall_cp)
        rows.append(dict(**row._asdict(),measured_delta_kPa=row.measured_final_kPa-row.initial_kPa,
            nasa_delta_kPa=row.nasa_final_kPa-row.initial_kPa,
            fluid_delta_kPa=fluid.pressure_kPa.iloc[-1]-row.initial_kPa,
            wall_delta_kPa=wall.pressure_kPa.iloc[-1]-row.initial_kPa,
            fluid_final_kPa=fluid.pressure_kPa.iloc[-1],wall_final_kPa=wall.pressure_kPa.iloc[-1],
            mass_error_kg=max(fluid.mass_error_kg.max(),wall.mass_error_kg.max()),
            energy_error_J=max(fluid.energy_error_J.max(),wall.energy_error_J.max()),
            volume_error_m3=max(fluid.volume_error_m3.max(),wall.volume_error_m3.max())))
    return pd.DataFrame(rows)


def lh2_results(fluid="Hydrogen"):
    """Average pressure-rise rate over the reported pressure window.

    Nominal fill at 103 kPa estimates total inventory; initial stratified
    vapor density is not known. Q = published wall flux * actual tank area.
    This predicts quasi-steady rates, not time since tank lock-up.
    """
    rows=[]
    for row in LH2_CASES.itertuples(index=False):
        tank=ClosedTank(fluid,LH2_VOLUME,LH2_INITIAL_KPA*1000,row.fill_pct/100)
        lo=tank.state(row.low_kPa*1000);hi=tank.state(row.high_kPa*1000)
        Q=row.heat_flux_W_m2*LH2_AREA
        hours=(hi["U"]-lo["U"])/Q/3600
        rate=(row.high_kPa-row.low_kPa)/hours
        rows.append(dict(**row._asdict(),fluid=fluid,heat_W=Q,initial_mass_kg=tank.mass,
            predicted_hours=hours,heos_kPa_hr=rate,error_kPa_hr=rate-row.measured_kPa_hr,
            error_pct=100*abs(rate-row.measured_kPa_hr)/row.measured_kPa_hr,
            measured_to_heos=row.measured_kPa_hr/rate,
            mass_error_kg=max(lo["mass_residual"],hi["mass_residual"]),
            volume_error_m3=max(lo["volume_residual"],hi["volume_residual"])))
    return pd.DataFrame(rows)


def error_metrics(measured,predicted):
    m=np.asarray(measured,dtype=float);p=np.asarray(predicted,dtype=float)
    if len(m)==0 or m.shape!=p.shape: raise ValueError("Nonempty paired observations required.")
    r=p-m
    return dict(n=len(m),RMSE=float(np.sqrt(np.mean(r*r))),MAE=float(np.mean(abs(r))),
        bias=float(np.mean(r)),max_error=float(np.max(abs(r))))


def heldout_calibration(table,train_fill):
    """Fit a single nonnegative pressure-rate multiplier only on training fills."""
    train=table.fill_pct.isin(train_fill)
    if not train.any() or train.all(): raise ValueError("Select training and held-out fill groups.")
    x=table.heos_kPa_hr.to_numpy();y=table.measured_kPa_hr.to_numpy()
    k=max(0.,float(np.dot(x[train],y[train])/np.dot(x[train],x[train])))
    result=table.copy()
    result["partition"]=np.where(train,"Calibration","Held-out")
    result["corrected_kPa_hr"]=k*x
    return k,result
