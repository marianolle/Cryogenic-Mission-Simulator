"""Advanced mission attainability, lunar boundaries and refueling verification."""
import unittest
from baseline import q_MLI
from mission_engine import SpacecraftMission
from mission_scenarios import ADVANCED_MISSIONS, REFUEL, LUNAR
from mission_lab import calculate_score
from refueling_model import RefuelingMission, POWER_LIMIT, ENERGY_LIMIT, LINE_MARGIN


class MissionTests(unittest.TestCase):
    def test_storage_challenges(self):
        for name,p in ADVANCED_MISSIONS.items():
            if name==REFUEL: continue
            with self.subTest(mission=name):
                q=.8;volume=p["volume"]*(1-.2*max(0,1-q/q_MLI))
                m=SpacecraftMission(propellant_system=p["system"],total_volume=volume,
                    duration_days=p["duration"],power_budget=p["power"],energy_budget_kwh=p["energy"],
                    environment=p["environment"],heat_flux=q,power_failure_day=p.get("power_failure_day"),
                    power_remaining_fraction=p.get("power_remaining_fraction",1))
                m.advance(p["duration"],.5,True,dt=p["dt"])
                self.assertTrue(calculate_score(m,p["target"],p["mass_target"])["success"])
                s=m.summary()
                self.assertLess(s["mass_error"],1e-6)
                self.assertLess(s["energy_error"],.001)
                self.assertLess(s["volume_error"],1e-8)
                self.assertTrue(s["second_law"])

    def test_lunar_boundary(self):
        m=SpacecraftMission(propellant_system="Methalox",duration_days=31,
                            environment="Lunar day/night",power_budget=600)
        m.advance(14.75,.5,True,dt=24000)
        self.assertAlmostEqual(m.time/86400,14.75)
        self.assertAlmostEqual(m.available_power(),240)
        self.assertEqual(m.heat_multiplier(),.4)
        m.advance(14.75,.5,True,dt=24000)
        self.assertAlmostEqual(m.available_power(),600)
        self.assertEqual(m.heat_multiplier(),1.6)

    def check_refuel(self,m):
        self.assertLess(m.mass_error,1e-6)
        self.assertLess(m.energy_error,.01)
        self.assertLess(max(t.energy_error for t in m.tanks.values()),.01)
        self.assertLess(max(t.volume_error for t in m.tanks.values()),1e-7)
        self.assertLessEqual(m.energy,ENERGY_LIMIT+1e-8)
        self.assertLessEqual(max(x["total_power_W"] for x in m.history),POWER_LIMIT+1e-7)
        self.assertLessEqual(m.peak_pressure,250000+1e-3)
        for k,t in m.tanks.items():
            self.assertGreaterEqual(t.fill,.15-1e-6)
            self.assertLessEqual(t.fill,.8+1e-6)

    def test_refueling_success_and_conditioning(self):
        for system,pre in (("Methalox",30),("Hydrolox",120)):
            m=RefuelingMission(system)
            m.advance(pre,"Precondition lines",line_fraction=1)
            self.assertEqual(m.transferred,0)
            self.assertTrue(all(m.lines[r].T-m.tanks["donor_"+r].T<=LINE_MARGIN for r in m.lines))
            m.advance(90,"Transfer propellant",rate=.15,line_fraction=.8)
            m.advance(240,"Hold / storage")
            self.check_refuel(m)
            self.assertTrue(m.success)
        warm=RefuelingMission("Methalox")
        warm.advance(90,"Transfer propellant",rate=.15,line_fraction=.8)
        warm.advance(240,"Hold / storage")
        self.check_refuel(warm)
        self.assertFalse(warm.first_transfer_conditioned)
        self.assertFalse(warm.success)

    def test_transfer_capacity(self):
        m=RefuelingMission("Methalox")
        m.advance(240,"Transfer propellant",rate=.25,line_fraction=0)
        self.check_refuel(m)
        self.assertTrue(m.completed)
        self.assertGreater(m.transferred,0)
        self.assertLess(m.history[-1]["flow_kg_s"],.001)


if __name__=="__main__":
    unittest.main(verbosity=2)
