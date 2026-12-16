import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import copy
import uuid
from CoolProp.CoolProp import PropsSI
from mission_engine import SpacecraftMission, PROPELLANT_SYSTEMS
from single_tank_lab import draw_tank
from baseline import P0, P_max, q_MLI, eta_COP
from mission_scenarios import ADVANCED_MISSIONS, REFUEL, lunar_daylight, next_lunar_boundary
from refueling_lab import render_refueling_lab
from gameplay import (PREDICTIONS, checkpoints, next_checkpoint, bounded_interval, reached_checkpoints,
                      prediction_result, energy_pace, storage_awards)
from immersive_console import storage_console,shield_console,loadout_console
from campaign import loadout,unlocked_equipment
from hangar import render_hangar
from mission_challenges import storage_earned
from contingencies import ATTITUDES,make_contingency,next_boundary,MODES
from flight_ui import render_context, tool_button, record_result, route, forecast_commands, finish_to_board, stage_panel, show_awards, command_log, cockpit_navigation

# MISSION CHALLENGES
MISSIONS = {
    **ADVANCED_MISSIONS,
    "Free Play": {
        "description": "Design your own spacecraft and explore cryogenic storage performance.",
        "difficulty": "Custom",
        "system": "Hydrolox",
        "duration": 30,
        "volume": 2.874,
        "power": 500,
        "energy": 400,
        "environment": "Constant",
        "target": 80
    },
    "Mission 1: Orbital Storage": {
        "description": "Preserve at least 95% of usable methalox propellant during a 30-day orbital coast.",
        "difficulty": "Beginner",
        "system": "Methalox",
        "duration": 30,
        "volume": 2.874,
        "power": 300,
        "energy": 160,
        "environment": "Constant",
        "target": 95
    },
    "Mission 2: Lunar Transfer": {
        "description": "Preserve at least 90% of usable hydrolox propellant during a seven-day transfer with periodic thermal disturbances.",
        "difficulty": "Intermediate",
        "system": "Hydrolox",
        "duration": 7,
        "volume": 2.874,
        "power": 750,
        "energy": 125,
        "environment": "Sinusoidal",
        "target": 90
    },
    "Mission 3: Thermal Emergency": {
        "description": "Manage a sudden increase in heat leakage while preserving at least 85% of usable methalox propellant.",
        "difficulty": "Intermediate",
        "system": "Methalox",
        "duration": 30,
        "volume": 2.874,
        "power": 350,
        "energy": 180,
        "environment": "Step disturbance",
        "target": 85
    },
    "Mission 4: Deep Space Endurance": {
        "description": "Complete a 60-day hydrolox storage mission with limited electrical power and energy.",
        "difficulty": "Advanced",
        "system": "Hydrolox",
        "duration": 60,
        "volume": 5.0,
        "power": 1200,
        "energy": 1500,
        "environment": "Sinusoidal",
        "target": 80
    },
    "Mission 5: Orbital Propellant Depot": {
        "description": "Design an orbital propellant depot that maximizes usable methalox inventory after 90 days of cryogenic storage.",
        "difficulty": "Advanced",
        "system": "Methalox",
        "duration": 90,
        "volume": 5.0,
        "power": 500,
        "energy": 800,
        "environment": "Constant",
        "target": 85,
        "mass_target": 1900.0,
        "design_mode": True
    },
    "Mission 6: Power System Failure": {
        "description": "A spacecraft experiences a 70% reduction in electrical power on mission day 15. Redistribute the remaining power to preserve sufficient usable propellant.",
        "difficulty": "Advanced",
        "system": "Hydrolox",
        "duration": 30,
        "volume": 2.874,
        "power": 1200,
        "energy": 600,
        "environment": "Constant",
        "target": 70,
        "power_failure_day": 15,
        "power_remaining_fraction": 0.30
    },
    "Mission 7: Mars Transfer Design Challenge": {
        "description": "Design a cryogenic propellant storage system for a 90-day interplanetary coast. Select your propellant, insulation and tank sizing within fixed spacecraft resource constraints.",
        "difficulty": "Expert",
        "system": "Methalox",
        "duration": 90,
        "volume": 10.0,
        "power": 1000,
        "energy": 1500,
        "environment": "Sinusoidal",
        "target": 90,
        "mass_target": 4000.0,
        "design_mode": True
    }
}

# IDEAL TANK VOLUME ALLOCATION

def ideal_fuel_fraction(system):
    properties = PROPELLANT_SYSTEMS[system]
    rho_fuel = PropsSI("D", "P", P0, "Q", 0, properties["fuel"])
    rho_oxidizer = PropsSI("D", "P", P0, "Q", 0, properties["oxidizer"])
    ratio = properties["mixture_ratio"]
    return rho_oxidizer / (rho_oxidizer + ratio * rho_fuel)
# MISSION HISTORY PLOTS

def mission_plot(history, series, title, ylabel, limit=None, limit_name=None, failure_day=None):
    fig = go.Figure()
    for column, label, color in series:

        fig.add_trace(go.Scatter(
            x=history["day"],
            y=history[column],
            mode="lines",
            name=label,
            line=dict(
                color=color,
                width=2.5,
                shape=(
                    "hv"
                    if column == "available_power"
                    else "linear"
                )
            )
        ))
    if limit is not None:

        fig.add_hline(
            y=limit,
            line_dash="dash",
            line_color="#e74c3c",
            annotation_text=limit_name
        )

    if failure_day is not None:

        if history["day"].max() >= failure_day:
            fig.add_vline(
                x=failure_day,
                line_dash="dash",
                line_color="#e74c3c",
                annotation_text="Power failure"
            )
    fig.update_layout(
        title=title,
        xaxis_title="Mission time (days)",
        yaxis_title=ylabel,
        height=340,
        hovermode="x unified",
        margin=dict(
            l=20, r=20, t=50, b=20
        ),
        legend=dict(
            orientation="h",
            y=-0.25
        )
    )

    return fig

# MISSION SCORING

def calculate_score(mission, target, mass_target=None):
    retention = mission.usable_retention()
    usable_mass = mission.usable_propellant()
    progress = min(1.0, mission.time / mission.duration_seconds)
    pressure_safe = (mission.fuel.max_pressure <= P_max + 1 and mission.oxidizer.max_pressure <= P_max + 1)
    # Power consumption corresponds to the preceding
    # integration interval. Use the preceding power limit.
    power_safe = all(
        current["total_power"]
        <= current.get("step_power_limit",previous.get("available_power",mission.power_budget)) + 1e-6
        for previous, current in zip(
            mission.history,
            mission.history[1:]
        )
    )
    energy_safe = (
        mission.energy_budget_kwh is None
        or mission.total_energy()
        <= mission.energy_budget_kwh + 1e-6
    )
    retention_met = retention >= target
    mass_met = (mass_target is None or usable_mass >= mass_target)
    # Operational missions:
    # 70 points for retention.
    #
    # Design missions:
    # 35 points for retention and 35 for usable mass.
    retention_max = (70 if mass_target is None else 35)
    design_max = 70 - retention_max
    retention_score = (retention_max * np.clip(retention / 100, 0, 1))
    design_score = (0.0 if mass_target is None else design_max * np.clip(usable_mass / mass_target, 0, 1))
    completion_score = 15 * progress
    safety_score = (5 * int(pressure_safe) + 5 * int(power_safe))
    success = (
        mission.completed
        and not mission.failed
        and retention_met
        and mass_met
        and pressure_safe
        and power_safe
        and energy_safe
    )
    budget = mission.energy_budget_kwh

    if budget is None:

        budget = (mission.power_budget * mission.duration_days * 24 / 1000)
    energy_score = 0.0

    if success:

        if budget > 0:

            energy_score = (5 * (1 - np.clip(mission.total_energy() / budget, 0, 1)))
        elif mission.total_energy() <= 1e-8:
            energy_score = 5.0
    total_score = (retention_score + design_score + completion_score + safety_score + energy_score)
    if mission.failed:

        total_score = min(total_score, 49)
    return {
        "total": float(total_score),
        "propellant": float(retention_score),
        "design": float(design_score),
        "completion": float(completion_score),
        "safety": float(safety_score),
        "energy": float(energy_score),
        "retention_max": retention_max,
        "design_max": design_max,
        "success": success,
        "retention_met": retention_met,
        "mass_met": mass_met,
        "pressure_safe": pressure_safe,
        "power_safe": power_safe,
        "energy_safe": energy_safe
    }

# SPACECRAFT TANK DISPLAY

def display_mission_tank(tank, label):
    state = tank.snapshot()
    st.subheader(label)
    fig = draw_tank(
        state["liquid_fraction"],
        state["fluid"],
        state["pressure"],
        state["temperature"],
        state["liquid_mass"]
    )
    fig.update_layout(height=215,margin=dict(l=0,r=0,t=0,b=0))
    # The full sensor readout is below; avoid duplicated tiny annotation.
    fig.layout.annotations[-1].visible=False
    st.plotly_chart(fig, width="stretch", key=f"mission_tank_{label}",config={"displayModeBar":False})
    c1, c2 = st.columns(2)
    c1.metric("Liquid reserve", f"{state['liquid_mass']:,.1f} kg")
    c2.metric("Pressure", f"{state['pressure']/1000:.1f} kPa")
    st.progress(float(np.clip(state["liquid_fraction"],0,1)),text=f"{100*state['liquid_fraction']:.1f}% tank filled")
    with st.expander("Tank sensor readings"):
        c1,c2=st.columns(2)
        c1.metric("Temperature", f"{state['temperature']:.3f} K")
        c2.metric("Vapor mass", f"{state['vapor_mass']:.3f} kg")
        c1.metric("Liquid retention", f"{state['retention']:.2f}%")
        c2.metric("Mass vented", f"{state['vented_mass']:.3f} kg")
        c1.metric("Electrical energy", f"{state['electrical_energy']:.2f} kWh")
    if state["depleted"]:
        st.error("Liquid propellant depleted.")
    elif state["valve_open"]:
        st.warning("Pressure relief valve active.")
    elif state["pressure"] >= 0.9 * tank.P_relief:
        st.warning("Approaching relief pressure.")
    else:

        st.success("Pressure below relief threshold.")
# MAIN MISSION INTERFACE

def launch_storage(selected_mission,preset,system,effective_volume,fuel_fraction,fill_fraction,
                   duration,power_budget,heat_flux,efficiency,environment,energy_budget,failure_day,
                   remaining_power_fraction,surprise,target,mass_target,design_mode,insulation_volume_fraction,total_volume):
    try:

        mission = SpacecraftMission(
            propellant_system=system,
            total_volume=effective_volume,
            fuel_volume_fraction=fuel_fraction,
            fill_fraction=fill_fraction,
            duration_days=duration,
            power_budget=power_budget,
            heat_flux=heat_flux,
            efficiency=efficiency,
            environment=environment,
            energy_budget_kwh=energy_budget,
            power_failure_day=failure_day,
            power_remaining_fraction=remaining_power_fraction,
            contingency_window=make_contingency(duration) if surprise else None
        )
        st.session_state["active_mission"] = mission
        st.session_state["mission_metadata"] = {
            "name": selected_mission,
            "console_run":uuid.uuid4().hex,
            "target": target,
            "description": preset["description"],
            "difficulty": preset["difficulty"],
            "mass_target": mass_target,
            "design_mode": design_mode,
            "heat_flux": heat_flux,
            "insulation_volume_fraction":
                insulation_volume_fraction,
            "effective_volume": effective_volume,
            "total_volume": total_volume,
            "system": system,
            "dt": preset.get("dt", 600)
        }
        st.session_state["mission_events"] = ["Day 0.00: Mission launched."]
        st.session_state.pop("flight_feedback",None)
        st.session_state["flight_turns"]=[]
        st.session_state.pop("visual_before_storage",None)
        for key in ("flight_cooling_cap","flight_guided","flight_prediction","flight_stance","flight_details","flight_attitude"):
            st.session_state.pop(key,None)
        st.session_state.pop("mission_power_allocation", None)
        st.session_state.pop("mission_automatic", None)
        st.rerun()
    except Exception as error:

        st.error(f"Mission initialization failed: {error}")

def render_mission_lab():
    if "active_mission" not in st.session_state and "refuel_mission" not in st.session_state:
        st.markdown("""<style>.block-container{max-width:1500px;padding:2.2rem 1rem .6rem}[data-testid="stMetric"]{min-height:52px;padding:6px 10px}[data-testid="stMetricValue"]{font-size:1.2rem}.st-key-brief_top [data-testid="stHorizontalBlock"]{align-items:end}</style>""",unsafe_allow_html=True)

    if "refuel_mission" in st.session_state:
        render_refueling_lab()
        return

    # INITIAL MISSION CONFIGURATION

    if "active_mission" not in st.session_state:

        with st.container(key="brief_top"):
            b,selector=st.columns([1,4])
            b.button("Back to mission board",key="brief_board",on_click=route,args=("Home",),width="stretch")
            selected_mission = selector.selectbox("Select a mission", list(MISSIONS.keys()), key="mission_selection")
        preset = MISSIONS[selected_mission]
        if selected_mission == REFUEL:
            render_refueling_lab()
            return
        cfg=render_hangar(selected_mission,preset)
        if cfg:
            launch_storage(selected_mission,preset,cfg["system"],cfg["volume"],cfg["fraction"],cfg["fill"],
                preset["duration"],cfg["power"],cfg["flux"],cfg["efficiency"],preset["environment"],cfg["energy"],
                preset.get("power_failure_day"),preset.get("power_remaining_fraction",1.),cfg["surprise"],
                preset["target"],preset.get("mass_target"),preset.get("design_mode",False),cfg["penalty"],cfg["total_volume"])
        with st.expander("Manual engineering setup / skip assembly",expanded=False):
            st.caption(preset["description"]+" · "+preset["difficulty"])
            free_play = selected_mission == "Free Play"
            design_mode = preset.get("design_mode", False)
            mars_design = selected_mission.startswith("Mission 7")
            insulation_design = mars_design or preset.get("insulation_design", False)
            select_system = mars_design or preset.get("select_system", False)
            mass_target = preset.get("mass_target", None)
            failure_day = preset.get("power_failure_day", None)
            remaining_power_fraction = preset.get("power_remaining_fraction", 1.0)
            # MISSION BRIEFING
            st.markdown("**Mission objectives**")
            b1, b2, b3 = st.columns(3)
            b1.metric("Retention objective", f"{preset['target']}%")
            b2.metric("Power limit", f"{preset['power']} W")
            b3.metric("Energy budget", f"{preset['energy']} kWh")
            if mass_target is not None:

                st.write(f"**Minimum final usable propellant:** " f"{mass_target:,.0f} kg")
            if failure_day is not None:

                st.warning(
                    f"Scheduled power system failure on "
                    f"day {failure_day}. Remaining electrical "
                    f"capacity: "
                    f"{remaining_power_fraction * 100:.0f}%."
                )

            if preset["environment"] == "Lunar day/night":
                st.info("Illustrative 14.75-day sunlit and night phases: heat load is 160% / 40% of baseline and electrical supply is 100% / 40%, respectively.")
            # Single briefing with independent assembly tabs; launch stays above the tabs.
            launch_slot=st.container()
            config_tab,shield_tab,tanks_tab=st.tabs(["1 · Spacecraft","2 · Thermal shield","3 · Propellant loading"])
            with config_tab:
                render_context(selected_mission, "briefing")
                c1,c2,c3,c4=st.columns(4)
                with c1:

                    system = st.selectbox(
                        "Propellant system",
                        ["Hydrolox", "Methalox"],
                        index=(
                            0 if preset["system"] == "Hydrolox"
                            else 1
                        ),
                        disabled=not (free_play or select_system),
                        key=f"mission_system_{selected_mission}"
                    )
                    duration = st.number_input(
                        "Mission duration (days)",
                        min_value=1,
                        max_value=180,
                        value=int(preset["duration"]),
                        step=1,
                        disabled=not free_play,
                        key=f"mission_duration_{selected_mission}"
                    )
                with c2:
                    total_volume = st.number_input(
                        "Total storage volume (m³)",
                        min_value=0.5,
                        max_value=20.0,
                        value=float(preset["volume"]),
                        step=0.1,
                        format="%.3f",
                        disabled=not free_play,
                        key=f"mission_volume_{selected_mission}"
                    )
                    fill_fraction = st.slider(
                        "Initial liquid fill (%)",
                        min_value=25,
                        max_value=90,
                        value=80,
                        disabled=not free_play,
                        key=f"mission_fill_{selected_mission}"
                    ) / 100

                with c3:

                    power_budget = st.number_input(
                        "Available electrical power (W)",
                        min_value=0,
                        max_value=10000,
                        value=int(preset["power"]),
                        step=50,
                        disabled=not free_play,
                        key=f"mission_power_{selected_mission}"
                    )
                    energy_budget = st.number_input(
                        "Electrical energy budget (kWh)",
                        min_value=0.0,
                        max_value=30000.0,
                        value=float(preset["energy"]),
                        step=10.0,
                        disabled=not free_play,
                        key=f"mission_energy_{selected_mission}"
                    )
                with c4:
                    environments = ["Constant", "Sinusoidal", "Step disturbance", "Severe disturbance", "Lunar day/night"]
                    environment = st.selectbox(
                        "Thermal environment",
                        environments,
                        index=environments.index(
                            preset["environment"]
                        ),
                        disabled=not free_play,
                        key=f"mission_env_{selected_mission}"
                    )
                    target = st.slider(
                        "Required usable propellant retention (%)",
                        min_value=50,
                        max_value=100,
                        value=int(preset["target"]),
                        disabled=not free_play,
                        key=f"mission_target_{selected_mission}"
                    )

            with shield_tab:
                # THERMAL MANAGEMENT DESIGN
                st.subheader("Build your thermal shield")
                shield_key=f"mission_heat_flux_{selected_mission}"
                st.session_state.setdefault(shield_key,float(q_MLI))
                if insulation_design:
                    st.caption("Lower heat leakage saves propellant and power, but reduces available tank volume.")
                    shield_console(selected_mission,total_volume,shield_key)
                    presets=[("Standard shield",float(q_MLI)),("Enhanced shield",0.8),("Maximum shield",0.5)]+[(label,flux) for label,flux,_ in unlocked_equipment(st.session_state.get("flight_records",{}))]
                    for col,(label,value) in zip(st.columns(len(presets)),presets):
                        col.button(label,key=f"shield_{label}_{selected_mission}",on_click=st.session_state.__setitem__,
                                   args=(shield_key,value),width="stretch")
                c1, c2 = st.columns(2)
                with c1:

                    heat_flux = st.number_input(
                        "Insulation heat leak (W/m²)",
                        min_value=0.5 if insulation_design else 0.0,
                        max_value=10.0,
                        step=0.1,
                        format="%.3f",
                        disabled=not (free_play or insulation_design),
                        key=f"mission_heat_flux_{selected_mission}"
                    )

                with c2:

                    efficiency = st.slider(
                        "Cooler efficiency (% of ideal)",
                        min_value=5.0,
                        max_value=40.0,
                        value=float(eta_COP * 100),
                        step=0.5,
                        disabled=not free_play,
                        key=f"mission_efficiency_{selected_mission}"
                    ) / 100

                # INSULATION DESIGN TRADE-OFF
                insulation_volume_fraction = 0.0
                effective_volume = total_volume

                if insulation_design:

                    insulation_volume_fraction = (0.20 * max(0.0, 1 - heat_flux / q_MLI))
                    effective_volume = (total_volume * (1 - insulation_volume_fraction))
                    c1, c2 = st.columns(2)
                    c1.metric("Insulation volume allowance", f"{insulation_volume_fraction * 100:.2f}%")
                    c2.metric("Available internal tank volume", f"{effective_volume:.3f} m³")
                    st.caption(
                        "Improved insulation reduces heat leakage "
                        "but consumes part of the spacecraft's "
                        "available storage volume. This is an "
                        "idealized educational design constraint."
                    )

            with tanks_tab:
                # TANK VOLUME ALLOCATION
                st.subheader("Load the propellant")
                ideal_fraction = ideal_fuel_fraction(system)
                allow_custom_sizing = (free_play or design_mode)
                if allow_custom_sizing:

                    use_ideal = st.checkbox(
                        "Size tanks for the required engine mixture ratio",
                        value=True,
                        key=f"mission_ideal_{selected_mission}_{system}"
                    )
                else:

                    use_ideal = True
                    st.caption("Tank sizing is fixed at the required " "initial engine mixture ratio.")
                properties = PROPELLANT_SYSTEMS[system]
                rho_fuel = PropsSI("D", "P", P0, "Q", 0, properties["fuel"])
                rho_oxidizer = PropsSI("D", "P", P0, "Q", 0, properties["oxidizer"])
                ratio=properties["mixture_ratio"]
                allocation_key=f"mission_allocation_{selected_mission}_{system}"
                if allow_custom_sizing:
                    st.session_state.setdefault(allocation_key,float(round(ideal_fraction*100,1)))
                    loadout_console(selected_mission,system,effective_volume,fill_fraction,ideal_fraction,allocation_key,rho_fuel,rho_oxidizer,ratio,use_ideal)
                if use_ideal:

                    fuel_fraction = ideal_fraction
                else:

                    fuel_fraction = st.slider(
                        "Total volume allocated to fuel (%)",
                        min_value=10.0,
                        max_value=90.0,
                        step=0.1,
                        key=allocation_key
                    ) / 100
                fuel_volume = (effective_volume * fuel_fraction)
                oxidizer_volume = (effective_volume * (1 - fuel_fraction))
                fuel_mass,oxidizer_mass,usable_initial=loadout(effective_volume,fuel_fraction,fill_fraction,rho_fuel,rho_oxidizer,ratio)
                total_liquid = fuel_mass + oxidizer_mass
                st.progress(
                    float(fuel_fraction),
                    text=(
                        f"Fuel volume: "
                        f"{fuel_fraction * 100:.2f}% | "
                        f"Oxidizer volume: "
                        f"{(1 - fuel_fraction) * 100:.2f}%"
                    )
                )
                st.metric("Ready for the next burn", f"{usable_initial:,.1f} kg")
                with st.expander("Tank inventory and mixture ratio"):
                    c1, c2 = st.columns(2)
                    with c1:
                        st.metric(f"{properties['fuel']} tank volume", f"{fuel_volume:.3f} m³")
                        st.metric("Initial fuel mass", f"{fuel_mass:.2f} kg")
                    with c2:
                        st.metric("Oxygen tank volume", f"{oxidizer_volume:.3f} m³")
                        st.metric("Initial oxidizer mass", f"{oxidizer_mass:.2f} kg")
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Required O/F ratio", f"{ratio:.2f}")
                    c2.metric("Actual O/F ratio", f"{oxidizer_mass / fuel_mass:.3f}")
                    c3.metric("Initial usable propellant", f"{usable_initial:.2f} kg")
                if usable_initial < 0.99 * total_liquid:

                    st.warning(
                        f"{total_liquid - usable_initial:.2f} kg "
                        "of the initial liquid propellant cannot "
                        "be used at the required engine mixture ratio."
                    )

                if mass_target is not None:

                    if usable_initial < mass_target:

                        st.error(
                            "This design cannot meet the absolute "
                            "propellant mass objective, even with "
                            "perfect thermal management. Revise "
                            "the spacecraft configuration."
                        )
                    else:

                        st.success(
                            f"Initial usable propellant exceeds "
                            f"the minimum final mass objective by "
                            f"{usable_initial - mass_target:.2f} kg."
                        )

            with launch_slot:
                # LAUNCH MISSION
                st.caption(f"Ready reserve: {usable_initial:,.1f} kg · {system} · {effective_volume:.2f} m³ tank envelope")
                if mass_target is not None and usable_initial < mass_target:
                    st.warning("Initial usable reserve is below the mission’s mass objective. Adjust the loadout before launch.")
                challenge,launch=st.columns([3,2])
                surprise=challenge.checkbox("Challenge mode · unexpected attitude-control anomaly",False,key="surprise_"+selected_mission,
                     help="An undisclosed temporary disturbance changes thermal load and electrical supply. Choose a response at the event. Standard mission objectives are unchanged.")

                if launch.button("Launch Mission", type="primary", use_container_width=True):
                    launch_storage(selected_mission,preset,system,effective_volume,fuel_fraction,fill_fraction,
                        duration,power_budget,heat_flux,efficiency,environment,energy_budget,failure_day,
                        remaining_power_fraction,surprise,target,mass_target,design_mode,insulation_volume_fraction,total_volume)
        return

    # ACTIVE MISSION
    mission = st.session_state["active_mission"]
    metadata = st.session_state["mission_metadata"]
    target = metadata["target"]
    mass_target = metadata.get("mass_target", None)
    summary = mission.summary()
    failure_day = getattr(mission, "power_failure_day", None)
    score_now = calculate_score(mission, target, mass_target)
    finished = mission.completed or mission.failed
    stages=checkpoints(metadata["name"],mission.duration_days)
    with st.container(key="flight_nav"):
        automatic,guided,details=cockpit_navigation("storage",finished,bool(stages))
    st.session_state.setdefault("flight_cooling_cap",int(round(mission.cooler_power_fraction*100)))
    if not automatic:
        st.session_state.setdefault("mission_power_allocation",int(round(mission.fuel_power_fraction*100)))
    st.session_state.setdefault("flight_stance",mission.contingency_mode)
    st.session_state.setdefault("flight_attitude",mission.attitude)
    with st.container(key="flight_cockpit"):
        direct_command=storage_console(mission,metadata,st.session_state.get("flight_turns",[]),score_now)
    with st.container(key="flight_native_before"):
        st.header(metadata["name"])
        st.caption(f"Difficulty: " f"{metadata.get('difficulty', 'Custom')}")
        st.caption(metadata["description"])
        if mission.completed or mission.failed:
            awards=storage_awards(mission,score_now["success"])
            record_result(metadata["name"], score_now["success"],
                          f"{'Mission successful' if score_now['success'] else 'Objective not met'} · {score_now['total']:.0f}/100",
                          score_now["total"],awards)
            show_awards(awards)
            guesses=[t["Prediction correct"] for t in st.session_state.get("flight_turns",[]) if t.get("Prediction correct") is not None]
            if guesses:
                st.caption(f"Engineering predictions: {sum(guesses)} of {len(guesses)} correct. Independent of mission score.")
            (st.success if score_now["success"] else st.error)("FLIGHT COMPLETE · All objectives met" if score_now["success"] else "FLIGHT ENDED · Review your debrief")
        if len(st.session_state.get("mission_events", [])) > 1:
            st.caption("Last command · "+st.session_state["mission_events"][-1])
        if st.session_state.get("flight_feedback"):
            st.info(st.session_state["flight_feedback"])
        stage_panel(metadata["name"],mission.duration_days,mission.time/86400,ended=mission.completed or mission.failed)
        with st.expander("Flight resources and engineering status",expanded=False):
            # MISSION STATUS
            progress = min(1.0, mission.time / mission.duration_seconds)
            st.progress(float(progress), text=(f"Mission day {summary['day']:.2f} " f"of {mission.duration_days}"))
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Flight score", f"{score_now['total']:.0f}/100")
            c2.metric("Usable propellant", f"{summary['usable_propellant']:.2f} kg")
            c3.metric(
                "Usable retention",
                f"{summary['usable_retention']:.2f}%",
                delta=(
                    f"{summary['usable_retention'] - target:+.2f} "
                    "pp vs target"
                )
            )
            c4.metric("Energy consumed", f"{summary['energy_kwh']:.2f} kWh")
            if mass_target is not None:

                st.metric(
                    "Usable propellant mass objective",
                    f"{mission.usable_propellant():,.2f} kg",
                    delta=(
                        f"{mission.usable_propellant() - mass_target:+,.2f} "
                        "kg vs target"
                    )
                )
                st.progress(
                    float(np.clip(
                        mission.usable_propellant()
                        / mass_target,
                        0, 1
                    )),
                    text=(
                        f"Required usable propellant: "
                        f"{mass_target:,.0f} kg"
                    )
                )

            # ELECTRICAL RESOURCE STATUS

            if mission.energy_budget_kwh is not None:

                remaining_energy = max(0.0, mission.energy_budget_kwh - mission.total_energy())
                c1, c2 = st.columns(2)
                c1.metric("Remaining electrical energy", f"{remaining_energy:.2f} kWh")
                c2.metric("Current electrical power limit", f"{mission.available_power():.0f} W")
                if mission.energy_budget_kwh > 0:

                    st.progress(
                        float(np.clip(
                            mission.total_energy()
                            / mission.energy_budget_kwh,
                            0, 1
                        )),
                        text="Electrical energy budget consumed"
                    )

                pace=energy_pace(mission)
                if pace is not None and not (mission.completed or mission.failed):
                    if pace>mission.energy_budget_kwh+1e-6:
                        st.warning(f"Energy watch: at the average rate used so far, total demand would reach {pace:,.1f} kWh against a {mission.energy_budget_kwh:,.1f} kWh budget. Consider eco cooling.")
                    else:
                        st.caption(f"Energy pace on budget: {pace:,.1f} kWh projected if average consumption stays constant.")
                if remaining_energy <= 1e-6:

                    st.warning("Electrical energy budget exhausted. " "Active refrigeration is unavailable.")
            if mission.environment == "Lunar day/night":
                day = mission.time / 86400
                st.info(f"Lunar phase: {'Sunlit' if lunar_daylight(day) else 'Night'} · next transition on day {next_lunar_boundary(day):.2f}.")
            a,b=st.columns(2)
            a.metric("Fuel tank pressure",f"{mission.fuel.P/1000:.1f} kPa")
            b.metric("Oxygen tank pressure",f"{mission.oxidizer.P/1000:.1f} kPa")
        render_context(metadata["name"], "active")
        # LIVE POWER ALLOCATION
        st.divider()
        st.header("Choose your next command")
        available_power = mission.available_power()
        if failure_day is not None:

            if mission.time / 86400 >= failure_day:

                st.error("POWER SYSTEM FAILURE: " f"Electrical capacity reduced to " f"{available_power:.0f} W.")
            else:

                st.info(f"Power system failure scheduled " f"for mission day {failure_day}.")
    with st.container(key="flight_native_commands"):
        stance=mission.contingency_mode
        if mission.contingency_active() and not finished:
            stance=st.radio("Anomaly response",list(MODES),format_func=lambda v:{"uncontrolled":"Hold attitude","shade":"Deploy sunshade","sun_track":"Track sunlight"}[v],key="flight_stance",horizontal=True)
        attitude=st.radio("Cruise orientation",list(ATTITUDES),format_func=lambda v:{"nominal":"Nominal","shade":"Thermal shade","deep_shade":"Deep shade"}[v],key="flight_attitude",horizontal=True,disabled=finished or mission.contingency_active())
        available_power=mission.available_power(stance,attitude)

        with st.expander("Precision controls · keyboard and numeric settings",expanded=False):
            st.markdown("**Set the cooling power limit**")
            for col,(label,value) in zip(st.columns(3),[("Full cooling",100),("Eco cooling",50),("Standby",0)]):
                col.button(label,key="cooling_"+label,disabled=finished,on_click=st.session_state.__setitem__,
                           args=("flight_cooling_cap",value),width="stretch")
            cap=st.slider("Cooling power limit (% of available electrical power)",0,100,
                          step=5,key="flight_cooling_cap",disabled=finished)/100
            st.caption("A lower cap preserves electricity but can increase pressure and reduce usable liquid. Actual power use is limited by cooling demand.")
            recommended = (mission.recommended_power_fraction())
            if automatic:

                fuel_power_fraction = recommended
                st.info(f"Automatic allocation: " f"{recommended * 100:.2f}% to fuel.")
            else:
                for col,(label,value) in zip(st.columns(3),[("Prioritize fuel",80),("Split evenly",50),("Prioritize oxygen",20)]):
                    col.button(label,key="quick_"+label,disabled=finished,on_click=st.session_state.__setitem__,
                               args=("mission_power_allocation",value),width="stretch")
                fuel_power_fraction = st.slider(
                    "Send electrical power to fuel tank (%)",
                    min_value=0,
                    max_value=100,
                    step=1,
                    disabled=finished,
                    key="mission_power_allocation"
                ) / 100
            st.caption(
                f"Reference allocation: "
                f"{recommended * 100:.2f}% fuel, "
                f"{(1 - recommended) * 100:.2f}% oxidizer."
            )

        if mission.energy_budget_kwh is not None:

            if mission.total_energy() >= (mission.energy_budget_kwh - 1e-8):
                available_power = 0.0
        available_power *= cap
        fuel_power = (available_power * fuel_power_fraction)
        oxidizer_power = (available_power * (1 - fuel_power_fraction))
        multiplier = mission.heat_multiplier(stance,attitude)
        fuel_heat = (mission.fuel.Q_baseline * multiplier)
        oxidizer_heat = (mission.oxidizer.Q_baseline * multiplier)
        fuel_cooling, fuel_actual_power = (mission.fuel.cooling_rates(fuel_heat, fuel_power))
        oxidizer_cooling, oxidizer_actual_power = (mission.oxidizer.cooling_rates(oxidizer_heat, oxidizer_power))
        # The live physics preview gives a meaningful consequence before committing.
        st.subheader("Command preview")
        for tank,label,heat,cooling in [(mission.fuel,"Fuel",fuel_heat,fuel_cooling),
                                        (mission.oxidizer,"Oxygen",oxidizer_heat,oxidizer_cooling)]:
            balance = heat-cooling
            if balance>1e-8:
                st.warning(f"{label} tank · warming (+{balance:.2f} W). Pressure may rise until the relief valve vents.")
            else:
                st.success(f"{label} tank · cooling matches incoming heat.")
        if not finished:
            with st.expander("Why this command matters"):
                st.write("Heat that is not removed by refrigeration increases stored internal energy. "
                         "This changes temperature and pressure; venting may cost propellant. A watt of electrical power is not a watt of cooling.")
                tool_button("Refrigeration systems","preview_refrigeration")
                tool_button("Autonomous control","preview_control")
            if st.button("Simulate the next 24 hours (without advancing)",key="flight_forecast"):
                try:
                    with st.spinner("Comparing commands on copies of your spacecraft…"):
                        preview_mission=copy.deepcopy(mission)
                        preview_mission.contingency_mode=stance
                        preview_mission.attitude=attitude
                        predictions=forecast_commands(preview_mission,fuel_power_fraction,automatic,metadata.get("dt",600),cooler_power_fraction=cap)
                    if predictions:
                        st.dataframe(pd.DataFrame(predictions).round(3),hide_index=True,width="stretch")
                        st.caption("Model-based trial, not a committed command. The onboard allocation adapts at each time step; both trials use the same environment and energy budget. The reference trial uses full available power. A trial may end early if liquid is depleted.")
                except Exception as error:
                    st.warning(f"Forecast unavailable: {error}. Your spacecraft has not changed.")
        with st.expander("Detailed thermal and electrical balance"):
            c1, c2 = st.columns(2)
            for column, label, allocated, actual, heat, cooling in [
                (
                    c1,
                    "Fuel refrigeration",
                    fuel_power,
                    fuel_actual_power,
                    fuel_heat,
                    fuel_cooling
                ),
                (
                    c2,
                    "Oxidizer refrigeration",
                    oxidizer_power,
                    oxidizer_actual_power,
                    oxidizer_heat,
                    oxidizer_cooling
                )
            ]:

                with column:

                    st.write(f"**{label}**")
                    st.metric("Allocated electrical power", f"{allocated:.2f} W")
                    st.metric("Projected electrical consumption", f"{actual:.2f} W")
                    st.metric("Incoming heat", f"{heat:.3f} W")
                    st.metric("Available refrigeration", f"{cooling:.3f} W")
                    net_heat = heat - cooling
                    st.metric("Net heat entering tank", f"{net_heat:.3f} W")
                    if net_heat <= 1e-8:

                        st.success("Thermal balance achieved.")
                    else:

                        st.warning("Tank will continue heating.")
            unused_power = max(0.0, available_power - fuel_actual_power - oxidizer_actual_power)
            st.metric("Projected unused electrical power", f"{unused_power:.2f} W")
            st.caption(
                "Projected values use the current tank states. "
                "Actual cooling and power are recalculated "
                "during each integration interval."
            )

        # MISSION TIME ADVANCEMENT
        st.divider()
        st.subheader("Advance Mission")
        step_options = {
            "1 hour": 1 / 24,
            "6 hours": 6 / 24,
            "12 hours": 12 / 24,
            "1 day": 1.0,
            "3 days": 3.0,
            "7 days": 7.0,
            "Until mission end": max(
                0.0,
                mission.duration_days
                - mission.time / 86400
            )
        }

        if mission.environment == "Lunar day/night":
            step_options["Until next lunar phase"] = min(mission.duration_days - mission.time / 86400, next_lunar_boundary(mission.time / 86400) - mission.time / 86400)
        if failure_day is not None:

            days_until_failure = (failure_day - mission.time / 86400)
            if days_until_failure > 1e-8:

                step_options["Until power system failure"] = days_until_failure
        now=mission.time/86400
        next_stage=next_checkpoint(metadata["name"],mission.duration_days,now)
        if next_stage:
            step_options["Until next checkpoint"]=next_stage[0]-now
        step_label = st.selectbox(
            "Simulation advancement interval",
            list(step_options.keys()),
            index=list(step_options).index("Until next checkpoint") if guided and next_stage else 3,
            disabled=finished
        )

        requested=step_options[step_label]
        if direct_command:
            requested={"short":.25,"medium":1.,"long":7.,"checkpoint":(next_stage[0]-now if next_stage else mission.duration_days-now)}[direct_command]
        planned=bounded_interval(metadata["name"],mission.duration_days,now,requested,guided)
        if failure_day is not None and now<failure_day:
            planned=min(planned,failure_day-now)
        boundary=next_boundary(mission.contingency_window,now)
        if boundary is not None:planned=min(planned,boundary-now)
        if not finished:
            st.caption(f"Command will advance {planned:g} days to day {now+planned:g} at most; it stops earlier if a safety limit is reached.")
        prediction=st.selectbox("Optional: predict the command outcome",PREDICTIONS,key="flight_prediction",disabled=finished,
                                help="A fall means more than 0.1% of the usable liquid reserve at the start of this command is lost.")
        advance_clicked=st.button("Advance Mission", type="primary", use_container_width=True, disabled=finished)
    if advance_clicked or (direct_command and not finished):
        try:

            # Work on a copy so a numerical failure
            # cannot corrupt the saved mission.
            candidate = copy.deepcopy(mission)
            candidate.contingency_mode=stance
            candidate.attitude=attitude
            previous_day = candidate.time / 86400
            previous_vented = candidate.total_vented()
            previous_energy = candidate.total_energy()
            advance_days = planned
            # Pause at the power failure event so
            # the player can respond to the fault.

            if failure_day is not None:

                if previous_day < failure_day:

                    advance_days = min(advance_days, failure_day - previous_day)
            with st.spinner("Advancing spacecraft mission..."):
                candidate.advance(
                    days=advance_days,
                    fuel_power_fraction=fuel_power_fraction,
                    automatic=automatic,
                    dt=metadata.get("dt", 600),
                    cooler_power_fraction=cap
                )
            st.session_state["visual_before_storage"]={"time":candidate.time,"tanks":[
                {"fill":tank.snapshot()["liquid_fraction"],"pressure":tank.P/1000}
                for tank in (mission.fuel,mission.oxidizer)]}
            st.session_state["active_mission"] = candidate
            loss=mission.usable_propellant()-candidate.usable_propellant()
            vent=candidate.total_vented()-previous_vented
            before=mission.fuel.P/1000, mission.oxidizer.P/1000
            after=candidate.fuel.P/1000, candidate.oxidizer.P/1000
            if vent>0.001:
                feedback=f"Command result: {vent:.2f} kg escaped through pressure relief. A higher net heat load can force venting."
            elif loss>0.001:
                feedback=f"Command result: {loss:.2f} kg less usable liquid, even without appreciable venting. Some liquid became vapor, or the engine mixture became imbalanced."
            else:
                feedback="Command result: usable liquid reserve maintained. Your refrigeration strategy limited storage losses over this interval."
            result=prediction_result(prediction,mission.usable_propellant(),candidate.usable_propellant())
            if result is not None:
                feedback+=f" Prediction {'correct' if result[0] else 'not quite'}: {result[1].lower()}."
            st.session_state["flight_feedback"]=feedback+f" Tank pressure changes: fuel {after[0]-before[0]:+.1f}, oxygen {after[1]-before[1]:+.1f} kPa."
            new_day = candidate.time / 86400
            new_vented = (candidate.total_vented() - previous_vented)
            new_energy = (candidate.total_energy() - previous_energy)
            allocation_text = (
                "automatic allocation"
                if automatic
                else (
                    f"{fuel_power_fraction * 100:.0f}% "
                    "fuel power allocation"
                )
            )
            event = (
                f"Day {previous_day:.2f}–{new_day:.2f}: "
                f"{allocation_text}; "
                f"{new_vented:.3f} kg vented; "
                f"{new_energy:.2f} kWh consumed."
            )
            st.session_state["mission_events"].append(event)
            crossed=reached_checkpoints(metadata["name"],mission.duration_days,previous_day,new_day)
            if candidate.contingency_active()!=mission.contingency_active():
                notice="ATTITUDE ANOMALY: thermal load and electrical supply changed. Choose a response." if candidate.contingency_active() else "Attitude anomaly cleared; normal environment restored."
                st.session_state["mission_events"].append(notice)
                st.session_state["flight_feedback"]+=" "+notice

            if crossed:
                st.session_state["flight_feedback"]+=" Checkpoint: "+crossed[-1][1]+". "+crossed[-1][2]
            st.session_state.setdefault("flight_turns",[]).append({
                "Start day":previous_day,"End day":new_day,"Cooling cap (%)":cap*100,
                "Allocation":allocation_text,"Orientation":attitude,"Anomaly response":stance if mission.contingency_active() else "None","Usable change (kg)":-loss,"Vented (kg)":new_vented,
                "Energy (kWh)":new_energy,"Predicted":prediction,
                "Prediction correct":result[0] if result else None,
                "Achievements":storage_earned(mission,candidate,st.session_state.get("flight_turns",[])),
                "Checkpoints":", ".join(s[1] for s in crossed)})
            st.session_state.pop("flight_prediction",None)
            if failure_day is not None:

                if previous_day < failure_day <= new_day:

                    st.session_state["mission_events"].append(
                        f"Day {failure_day:.2f}: "
                        "POWER SYSTEM FAILURE. "
                        f"Available electrical power reduced "
                        f"to {candidate.available_power():.0f} W."
                    )

            if candidate.completed or candidate.failed:

                st.session_state["mission_events"].append(f"Day {new_day:.2f}: " f"{candidate.status}.")
            st.rerun()
        except Exception as error:

            st.error(f"Mission advancement failed: {error}. " "The previous mission state was preserved.")
    # Full historical plots and export tables are generated on demand.
    if details:
        with st.container(key="flight_native_after"):
            with st.expander("Detailed tank diagrams and sensor readings"):
                st.subheader("Tank status")
                c1, c2 = st.columns(2)
                with c1:
                    display_mission_tank(mission.fuel, "Fuel tank")
                with c2:
                    display_mission_tank(mission.oxidizer, "Oxygen tank")
            # ENGINEERING FEEDBACK
            st.divider()
            st.header("Flight engineer feedback")
            actual_ratio = mission.mixture_ratio_current()
            required_ratio = mission.mixture_ratio
            usable = mission.usable_propellant()
            total_liquid = (mission.fuel.m_liquid + mission.oxidizer.m_liquid)
            unusable = max(0.0, total_liquid - usable)
            with st.expander("Engine mixture diagnostics"):
                c1, c2, c3 = st.columns(3)
                c1.metric("Actual oxidizer/fuel ratio", f"{actual_ratio:.3f}")
                c2.metric("Required oxidizer/fuel ratio", f"{required_ratio:.3f}")
                c3.metric("Unusable excess liquid", f"{unusable:.2f} kg")
                st.write("Both liquids are needed at the engine's mixture ratio. Excess liquid of the other propellant is not usable for that burn.")
                tool_button("Propellant properties","mixture_tool")
            if actual_ratio > required_ratio * 1.01:

                st.warning(
                    "Fuel is the limiting propellant. "
                    "Additional fuel refrigeration may "
                    "improve usable propellant retention."
                )
            elif actual_ratio < required_ratio * 0.99:

                st.warning(
                    "Oxidizer is the limiting propellant. "
                    "Additional oxidizer refrigeration may "
                    "improve usable propellant retention."
                )
            else:

                st.success("The current propellant mixture is " "approximately balanced.")
            if unused_power > 1 and not finished:

                st.info(
                    "Some electrical power is unused. "
                    "Consider redistributing power toward "
                    "the tank with greater refrigeration demand."
                )

            if mission.usable_retention() < target:
                st.warning(
                    "Usable propellant retention is below "
                    "the mission target. In the current model, "
                    "lost or vaporized liquid cannot be "
                    "recovered through additional cooling."
                )

            if mass_target is not None:

                if usable < mass_target:

                    st.warning("Usable propellant mass is below " "the absolute mission objective.")
            if multiplier > 1.5:

                st.warning(f"Elevated thermal loading: " f"{multiplier:.2f} times baseline.")
            # MISSION HISTORY
            st.divider()
            st.header("Flight history")
            history = pd.DataFrame(mission.history)
            if "available_power" not in history.columns:

                history["available_power"] = mission.power_budget
                if failure_day is not None:

                    history.loc[
                        history["day"] >= failure_day,
                        "available_power"
        ] = (mission.power_budget * mission.power_remaining_fraction)
            # Limit displayed points for responsiveness.
            # Full-resolution data remains available.
            stride = max(1, int(np.ceil(len(history) / 1500)))
            plot_history = history.iloc[::stride].copy()
            if plot_history.index[-1] != history.index[-1]:
                plot_history = pd.concat([plot_history, history.iloc[[-1]]])
            # Preserve the exact power failure boundary
            # when reducing the number of plotted points.

            if failure_day is not None:

                before_failure = history[history["day"] < failure_day].tail(1)
                after_failure = history[history["day"] >= failure_day].head(1)
                plot_history = pd.concat([plot_history, before_failure, after_failure])
                plot_history = (plot_history .loc[~plot_history.index.duplicated()] .sort_index())
            plot_definitions = [
                (
                    [
                        (
                            "fuel_pressure",
                            "Fuel pressure",
                            "#9b59b6"
                        ),
                        (
                            "oxidizer_pressure",
                            "Oxidizer pressure",
                            "#3498db"
                        )
                    ],
                    "Tank Pressure",
                    "Pressure (kPa)",
                    P_max / 1000,
                    "Maximum allowable pressure"
                ),
                (
                    [
                        (
                            "fuel_temperature",
                            "Fuel temperature",
                            "#9b59b6"
                        ),
                        (
                            "oxidizer_temperature",
                            "Oxidizer temperature",
                            "#3498db"
                        )
                    ],
                    "Tank Temperature",
                    "Temperature (K)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "fuel_retention",
                            "Fuel retention",
                            "#9b59b6"
                        ),
                        (
                            "oxidizer_retention",
                            "Oxidizer retention",
                            "#3498db"
                        )
                    ],
                    "Individual Propellant Retention",
                    "Retention (%)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "usable_retention",
                            "Usable propellant",
                            "#2ecc71"
                        )
                    ],
                    "Usable Propellant Retention",
                    "Retention (%)",
                    target,
                    "Mission target"
                ),
                (
                    [
                        (
                            "fuel_power",
                            "Fuel electrical power",
                            "#9b59b6"
                        ),
                        (
                            "oxidizer_power",
                            "Oxidizer electrical power",
                            "#3498db"
                        ),
                        (
                            "total_power",
                            "Total electrical power",
                            "#e67e22"
                        ),
                        (
                            "available_power",
                            "Available electrical power",
                            "#e74c3c"
                        )
                    ],
                    "Electrical Power Consumption",
                    "Power (W)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "energy_kwh",
                            "Electrical energy",
                            "#e67e22"
                        )
                    ],
                    "Cumulative Electrical Energy",
                    "Energy (kWh)",
                    mission.energy_budget_kwh,
                    "Energy budget"
                ),
                (
                    [
                        (
                            "mixture_ratio",
                            "Actual mixture ratio",
                            "#3498db"
                        )
                    ],
                    "Oxidizer-to-Fuel Mixture Ratio",
                    "O/F ratio",
                    required_ratio,
                    "Required mixture ratio"
                ),
                (
                    [
                        (
                            "vented_mass",
                            "Total vented mass",
                            "#7f8c8d"
                        )
                    ],
                    "Cumulative Propellant Venting",
                    "Mass (kg)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "fuel_heat",
                            "Incoming heat",
                            "#e67e22"
                        ),
                        (
                            "fuel_cooling",
                            "Refrigeration",
                            "#9b59b6"
                        )
                    ],
                    "Fuel Tank Heat Balance",
                    "Heat transfer rate (W)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "oxidizer_heat",
                            "Incoming heat",
                            "#e67e22"
                        ),
                        (
                            "oxidizer_cooling",
                            "Refrigeration",
                            "#3498db"
                        )
                    ],
                    "Oxidizer Tank Heat Balance",
                    "Heat transfer rate (W)",
                    None,
                    None
                ),
                (
                    [
                        (
                            "usable_propellant",
                            "Usable propellant",
                            "#2ecc71"
                        )
                    ],
                    "Absolute Usable Propellant",
                    "Mass (kg)",
                    mass_target,
                    "Minimum required mass"
                ),
                (
                    [
                        (
                            "fuel_mass",
                            "Liquid fuel",
                            "#9b59b6"
                        ),
                        (
                            "oxidizer_mass",
                            "Liquid oxidizer",
                            "#3498db"
                        )
                    ],
                    "Individual Liquid Propellant Mass",
                    "Mass (kg)",
                    None,
                    None
                )
            ]
            # One useful plot by default rather than twelve charts on every game turn.
            names=[d[1] for d in plot_definitions]
            selected=st.selectbox("Inspect flight trend",names,index=3,key="flight_trend")
            i=names.index(selected)
            series,title,ylabel,limit,limit_name=plot_definitions[i]
            st.plotly_chart(mission_plot(plot_history,series,title,ylabel,limit,limit_name,
                                         failure_day=failure_day),width="stretch",key=f"mission_telemetry_{i}")
            # MISSION SCORING
            st.divider()
            st.header("Mission debrief" if finished else "Objective tracker")
            score = calculate_score(mission, target, mass_target)
            c1, c2 = st.columns(2)
            with c1:

                st.metric("Mission score" if finished else "Provisional mission score", f"{score['total']:.1f} / 100")
                st.progress(float(np.clip(score["total"] / 100, 0, 1)))
            with c2:

                if score["success"]:
                    st.success("MISSION SUCCESS: All mission " "requirements satisfied.")
                elif mission.failed:

                    st.error(f"MISSION FAILED: {mission.status}")
                elif mission.completed:

                    st.error(
                        "MISSION OBJECTIVE NOT MET: "
                        "The spacecraft completed its storage "
                        "period but did not satisfy all "
                        "performance requirements."
                    )
                else:

                    st.info("Mission still in progress.")
            scoring_table = pd.DataFrame({
                "Criterion": [
                    "Usable propellant retention",
                    "Absolute usable propellant mass",
                    "Mission completion",
                    "Pressure and power safety",
                    "Electrical energy efficiency"
                ],
                "Points earned": [
                    score["propellant"],
                    score["design"],
                    score["completion"],
                    score["safety"],
                    score["energy"]
                ],
                "Maximum points": [
                    score["retention_max"],
                    score["design_max"],
                    15,
                    10,
                    5
                ]
            })
            scoring_table = scoring_table[scoring_table["Maximum points"] > 0]
            with st.expander("Score breakdown", expanded=finished):
                st.dataframe(scoring_table.round(2), hide_index=True, use_container_width=True)
            # MISSION OBJECTIVE CHECKLIST
            st.subheader("Mission checklist")
            objectives = [
                (
                    "Complete the full mission duration",
                    mission.completed
                ),
                (
                    f"Retain at least {target}% of usable propellant",
                    score["retention_met"]
                ),
                (
                    "Remain below maximum tank pressure",
                    score["pressure_safe"]
                ),
                (
                    "Remain within electrical power limits",
                    score["power_safe"]
                ),
                (
                    "Remain within electrical energy budget",
                    score["energy_safe"]
                )
            ]

            if mass_target is not None:

                objectives.append((
                    f"Preserve at least {mass_target:,.0f} kg "
                    "of usable propellant",
                    score["mass_met"]
                ))
            for objective, passed in objectives:
                st.markdown(("✅ " if passed else "❌ " if finished else "○ ")+objective)
            if not finished:
                st.caption("Current status — all objectives must still be satisfied at mission end.")
            # THERMODYNAMIC VALIDATION

            with st.expander("Thermodynamic and Numerical Validation"):
                c1, c2, c3 = st.columns(3)
                c1.metric("Maximum mass residual", f"{summary['mass_error']:.3e} kg")
                c2.metric("Maximum energy residual", f"{summary['energy_error']:.3e} J")
                c3.metric("Maximum volume residual", f"{summary['volume_error']:.3e} m³")
                c1, c2, c3 = st.columns(3)
                c1.metric("Maximum tank pressure", f"{summary['max_pressure_kpa']:.2f} kPa")
                c2.metric("Peak electrical power", f"{summary['peak_power']:.2f} W")
                c3.metric("Second law satisfied", "Yes" if summary["second_law"] else "No")
                st.latex(r"\frac{dU_i}{dt}=" r"\dot{Q}_{in,i}" r"-\dot{Q}_{cool,i}" r"-\dot{m}_{vent,i}h_{v,i}")
                st.latex(r"\dot{W}_{fuel}+\dot{W}_{ox}" r"\leq \dot{W}_{available}")
                st.latex(r"m_{usable}=" r"(1+R)\min" r"\left(m_f,\frac{m_{ox}}{R}\right)")
                if failure_day is not None:

                    st.latex(
                        r"\dot{W}_{available}(t)="
                        r"\begin{cases}"
                        r"\dot{W}_0,&t<t_f\\"
                        r"f_{remaining}\dot{W}_0,&t\geq t_f"
                        r"\end{cases}"
                    )

                if metadata.get("insulation_volume_fraction", 0) > 0:
                    st.latex(
                        r"V_{effective}=V_{total}"
                        r"\left[1-0.20\max"
                        r"\left(0,1-\frac{q}{q_{baseline}}\right)"
                        r"\right]"
                    )

            # MISSION EVENT LOG

            command_log(st.session_state.get("flight_turns",[]),"storage")
            with st.expander("Mission Event Log"):
                for event in reversed(st.session_state["mission_events"]):
                    st.write(event)
            # DATA EXPORT
            st.divider()
            st.subheader("Flight record")
            summary_export = summary.copy()
            summary_export["mission_name"] = metadata["name"]
            summary_export["difficulty"] = metadata.get("difficulty")
            summary_export["propellant_system"] = metadata.get("system")
            summary_export["retention_target"] = target
            summary_export["mass_target"] = mass_target
            summary_export["effective_volume"] = metadata.get("effective_volume")
            summary_export["total_volume"] = metadata.get("total_volume")
            summary_export["heat_flux"] = metadata.get("heat_flux")
            summary_export["insulation_volume_fraction"] = (metadata.get("insulation_volume_fraction"))
            summary_export["power_failure_day"] = failure_day
            summary_export["mission_score"] = score["total"]
            summary_export["mission_success"] = score["success"]
            summary_export["power_constraint_satisfied"] = (score["power_safe"])
            summary_export["energy_constraint_satisfied"] = (score["energy_safe"])
            c1, c2 = st.columns(2)
            with c1:

                st.download_button(
                    "Download Mission Telemetry",
                    data=history.to_csv(index=False),
                    file_name="mission_telemetry.csv",
                    mime="text/csv",
                    use_container_width=True
                )

            with c2:

                st.download_button(
                    "Download Mission Summary",
                    data=pd.DataFrame(
                        [summary_export]
                    ).to_csv(index=False),
                    file_name="mission_summary.csv",
                    mime="text/csv",
                    use_container_width=True
                )

            # RESET MISSION
            st.divider()
            confirm_reset = st.checkbox("Confirm reset of current mission")
            if st.button("Return to Mission Selection", disabled=not confirm_reset, use_container_width=True):
                for key in [
                    "active_mission",
                    "mission_metadata",
                    "mission_events",
                    "mission_power_allocation",
                    "mission_automatic",
                    "flight_feedback","flight_turns","flight_cooling_cap","flight_prediction","flight_guided"
                ]:

                    st.session_state.pop(key, None)
                st.rerun()
            # MODEL ASSUMPTIONS
            st.caption(
                "Mission assumptions: rigid spherical tanks, "
                "homogeneous equilibrium, idealized pressure "
                "relief, fractional-Carnot refrigeration, "
                "fixed tank geometry and no engine consumption "
                "during the storage phase. Mission targets, "
                "insulation volume penalties and scoring weights "
                "are educational design criteria, not certified "
                "spacecraft requirements."
            )
