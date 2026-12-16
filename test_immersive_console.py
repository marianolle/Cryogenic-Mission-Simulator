"""Validation and state handoff tests for the drag-and-drop console."""
import unittest
from unittest.mock import patch
from immersive_console import validated_event, bounded_number, _render

def event(mode,values,context="run:0",id="new"):
    return dict(mode=mode,context=context,id=id,values=values)

class ConsoleTests(unittest.TestCase):
    def test_storage_values(self):
        self.assertEqual(validated_event(event("storage",{"cap":50,"split":70}),"run:0","storage",""),{"cap":50,"split":70})
        self.assertEqual(validated_event(event("storage",{"cap":50,"split":70}),"run:0","storage","",automatic=True),{"cap":50})
        self.assertEqual(validated_event(event("storage",{"cap":50,"split":70}),"run:0","storage","new"),{})
        self.assertEqual(validated_event(event("storage",{"cap":50,"split":70}),"run:1","storage",""),{})
        self.assertEqual(validated_event(event("storage",{"cap":50,"split":70}),"run:0","storage","",disabled=True),{})
        self.assertEqual(validated_event(event("storage",{"cap":-1,"split":float("nan")}),"run:0","storage",""),{})
    def test_shield_and_refuel(self):
        self.assertEqual(validated_event(event("shield",{"flux":.8}),"run:0","shield",""),{"flux":.8})
        self.assertEqual(validated_event(event("shield",{"flux":0}),"run:0","shield",""),{})
        self.assertEqual(validated_event(event("refuel",{"action":"Transfer propellant","rate":.25,"line":80}),"run:0","refuel",""),{"action":"Transfer propellant","rate":.25,"line":80})
        self.assertEqual(validated_event(event("refuel",{"action":"arbitrary","rate":1,"line":True}),"run:0","refuel",""),{})
    def test_native_widget_state_handoff(self):
        state={}
        values={"cap":50,"split":70}
        with patch("immersive_console.st.session_state",state),patch("immersive_console._console",return_value=event("storage",values)):
            _render("storage","run:0",{},{"cap":100,"split":50},{"cap":"native_cap","split":"native_split"},"test")
            self.assertEqual(state["native_cap"],50)
            self.assertEqual(state["native_split"],70)
            state["native_cap"]=0
            _render("storage","run:0",{},{"cap":0,"split":70},{"cap":"native_cap","split":"native_split"},"test")
            self.assertEqual(state["native_cap"],0) # old browser event cannot undo a native control
    def test_reject_invalid(self):
        for bad in (None,True,"50",float("inf"),float("nan"),101):
            self.assertIsNone(bounded_number(bad,0,100))
        self.assertEqual(bounded_number(49.9,0,100,5),50)

if __name__=="__main__":unittest.main()
