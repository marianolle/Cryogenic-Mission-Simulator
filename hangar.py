"""Streamlit bridge: only a completed, validated assembly may start a mission."""
import uuid
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from hangar_model import catalog,fluid_properties,design
from mission_scenarios import REFUEL
from baseline import q_MLI,f_other,T_H
from refueling_model import POWER_LIMIT,ENERGY_LIMIT

_hangar=components.declare_component("cryogenic_hangar",path=str(Path(__file__).parent/"hangar_frontend"))

def render_hangar(name,preset):
    choices=catalog(name,preset,st.session_state.get("flight_records",{}))
    props=fluid_properties([x["value"] for x in choices["fuel"]])
    context=st.session_state.setdefault("hangar_run_"+name,uuid.uuid4().hex)
    result=_hangar(context=context,mission=name,preset=preset,choices=choices,properties=props,
                    constants=dict(flux=q_MLI,other=f_other,hot=T_H,refuel_power=POWER_LIMIT,refuel_energy=ENERGY_LIMIT),
                    docking=name==REFUEL,key="hangar_"+name,default=None)
    if not isinstance(result,dict) or result.get("context")!=context or result.get("action")!="launch":return None
    try:
        cfg=design(name,preset,result.get("parts"),choices,props)
        cfg["surprise"]=result.get("surprise") is True and name!=REFUEL
        st.session_state["hangar_run_"+name]=uuid.uuid4().hex
        return cfg
    except ValueError as error:
        st.error(str(error))
        return None
