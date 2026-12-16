"""Regression tests for published-data validation calculations."""
import unittest
import numpy as np
from validation_model import (
    LN2_CASES, ln2_case, ln2_results, lh2_results, error_metrics,
    heldout_calibration,
)


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.n = ln2_results()
        cls.h = lh2_results()

    def test_original_nitrogen_predictions(self):
        np.testing.assert_allclose(self.n.fluid_delta_kPa,
            [5.590054,-6.493976,1.218172,3.018751,-6.157910,-8.641524], atol=1e-5)
        np.testing.assert_allclose(self.n.wall_delta_kPa,
            [5.364336,-6.233664,1.169115,2.897051,-5.910882,-7.872918], atol=1e-5)
        self.assertLess(self.n.energy_error_J.max(), 1e-5)
        self.assertLess(self.n.mass_error_kg.max(), 1e-8)
        self.assertLess(self.n.volume_error_m3.max(), 1e-8)

    def test_wall_capacity_and_history(self):
        n0=ln2_results(0)
        np.testing.assert_allclose(n0.fluid_delta_kPa,n0.wall_delta_kPa,atol=1e-9)
        for i,row in enumerate(LN2_CASES.itertuples(index=False)):
            trace=ln2_case(row,250,11)
            self.assertAlmostEqual(trace.pressure_kPa.iloc[0],row.initial_kPa,places=6)
            self.assertAlmostEqual(trace.pressure_kPa.iloc[-1],self.n.wall_final_kPa.iloc[i],places=6)
            self.assertTrue((np.sign(np.diff(trace.pressure_kPa))==np.sign(row.net_W)).all())

    def test_hydrogen_predictions(self):
        self.assertEqual(len(self.h),7)
        np.testing.assert_allclose(self.h.heos_kPa_hr,
            [2.571513,4.779462,1.871859,3.656051,.207554,1.378854,2.612240],atol=1e-5)
        self.assertTrue((self.h.heos_kPa_hr<self.h.measured_kPa_hr).all())
        self.assertLess(self.h.volume_error_m3.max(),1e-8)
        self.assertTrue((lh2_results("ParaHydrogen").heos_kPa_hr>0).all())

    def test_held_out_calibration(self):
        factor,result=heldout_calibration(self.h,[29,49])
        self.assertAlmostEqual(factor,1.6480036563,places=7)
        hold=result[result.partition=="Held-out"]
        self.assertEqual(len(hold),3)
        self.assertLess(error_metrics(hold.measured_kPa_hr,hold.corrected_kPa_hr)["RMSE"],
                        error_metrics(hold.measured_kPa_hr,hold.heos_kPa_hr)["RMSE"])
        changed=self.h.copy()
        changed.loc[changed.fill_pct==83,"measured_kPa_hr"]*=10
        self.assertAlmostEqual(heldout_calibration(changed,[29,49])[0],factor)
        for invalid in ([],[29,49,83]):
            with self.assertRaises(ValueError):
                heldout_calibration(self.h,invalid)


if __name__=="__main__":
    unittest.main()
