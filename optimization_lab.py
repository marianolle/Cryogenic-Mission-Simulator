"""Interactive constrained design optimization and trade-space exploration."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from optimization_model import DesignConfig, GOALS, search, select_design, verify_design
from monte_model import ideal_split

LABELS = {"total_volume":"Tank volume [m³]","layers":"MLI layers","power_W":"Rated power [W]",
    "fuel_volume_pct":"Fuel volume [%]","dry_mass_kg":"Estimated dry mass [kg]",
    "launch_mass_kg":"Estimated loaded storage mass [kg]","energy_kWh":"Electricity [kWh]",
    "usable_kg":"Final usable propellant [kg]","retention_pct":"Usable retention [%]",
    "vented_kg":"Mass vented [kg]","usable_lost_kg":"Usable propellant lost [kg]",
    "fuel_heat_W":"Fuel heat leak [W]","oxidizer_heat_W":"Oxidizer heat leak [W]"}


@st.cache_data(show_spinner=False,max_entries=6)
def solve(config):
    return search(config)


@st.cache_data(show_spinner=False,max_entries=24)
def verify(config,values):
    return verify_design(config,pd.Series(dict(values)))


def render_optimization_lab():
    st.title("Engineering Optimization Laboratory")
    st.write("Select a mission, design constraints and a search space. The optimizer evaluates "
             "candidate tank systems and identifies the feasible designs with the best engineering trade-offs.")
    with st.form("opt_design"):
        a,b,c=st.columns(3)
        with a:
            st.markdown("**Mission**")
            system=st.selectbox("Propellant system",["Hydrolox","Methalox"])
            days=st.slider("Mission duration [days]",5,180,30,5)
            environment=st.selectbox("Thermal environment",["Constant","Sinusoidal","Step disturbance"])
            outage=st.checkbox("Scheduled power fault")
            fault_day=st.number_input("Power fault day",0,180,10)
            fault_remaining=st.slider("Power remaining after fault [%]",0,100,50,5)/100
            fill=st.slider("Initial liquid volume [%]",30,82,80)/100
        with b:
            st.markdown("**Design search bounds**")
            volume=st.slider("Combined tank volume [m³]",.5,10.,(2.,4.),.25)
            layers=st.slider("MLI layers",5,100,(10,60),5)
            power=st.slider("Rated electrical supply [W]",0,3000,(200,1400),50)
            offset=st.slider("Fuel split variation about ideal [percentage points]",0,10,4)/100
            levels=st.selectbox("Grid values per variable",[3,5,7,9],index=1)
            st.caption(f"Up to {levels**4:,} unique candidates; both tanks use the same layer count.")
        with c:
            st.markdown("**Mission requirements**")
            retention=st.slider("Minimum usable retention [%]",0,100,90)
            usable=st.number_input("Minimum final usable propellant [kg]",0.,10000.,600.,50.)
            mass_cap=st.checkbox("Limit loaded storage mass")
            mass=st.number_input("Maximum loaded mass [kg]",0.,20000.,1200.,50.)
            energy_cap=st.checkbox("Limit consumed electricity")
            energy=st.number_input("Maximum electricity [kWh]",0.,20000.,400.,50.)
            vent_cap=st.checkbox("Limit vented mass")
            vent=st.number_input("Maximum vented mass [kg]",0.,10000.,25.,5.)
        with st.expander("Material and thermal assumptions"):
            x,y,z=st.columns(3)
            hot=x.number_input("External boundary temperature [K]",150.,450.,294.4,5.)
            wall=y.number_input("Aluminum wall thickness [mm]",1.,20.,3.,.5)
            coeff=z.number_input("Power hardware mass allowance [kg/kW]",0.,200.,20.,5.)
            efficiency=st.slider("Cryocooler efficiency [% of Carnot]",5,50,20)/100
            st.caption("These are illustrative design parameters, not structural sizing or manufacturer hardware data.")
        submitted=st.form_submit_button("Run design optimization",type="primary")
    if submitted:
        cfg=DesignConfig(system=system,days=days,volume_range=volume,layer_range=layers,power_range=power,
            split_offset=offset,levels=levels,fill=fill,efficiency=efficiency,hot=hot,wall_mm=wall,
            power_mass_coeff=coeff,environment=environment,outage_day=fault_day if outage else 999.,
            outage_fraction=fault_remaining,target_retention=retention,target_usable=usable,
            max_launch_mass=mass if mass_cap else None,max_energy=energy if energy_cap else None,
            max_vented=vent if vent_cap else None)
        try:
            with st.spinner("Evaluating transient missions and non-dominated designs…"):
                st.session_state["opt_result"]=(cfg,solve(cfg))
        except (ValueError,RuntimeError) as exc:
            st.error(f"Optimization could not run: {exc}")
    if "opt_result" not in st.session_state:
        st.info("Run the design search to compare feasible systems and choose a preferred trade-off.")
        return
    cfg,(data,reference,errors)=st.session_state["opt_result"]
    data=data.copy()
    data["fuel_volume_pct"]=100*data.fuel_volume_fraction
    data["status"]=data.feasible.map({True:"Feasible",False:"Infeasible"})
    data.loc[data.pareto,"status"]="Pareto-optimal"
    data["design_id"]=data.index+1
    st.caption(f"Last run: {cfg.system} · {cfg.days:g} days · {cfg.target_retention:g}% retention and "
               f"{cfg.target_usable:g} kg final usable propellant required · ideal fuel split {100*ideal_split(cfg.system):.2f}%")
    a,b,c=st.columns(3)
    a.metric("Designs evaluated",f"{len(data):,}")
    b.metric("Feasible designs",f"{data.feasible.sum():,}")
    c.metric("Non-dominated designs",f"{data.pareto.sum():,}")
    goal=st.radio("Design objective",GOALS,index=0,horizontal=True,key="opt_goal")
    chosen=select_design(data,goal)
    tab1,tab2,tab3=st.tabs(["Trade space","Design selection","Verification"])
    with tab1:
        if chosen is None:
            st.warning("No tested design satisfies all constraints. Widen the design bounds or relax a requirement.")
        x=st.selectbox("Horizontal axis",["launch_mass_kg","dry_mass_kg","energy_kWh","power_W","total_volume","layers"],format_func=LABELS.get)
        y=st.selectbox("Vertical axis",["energy_kWh","usable_kg","retention_pct","vented_kg","usable_lost_kg","launch_mass_kg"],format_func=LABELS.get)
        fig=px.scatter(data,x=x,y=y,color="status",hover_data=["design_id","layers","power_W","fuel_volume_pct","retention_pct","usable_kg"],
            labels=LABELS,color_discrete_map={"Infeasible":"#9ca3af","Feasible":"#3182bd","Pareto-optimal":"#16a085"})
        if chosen is not None:
            fig.add_trace(go.Scatter(x=[data.loc[chosen,x]],y=[data.loc[chosen,y]],mode="markers",
                name="Objective recommendation",marker=dict(symbol="star",size=18,color="#ff9f1c",line=dict(width=1,color="#333"))))
        fig.add_trace(go.Scatter(x=[reference[x]],y=[reference[y]],mode="markers",name="Reference",
            marker=dict(symbol="diamond",size=12,color="#8e44ad")))
        st.plotly_chart(fig,width="stretch")
        st.caption("A Pareto-optimal design cannot improve estimated loaded mass, electricity, final usable propellant "
                   "or vented mass without worsening at least one other objective (within the tested grid).")
        violations={"Liquid depletion":int(data.depleted.sum()),"Retention requirement":int((~data.retention_ok).sum()),
            "Final usable mass requirement":int((~data.usable_ok).sum()),"Loaded mass limit":int((~data.mass_ok).sum()),
            "Electricity limit":int((~data.energy_ok).sum()),"Vented mass limit":int((~data.vent_ok).sum())}
        st.plotly_chart(px.bar(x=list(violations),y=list(violations.values()),labels={"x":"Constraint","y":"Designs violating constraint"}),width="stretch")
        st.caption("Counts overlap because a design can violate multiple constraints.")
        columns=["design_id","total_volume","layers","power_W","fuel_volume_pct","dry_mass_kg","launch_mass_kg",
                 "retention_pct","usable_kg","energy_kWh","vented_kg","status"]
        st.dataframe(data[columns].rename(columns=LABELS),hide_index=True,width="stretch")
    with tab2:
        if chosen is not None:
            options=[int(i) for i in data.index[data.pareto]]
            selected=st.selectbox("Inspect a Pareto design",options,index=options.index(chosen),
                format_func=lambda i:f"Design {i+1} — {data.loc[i,'total_volume']:.2f} m³, {data.loc[i,'layers']:.0f} layers, {data.loc[i,'power_W']:.0f} W",
                key=f"opt_selection_{cfg}_{goal}")
            row=data.loc[selected]
            a,b,c,d=st.columns(4)
            a.metric("Loaded mass",f"{row.launch_mass_kg:.1f} kg")
            b.metric("Usable propellant",f"{row.usable_kg:.1f} kg")
            c.metric("Usable retention",f"{row.retention_pct:.2f}%")
            d.metric("Electrical energy",f"{row.energy_kWh:.1f} kWh")
            st.caption("Reference: 2.874 m³, 30 MLI layers, 500 W, ideal fuel split; evaluated under the same mission and thermal model.")
            fields=["total_volume","layers","power_W","fuel_volume_pct","dry_mass_kg","launch_mass_kg",
                "fuel_heat_W","oxidizer_heat_W","energy_kWh","usable_kg","retention_pct","vented_kg","usable_lost_kg"]
            ref=reference.copy();ref["fuel_volume_pct"]=100*ref.fuel_volume_fraction
            st.dataframe(pd.DataFrame({"Parameter":[LABELS[k] for k in fields],
                "Reference":[ref[k] for k in fields],"Selected design":[row[k] for k in fields]}),hide_index=True,width="stretch")
            components=["wall_mass_kg","insulation_mass_kg","power_hardware_kg","initial_propellant_kg"]
            massframe=pd.DataFrame({"Component":["Tank walls","MLI","Power hardware allowance","Initial propellant"],
                "Reference":[ref[k] for k in components],"Selected design":[row[k] for k in components]})
            st.plotly_chart(px.bar(massframe.melt(id_vars="Component",var_name="Design",value_name="Mass [kg]"),
                x="Design",y="Mass [kg]",color="Component",barmode="stack"),width="stretch")
        else:
            selected=None
            st.info("A recommendation is intentionally withheld until there is a feasible design.")
    with tab3:
        st.write("Ensemble conservation residuals (maximum across all evaluated designs)")
        st.json({k:float(v) for k,v in errors.items()})
        if selected is not None:
            row=data.loc[selected]
            result=verify(cfg,tuple((k,float(row[k])) for k in ("total_volume","fuel_volume_fraction","power_W","fuel_heat_W","oxidizer_heat_W")))
            st.write("Selected design: independent original HEOS tank simulation")
            pairs=["retention_pct","usable_kg","energy_kWh","vented_kg","peak_pressure_kPa"]
            st.dataframe(pd.DataFrame({"Metric":pairs,"Interpolated search":[row[k] for k in pairs],
                "Original HEOS":[result[k] for k in pairs],"Absolute difference":[abs(row[k]-result[k]) for k in pairs]}),hide_index=True,width="stretch")
            agrees=all(abs(row[k]-result[k])<.01 for k in pairs)
            satisfies=(result["completed"] and result["retention_pct"]>=cfg.target_retention-1e-6
                and result["usable_kg"]>=cfg.target_usable-1e-6 and (cfg.max_energy is None or result["energy_kWh"]<=cfg.max_energy+1e-6)
                and (cfg.max_vented is None or result["vented_kg"]<=cfg.max_vented+1e-6)
                and (cfg.max_launch_mass is None or row.launch_mass_kg<=cfg.max_launch_mass+1e-6))
            if agrees and satisfies: st.success("Independent HEOS check agrees with the search and meets the selected constraints.")
            else: st.warning("The scalar check differs or a constraint is not met; review this design before selecting it.")
            st.write({k:result[k] for k in ("mass_error_kg","energy_error_J","volume_error_m3","second_law","completed")})
            h=result["history"]
            for a,b,label in [("fuel_pressure","oxidizer_pressure","Pressure [kPa]"),("fuel_mass","oxidizer_mass","Liquid mass [kg]")]:
                fig=go.Figure([go.Scatter(x=h.day,y=h[a],name="Fuel"),go.Scatter(x=h.day,y=h[b],name="Oxidizer")])
                fig.update_layout(xaxis_title="Mission day",yaxis_title=label)
                st.plotly_chart(fig,width="stretch")
            st.download_button("Download verified trajectory",h.to_csv(index=False),"optimized_trajectory.csv","text/csv")
    with st.expander("Optimization model and assumptions"):
        st.latex(r"m_{loaded}=m_{wall}+m_{MLI}+k_{power}P_{rated}+m_{liquid,0}+m_{vapor,0}")
        st.latex(r"\min\; (m_{loaded}, E_{electric}, -m_{usable,final}, m_{vented})")
        st.write("The spherical aluminum wall thickness is prescribed, not calculated for structural loading. "
                 "MLI mass and steady heat leakage use the earlier thermal-network model, with thickness proportional to layer count "
                 "and the fluid at initial saturation temperature. These heat loads are then multiplied by the selected mission "
                 "environment profile; the transient wall and full cycle models are not integrated into the ensemble. "
                 "Cryocooler power uses fractional-Carnot COP and demand-proportional allocation. The mass allowance is linear in rated "
                 "electrical power and excludes spacecraft structure, batteries, radiator design and other subsystems. "
                 "The electricity and venting limits filter designs after simulation, rather than rationing electricity during simulation. "
                 "Retention is relative to initial usable mass, so the absolute final usable mass requirement is also important. "
                 "Balanced selection minimizes equal-weight normalized distance to the ideal objectives among feasible Pareto designs. "
                 "Grid search establishes optimality only among tested candidates; refine bounds and resolution for follow-up studies.")
    st.download_button("Download all evaluated designs",data.to_csv(index=False),"engineering_design_search.csv","text/csv")
    st.download_button("Download Pareto designs",data[data.pareto].to_csv(index=False),"engineering_pareto_designs.csv","text/csv")
