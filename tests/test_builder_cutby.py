"""Builder coverage for CutBy openings and parametric hole dimensions."""
from types import SimpleNamespace as NS

from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.model.ir import IrCompositeCurve3D, IrVessel


def _b() -> OcxV3Builder:
    return OcxV3Builder()


def _qty(value, unit="Um"):
    return NS(numericvalue=value, unit=unit)


def _hole2d(hid, **variants):
    base = dict(id=hid, name=None, guidref=f"guid-{hid}", contour=None,
                ellipse=None, rectangular_mickey_mouse_ears=None,
                rectangular_hole=None, super_elliptical=None,
                symmetrical_hole=None, parametric_circle=None)
    base.update(variants)
    return NS(**base)


class Line3D(NS):
    pass


class CircumArc3D(NS):
    pass


def _pt3(x, y, z, unit="Um"):
    return NS(coordinates=[x, y, z], unit=unit)


class TestContourHoles:
    def test_multi_segment_hole_contour_builds_composite(self):
        """A hole Contour of several lines + arcs must keep every segment."""
        contour = NS(
            line3_d=[
                Line3D(id="l1", curve_length=_qty(1.0),
                       start_point=_pt3(0.0, 0.0, 0.0),
                       end_point=_pt3(1.0, 0.0, 0.0)),
                Line3D(id="l2", curve_length=_qty(1.0),
                       start_point=_pt3(1.0, 0.0, 1.0),
                       end_point=_pt3(0.0, 0.0, 1.0)),
            ],
            circum_arc3_d=[
                CircumArc3D(id="a1", curve_length=_qty(1.6),
                            start_point=_pt3(1.0, 0.0, 0.0),
                            intermediate_point=_pt3(1.5, 0.0, 0.5),
                            end_point=_pt3(1.0, 0.0, 1.0)),
                CircumArc3D(id="a2", curve_length=_qty(1.6),
                            start_point=_pt3(0.0, 0.0, 1.0),
                            intermediate_point=_pt3(-0.5, 0.0, 0.5),
                            end_point=_pt3(0.0, 0.0, 0.0)),
            ])
        cat = NS(id="HC", name=None, hole2_d=[_hole2d("H9", contour=contour)])
        ir = IrVessel(id="v1")
        _b()._build_hole_catalogue(cat, ir)
        c = ir.hole_shape_catalogue.holes["H9"].contour
        assert isinstance(c, IrCompositeCurve3D)
        assert len(c.segments) == 4


class TestParametricDimensions:
    def test_rectangular_hole_dims(self):
        cat = NS(id="HC", name=None, hole2_d=[_hole2d(
            "H1", rectangular_hole=NS(height=_qty(0.8), width=_qty(0.6),
                                      fillet_radius=_qty(0.15)))])
        ir = IrVessel(id="v1")
        _b()._build_hole_catalogue(cat, ir)
        p = ir.hole_shape_catalogue.holes["H1"].parametric
        assert p.variant == "rectangular_hole"
        assert p.height.value == 0.8 and p.width.value == 0.6
        assert p.fillet_radius.value == 0.15
        assert p.diameter is None

    def test_circle_and_superellipse_dims(self):
        cat = NS(id="HC", name=None, hole2_d=[
            _hole2d("H2", parametric_circle=NS(diameter=_qty(0.5))),
            _hole2d("H3", super_elliptical=NS(major_diameter=_qty(1.2),
                                              minor_diameter=_qty(0.6),
                                              exponent=2.5))])
        ir = IrVessel(id="v1")
        _b()._build_hole_catalogue(cat, ir)
        assert ir.hole_shape_catalogue.holes["H2"].parametric.diameter.value == 0.5
        p3 = ir.hole_shape_catalogue.holes["H3"].parametric
        assert p3.variant == "super_elliptical" and p3.exponent.value == 2.5
        assert p3.exponent.unit == ""

    def test_superellipse_quantity_shaped_exponent(self):
        # Older/stub bindings may wrap the exponent as a quantity.
        cat = NS(id="HC", name=None, hole2_d=[
            _hole2d("H4", super_elliptical=NS(major_diameter=_qty(1.2),
                                              minor_diameter=_qty(0.6),
                                              exponent=_qty(2.5, "UDimless")))])
        ir = IrVessel(id="v1")
        _b()._build_hole_catalogue(cat, ir)
        p4 = ir.hole_shape_catalogue.holes["H4"].parametric
        assert p4.exponent.value == 2.5 and p4.exponent.unit == "UDimless"


def _transformation():
    return NS(origin=NS(coordinates=[8.5, 10.0, 9.9], unit="Um"),
              primary_axis=NS(direction=[0.0, 0.0, -1.0]),
              secondary_axis=NS(direction=[1.0, 0.0, 0.0]))


def _hole2d_contour(cid, ref):
    return NS(id=cid, name=None, guidref=f"guid-{cid}",
              hole_ref=NS(local_ref=ref, guidref=f"guid-{ref}", ref_type="ocx:Hole2D",
                          offset=None, offset_direction=None),
              transformation=_transformation())


class TestCutByParsing:
    def test_panel_cut_by_holes(self):
        raw = NS(id="pan1", name="P", guidref=None, function_type=None,
                 tightness=None, point_on_surface=None,
                 composed_of=None, stiffened_by=None, limited_by=None,
                 unbounded_geometry=None,
                 cut_by=NS(hole2_dcontour=[_hole2d_contour("hc1", "H1"),
                                           _hole2d_contour("hc2", "H2")],
                           inner_contour=[]))
        ir = IrVessel(id="v1")
        panel = _b()._build_panel(raw, ir, "v1")
        assert len(panel.cut_by_holes) == 2
        hc = panel.cut_by_holes[0]
        assert hc.id == "hc1"
        assert hc.hole_ref.local_ref == "H1"
        assert hc.transformation.origin.x == 8.5
        assert hc.transformation.primary_axis.z == -1.0
        assert hc.transformation.secondary_axis.x == 1.0

    def test_cut_by_slot_contours_are_read(self):
        """SlotContour entries have the same shape as Hole2DContour and
        must land in cut_by_holes alongside them."""
        raw = NS(id="pan1", name="P", guidref=None, function_type=None,
                 tightness=None, point_on_surface=None,
                 composed_of=None, stiffened_by=None, limited_by=None,
                 unbounded_geometry=None,
                 cut_by=NS(hole2_dcontour=[_hole2d_contour("hc1", "H1")],
                           slot_contour=[_hole2d_contour("sc1", "H2"),
                                         _hole2d_contour("sc2", "H3")],
                           inner_contour=[]))
        ir = IrVessel(id="v1")
        panel = _b()._build_panel(raw, ir, "v1")
        assert len(panel.cut_by_holes) == 3
        assert {h.id for h in panel.cut_by_holes} == {"hc1", "sc1", "sc2"}
        assert panel.cut_by_holes[1].hole_ref.local_ref == "H2"
        assert panel.cut_by_holes[1].transformation is not None

    def test_panel_without_cut_by_is_empty(self):
        raw = NS(id="pan2", name=None, guidref=None, function_type=None,
                 tightness=None, point_on_surface=None, composed_of=None,
                 stiffened_by=None, limited_by=None, unbounded_geometry=None)
        ir = IrVessel(id="v1")
        panel = _b()._build_panel(raw, ir, "v1")
        assert panel.cut_by_holes == [] and panel.cut_by_contours == []

    def test_plate_cut_by_holes_from_plate_cut_by(self):
        from ocx_model_core.model.ir.base import ParentKind, ParentRef
        raw = NS(id="pl1", name=None, guidref=None, plate_material=None,
                 net_area=None, function_type=None, outer_contour=None,
                 point_on_surface=None,
                 plate_cut_by=NS(hole2_dcontour=[_hole2d_contour("hc3", "H3")],
                                 inner_contour=[], slot_contour=[]))
        plate = _b()._build_plate(raw, ParentRef(ParentKind.PANEL, "pan1"))
        assert len(plate.cut_by_holes) == 1
        assert plate.cut_by_holes[0].hole_ref.local_ref == "H3"

    def test_missing_transformation_is_none(self):
        hc = _hole2d_contour("hc4", "H4")
        hc.transformation = None
        raw_cut_by = NS(hole2_dcontour=[hc], inner_contour=[])
        out = _b()._build_hole2d_contours(raw_cut_by)
        assert out[0].transformation is None


class HalfRoundBar(NS):
    pass


class TestLegacyDimensionNames:
    """OCX < 3.2.0 names: HalfRoundBar Width (3.0.x), SuperElliptical Width/Height."""

    def test_half_round_bar_width_is_the_diameter(self):
        section = _b()._build_section(
            HalfRoundBar(id="s1", width=_qty(50.0, "Umm"), height=_qty(25.0, "Umm")))
        assert (section.diameter.value, section.diameter.unit) == (50.0, "Umm")

    def test_half_round_bar_diameter_wins(self):
        section = _b()._build_section(
            HalfRoundBar(id="s1", diameter=_qty(60.0, "Umm"), width=_qty(50.0, "Umm")))
        assert section.diameter.value == 60.0

    def test_super_elliptical_width_height_are_the_diameters(self):
        hole = _b()._parametric_hole(_hole2d("h1", super_elliptical=NS(
            width=_qty(0.8), height=_qty(0.4), exponent=2.5)))
        assert (hole.major_diameter.value, hole.minor_diameter.value) == (0.8, 0.4)
        assert hole.width is None and hole.height is None

    def test_rectangular_hole_keeps_width_and_height(self):
        hole = _b()._parametric_hole(_hole2d("h1", rectangular_hole=NS(
            width=_qty(0.8), height=_qty(0.4))))
        assert (hole.width.value, hole.height.value) == (0.8, 0.4)
        assert hole.major_diameter is None
