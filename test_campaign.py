import unittest
from campaign import career,unlocked_equipment,loadout
from mission_scenarios import MARS,LUNAR,REFUEL,DEEP
from immersive_console import validated_event
from mission_engine import SpacecraftMission
from flight_playback import storage_frames

class CampaignTests(unittest.TestCase):
    def test_progression_only_distinct_success(self):
        records={MARS:{"success":True},LUNAR:{"success":False},"Free Play":{"success":True}}
        self.assertEqual(career(records),(1,"Flight engineer"))
        self.assertEqual(len(unlocked_equipment(records)),1)
        records[LUNAR]={"success":True}
        self.assertEqual(len(unlocked_equipment(records)),2)
        records.update({REFUEL:{"success":True},DEEP:{"success":True}})
        self.assertEqual(career(records),(4,"Campaign commander"))
        self.assertEqual(len(unlocked_equipment(records)),3)
    def test_loadout(self):
        # Ratio of 3 with liquid densities 400 and 1000.
        f=1000/(1000+3*400)
        mf,mo,usable=loadout(5,f,.8,400,1000,3)
        self.assertAlmostEqual(mo/mf,3)
        self.assertAlmostEqual(usable,mf+mo)
        self.assertLess(loadout(5,f+.1,.8,400,1000,3)[2],usable)
    def test_environment_flags_from_solver_time(self):
        lunar=SpacecraftMission(duration_days=30,propellant_system="Methalox",environment="Lunar day/night")
        lunar.advance(14.75,.5,dt=10800)
        frames=storage_frames(lunar,0)
        self.assertFalse(frames[0]["night"])
        self.assertTrue(frames[-1]["night"])
        deep=SpacecraftMission(duration_days=2,propellant_system="Hydrolox",power_failure_day=1,power_remaining_fraction=.65)
        deep.advance(1,.5,dt=3600)
        frames=storage_frames(deep,0)
        self.assertFalse(frames[0]["fault"])
        self.assertTrue(frames[-1]["fault"])
    def test_loadout_commands(self):
        e={"id":"i","context":"m","mode":"loadout","values":{"fraction":65.37}}
        self.assertEqual(validated_event(e,"m","loadout",""),{"fraction":65.4})
        self.assertEqual(validated_event(e,"m","loadout","",disabled=True),{})
        e["values"]["fraction"]=99
        self.assertEqual(validated_event(e,"m","loadout",""),{})
if __name__=="__main__":unittest.main()
