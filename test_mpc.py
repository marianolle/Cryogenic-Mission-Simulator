"""MPC physical regression, prediction, constraints and depletion checks."""
import unittest
from dataclasses import replace
import numpy as np
from mpc_model import MPCConfig, compare, run_strategy, STRATEGIES
from mission_engine import SpacecraftMission


class MPCTests(unittest.TestCase):
    def checks(self,c,h,s):
        self.assertTrue((h.total_electrical_W<=h.available_W+1e-7).all())
        self.assertTrue((s.peak_pressure_kPa<=250+1e-6).all())
        self.assertTrue((s.retention_pct>=-1e-7).all())
        self.assertTrue((s.retention_pct<=100+1e-6).all())
        self.assertTrue(s.second_law.all())
        self.assertLess(s.mass_error_kg.max(),1e-7)
        self.assertLess(s.energy_error_J.max(),1e-4)
        self.assertLess(s.volume_error_m3.max(),1e-8)
        if c.budget is not None:
            self.assertTrue((s.energy_kWh<=c.budget+1e-7).all())

    def test_regression(self):
        for system in ("Hydrolox","Methalox"):
            c=MPCConfig(system=system,days=8,environment="Constant",outage_day=3.25,budget=55)
            for i in (0,1):
                _,s,_=run_strategy(c,STRATEGIES[i])
                m=SpacecraftMission(propellant_system=system,total_volume=c.volume,fill_fraction=c.fill,
                    duration_days=c.days,power_budget=c.power,efficiency=c.efficiency,
                    environment=c.environment,energy_budget_kwh=c.budget,
                    power_failure_day=c.outage_day,power_remaining_fraction=c.outage_fraction)
                m.advance(c.days,c.fixed_fraction,i==1,dt=c.dt_hours*3600)
                self.assertAlmostEqual(s["retention_pct"],m.usable_retention(),places=4)
                self.assertAlmostEqual(s["energy_kWh"],m.total_energy(),places=4)

    def test_mpc_and_prediction(self):
        for system in ("Hydrolox","Methalox"):
            c=MPCConfig(system=system,days=6,power=400,outage_day=2.3,budget=30)
            h,s,d=compare(c)
            self.checks(c,h,s)
            self.assertEqual(len(d),6)
            self.assertTrue((d.objective<=d.worst_objective+1e-12).all())
            self.assertTrue((d.candidates>1).all())
            self.assertAlmostEqual(d.predicted_retention_pct.iloc[-1],s.retention_pct.iloc[-1],places=4)
            actual=h[h.strategy==STRATEGIES[2]]
            prior=actual[actual.day<=d.day.iloc[-1]+1e-9].iloc[-1]
            self.assertAlmostEqual(d.predicted_energy_kWh.iloc[-1],s.energy_kWh.iloc[-1]-prior.energy_kWh,places=4)

    def test_power_and_depletion(self):
        c=MPCConfig(days=60,power=0,heat_factor=3)
        h,s,d=compare(c)
        self.checks(c,h,s)
        self.assertFalse(s.completed.any())
        self.assertTrue((s.usable_kg<1e-6).all())
        self.assertTrue((s.stop_day<c.days).all())
        c=replace(c,days=5,power=10000,heat_factor=1,outage_day=99,environment="Constant")
        h,s,d=compare(c)
        self.checks(c,h,s)
        self.assertAlmostEqual(s.retention_pct.iloc[2],100.,places=5)

    def test_forecast(self):
        c=MPCConfig(days=6,environment="Step disturbance",outage_day=3.3)
        h,s,d=compare(replace(c,forecast="Persistence"))
        self.checks(c,h,s)
        self.assertEqual(d.day.iloc[-1],5)


if __name__=="__main__":
    unittest.main(verbosity=2)
