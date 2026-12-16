"""Achievements depend on committed physics; no awards for UI-only actions."""
import copy
import unittest
from mission_engine import SpacecraftMission
from refueling_model import RefuelingMission
from mission_challenges import storage_tasks,storage_earned,refuel_earned,refuel_tasks

class ChallengeTests(unittest.TestCase):
    def test_real_balance_and_no_double_award(self):
        before=SpacecraftMission(propellant_system="Methalox",duration_days=3,power_budget=1000)
        after=copy.deepcopy(before);after.attitude="shade"
        after.advance(1,.5,automatic=True,dt=3600)
        got=storage_earned(before,after,[])
        self.assertIn("balance",got);self.assertIn("shade",got);self.assertIn("economy",got)
        self.assertEqual(storage_earned(before,after,[{"Achievements":got}]),[])
        self.assertEqual(storage_earned(before,before,[]),[])
    def test_uncooled_interval_not_balanced_and_fault_locked(self):
        before=SpacecraftMission(propellant_system="Methalox",duration_days=3,power_budget=1000,power_failure_day=1)
        after=copy.deepcopy(before);after.advance(.25,.5,dt=3600,cooler_power_fraction=0)
        self.assertNotIn("balance",storage_earned(before,after,[]))
        self.assertTrue(next(t for t in storage_tasks(before,[]) if t["id"]=="fault")["locked"])
    def test_refuel_conditioning_from_model(self):
        before=RefuelingMission("Methalox")
        after=copy.deepcopy(before)
        self.assertEqual(refuel_earned(before,before,[]),[])
        after.advance(30,"Precondition lines",.05,1.)
        got=refuel_earned(before,after,[])
        self.assertIn("chill",got);self.assertNotIn("deliver",got)
        self.assertTrue(next(t for t in refuel_tasks([{"Achievements":got}]) if t["id"]=="chill")["earned"])
if __name__=="__main__":unittest.main()
