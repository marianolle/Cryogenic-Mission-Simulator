"""Validated assembly choices and live design estimates for the game.
Hardware is idealized: capacities never exceed the mission's resource envelope.
"""
from math import pi
from CoolProp.CoolProp import PropsSI
from baseline import P0, q_MLI, f_other, T_H, eta_COP
from mission_engine import PROPELLANT_SYSTEMS
from campaign import loadout, unlocked_equipment
from mission_scenarios import REFUEL

def catalog(name,preset,records=None):
    def option(id,label,value,detail):
        return dict(id=id,label=label,value=value,detail=detail)
    systems=list(PROPELLANT_SYSTEMS) if name==REFUEL or preset.get("select_system") or name.startswith("Mission 7") or name=="Free Play" else [preset["system"]]
    systems=sorted(systems,key=lambda s:s!=preset["system"])
    fuel=[option(s,s,s,"Liquid hydrogen + oxygen" if s=="Hydrolox" else "Liquid methane + oxygen") for s in systems]
    if name==REFUEL:
        return dict(fuel=fuel,receiver=[option("receiver","Receiver tank pair",1,"25% initial fill")],
                    shield=[option("lines","Insulated transfer lines",1,"Chill before transferring")],
                    cooler=[option("pump","Transfer pump",1,"Flow limited by available power")],
                    solar=[option("power","Shared power bus",1,"Fixed mission power limit")],
                    battery=[option("controller","Flight controller",1,"Monitor both spacecraft")])
    design=preset.get("insulation_design") or name.startswith("Mission 7")
    shields=[option("standard","Standard MLI",q_MLI,"Full tank envelope")]
    if design or name=="Free Play":
        shields.extend([option("enhanced","Enhanced MLI",.8,"Less heat leakage"),option("maximum","Maximum MLI",.5,"Lowest heat leakage")])
        shields.extend(option("unlock"+str(i),label,flux,description) for i,(label,flux,description) in enumerate(unlocked_equipment(records or {})))
    return dict(fuel=fuel,
        receiver=[option("balanced","Balanced oxygen tank",0,"Mixture-matched loading"),
                  *([option("fuelplus","Fuel-heavy tank pair",.08,"Extra fuel, less oxygen"),option("oxplus","Oxygen-heavy tank pair",-.08,"Extra oxygen, less fuel")] if preset.get("design_mode") or name=="Free Play" else [])],
        shield=shields,
        cooler=[option("standard","Nominal cryocoolers",eta_COP,"20% of Carnot COP"),option("compact","Compact cryocoolers",.15,"15% of Carnot COP")],
        solar=[option("full","Full solar wing",1,"100% mission power limit"),option("compact","Compact solar wing",.7,"70% mission power limit")],
        battery=[option("full","Full energy allocation",1,"100% mission energy budget"),option("compact","Compact power reserve",.7,"70% mission energy budget")])

def fluid_properties(systems):
    out={}
    for s in systems:
        spec=PROPELLANT_SYSTEMS[s]
        out[s]=dict(rho_f=PropsSI("D","P",P0,"Q",0,spec["fuel"]),rho_o=PropsSI("D","P",P0,"Q",0,spec["oxidizer"]),
                    temp_f=PropsSI("T","P",P0,"Q",0,spec["fuel"]),temp_o=PropsSI("T","P",P0,"Q",0,spec["oxidizer"]),ratio=spec["mixture_ratio"])
    return out

def validate_assembly(parts,choices):
    """Require exactly one known option in every slot; ignore no untrusted values."""
    if not isinstance(parts,dict) or set(parts)!=set(choices):raise ValueError("Install every required component.")
    selected={}
    for slot,options in choices.items():
        opt=next((v for v in options if v["id"]==parts[slot]),None)
        if opt is None:raise ValueError("Unknown hardware choice.")
        selected[slot]=opt["value"]
    return selected

def design(name,preset,parts,choices,properties):
    selected=validate_assembly(parts,choices)
    system=selected["fuel"]
    if name==REFUEL:return dict(system=system)
    props=properties[system]
    frac=props["rho_o"]/(props["rho_o"]+props["ratio"]*props["rho_f"])
    frac=max(.10,min(.90,frac+selected["receiver"]))
    flux=selected["shield"]
    penalty=.20*max(0,1-flux/q_MLI) if preset.get("insulation_design") or name.startswith("Mission 7") else 0
    volume=preset["volume"]*(1-penalty)
    fuel,oxidizer,usable=loadout(volume,frac,.8,props["rho_f"],props["rho_o"],props["ratio"])
    areas=[4*pi*(3*volume*f/(4*pi))**(2/3) for f in (frac,1-frac)]
    heat=[flux*a/(1-f_other) for a in areas]
    watts=sum(q*(T_H-t)/(selected["cooler"]*t) for q,t in zip(heat,(props["temp_f"],props["temp_o"])))
    return dict(system=system,volume=volume,total_volume=preset["volume"],fraction=frac,fill=.8,
                flux=flux,penalty=penalty,efficiency=selected["cooler"],power=preset["power"]*selected["solar"],
                energy=preset["energy"]*selected["battery"],fuel=fuel,oxidizer=oxidizer,usable=usable,heat=sum(heat),zbo=watts)
