"""App-level orientation and prediction controls use the original mission solver."""
import os,tempfile
from streamlit.testing.v1 import AppTest
from gameplay import PREDICTIONS
with tempfile.TemporaryDirectory() as d:
    os.environ["CRYOGENIC_SAVE_PATH"]=d+"/campaign.json"
    app=AppTest.from_file("app.py",default_timeout=120).run()
    app.button(key="brief_mars").click().run()
    next(b for b in app.button if b.label=="Launch Mission").click().run()
    assert not app.exception,app.exception
    app.radio(key="flight_attitude").set_value("shade").run()
    app.selectbox(key="flight_prediction").set_value(PREDICTIONS[1]).run()
    assert app.session_state["active_mission"].time==0
    next(s for s in app.selectbox if s.label=="Simulation advancement interval").set_value("1 day").run()
    next(b for b in app.button if b.label=="Advance Mission").click().run()
    assert not app.exception,app.exception
    m=app.session_state["active_mission"];t=app.session_state["flight_turns"][-1]
    assert m.attitude=="shade" and m.time==86400
    assert t["Orientation"]=="shade" and t["Prediction correct"] is not None
    assert all(row["step_power_limit"]<=m.power_budget+1e-8 for row in m.history)
    print("Orientation applied to real mission; forecast prediction scored after flight")
