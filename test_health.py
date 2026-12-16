"""Numerical and diagnostic regressions: python -m unittest test_health."""
import unittest
import numpy as np
from health_model import HealthConfig,HealthSimulation,FAULTS,forecast,maintenance_trend

class HealthTests(unittest.TestCase):
    def test_detection_all_faults(self):
        for fault in FAULTS:
            with self.subTest(fault=fault):
                sim=HealthSimulation(HealthConfig(fault=fault,duration_days=5,
                                                 fault_day=1,ramp_days=1))
                sim.advance(120)
                self.assertEqual(sim.monitor.alarm,"Normal" if fault=="No fault" else fault)
                result=sim.diagnostics()
                self.assertEqual(result["fp"],0)
                if fault!="No fault":
                    self.assertGreater(result["recall"],.85)
                    self.assertLess(result["delay_hours"],24)
                self.assertLess(sim.plant.max_energy_error,1e-3)
                self.assertLess(sim.plant.max_mass_error,1e-7)
                self.assertLess(sim.plant.max_volume_error,1e-7)

    def test_three_fluids_and_repeatability(self):
        for f in ("Oxygen","Hydrogen","Methane"):
            c=HealthConfig(fluid=f,fault="Cryocooler degradation",fault_day=0,ramp_days=.5)
            a=HealthSimulation(c); b=HealthSimulation(c)
            a.advance(72); b.advance(72)
            self.assertEqual(a.monitor.alarm,"Cryocooler degradation")
            self.assertTrue(a.telemetry().equals(b.telemetry()))
            self.assertLess(a.plant.max_energy_error,1e-3)

    def test_manual_injection_and_clear(self):
        s=HealthSimulation(HealthConfig(fault="No fault",ramp_days=0))
        s.advance(24);s.inject("Temperature sensor dropout");s.advance(6)
        self.assertEqual(s.monitor.alarm,"Temperature sensor dropout")
        self.assertTrue(np.isnan(s.rows[-1]["measured_temperature"]))
        s.inject("No fault");s.advance(12)
        self.assertEqual(s.monitor.alarm,"Normal")
        self.assertTrue(np.isfinite(s.rows[-1]["measured_temperature"]))

    def test_prognosis_without_truth(self):
        s=HealthSimulation(HealthConfig(fluid="Hydrogen",fault="Insulation degradation",
                                         fault_day=1,ramp_days=2))
        s.advance(72)
        m=maintenance_trend(s.telemetry(),"heat_ratio_filtered",1.5,"up")
        self.assertIn(m["status"],("Maintenance threshold reached","Threshold projected"))
        f=forecast(s,1,20)
        for k in ("mass_bounds","pressure_bounds"):
            self.assertEqual(f[k].shape,(3,25))
            self.assertTrue(np.all(np.diff(f[k],axis=0)>=-1e-9))
        for row in s.rows:
            row["actual_liquid"]=-9999
            row["truth_fault"]="No fault"
        g=forecast(s,1,20)
        np.testing.assert_array_equal(f["mass_bounds"],g["mass_bounds"])
        np.testing.assert_array_equal(f["pressure_bounds"],g["pressure_bounds"])

    def test_no_fault_telemetry_noise(self):
        s=HealthSimulation(HealthConfig(fault="No fault",duration_days=4))
        s.advance(96)
        d=s.telemetry()
        z=d.z_temperature.to_numpy()
        self.assertLess(abs(np.mean(z)),.3)
        self.assertTrue(.7<np.std(z)<1.3)
        self.assertEqual(s.diagnostics()["fp"],0)

if __name__=="__main__":
    unittest.main()
