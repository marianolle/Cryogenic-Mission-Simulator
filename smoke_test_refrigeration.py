"""Streamlit UI smoke tests for refrigeration laboratory."""
from streamlit.testing.v1 import AppTest

a=AppTest.from_file("app.py",default_timeout=180).run()
assert not a.exception
a.button(key="home_launch_09").click().run()
assert not a.exception
for fluid in ("Oxygen","Hydrogen","Methane"):
    a.selectbox(key="refrig_fluid").set_value(fluid).run()
    assert not a.exception,a.exception
    a.radio(key="refrig_states").set_value("Joule–Thomson").run()
    assert not a.exception,a.exception
    print(fluid,"cycle comparison and diagrams OK",flush=True)
a.selectbox(key="refrig_fluid").set_value("Oxygen").run()
a.button(key="refrig_sweep_run").click().run()
assert not a.exception,a.exception
assert any("Best sampled" in s.value for s in a.success)
next(b for b in a.button if b.label=="Run ZBO storage comparison").click().run()
assert not a.exception,a.exception
assert len(a.get("plotly_chart"))>=11
print("Storage and pressure sweep OK",flush=True)
