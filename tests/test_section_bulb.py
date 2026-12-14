"""Holland bulb-flat outline construction (ocx_model_core.sections.bulb)."""
from __future__ import annotations

import math

import pytest
from ocx_model_core.sections.bulb import bulb_outline
from ocx_model_core.sections.contour import is_simple, signed_area


def test_outline_spans_width_and_height():
    pts = bulb_outline(0.2, 0.01, 0.038, math.radians(30), 0.008)
    assert max(u for u, _ in pts) == pytest.approx(0.038)
    assert max(v for _, v in pts) == pytest.approx(0.2)
    assert min(u for u, _ in pts) == 0 and min(v for _, v in pts) == 0


def test_outline_is_simple_and_ccw():
    pts = bulb_outline(0.2, 0.01, 0.038, math.radians(30), 0.008, r_top=0.002)
    assert is_simple(pts)
    assert signed_area(pts) > 0


@pytest.mark.parametrize("args", [
    (0.2, 0.04, 0.038, math.radians(30), 0.008),   # t >= w
    (0.2, 0.01, 0.038, math.radians(30), 0.04),    # r >= w - t
    (0.2, 0.01, 0.038, math.radians(95), 0.008),   # alpha >= 90 deg
    (0.01, 0.005, 0.2, math.radians(60), 0.008),   # flank below the plate side
])
def test_impossible_geometry_raises(args):
    with pytest.raises(ValueError):
        bulb_outline(*args)
