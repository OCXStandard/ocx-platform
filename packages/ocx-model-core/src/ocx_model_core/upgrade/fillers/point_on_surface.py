"""Built-in ``point-on-surface`` filler: a real PointOnSurface for NURBS surfaces.

OCX 3.2.0 made ``Surface/PointOnSurface`` required, and 3.0.x/3.1.0 NURBS
surfaces usually omit it. Without a filler the converter writes a (0, 0, 0)
placeholder, which is generally not on the surface (rule OCX-GEO-006).

The filler prefers the start point of the ``FaceBoundaryCurve``: a trim
boundary lies on its surface (within the CAD tolerance) and the point is
on the trimmed face. Line, polyline, arc and clamped NURBS segments are
read, also inside composite curves. Boundaries in uv space are skipped.

Otherwise it falls back to the corner control point ``P[0][0]``, which a
clamped NURBS surface interpolates exactly whatever the weights are. That
point is on the surface but may be outside the trim. Unclamped surfaces
without a usable boundary get no value and a warning, so the placeholder
stays.
"""
from __future__ import annotations

import typing
from typing import Any

from ocx_model_core.upgrade.fillers.api import FillContext, FillResult, _member

FIELD = "point_on_surface"
# Contour / composite segment lists, in the order they are searched.
_SEGMENTS = ("line3_d", "poly_line3_d", "circum_arc3_d", "nurbs3_d", "composite_curve3_d")


def _clamped(props, knots) -> bool:
    degree = getattr(props, "degree", None)
    values = list(getattr(knots, "value", None) or ())
    if degree is None or len(values) < 2 * (degree + 1):
        return False
    return len(set(values[:degree + 1])) == 1 and len(set(values[-(degree + 1):])) == 1


def _start(curve: Any) -> Any | None:
    """A 3-D point on *curve* (its start), or None when not readable."""
    point = getattr(curve, "start_point", None)
    if point is not None:
        return point
    points = getattr(curve, "point3_d", None)
    if points:
        return points[0]
    ctrl = getattr(curve, "control_pt_list", None)
    if ctrl is not None:
        pts = getattr(ctrl, "control_point", None)
        if pts and _clamped(getattr(curve, "nurbsproperties", None),
                            getattr(curve, "knot_vector", None)):
            return pts[0]
        return None
    for name in _SEGMENTS:
        for segment in getattr(curve, name, None) or ():
            point = _start(segment)
            if point is not None:
                return point
    return None


def _boundary_point(boundaries) -> Any | None:
    for fbc in boundaries or ():
        if getattr(fbc, "is_uvspace", False):
            continue
        point = _start(fbc)
        if point is not None:
            return point
    return None


class PointOnSurfaceFiller:
    """Fill a missing NURBS ``PointOnSurface`` from its trim boundary or corner."""

    name = "point-on-surface"
    targets = ("NurbssurfaceT",)

    def fill(self, ctx: FillContext) -> FillResult:
        res = FillResult()
        if FIELD not in ctx.missing:
            return res
        v = ctx.values
        point = _boundary_point(v.get("face_boundary_curve"))
        note = "start point of the trim boundary (FaceBoundaryCurve)"
        if point is None:
            rows = v.get("control_pt_list") or []
            corners = getattr(rows[0], "control_point", None) if rows else None
            if not corners:
                res.warnings.append("no control points; PointOnSurface not filled")
                return res
            if not (_clamped(v.get("u_nurbsproperties"), v.get("uknot_vector"))
                    and _clamped(v.get("v_nurbsproperties"), v.get("vknot_vector"))):
                res.warnings.append(
                    "knot vectors are not clamped, so no control point is known to lie "
                    "on the surface; PointOnSurface not filled")
                return res
            point = corners[0]
            note = "corner control point P[0][0] of the clamped NURBS surface"
        point_cls = _member(typing.get_type_hints(ctx.target_cls)[FIELD])
        res.values[FIELD] = point_cls(coordinates=list(point.coordinates), unit=point.unit)
        res.notes[FIELD] = note
        return res