"""Tests for section → 2D profile polygons."""
import numpy as np
import pytest
from ocx_geometry.measure import LengthResolver
from ocx_geometry.sections_2d import fallback_polygon, section_contour_np, section_polygon
from ocx_model_core.model.ir.base import Quantity
from ocx_model_core.model.ir.sections import (
    IrAngleSection,
    IrBulbFlatSection,
    IrFlatBarSection,
    IrGenericSection,
    IrISection,
    IrLSection,
    IrRectangularTubeSection,
    IrRoundSection,
    IrSquareSection,
    IrTSection,
    IrTubeSection,
    IrUSection,
    IrZSection,
)

LR = LengthResolver({})


def q(v):
    return Quantity(v, "Um")


def polygon_area(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


ALL_SECTIONS = [
    IrFlatBarSection(id="fb", height=q(0.2), width=q(0.01)),
    IrTSection(id="t", height=q(0.3), width=q(0.1), web_thickness=q(0.01),
               flange_thickness=q(0.02)),
    IrLSection(id="l", height=q(0.2), width=q(0.08), web_thickness=q(0.01),
               flange_thickness=q(0.012)),
    IrBulbFlatSection(id="hp", height=q(0.24), web_thickness=q(0.011),
                      flange_width=q(0.045)),
    IrAngleSection(id="a", leg_length=q(0.1), leg_thickness=q(0.01)),
    IrUSection(id="u", height=q(0.2), width=q(0.08), web_thickness=q(0.008),
               flange_thickness=q(0.012)),
    IrISection(id="i", height=q(0.2), width=q(0.1), web_thickness=q(0.008),
               flange_thickness=q(0.012)),
    IrZSection(id="z", height=q(0.2), width=q(0.08), web_thickness=q(0.008),
               flange_thickness=q(0.012)),
    IrTubeSection(id="tube", diameter=q(0.2)),
    IrRoundSection(id="rd", diameter=q(0.1)),
    IrSquareSection(id="sq", height=q(0.05)),
    IrRectangularTubeSection(id="rt", height=q(0.3), width=q(0.2),
                             thickness=q(0.02)),
]


@pytest.mark.parametrize("section", ALL_SECTIONS, ids=lambda s: s.id)
def test_root_point_is_bounding_box_lower_left(section):
    p = section_polygon(section, LR)
    np.testing.assert_allclose(p.min(axis=0), [0.0, 0.0], atol=1e-12)


class TestProfiles:
    def test_flat_bar(self):
        p = section_polygon(IrFlatBarSection(id="s", height=q(0.2), width=q(0.01)), LR)
        assert p is not None
        assert polygon_area(p) == pytest.approx(0.2 * 0.01)
        assert p[:, 1].min() == pytest.approx(0.0)      # starts at the plate
        assert p[:, 1].max() == pytest.approx(0.2)

    def test_t_section_area(self):
        p = section_polygon(IrTSection(id="s", height=q(0.3), width=q(0.1),
                                       web_thickness=q(0.01),
                                       flange_thickness=q(0.02)), LR)
        # web (h - tf) * tw + flange w * tf
        expected = (0.3 - 0.02) * 0.01 + 0.1 * 0.02
        assert polygon_area(p) == pytest.approx(expected)

    def test_l_section_is_asymmetric(self):
        p = section_polygon(IrLSection(id="s", height=q(0.2), width=q(0.08),
                                       web_thickness=q(0.01),
                                       flange_thickness=q(0.012)), LR)
        assert polygon_area(p) == pytest.approx((0.2 - 0.012) * 0.01 + 0.08 * 0.012)
        # flange extends to one side only
        assert p[:, 0].max() > 0.05 and p[:, 0].min() >= -0.01

    def test_l_web_at_root_flange_toward_plus_u(self):
        p = section_polygon(IrLSection(id="s", height=q(0.2), width=q(0.08),
                                       web_thickness=q(0.01),
                                       flange_thickness=q(0.012)), LR)
        below_flange = p[p[:, 1] < 0.2 - 0.012 - 1e-9]
        assert below_flange[:, 0].max() == pytest.approx(0.01)   # web: u in [0, tw]
        assert p[:, 0].max() == pytest.approx(0.08)              # flange to +u

    def test_bulb_flat_has_bump(self):
        p = section_polygon(IrBulbFlatSection(id="s", height=q(0.24),
                                              web_thickness=q(0.011),
                                              flange_width=q(0.045)), LR)
        assert p is not None
        assert p[:, 0].max() == pytest.approx(0.045)
        assert p[:, 1].max() == pytest.approx(0.24)

    def test_angle(self):
        p = section_polygon(IrAngleSection(id="s", leg_length=q(0.1),
                                           leg_thickness=q(0.01)), LR)
        assert polygon_area(p) == pytest.approx(0.1 * 0.01 + (0.1 - 0.01) * 0.01)

    def test_tube_is_polygonized_circle(self):
        p = section_polygon(IrTubeSection(id="s", diameter=q(0.2)), LR)
        assert len(p) >= 16
        radii = np.linalg.norm(p - [0.1, 0.1], axis=1)   # centred at (d/2, d/2)
        np.testing.assert_allclose(radii, 0.1, atol=1e-9)

    def test_rectangular_tube_is_solid_outline(self):
        p = section_polygon(IrRectangularTubeSection(
            id="s", height=q(0.3), width=q(0.2), thickness=q(0.02)), LR)
        assert p is not None
        assert polygon_area(p) == pytest.approx(0.3 * 0.2)
        np.testing.assert_allclose(p[:, 0].max(), 0.2)
        np.testing.assert_allclose(p[:, 1].max(), 0.3)

    def test_round(self):
        p = section_polygon(IrRoundSection(id="s", diameter=q(0.1)), LR)
        assert len(p) >= 16

    def test_u_and_i(self):
        u = section_polygon(IrUSection(id="s", height=q(0.2), width=q(0.08),
                                       web_thickness=q(0.008),
                                       flange_thickness=q(0.012)), LR)
        i = section_polygon(IrISection(id="s", height=q(0.2), width=q(0.1),
                                       web_thickness=q(0.008),
                                       flange_thickness=q(0.012)), LR)
        assert u is not None and i is not None
        assert polygon_area(i) == pytest.approx(
            2 * 0.1 * 0.012 + (0.2 - 2 * 0.012) * 0.008)

    def test_missing_dims_returns_none(self):
        assert section_polygon(IrFlatBarSection(id="s"), LR) is None

    def test_generic_returns_none(self):
        assert section_polygon(IrGenericSection(id="s"), LR) is None

    def test_fallback(self):
        p = fallback_polygon()
        assert polygon_area(p) > 0


def test_section_contour_np_returns_tube_hole():
    outer, holes = section_contour_np(
        IrTubeSection(id="s", diameter=q(0.2), thickness=q(0.01)), LR)
    assert outer.shape[1] == 2 and len(holes) == 1
    np.testing.assert_allclose(np.linalg.norm(holes[0] - [0.1, 0.1], axis=1), 0.09)


def test_section_contour_np_none_for_missing_dims():
    assert section_contour_np(IrFlatBarSection(id="s"), LR) is None
