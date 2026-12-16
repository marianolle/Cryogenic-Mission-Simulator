"""Exercise navigation and user inputs with Streamlit's test runner."""
from streamlit.testing.v1 import AppTest

a = AppTest.from_file("app.py",default_timeout=120).run()
assert not a.exception
a.button(key="home_launch_08").click().run()
assert a.sidebar.radio[0].value=="Advanced Thermal Management Laboratory"
assert not a.exception, a.exception
for fluid in ("Oxygen","Hydrogen","Methane"):
    a.selectbox(key="thermal_fluid").set_value(fluid).run()
    assert not a.exception,a.exception
    next(b for b in a.button if b.label=="Run thermal simulation").click().run()
    assert not a.exception,a.exception
    assert len(a.get("plotly_chart"))==9
    print(fluid,"transient and sweep OK",flush=True)
next(s for s in a.slider if s.label=="Reflective shield layers").set_value(80).run()
assert not a.exception,a.exception
next(b for b in a.button if b.label=="Compare transient insulation designs").click().run()
assert not a.exception,a.exception
assert any(m.label=="Additional liquid retained" for m in a.metric)
print("All thermal interactions OK")
