"""Confirm that switching display modes never resets or advances mission state."""
import os,tempfile
from streamlit.testing.v1 import AppTest

with tempfile.TemporaryDirectory() as d:
    os.environ["CRYOGENIC_SAVE_PATH"]=d+"/campaign.json"
    app=AppTest.from_file("app.py",default_timeout=120).run()
    app.button(key="brief_mars").click().run()
    next(b for b in app.button if b.label=="Launch Mission").click().run()
    assert not app.exception,app.exception
    initial=app.session_state["active_mission"].summary()
    assert app.toggle(key="flight_details").value is False
    app.toggle(key="flight_details").set_value(True).run()
    assert not app.exception,app.exception
    assert app.session_state["active_mission"].summary()==initial
    app.slider(key="flight_cooling_cap").set_value(50).run()
    app.toggle(key="flight_details").set_value(False).run()
    assert app.slider(key="flight_cooling_cap").value==50
    assert app.session_state["active_mission"].summary()==initial
    next(s for s in app.selectbox if s.label=="Simulation advancement interval").set_value("1 day").run()
    next(b for b in app.button if b.label=="Advance Mission").click().run()
    assert not app.exception,app.exception
    assert app.session_state["active_mission"].time==86400
    assert app.session_state["flight_turns"][-1]["Cooling cap (%)"]==50
print("Cockpit mode, engineering switch, command state and solver advancement passed")
