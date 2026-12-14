# Cryogenic Mission Simulator — AME 310

## Run
From this folder, install dependencies with `python3 -m pip install -r requirements.txt`, then run `python3 -m streamlit run app.py`.

## Code map
- `app.py`: Streamlit entry point and navigation.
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
Formatting was checked against the original Python abstract syntax trees before adding documentation. All files compile. Full numerical and Streamlit testing must be performed in an environment with the dependencies installed.
