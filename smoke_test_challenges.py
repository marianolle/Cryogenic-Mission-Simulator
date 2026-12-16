"""Mission achievements appear in the command journal after a real flight step."""
import os,tempfile
from streamlit.testing.v1 import AppTest
with tempfile.TemporaryDirectory() as d:
    os.environ["CRYOGENIC_SAVE_PATH"]=d+"/campaign.json"
    a=AppTest.from_file("app.py",default_timeout=120).run()
    a.button(key="brief_mars").click().run()
    next(b for b in a.button if b.label=="Launch Mission").click().run()
    assert not a.exception,a.exception
    # Native controls are still available; set the same settings as a module patch.
    a.radio(key="flight_attitude").set_value("shade").run()
    m=a.session_state["active_mission"]
    assert m.time==0
    a.slider(key="mission_power_allocation").set_value(round(100*m.recommended_power_fraction())).run()
    next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("1 day").run()
    next(b for b in a.button if b.label=="Advance Mission").click().run()
    assert not a.exception,a.exception
    turn=a.session_state["flight_turns"][-1]
    assert "shade" in turn["Achievements"],turn
    print("Mission challenge awarded after the actual flight step:",turn["Achievements"])
