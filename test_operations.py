import unittest,json
from unittest.mock import patch
from mission_engine import SpacecraftMission
from refueling_model import RefuelingMission
from operations import storage_strategies,refuel_strategies,prediction_stats
from mission_scenarios import MARS
from immersive_console import validated_event,_render
from flight_playback import storage_frames

class OperationsTests(unittest.TestCase):
    def test_routine_attitude_changes_actual_solver_and_respects_limit(self):
        from mission_lab import calculate_score
        m=SpacecraftMission(propellant_system="Methalox",duration_days=3,power_budget=500)
        m.attitude="shade"
        self.assertAlmostEqual(m.available_power(),325)
        self.assertAlmostEqual(m.heat_multiplier(),.72)
        m.advance(.25,.5,dt=3600,cooler_power_fraction=.5)
        self.assertAlmostEqual(m.history[-1]["fuel_heat"],.72*m.fuel.Q_baseline)
        self.assertEqual(storage_frames(m,0)[-1]["attitude"],"shade")
        self.assertTrue(calculate_score(m,70)["power_safe"])
    def test_anomaly_overrides_then_restores_routine_orientation(self):
        m=SpacecraftMission(propellant_system="Methalox",duration_days=3,power_budget=500,contingency_window=(1.,2.))
        m.attitude="deep_shade"
        m.advance(1,.5,dt=7200)
        self.assertAlmostEqual(m.available_power(),375)
        m.contingency_mode="shade"
        self.assertAlmostEqual(m.available_power(),300)
        m.advance(1,.5,dt=7200)
        self.assertAlmostEqual(m.available_power(),200)
        self.assertAlmostEqual(m.heat_multiplier(),.48)
    def test_forecast_plans_do_not_change_live_state(self):
        m=SpacecraftMission(propellant_system="Methalox",duration_days=2,power_budget=200)
        summary=m.summary();history=list(m.history)
        d=storage_strategies(m,dict(name=MARS,dt=3600))
        self.assertEqual(len(d),3); self.assertEqual(m.summary(),summary);self.assertEqual(m.history,history)
        self.assertNotEqual(d[0]["energy"],d[-1]["energy"])
        self.assertEqual(json.loads(json.dumps(d)),d)
        r=RefuelingMission("Methalox");rows=refuel_strategies(r)
        self.assertEqual(r.time,0);self.assertEqual(len(rows),3)
        self.assertGreater(rows[2]["reserve"],rows[1]["reserve"])
        json.dumps(rows)
    def test_adapter_forecast_and_prediction(self):
        e=dict(context="x",mode="storage",id="new",values=dict(attitude="shade",prediction="Usable reserve falls",forecast=True,execute=True,interval="short"))
        v=validated_event(e,"x","storage","")
        self.assertTrue(v["forecast"]);self.assertNotIn("execute",v);self.assertEqual(v["attitude"],"shade")
        state={}
        with patch("immersive_console.st.session_state",state),patch("immersive_console._console",return_value=e),patch("immersive_console.st.rerun") as rerun:
            _render("storage","x",{}, {},{"attitude":"att","prediction":"pred"},"test",forecast_fn=lambda:[{"name":"Plan"}],forecast_key="plans")
            self.assertEqual(state["att"],"shade");self.assertEqual(state["plans"]["strategies"],[{"name":"Plan"}]);rerun.assert_called_once()
        self.assertEqual(prediction_stats([{"Prediction correct":False},{"Prediction correct":True}])["streak"],1)

if __name__=="__main__":unittest.main()
