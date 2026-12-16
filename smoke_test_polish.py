"""App-level challenge and persistence tests using a temporary save location."""
import os,tempfile
from streamlit.testing.v1 import AppTest
from progress_store import read_progress,write_progress
from mission_scenarios import MARS

with tempfile.TemporaryDirectory() as d:
    os.environ["CRYOGENIC_SAVE_PATH"]=d+"/campaign.json"
    record={MARS:{"success":True,"value":91,"detail":"Previous successful flight","awards":[]}}
    assert write_progress(record) is None
    a=AppTest.from_file("app.py",default_timeout=120).run()
    assert a.session_state["flight_records"][MARS]["success"]
    a.button(key="brief_mars").click().run()
    next(c for c in a.checkbox if c.label.startswith("Challenge mode")).set_value(True).run()
    next(b for b in a.button if b.label=="Launch Mission").click().run()
    assert not a.exception,a.exception
    m=a.session_state["active_mission"]
    start,end=m.contingency_window
    a.checkbox(key="flight_guided").set_value(False).run()
    next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("Until mission end").run()
    next(b for b in a.button if b.label=="Advance Mission").click().run()
    assert not a.exception,a.exception
    m=a.session_state["active_mission"]
    assert abs(m.time/86400-start)<1e-7 and m.contingency_active()
    a.radio(key="flight_stance").set_value("shade").run()
    next(s for s in a.selectbox if s.label=="Simulation advancement interval").set_value("Until mission end").run()
    next(b for b in a.button if b.label=="Advance Mission").click().run()
    assert not a.exception,a.exception
    m=a.session_state["active_mission"]
    assert abs(m.time/86400-end)<1e-7 and not m.contingency_active()
    assert a.session_state["flight_turns"][-1]["Anomaly response"]=="shade"
    assert any(row["contingency_mode"]=="shade" for row in m.history)
    assert read_progress()[0][MARS]["value"]==91
print("Local save restored and challenge command paused at onset/clearance")
