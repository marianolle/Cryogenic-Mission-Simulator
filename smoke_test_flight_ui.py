"""Test the mission-first interface and non-destructive engineering tools."""
import os,tempfile
_test_save=tempfile.TemporaryDirectory()
os.environ["CRYOGENIC_SAVE_PATH"]=_test_save.name+"/campaign.json"
from streamlit.testing.v1 import AppTest
from mission_scenarios import MARS
from flight_ui import forecast_commands

app=AppTest.from_file("app.py",default_timeout=120).run()
app.button(key="brief_mars").click().run()
assert not app.exception,app.exception
assert app.selectbox(key="mission_selection").value==MARS
next(b for b in app.button if b.label=="Launch Mission").click().run()
assert not app.exception,app.exception
live=app.session_state["active_mission"]
before=live.summary()
forecast=forecast_commands(live,.5,False,10800)
assert len(forecast)==2 and live.summary()==before
app.button(key="flight_forecast").click().run()
assert not app.exception,app.exception
assert app.session_state["active_mission"].summary()==before
app.button(key="preview_refrigeration").click().run()
assert not app.exception,app.exception
assert app.selectbox(key="refrig_fluid").value==live.fuel.fluid
app.button(key="return_flight").click().run()
assert not app.exception,app.exception
assert app.session_state["active_mission"].summary()==before
next(b for b in app.button if b.label=="Advance Mission").click().run()
assert not app.exception,app.exception
assert app.session_state["active_mission"].time>0
assert "flight_feedback" in app.session_state
app.button(key="nav_board").click().run()
assert not app.exception,app.exception
assert app.button(key="brief_mars").disabled
assert app.button(key="resume_home")
app.button(key="resume_home").click().run()
assert not app.exception,app.exception
assert app.session_state["active_mission"].time>0
print("Mission-first launch, forecast, workbench handoff, feedback and resume passed")
