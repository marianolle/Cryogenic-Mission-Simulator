"""Sample recorded model output for the flight player's timeline; never solve in JS."""
from bisect import bisect_left
from mission_scenarios import lunar_daylight

def sample_window(history, key, start, limit=100):
    """Keep endpoints and evenly spaced *actual* integration records."""
    if not history: return []
    i=bisect_left(history,start-1e-9,key=lambda r:r[key])
    rows=history[i:]
    if len(rows)<=limit:return rows
    return [rows[round(k*(len(rows)-1)/(limit-1))] for k in range(limit)]

def storage_frames(m,start):
    rows=sample_window(m.history,"day",start)
    frames=[]
    for r in rows:
        tanks=[]
        for role,t in (("fuel",m.fuel),("oxidizer",m.oxidizer)):
            # Added history fields contain equilibrium properties at each solver step.
            tanks.append(dict(fill=r[role+"_fill"],pressure=r[role+"_pressure"],temperature=r[role+"_temperature"],
                mass=r[role+"_mass"],vapor=r[role+"_vapor"],venting=bool(r[role+"_valve"]),
                heat=r[role+"_heat"],cooling=r[role+"_cooling"],draw=r[role+"_power"]))
        day=r["day"]
        frames.append(dict(time=day,tanks=tanks,reserve=r["usable_propellant"],retention=r["usable_retention"],
            energy=r["energy_kwh"],vented=r["vented_mass"],power=r["total_power"],available=r["available_power"],
            split=r["fuel_power_fraction"]*100,
            night=m.environment=="Lunar day/night" and not lunar_daylight(day),
            fault=bool(m.power_failure_day is not None and day>=m.power_failure_day),
            contingency_active=r.get("contingency_active",False),contingency_mode=r.get("contingency_mode","uncontrolled"),attitude=r.get("attitude","nominal")))
    return frames

REFUEL_KEYS=("donor_fuel","donor_oxidizer","receiver_fuel","receiver_oxidizer")
def refuel_frames(m,start):
    frames=[]
    for r in sample_window(m.history,"minutes",start):
        tanks=[dict(fill=r[k+"_fill_pct"]/100,pressure=r[k+"_pressure_kPa"],
            temperature=r[k+"_temperature_K"],mass=r[k+"_liquid_kg"],vapor=r[k+"_vapor_kg"]) for k in REFUEL_KEYS]
        frames.append(dict(time=r["minutes"],tanks=tanks,delivered=r["delivered_usable_kg"],
            energy=r["energy_kWh"],vented=r["vented_kg"],power=r["total_power_W"],flow=r["flow_kg_s"],
            action=r["action"],lines=[dict(temperature=r[k+"_line_K"],donor=r["donor_"+k+"_temperature_K"]) for k in ("fuel","oxidizer")]))
    return frames
