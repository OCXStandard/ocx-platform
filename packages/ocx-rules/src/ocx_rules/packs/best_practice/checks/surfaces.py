"""OCX-GEO-006: a surface's PointOnSurface must lie on its trimmed surface.

Candidate surfaces are the support surfaces of panels and plates
(``unbounded_geometry``): inline patches and those reached through a
SurfaceRef (a Surface or every member of a SurfaceCollection). GridRef
planes have no PointOnSurface and are ignored.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from ocx_geometry.topology2d import point_polyline_distance
from shapely.geometry import Point, Polygon

from ocx_rules.model import CheckOutcome, Finding, OutcomeCollector

_RULE = "OCX-GEO-006"


@dataclass
class _Candidate:
    surface: object
    element_id: str | None
    guid: str | None
    # The sole owner's OuterContour curves; None when the surface is
    # referenced or shared (no OuterContour fallback then).
    contours: tuple | None


def _inline(ug) -> tuple:
    if ug is None:
        return ()
    if ug.surfaces:
        return tuple(ug.surfaces)
    return (ug.surface,) if ug.surface is not None else ()


def _referenced(vessel, ug) -> list:
    """``(geometry, wrapper)`` pairs for a SurfaceRef (wrapper has id/guidref)."""
    ref = ug.surface_ref if ug is not None else None
    if not ref:
        return []
    surf = vessel.surfaces.get(ref)
    if surf is not None:
        return [(surf.geometry, surf)] if surf.geometry is not None else []
    coll = vessel.surface_collections.get(ref)
    if coll is None:
        return []
    return [(m.geometry, m) for m in coll.surfaces if m.geometry is not None]


def _candidates(vessel) -> list[_Candidate]:
    found: dict[int, _Candidate] = {}
    owners = [(p, tuple(p.outer_contours)) for p in vessel.panels.values()]
    owners += [(p, (p.outer_contour,) if p.outer_contour is not None else ())
               for p in vessel.plates.values()]
    for owner, contours in owners:
        ug = owner.unbounded_geometry
        for s in _inline(ug):
            if id(s) in found:
                found[id(s)].contours = None
                continue
            found[id(s)] = _Candidate(
                s, s.id or owner.id, None if s.id else owner.guidref, contours)
        for s, wrapper in _referenced(vessel, ug):
            if id(s) in found:
                found[id(s)].contours = None
                continue
            found[id(s)] = _Candidate(
                s, s.id or wrapper.id, None if s.id else wrapper.guidref, None)
    return list(found.values())


def _trim_boundaries(cand: _Candidate) -> tuple:
    fbc = getattr(cand.surface, "face_boundary_curve", None)
    if fbc is not None:
        return (fbc,)
    return cand.contours or ()


def _inside_uv(param, pts: np.ndarray, uv_p: np.ndarray) -> bool:
    """True when ``uv_p`` lies inside the boundary ``pts`` mapped to uv."""
    buv = np.asarray(param.inverse(pts), dtype=float)
    if param.periodic_u:
        # Put the boundary on the point's branch of the periodic u, then
        # make it continuous so a trim across the seam stays one polygon.
        u = uv_p[0] + np.mod(buv[:, 0] - uv_p[0] + math.pi, 2 * math.pi) - math.pi
        buv[:, 0] = np.unwrap(u)
    if not np.all(np.isfinite(buv)):
        raise ValueError("non-finite boundary uv")
    poly = Polygon(buv).buffer(0)
    if not param.periodic_u:
        return bool(poly.covers(Point(uv_p)))
    # The unwrapped polygon may sit one period away from the point (wide
    # trims containing the point's antipode), so test neighbouring branches.
    return any(poly.covers(Point(uv_p[0] + k * 2 * math.pi, uv_p[1]))
               for k in (-1, 0, 1))


def _check_one(geo, cand: _Candidate, tol_m: float,
               out: OutcomeCollector) -> None:
    pos = getattr(cand.surface, "point_on_surface", None)
    if pos is None:
        return
    param = geo.surface_param(cand.surface)
    if param is None:
        out.unchecked("no buildable surface", cand.element_id, cand.guid)
        return
    p = np.asarray(geo.length.point(pos), dtype=float)
    try:
        uv = np.asarray(param.inverse(p[None, :]), dtype=float)
        d = float(np.linalg.norm(param.evaluate(uv)[0] - p))
    except Exception:
        d = math.nan
    if not math.isfinite(d):
        out.unchecked("surface inversion failed", cand.element_id, cand.guid)
        return
    if d > tol_m:
        out.add(Finding(
            message=(f"PointOnSurface lies {d * 1000:.1f} mm off the surface "
                     f"(tolerance {tol_m * 1000:g} mm)"),
            element_id=cand.element_id, guid=cand.guid))
        return

    boundaries = _trim_boundaries(cand)
    if not boundaries:
        return
    best = math.inf
    usable = False
    for curve in boundaries:
        pts = geo.sample(curve)
        if pts is None or len(pts) < 3:
            continue
        try:
            inside = _inside_uv(param, pts, uv[0])
        except Exception:
            continue
        usable = True
        dist = point_polyline_distance(p, np.vstack([pts, pts[:1]]))
        if inside or dist <= tol_m:
            return
        best = min(best, dist)
    if not usable:
        out.unchecked("unusable trim boundary", cand.element_id, cand.guid)
        return
    out.add(Finding(
        message=(f"PointOnSurface lies outside the trimmed surface "
                 f"({best * 1000:.1f} mm from its boundary)"),
        element_id=cand.element_id, guid=cand.guid))


def surface_point_on_trimmed_surface(context, params) -> CheckOutcome:
    """OCX-GEO-006: PointOnSurface on the surface and inside its trim."""
    out = OutcomeCollector(_RULE)
    tol_m = float(params.get("on_surface_tolerance_mm", 1.0)) / 1000.0
    for cand in _candidates(context.vessel):
        _check_one(context.geometry, cand, tol_m, out)
    return out.outcome()
