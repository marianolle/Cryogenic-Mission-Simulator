"""Educational two-vehicle cryogenic refueling: four equilibrium tanks and two lines.

Rigid tanks exchange mass and flow enthalpy. The line is a lumped thermal mass,
and a prescribed pump head represents transfer resistance. No CFD, slosh,
two-phase flow dynamics, or actual flight hardware is modeled. SI units.
"""
import math
from dataclasses import dataclass
from CoolProp.CoolProp import PropsSI
from baseline import P0, P_relief, T_env, T_H, eta_COP
from mission_engine import CryogenicTank, PROPELLANT_SYSTEMS
from monte_model import ideal_split

LINE_C = 350.  # J/K, effective thermal capacity per line
LINE_G = .025    # W/K, surroundings-to-line conductance
FLOW_CP = 1500. # J/(kg K), effective flow-to-line conductance per kg/s
PUMP_HEAD = 30000.  # Pa, illustrative line pressure loss
PUMP_ETA = .65
DURATION = 4*3600
POWER_LIMIT = 1200.
ENERGY_LIMIT = 3.5 # kWh
VENT_LIMIT = 10.  # kg
LINE_MARGIN = 25. # K, educational pre-transfer conditioning criterion


class TransferTank:
    def __init__(self,fluid,volume,fill,pressure=P0):
        t=CryogenicTank(fluid,volume,fill,initial_pressure=pressure)
        self.fluid=fluid;self.V=volume;self.m=t.mass;self.U=t.U
        self.T=t.T;self.P=t.P;self.ml=t.m_liquid;self.mv=t.m_vapor
        self.rl=PropsSI("D","P",pressure,"Q",0,fluid)
        self.h=PropsSI("H","P",pressure,"Q",0,fluid)
        self.Q=t.Q_baseline
        self.rl_r=t.rho_l_relief;self.rv_r=t.rho_v_relief
        self.ul_r=t.u_l_relief;self.uv_r=t.u_v_relief
        self.hl_r=t.h_l_relief;self.hv_r=t.h_v_relief;self.Tr=t.T_relief
        # Conservative total-mass capacity: guarantees <=80% liquid volume
        # at saturation pressures no higher than relief.
        self.capacity=.80*self.rl_r*self.V
        triple=PropsSI("Ttriple",fluid)
        self.reserve=(.15*PropsSI("D","T",triple+.01,"Q",0,fluid)+self.rv_r)*self.V
        self.vent=0.;self.vent_energy=0.;self.mass_error=0.;self.energy_error=0.;self.volume_error=0.

    @property
    def fill(self):
        return self.ml/self.rl/self.V

    @property
    def cop(self):
        return eta_COP*self.T/(T_H-self.T)

    def step(self,dt,dm,flow_h,cooling):
        """Add signed mass dm and its flow enthalpy, then equilibrate/relieve."""
        expected_mass=self.m+dm
        expected_energy=self.U+dm*flow_h+(self.Q-cooling)*dt
        self.m=expected_mass;self.U=expected_energy
        vl=1/self.rl_r;vv=1/self.rv_r
        liquid=(self.m*vv-self.V)/(vv-vl)
        U_limit=liquid*self.ul_r+(self.m-liquid)*self.uv_r
        vent=0.
        if liquid<0 or liquid>self.m:
            raise ValueError("Tank outside supported two-phase volume range.")
        if self.U>U_limit:
            vent=(self.U-U_limit)*(1-self.rv_r/self.rl_r)/(self.hv_r-self.hl_r)
            if vent>=self.m-self.rv_r*self.V:
                raise ValueError("Tank liquid depleted during transfer.")
            self.m-=vent;self.U-=vent*self.hv_r
            self.P=P_relief;self.T=self.Tr
            self.ml=(self.m*vv-self.V)/(vv-vl)
        else:
            density=self.m/self.V;u=self.U/self.m
            self.T=PropsSI("T","D",density,"U",u,self.fluid)
            self.P=PropsSI("P","D",density,"U",u,self.fluid)
            quality=PropsSI("Q","D",density,"U",u,self.fluid)
            if not 0<=quality<=1:
                raise ValueError("Single-phase state outside refueling model.")
            self.ml=self.m*(1-quality)
        self.mv=self.m-self.ml
        self.rl=PropsSI("D","P",self.P,"Q",0,self.fluid)
        rv=PropsSI("D","P",self.P,"Q",1,self.fluid)
        self.h=PropsSI("H","P",self.P,"Q",0,self.fluid)
        ul=PropsSI("U","P",self.P,"Q",0,self.fluid);uv=PropsSI("U","P",self.P,"Q",1,self.fluid)
        self.vent+=vent;self.vent_energy+=vent*self.hv_r
        self.mass_error=max(self.mass_error,abs(self.m+vent-expected_mass))
        self.energy_error=max(self.energy_error,abs(self.ml*ul+self.mv*uv+vent*self.hv_r-expected_energy))
        self.volume_error=max(self.volume_error,abs(self.ml/self.rl+self.mv/rv-self.V))


@dataclass
class Line:
    T: float=T_env

    def step(self,dt,flow,cold,electric):
        """Integrate linear line energy balance exactly for a constant flow."""
        ua=FLOW_CP*flow
        g=LINE_G+ua
        a=-math.expm1(-g*dt/LINE_C)
        cop=eta_COP*cold/(T_H-cold)
        # Restrict active cooling to avoid pushing the line below donor temperature.
        floor=min(cold,self.T)
        free_eq=(LINE_G*T_env+ua*cold)/g
        free_end=self.T+(free_eq-self.T)*a
        cooling=min(electric*cop,max(0.,g*(free_end-floor)/a))
        equilibrium=free_eq-cooling/g
        new=self.T+(equilibrium-self.T)*a
        mean=equilibrium+(self.T-equilibrium)*a*LINE_C/(g*dt)
        env=LINE_G*(T_env-mean)*dt
        transfer=ua*(mean-cold)*dt
        self.T=new
        return env,transfer,cooling*dt,cooling/cop


class RefuelingMission:
    def __init__(self,system="Methalox"):
        p=PROPELLANT_SYSTEMS[system];split=ideal_split(system)
        self.system=system;self.ratio=p["mixture_ratio"]
        self.target=500. if system=="Methalox" else 150.
        self.tanks={}
        for role,volume in (("fuel",2.874*split),("oxidizer",2.874*(1-split))):
            self.tanks["donor_"+role]=TransferTank(p[role],volume,.8,150000.)
            self.tanks["receiver_"+role]=TransferTank(p[role],volume,.25)
        self.lines={r:Line() for r in ("fuel","oxidizer")}
        self.time=0.;self.energy=0.;self.transferred=0.;self.pump_energy=0.
        self.first_transfer_conditioned=None;self.line_heat_to_fluid=0.
        self.E_env=0.;self.E_cool=0.;self.mass_error=0.;self.energy_error=0.;self.peak_pressure=150000.
        self.initial_mass=sum(t.m for t in self.tanks.values())
        self.initial_energy=self.total_U()
        self.initial_usable=self.usable()
        self.history=[]
        self.record("Ready",0,0,0)

    def total_U(self):
        return sum(t.U for t in self.tanks.values())+LINE_C*sum(l.T for l in self.lines.values())

    def usable(self):
        return (1+self.ratio)*min(self.tanks["receiver_fuel"].ml,self.tanks["receiver_oxidizer"].ml/self.ratio)

    @property
    def delivered(self):
        return self.usable()-self.initial_usable

    @property
    def vented(self):
        return sum(t.vent for t in self.tanks.values())

    @property
    def completed(self):
        return self.time>=DURATION-1e-7

    @property
    def success(self):
        return (self.completed and self.delivered>=self.target and self.vented<=VENT_LIMIT
                and self.energy<=ENERGY_LIMIT+1e-8 and self.first_transfer_conditioned is True
                and self.peak_pressure<=P_relief+1e-3
                and all(r["total_power_W"]<=POWER_LIMIT+1e-7 for r in self.history))

    def record(self,action,flow,pump,watts):
        row=dict(minutes=self.time/60,action=action,flow_kg_s=flow,pump_W=pump,total_power_W=watts,
            energy_kWh=self.energy,transferred_kg=self.transferred,delivered_usable_kg=self.delivered,
            line_heat_to_fluid_kJ=self.line_heat_to_fluid/1000,
            usable_receiver_kg=self.usable(),vented_kg=self.vented)
        for name,t in self.tanks.items():
            row.update({name+"_pressure_kPa":t.P/1000,name+"_temperature_K":t.T,name+"_liquid_kg":t.ml,
                        name+"_vapor_kg":t.mv,name+"_fill_pct":100*t.fill})
        for r,l in self.lines.items(): row[r+"_line_K"]=l.T
        self.history.append(row)

    def advance(self,minutes,action,rate=.1,line_fraction=.7,dt=60.):
        if action not in ("Precondition lines","Transfer propellant","Hold / storage") or minutes<=0 or dt<=0 or rate<0 or not 0<=line_fraction<=1:
            raise ValueError("Invalid refueling controls.")
        end=min(DURATION,self.time+minutes*60)
        roles=("fuel","oxidizer");shares=(1/(1+self.ratio),self.ratio/(1+self.ratio))
        while self.time<end-1e-7:
            step=min(dt,end-self.time)
            available=min(POWER_LIMIT,max(0.,ENERGY_LIMIT-self.energy)*3.6e6/step)
            work={};max_flow=rate if action=="Transfer propellant" else 0.
            for r,s in zip(roles,shares):
                d=self.tanks["donor_"+r];b=self.tanks["receiver_"+r]
                work[r]=(max(0.,b.P-d.P)+PUMP_HEAD)/(d.rl*PUMP_ETA)
                max_flow=min(max_flow,max(0.,d.m-d.reserve)/step/s,max(0.,b.capacity-b.m)/step/s)
            w_per_kg=sum(work[r]*s for r,s in zip(roles,shares))
            flow=min(max_flow,available/w_per_kg) if w_per_kg>0 else max_flow
            if flow>1e-10 and self.first_transfer_conditioned is None:
                self.first_transfer_conditioned=bool(all(self.lines[r].T <= self.tanks["donor_"+r].T+LINE_MARGIN for r in roles))
            pump=flow*w_per_kg;remaining=max(0.,available-pump)
            line_budget=(remaining*line_fraction if action!="Hold / storage" else 0.)
            # Allocate line cooling by relative electrical demand at donor temperatures.
            weights=[(max(0.,self.lines[r].T-self.tanks["donor_"+r].T)+1)/self.tanks["donor_"+r].cop for r in roles]
            line_power=0.;tank_power=0.;q_env=0.;q_cool=0.
            enthalpy_in={}
            for r,s,w in zip(roles,shares,weights):
                donor=self.tanks["donor_"+r];dm=flow*s*step
                env,heat,cool,electric=self.lines[r].step(step,flow*s,donor.T,line_budget*w/sum(weights))
                q_env+=env;q_cool+=cool;line_power+=electric
                self.line_heat_to_fluid+=heat
                enthalpy_in[r]=donor.h+work[r]+heat/dm if dm>0 else donor.h
            # Unused line power is automatically available to tank refrigeration.
            remaining=max(0.,remaining-line_power)
            demands={k:t.Q/t.cop for k,t in self.tanks.items()}
            for name,t in self.tanks.items():
                role=name.split("_")[1];s=shares[roles.index(role)]
                dm=flow*s*step
                cooling=min(t.Q,remaining*demands[name]/sum(demands.values())*t.cop)
                tank_power+=cooling/t.cop;q_env+=t.Q*step;q_cool+=cooling*step
                t.step(step,-dm if name.startswith("donor") else dm,
                       t.h if name.startswith("donor") else enthalpy_in[role],cooling)
            watts=pump+line_power+tank_power
            self.energy+=watts*step/3.6e6;self.pump_energy+=pump*step
            self.transferred+=flow*step;self.E_env+=q_env;self.E_cool+=q_cool
            self.time+=step
            self.mass_error=max(self.mass_error,abs(sum(t.m for t in self.tanks.values())+self.vented-self.initial_mass))
            vent_energy=sum(t.vent_energy for t in self.tanks.values())
            self.energy_error=max(self.energy_error,abs(self.total_U()-self.initial_energy-self.E_env+self.E_cool-self.pump_energy+vent_energy))
            self.peak_pressure=max(self.peak_pressure,max(t.P for t in self.tanks.values()))
            self.record(action,flow,pump,watts)
