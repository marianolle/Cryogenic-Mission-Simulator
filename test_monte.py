"""Monte Carlo sampling, physical regression, event and sensitivity tests."""
import unittest
from dataclasses import replace
import numpy as np
from monte_model import (MonteConfig,run_monte,sample_inputs,design_bounds,nominal_inputs,
                         simulate_batch,sensitivity,tornado,wilson,INPUTS)
from mission_engine import SpacecraftMission


class MonteTests(unittest.TestCase):
    def test_sampling_reproducibility(self):
        for dist in ("Uniform","Triangular"):
            c=MonteConfig(distribution=dist)
            a=sample_inputs(c,10000);b=sample_inputs(c,10000)
            self.assertTrue(a.equals(b))
            center,lo,hi=design_bounds(c)
            self.assertTrue(np.all(a[list(INPUTS[:-1])].to_numpy()>=lo))
            self.assertTrue(np.all(a[list(INPUTS[:-1])].to_numpy()<=hi))
            self.assertLess(abs(a.outage.mean()-c.outage_probability),.02)

    def test_nominal_matches_original(self):
        configs=[MonteConfig(system="Hydrolox",outage_probability=0),
                 MonteConfig(system="Methalox",automatic=False,fuel_power_fraction=.7,environment="Sinusoidal"),
                 MonteConfig(system="Hydrolox",energy_budget_kwh=150,power_W=900,
                             outage_probability=1,outage_day=7.3,remaining_power=.2)]
        for c in configs:
            with self.subTest(c=c):
                x=nominal_inputs(c); x["outage"]=int(c.outage_probability==1)
                r=simulate_batch(c,x)["results"].iloc[0]
                m=SpacecraftMission(propellant_system=c.system,total_volume=c.total_volume,
                    fill_fraction=c.fill,duration_days=c.days,power_budget=c.power_W,
                    efficiency=c.efficiency,environment=c.environment,energy_budget_kwh=c.energy_budget_kwh,
                    power_failure_day=c.outage_day if x.outage.iloc[0] else None,
                    power_remaining_fraction=c.remaining_power)
                m.advance(c.days,c.fuel_power_fraction,c.automatic,dt=c.dt_hours*3600)
                self.assertAlmostEqual(r.retention_pct,m.usable_retention(),places=4)
                self.assertAlmostEqual(r.energy_kWh,m.total_energy(),places=4)
                self.assertAlmostEqual(r.vented_kg,m.total_vented(),places=4)

    def test_large_ensemble(self):
        c=MonteConfig()
        r=run_monte(c,10000);f=r["results"]
        self.assertEqual(len(f),10000)
        self.assertTrue(np.isfinite(f.select_dtypes("number")).all().all())
        self.assertTrue(((f.retention_pct>=0)&(f.retention_pct<=100)).all())
        self.assertTrue((f.energy_kWh<=f.power_W*c.days*24/1000+1e-8).all())
        self.assertTrue((f.peak_pressure_kPa<=250.001).all())
        self.assertLess(r["energy_error"],.001)
        self.assertLess(r["mass_error"],1e-7)
        self.assertLess(r["volume_error"],1e-7)
        self.assertLess(r["state_energy_error"],.5)
        self.assertEqual(r["history"].day.iloc[-1],c.days)
        self.assertTrue(np.all(np.diff(r["history"].p50)<=1e-7))

    def test_depletion_and_success(self):
        c=MonteConfig(days=90,heat_factor=3,power_W=0)
        r=simulate_batch(c,nominal_inputs(c))
        f=r["results"].iloc[0]
        self.assertEqual(f.depleted,1)
        self.assertEqual(f.success,0)
        self.assertLess(f.stop_day,c.days)
        self.assertLess(f.usable_kg,1e-6)
        self.assertLess(r["energy_error"],.001)
        c=replace(c,days=10,power_W=10000,heat_factor=1,retention_target=100.)
        f=simulate_batch(c,nominal_inputs(c))["results"].iloc[0]
        self.assertAlmostEqual(f.retention_pct,100.,places=7)
        self.assertEqual(f.success,1)
        c=replace(c,mass_target_kg=1e5)
        self.assertEqual(simulate_batch(c,nominal_inputs(c))["results"].iloc[0].success,0)

    def test_sensitivity(self):
        c=MonteConfig(outage_probability=0)
        f=run_monte(c,500)["results"]
        rank=sensitivity(f,"retention_pct")
        self.assertTrue(-1<=rank.rho.dropna().min()<=rank.rho.dropna().max()<=1)
        self.assertTrue(np.isnan(rank[rank.parameter=="outage"].rho.iloc[0]))
        t,base=tornado(c,"retention_pct")
        heat=t[t.parameter=="heat_factor"].iloc[0]
        self.assertGreater(heat.low,base);self.assertLess(heat.high,base)
        lo,hi=wilson(0,100)
        self.assertAlmostEqual(lo,0);self.assertGreater(hi,0)
        self.assertLess(hi,.05)

    def test_paired_policy_and_convergence(self):
        c=MonteConfig()
        x=sample_inputs(c,100)
        a=simulate_batch(c,x)["results"]
        b=simulate_batch(replace(c,automatic=False,fuel_power_fraction=.5),x)["results"]
        self.assertTrue(a[list(INPUTS)].equals(b[list(INPUTS)]))
        self.assertGreater(abs(a.retention_pct-b.retention_pct).mean(),1)
        d=simulate_batch(replace(c,dt_hours=1),x)["results"]
        self.assertLess(abs(a.retention_pct-d.retention_pct).mean(),.5)

if __name__=="__main__": unittest.main()
