"""Mission-first presentation, contextual engineering tools and session records."""
import copy
import base64
from pathlib import Path
import streamlit as st
import pandas as pd
from gameplay import checkpoints, next_checkpoint
from campaign import career,EQUIPMENT
from progress_store import write_progress
from mission_scenarios import MARS, LUNAR, REFUEL, DEEP

FLIGHTS = [
    (MARS, "Mars transfer", "180 DAYS · EXPERT", "Protect the burn reserve on a long coast.",
     "90% retained · 5,000 kg usable", "mars"),
    (LUNAR, "Lunar depot", "90 DAYS · ADVANCED", "Survive alternating sunlight and low-power nights.",
     "90% retained · 2,800 kg usable", "moon"),
    (REFUEL, "Orbital refueling", "4 HOURS · EXPERT", "Chill the lines, then transfer a balanced load.",
     "500 kg methalox / 150 kg hydrolox delivered", "orbit"),
    (DEEP, "Deep space", "180 DAYS · EXPERT", "Respond to a scheduled electrical fault.",
     "85% retained · 1,300 kg usable", "deep"),
]

TOOLS = [
    ("Propellant properties", "Advanced Thermodynamics Laboratory", "Phase changes, saturation and equations of state"),
    ("Insulation design", "Advanced Thermal Management Laboratory", "Heat leaks, radiation and thermal bridges"),
    ("Refrigeration systems", "Advanced Refrigeration & Zero-Boil-Off Laboratory", "Cooling cycles and electrical demand"),
    ("Systems diagnostics", "Spacecraft AI & System Health Monitoring", "Sensor faults, predictions and maintenance"),
    ("Risk analysis", "Monte Carlo & Sensitivity Analysis Laboratory", "Uncertainty and sensitivity"),
    ("Autonomous control", "Model Predictive Control Laboratory", "Forecast-based power allocation"),
    ("Vehicle trade studies", "Engineering Optimization Laboratory", "Propellant, energy, mass and insulation trade-offs"),
    ("Experimental evidence", "Experimental Validation", "Compare model predictions with NASA measurements"),
    ("Tank simulator", "Single Tank Laboratory", "Explore a single storage vessel"),
    ("Compare strategies", "Simulation Comparison", "Passive storage versus active cooling"),
    ("Transient control", "Dynamic Thermal Management", "Investigate time-dependent thermal control"),
    ("Investigation archive", "Engineering Investigations", "Review the original engineering experiments"),
]

HINTS = {
    MARS: ("Insulation versus storage volume", "A lower heat leak protects the reserve, but thicker insulation reduces the space available for liquid.", "Insulation design"),
    LUNAR: ("Plan for lunar night", "Sunlight increases the heat load; night reduces available power. Watch thermal balance before advancing into a new phase.", "Risk analysis"),
    REFUEL: ("Chill before transferring", "Warm transfer lines add energy to cold liquid and can cause flashing. Condition both lines before opening the transfer path.", "Refrigeration systems"),
    DEEP: ("Prepare for the power fault", "Hydrogen requires much more electrical power per watt of cooling than oxygen. Preserve the limiting propellant when power drops.", "Autonomous control"),
}

def style():
    st.markdown("""<style>
    .block-container {max-width: 1250px; padding-top: 2rem; padding-bottom: 3rem;}
    [data-testid="stSidebar"] {border-right: 1px solid rgba(113,160,201,.24);}
    [data-testid="stMetric"] {border: 1px solid rgba(113,160,201,.24); border-radius: 12px; padding: 12px; min-height: 88px;}
    [data-testid="stMetricValue"] {font-size: 1.65rem;}
    [data-testid="stHeading"] h1 {font-size: clamp(1.7rem,4vw,2.55rem); letter-spacing: -.035em;}
    [data-testid="stHeading"] h2 {font-size: 1.4rem; letter-spacing: -.02em;}
    [data-testid="stExpander"] {border-radius: 12px;}
    .flight-hero {position:relative; overflow:hidden; border-radius:20px; padding:36px; min-height:245px;
       border:1px solid #29405e; background:radial-gradient(ellipse at 88% 35%,#284f70 0%,#0c2038 35%,#081324 70%); color:#eff6ff; }
    .flight-hero:after {content:""; position:absolute; right:-42px; top:14px; width:240px; height:240px; border-radius:50%;
       background:radial-gradient(circle at 32% 25%,#8baec2,#36556f 30%,#142941 61%,#071021 79%);
       box-shadow: -9px -4px 30px #7dc9e42d; opacity:.72; pointer-events:none;}
    .flight-hero .hero-content {position:relative; z-index:1; max-width:650px;}
    .flight-hero h1 {font-size:clamp(2rem,5vw,3.1rem); color:#f1f7ff; line-height:1.09; margin:7px 0 13px; padding:0; letter-spacing:-.045em;}
    .flight-hero p {color:#c1d6ea; font-size:1.05rem; max-width:540px; margin:0;}
    .flight-hero .flight-label {color:#78d9ec; font-size:.77rem; font-weight:650; letter-spacing:.14em;}
    .mission-cover {height:92px; border-radius:10px; position:relative; overflow:hidden; margin-bottom:1rem; background:linear-gradient(110deg,#0a1527,#162e46);}
    .mission-cover:before {content:""; display:block; position:absolute; width:105px;height:105px;border-radius:50%;right:18px; top:8px; box-shadow:0 0 24px #ffffff24;}
    .mission-cover.mars {background:linear-gradient(105deg,#111a30,#63311d);}
    .mission-cover.mars:before {background:radial-gradient(circle at 30% 25%,#f9ce9c,#bd633f 40%,#491c19 78%);}
    .mission-cover.moon:before {background:radial-gradient(circle at 35% 28%,#e7ebec,#929eab 35%,#253142 78%);}
    .mission-cover.orbit {background:linear-gradient(115deg,#0a1a31,#174676);}
    .mission-cover.orbit:before {background:radial-gradient(circle at 30% 25%,#cee7fa,#387bb1 40%,#153858 75%);}
    .mission-cover.deep {background:radial-gradient(ellipse at 75% 55%,#684f8b,#242341 45%,#0b152a 77%);}
    .mission-cover.deep:before {width:4px;height:4px;right:40%;top:45%;background:white;box-shadow:0 0 18px 7px #f4e2ff, -65px -23px 0 #8abccf, 70px 22px 0 #c6b2eb;}
    .mission-cover:before {animation:planet-drift 9s ease-in-out infinite alternate;}
    .mission-cover:hover:before {filter:brightness(1.2);}
    @keyframes planet-drift {to {transform:translate(-7px,-7px);}}
    .mission-cover:after {content:"";position:absolute;left:9%;top:45%;width:85%;height:48%;border:1px solid #d4e7ff3c;border-radius:50%;transform:rotate(-12deg);}
    .flight-callout {border-left:3px solid #38bdf8;padding:10px 14px;background:#38bdf80d;border-radius:4px;}
    @media(prefers-reduced-motion:reduce){.mission-cover:before{animation:none}}
    @media(max-width:720px){.flight-hero {padding:24px;min-height:220px}.flight-hero:after{opacity:.23}}
    </style>""", unsafe_allow_html=True)

def route(page, mission=None, tool=None):
    """Callbacks run before widgets render; leave the actual mission object untouched."""
    st.session_state.navigation = page
    if mission and not active():
        st.session_state.mission_selection = mission
    if tool:
        m = st.session_state.get("active_mission")
        r = st.session_state.get("refuel_mission")
        fluid = m.fuel.fluid if m else r.tanks["donor_fuel"].fluid if r else None
        system = m.system if m and hasattr(m,"system") else r.system if r else None
        keys = {"Advanced Thermodynamics Laboratory":"thermo_fluid",
                "Advanced Thermal Management Laboratory":"thermal_fluid",
                "Advanced Refrigeration & Zero-Boil-Off Laboratory":"refrig_fluid"}
        if fluid and page in keys: st.session_state[keys[page]]=fluid
        if system and page=="Monte Carlo & Sensitivity Analysis Laboratory": st.session_state.mc_system=system

def finish_to_board():
    """Only exposed after a run ends; retain the recorded outcome."""
    for key in ("active_mission","mission_metadata","mission_events","mission_power_allocation",
                "mission_automatic","flight_feedback","refuel_mission","refuel_feedback",
                "flight_turns","refuel_turns","flight_cooling_cap","flight_prediction","flight_guided","refuel_guided","flight_stance",
                "refuel_console_run","refuel_flow_control","refuel_line_control"):
        st.session_state.pop(key,None)
    route("Home")

def active():
    return "active_mission" in st.session_state or "refuel_mission" in st.session_state

def record_result(name, success, detail, value=0., awards=()):
    """Retain best scored outcome, preferring successful missions."""
    records=st.session_state.setdefault("flight_records",{})
    previous=records.get(name)
    rank=(bool(success),float(value))
    if not previous or rank>(previous["success"],previous.get("value",-1)):
        records[name]={"success":bool(success),"detail":detail,"value":float(value),"awards":list(awards)}
    if success and previous and previous["success"]:
        records[name]={**records[name],"awards":list(dict.fromkeys(previous.get("awards",[])+list(awards)))}
    if records.get(name)!=previous or (success and previous and set(awards)-set(previous.get("awards",[]))):
        st.session_state["progress_warning"]=write_progress(records)

def active_name():
    if "refuel_mission" in st.session_state: return REFUEL
    return st.session_state.get("mission_metadata",{}).get("name","Mission")

def tool_button(label, key):
    page=next(page for name,page,_ in TOOLS if name==label)
    st.button(label+" ↗",key=key,on_click=route,args=(page,None,label),width="stretch")

def render_toolkit():
    st.caption("Optional engineering workbench · independent studies, not changes to the active spacecraft.")
    for i in range(0,len(TOOLS),3):
        for col,(name,page,description) in zip(st.columns(3),TOOLS[i:i+3]):
            with col:
                st.markdown(f"**{name}**")
                st.caption(description)
                key="home_launch_07" if name=="Propellant properties" else "tool_"+page
                st.button("Open tool",key=key,on_click=route,args=(page,None,name),width="stretch")

def render_home():
    # Reuse the original spacecraft illustration at a small size for the mission board.
    ship=base64.b64encode((Path(__file__).parent/"console_frontend"/"board_ship.webp").read_bytes()).decode()
    st.markdown("<style>:root{--board-ship:url(data:image/webp;base64,"+ship+")}"+"""
    .flight-hero{isolation:isolate;overflow:hidden;background:radial-gradient(ellipse at 88% 35%,#315b78,#101f37 46%,#071221 80%)!important}
    .flight-hero .hero-content{max-width:63%}
    .board-craft{position:absolute;right:2%;top:-18%;height:142%;width:40%;z-index:2;background:var(--board-ship) center/contain no-repeat;pointer-events:none;filter:drop-shadow(0 7px 10px #0008);animation:ship-hover 7s ease-in-out infinite alternate}
    .mission-cover{height:92px!important;isolation:isolate;background-image:radial-gradient(circle at 16% 21%,#e0f5ff 0 1px,transparent 2px),radial-gradient(circle at 41% 73%,#b4d5e9 0 1px,transparent 2px),radial-gradient(ellipse at 90% 42%,#315875,#0d182c 68%)!important}
    .mission-cover.mars{background-color:#482b2e}.mission-cover:after{border:0!important;transform:none!important;left:3%!important;top:-12%!important;width:78%!important;height:124%!important;background:var(--board-ship) center/contain no-repeat;filter:drop-shadow(0 4px 4px #0009);animation:ship-hover 8s ease-in-out infinite alternate}
    @keyframes ship-hover{to{transform:translateY(-4px) rotate(-1deg)}}
    @media(prefers-reduced-motion:reduce){.board-craft,.mission-cover:after{animation:none}}@media(max-width:700px){.board-craft{opacity:.35}.flight-hero .hero-content{max-width:100%}}
    </style>""",unsafe_allow_html=True)
    st.markdown("""<style>.flight-hero{padding:22px;min-height:148px}.flight-hero h1{font-size:2.4rem;margin:5px 0}.flight-hero p{font-size:.92rem}.flight-hero:after{width:180px;height:180px;top:-8px}.mission-cover{height:65px;margin-bottom:0}[data-testid="stMetric"]{min-height:56px;padding:5px 12px}[data-testid="stMetricValue"]{font-size:1.2rem}.block-container{max-width:1500px;padding-top:2.3rem;padding-bottom:1rem;}</style>""",unsafe_allow_html=True)
    # Keep the markup separate from Markdown parsing; indented HTML became code.
    st.html(
        '<div class="flight-hero"><div class="hero-content">'
        '<div class="flight-label">AME 310 · ENGINEERING THERMODYNAMICS I</div>'
        '<h1>Cryogenic Mission Simulator</h1>'
        '<p>Keep the next burn alive. Build a spacecraft, preserve its propellant, and manage power through real thermal challenges.</p>'
        '</div><div class="board-craft" aria-hidden="true"></div></div>'
    )
    records=st.session_state.get("flight_records",{})
    if active():
        st.info("Active flight: "+active_name()+" · Your spacecraft state is preserved when you use the workbench.")
        st.button("Resume flight",type="primary",key="resume_home",on_click=route,args=("Mission Mode",),width="stretch")
    st.markdown("### Choose your mission")
    victories=sum(records.get(name,{}).get('success',False) for name,*_ in FLIGHTS)
    st.progress(victories/4,text=f"Flight campaign · {victories} of 4 featured missions accomplished")
    if victories==4: st.success("Campaign complete — all four featured missions accomplished.")
    wins,rank=career(records)
    st.metric("Flight rank",rank)
    with st.expander("Equipment hangar"):
        st.markdown("**Equipment hangar**")
        for count,label,flux,_ in EQUIPMENT:
            st.write(("✓ Unlocked" if wins>=count else f"🔒 Complete {count} featured mission{'s' if count>1 else ''}")+f" · {label} · {flux:.2f} W/m²")

    for row in (FLIGHTS,):
        for col,(name,title,duration,description,goal,planet) in zip(st.columns(4),row):
            with col:
                with st.container(border=True):
                    st.markdown(f'<div class="mission-cover {planet}"></div>',unsafe_allow_html=True)
                    st.markdown(f"### {title}")
                    st.caption(duration)
                    st.write(description)
                    st.markdown(f"**Objective:** {goal}")
                    if name in records:
                        (st.success if records[name]["success"] else st.info)(records[name]["detail"])
                        if records[name].get("awards"):
                            st.caption(" · ".join(records[name]["awards"]))
                    st.button("Brief mission",key="brief_"+planet,type="primary",disabled=active(),
                              on_click=route,args=("Mission Mode",name),width="stretch")
    st.button("More missions & free play",key="more_missions",on_click=route,args=("Mission Mode",),width="stretch")
    with st.expander("Engineering workbench — explore the science behind the missions"):
        render_toolkit()
    with st.expander("Spacecraft system overview"):
        from home_lab import spacecraft_schematic
        st.plotly_chart(spacecraft_schematic(),width="stretch")
        st.caption("Educational engineering simulator. The mission engine uses thermodynamic mass and energy balances; the spacecraft and limits are illustrative.")

def render_context(name, stage):
    heading,message,tool=HINTS.get(name,("Protect your burn reserve",
        "Balance refrigeration demand against available electricity. Watch which liquid limits the engine mixture.","Propellant properties"))
    with st.expander("Flight engineer · "+heading,expanded=False):
        st.write(message)
        tool_button(tool,"context_"+stage+tool)
        st.caption("You can return to the flight without losing the current spacecraft state.")


def forecast_commands(mission, fraction, automatic, dt, days=1.0, cooler_power_fraction=1.0):
    """Run two genuine short simulations on copies, without committing a flight command."""
    horizon=min(days,(mission.duration_seconds-mission.time)/86400)
    if horizon<=0 or mission.failed or mission.completed:
        return []
    results=[]
    for label,use_auto,split,cap in (("Current command",automatic,fraction,cooler_power_fraction),
                                  ("Onboard allocation at full available power",True,mission.recommended_power_fraction(),1.0)):
        trial=copy.deepcopy(mission)
        trial.advance(horizon,split,automatic=use_auto,dt=dt,cooler_power_fraction=cap)
        results.append({"Strategy":label,"Hours simulated":(trial.time-mission.time)/3600,
                        "Usable reserve [kg]":trial.usable_propellant(),
                        "Energy used [kWh]":trial.total_energy()-mission.total_energy(),
                        "Vented [kg]":trial.total_vented()-mission.total_vented(),
                        "Status":trial.status})
    return results


def stage_panel(name,duration,now,unit="day",ended=False):
    stages=checkpoints(name,duration)
    if not stages:return
    done=[s for s in stages if s[0]<=now+1e-8]
    next_stage=next_checkpoint(name,duration,now)
    st.progress(len(done)/len(stages),text=f"Checkpoints: {len(done)} of {len(stages)} reached")
    if done:
        st.caption(f"Last checkpoint · {done[-1][1]}")
    if next_stage and not ended:
        st.markdown(f"**Next checkpoint · {unit.title()} {next_stage[0]:g}: {next_stage[1]}**")
        st.caption(next_stage[2])
    with st.expander("Flight itinerary"):
        for time,title,brief in stages:
            st.write(("✓" if time<=now+1e-8 else "○")+f" {unit.title()} {time:g} — {title}")
            st.caption(brief)

def show_awards(awards):
    if awards:
        st.markdown("**Flight distinctions**")
        for award in awards: st.success(award)

def command_log(turns,key):
    if not turns:return
    with st.expander("Command journal"):
        st.dataframe(pd.DataFrame(turns),hide_index=True,width="stretch")
        st.download_button("Download command journal",pd.DataFrame(turns).to_csv(index=False),
                           f"{key}_commands.csv","text/csv",key=key+"_journal_download")


def cockpit_navigation(mode, finished, guided_available=True):
    """One compact native navigation row; advanced engineering view is opt-in.

    Native command widgets remain mounted, so switching views preserves their
    values and the browser component continues using the same authoritative state.
    """
    a,b,c,d=st.columns([1.15,1.25,1.4,1.4])
    with a:
        if finished:
            st.button("Choose another mission",key="completed_board" if mode=="storage" else "refuel_completed_board",
                      on_click=finish_to_board,width="stretch")
        else:
            st.button("Mission board",key="cockpit_board",on_click=route,args=("Home",),width="stretch")
    details=b.toggle("Engineering view",key="flight_details",help="Open full forecasts, scientific graphs, reports and precision controls.")
    automatic=False
    if mode=="storage":
        automatic=c.checkbox("Onboard allocation",key="mission_automatic",disabled=finished,
                             help="Automatically distribute cooling power between tanks.")
    else:
        c.caption("Docking operations")
    guided=d.checkbox("Pause at checkpoints",value=True,key="flight_guided" if mode=="storage" else "refuel_guided",disabled=finished) if guided_available else False
    # Streamlit key-based container classes allow a single UI mode without
    # duplicating any solver or command-handling logic.
    css = """
    <style>
    .block-container {max-width:1600px;padding:2.2rem 1rem .5rem;}
    [data-testid="stMainBlockContainer"] > div {gap:.3rem;}
    [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap:.55rem;}
    .st-key-flight_nav [data-testid="stHorizontalBlock"] {gap:.5rem;align-items:center;}
    </style>
    """
    if not details:
        css += """<style>.st-key-flight_native_before,.st-key-flight_native_after,.st-key-flight_native_commands{display:none!important;}
        [data-testid="stMainBlockContainer"] {padding-top:2.3rem!important;padding-bottom:.4rem!important;}
        </style>"""
    else:
        css += "<style>.st-key-flight_cockpit{display:none!important;}</style>"
    st.markdown(css,unsafe_allow_html=True)
    return automatic,guided,details
