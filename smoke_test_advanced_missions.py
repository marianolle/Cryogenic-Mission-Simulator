"""Test requested mission selection, lunar mission advancement and refueling UI."""
import os,tempfile
_test_save=tempfile.TemporaryDirectory()
os.environ["CRYOGENIC_SAVE_PATH"]=_test_save.name+"/campaign.json"
from streamlit.testing.v1 import AppTest
from mission_scenarios import MARS,LUNAR,REFUEL,DEEP
a=AppTest.from_file("app.py",default_timeout=120).run()
a.sidebar.radio[0].set_value("Mission Mode").run()
for name in (MARS,LUNAR,DEEP,REFUEL):
    a.selectbox(key="mission_selection").set_value(name).run()
    assert not a.exception,a.exception
next(b for b in a.button if b.label=="Launch Refueling Mission").click().run()
assert not a.exception,a.exception
next(b for b in a.button if b.label=="Execute Refueling Command").click().run()
assert not a.exception,a.exception
assert a.session_state["refuel_mission"].time==1800
a.radio(key="refuel_action").set_value("Transfer propellant").run()
next(s for s in a.selectbox if s.label=="Command duration").set_value("90 minutes").run()
next(b for b in a.button if b.label=="Execute Refueling Command").click().run()
assert not a.exception,a.exception
assert a.session_state["refuel_mission"].first_transfer_conditioned
assert a.session_state["refuel_mission"].delivered>500
a.toggle(key="flight_details").set_value(True).run()
a.button(key="refuel_reset").click().run()
assert not a.exception,a.exception
a.selectbox(key="mission_selection").set_value(LUNAR).run()
next(b for b in a.button if b.label=="Launch Mission").click().run()
assert not a.exception,a.exception
a.checkbox(key="mission_automatic").set_value(True).run()
next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("Until next lunar phase").run()
next(b for b in a.button if b.label=="Advance Mission").click().run()
assert not a.exception,a.exception
assert abs(a.session_state["active_mission"].time/86400-14.75)<1e-6
print("Advanced missions UI tests passed")
