"""Independent balance and regression checks: python -m unittest test_refrigeration."""
import unittest
from dataclasses import replace
import numpy as np
from CoolProp.CoolProp import PropsSI
from baseline import V_tank,fill
from mission_engine import CryogenicTank
from refrigeration_model import CycleDesign,default_jt,safe_cycle,simulate_storage,pressure_sweep


class RefrigerationTests(unittest.TestCase):
    def test_cycles(self):
        for fluid in ("Oxygen","Hydrogen","Methane"):
            cold=CryogenicTank(fluid,V_tank,fill).T
            for design in (CycleDesign(),default_jt(fluid)):
                with self.subTest(fluid=fluid,cycle=design.cycle):
                    r=safe_cycle(design,cold,311)
                    self.assertTrue(r["feasible"],r["reason"])
                    self.assertGreater(r["cop"],0)
                    self.assertLess(r["cop"],r["carnot"])
                    self.assertLess(r["energy_error"],1e-5)
                    self.assertGreaterEqual(r["entropy_generation"],0)
                    self.assertGreaterEqual(r["recup_entropy"],0)
                    self.assertGreater(r["pinch"],0)
                    points={p["name"]:p for p in r["states"]}
                    self.assertAlmostEqual(r["q_cold"],points["Cold exchanger outlet"]["h"]-
                        points["JT valve outlet" if design.cycle=="Joule–Thomson" else "Turbine outlet"]["h"])
                    if design.cycle=="Joule–Thomson":
                        self.assertAlmostEqual(points["Expansion inlet"]["h"],points["JT valve outlet"]["h"])
                        self.assertGreater(r["w_precool"],0)
                    else:
                        self.assertGreater(r["w_turbine"],0)
                    for p in r["states"]:
                        self.assertAlmostEqual(p["s"],PropsSI("S","P",p["P"],"H",p["h"],design.refrigerant),places=4)

    def test_infeasible(self):
        cold=CryogenicTank("Hydrogen",V_tank,fill).T
        self.assertFalse(safe_cycle(replace(CycleDesign(),refrigerant="Nitrogen"),cold,311)["feasible"])
        self.assertFalse(safe_cycle(replace(CycleDesign(),pressure_ratio=1.01,recuperator_eff=.5),cold,311)["feasible"])
        r=pressure_sweep(CycleDesign(),cold,311,[1.2,4,8])
        self.assertTrue(any(x["feasible"] for x in r))

    def test_storage(self):
        for fluid in ("Oxygen","Hydrogen","Methane"):
            for design in (None,CycleDesign(),default_jt(fluid)):
                with self.subTest(fluid=fluid,cycle=design):
                    r=simulate_storage(fluid,design,12.112,500,3)
                    h=r["history"]
                    self.assertLess(r["energy_error"],1e-3)
                    self.assertLess(r["mass_error"],1e-7)
                    self.assertLess(r["volume_error"],1e-7)
                    self.assertGreaterEqual(r["min_entropy"],-1e-8)
                    self.assertTrue(np.all(h["power_W"]<=500+1e-8))
                    self.assertTrue(np.all(h["cooling_W"]<=12.112+1e-8))
                    self.assertTrue(np.all(h["pressure_kPa"]<=250.001))
        r=simulate_storage("Oxygen",CycleDesign(),12.112,500,30)
        self.assertAlmostEqual(r["history"]["retained_pct"][-1],100,places=5)
        self.assertAlmostEqual(r["history"]["vented_kg"][-1],0,places=6)

if __name__=="__main__":
    unittest.main()
