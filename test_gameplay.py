"""Verify checkpoint scheduling and the new electrical command constraint."""
import unittest
from mission_engine import SpacecraftMission
from mission_scenarios import MARS,LUNAR,DEEP,REFUEL
from gameplay import (checkpoints,next_checkpoint,bounded_interval,reached_checkpoints,
                      PREDICTIONS,prediction_result,energy_pace,storage_awards,refuel_forecast)
from refueling_model import RefuelingMission
from flight_ui import forecast_commands


class GameplayTests(unittest.TestCase):
    def test_checkpoints(self):
        self.assertEqual(next_checkpoint(MARS,180,0)[0],30)
        self.assertEqual(bounded_interval(MARS,180,0,180),30)
        self.assertEqual(bounded_interval(MARS,180,30,180),60)
        self.assertEqual(bounded_interval(MARS,180,0,180,False),180)
        self.assertEqual(next_checkpoint(DEEP,180,30)[0],60)
        self.assertEqual(bounded_interval(LUNAR,90,14.75,90),14.75)
        self.assertEqual(bounded_interval(REFUEL,240,30,90),90)
        self.assertEqual(bounded_interval(REFUEL,240,0,240),30)
        self.assertEqual(len(reached_checkpoints(MARS,180,0,95)),2)
        self.assertEqual(len(checkpoints(LUNAR,90)),7)

    def test_power_command(self):
        def model():
            return SpacecraftMission(propellant_system="Methalox",duration_days=30,
                                     power_budget=600,energy_budget_kwh=300)
        full,eco,standby=model(),model(),model()
        for m,c in ((full,1),(eco,.1),(standby,0)):
            m.advance(5,.5,True,dt=3600,cooler_power_fraction=c)
            self.assertLessEqual(m.peak_power,600*c+1e-6)
            self.assertEqual(m.power_budget,600)
            self.assertLess(m.summary()["mass_error"],1e-6)
            self.assertLess(m.summary()["energy_error"],.001)
            self.assertLess(m.summary()["volume_error"],1e-8)
        self.assertEqual(standby.total_energy(),0)
        self.assertLess(eco.total_energy(),full.total_energy())
        self.assertLess(standby.usable_propellant(),full.usable_propellant())
        self.assertEqual(standby.history[-1]["available_power"],600)
        self.assertEqual(standby.history[-1]["cooler_power_fraction"],0)
        self.assertGreater(energy_pace(full),full.total_energy())
        with self.assertRaises(ValueError):model().advance(1,.5,cooler_power_fraction=1.1)

    def test_fault_respects_cap(self):
        m=SpacecraftMission(propellant_system="Hydrolox",duration_days=4,power_budget=600,
                            power_failure_day=1,power_remaining_fraction=.4)
        m.advance(2,.5,True,dt=3600,cooler_power_fraction=.5)
        for previous,current in zip(m.history,m.history[1:]):
            self.assertLessEqual(current["total_power"],previous["available_power"]*.5+1e-6)

    def test_predicted_consequences(self):
        self.assertIsNone(prediction_result(PREDICTIONS[0],100,99))
        self.assertEqual(prediction_result(PREDICTIONS[1],100,99.95),(True,PREDICTIONS[1]))
        self.assertEqual(prediction_result(PREDICTIONS[1],100,99),(False,PREDICTIONS[2]))
        m=SpacecraftMission(propellant_system="Methalox",duration_days=5,power_budget=600)
        before=m.summary()
        a,b=forecast_commands(m,.5,False,3600,cooler_power_fraction=0)
        self.assertEqual(a["Energy used [kWh]"],0)
        self.assertGreater(b["Energy used [kWh]"],0)
        self.assertEqual(before,m.summary())
        self.assertEqual(storage_awards(m,False),[])
        r=RefuelingMission("Methalox")
        result=refuel_forecast(r,30,"Precondition lines",.1,1)
        self.assertEqual(result["Preview minutes"],15)
        self.assertGreater(result["Energy (kWh)"],0)
        self.assertEqual(r.time,0)
        self.assertEqual(r.energy,0)


if __name__=="__main__":
    unittest.main()
