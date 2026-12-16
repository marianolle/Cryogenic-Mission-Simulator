"""Pure-fluid equations of state and thermodynamic property analysis.

All calculations use SI units. HEOS remains the mission simulation reference.
"""
import numpy as np
from scipy.optimize import brentq
from CoolProp.CoolProp import PropsSI

MODELS = ("HEOS", "Van der Waals", "Peng–Robinson")


def constants(fluid):
    """Critical, triple-point and molecular properties from HEOS."""
    names = {"Tc": "Tcrit", "Pc": "pcrit", "rhoc": "rhomass_critical",
             "Tt": "Ttriple", "M": "molar_mass", "R": "gas_constant",
             "omega": "acentric"}
    return {k: PropsSI(prop, "HEOS::" + fluid) for k, prop in names.items()}


def cubic_pressure(T, rho, c, model):
    """Homogeneous cubic EOS pressure; invalid molar volumes return NaN."""
    R, Tc, Pc = c["R"], c["Tc"], c["Pc"]
    v = c["M"] / np.asarray(rho, dtype=float)  # molar volume [m³/mol]
    if model == "Van der Waals":
        a, b = 27 * R**2 * Tc**2 / (64 * Pc), R * Tc / (8 * Pc)
        attraction = a / v**2
    elif model == "Peng–Robinson":
        a, b = 0.45724 * R**2 * Tc**2 / Pc, 0.07780 * R * Tc / Pc
        w = c["omega"]
        k = 0.37464 + 1.54226 * w - 0.26992 * w**2
        alpha = (1 + k * (1 - np.sqrt(T / Tc)))**2
        attraction = a * alpha / (v**2 + 2*b*v - b**2)
    else:
        raise ValueError("Unknown cubic model.")
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(v > b, R*T/(v-b) - attraction, np.nan)


def vdw_saturation(T, c):
    """Maxwell equal-area construction in reduced pressure and volume."""
    tr = T / c["Tc"]
    if not 0 < tr < 1:
        raise ValueError("Saturation requires a subcritical temperature.")

    def p(v):
        return 8*tr/(3*v-1) - 3/v**2

    # The two physical spinodal volumes bracket the three-root region.
    spin = sorted(r.real for r in np.roots([4*tr, -9, 6, -1])
                  if abs(r.imag) < 1e-9 and r.real > 1/3)
    pmin, pmax = p(spin[0]), p(spin[1])

    def volumes(pr):
        roots = np.roots([3*pr, -(pr+8*tr), 9, -3])
        real = sorted(r.real for r in roots if abs(r.imag) < 1e-7)
        return real[0], real[-1]

    def area(pr):
        vl, vv = volumes(pr)
        return (8*tr/3*np.log((3*vv-1)/(3*vl-1))
                + 3/vv - 3/vl - pr*(vv-vl))

    gap = pmax - max(0, pmin)
    pr = brentq(area, max(1e-14, pmin + gap*1e-9),
                pmax-gap*1e-9, xtol=1e-14)
    vl, vv = volumes(pr)
    vc = 3*c["R"]*c["Tc"]/(8*c["Pc"])
    return pr*c["Pc"], c["M"]/(vc*vl), c["M"]/(vc*vv)


def saturation(T, fluid, model, c=None):
    """Return equilibrium pressure and saturated liquid/vapor densities."""
    if model == "Van der Waals":
        return vdw_saturation(T, c or constants(fluid))
    backend = {"HEOS": "HEOS", "Peng–Robinson": "PR"}[model]
    f = backend + "::" + fluid
    return (PropsSI("P", "T", T, "Q", 0, f),
            PropsSI("D", "T", T, "Q", 0, f),
            PropsSI("D", "T", T, "Q", 1, f))


def state(T, x, fluid):
    """HEOS saturated mixture properties; x is vapor MASS fraction."""
    if not 0 <= x <= 1:
        raise ValueError("Vapor quality must be between zero and one.")
    f = "HEOS::" + fluid
    sat = lambda prop, q: PropsSI(prop, "T", T, "Q", q, f)
    p, rl, rv = saturation(T, fluid, "HEOS")
    hl, hv = sat("H", 0), sat("H", 1)
    sl, sv = sat("S", 0), sat("S", 1)
    return dict(T=T, P=p, x=x, rho=1/((1-x)/rl+x/rv),
                rho_l=rl, rho_v=rv, h=(1-x)*hl+x*hv,
                s=(1-x)*sl+x*sv, h_l=hl, h_v=hv, h_fg=hv-hl,
                s_l=sl, s_v=sv)


def saturation_curves(fluid, n=100):
    """Sample saturation boundaries below the critical point."""
    c = constants(fluid)
    temps = np.linspace(c["Tt"]*1.001, c["Tc"]*0.995, n)
    f = "HEOS::" + fluid
    curves = {"T": temps}
    for model in MODELS:
        curves[model] = np.array([saturation(t, fluid, model, c)
                                  for t in temps])
    for prop in ("H", "S"):
        for q in (0, 1):
            curves[f"{prop}{q}"] = PropsSI(prop, "T", temps, "Q", q, f)
    return curves


def isotherms(T, fluid, n=300):
    """Equilibrium P-density curves plus optional raw cubic branches."""
    c = constants(fluid)
    sat = {m: saturation(T, fluid, m, c) for m in MODELS}
    low = min(v[2] for v in sat.values())/3
    high = 1.06*max(v[1] for v in sat.values())
    rho = np.unique(np.r_[np.geomspace(low, high, n),
                          [d for p, l, v in sat.values() for d in (l, v)]])
    equilibrium, raw = {}, {}
    p, rl, rv = sat["HEOS"]
    # Avoid flashing exactly on the saturation boundary.
    heos = np.full(len(rho), p)
    outside = (rho < rv) | (rho > rl)
    heos[outside] = PropsSI("P", "T", T, "D", rho[outside], "HEOS::"+fluid)
    equilibrium["HEOS"] = heos
    for model in MODELS[1:]:
        p, rl, rv = sat[model]
        raw[model] = cubic_pressure(T, rho, c, model)
        equilibrium[model] = np.where((rho >= rv) & (rho <= rl),
                                      p, raw[model])
    return rho, equilibrium, raw


def track_storage(fluid, days, cooling_fraction):
    """Derive property histories from the existing HEOS tank simulation."""
    from baseline import P0, V_tank, fill, Q_in, P_relief
    from tank_model import simulate_tank

    r = simulate_tank(fluid, P0, V_tank, fill, Q_in, P_relief,
                      days, Q_in*cooling_fraction)
    p = r["P_history"]
    mass = r["m_total_history"]
    x = np.clip(r["m_vapor_history"]/mass, 0, 1)
    f = "HEOS::" + fluid
    hl = PropsSI("H", "P", p, "Q", 0, f)
    hv = PropsSI("H", "P", p, "Q", 1, f)
    sl = PropsSI("S", "P", p, "Q", 0, f)
    sv = PropsSI("S", "P", p, "Q", 1, f)
    h = hl + x*(hv-hl)
    r.update(x=x, rho=mass/V_tank, h=h, h_fg=hv-hl,
             s=sl+x*(sv-sl), h_l=hl, h_v=hv,
             H=mass*h)  # total stored enthalpy [J], not internal energy
    return r
