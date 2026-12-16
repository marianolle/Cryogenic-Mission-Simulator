"""Check earned campaign equipment and actual tank-sizing inputs in the app."""
import os,tempfile
_test_save=tempfile.TemporaryDirectory()
os.environ["CRYOGENIC_SAVE_PATH"]=_test_save.name+"/campaign.json"
from streamlit.testing.v1 import AppTest
from mission_scenarios import MARS
a=AppTest.from_file("app.py",default_timeout=120).run()
a.session_state["flight_records"]={MARS:{"success":True,"detail":"Test completed mission","value":95.,"awards":[]}}
a.run()
assert not a.exception,a.exception
assert any(m.label=="Flight rank" and m.value=="Flight engineer" for m in a.metric)
a.button(key="brief_mars").click().run()
assert not a.exception,a.exception
next(b for b in a.button if b.label=="Cruise blanket").click().run()
assert abs(next(n.value for n in a.number_input if n.label=="Insulation heat leak (W/m²)")-.65)<1e-8
next(c for c in a.checkbox if c.label=="Size tanks for the required engine mixture ratio").set_value(False).run()
next(s for s in a.slider if s.label=="Total volume allocated to fuel (%)").set_value(55.).run()
next(b for b in a.button if b.label=="Launch Mission").click().run()
assert not a.exception,a.exception
assert abs(a.session_state["mission_metadata"]["heat_flux"]-.65)<1e-8
m=a.session_state["active_mission"]
assert abs(m.fuel.volume/(m.fuel.volume+m.oxidizer.volume)-.55)<1e-8
print("Campaign equipment and custom loading are applied to the physical model")
