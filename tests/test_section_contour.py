"""Section contour primitives and polygon properties (ocx_model_core.sections)."""
from __future__ import annotations

import math

import pytest
from ocx_model_core.sections.contour import (
    SectionContour,
    arc,
    fillet,
    is_simple,
    normalise,
    signed_area,
)
from ocx_model_core.sections.properties import contour_properties


def test_arc_includes_endpoints_and_axis_extremes():
    pts = arc(0.0, 0.0, 1.0, math.radians(-60), math.radians(90))
    assert pts[0] == pytest.approx((0.5, -math.sqrt(3) / 2))
    assert pts[-1] == pytest.approx((0.0, 1.0), abs=1e-12)
    assert max(u for u, _ in pts) == pytest.approx(1.0)
    steps = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    assert max(steps) <= 2 * math.sin(math.radians(2.5)) + 1e-12


def test_fillet_left_turn_is_tangent_arc():
    pts = fillet((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 0.25)
    # left turn: corner (0,0) going -u then +v; centre (0.25, 0.25)
    assert pts[0] == pytest.approx((0.25, 0.0))
    assert pts[-1] == pytest.approx((0.0, 0.25))
    for p in pts:
        assert math.dist(p, (0.25, 0.25)) == pytest.approx(0.25)


def test_fillet_right_turn_is_tangent_arc():
    pts = fillet((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), 0.25)
    # right turn: up then +u; centre (0.25, 0.75)
    assert pts[0] == pytest.approx((0.0, 0.75))
    assert pts[-1] == pytest.approx((0.25, 1.0))
    for p in pts:
        assert math.dist(p, (0.25, 0.75)) == pytest.approx(0.25)


def test_fillet_zero_radius_keeps_corner():
    assert fillet((0, 0), (1, 0), (1, 1), 0.0) == [(1, 0)]


def test_fillet_too_large_raises():
    with pytest.raises(ValueError):
        fillet((0.0, 0.0), (0.1, 0.0), (0.1, 1.0), 1.0)


def test_normalise_roots_orients_and_dedups():
    c = normalise([(1, 1), (1, 3), (3, 3), (3, 1), (1, 1)],
                  [[(1.5, 1.5), (2.5, 1.5), (2.5, 2.5), (1.5, 2.5)]])
    assert min(u for u, _ in c.outer) == 0 and min(v for _, v in c.outer) == 0
    assert len(c.outer) == 4
    assert signed_area(c.outer) > 0 and signed_area(c.holes[0]) < 0


def test_is_simple():
    assert is_simple([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert not is_simple([(0, 0), (2, 1), (2, 0), (0, 2)])  # crossing edges
    assert not is_simple([(0, 0), (1, 0), (2, 0)])  # zero area
    assert not is_simple([(0, 0)])


def test_is_simple_rejects_collinear_overlap_of_non_adjacent_edges():
    # edge (3,0)-(1,0) lies on edge (0,0)-(4,0)
    assert not is_simple([(0, 0), (4, 0), (4, 1), (3, 1), (3, 0), (1, 0), (1, 1), (0, 1)])


def test_contour_properties_subtracts_holes():
    c = SectionContour(outer=((0, 0), (2, 0), (2, 2), (0, 2)),
                       holes=(((0.5, 0.5), (0.5, 1.0), (1.0, 1.0), (1.0, 0.5)),))
    p = contour_properties(c)
    assert p.area == pytest.approx(4 - 0.25)
    assert p.centroid_u == pytest.approx((4 * 1 - 0.25 * 0.75) / 3.75)


def test_contour_properties_rejects_self_intersecting_ring():
    bowtie = SectionContour(outer=((0, 0), (2, 1), (2, 0), (0, 2)))  # signed area 1
    assert contour_properties(bowtie) is None


def test_contour_properties_rejects_hole_outside_outer_ring():
    c = SectionContour(outer=((0, 0), (2, 0), (2, 2), (0, 2)),
                       holes=(((3, 3), (3, 4), (4, 4), (4, 3)),))
    assert contour_properties(c) is None


def test_contour_properties_rejects_hole_crossing_outer_ring():
    c = SectionContour(outer=((0, 0), (2, 0), (2, 2), (0, 2)),
                       holes=(((1, 1), (1, 3), (3, 3), (3, 1)),))
    assert contour_properties(c) is None
