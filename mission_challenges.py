"""Optional flight achievements: awarded from committed numerical states, not UI clicks."""
from refueling_model import LINE_MARGIN

STORAGE_TASKS = [
    ("balance", "Thermal balance", "Match cooling to both tank heat loads for at least 6 hours.", 100),
    ("economy", "Energy-efficient coast", "Coast ≥1 day using ≤50% of installed electrical power on average; lose ≤0.5% of current usable reserve.", 150),
    ("shade", "Shadow maneuver", "Coast ≥6 hours in shade/deep shade with ≤0.1% usable reserve loss.", 100),
]
FAULT_TASK = ("fault", "Surviving power bus", "After the fault, preserve ≥99.5% of the current reserve over a ≥6-hour command without failing.", 200)
ANOMALY_TASK = ("anomaly", "Attitude contingency", "Respond with shade or sun tracking during the anomaly; complete a ≥1-hour command without failure.", 150)
REFUEL_TASKS = [
    ("chill", "Cryogenic line ready", "Condition both transfer lines within the required temperature margin before first liquid flow.", 100),
    ("deliver", "First balanced delivery", "Deliver ≥5 kg usable liquid in a command with conditioned first flow.", 150),
    ("gentle", "Precision transfer", "Deliver ≥10 kg usable liquid in a command with ≤0.05 kg vented and conditioned first flow.", 150),
]

def earned_ids(turns):
    return {i for turn in turns for i in turn.get("Achievements", [])}

def task_payload(definitions,turns,locked=()):
    earned=earned_ids(turns)
    return [dict(id=i,title=title,goal=goal,xp=xp,earned=i in earned,locked=i in locked and i not in earned)
            for i,title,goal,xp in definitions]

def storage_tasks(m,turns):
    defs=list(STORAGE_TASKS); locked=[]
    if m.power_failure_day is not None:
        defs.append(FAULT_TASK)
        if m.time/86400 < m.power_failure_day:locked.append("fault")
    if m.contingency_window:
        defs.append(ANOMALY_TASK)
        if not m.contingency_active():locked.append("anomaly")
    return task_payload(defs,turns,locked)

def refuel_tasks(turns):
    return task_payload(REFUEL_TASKS,turns)

def storage_earned(before,after,turns):
    """Actual cumulative heat/energy and propellant results over a committed interval."""
    dt=after.time-before.time
    if dt<=0 or after.failed:return []
    prev=earned_ids(turns)
    loss=max(0,before.usable_propellant()-after.usable_propellant())/max(before.usable_propellant(),1e-9)
    avg=max(0,after.total_energy()-before.total_energy())*3.6e6/dt
    balanced=all((b.E_heat-a.E_heat)-(b.E_cool-a.E_cool)<=max(1.,1e-4*(b.E_heat-a.E_heat))
                 for a,b in ((before.fuel,after.fuel),(before.oxidizer,after.oxidizer)))
    result=[]
    if dt>=21600-1e-6 and balanced:result.append("balance")
    if dt>=86400-1e-6 and avg<=.5*before.power_budget+1e-8 and loss<=.005:result.append("economy")
    if dt>=21600-1e-6 and not before.contingency_active() and after.attitude in ("shade","deep_shade") and loss<=.001:result.append("shade")
    if before.power_failure_day is not None and before.time/86400>=before.power_failure_day and dt>=21600-1e-6 and loss<=.005:result.append("fault")
    if before.contingency_active() and after.contingency_mode in ("shade","sun_track") and dt>=3600-1e-6:result.append("anomaly")
    return [i for i in result if i not in prev]

def refuel_earned(before,after,turns):
    if after.time<=before.time:return []
    result=[]; prev=earned_ids(turns)
    ready=all(after.lines[r].T-after.tanks["donor_"+r].T<=LINE_MARGIN+1e-8 for r in after.lines)
    if ready and after.first_transfer_conditioned is not False:result.append("chill")
    delivered=after.delivered-before.delivered
    if after.first_transfer_conditioned is True and delivered>=5:result.append("deliver")
    if after.first_transfer_conditioned is True and delivered>=10 and after.vented-before.vented<=.05:result.append("gentle")
    return [i for i in result if i not in prev]
