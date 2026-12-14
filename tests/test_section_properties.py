"""Section contours, area and area centroid (ocx_model_core.sections)."""
from __future__ import annotations

import csv
import math
from pathlib import Path

import pytest
from loguru import logger
from ocx_model_core.model.ir.base import Quantity
from ocx_model_core.model.ir.sections import (
    IrAngleSection,
    IrBulbFlatSection,
    IrFlatBarSection,
    IrGenericSection,
    IrHalfRoundSection,
    IrHexagonSection,
    IrISection,
    IrLSection,
    IrLSectionOvershootFlange,
    IrLSectionOvershootWeb,
    IrOctagonSection,
    IrRectangularTubeSection,
    IrRoundSection,
    IrSquareSection,
    IrTSection,
    IrTubeSection,
    IrUSection,
    IrZSection,
)
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections import compute_section_properties, section_contour
from ocx_model_core.sections.contour import signed_area

LR = LengthResolver({})
HP_CSV = Path(__file__).parent / "data" / "hp_profiles.csv"


def m(v):
    return Quantity(v, "Um")


def mm(v):
    return Quantity(v, "Umm")


def _warnings(fn):
    records: list[str] = []
    sink = logger.add(lambda msg: records.append(msg.record["message"]), level="WARNING")
    try:
        result = fn()
    finally:
        logger.remove(sink)
    return result, records


def _props(section):
    return compute_section_properties(section, LR)


def _composite(*parts):
    """Area and centroid of rectangles (u0, u1, v0, v1) with sign (+1 add, -1 cut)."""
    a = su = sv = 0.0
    for sign, (u0, u1, v0, v1) in parts:
        ar = sign * (u1 - u0) * (v1 - v0)
        a += ar
        su += ar * (u0 + u1) / 2
        sv += ar * (v0 + v1) / 2
    return a, su / a, sv / a


def _check(section, area, cu, cv, rel=1e-9):
    p = _props(section)
    assert p is not None
    assert p.area == pytest.approx(area, rel=rel)
    assert p.centroid_u == pytest.approx(cu, rel=rel)
    assert p.centroid_v == pytest.approx(cv, rel=rel)


class TestAnalyticShapes:
    def test_flat_bar(self):
        _check(IrFlatBarSection(id="s", height=m(0.2), width=m(0.01)), 0.002, 0.005, 0.1)

    def test_square_in_mm(self):
        _check(IrSquareSection(id="s", height=mm(50)), 0.0025, 0.025, 0.025)

    def test_t_bar(self):
        h, w, tw, tf = 0.3, 0.1, 0.01, 0.02
        _check(IrTSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, ((w - tw) / 2, (w + tw) / 2, 0, h - tf)), (1, (0, w, h - tf, h))))

    def test_i_bar(self):
        h, w, tw, tf = 0.2, 0.1, 0.008, 0.012
        _check(IrISection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, ((w - tw) / 2, (w + tw) / 2, tf, h - tf)),
                           (1, (0, w, h - tf, h))))

    def test_l_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.01, 0.012
        _check(IrLSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, tw, 0, h - tf)), (1, (0, w, h - tf, h))))

    def test_angle(self):
        _check(IrAngleSection(id="s", leg_length=m(0.1), leg_thickness=m(0.01)),
               *_composite((1, (0, 0.01, 0, 0.09)), (1, (0, 0.1, 0.09, 0.1))))

    def test_l_overshoot_flange(self):
        h, w, tw, tf, ov = 0.2, 0.1, 0.01, 0.012, 0.02
        sec = IrLSectionOvershootFlange(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                                        flange_thickness=m(tf), overshoot=m(ov))
        _check(sec, *_composite((1, (ov, ov + tw, 0, h - tf)), (1, (0, w, h - tf, h))))
        outer = section_contour(sec, LR).outer
        assert max(u for u, _ in outer) == pytest.approx(w)   # overshoot included in width

    def test_l_overshoot_web(self):
        h, w, tw, tf, ov = 0.2, 0.08, 0.01, 0.012, 0.015
        sec = IrLSectionOvershootWeb(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                                     flange_thickness=m(tf), overshoot=m(ov))
        _check(sec, *_composite((1, (0, tw, 0, h + ov)), (1, (tw, w, h - tf, h))))
        outer = section_contour(sec, LR).outer
        assert max(v for _, v in outer) == pytest.approx(h + ov)

    def test_u_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.008, 0.012
        _check(IrUSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, (0, tw, tf, h - tf)), (1, (0, w, h - tf, h))))

    def test_z_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.008, 0.012
        _check(IrZSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, (w - tw, w, tf, h - tf)),
                           (1, (w - tw, 2 * w - tw, h - tf, h))))

    def test_rectangular_tube_has_hole(self):
        h, w, t = 0.1, 0.2, 0.01
        sec = IrRectangularTubeSection(id="s", height=m(h), width=m(w), thickness=m(t))
        _check(sec, *_composite((1, (0, w, 0, h)), (-1, (t, w - t, t, h - t))))
        assert len(section_contour(sec, LR).holes) == 1

    def test_round(self):
        _check(IrRoundSection(id="s", diameter=m(0.1)), math.pi * 0.05 ** 2, 0.05, 0.05,
               rel=5e-3)

    def test_tube(self):
        d, t = 0.2, 0.01
        _check(IrTubeSection(id="s", diameter=m(d), thickness=m(t)),
               math.pi * ((d / 2) ** 2 - (d / 2 - t) ** 2), d / 2, d / 2, rel=5e-3)

    def test_half_round(self):
        r = 0.05
        _check(IrHalfRoundSection(id="s", diameter=m(2 * r)), math.pi * r * r / 2, r,
               4 * r / (3 * math.pi), rel=5e-3)

    @pytest.mark.parametrize("cls, n", [(IrHexagonSection, 6), (IrOctagonSection, 8)])
    def test_regular_polygons(self, cls, n):
        af = 0.04
        sec = cls(id="s", height=m(af))
        outer = section_contour(sec, LR).outer
        width = max(u for u, _ in outer)
        _check(sec, n * (af / 2) ** 2 * math.tan(math.pi / n), width / 2, af / 2)
        assert max(v for _, v in outer) == pytest.approx(af)   # height across flats


class TestContours:
    ALL = [
        IrFlatBarSection(id="fb", height=m(0.2), width=m(0.01)),
        IrTSection(id="t", height=m(0.3), width=m(0.1), web_thickness=m(0.01),
                   flange_thickness=m(0.02)),
        IrBulbFlatSection(id="hp", height=m(0.24), web_thickness=m(0.011),
                          flange_width=m(0.045)),
        IrTubeSection(id="tube", diameter=m(0.2), thickness=m(0.01)),
        IrHalfRoundSection(id="hr", diameter=m(0.1)),
        IrZSection(id="z", height=m(0.2), width=m(0.08), web_thickness=m(0.008),
                   flange_thickness=m(0.012)),
    ]

    @pytest.mark.parametrize("section", ALL, ids=lambda s: s.id)
    def test_outer_ccw_rooted_and_holes_cw(self, section):
        c = section_contour(section, LR)
        assert signed_area(c.outer) > 0
        assert min(u for u, _ in c.outer) == pytest.approx(0.0, abs=1e-12)
        assert min(v for _, v in c.outer) == pytest.approx(0.0, abs=1e-12)
        assert all(signed_area(h) < 0 for h in c.holes)
        assert c.outer[0] != c.outer[-1]

    def test_tube_without_thickness_is_solid_with_warning(self):
        props, warnings = _warnings(lambda: _props(IrTubeSection(id="tb", diameter=m(0.1))))
        assert props.area == pytest.approx(math.pi * 0.05 ** 2, rel=5e-3)
        assert any("tb" in w and "solid" in w for w in warnings)

    def test_missing_dimension_gives_none(self):
        assert section_contour(IrFlatBarSection(id="s", height=m(0.2)), LR) is None
        assert _props(IrTSection(id="s", height=m(0.2))) is None

    def test_generic_gives_none(self):
        assert _props(IrGenericSection(id="g")) is None

    def test_zero_size_gives_degenerate_contour_and_no_properties(self):
        s = IrFlatBarSection(id="s", height=m(0.0), width=m(0.0))
        assert section_contour(s, LR) is not None  # kept for OCX-PROP-003
        assert _props(s) is None

    def test_negative_dimension_gives_none(self):
        assert section_contour(IrFlatBarSection(id="s", height=m(0.2), width=m(-0.01)),
                               LR) is None


def _hp_rows():
    with HP_CSV.open(newline="") as fh:
        return list(csv.DictReader(fh))


def _hp_section(row, **extra):
    b, t, c = float(row["b_mm"]), float(row["t_mm"]), float(row["c_mm"])
    return IrBulbFlatSection(id=row["designation"], height=mm(b), web_thickness=mm(t),
                             flange_width=mm(t + c), **extra)


class TestBulbFlat:
    @pytest.mark.parametrize("row", _hp_rows(), ids=lambda r: r["designation"])
    def test_matches_catalogue(self, row):
        sec = _hp_section(row, bulb_angle=Quantity(30.0, "Udeg"),
                          bulb_outer_radius=mm(float(row["r_mm"])))
        p = _props(sec)
        h = float(row["b_mm"]) / 1000
        # centroid d is measured from the plate side (v = 0)
        assert p.centroid_v == pytest.approx(float(row["centroid_cm"]) / 100, abs=0.005 * h)
        if row["designation"] == "HP 300x11":
            pytest.skip("catalogue area of HP 300x11 is a transcription error in the source")
        assert p.area == pytest.approx(float(row["area_cm2"]) * 1e-4, rel=0.01)

    def test_missing_angle_and_radius_use_hp_estimator(self):
        row = next(r for r in _hp_rows() if r["designation"] == "HP 200x10")
        props, warnings = _warnings(lambda: _props(_hp_section(row)))
        assert props.area == pytest.approx(25.66e-4, rel=0.01)
        assert any("BulbAngle" in w and "30" in w for w in warnings)
        assert any("BulbOuterRadius" in w and "r=8.07" in w for w in warnings)

    def test_angle_in_radians_from_registry_free_unit(self):
        row = next(r for r in _hp_rows() if r["designation"] == "HP 200x10")
        deg = _props(_hp_section(row, bulb_angle=Quantity(30.0, "Udeg"),
                                 bulb_outer_radius=mm(8)))
        rad = _props(_hp_section(row, bulb_angle=Quantity(math.radians(30), "URad"),
                                 bulb_outer_radius=mm(8)))
        assert rad.area == pytest.approx(deg.area)

    def test_missing_width_uses_catalogue_c(self):
        sec = IrBulbFlatSection(id="w", height=mm(200), web_thickness=mm(10))
        props, warnings = _warnings(lambda: _props(sec))
        assert props.area == pytest.approx(25.66e-4, rel=0.01)
        assert any("catalogue c=28" in w for w in warnings)

    def test_outside_estimator_range_warns(self):
        sec = IrBulbFlatSection(id="big", height=mm(450), web_thickness=mm(22),
                                flange_width=mm(86))
        props, warnings = _warnings(lambda: _props(sec))
        assert props is not None
        assert any("outside the HP estimator range" in w for w in warnings)

    def test_impossible_radius_gives_none(self):
        sec = IrBulbFlatSection(id="bad", height=mm(200), web_thickness=mm(10),
                                flange_width=mm(38), bulb_angle=Quantity(30.0, "Udeg"),
                                bulb_outer_radius=mm(40))
        props, warnings = _warnings(lambda: _props(sec))
        assert props is None
        assert any("bad" in w for w in warnings)

    def test_missing_height_gives_none(self):
        assert _props(IrBulbFlatSection(id="s", web_thickness=mm(10))) is None


def test_builder_fills_section_properties():
    from tests.conftest import _build_session

    _, ir = _build_session("tests/data/fill/tr02_tc03_nast.3docx")
    by_name = {s.name: s for s in ir.sections.values()}
    hp = by_name["HP200X10"].section_properties
    assert hp.area == pytest.approx(25.66e-4, rel=0.01)
    tube = by_name["CH200X10"].section_properties
    assert tube.area == pytest.approx(math.pi * (0.1 ** 2 - 0.09 ** 2), rel=5e-3)
    rhs = by_name["RH200X100X10"].section_properties
    assert rhs.area == pytest.approx(0.2 * 0.1 - 0.18 * 0.08)
    assert (rhs.centroid_u, rhs.centroid_v) == pytest.approx((0.1, 0.05))
