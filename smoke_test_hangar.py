"""Verify browser-style assembly commands reach the live mission state."""
import os,tempfile
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

def component(**kwargs):
    parts={s:opts[0]["id"] for s,opts in kwargs["choices"].items()}
    if not kwargs["docking"]:parts.update(shield="maximum",solar="compact",battery="compact")
    else:parts["fuel"]="Hydrolox"
    return dict(context=kwargs["context"],action="launch",parts=parts,surprise=False)

with tempfile.TemporaryDirectory() as d:
    os.environ["CRYOGENIC_SAVE_PATH"]=d+"/campaign.json"
    app=AppTest.from_file("app.py",default_timeout=90).run()
    with patch("hangar._hangar",side_effect=component):
        app.button(key="brief_mars").click().run()
    assert not app.exception,app.exception
    m=app.session_state["active_mission"]
    assert m.system=="Methalox" and m.time==0 and m.power_budget==700
    assert abs(m.energy_budget_kwh-980)<1e-9
    assert app.session_state["mission_metadata"]["heat_flux"]==.5
    # Manual setup still exists; launch of a fresh refueling mission uses the same engine.
    refuel=AppTest.from_file("app.py",default_timeout=90).run()
    with patch("hangar._hangar",side_effect=component):
        refuel.button(key="brief_orbit").click().run()
    assert not refuel.exception,refuel.exception
    assert refuel.session_state["refuel_mission"].system=="Hydrolox"
    assert refuel.session_state["refuel_mission"].time==0
    print("Hangar launches initialize the real engines with selected hardware and zero elapsed time.")
