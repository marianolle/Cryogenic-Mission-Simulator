# Cryogenic Mission Simulator — AME 310

## Run
From this folder, install dependencies with `python3 -m pip install -r requirements.txt`, then run `python3 -m streamlit run app.py`.

## Code map
- `app.py`: Streamlit entry point and navigation.
- `thermo_model.py`: HEOS, Van der Waals and Peng–Robinson EOS, equilibrium and storage property calculations.
- `thermodynamics_lab.py`: Interactive advanced thermodynamics laboratory.
- `test_thermo.py`: Numerical tests for the new laboratory.
- `smoke_test_app.py`: Streamlit navigation and interaction smoke tests.
- `baseline.py`: Shared baseline parameters in SI units.
- `tank_model.py`: Constant-load equilibrium tank models and conservation checks.
- `dynamic_tank_model.py`: Time-stepping tank model with variable heat loads and PI refrigeration.
- `mission_engine.py`: Coupled fuel and oxidizer storage through a shared electrical budget.
- `single_tank_lab.py`: Single-tank inputs, visualization and results.
- `comparison_lab.py`: Side-by-side comparison of two tank configurations.
- `dynamic_lab.py`: Variable heat loads and controller settings.
- `mission_lab.py`: Mission presets, user controls, scoring and results.
- `home_lab.py`: Application overview and navigation.
- `investigations_lab.py`: Interactive parameter sweeps using the tank model.
- `validation_lab.py`: Experimental comparison displays and error metrics.
- `experimental_validation.py`: Standalone NASA comparison and tank-wall sensitivity calculations.
- `Propellant_Selection_Inv1.py`: Standalone investigation of propellant selection.
- `investigation_2.py`: Standalone heat leakage sweep.
- `investigation_3.py`: Standalone tank size sweep.
- `Investigation_4.py`: Standalone initial fill fraction sweep.
- `Invesitgation_5.py`: Standalone relief pressure sweep.
- `Investigation_6.py`: Standalone partial refrigeration sweep.
- `investigation_7.py`: Standalone dynamic control and convergence investigations.
- `investigation_8.py`: Standalone spacecraft power allocation investigation.
- `test_mission.py`: Standalone mission engine example.

## Model assumptions
Rigid spherical tanks, pure fluids in uniform liquid-vapor equilibrium, prescribed heat leakage, ideal saturated vapor relief, fractional Carnot refrigeration, no propellant consumption. The experimental wall model is separate.

## Organization
The app imports the lab modules and shared model files. Standalone investigations remain in the same folder so their imports work; run them individually to reproduce plots. The empty insulation placeholder was removed.

## Verification
Formatting was checked against the original Python abstract syntax trees before adding documentation. All files compile. The advanced lab was subsequently tested as described below.

## Advanced thermodynamics laboratory (December 15, 2026)
- Choose oxygen, hydrogen or methane and adjust the subcritical saturation temperature and mass quality.
- Compare HEOS and two cubic models using equilibrium saturation pressure and phase density. Van der Waals saturation uses Maxwell's equal-area construction; Peng–Robinson saturation uses CoolProp's PR backend.
- Explore temperature–pressure and pressure–density diagrams, HEOS enthalpy–entropy and quality curves, and latent heat near the critical point.
- Run the existing HEOS rigid-tank model with a selectable constant cooling fraction and duration. Inspect temperature, pressure, mass, density, enthalpy, entropy and latent heat; export CSV.
- The lab's cubic models are educational comparisons. The actual tank/mission engine remains HEOS-based. Solid phase, supercritical storage and experimental validation of the cubic models are outside this lab's scope. HEOS differences are model-to-model comparisons, not experimental error.

### Verification
Tested in Python 3.12 with CoolProp 8.1.0, Streamlit 1.68.0 and Plotly 7.2.0:
- `python -m compileall -q .`
- `python -m unittest test_thermo -v` (all three numerical test groups passed; all three fluids)
- `python smoke_test_app.py` (all eight pages and new lab boundary temperatures, raw EOS, history controls, and home navigation passed)
- `python test_mission.py` (original 30-day mission completed with 61.052978% usable retention and 323.682458 kWh, matching the previous project output).

The original solvers and standalone investigations are unchanged. All app pages were smoke-tested, but not every original interactive configuration or standalone investigation was rerun.

## Advanced thermal management laboratory (December 15, 2026)

Open **Advanced Thermal Management Laboratory** from the sidebar or home page.

- `thermal_model.py`: high-vacuum heat transfer network in SI units. Equal
  diffuse-gray shields model radiation; conduction-only effective spacer k
  models solid conduction; supports and penetrations use series bulk and
  contact resistances. The spherical wall has finite heat capacity and
  spherical conduction plus internal convection resistance. A backward-Euler
  wall balance is coupled (fluid temperature frozen over each interval) to the
  existing HEOS `CryogenicTank` step model, including ideal relief venting.
- `thermal_lab.py`: input controls, steady mechanism breakdown, time history,
  original constant-heat-leak comparison, CSV exports, steady layer/power
  sweep with minimum sampled layer count under a power constraint, and
  transient insulation mass versus liquid mass saved comparison at a common time.
- `test_thermal.py`: independent balance tests, physical trends, three fluids
  with three power levels, baseline regression, depletion and time-step
  sensitivity.
- `smoke_test_thermal.py`: navigation, three fluid simulations, layer sweep
  and two-design transient mass comparison.

**Model scope:** material properties and blanket parameters are illustrative
engineering inputs and have not been calibrated to experiments. This model
assumes high vacuum, no residual gas conduction, equal-area gray shields,
a fixed spacer conduction-only conductivity, constant averaged properties,
no solar view-factor solution, and a lumped outer tank wall. Real MLI
performance depends heavily on layer density, compression, interfaces,
seams and vacuum conditions. Changing layer count at fixed blanket thickness
isolates radiation; it is not a validated MLI layer-density correlation.
Zero shield layers still retain the prescribed spacer conduction pathway.
The estimated MLI mass is a per-layer shield/spacer budget, excluding any
fixed blanket cover hardware. The cryocooler remains fractional-Carnot,
with the existing engine preventing active subcooling. This is not a
flight design or a structural safety assessment.

The new laboratory runs the advanced thermal network in a single-tank
simulation; the original mission mode and previous investigations retain
their prescribed heat-leak behavior so previously reported results are
unaffected. The baseline comparison uses the original constant flux and
parasitic fraction rather than assuming MLI properties for that historical
baseline.

Reference for MLI mechanisms and the importance of layer density:
NASA, *Thermal Performance of Cryogenic Multilayer Insulation at Various
Layer Spacings*, https://ntrs.nasa.gov/citations/20100034929 .
The model here uses simplified radiation and resistance equations, not
that paper's experimentally fitted correlations.

Run tests from this directory:
```bash
python -m unittest test_thermal test_thermo -v
python smoke_test_thermal.py
python smoke_test_app.py
python test_mission.py
```

Example steady-state mean boundary 294.4 K, baseline 1.437 m³ inner volume,
30 shields, 25 mm blanket, emissivity 0.05 and conduction-only spacer
k=0.00012 W/(m K): oxygen 8.74 W, hydrogen 11.01 W, methane 8.02 W;
the original prescribed heat leakage is 12.11 W for each. These are
model calculations for illustrative parameters, not validated losses.

## Advanced refrigeration and zero-boil-off laboratory (December 15, 2026)

Open **Advanced Refrigeration & Zero-Boil-Off Laboratory** from the sidebar or home page.

- `refrigeration_model.py`: HEOS real-fluid refrigerant state calculations for
  a closed recuperated reverse Brayton cycle (compression, aftercooling,
  counterflow recuperation, turbine expansion, cold heat exchanger) and
  recuperated Joule–Thomson cycle (compression, aftercooling, optional external
  precooling, recuperation, isenthalpic valve, cold heat exchanger, return
  warming). Includes compressor and expander isentropic efficiencies, motor
  efficiency, turbine work recovery, exchanger approach temperatures,
  discretized internal recuperator pinch and component/system energy and
  entropy balances. Infeasible cycles are excluded rather than assigned
  artificial cooling or negative COP.
- `refrigeration_lab.py`: component settings, cycle COP and ZBO electrical
  comparison, T–s/P–h state point diagrams, pressure-ratio screening,
  mass-flow calculations, state and sweep CSVs, and power-limited transient
  storage for all three refrigeration models.
- `test_refrigeration.py` and `smoke_test_refrigeration.py`: tests for
  conservation, phase/feasibility checks, three propellants and navigation,
  pressure sweep and storage UI.

**Cycle assumptions:** idealized steady single-stream cycles, no pressure
losses, no ancillary loads, no component flow-rate or pressure hardware
limits. Refrigerant is independent of stored propellant. The default JT
configuration uses hydrogen for the LH2 temperature and nitrogen for LOX
and methane. The optional auxiliary precooler consumes electricity modeled
using a fractional-Carnot COP at 3 K below the selected precool temperature;
the return stream may absorb ambient heat before compression. All examples
are conceptual closed-cycle calculations, not a liquefaction plant, actual
compressor selection, or validated hardware performance. The model includes
no ortho/para conversion or detailed refrigerant mixture behavior.

The recuperator duty is limited by endpoint enthalpy differences and an
81-point approximate internal pinch check; exchanger effectiveness scales
that feasible duty. For storage, the existing HEOS equilibrium tank/relief
solver uses a COP map evaluated at 25 saturation temperatures from initial
to relief, with interpolation and infeasible intervals disabled at their
nodes. The refrigerator cannot subcool the fluid. A fixed load may be the
historical baseline, an advanced default-design **steady** heat leak at
294.4 K, or a custom constant load. This lab does not modify the original
mission engine, original investigations or the transient wall-network lab.
No-venting is reported separately from full heat balance / strict zero-boil-off.
A run may terminate early when liquid is depleted.

Example original heat load 12.112 W, rejection reservoir 311 K:
oxygen ZBO power ~148.28 W (20% Carnot), 140.57 W (default reverse Brayton)
and 1306.73 W (default JT including precooling). Hydrogen ~864.11 W,
1647.75 W and 44000.53 W respectively. These values reflect chosen
educational configurations and do not establish that one cycle technology
is generally better than another. The very high default JT hydrogen
requirement should prompt a design sweep and reconsideration of staging.

Background:
NIST, Cryogenics: Cryocoolers, https://trc.nist.gov/cryogenics/cryocoolers.html
DOE, Combined Reverse-Brayton Joule Thompson Hydrogen Liquefaction Cycle,
https://www.hydrogen.energy.gov/docs/hydrogenprogramlibraries/pdfs/progress05/v_e_1_shimko.pdf
CoolProp HEOS documentation, https://coolprop.org/coolprop/HighLevelAPI.html

Run:
```bash
python -m unittest test_refrigeration test_thermal test_thermo -v
python smoke_test_refrigeration.py
python smoke_test_app.py
python test_mission.py
```

## Spacecraft AI & system health monitoring (December 15, 2026)

Open **Spacecraft AI & System Health Monitoring** from the home page or sidebar.

- `health_model.py`: incremental HEOS tank plant and separate nominal physics
  twin (same original equilibrium solver, independently integrated). The
  measured temperature, pressure, liquid mass, heat-load estimate,
  cooling and electrical power channels include seeded Gaussian noise.
  Scheduled and live manual fault injection support temperature drift,
  pressure drift, insulation degradation, cryocooler degradation, complete
  power interruption and temperature sensor dropout. One fault at a time.
- Causal rule-based diagnosis uses normalized nominal residuals, trailing
  medians, a redundant temperature/pressure saturation consistency check,
  heat-load ratio, measured cooling-to-power ratio and consecutive evidence.
  The detector does not access injected-fault labels or plant ground truth.
  Sample-level detection precision/recall and typed detection latency use
  the truth only after detection for synthetic test evaluation.
- `health_lab.py`: live accelerated Streamlit fragment, pause, 6-hour,
  1-day and full-duration stepping, sensor/twin plots, optional truth overlays,
  residual plots, event history, action suggestions and telemetry CSV.
  Live mode advances six simulated hours per approximately one second while
  active; the simulation is not connected to physical hardware.
- Predictive maintenance uses a two-day linear fit to filtered observed
  heat-load and COP ratios to estimate crossing of illustrative 150% heat
  leak and 70% COP thresholds. It is a simple condition-monitoring forecast,
  not a validated remaining useful life model.
- A reproducible 20/40/80-member conditional HEOS forecast reconstructs
  equilibrium from recent observed pressure (or T when a pressure-drift
  alert is present) and measured liquid mass. It samples uncertain current
  heat and COP estimates, including explicit spread floors, with unchanged
  future degradation. The 5th/50th/95th percentile liquid mass and pressure
  curves, and ensemble depletion fraction, are scenario summaries, not
  calibrated probabilities or validated confidence bounds. Pressure
  intervals after any depletion are conditional on surviving two-phase
  samples. Clamp/reconciliation of noisy state measurements is simplified.
- `test_health.py` and `smoke_test_health.py`: detection across all fault types,
  conservation across three fluids, reproducibility, clearing sensor faults,
  prognosis independence from hidden truth, navigation, live start/pause,
  manual controls, forecast and completion.

**Scope:** uses baseline geometry and the original fractional-Carnot cooling
law; the heat leak is an input with a prescribed daily variation and
degradation multiplier, not a resolved thermal network. The heat-load
channel is an illustrative independent calorimetric/heat-flux estimate.
All noise, thresholds and fault ramps are synthetic and assumed, not
calibrated hardware data. The monitor is explainable rule-based AI, not
machine learning trained on a spacecraft dataset. Multiple simultaneous
faults, model mismatch, correlated sensor errors, real-time hardware and
flight-safety decisions are outside this lab. The baseline mission mode is
unchanged; clearing a fault does not restore lost propellant or reset the twin.

Example evaluation for oxygen, 500 W command, seed 42, 30-minute samples,
1-day fault onset, 1-day ramp and 60% severity (8-day simulation):
no false-positive samples in the nominal test; correctly typed alert
latencies 4 h temperature drift, 7.5 h pressure drift, 4 h insulation
degradation, 5 h cryocooler degradation, 2.5 h outage and 1 h dropout.
These are synthetic test outcomes only, not demonstrated hardware accuracy.

Run tests:
```bash
python -m unittest test_health -v
python smoke_test_health.py
python smoke_test_app.py
```

## Monte Carlo and sensitivity analysis laboratory (December 15, 2026)

Open **Monte Carlo & Sensitivity Analysis Laboratory** from the sidebar or home page.

- `monte_model.py`: vectorized dual-tank equilibrium solver using 1025
  HEOS temperature/saturation nodes per fluid between initial and relief
  conditions. The same rigid-volume internal-energy, fractional-Carnot
  cooling, ideal saturated-vapor vent and mixture-ratio relations as the
  original mission engine are applied independently to each case. A binary
  search in the tabulated energy function recovers sealed-tank temperature.
  A liquid-depletion event shortens the shared time step and freezes the
  failed case at its terminal state. Interpolated state-energy consistency
  is checked separately from the exact cumulative energy ledger.
- `monte_lab.py`: reproducible 100/500/1000/5000/10000 case ensembles, Hydrolox
  or Methalox, bounded uniform or triangular uncertainty distributions,
  per-case power outage, optional energy limit, constant/sinusoidal/step
  heat loads, shared fixed or demand-based automatic power allocation,
  configurable duration and mission success thresholds. Output includes
  probability of threshold success, Wilson 95% sampling interval, empirical
  cumulative distribution, time percentile bands, venting and depletion
  rates, running probability estimate and full CSV exports.
- Ten uncertain inputs: common, fuel-specific and oxidizer-specific heat
  factors, available power, Carnot fraction, total volume, fill, fuel volume
  fraction, heat rejection temperature and Bernoulli outage occurrence. All
  continuous inputs are independently sampled over symmetric bounded ranges;
  common heat-factor variation induces correlated loads between tanks.
  Outage onset and remaining fraction are fixed scenario settings.
- Spearman rank correlation on all cases for retention, usable mass, energy,
  vented mass or binary success. Undefined correlations are excluded from
  the rank plot. Local tornado chart changes one input at a time from its
  low to high bound, holding all else at the center (no outage except when
  testing the outage). Neither analysis is a Sobol variance decomposition.
  Pair both allocation policies on identical sampled cases and compare
  median paired retention changes.
- `test_monte.py`: 10,000-case numerical test, sampling repeatability, energy
  limit/outage regression against original scalar solver, both propellant
  systems, event handling, convergence and paired policy comparison.
  `smoke_test_monte.py`: both systems, input controls, sensitivity charts and
  allocation comparisons.

**Model scope:** the Monte Carlo solver runs dual-tank storage with the
original prescribed heat flux, ideal pressure relief at 250 kPa and
fractional-Carnot COP (not the advanced transient wall network or explicit
refrigeration cycles). Pressure reliability cannot be independently
evaluated with idealized relief. The rig is not an entire flight/trajectory
simulation. Success is defined by liquid surviving to the mission endpoint,
meeting the relative usable retention threshold and optional absolute
usable mass threshold; a failed depleted case cannot recover after stopping.
Outcomes/probabilities are conditional on assumed, uncalibrated input
distributions. Wilson intervals quantify finite sample uncertainty only,
not engineering model error. For time histories, failed cases stay at
terminal usable mass (approximately zero); every case remains in the
ensemble. The original mission engine is unchanged.

Example default Hydrolox ensemble: seed 42, 5000 cases, 30 days, 500 W mean,
80% usable-retention target, 10% outage probability from day 10 with 50%
remaining power, automatic allocation and the given default uncertainty
bounds. Using the displayed 72.86% fuel volume split, success was 21.88%
(95% Wilson interval 20.76–23.05%), median retention 67.75%,
5th–95th percentiles 43.10–90.94%. Common insulation heat multiplier had the
strongest Spearman association with retention (rho=-0.797). These are
illustrative conditional simulations, not flight reliability estimates.
The tested fixed 90%-fuel power allocation on the identical draws gave
21.06% success and 67.33% median retention.

Run tests:
```bash
python -m unittest test_monte -v
python smoke_test_monte.py
python smoke_test_app.py
```

### Model Predictive Control Laboratory
Compare fixed allocation, demand-proportional allocation and finite-grid receding-horizon
control under identical dual-tank storage conditions. Adjust the forecast horizon,
power outage, heat disturbance, electrical budget, and objective weights. The predictor
uses interpolated HEOS saturation properties; the applied trajectory uses the original
CryogenicTank physics. Only the first optimized action is applied before replanning.
This is an educational, full-state feedback controller with a discrete search grid,
not a flight-qualified control system. The pressure target is soft; the relief valve
remains the physical pressure limit. Download actual histories and predicted plans.
Run `python test_mpc.py` and `python smoke_test_mpc.py` to verify the new module.

### Engineering Optimization Laboratory
Explore up to 6,561 unique combinations of combined spherical tank volume,
MLI layers, rated electrical power, and split of volume between fuel/oxidizer.
The steady thermal network estimates initial heat loads and wall/insulation
mass; the existing fast HEOS equilibrium solver evolves both tank states.
The search filters designs by mission completion, relative retention, absolute
usable propellant, and optional mass, electricity and vented-mass limits.
Four-objective Pareto dominance minimizes estimated loaded storage-system mass,
electricity and vented mass while maximizing final usable propellant. The
selected Pareto design is independently rechecked with the scalar HEOS solver.
Export all candidates, the Pareto set and a verified mission trajectory.
The mass model is illustrative: wall thickness is prescribed, MLI packing
density is constant, cooling/power hardware mass is a user-defined linear
allowance, and full spacecraft/radiator/battery mass is excluded. The thermal
network is steady at initial saturation, not coupled dynamically during search.
The optimizer is limited to the discrete grid and does not certify flight
hardware. Run `python test_optimization.py` and
`python smoke_test_optimization.py` to verify the new module.

### Advanced spacecraft missions
Mission Mode now includes the four requested challenges, while all seven earlier
missions and Free Play remain available:
- **Mars Transfer:** 180-day engine-off coast, 10 m³ envelope, 1,000 W, 1,400 kWh,
  at least 90% relative usable retention and 5,000 kg final usable propellant.
- **Lunar Propellant Depot:** 90 days, idealized alternating 14.75-day phases.
  Sunlit/night heat loads are 1.6/0.4 times baseline, electrical capacity is
  100%/40%; phase boundaries are handled exactly. Final objectives: 90% and
  2,800 kg usable, with 450 kWh.
- **Orbital Refueling:** four-hour window, donor and receiver fuel/oxidizer
  tanks and two lumped transfer lines. Commands precondition, transfer at a
  selected flow, or hold. The engine tracks open-system mass/enthalpy balances,
  pump work, line thermal conditioning, pressure relief and power/energy limits.
  Both lines must be within 25 K of the donor temperature before first flow.
  Additional usable liquid delivery target is 500 kg methalox or 150 kg hydrolox.
  Total electrical availability is 1,200 W, 3.5 kWh; maximum vented mass 10 kg.
- **Long-Duration Deep Space:** 180 days of hydrolox storage, 6 m³ envelope,
  2,200 W nominal (65% remaining after day 60), 5,500 kWh, 85% retention and
  1,300 kg final usable propellant.

Mission limits, geometry, durations, illumination profiles, effective line
properties and conditioning limits are illustrative educational design choices,
not actual mission data or certified flight requirements. Long-duration
storage uses the equilibrium model with 3-hour updates and explicit phase/fault
boundaries. Refueling uses a 60-second step, settled saturated-liquid withdrawal,
equilibrium receiver mixing, pressure relief, prescribed pressure loss and
lumped thermal line conditioning. It does not predict microgravity liquid
acquisition, detailed pipe hydraulics, docking or actual flight hardware.

Tested attainable storage configuration: reference propellant system, ideal
split, 0.8 W/m² MLI heat flux and automatic allocation (with the stated volume
allowance). Run `python test_advanced_missions.py` and
`python smoke_test_advanced_missions.py` for verification.

### Expanded Experimental Validation Laboratory
Recompute six NASA liquid-nitrogen sealed-tank tests with HEOS and an
optional lumped wall heat capacity, and compare against the measured
endpoints and the published NASA predictions. The computed intermediate
pressure trajectories are not experimental data. The original cryocooler
comparison is retained.

Seven additional liquid-hydrogen tests compare quasi-steady pressure-rise
rates at 29%, 49%, and 83% fill. The energy change over each reported
pressure window is calculated for a 4.89 m³ vessel (14 m² internal area)
with fixed total mass and the published heat flux. Nominal fill at 103 kPa
estimates the inventory; initial stratification and wall heat capacity are
not modeled. Select Hydrogen or ParaHydrogen HEOS properties and compare
the baseline equilibrium rate with published measurements and NASA's
homogeneous predictions. Calibration fits a single rate multiplier only on
selected fill groups, then evaluates the remaining groups; this empirical
correction does not modify the mission engine. Export the case tables,
error metrics and calculated time histories.

At the original wall heat capacity of 250 J/(kg K), nitrogen active-test
pressure-change RMSE decreases from 0.880 to 0.635 kPa; the passive case
remains poorly predicted. The seven default hydrogen comparisons have
an RMSE of 2.798 kPa/h and underpredict every measured rate. This is a
limitation of the uniform-equilibrium assumption, not a claim of flight
accuracy. The comparisons do not validate LOX, methane or the new
integrated mission features independently.

Sources:
- [NASA/TM-2004-213390](https://ntrs.nasa.gov/citations/20040191589)
- [NASA/TP-2017-219389](https://ntrs.nasa.gov/citations/20170001537), Table 17
- [NASA/TM-105411](https://ntrs.nasa.gov/citations/19920009200), Table 1
  (includes earlier [NASA/TM-103804](https://ntrs.nasa.gov/citations/19910011011) measurements)

Run `python test_validation.py` and `python smoke_test_validation.py`.

### Mission-first interactive edition
The home screen is a mission board for Mars transfer, lunar depot,
orbital refueling and deep space. All earlier challenges and free play
remain available. The sidebar groups the analytical laboratories under
Engineering workbench, while the flight console prioritizes objectives,
engineering choices, live reserve/pressure indicators and command outcomes.

The shield and power-allocation presets are shortcuts to the existing
numerical inputs, not alternate physics. The optional 24-hour forecast runs
two copies of the same current mission using existing HEOS dynamics:
the selected command and the onboard demand-proportional allocation.
Neither trial changes the spacecraft. Detailed heat balances, all twelve
original telemetry series (selected one at a time), equations, exports,
and verification remain accessible. Refueling still uses the original
transfer engine. Contextual tools open separate studies; returning to the
flight preserves its thermodynamic state. When applicable, a fluid or
propellant system is preselected for the study. The workbench's settings
do not automatically change the flight model. Mission records are
session-local and reset on a new Streamlit session; they are not a
persistent account system. The visual theme is set by .streamlit/config.toml.

Run `python smoke_test_flight_ui.py` to test briefing, forecast,
contextual tool handoff, command execution and mission resume. Existing
smoke tests and numerical verification remain available.

### Guided gameplay and command journal
Featured missions now pause by default at scheduled educational checkpoints.
Mars: departure check (day 30), mid-course (90), arrival preparation (150),
arrival (180). Lunar depot: each 14.75-day illumination transition and final
handover. Deep space: days 30, 60 (actual modeled power fault), 90, 150, 180.
Orbital refueling: minutes 30, 120, 240. The player may opt out of guided pauses;
the existing physical fault and environment boundaries are still respected.
These checkpoints are instructional mission milestones, not new physical events.

Full cooling, eco cooling and standby set a 100%, 50% or 0% electrical
refrigeration cap. A manual slider allows intermediate values. The storage
engine accepts the optional cooler_power_fraction parameter (default 1,
preserving previous simulation behavior); the cap multiplies actual available
hardware power each integration step before the remaining energy constraint
and allocation. The thermal state/energy and relief equations are unchanged.
This is a continuous electrical power limit, not an on/off duty-cycle model.
The 24-hour forecast compares the selected command with full-power automatic
allocation on copied mission states; refueling can preview up to 15 minutes
on a copy. Neither preview changes the actual spacecraft.

Players may optionally predict whether usable reserve falls by more than
0.1% of the starting command reserve. Feedback and journal record the actual
result; predictions do not alter mission score. The energy pacing estimate
extrapolates past average consumption and is not a prediction of future
environmental conditions. Missions still use the original engineering success
criteria. Additional distinctions are earned from measured model outcomes,
with near-zero vent loss defined as <= 0.01 kg. The board remembers the best
successful outcome (or best unsuccessful attempt) in the current Streamlit
session; these records are not persistent across server restarts. Command
journals can be exported alongside full thermodynamic telemetry.

Run `python test_gameplay.py` and `python smoke_test_gameplay.py` for the
new power cap, predictions, checkpoint and completion checks.

### Interactive spacecraft console

The mission interface includes a local animated Canvas console. Drag a thermal
shield onto the spacecraft during preflight, move 10% power blocks between the
fuel and oxygen tanks, or drag a cooling profile onto the flight schematic.
During orbital refueling, drag an operation onto the docking schematic. Click
and slider alternatives are available, including native precision controls.
Automatic power allocation remains authoritative when enabled.

The controls update pending Python commands and show immediate heat-balance
previews. Only executing a command advances simulated time or changes physical
state. Liquid levels, pressures, line temperatures and vent/transfer indicators
come from the existing solver; animation between results is illustrative, not
an additional numerical integration. Reduced-motion browser preferences are
respected. Keep the entire `console_frontend/` directory beside
`immersive_console.py`; no new Python packages or external web resources are
required. Run `python test_immersive_console.py` for command validation tests.

### Mission playback and direct flight commands

The spacecraft console now has its own execute buttons and duration choices.
Click either tank to shift ten percentage points of power toward it (manual
allocation), or click the power bus to cycle standby, eco and full cooling.
Drag-and-drop and precise native controls remain available. All direct flight
commands use the same transactional simulation and checkpoint/safety logic as
the original advancement buttons. The flight director offers context-dependent
advice from the current heat balance or transfer line condition.

After a command completes, the flight recorder automatically replays up to
100 actual integration records from that command. Pressure, temperature,
liquid/vapor inventory, heat and cooling rates, energy, flow and mission
progress update together. Pause, change playback speed, scrub to a sample,
switch plot variables, or jump to the latest recorded state. Playback is
accelerated and read-only: it does not advance, rewind, or re-integrate the
physical model. Historical pressure, liquid fill and vapor mass are recorded
directly by the solver. Long commands are downsampled for browser performance;
full-resolution telemetry remains downloadable. The route graphic represents
elapsed mission fraction, not position from an orbital trajectory model.
Reduced-motion browsers start at the latest state. Restart the app after
installing this update so new history fields are present in fresh missions.

Run `python -m unittest test_flight_playback test_immersive_console` to verify
endpoint values, sampling and one-shot command validation.

### Campaign, equipment and mission environments

The four featured missions now have separate illustrated exterior views.
Mars travel position is represented by elapsed simulated time (not orbital
mechanics); lunar illumination follows the modeled day/night schedule; docking
approach is a short introduction to the already-docked transfer model; and the
deep-space alert responds to the actual scheduled power-capacity reduction.
The emergency "Route surviving power" button selects full available cooling
and the model's recommended split; it does not repair the fault. The existing
solver, safety limits and mission objectives remain authoritative.

For custom tank sizing, uncheck automatic mixture-ratio sizing and drag the
yellow divider or a loading preset. The preview uses the same saturation
densities, tank envelope, fill fraction and mixture ratio as mission launch.
A heavier fuel or oxygen tank can lower usable propellant when the other
reactant becomes limiting. The native volume slider remains available.

Successful featured missions earn one campaign milestone each (repeats do not
increase rank). One, two and three successes unlock additional insulation
preset buttons, using respectively 0.65, 1.10 and 0.55 W/m². These are
educational quick-load presets within the original allowed insulation range;
they carry the same volume penalty and do not bypass constraints. All original
design controls and missions remain available. Campaign progress is stored in
the current Streamlit session, not a persistent account or external database.
The final banner uses the actual mission score/objective result.

Run `python -m unittest test_campaign` for the progression, mixture and command
checks and `python smoke_test_campaign.py` for the launch UI.

### Final cockpit polish, local career saves and challenge mode

Completed best mission records, distinctions and equipment unlocks are now
written to `~/.cryogenic_mission_simulator/campaign.json`. The local JSON
save is loaded on app startup; a temporary file and atomic replacement protect
against interrupted writes. An unreadable save is reported and preserved.
For a separate local profile, set the environment variable
`CRYOGENIC_SAVE_PATH` before starting the app. There are no accounts or remote
storage; on a shared deployment the server's file is shared, so this feature
is intended for single-player local use. Active flight state remains in the
current session. Tests that finish missions use temporary saves.

The cockpit shows synchronized elapsed time, retained/delivered propellant and
remaining electrical energy. Turn sound on explicitly in the console for
original synthesized command, warning and completion cues; sound is off by
default and browsers may require a click to enable audio. All information also
appears visually.

Optional challenge mode on storage missions introduces a randomly timed,
temporary attitude disturbance (illustrative, not experimental hardware data).
Its onset is hidden before flight. Commands stop at both anomaly boundaries.
During the disturbance, the player chooses one of three configurations:
hold attitude (1.60× heat, 0.75× power), deploy sunshade (1.10× heat, 0.60× power),
or track sunlight (1.60× heat, 1.00× power). These factors multiply the normal
environment and hardware capacity; the energy budget and scheduled deep-space
fault still apply. The selected configuration changes the actual numerical
inputs when the next flight command executes. No outcome, heat reduction or
electricity is added to the stored state by the animation. The disturbance
clears automatically at its modeled end. Historical samples include anomaly
state and response; the score uses each integration interval's actual
available power. Standard missions are unchanged when challenge mode is off.
Success with a managed anomaly earns a distinction, not extra score points.
Run `python -m unittest test_polish` and `python smoke_test_polish.py`.

### Compact cockpit
After launch, the default view is a two-station cockpit: spacecraft visual and
recorded mission data on the left, thermal/transfer commands on the right. The
Spacecraft, Exterior and Telemetry buttons change the same visual area. The
flight recorder stays available on all three views. The Engineering view switch
opens the full original precision controls, forecasts, charts, checks and
exports; it does not change the simulated mission. The sidebar starts collapsed
and can still open the workbench. The briefing has three assembly tabs and a
persistent launch button.

Cruise repeats the selected solver command only after playback of the preceding
command finishes. It stops when paused, upon a checkpoint, new fault, contingency
transition, lunar phase change, unsuccessful command, or at mission end. Editing
commands, replaying manually, or opening Engineering view also stops cruise. An
in-flight calculation already submitted cannot be cancelled. This remains a
time-accelerated educational simulator, not a continuous real-time flight model.

The layout targets laptop/desktop screens; narrower phones and detailed
engineering views may still require scrolling. There are no new dependencies.
Run `python smoke_test_cockpit.py` to check view switching and unchanged solver
state.

### Flight operations / engagement update
The cockpit now includes a **Flight plan** station with the next milestone,
live objective margins, model-generated strategy comparisons, and engineering
prediction scores. Click **Simulate plans** to test three options on disposable
copies of the current spacecraft; nothing is spent or advanced in the live
mission. **Load plan** selects the proposed command, then **Execute** commits
the actual model integration. The storage preview uses up to 24 hours, and
refueling uses up to 15 minutes, shortened to the next checkpoint or scheduled
fault/contingency boundary. A longer or differently guided committed command
can yield different results. Prediction accuracy is evaluated after actual
command execution and does not affect the original mission score.

Routine orientation adds an explicit educational thermal/power trade-off:
nominal 100% heat / 100% power, thermal shade 72% / 65%, deep shade 48% / 40%.
These factors multiply the current environment, never increase the original
rated electrical capacity, and are replaced by the selected anomaly response
during attitude-control anomalies. These factors are illustrative, not
hardware specifications. Nominal is the default, so previous model validation
and storage behavior remain unchanged. Orientation selection previews the
new heat/power balance and applies to the solver when the command executes.

A generated original transparent spacecraft rendering (built-in image
generation) is included as `console_frontend/spacecraft.png` for the exterior
animation and schematic inset. Prompt: original civilian interplanetary
research spacecraft, realistic 3D aerospace rendering, two silver cryogenic
tank pods, gold insulation accents, blue deployed solar panels, radiator
panels, forward docking ring, no logos, text, exhaust, weapons or people,
transparent background. The exterior is illustrative and does not represent
actual computed geometry or attitude dynamics.

Run `python -m unittest test_operations` and
`python smoke_test_operations.py` to test the new behaviors.

### Interactive vehicle assembly and departure

Choose a mission on the mission board to open the integration hangar. Select a component
variant, then drag its icon into the matching socket (or use Install, click the socket,
or Auto-assemble). Remove and replace parts to explore different designs. The live
readiness panel estimates the planned liquid inventory, baseline heat leak, initial
zero-boil-off electrical demand and the available power and energy. All six components
must be installed to start the animated loading, checks and departure sequence. The
animation is skippable and respects reduced-motion preferences. The flight clock starts
at zero after the animation, using the selected, server-validated hardware.

- Fuel and oxygen tank variants use CoolProp saturation properties and the same
  mixture-ratio mass calculations as the storage engine.
- Insulation variants use the existing mission-specific insulation volume trade-off.
- Cryocooler choices use 15% or 20% of Carnot COP; compact solar and energy options
  restrict their respective resource ceilings to 70% of the original preset.
  These are educational derating scenarios, not a detailed mass/cost or battery sizing
  model. The preview is nominal, not a forecast of actual mission outcomes.
- Refueling has a separate integration kit with fixed transfer hardware and a selectable
  fuel system; it uses the existing donor/receiver model without changing mission limits.
- The launch/rendezvous/commissioning cinematic is illustrative: no ascent trajectory,
  docking dynamics, hardware mass, battery state-of-charge or loading transient is modeled.
  The storage or refueling engine begins from its original equilibrium initialization.
- The manual engineering setup remains accessible underneath the hangar, with every
  earlier native configuration control and launch button.
- Run `python -m unittest test_hangar` for design and validation checks and
  `python smoke_test_hangar.py` for the Streamlit integration handoff.

No new runtime dependencies. The hangar reuses the original generated spacecraft artwork
from the flight console; the interactive schematic is drawn using CSS.

### Mission deck and challenge achievements

Open **Mission deck** in the cockpit or select the XP counter. Drag an operations
module to its matching connection (or click the module for the accessible shortcut).
A mismatched port does not change the command. A successful connection loads the real
cooling cap, allocation, attitude or refueling command; it does **not** advance the
mission until Execute is pressed. Manual controls remain available. A newly encountered
power fault or attitude anomaly brings up the service bay, where players can reroute
surviving power or change orientation. These are operational responses, not modeled
hardware repair or restoration of failed capacity.

Optional challenges are measured from committed solver states, e.g. matching tank heat
loads for six hours, conserving electrical power during a full day of storage, or
conditioning transfer lines before first liquid flow. See each challenge card for its
threshold. XP is awarded once per challenge per run and appears in the command journal.
It does not change the thermodynamic state, resource budgets, mission success criteria,
campaign unlocks or original score. The journey track is illustrative mission progress,
not an orbital dynamics solution. Reduced-motion preferences and the existing sound
toggle are supported. The mission board reuses the original artwork, resized to WebP.

Run `python -m unittest test_mission_challenges` and
`python smoke_test_challenges.py` for numerical and Streamlit challenge checks.
