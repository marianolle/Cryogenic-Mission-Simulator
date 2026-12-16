"""Play an actual guided turn, test the power cap and cross a mission boundary."""
import os,tempfile
_test_save=tempfile.TemporaryDirectory()
os.environ["CRYOGENIC_SAVE_PATH"]=_test_save.name+"/campaign.json"
from streamlit.testing.v1 import AppTest
from gameplay import PREDICTIONS

a=AppTest.from_file("app.py",default_timeout=120).run()
a.button(key="brief_mars").click().run()
next(b for b in a.button if b.label=="Enhanced shield").click().run()
next(b for b in a.button if b.label=="Launch Mission").click().run()
assert not a.exception,a.exception
a.button(key="cooling_Standby").click().run()
assert a.slider(key="flight_cooling_cap").value==0
a.selectbox(key="flight_prediction").set_value(PREDICTIONS[2]).run()
next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("1 day").run()
next(b for b in a.button if b.label=="Advance Mission").click().run()
assert not a.exception,a.exception
m=a.session_state["active_mission"]
assert m.total_energy()==0 and m.time==86400
assert len(a.session_state["flight_turns"])==1
assert a.session_state["flight_turns"][0]["Cooling cap (%)"]==0
a.button(key="cooling_Full cooling").click().run()
a.checkbox(key="mission_automatic").set_value(True).run()
next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("Until mission end").run()
next(b for b in a.button if b.label=="Advance Mission").click().run()
assert not a.exception,a.exception
assert abs(a.session_state["active_mission"].time/86400-30)<1e-7
assert "Departure systems check" in a.session_state["flight_feedback"]
assert len(a.session_state["flight_turns"])==2
# Finish under a known valid baseline strategy; no extra physics calls from scoring.
a.checkbox(key="flight_guided").set_value(False).run()
next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("Until mission end").run()
next(b for b in a.button if b.label=="Advance Mission").click().run()
assert not a.exception,a.exception
assert a.session_state["active_mission"].completed
assert a.session_state["flight_records"]
a.button(key="completed_board").click().run()
assert not a.exception,a.exception
assert not a.button(key="brief_mars").disabled
print("Gameplay UI: cap, journal, checkpoint and debrief passed")
