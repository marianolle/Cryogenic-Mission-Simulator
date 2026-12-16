"""Educational gameplay rules, separate from the thermodynamic state equations."""
import copy
from refueling_model import ENERGY_LIMIT,LINE_MARGIN
from mission_scenarios import MARS,LUNAR,REFUEL,DEEP,LUNAR_HALF_DAYS

PREDICTIONS=("Skip prediction","Reserve stays approximately constant","Usable reserve falls")
# A prediction counts as a fall only beyond 0.1% of the starting usable reserve.
PREDICTION_THRESHOLD=.001

def checkpoints(name,duration):
    """Times are in days for storage, minutes for refueling."""
    if name==MARS:
        stages=[(30,"Departure systems check","Review the shielding and power strategy before the long coast."),
                (90,"Mid-course review","Check reserve against the destination objective and remaining electricity."),
                (150,"Arrival preparation","Preserve the final burn reserve without exhausting the battery."),
                (duration,"Mars arrival","Verify the final burn reserve.")]
    elif name==DEEP:
        stages=[(30,"Cruise systems review","Assess the energy budget before the power fault."),
                (60,"Power fault","Electrical capacity is now reduced. Reallocate the remaining power."),
                (90,"Fault recovery review","Check whether the revised strategy is protecting hydrogen."),
                (150,"Final coast","Check that the remaining energy can sustain your strategy."),
                (duration,"Deep-space arrival","Evaluate survival of both propellants.")]
    elif name==LUNAR:
        stages=[]
        phase=1
        while phase*LUNAR_HALF_DAYS<duration-1e-8:
            day=phase*LUNAR_HALF_DAYS
            night=phase%2==1
            stages.append((day,"Lunar night begins" if night else "Lunar sunrise",
                "Solar power falls; reassess cooling demands." if night else "Solar power returns; incident heat increases."))
            phase+=1
        stages.append((duration,"Depot handover","Check the usable inventory for visiting spacecraft."))
    elif name==REFUEL:
        stages=[(30,"Line readiness review","Check both transfer lines before initiating flow."),
                (120,"Mid-window review","Check delivered usable liquid, vent losses and energy."),
                (duration,"Transfer window closes","Check delivery and conditioning objectives.")]
    else:
        stages=[]
    return [s for s in stages if s[0]<=duration+1e-8]

def next_checkpoint(name,duration,now):
    return next((s for s in checkpoints(name,duration) if s[0]>now+1e-8),None)

def bounded_interval(name,duration,now,requested,guided=True):
    """Guided mode pauses before the next checkpoint; sandbox mode does not."""
    boundary=next_checkpoint(name,duration,now) if guided else None
    end=min(duration,now+requested,boundary[0] if boundary else duration)
    return max(0.,end-now)

def reached_checkpoints(name,duration,before,after):
    return [s for s in checkpoints(name,duration) if before+1e-8<s[0]<=after+1e-8]

def prediction_result(prediction,before,after):
    if prediction not in PREDICTIONS[1:]:return None
    falling=before-after>max(1e-8,PREDICTION_THRESHOLD*before)
    actual=PREDICTIONS[2] if falling else PREDICTIONS[1]
    return prediction==actual,actual

def energy_pace(m):
    """Past-average projection, not a physical forecast or a new constraint."""
    if m.time<=0 or m.energy_budget_kwh is None:return None
    return m.total_energy()*m.duration_seconds/m.time

def storage_awards(m,success):
    if not success:return []
    awards=["Mission accomplished"]
    if m.total_vented()<=.01:awards.append("Near-zero vent loss (≤0.01 kg)")
    if m.usable_retention()>=99:awards.append("99% reserve preserved")
    if m.energy_budget_kwh and m.total_energy()<=.75*m.energy_budget_kwh:
        awards.append("25% energy reserve")
    if m.power_failure_day is not None:awards.append("Power fault survived")
    if m.contingency_window and any(r.get("contingency_active") and r.get("contingency_mode") in ("shade","sun_track") for r in m.history):
        awards.append("Attitude contingency managed")
    return awards

def refuel_awards(m):
    if not m.success:return []
    awards=["Mission accomplished","Lines conditioned before transfer"]
    if m.vented<=.01:awards.append("Near-zero vent loss (≤0.01 kg)")
    if m.energy<=.75*ENERGY_LIMIT:awards.append("25% energy reserve")
    return awards


def refuel_forecast(m,minutes,action,rate,line_fraction):
    """Preview at most 15 minutes of the selected command on a copy."""
    trial=copy.deepcopy(m)
    trial.advance(min(15.,minutes),action,rate,line_fraction)
    return {"Preview minutes":(trial.time-m.time)/60,
            "Usable delivered (kg)":trial.delivered-m.delivered,
            "Energy (kWh)":trial.energy-m.energy,
            "Vented (kg)":trial.vented-m.vented,
            "Lines ready":all(trial.lines[r].T-trial.tanks["donor_"+r].T<=LINE_MARGIN for r in trial.lines)}
