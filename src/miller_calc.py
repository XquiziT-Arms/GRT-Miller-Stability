"""
miller_calc.py - Miller twist-rule gyroscopic stability factor (SG).

Implements Don Miller's stability formula (Precision Shooting, March 2005,
"A New Rule for Estimating Rifling Twist"), the same public formula used by
the Berger and JBM twist-rate calculators.

Base stability factor at Army Standard Metro conditions (2800 ft/s, 59 F,
750 mmHg / 29.92 inHg, 78% RH):

    SG = 30 * m / (t^2 * d^3 * l * (1 + l^2))

where
    m = bullet mass in grains
    d = bullet diameter in inches
    t = twist in calibers per turn = T / d   (T = twist in inches/turn)
    l = bullet length in calibers            = L / d   (L = length in inches)

Corrections (each multiplies SG):
    velocity:     fv = (v / 2800) ** (1/3)
    temp/press:   ft = ((T_f + 460) / 519) * (29.92 / P_inHg)

When only altitude is supplied, the standard-atmosphere pressure at that
altitude is used (ICAO). The temperature correction uses the *actual* air
temperature entered by the user.

All inputs are imperial (the units the Berger calculator and most US
shooters use): grains, inches, inches/turn, ft/s, deg F, ft altitude.
"""


def standard_pressure_inhg(altitude_ft):
    """ICAO standard-atmosphere pressure (inHg) at a given altitude in feet.

    Uses the troposphere barometric formula. Sea-level standard is
    29.92 inHg; pressure falls ~1 inHg per ~1000 ft near sea level.
    """
    # P = P0 * (1 - 6.8753e-6 * h) ** 5.2559   (h in feet, P0 = 29.92 inHg)
    # Valid in the troposphere (below ~36,000 ft), which covers any
    # realistic shooting altitude.
    if altitude_ft is None:
        return 29.92
    base = 1.0 - 6.8753e-6 * altitude_ft
    if base <= 0:
        return 0.0
    return 29.92 * base ** 5.2559


def stability_factor(weight_gr, diameter_in, length_in, twist_in,
                     velocity_fps=None, temp_f=None, pressure_inhg=None,
                     altitude_ft=None):
    """Compute the Miller gyroscopic stability factor SG.

    Required: weight_gr, diameter_in, length_in, twist_in.
    Optional corrections: velocity_fps, temp_f, and either pressure_inhg
    or altitude_ft (pressure takes precedence if both are given).

    Returns a dict with sg, the base sg, and the correction factors used,
    or raises ValueError on invalid geometry.
    """
    if diameter_in <= 0 or length_in <= 0 or twist_in <= 0 or weight_gr <= 0:
        raise ValueError("weight, diameter, length, and twist must be > 0")

    # Twist and length in calibers.
    t = twist_in / diameter_in
    l = length_in / diameter_in

    # Base SG at standard conditions.
    sg_base = 30.0 * weight_gr / (t ** 2 * diameter_in ** 3 * l * (1.0 + l ** 2))

    sg = sg_base
    fv = None
    ft = None

    # Velocity correction (reference 2800 ft/s).
    if velocity_fps and velocity_fps > 0:
        fv = (velocity_fps / 2800.0) ** (1.0 / 3.0)
        sg *= fv

    # Temperature / pressure correction (reference 59 F, 29.92 inHg).
    if temp_f is not None:
        if pressure_inhg is None:
            pressure_inhg = standard_pressure_inhg(altitude_ft)
        if pressure_inhg and pressure_inhg > 0:
            ft = ((temp_f + 460.0) / 519.0) * (29.92 / pressure_inhg)
            sg *= ft
    elif pressure_inhg is not None and pressure_inhg > 0:
        # Pressure only: temperature at the 59 F reference.
        ft = 1.0 * (29.92 / pressure_inhg)
        sg *= ft

    return {
        "sg": sg,
        "sg_base": sg_base,
        "fv": fv,
        "ft": ft,
        "twist_cal": t,
        "length_cal": l,
        "pressure_inhg": pressure_inhg,
    }


def tip_corrected_length(length_in, tip_length_in, effect_pct):
    """Effective Miller length for a plastic-tipped bullet.

    A polymer tip adds length but little mass, so the full physical length
    over-predicts the destabilizing effect. JBM's tip compensation removes the
    tip; field evidence suggests the true effect is partial. We subtract a
    fraction of the tip length:

        effective_length = length_in - tip_length_in * (effect_pct / 100)

    effect_pct = 0   -> no correction (full physical length)
    effect_pct = 100 -> full tip removed (most aggressive)
    Default in the UI is 50%. Returns the effective length (clamped > 0).
    """
    if not tip_length_in or tip_length_in <= 0:
        return length_in
    eff = max(0.0, min(100.0, effect_pct)) / 100.0
    out = length_in - tip_length_in * eff
    return out if out > 0 else length_in


def stability_rating(sg):
    """Map SG to a human rating and an approximate BC-loss note.

    Thresholds follow the common Berger/Litz convention:
      SG < 1.0   : unstable
      1.0-1.4    : marginal (BC may be compromised)
      1.4-1.5    : adequate
      >= 1.5     : comfortably / fully stable
    """
    if sg < 1.0:
        return ("Unstable",
                "The bullet is predicted to be unstable in this barrel. A faster twist (smaller inches/turn) is needed.")
    if sg < 1.4:
        return ("Marginal",
                "Stability is marginal. Expect some BC loss (roughly a few percent) and sensitivity to cold/altitude.")
    if sg < 1.5:
        return ("Adequate",
                "Stability is adequate, near the comfortable threshold of SG 1.5.")
    return ("Stable", "The bullet is comfortably stabilized (SG >= 1.5).")


def velocity_from_tabresults(values):
    """Extract muzzle velocity (ft/s) from a Get_TabResults 'values' dict.

    The inline 'data' block carries scalar results including EndVelocity
    (velocity at barrel exit = muzzle velocity), e.g. "850.5 m/s", and may
    also carry MuzzleVelocity directly (e.g. "2895.4 ft/s"). Units vary, so
    parse the trailing unit and convert to ft/s. Returns float ft/s or None.
    """
    import re

    if not isinstance(values, dict):
        return None
    data = values.get("data")
    if not isinstance(data, dict):
        return None

    def _to_fps(s):
        if s is None:
            return None
        s = str(s)
        m = re.search(r"[-+]?\d*\.?\d+", s.replace(",", "."))
        if not m:
            return None
        val = float(m.group(0))
        low = s.lower()
        if "m/s" in low or "mps" in low:
            return val / 0.3048
        return val

    # Prefer an explicit MuzzleVelocity, else EndVelocity (barrel exit).
    for key in ("MuzzleVelocity", "EndVelocity"):
        if key in data:
            v = _to_fps(data[key])
            if v and v > 0:
                return v
    return None


def velocity_from_chunks(chunks):
    """Muzzle velocity (ft/s) from the detailed ballistics chunks, as a backup.

    Each chunk is a list of points with a velocity field 'v' (m/s) along the
    barrel; muzzle velocity is the last point's v. chunks is an ordered list
    of the per-chunk 'data' lists. Returns float ft/s or None.
    """
    last_v = None
    for data in chunks:
        if not isinstance(data, list): continue
        for pt in data:
            if isinstance(pt, dict) and "v" in pt:
                try:
                    last_v = float(pt["v"])
                except (TypeError, ValueError):
                    pass
    if last_v is None:
        return None
    return last_v / 0.3048


def read_velocity_from_sim_json(path):
    """Read the selected-charge muzzle velocity (ft/s) from a GRT sim-export.

    GRT's "Export simulation results" JSON has a `ladder` array of per-charge
    entries, each with results.MuzzleVelocity (already in ft/s, e.g.
    "2895.4 ft/s"). The selected charge is propellant.mc. Returns the velocity
    (float, ft/s) for the entry whose charge matches mc, else the highest
    charge's velocity, else None.
    """
    import json
    import re

    def _num(s):
        if s is None:
            return None
        m = re.search(r"[-+]?\d*\.?\d+", str(s).replace(",", "."))
        return float(m.group(0)) if m else None

    try:
        data = json.load(open(path, "r", encoding="utf-8", errors="replace"))
    except Exception:
        return None

    ladder = data.get("ladder")
    # Single-load export: charge/results at the top level, no ladder array.
    # The velocity is results.MuzzleVelocity, same as a ladder entry.
    if not isinstance(ladder, list) or not ladder:
        res = data.get("results")
        if isinstance(res, dict):
            v = _num(res.get("MuzzleVelocity"))
            if v:
                return v
        return None

    mc_gr = _num((data.get("propellant") or {}).get("mc"))

    def _vel(entry):
        res = entry.get("results") or {}
        return _num(res.get("MuzzleVelocity"))

    # Entry matching the selected charge.
    if mc_gr is not None:
        for entry in ladder:
            cg = _num(entry.get("charge"))
            if cg is not None and abs(cg - mc_gr) < 0.005:
                v = _vel(entry)
                if v:
                    return v

    # Fallback: the highest charge with a velocity.
    best_cg, best_v = None, None
    for entry in ladder:
        cg = _num(entry.get("charge"))
        v = _vel(entry)
        if v and (best_cg is None or (cg is not None and cg > best_cg)):
            best_cg, best_v = cg, v
    return best_v


def find_matching_sim_json(grtload_path, extra_dirs=None):
    """Find a GRT sim-export .json with the same base name as the .grtload.

    Searches the load's own folder plus common export destinations (Desktop,
    Downloads, and any extra_dirs). Returns the first matching path, or None.
    """
    import os

    if not grtload_path:
        return None
    stem = os.path.splitext(os.path.basename(grtload_path))[0]
    candidates_dirs = []
    load_dir = os.path.dirname(grtload_path)
    if load_dir:
        candidates_dirs.append(load_dir)
    home = os.path.expanduser("~")
    candidates_dirs.append(os.path.join(home, "Desktop"))
    candidates_dirs.append(os.path.join(home, "Downloads"))
    if extra_dirs:
        candidates_dirs.extend(extra_dirs)

    for d in candidates_dirs:
        cand = os.path.join(d, stem + ".json")
        if os.path.isfile(cand):
            return cand
    return None


def read_projectile_from_grtload(path):
    """Read bullet diameter, weight, length, and barrel twist from a .grtload.

    GRT stores these as <input name=... value=... unit=...> in SI units:
        <projectile>: Dbul (mm) diameter, mp (g) weight, glen (mm) bullet length
        <gun>:        twistlen (mm/turn) barrel twist

    glen is the full projectile length (verified against case geometry:
    (OAL - case length) + seating depth == glen).

    Returns {"diameter_in","weight_gr","length_in","twist_in","name"} (any may
    be None).

    Muzzle velocity is intentionally NOT returned: it is a GRT simulation
    *result*, not a stored load input, so it is not in the file. Enter it by
    hand, or import measured velocity with the Chrono Importer plugin.
    """
    import urllib.parse
    import re

    raw = open(path, "r", encoding="utf-8", errors="replace").read()
    dec = urllib.parse.unquote(raw)

    m = re.search(r"<projectile.*?</projectile>", dec, re.S)
    block = m.group(0) if m else dec

    def _input_from(scope, name):
        mm = re.search(
            r'<input name="%s" value="([^"]*)" unit="([^"]*)"' % re.escape(name),
            scope)
        if not mm:
            return None, None
        val = mm.group(1).strip()
        unit = mm.group(2).strip()
        if val == "":
            return None, unit
        try:
            return float(val), unit
        except ValueError:
            return None, unit

    def _input(name):
        return _input_from(block, name)

    MM_PER_IN = 25.4
    GRAINS_PER_GRAM = 15.4323584

    d_val, d_unit = _input("Dbul")
    w_val, w_unit = _input("mp")
    # glen = full projectile length (verified: (OAL - case length) + seating
    # depth == glen).
    l_val, l_unit = _input("glen")

    # Barrel twist lives in the <gun> block (twistlen, mm per turn).
    gun = re.search(r"<gun.*?</gun>", dec, re.S)
    twist_in = None
    if gun:
        t_val, t_unit = _input_from(gun.group(0), "twistlen")
        if t_val and t_val > 0:
            # mm/turn -> in/turn (a value over 30 is mm; inches are ~6-16).
            twist_in = t_val / MM_PER_IN if t_val > 30.0 else t_val

    diameter_in = None
    if d_val is not None:
        # GRT stores mm; a value over 1.0 must be mm (no bullet is 1" wide),
        # otherwise assume it is already inches.
        diameter_in = d_val / MM_PER_IN if d_val > 1.0 else d_val

    weight_gr = None
    if w_val is not None:
        # GRT stores grams; bullets are well under 30 g (~460 gr), so a
        # small value is grams, a large one is already grains.
        weight_gr = w_val * GRAINS_PER_GRAM if w_val < 30.0 else w_val

    length_in = None
    if l_val is not None and l_val > 0:
        # mm -> in (a value over 5 is mm; no bullet is 5" long).
        # Otherwise assume it is already inches.
        length_in = l_val / MM_PER_IN if l_val > 5.0 else l_val

    name = None
    nm = re.search(r'<input name="ProjectileName" value="([^"]*)"', block)
    if nm:
        name = nm.group(1).strip() or None

    return {"diameter_in": diameter_in, "weight_gr": weight_gr,
            "length_in": length_in, "twist_in": twist_in, "name": name}


def required_twist(weight_gr, diameter_in, length_in, target_sg=1.5,
                   velocity_fps=None, temp_f=None, pressure_inhg=None,
                   altitude_ft=None):
    """Inverse: the slowest twist (largest inches/turn) giving >= target_sg.

    Solves the Miller formula for T at the given conditions.
    """
    if diameter_in <= 0 or length_in <= 0 or weight_gr <= 0:
        raise ValueError("weight, diameter, length must be > 0")
    l = length_in / diameter_in

    # Correction factors as in stability_factor.
    fv = 1.0
    ft = 1.0
    if velocity_fps and velocity_fps > 0:
        fv = (velocity_fps / 2800.0) ** (1.0 / 3.0)
    if temp_f is not None:
        if pressure_inhg is None:
            pressure_inhg = standard_pressure_inhg(altitude_ft)
        if pressure_inhg and pressure_inhg > 0:
            ft = ((temp_f + 460.0) / 519.0) * (29.92 / pressure_inhg)

    # SG = 30 m fv ft / (t^2 d^3 l (1 + l^2))  ->  solve for t (calibers/turn).
    denom = target_sg * diameter_in ** 3 * l * (1.0 + l ** 2)
    t_sq = 30.0 * weight_gr * fv * ft / denom
    if t_sq <= 0:
        raise ValueError("no valid twist for these inputs")
    t = t_sq ** 0.5
    return t * diameter_in
