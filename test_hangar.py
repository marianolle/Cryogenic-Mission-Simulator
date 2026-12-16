"""Assembly preview, validated launch inputs and existing solver agree."""
import unittest
from hangar_model import catalog,fluid_properties,design,validate_assembly
from mission_scenarios import ADVANCED_MISSIONS,MARS,REFUEL,LUNAR,DEEP
from mission_engine import SpacecraftMission
from baseline import q_MLI

class HangarTests(unittest.TestCase):
    def config(self,name,updates=None):
        p=ADVANCED_MISSIONS[name];choices=catalog(name,p);parts={s:o[0]["id"] for s,o in choices.items()}
        parts.update(updates or {})
        return design(name,p,parts,choices,fluid_properties([o["value"] for o in choices["fuel"]]))
    def test_stock_matches_existing_initialization(self):
        for name in (MARS,LUNAR,DEEP):
            p=ADVANCED_MISSIONS[name];c=self.config(name)
            m=SpacecraftMission(propellant_system=p["system"],total_volume=p["volume"],duration_days=p["duration"],power_budget=p["power"],energy_budget_kwh=p["energy"])
            self.assertEqual(c["system"],p["system"])
            self.assertAlmostEqual(c["usable"],m.initial_usable_propellant)
            self.assertAlmostEqual(c["heat"],m.fuel.Q_baseline+m.oxidizer.Q_baseline)
    def test_modified_assembly_matches_solver(self):
        c=self.config(MARS,dict(fuel="Hydrolox",receiver="fuelplus",shield="maximum",cooler="compact",solar="compact",battery="compact"))
        m=SpacecraftMission(propellant_system=c["system"],total_volume=c["volume"],fuel_volume_fraction=c["fraction"],fill_fraction=c["fill"],power_budget=c["power"],energy_budget_kwh=c["energy"],heat_flux=c["flux"],efficiency=c["efficiency"])
        self.assertAlmostEqual(c["usable"],m.initial_usable_propellant)
        self.assertAlmostEqual(c["heat"],m.fuel.Q_baseline+m.oxidizer.Q_baseline)
        self.assertAlmostEqual(c["zbo"],m.fuel.required_power(m.fuel.Q_baseline)+m.oxidizer.required_power(m.oxidizer.Q_baseline))
        self.assertEqual(m.power_budget,700)
        self.assertAlmostEqual(m.energy_budget_kwh,980)
        self.assertLess(c["volume"],c["total_volume"])
    def test_invalid_or_incomplete_rejected(self):
        choices=catalog(MARS,ADVANCED_MISSIONS[MARS]);parts={s:o[0]["id"] for s,o in choices.items()}
        with self.assertRaises(ValueError):validate_assembly({},choices)
        parts["solar"]="unlimited"
        with self.assertRaises(ValueError):validate_assembly(parts,choices)
    def test_docking_system(self):
        self.assertEqual(self.config(REFUEL),dict(system="Methalox"))
        self.assertEqual(self.config(REFUEL,dict(fuel="Hydrolox")),dict(system="Hydrolox"))

if __name__=="__main__":unittest.main()
