"""Design search, Pareto dominance, scalar model and feasibility tests."""
import unittest
from dataclasses import replace
import numpy as np
import pandas as pd
from optimization_model import (DesignConfig,search,design_grid,pareto_mask,
    select_design,verify_design,GOALS,OBJECTIVES,tank_design)


class OptimizationTests(unittest.TestCase):
    def test_default_grid(self):
        c=DesignConfig()
        f,r,e=search(c)
        self.assertEqual(len(f),625)
        self.assertTrue(0<f.feasible.sum()<len(f))
        self.assertTrue(0<f.pareto.sum()<=f.feasible.sum())
        self.assertTrue((f.energy_kWh<=f.power_W*c.days*24/1000+1e-7).all())
        self.assertTrue((f.peak_pressure_kPa<=250+1e-6).all())
        self.assertLess(e["mass_error"],1e-7)
        self.assertLess(e["energy_error"],1e-3)
        self.assertLess(e["volume_error"],1e-8)
        self.assertLess(e["state_energy_error"],.5)
        self.assertTrue(np.allclose(f.launch_mass_kg,f.initial_propellant_kg+f.dry_mass_kg))
        self.assertTrue(np.allclose(f.dry_mass_kg,f.wall_mass_kg+f.insulation_mass_kg+f.power_hardware_kg))
        for goal in GOALS:
            i=select_design(f,goal)
            self.assertTrue(f.loc[i,"pareto"])
            self.assertTrue(f.loc[i,"feasible"])
        feasible=f[f.feasible]
        for goal,k,minimize in zip(GOALS[:4],OBJECTIVES,[True,True,False,True]):
            self.assertAlmostEqual(f.loc[select_design(f,goal),k],
                feasible[k].min() if minimize else feasible[k].max(),places=5)

    def test_pareto(self):
        f=pd.DataFrame([[1,1,1,1,True],[2,2,1,2,True],[1,2,2,1,True],
                        [0,0,99,0,False],[1,1,1,0,True]],columns=[*OBJECTIVES,"feasible"])
        self.assertEqual(pareto_mask(f).tolist(),[False,False,True,False,True])

    def test_scalar_regression(self):
        for system in ("Hydrolox","Methalox"):
            for env in ("Constant","Step disturbance","Sinusoidal"):
                c=DesignConfig(system=system,days=5.3,levels=3,environment=env,
                    outage_day=2.1,outage_fraction=.4,target_usable=0,target_retention=0)
                f,r,e=search(c)
                row=f.iloc[len(f)//2]
                v=verify_design(c,row)
                for k in ("retention_pct","usable_kg","energy_kWh","vented_kg","peak_pressure_kPa"):
                    self.assertAlmostEqual(v[k],row[k],delta=.002 if k=="peak_pressure_kPa" else .0001,msg=f"{system} {env} {k}")
                self.assertTrue(v["second_law"])
                self.assertLess(v["mass_error_kg"],1e-7)
                self.assertLess(v["energy_error_J"],1e-4)
                self.assertLess(v["volume_error_m3"],1e-8)

    def test_infeasible_and_mass_trade(self):
        c=DesignConfig(levels=3,max_launch_mass=0,max_energy=0,max_vented=0)
        f,r,e=search(c)
        self.assertFalse(f.feasible.any())
        self.assertFalse(f.pareto.any())
        self.assertIsNone(select_design(f,GOALS[0]))
        self.assertTrue((~f.mass_ok).all())
        self.assertTrue((~f.energy_ok).any())
        self.assertTrue((~f.vent_ok).any())
        a=tank_design("Oxygen",1.437,10,294.4,3)
        b=tank_design("Oxygen",1.437,60,294.4,3)
        self.assertGreater(a[0],b[0])
        self.assertEqual(a[1],b[1])
        self.assertLess(a[2],b[2])

    def test_grid_validation(self):
        c=DesignConfig(volume_range=(2.874,2.874),layer_range=(30,30),power_range=(500,500),split_offset=0)
        self.assertEqual(len(design_grid(c)),1)
        with self.assertRaises(ValueError):
            design_grid(replace(c,split_offset=.9))


if __name__=="__main__":
    unittest.main(verbosity=2)
