"""Streamlit Monte Carlo controls and both systems."""
from streamlit.testing.v1 import AppTest
a=AppTest.from_file("app.py",default_timeout=120).run()
a.button(key="home_launch_11").click().run()
assert not a.exception
a.selectbox(key="mc_samples").set_value(500).run()
for system in ("Hydrolox","Methalox"):
    a.selectbox(key="mc_system").set_value(system).run()
    next(b for b in a.button if b.label=="Run Monte Carlo analysis").click().run()
    assert not a.exception,a.exception
    assert len(a.get("plotly_chart"))==9
    assert len(a.session_state["mc_latest"][2]["results"])==500
    a.selectbox(key="mc_sens_out").set_value("energy_kWh").run()
    a.selectbox(key="mc_local_out").set_value("usable_kg").run()
    assert not a.exception,a.exception
    a.button(key="mc_compare").click().run()
    assert not a.exception,a.exception
    assert "mc_policy" in a.session_state
    print(system,"Monte Carlo, sensitivity and paired policy comparison OK",flush=True)
print("All Monte Carlo UI tests passed")
