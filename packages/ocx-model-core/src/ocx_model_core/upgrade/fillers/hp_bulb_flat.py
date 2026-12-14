"""Built-in ``hp-bulb-flat`` filler: BulbAngle and BulbOuterRadius of HP profiles.

OCX 3.2.0 made ``BulbFlat/BulbAngle`` and ``BulbFlat/BulbOuterRadius``
required; 3.0.x/3.1.0 models usually omit them. For Holland profiles (HP
bulb flats, UNE-EN 10067:1997) the bulb angle is 30° and the outer radius
r follows from the height b, the bulb width c and the web thickness t by
the estimator in :mod:`ocx_model_core.sections.holland` (shared with the
IR section contours).

c is ``FlangeWidth`` (or ``Width``) minus ``WebThickness``; without a width
it is the catalogue c of the HP size with the nearest b. The estimate is
an engineering approximation, not a catalogue value. Check it before
using it for strength calculations.
"""
from __future__ import annotations

import math

from ocx_model_core.sections.holland import (
    ANGLE_DEG,
    CATALOGUE_C,
    RANGE,
    RANGE_TEXT,
    catalogue_c,
    estimate_radius_mm,
    outside_range,
)
from ocx_model_core.upgrade.fillers.api import FillContext, FillResult

__all__ = ["CATALOGUE_C", "RANGE", "HpBulbFlatFiller", "catalogue_c", "estimate_radius_mm"]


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
        outside = outside_range(b, c, t)
        if outside:
            res.warnings.append(
                f"{', '.join(outside)} mm outside the HP estimator range "
                f"({RANGE_TEXT})")
        r = estimate_radius_mm(b, c, t)
        if r <= 0:
            res.warnings.append(f"estimated r={r:.3f} mm <= 0; BulbOuterRadius not filled")
            return res
        res.values["bulb_outer_radius"] = ctx.quantity(
            "bulb_outer_radius", units.from_si(r / 1000.0, height.unit), height.unit)
        res.notes["bulb_outer_radius"] = (
            f"r={r:.3f} mm from b={_fmt(b)}, c={_fmt(c)}, t={_fmt(t)} mm (HP estimator){origin}")
        return res
