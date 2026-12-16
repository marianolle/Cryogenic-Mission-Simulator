import tempfile
import unittest
from pathlib import Path
from contingencies import make_contingency,factors,next_boundary
from progress_store import read_progress,write_progress
from mission_engine import SpacecraftMission
from mission_lab import calculate_score
from immersive_console import validated_event
from flight_playback import storage_frames

class PolishTests(unittest.TestCase):
    def test_save_best_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"progress.json"
            good={"Mars":{"success":True,"value":90,"detail":"Success","awards":["Test"]}}
            self.assertEqual(read_progress(p),({},None))
            self.assertIsNone(write_progress(good,p))
            self.assertIsNone(write_progress({"Mars":{"success":False,"value":99,"detail":"Fail"}},p))
            self.assertEqual(read_progress(p)[0],good)
            p.write_text("not JSON")
            self.assertTrue(write_progress(good,p))
            self.assertEqual(p.read_text(),"not JSON")
    def test_reproducible_window(self):
        w=make_contingency(90,42)
        self.assertEqual(w,make_contingency(90,42))
        self.assertTrue(0<w[0]<w[1]<90)
        self.assertEqual(next_boundary(w,0),w[0])
        self.assertEqual(factors(w,w[0],"shade"),(1.10,.60))
        self.assertEqual(factors(w,w[1],"shade"),(1.,1.))
    def test_actual_tradeoff_and_boundaries(self):
        m=SpacecraftMission(propellant_system="Methalox",duration_days=4,power_budget=500,contingency_window=(1.,2.))
        m.advance(1,.5,dt=7200)
        self.assertTrue(m.contingency_active())
        self.assertAlmostEqual(m.heat_multiplier(),1.6)
        self.assertAlmostEqual(m.available_power(),375)
        m.contingency_mode="shade"
        self.assertAlmostEqual(m.available_power(),300)
        self.assertAlmostEqual(m.heat_multiplier(),1.10)
        m.advance(2,.5,dt=86400)
        self.assertFalse(m.contingency_active())
        self.assertEqual(m.available_power(),500)
        self.assertTrue(any(r["day"]==2. for r in m.history))
        self.assertTrue(calculate_score(m,80)["power_safe"])
        self.assertTrue(any(f["contingency_active"] for f in storage_frames(m,0)))
    def test_stance_validates(self):
        e={"id":"e","context":"x","mode":"storage","values":{"stance":"shade","cap":50}}
        self.assertEqual(validated_event(e,"x","storage","")["stance"],"shade")
        e["values"]["stance"]=[]
        self.assertNotIn("stance",validated_event(e,"x","storage",""))
if __name__=="__main__":unittest.main()
