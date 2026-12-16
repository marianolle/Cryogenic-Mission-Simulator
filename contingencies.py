"""Illustrative temporary orientation/thermal fault options (not hardware specifications)."""
import random

MODES={"uncontrolled":(1.6,.75),"shade":(1.10,.60),"sun_track":(1.6,1.0)}
def make_contingency(duration, seed=None):
    # A reproducible schedule for a supplied seed; onset is undisclosed during play.
    r=random.Random(seed)
    start=round(duration*r.uniform(.25,.70),4)
    end=min(duration,start+min(3.,duration*.12))
    return (start,end)

def active_at(window,day):
    return bool(window and window[0]-1e-10<=day<window[1]-1e-10)

def factors(window,day,mode):
    return MODES[mode] if active_at(window,day) else (1.,1.)

def next_boundary(window,day):
    return next((b for b in window or () if b>day+1e-9),None)

# Routine orientation options, illustrative heat-load / available-power ratios.
ATTITUDES={"nominal":(1.,1.),"shade":(.72,.65),"deep_shade":(.48,.40)}
def attitude_factors(attitude):
    return ATTITUDES[attitude]
