"""Session-local progression. Rewards are presets, not changes to physical laws."""
from mission_scenarios import MARS,LUNAR,REFUEL,DEEP

FEATURED=(MARS,LUNAR,REFUEL,DEEP)
EQUIPMENT=(
    (1,"Cruise blanket",.65,"Intermediate insulation; trades volume for reduced heat leakage."),
    (2,"Lightweight depot blanket",1.10,"More tank envelope at the cost of increased heat leakage."),
    (3,"Endurance blanket",.55,"High insulation with a larger tank-envelope penalty."),
)
def career(records):
    wins=sum(bool(records.get(n,{}).get("success")) for n in FEATURED)
    ranks=("Cadet","Flight engineer","Mission specialist","Systems commander","Campaign commander")
    return wins,ranks[wins]

def unlocked_equipment(records):
    wins,_=career(records)
    return [(label,flux,description) for count,label,flux,description in EQUIPMENT if wins>=count]

def loadout(volume,fraction,fill,rho_f,rho_o,ratio):
    """Same initial design equations as the mission initialization."""
    mf=volume*fraction*fill*rho_f
    mo=volume*(1-fraction)*fill*rho_o
    return mf,mo,(1+ratio)*min(mf,mo/ratio)
