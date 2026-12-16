"""Playback contains model records, and validated commands are one-shot."""
import unittest
import json
import numpy as np
from unittest.mock import patch
from flight_playback import sample_window, storage_frames, refuel_frames
from mission_engine import SpacecraftMission
from refueling_model import RefuelingMission
from immersive_console import _render, validated_event

class PlaybackTests(unittest.TestCase):
    def test_sampling(self):
        h=[{"day":float(i)} for i in range(300)]
        out=sample_window(h,"day",10,limit=17)
        self.assertEqual((out[0],out[-1],len(out)),(h[10],h[-1],17))
        self.assertTrue(all(r in h for r in out))

    def test_storage_matches_model(self):
        m=SpacecraftMission(duration_days=2,propellant_system="Methalox")
        m.advance(.25,.5,dt=1800,cooler_power_fraction=0)
        frames=storage_frames(m,0)
        self.assertGreater(len(frames),1)
        last=frames[-1];self.assertEqual(last["time"],m.time/86400)
        self.assertEqual(last["reserve"],m.usable_propellant())
        self.assertEqual(last["tanks"][0]["pressure"],m.fuel.P/1000)
        self.assertEqual(last["tanks"][0]["vapor"],m.fuel.m_vapor)
        self.assertEqual(last["energy"],m.total_energy())
        self.assertEqual(frames[0]["time"],0)
        # Solver booleans can be NumPy scalars; Streamlit requires JSON-native values.
        m.history[-1]["fuel_valve"]=np.bool_(True)
        self.assertTrue(json.loads(json.dumps(storage_frames(m,0)))[-1]["tanks"][0]["venting"])

    def test_refueling_matches_model(self):
        m=RefuelingMission("Methalox");m.advance(5,"Precondition lines")
        f=refuel_frames(m,0)[-1]
        self.assertEqual(f["time"],5)
        self.assertEqual(f["energy"],m.energy)
        self.assertEqual(f["lines"][0]["temperature"],m.lines["fuel"].T)
        self.assertEqual(f["tanks"][0]["mass"],m.tanks["donor_fuel"].ml)

    def test_direct_command(self):
        e={"context":"run","mode":"storage","id":"new","values":{"cap":50,"split":70,"execute":True,"interval":"short"}}
        state={}
        with patch("immersive_console.st.session_state",state),patch("immersive_console._console",return_value=e):
            self.assertEqual(_render("storage","run",{},{"cap":100,"split":50},{"cap":"c","split":"s"},"test"),"short")
            self.assertEqual((state["c"],state["s"]),(50,70))
            self.assertIsNone(_render("storage","run",{},{"cap":50,"split":70},{"cap":"c","split":"s"},"test"))
        e["values"]["interval"]="invalid"
        self.assertNotIn("execute",validated_event(e,"run","storage",""))
        e["values"]["interval"]="short"
        self.assertEqual(validated_event(e,"other","storage",""),{})

if __name__=="__main__":unittest.main()
