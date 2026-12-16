"""Numerical regression tests for the new laboratory (python -m unittest test_thermo)."""
import unittest
import numpy as np
from scipy.integrate import quad
from CoolProp.CoolProp import PropsSI
from baseline import fluids, P0, V_tank
from thermo_model import (MODELS, constants, cubic_pressure, saturation,
                          saturation_curves, state, isotherms, track_storage)


class ThermodynamicsTests(unittest.TestCase):
    def test_saturation_and_isotherms(self):
        for fluid in fluids:
            with self.subTest(fluid=fluid):
                c = constants(fluid)
                data = saturation_curves(fluid)
                for model in MODELS:
                    values = data[model]
                    self.assertTrue(np.all(np.isfinite(values)))
                    self.assertTrue(np.all(np.diff(values[:, 0]) > 0))
                    self.assertTrue(np.all(values[:, 1] > values[:, 2]))
                self.assertTrue(np.all(data["H1"] > data["H0"]))
                for T in [data["T"][0], PropsSI("T", "P", P0, "Q", 0, fluid),
                          data["T"][-1]]:
                    rho, eq, raw = isotherms(T, fluid)
                    for model in MODELS:
                        p, rl, rv = saturation(T, fluid, model, c)
                        inside = (rho >= rv) & (rho <= rl)
                        np.testing.assert_allclose(eq[model][inside], p)
                    # Independently check the two vdW roots and equal areas.
                    p, rl, rv = saturation(T, fluid, "Van der Waals", c)
                    np.testing.assert_allclose(cubic_pressure(T, [rl, rv], c,
                                                              "Van der Waals"), p, rtol=1e-7)
                    vl, vv = c["M"]/rl, c["M"]/rv
                    area = quad(lambda v: cubic_pressure(T, c["M"]/v, c,
                                                         "Van der Waals")-p, vl, vv)[0]
                    self.assertLess(abs(area)/(p*(vv-vl)), 1e-6)

    def test_quality_and_energy_properties(self):
        for fluid in fluids:
            T = PropsSI("T", "P", P0, "Q", 0, fluid)
            for x in (0, 0.3, 1):
                with self.subTest(fluid=fluid, x=x):
                    p = state(T, x, fluid)
                    for prop, name in [("D", "rho"), ("H", "h"), ("S", "s")]:
                        reference = PropsSI(prop, "T", T, "Q", x, fluid)
                        np.testing.assert_allclose(p[name], reference, rtol=1e-8, atol=1e-7)
                    self.assertAlmostEqual(p["h_fg"], T*(p["s_v"]-p["s_l"]), places=5)

    def test_storage(self):
        for fluid in fluids:
            for cooling in (0, 0.5, 1):
                with self.subTest(fluid=fluid, cooling=cooling):
                    r = track_storage(fluid, 30, cooling)
                    self.assertLess(r["mass_error"], 1e-7)
                    self.assertLess(r["energy_error"], 1e-3)
                    self.assertLess(r["volume_error"], 1e-7)
                    self.assertTrue(np.all((r["x"] >= 0) & (r["x"] <= 1)))
                    np.testing.assert_allclose(r["H"],
                        r["U_history"]+r["P_history"]*V_tank, rtol=1e-7, atol=0.01)
                    if cooling == 1:
                        np.testing.assert_allclose(r["h"], r["h"][0], atol=1e-6)
                        self.assertAlmostEqual(r["m_vented"][-1], 0)


if __name__ == "__main__":
    unittest.main()
