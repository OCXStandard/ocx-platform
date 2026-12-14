"""Area and area centroid of a section contour (shoelace / Green's theorem)."""
from __future__ import annotations

from collections.abc import Sequence

from ocx_model_core.model.ir.sections import IrSectionProperties
from ocx_model_core.sections.contour import Point, SectionContour, holes_valid, is_simple


def _moments(ring: Sequence[Point]) -> tuple[float, float, float]:
    """(|A|, S_u, S_v) of a ring: absolute area and first moments, orientation-independent."""
    a = su = sv = 0.0
    n = len(ring)
    for i in range(n):
        (u0, v0), (u1, v1) = ring[i], ring[(i + 1) % n]
        cross = u0 * v1 - u1 * v0
        a += cross
        su += (u0 + u1) * cross
        sv += (v0 + v1) * cross
    a, su, sv = a / 2.0, su / 6.0, sv / 6.0
    return (-a, -su, -sv) if a < 0 else (a, su, sv)


def contour_properties(contour: SectionContour) -> IrSectionProperties | None:
    """Net area and centroid (outer minus holes).

    None unless every ring is simple, the holes lie inside the outer ring
    without touching it or each other, and the net area is positive.
    """
    if not all(is_simple(r) for r in (contour.outer, *contour.holes)):
        return None
    if not holes_valid(contour.outer, contour.holes):
        return None
    area, su, sv = _moments(contour.outer)
    for hole in contour.holes:
        ha, hsu, hsv = _moments(hole)
        area, su, sv = area - ha, su - hsu, sv - hsv
    if area <= 0:
        return None
    return IrSectionProperties(area=area, centroid_u=su / area, centroid_v=sv / area)
