"""Built-in ``hp-bulb-flat`` filler: BulbAngle and BulbOuterRadius of HP profiles.

OCX 3.2.0 made ``BulbFlat/BulbAngle`` and ``BulbFlat/BulbOuterRadius``
required; 3.0.x/3.1.0 models usually omit them. For Holland profiles (HP
bulb flats, UNE-EN 10067:1997) the bulb angle is 30° and the outer radius
r follows from the height b, the bulb width c and the web thickness t by
the quadratic response surface fitted in
``docs/superpowers/Holland_profiles_with_r_estimator.xlsx`` (sheet
"r Estimator", 54 catalogue profiles from the SUALSA technical sheet:
R² 0.99963, RMSE 0.094 mm, max |residual| 0.306 mm).

c is ``FlangeWidth`` (or ``Width``) minus ``WebThickness``; without a width
it is the catalogue c of the HP size with the nearest b. The estimate is
an engineering approximation, not a catalogue value. Check it before
using it for strength calculations.
"""
from __future__ import annotations

import math

from ocx_model_core.upgrade.fillers.api import FillContext, FillResult

ANGLE_DEG = 30.0

# r [mm] = I + b·B + c·C + t·T + b²·BB + c²·CC + t²·TT + bc·BC + bt·BT + ct·CT
_I = -0.15272999280553445
_B, _C, _T = -0.011774794892696843, 0.3910630391856966, -0.009493608918706665
_BB, _CC, _TT = -0.0020790543534541977, -0.0791210926710602, -0.007021158539162279
_BC, _BT, _CT = 0.025749480435316455, 0.0050090281828079316, -0.030695450266620287

# HP catalogue (b, c) in mm, UNE-EN 10067:1997.
CATALOGUE_C: tuple[tuple[float, float], ...] = (
    (80, 14.0), (100, 15.5), (120, 17.0), (140, 19.0), (160, 22.0), (180, 25.0),
    (200, 28.0), (220, 31.0), (240, 34.0), (260, 37.0), (280, 40.0), (300, 43.0),
    (320, 46.0), (340, 49.0), (370, 53.5), (400, 58.0), (430, 62.5))

RANGE = {"b": (80.0, 430.0), "c": (14.0, 62.5), "t": (5.0, 20.0)}


def estimate_radius_mm(b: float, c: float, t: float) -> float:
    """Estimated HP bulb outer radius r [mm] from b, c, t [mm]."""
    return (_I + _B * b + _C * c + _T * t + _BB * b * b + _CC * c * c + _TT * t * t
            + _BC * b * c + _BT * b * t + _CT * c * t)


def catalogue_c(b: float) -> float:
    """Catalogue bulb width c of the HP size with the nearest height (ties → smaller b)."""
    return min(CATALOGUE_C, key=lambda e: (abs(e[0] - b), e[0]))[1]


def _fmt(x: float) -> str:
    return f"{x:.4g}"


class HpBulbFlatFiller:
    """Fill a missing ``BulbAngle`` (30°) and ``BulbOuterRadius`` (estimator)."""

    name = "hp-bulb-flat"
    targets = ("BulbFlatT",)

    def fill(self, ctx: FillContext) -> FillResult:
        res = FillResult()
        height, web = ctx.values.get("height"), ctx.values.get("web_thickness")
        if height is None or web is None:
            return res
        units = ctx.units

        def mm(q) -> float:
            return units.to_si(q.numericvalue, q.unit) * 1000.0

        if "bulb_angle" in ctx.missing:
            unit = units.angle_unit()
            value = ANGLE_DEG if units.is_degree(unit) else math.radians(ANGLE_DEG)
            res.values["bulb_angle"] = ctx.quantity("bulb_angle", value, unit)
            res.notes["bulb_angle"] = f"{ANGLE_DEG:g} deg (HP standard bulb angle)"
        if "bulb_outer_radius" not in ctx.missing:
            return res
        try:
            b, t = mm(height), mm(web)
            width = ctx.values.get("width") or ctx.values.get("flange_width")
            if width is None:
                c, origin = catalogue_c(b), "; c from catalogue (no width)"
            else:
                c, origin = mm(width) - t, ""
        except (KeyError, TypeError) as exc:
            res.warnings.append(f"cannot read b/c/t for BulbOuterRadius: {exc!r}")
            return res
        inputs = {"b": b, "c": c, "t": t}
        outside = [f"{k}={_fmt(v)}" for k, v in inputs.items()
                   if not RANGE[k][0] <= v <= RANGE[k][1]]
        if outside:
            res.warnings.append(
                f"{', '.join(outside)} mm outside the HP estimator range "
                "(b 80-430, c 14-62.5, t 5-20 mm)")
        r = estimate_radius_mm(b, c, t)
        if r <= 0:
            res.warnings.append(f"estimated r={r:.3f} mm <= 0; BulbOuterRadius not filled")
            return res
        res.values["bulb_outer_radius"] = ctx.quantity(
            "bulb_outer_radius", units.from_si(r / 1000.0, height.unit), height.unit)
        res.notes["bulb_outer_radius"] = (
            f"r={r:.3f} mm from b={_fmt(b)}, c={_fmt(c)}, t={_fmt(t)} mm (HP estimator){origin}")
        return res
