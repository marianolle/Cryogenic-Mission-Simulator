"""Run with python -m unittest test_thermal."""
import unittest
from dataclasses import replace
import numpy as np
from thermal_model import (ThermalDesign, heat_paths, steady_wall, wall_step,
                           simulate_network, layer_sweep)
from mission_engine import CryogenicTank


class ThermalTests(unittest.TestCase):
    def test_path_physics(self):
        d = ThermalDesign()
        for hot, wall in [(300, 90), (100, 100)]:
            p = heat_paths(d, hot, wall)
            self.assertTrue(all(x >= 0 for x in p.values()))
        self.assertEqual(sum(heat_paths(d, 100, 100).values()), 0)
        p = heat_paths(d, 300, 90)
        self.assertLess(heat_paths(replace(d, layers=60),300,90)["radiation"], p["radiation"])
        self.assertLess(heat_paths(replace(d, contact_r=1000),300,90)["supports"], p["supports"])
        self.assertEqual(heat_paths(replace(d,supports=0,penetrations=0),300,90)["supports"],0)
        self.assertEqual(heat_paths(replace(d,supports=0,penetrations=0),300,90)["penetrations"],0)

    def test_wall_balance(self):
        d = ThermalDesign()
        tw = steady_wall(d, 294.4, 90.)
        self.assertGreater(tw,90)
        self.assertAlmostEqual(sum(heat_paths(d,294.4,tw).values()),
                               (tw-90)/d.wall_resistance, places=8)
        for dt in (1.,60.,900.,3600.):
            new,p,q=wall_step(d,294.4,90.,90.,dt)
            self.assertGreater(new,90)
            self.assertLess(new,tw)
            self.assertAlmostEqual(d.wall_capacity*(new-90),(sum(p.values())-q)*dt,places=5)

    def test_network_all_fluids(self):
        for f in ("Oxygen","Hydrogen","Methane"):
            for power in (0.,100.,2000.):
                with self.subTest(fluid=f,power=power):
                    r=simulate_network(ThermalDesign(),fluid=f,days=2,power=power)
                    h=r["history"]
                    self.assertLess(r["combined_energy_error"],0.01)
                    self.assertLess(r["fluid_energy_error"],0.001)
                    self.assertLess(r["mass_error"],1e-7)
                    self.assertLess(r["volume_error"],1e-7)
                    self.assertLess(r["wall_step_error"],1e-5)
                    self.assertTrue(r["second_law"])
                    self.assertTrue(np.all(h["cooling_W"]<=h["fluid_W"]+1e-8))
                    self.assertTrue(np.all(h["electrical_W"]<=power+1e-8))
                    self.assertTrue(np.all(h["pressure_kPa"]<=250.0001))
                    if power==2000:
                        self.assertAlmostEqual(h["liquid_retained_pct"][-1],100.,places=5)
                        self.assertAlmostEqual(h["vented_kg"][-1],0.)

    def test_baseline_matches_original_engine(self):
        d=ThermalDesign()
        r=simulate_network(d,fluid="Oxygen",days=1,power=80.,model="baseline")
        tank=CryogenicTank("Oxygen",d.volume,0.8)
        for _ in range(96):
            tank.step(900.,tank.Q_baseline,80.)
        self.assertAlmostEqual(r["history"]["liquid_kg"][-1],tank.m_liquid,places=7)
        self.assertAlmostEqual(r["history"]["energy_kWh"][-1],tank.E_elec/3.6e6,places=7)

    def test_depletion_and_resolution(self):
        d=replace(ThermalDesign(),layers=0,emissivity=.3,spacer_k=.002)
        r=simulate_network(d,fluid="Hydrogen",days=5,dt=900,power=0.)
        self.assertTrue(r["depleted"])
        self.assertLess(r["stop_day"],5)
        self.assertLess(r["combined_energy_error"],0.01)
        self.assertAlmostEqual(r["history"]["liquid_kg"][-1],0.,places=5)
        a=simulate_network(ThermalDesign(),fluid="Hydrogen",days=3,dt=900)
        b=simulate_network(ThermalDesign(),fluid="Hydrogen",days=3,dt=450)
        self.assertLess(abs(a["history"]["liquid_kg"][-1]-b["history"]["liquid_kg"][-1]),0.2)

    def test_layer_sweep(self):
        r=layer_sweep(ThermalDesign(),"Oxygen",294.4,[0,10,30,80])
        self.assertTrue(np.all(np.diff([x["heat_W"] for x in r])<0))
        self.assertTrue(np.all(np.diff([x["insulation_kg"] for x in r])>0))


if __name__=="__main__":
    unittest.main()
