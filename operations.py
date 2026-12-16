"""Interactive flight planning: every forecast uses a disposable model copy."""
import copy
from contingencies import next_boundary, ATTITUDES, attitude_factors
from gameplay import next_checkpoint
from mission_scenarios import REFUEL

def _trial(m):
    # Avoid copying thousands of historical rows; models only append to history.
    return copy.deepcopy(m,{id(m.history):[]})

def _storage_horizon(m,name):
    age=m.time/86400
    limits=[1.,m.duration_days-age]
    stage=next_checkpoint(name,m.duration_days,age)
    if stage:limits.append(stage[0]-age)
    if m.power_failure_day is not None and m.power_failure_day>age:limits.append(m.power_failure_day-age)
    edge=next_boundary(m.contingency_window,age)
    if edge is not None:limits.append(edge-age)
    return min(limits)

def storage_strategies(m,metadata,automatic=False,stance=None):
    """Compare three selectable plans over the same horizon without changing the live mission."""
    horizon=_storage_horizon(m,metadata["name"])
    if m.completed or m.failed or horizon<=1e-8:return []
    split=round(100*m.recommended_power_fraction())
    # During an attitude anomaly, the player must first select a response.
    # Use identical current response for all trials; cruise orientation is inactive.
    specs=[("Energy saver",35,"deep_shade"),("Balanced cruise",70,"shade"),("Reserve protection",100,"nominal")]
    out=[]
    for label,cap,attitude in specs:
        trial=_trial(m)
        trial.contingency_mode=stance or m.contingency_mode
        trial.attitude=attitude
        trial.advance(horizon,split/100,automatic=automatic,dt=metadata.get("dt",600),cooler_power_fraction=cap/100)
        out.append(dict(name=label,cap=cap,split=split,attitude=attitude,
            hours=round((trial.time-m.time)/3600,2),reserve=round(trial.usable_propellant()-m.usable_propellant(),3),
            energy=round(trial.total_energy()-m.total_energy(),3),vented=round(trial.total_vented()-m.total_vented(),3),
            pressure=round(max(trial.fuel.P,trial.oxidizer.P)/1000,2),failed=bool(trial.failed)))
    return out

def refuel_strategies(m):
    age=m.time/60
    stage=next_checkpoint(REFUEL,240,age)
    horizon=min(15.,240-age,stage[0]-age if stage else 240-age)
    if m.completed or horizon<=1e-8:return []
    specs=[("Chill lines","Precondition lines",.10,100),("Gentle transfer","Transfer propellant",.05,80),("Fast transfer","Transfer propellant",.20,50)]
    out=[]
    for name,action,rate,line in specs:
        trial=_trial(m)
        trial.advance(horizon,action,rate,line/100)
        out.append(dict(name=name,action=action,rate=rate,line=line,
            minutes=round((trial.time-m.time)/60,2),reserve=float(round(trial.delivered-m.delivered,3)),
            energy=float(round(trial.energy-m.energy,3)),vented=round(trial.vented-m.vented,3),
            conditioned=bool(trial.first_transfer_conditioned),failed=bool(trial.completed and not trial.success)))
    return out

def prediction_stats(turns):
    results=[t["Prediction correct"] for t in turns if t.get("Prediction correct") is not None]
    streak=0
    for v in reversed(results):
        if not v:break
        streak+=1
    return dict(correct=sum(bool(v) for v in results),attempts=len(results),streak=streak)
