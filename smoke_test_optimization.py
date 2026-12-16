"""Streamlit navigation, search, objective selection and infeasible case."""
from streamlit.testing.v1 import AppTest
a=AppTest.from_file("app.py",default_timeout=120).run()
a.button(key="home_launch_13").click().run()
assert not a.exception,a.exception
next(s for s in a.selectbox if s.label=="Grid values per variable").set_value(3)
next(b for b in a.button if b.label=="Run design optimization").click().run()
assert not a.exception,a.exception
assert "opt_result" in a.session_state
assert len(a.get("plotly_chart"))==5
a.radio(key="opt_goal").set_value("Minimum electricity").run()
assert not a.exception,a.exception
next(n for n in a.number_input if n.label=="Minimum final usable propellant [kg]").set_value(10000.)
next(b for b in a.button if b.label=="Run design optimization").click().run()
assert not a.exception,a.exception
assert not a.session_state["opt_result"][1][0].feasible.any()
print("Optimization UI tests passed")
