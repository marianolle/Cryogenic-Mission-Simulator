"""Test new home navigation and controller comparison in Streamlit."""
from streamlit.testing.v1 import AppTest
a=AppTest.from_file("app.py",default_timeout=120).run()
a.button(key="home_launch_12").click().run()
assert not a.exception,a.exception
next(s for s in a.slider if s.label=="Mission duration [days]").set_value(5)
next(b for b in a.button if b.label=="Run controller comparison").click().run()
assert not a.exception,a.exception
assert "mpc_result" in a.session_state
assert len(a.get("plotly_chart"))==13
print("Model predictive control UI passed")
