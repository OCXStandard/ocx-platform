"""Bulb-flat (Holland profile) outline with nose radius, flank angle and inner fillet."""
from __future__ import annotations

import math

from loguru import logger

from ocx_model_core.model.ir.sections import IrBulbFlatSection
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections.contour import Point, arc, fillet
from ocx_model_core.sections.holland import (
    ANGLE_DEG,
    RANGE_TEXT,
    catalogue_c,
    estimate_radius_mm,
    outside_range,
)


def bulb_outline(h: float, t: float, w: float, alpha: float, r: float,
                 r1: float | None = None, r_top: float = 0.0) -> list[Point]:
    """CCW bulb-flat outline, root (0, 0) at the plate side of the web's back face.

    h height, t web thickness, w overall bulb width, alpha flank angle [rad],
    r nose (outer) radius, r1 inner fillet radius (default r), r_top fillet at
    the top back corner. Raises ValueError for impossible dimensions.
    """
    r1 = r if r1 is None else r1
    if not (0 < t < w and 0 < r < w - t and 0 < alpha < math.pi / 2 and r < h):
        raise ValueError(f"invalid bulb h={h:g} t={t:g} w={w:g} alpha={alpha:g} r={r:g}")
    cu, cv = w - r, h - r
    tu, tv = cu + r * math.sin(alpha), cv - r * math.cos(alpha)
    v_flank = tv - (tu - t) * math.tan(alpha)
    if v_flank <= 0:
        raise ValueError(f"bulb flank reaches below the plate side (v={v_flank:g})")
    pts: list[Point] = [(0.0, 0.0), (t, 0.0)]
    pts += fillet((t, 0.0), (t, v_flank), (tu, tv), r1)
    pts += arc(cu, cv, r, alpha - math.pi / 2, math.pi / 2)
    pts += fillet((cu, h), (0.0, h), (0.0, 0.0), r_top)
    return pts


def bulb_contour(section: IrBulbFlatSection, length: LengthResolver) -> list[Point] | None:
    """Bulb outline in metres, filling a missing angle, radius or width like ``hp-bulb-flat``."""
    q = length.qty
    h, t = q(section.height), q(section.web_thickness)
    if h is None or t is None:
        return None
    w = q(section.flange_width)
    if w is None:
        w = q(section.width)
    sid = section.id
    if w is None:
        c_mm = catalogue_c(h * 1000.0)
        w = t + c_mm / 1000.0
        logger.warning("BulbFlat {}: no bulb width; using catalogue c={:g} mm", sid, c_mm)
    alpha = length.angle_rad(section.bulb_angle)
    if alpha is None:
        alpha = math.radians(ANGLE_DEG)
        logger.warning("BulbFlat {}: no BulbAngle; assuming {:g} deg", sid, ANGLE_DEG)
    r = q(section.bulb_outer_radius)
    if r is None:
        b_mm, c_mm, t_mm = h * 1000.0, (w - t) * 1000.0, t * 1000.0
        r_mm = estimate_radius_mm(b_mm, c_mm, t_mm)
        outside = outside_range(b_mm, c_mm, t_mm)
        note = f"; {', '.join(outside)} outside the HP estimator range ({RANGE_TEXT})" \
            if outside else ""
        if r_mm <= 0:
            logger.warning("BulbFlat {}: estimated r={:.3f} mm <= 0; no contour{}",
                           sid, r_mm, note)
            return None
        r = r_mm / 1000.0
        logger.warning("BulbFlat {}: no BulbOuterRadius; estimated r={:.3f} mm{}",
                       sid, r_mm, note)
    r1 = q(section.bulb_inner_radius)
    r_top = q(section.bulb_top_radius) or 0.0
    try:
        return bulb_outline(h, t, w, alpha, r, r1, r_top)
    except ValueError as exc:
        logger.warning("BulbFlat {}: {}", sid, exc)
        return None
