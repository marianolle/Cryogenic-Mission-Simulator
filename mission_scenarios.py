"""Four requested educational missions; durations and limits are design assumptions."""
MARS = "Mission 01 — Mars Transfer"
LUNAR = "Mission 02 — Lunar Propellant Depot"
REFUEL = "Mission 03 — Orbital Refueling"
DEEP = "Mission 04 — Long-Duration Deep Space"

ADVANCED_MISSIONS = {
    MARS: dict(description="Preserve propellant during a 180-day engine-off interplanetary coast. "
        "Trade insulation volume against available propellant and electrical energy.",
        difficulty="Expert",system="Methalox",duration=180,volume=10.,power=1000,energy=1400,
        environment="Sinusoidal",target=90,mass_target=5000.,design_mode=True,insulation_design=True,
        select_system=True,dt=10800),
    LUNAR: dict(description="Operate a lunar depot for 90 days. Alternate between warmer sunlit "
        "periods and colder nights with reduced electrical supply. Preserve a usable reserve for visiting vehicles.",
        difficulty="Advanced",system="Methalox",duration=90,volume=5.,power=650,energy=450,
        environment="Lunar day/night",target=90,mass_target=2800.,design_mode=True,insulation_design=True,dt=10800),
    REFUEL: dict(description="Condition transfer lines and deliver a balanced fuel/oxidizer load from "
        "a donor spacecraft to a receiving spacecraft. Control flashing, tank capacity, pump power and vent losses.",
        difficulty="Expert",system="Methalox",duration=4), # hours; separate transfer engine
    DEEP: dict(description="Maintain hydrogen and oxygen for a 180-day deep-space storage mission. "
        "A scheduled power fault on day 60 reduces capacity; allocate refrigeration under a cumulative energy budget.",
        difficulty="Expert",system="Hydrolox",duration=180,volume=6.,power=2200,energy=5500,
        environment="Constant",target=85,mass_target=1300.,design_mode=True,insulation_design=True,
        power_failure_day=60,power_remaining_fraction=.65,dt=10800),
}

# Idealized surface illumination schedule, not an ephemeris or terrain model.
LUNAR_HALF_DAYS=14.75

def lunar_daylight(day):
    return int((day+1e-10)//LUNAR_HALF_DAYS)%2==0

def next_lunar_boundary(day):
    return (int((day+1e-10)//LUNAR_HALF_DAYS)+1)*LUNAR_HALF_DAYS
