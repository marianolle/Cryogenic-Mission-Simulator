"""Streamlit validation page and interactive controls."""
from streamlit.testing.v1 import AppTest

a=AppTest.from_file("app.py",default_timeout=120).run()
a.sidebar.radio[0].set_value("Experimental Validation").run()
assert not a.exception,a.exception
a.slider(key="ln2_wall_cp").set_value(0.).run()
assert not a.exception,a.exception
a.selectbox(key="ln2_case").set_value(5).run()
assert not a.exception,a.exception
a.selectbox(key="lh2_backend").set_value("ParaHydrogen").run()
assert not a.exception,a.exception
a.multiselect(key="lh2_groups").set_value([]).run()
assert not a.exception,a.exception
a.multiselect(key="lh2_calibration").set_value([29,49,83]).run()
assert not a.exception,a.exception
a.multiselect(key="lh2_calibration").set_value([]).run()
assert not a.exception,a.exception
a.checkbox(key="validation_calibrated").set_value(True).run()
assert not a.exception,a.exception
print("Experimental validation UI tests passed")
