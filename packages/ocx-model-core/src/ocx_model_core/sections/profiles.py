"""Per-type contour builders for IR bar sections (no rolling radii except bulb flats).

Frame: OCX bar-section u-v, web along +v, plate side at v = 0, flanges and
bulbs toward +u, root (0, 0) at the lower-left of the outer bounding box.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from loguru import logger

from ocx_model_core.model.ir.sections import (
    IrAngleSection,
    IrBulbFlatSection,
    IrFlatBarSection,
    IrHalfRoundSection,
    IrHexagonSection,
    IrISection,
    IrLSection,
    IrLSectionOvershootFlange,
    IrLSectionOvershootWeb,
    IrOctagonSection,
    IrRectangularTubeSection,
    IrRoundSection,
    IrSection,
    IrSectionProperties,
    IrSquareSection,
    IrTSection,
    IrTubeSection,
    IrUSection,
    IrZSection,
)
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections.bulb import bulb_contour
from ocx_model_core.sections.contour import (
    Point,
    SectionContour,
    arc,
    circle,
    normalise,
    rect,
    regular_polygon,
)
from ocx_model_core.sections.properties import contour_properties

Shape = tuple[list[Point], list[list[Point]]]
_Builder = Callable[[IrSection, LengthResolver], "Shape | None"]


def _dims(length: LengthResolver, *quantities) -> list[float] | None:
    """All quantities in metres, or None if any is missing or negative.

    Zero and out-of-proportion values are not rejected here: the contour is
    built as given so that degenerate sections stay visible to checks such as
    OCX-PROP-003; ``contour_properties`` refuses invalid contours.
    """
    values = [length.qty(x) for x in quantities]
    return None if any(v is None or v < 0 for v in values) else values


def _flat_bar(s: IrFlatBarSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height, s.width)
    return None if d is None else (rect(0.0, d[1], 0.0, d[0]), [])


def _square(s: IrSquareSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height)
    return None if d is None else (rect(0.0, d[0], 0.0, d[0]), [])


def _web_flange(s, length: LengthResolver) -> list[float] | None:
    return _dims(length, s.height, s.width, s.web_thickness, s.flange_thickness)


def _t_bar(s: IrTSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    a, b = (w - tw) / 2, (w + tw) / 2
    return ([(a, 0.0), (b, 0.0), (b, h - tf), (w, h - tf), (w, h), (0.0, h),
             (0.0, h - tf), (a, h - tf)], [])


def _i_bar(s: IrISection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    a, b = (w - tw) / 2, (w + tw) / 2
    return ([(0.0, 0.0), (w, 0.0), (w, tf), (b, tf), (b, h - tf), (w, h - tf), (w, h),
             (0.0, h), (0.0, h - tf), (a, h - tf), (a, tf), (0.0, tf)], [])


def _l_outline(h: float, w: float, tw: float, tf: float) -> list[Point]:
    return [(0.0, 0.0), (tw, 0.0), (tw, h - tf), (w, h - tf), (w, h), (0.0, h)]


def _l_bar(s: IrLSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    return None if d is None else (_l_outline(*d), [])


def _angle(s: IrAngleSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.leg_length, s.leg_thickness)
    if d is None:
        return None
    leg, t = d
    return (_l_outline(leg, leg, t, t), [])


def _overshoot(s, length: LengthResolver) -> tuple[list[float], float] | None:
    d = _web_flange(s, length)
    ov = 0.0 if s.overshoot is None else length.qty(s.overshoot)
    if d is None or ov is None or ov < 0:
        return None
    return d, ov


def _l_bar_of(s: IrLSectionOvershootFlange, length: LengthResolver) -> Shape | None:
    # XSD LBarOF: the flange overshoots the web; the overshoot is included in Width.
    res = _overshoot(s, length)
    if res is None:
        return None
    (h, w, tw, tf), ov = res
    return ([(ov, 0.0), (ov + tw, 0.0), (ov + tw, h - tf), (w, h - tf), (w, h), (0.0, h),
             (0.0, h - tf), (ov, h - tf)], [])


def _l_bar_ow(s: IrLSectionOvershootWeb, length: LengthResolver) -> Shape | None:
    # XSD LBarOW: the web extends `overshoot` beyond the flange (total height h + ov).
    res = _overshoot(s, length)
    if res is None:
        return None
    (h, w, tw, tf), ov = res
    return ([(0.0, 0.0), (tw, 0.0), (tw, h - tf), (w, h - tf), (w, h), (tw, h),
             (tw, h + ov), (0.0, h + ov)], [])


def _u_bar(s: IrUSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    return ([(0.0, 0.0), (w, 0.0), (w, tf), (tw, tf), (tw, h - tf), (w, h - tf), (w, h),
             (0.0, h)], [])


def _z_bar(s: IrZSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    return ([(0.0, 0.0), (w, 0.0), (w, h - tf), (2 * w - tw, h - tf), (2 * w - tw, h),
             (w - tw, h), (w - tw, tf), (0.0, tf)], [])


def _round(s: IrRoundSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    return None if d is None else (circle(d[0] / 2, d[0] / 2, d[0] / 2), [])


def _half_round(s: IrHalfRoundSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    return None if d is None else (arc(d[0] / 2, 0.0, d[0] / 2, 0.0, math.pi), [])


def _polygon(n: int) -> _Builder:
    def build(s, length: LengthResolver) -> Shape | None:
        d = _dims(length, s.height)
        return None if d is None else (regular_polygon(n, d[0]), [])
    return build


def _hollow_thickness(s, length: LengthResolver, limit: float) -> float | None:
    t = length.qty(s.thickness)
    if t is None or t <= 0 or 2 * t >= limit:
        logger.warning("Section {}: thickness missing or too large; using a solid outline", s.id)
        return None
    return t


def _tube(s: IrTubeSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    if d is None:
        return None
    r = d[0] / 2
    t = _hollow_thickness(s, length, d[0])
    holes = [] if t is None else [circle(r, r, r - t)]
    return circle(r, r, r), holes


def _rect_tube(s: IrRectangularTubeSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height, s.width)
    if d is None:
        return None
    h, w = d
    t = _hollow_thickness(s, length, min(h, w))
    holes = [] if t is None else [rect(t, w - t, t, h - t)]
    return rect(0.0, w, 0.0, h), holes


def _bulb(s: IrBulbFlatSection, length: LengthResolver) -> Shape | None:
    outline = bulb_contour(s, length)
    return None if outline is None else (outline, [])


_BUILDERS: dict[type[IrSection], _Builder] = {
    IrFlatBarSection: _flat_bar,
    IrSquareSection: _square,
    IrTSection: _t_bar,
    IrISection: _i_bar,
    IrLSection: _l_bar,
    IrAngleSection: _angle,
    IrLSectionOvershootFlange: _l_bar_of,
    IrLSectionOvershootWeb: _l_bar_ow,
    IrUSection: _u_bar,
    IrZSection: _z_bar,
    IrRoundSection: _round,
    IrHalfRoundSection: _half_round,
    IrHexagonSection: _polygon(6),
    IrOctagonSection: _polygon(8),
    IrTubeSection: _tube,
    IrRectangularTubeSection: _rect_tube,
    IrBulbFlatSection: _bulb,
}


def section_contour(section: IrSection | None, length: LengthResolver) -> SectionContour | None:
    """Contour of ``section`` in metres in the u-v frame, or None (unknown type / missing dims)."""
    if section is None:
        return None
    builder = _BUILDERS.get(type(section))
    shape = None if builder is None else builder(section, length)
    if shape is None:
        return None
    outer, holes = shape
    return normalise(outer, holes)


def compute_section_properties(section: IrSection,
                               length: LengthResolver) -> IrSectionProperties | None:
    """Area and centroid of ``section``; never raises (logs a warning and returns None)."""
    try:
        contour = section_contour(section, length)
        return None if contour is None else contour_properties(contour)
    except Exception as exc:  # noqa: BLE001 — a bad section must not break the IR build
        logger.warning("Section {}: cannot compute area/centroid: {!r}", section.id, exc)
        return None
