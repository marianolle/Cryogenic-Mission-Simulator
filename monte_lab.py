"""Interactive mission Monte Carlo, uncertainty and sensitivity laboratory."""
from dataclasses import replace
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from monte_model import (MonteConfig,INPUTS,LABELS,OUTPUTS,OUT_LABELS,ideal_split,
                         run_monte,simulate_batch,nominal_inputs,sensitivity,tornado,wilson,design_bounds)

BLUE="#38bdf8"; ORANGE="#f59e0b"; GRAY="#94a3b8"


@st.cache_data(show_spinner=False)
def _run(c,n):
    return run_monte(c,n)


@st.cache_data(show_spinner=False)
def _tornado(c,outcome):
    return tornado(c,outcome)


def chart(x,y,height=380):
    fig=go.Figure()
    fig.update_layout(xaxis_title=x,yaxis_title=y,height=height,
                      margin=dict(l=10,r=10,t=20,b=15),legend=dict(orientation="h",y=1.12))
    return fig


def line(fig,x,y,name,color=BLUE,dash="solid"):
    fig.add_scatter(x=x,y=y,name=name,mode="lines",line=dict(color=color,dash=dash,width=2))


def band(fig,x,lo,hi,name,color="rgba(56,189,248,0.16)"):
    fig.add_scatter(x=x,y=lo,mode="lines",line=dict(width=0),hoverinfo="skip",showlegend=False)
    fig.add_scatter(x=x,y=hi,mode="lines",line=dict(width=0),fill="tonexty",fillcolor=color,name=name,hoverinfo="skip")


def show(fig,key):
    st.plotly_chart(fig,use_container_width=True,key=key)


def render_monte_lab():
    st.title("Monte Carlo & Sensitivity Analysis Laboratory")
    st.write("Quantify dual-tank mission risk under uncertain insulation, refrigeration, power "
             "availability and propellant storage parameters. Each trial integrates mass and energy "
             "conservation with tabulated HEOS saturation properties.")
    a,b,c=st.columns(3)
    system=a.selectbox("Propellant system",["Hydrolox","Methalox"],key="mc_system")
    duration=b.slider("Mission duration [days]",5,180,30)
    samples=c.selectbox("Monte Carlo cases",[100,500,1000,5000,10000],index=3,key="mc_samples")
    st.caption(f"{system} uses the required oxidizer-to-fuel mass ratio and separate liquid tanks. "
               "Usable propellant is limited by whichever tank has less propellant relative to that ratio.")
    with st.form("mc_configuration"):
        st.subheader("Nominal mission configuration")
        a,b,c=st.columns(3)
        volume=a.number_input("Combined inner tank volume [m³]",.2,20.,2.874,.1,format="%.3f")
        fill=b.slider("Initial fill [% liquid volume]",50.,85.,80.,1.)/100
        split_default=ideal_split(system)
        split=c.slider("Fuel volume allocation [%]",10.,90.,round(split_default*100,2),.01,key="mc_split_"+system)/100
        a,b,c=st.columns(3)
        power=a.number_input("Available electrical power [W]",0.,10000.,500.,50.)
        efficiency=b.slider("Cryocooler fraction of Carnot [%]",10.,50.,20.,1.)/100
        rejection=c.slider("Heat rejection temperature [K]",200.,380.,311.,1.)
        a,b,c=st.columns(3)
        heat=a.slider("Common nominal heat-load multiplier",.2,3.,1.,.05)
        environment=b.selectbox("Thermal environment",["Constant","Sinusoidal","Step disturbance"])
        auto=c.checkbox("Automatic demand-based allocation",True)
        a,b,c=st.columns(3)
        manual=a.slider("Manual fuel power allocation [%] (if automatic off)",0.,100.,90.,1.)/100
        use_budget=b.checkbox("Enforce cumulative energy budget",False)
        budget=c.number_input("Energy budget [kWh]",0.,50000.,500.,50.)
        st.subheader("Uncertainty ranges")
        st.caption("Independent symmetric bounded inputs. Percentage uncertainties are relative to the nominal "
                   "value; fill, split and sink temperature use additive bounds.")
        a,b,c=st.columns(3)
        heat_unc=a.slider("Common heat uncertainty ±%",0.,60.,25.,5.)/100
        differential=b.slider("Independent fuel / oxidizer heat uncertainty ±%",0.,40.,10.,5.)/100
        power_unc=c.slider("Available power uncertainty ±%",0.,60.,20.,5.)/100
        a,b,c=st.columns(3)
        eff_unc=a.slider("Cryocooler efficiency uncertainty ±%",0.,50.,20.,5.)/100
        vol_unc=b.slider("Combined volume uncertainty ±%",0.,40.,10.,5.)/100
        fill_unc=c.slider("Fill uncertainty ±percentage points",0.,8.,3.,1.)/100
        a,b,c=st.columns(3)
        split_unc=a.slider("Fuel split uncertainty ±percentage points",0.,8.,2.,1.)/100
        sink_unc=b.slider("Heat rejection uncertainty ±K",0.,40.,10.,5.)
        distribution=c.selectbox("Continuous input distribution",["Uniform","Triangular"])
        st.subheader("Contingencies and mission success")
        a,b,c=st.columns(3)
        outage_prob=a.slider("Probability of electrical power outage [%]",0.,100.,10.,5.)/100
        outage_day=b.number_input("Outage onset [mission day]",0.,180.,10.,1.)
        remaining=c.slider("Power remaining after outage [%]",0.,100.,50.,5.)/100
        a,b,c=st.columns(3)
        target=a.slider("Minimum usable propellant retention [%]",0.,100.,80.,1.)
        mass_target=b.number_input("Minimum final usable propellant [kg]",0.,20000.,0.,25.)
        dt=c.selectbox("Integration time step [hours]",[1,3,6,12],index=1)
        seed=st.number_input("Random seed",0,99999,42)
        run=st.form_submit_button("Run Monte Carlo analysis",type="primary")
    cfg=MonteConfig(system=system,days=duration,power_W=power,efficiency=efficiency,
                    total_volume=volume,fill=fill,fuel_fraction=split,rejection_K=rejection,heat_factor=heat,
                    heat_unc=heat_unc,differential_unc=differential,power_unc=power_unc,
                    efficiency_unc=eff_unc,volume_unc=vol_unc,fill_unc=fill_unc,split_unc=split_unc,
                    rejection_unc=sink_unc,outage_probability=outage_prob,outage_day=outage_day,
                    remaining_power=remaining,environment=environment,automatic=auto,
                    fuel_power_fraction=manual,energy_budget_kwh=budget if use_budget else None,
                    retention_target=target,mass_target_kg=mass_target,dt_hours=dt,
                    distribution=distribution,seed=int(seed))
    if run:
        try:
            with st.spinner(f"Integrating {samples:,} dual-tank storage simulations..."):
                results=_run(cfg,samples)
            st.session_state["mc_latest"]=(cfg,samples,results)
        except (ValueError,RuntimeError) as e:
            st.error(str(e))
    saved=st.session_state.get("mc_latest")
    if not saved:
        st.info("Set the conditions and run the analysis. A seed makes each ensemble reproducible.")
        return
    if saved[:2]!=(cfg,samples):
        st.info("Settings changed. Run the analysis again to display results for this configuration.")
        return
    render_results(cfg,samples,saved[-1])


def render_results(cfg,n,result):
    f=result["results"];hist=result["history"];success_count=int(f.success.sum())
    lo,hi=wilson(success_count,n)
    st.divider()
    st.subheader("Mission uncertainty results")
    a,b,c,d=st.columns(4)
    a.metric("Mission success",f"{100*success_count/n:.1f}%")
    b.metric("Median usable retention",f"{f.retention_pct.median():.2f}%")
    c.metric("5th-percentile retention",f"{f.retention_pct.quantile(.05):.2f}%")
    d.metric("Liquid depletion",f"{100*f.depleted.mean():.1f}%")
    st.caption(f"Success = both tanks retain liquid through day {cfg.days:g}, at least "
               f"{cfg.retention_target:g}% of initial usable mass remains, and final usable mass ≥ "
               f"{cfg.mass_target_kg:g} kg. Estimated success proportion 95% Wilson interval: "
               f"{100*lo:.1f}–{100*hi:.1f}% (sampling uncertainty only).")
    tab1,tab2,tab3,tab4=st.tabs(["Risk & distributions","Global sensitivity","Local sensitivity","Policy comparison & data"])
    with tab1:
        a,b=st.columns(2)
        with a:
            fig=chart("Final usable retention [%]","Cases")
            fig.add_histogram(x=f.retention_pct,nbinsx=40,marker_color=BLUE,name="Cases")
            fig.add_vline(x=cfg.retention_target,line_dash="dash",line_color=ORANGE,annotation_text="Target")
            show(fig,"mc_retention_hist")
        with b:
            fig=chart("Final usable retention [%]","Cumulative probability")
            x=np.sort(f.retention_pct.to_numpy()); y=np.arange(1,n+1)/n
            line(fig,x,y,"Empirical CDF");fig.add_vline(x=cfg.retention_target,line_dash="dash",line_color=ORANGE)
            show(fig,"mc_cdf")
        fig=chart("Mission day","Usable propellant retained [%]")
        band(fig,hist.day,hist.p05,hist.p95,"5th–95th percentile")
        band(fig,hist.day,hist.p25,hist.p75,"25th–75th percentile","rgba(56,189,248,.25)")
        line(fig,hist.day,hist.p50,"Median")
        fig.add_hline(y=cfg.retention_target,line_dash="dash",line_color=ORANGE)
        show(fig,"mc_evolution")
        a,b=st.columns(2)
        with a:
            fig=chart("Electricity consumed [kWh]","Cases")
            fig.add_histogram(x=f.energy_kWh,nbinsx=35,marker_color=BLUE)
            show(fig,"mc_energy_hist")
        with b:
            fig=chart("Total vented mass [kg]","Cases")
            fig.add_histogram(x=f.vented_kg,nbinsx=35,marker_color=ORANGE)
            show(fig,"mc_vent_hist")
        st.write(f"At least one tank vented in **{100*f.relief_opened.mean():.1f}%** of cases. "
                 "The modeled relief valve holds pressure at 250 kPa, so pressure-limit reliability "
                 "cannot be evaluated independently with this idealized relief model.")
        st.markdown("**Ensemble convergence**")
        idx=np.unique(np.r_[np.arange(1,n+1,max(1,n//200)),n])-1
        cum=f.success.to_numpy().cumsum();estimate=cum[idx]/(idx+1)
        bounds=np.array([wilson(int(cum[i]),int(i+1)) for i in idx])
        fig=chart("Number of sampled cases","Estimated mission success [%]")
        band(fig,idx+1,100*bounds[:,0],100*bounds[:,1],"95% Wilson interval")
        line(fig,idx+1,100*estimate,"Running estimate")
        show(fig,"mc_convergence")
    with tab2:
        st.subheader("Global rank correlation")
        outcome=st.selectbox("Outcome to explain",OUTPUTS,format_func=OUT_LABELS.get,key="mc_sens_out")
        ranks=sensitivity(f,outcome)
        good=ranks.dropna(subset=["rho"]).sort_values("abs_rho")
        if len(good):
            fig=go.Figure(go.Bar(x=good.rho,y=good.label,orientation="h",
                marker_color=[BLUE if x>0 else ORANGE for x in good.rho]))
            fig.update_layout(xaxis_title="Spearman rank correlation ρ",xaxis_range=[-1,1],
                              height=430,margin=dict(l=5,r=10,t=20,b=10))
            show(fig,"mc_rank")
            top=ranks.dropna(subset=["rho"]).iloc[0]
            st.write(f"Strongest observed association: **{top.label}** (ρ = {top.rho:+.3f}).")
        else: st.info("No rank correlations are defined because the selected output or inputs are constant.")
        st.dataframe(ranks[["label","rho"]],hide_index=True,use_container_width=True)
        param=st.selectbox("Inspect one uncertain input",INPUTS,format_func=LABELS.get,key="mc_scatter_param")
        # deterministic display downsampling only; correlations use every row
        view=f.iloc[np.linspace(0,n-1,min(n,2000),dtype=int)]
        fig=chart(LABELS[param],OUT_LABELS[outcome])
        fig.add_scatter(x=view[param],y=view[outcome],mode="markers",
                        marker=dict(color=np.where(view.success>0,BLUE,ORANGE),size=5,opacity=.5),
                        name="Sampled cases")
        show(fig,"mc_scatter")
        st.caption("Signed Spearman coefficients measure monotonic association over the selected distributions. "
                   "They are not Sobol variance shares and do not prove causal influence. "
                   "Constant inputs/outputs have undefined correlation; scatter display is downsampled at 2,000 points.")
    with tab3:
        st.subheader("One-at-a-time sensitivity")
        target=st.selectbox("Tornado outcome",OUTPUTS[:-1],format_func=OUT_LABELS.get,key="mc_local_out")
        t,base=_tornado(cfg,target)
        st.metric("Deterministic nominal outcome (no outage)",f"{base:.3f}")
        if len(t):
            t=t.sort_values("spread")
            fig=go.Figure()
            fig.add_bar(y=t.label,x=t.low-base,orientation="h",name="Low input bound",marker_color=BLUE)
            fig.add_bar(y=t.label,x=t.high-base,orientation="h",name="High input bound",marker_color=ORANGE)
            fig.update_layout(barmode="overlay",xaxis_title="Change from nominal: "+OUT_LABELS[target],
                              height=430,margin=dict(l=5,r=10,t=20,b=10),legend=dict(orientation="h",y=1.1))
            show(fig,"mc_tornado")
            st.dataframe(t[["label","low","base","high","spread"]],hide_index=True,use_container_width=True)
        else: st.info("All input bounds are fixed; no sensitivity perturbations.")
        st.caption("Each input is separately moved to its low/high bound while all others stay nominal. "
                   "For outages, compare no outage versus an outage. Tornado widths depend on selected bounds "
                   "and do not measure interaction effects.")
    with tab4:
        st.subheader("Shared power strategy comparison")
        manual=st.slider("Comparison fixed fuel power allocation [%]",0.,100.,90.,1.,key="mc_policy_manual")/100
        if st.button("Compare policies on identical random cases",key="mc_compare"):
            with st.spinner("Rerunning the same sampled missions..."):
                alt=replace(cfg,automatic=not cfg.automatic,fuel_power_fraction=manual)
                res=simulate_batch(alt,f[list(INPUTS)],history=False)
            st.session_state["mc_policy"]=(cfg,n,manual,res)
        saved=st.session_state.get("mc_policy")
        if saved and saved[:3]==(cfg,n,manual):
            other=saved[-1]["results"]
            names=["Automatic" if cfg.automatic else "Fixed "+str(round(cfg.fuel_power_fraction*100))+"% fuel",
                   "Fixed "+str(round(manual*100))+"% fuel" if cfg.automatic else "Automatic"]
            st.dataframe(pd.DataFrame([{"Policy":name,"Success [%]":100*x.success.mean(),
                     "Median retention [%]":x.retention_pct.median(),"Median energy [kWh]":x.energy_kWh.median()}
                    for name,x in zip(names,[f,other])]),hide_index=True)
            delta=other.retention_pct-f.retention_pct
            st.metric("Median paired change in usable retention",f"{delta.median():+.2f} percentage points")
            st.caption("Same initial sample vector and outage event in both policies; differences reflect allocation only.")
        st.markdown("**Numerical conservation checks**")
        st.write(f"Maximum mass residual: {result['mass_error']:.2e} kg · "
                 f"energy ledger residual: {result['energy_error']:.2e} J · "
                 f"volume residual: {result['volume_error']:.2e} m³ · "
                 f"state-energy interpolation residual: {result['state_energy_error']:.2e} J.")
        st.caption("1025-node HEOS saturation tables per fluid; temperature recovered from rigid tank internal energy. "
                   "Use a smaller time step to test integration convergence. Results are conditional on the assumed "
                   "input distributions, ideal relief, and modeled electrical contingency—not calibrated flight reliability.")
        st.dataframe(f.head(100),hide_index=True,use_container_width=True)
        st.download_button("Download all Monte Carlo samples and outcomes",f.to_csv(index=False),
                           "monte_carlo_mission_samples.csv","text/csv")
        st.download_button("Download percentile histories",hist.to_csv(index=False),
                           "monte_carlo_retention_percentiles.csv","text/csv")
        st.download_button("Download global sensitivity coefficients",
                           pd.concat([sensitivity(f,x).assign(outcome=x) for x in OUTPUTS]).to_csv(index=False),
                           "monte_carlo_sensitivity.csv","text/csv")
