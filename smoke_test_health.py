"""Streamlit operations and forecast smoke checks."""
from streamlit.testing.v1 import AppTest
a=AppTest.from_file("app.py",default_timeout=120).run()
a.button(key="home_launch_10").click().run()
assert not a.exception,a.exception
a.button(key="health_toggle").click().run()
assert not a.exception,a.exception
assert a.session_state["health_sim"].day>0
a.button(key="health_toggle").click().run()
assert not a.exception,a.exception
a.selectbox(key="health_inject_type").set_value("Temperature sensor dropout").run()
a.button(key="health_inject").click().run()
a.button(key="health_step").click().run()
assert not a.exception,a.exception
assert a.session_state["health_sim"].monitor.alarm=="Temperature sensor dropout"
a.button(key="health_clear").click().run()
a.button(key="health_day").click().run()
assert not a.exception,a.exception
assert a.session_state["health_sim"].monitor.alarm=="Normal"
a.selectbox(key="health_samples").set_value(20).run()
a.slider(key="health_horizon").set_value(1).run()
a.button(key="health_predict").click().run()
assert not a.exception,a.exception
assert len(a.get("plotly_chart"))==12
a.button(key="health_run_end").click().run()
assert not a.exception,a.exception
assert a.session_state["health_sim"].done
print("Health navigation, live start/pause, manual injection, recovery, forecast and completion passed")
