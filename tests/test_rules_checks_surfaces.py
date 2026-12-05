"""Tests for OCX-GEO-006 (checks/surfaces.py)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from ocx_model_core.model.ir import (
    IrCompositeCurve3D,
    IrCylinder3D,
    IrExtrudedSurface,
    IrLine3D,
    IrPanel,
    IrPlane3D,
    IrPlate,
    IrPoint3D,
    IrPolyLine3D,
    IrSurface,
    IrSurfaceCollection,
    IrUnboundedGeometry,
    IrUnit,
    IrVector3D,
    IrVessel,
    ParentKind,
    ParentRef,
    Quantity,
)
from ocx_rules.geometry_context import GeometryContext
from ocx_rules.model import CheckOutcome, Unchecked
from ocx_rules.packs.best_practice.checks import surface_point_on_trimmed_surface

_UNITS = {
    "Umm": IrUnit(id="Umm", name="millimetre", symbol="mm",
                  dimension_url="D_L", to_si_factor=0.001, si_symbol="m"),
}
_Z = IrVector3D(x=0.0, y=0.0, z=1.0)
_X = IrVector3D(x=1.0, y=0.0, z=0.0)


def _pt(x: float, y: float, z: float = 0.0) -> IrPoint3D:
    return IrPoint3D(x=x, y=y, z=z, unit="Umm")


def _line(p0: IrPoint3D, p1: IrPoint3D) -> IrLine3D:
    return IrLine3D(curve_length=None, start=p0, end=p1)


def _square(x0: float = 0.0, y0: float = 0.0,
            size: float = 1000.0) -> IrCompositeCurve3D:
    """Closed square contour in the z=0 plane (mm)."""
    a, b = _pt(x0, y0), _pt(x0 + size, y0)
    c, d = _pt(x0 + size, y0 + size), _pt(x0, y0 + size)
    return IrCompositeCurve3D(curve_length=None, segments=[
        _line(a, b), _line(b, c), _line(c, d), _line(d, a)])


def _plane(point: IrPoint3D | None, sid: str | None = "surf1") -> IrPlane3D:
    return IrPlane3D(id=sid, point_on_surface=point, normal=_Z, udirection=_X)


def _cylinder(point: IrPoint3D | None, radius_mm: float | None = 1000.0,
              sid: str = "cyl1") -> IrCylinder3D:
    radius = None if radius_mm is None else Quantity(value=radius_mm, unit="Umm")
    return IrCylinder3D(id=sid, origin=_pt(0, 0, 0), axis=_Z,
                        radius=radius, point_on_surface=point)


def _panel(pid: str, surface, contours=(), guid: str | None = None) -> IrPanel:
    return IrPanel(id=pid, guidref=guid,
                   unbounded_geometry=IrUnboundedGeometry(surface=surface),
                   outer_contours=list(contours))


def _ctx(panels=(), plates=(), surfaces=None, collections=None):
    v = IrVessel(id="v1", unit_registry=dict(_UNITS))
    for p in panels:
        v.panels[p.id] = p
    for p in plates:
        v.plates[p.id] = p
    v.surfaces.update(surfaces or {})
    v.surface_collections.update(collections or {})
    return SimpleNamespace(vessel=v, geometry=GeometryContext(v))


_PARAMS = {"on_surface_tolerance_mm": 1.0}


class TestOnSurface:
    def test_point_on_plane_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(500, 500)))])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_point_off_cylinder_is_finding(self):
        # radius 1000 mm, point at 1005 mm from the axis → 5 mm off
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1005, 0, 500)))])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out.unchecked == ()
        assert len(out.findings) == 1
        f = out.findings[0]
        assert f.element_id == "cyl1"
        assert f.guid is None
        assert f.message == ("PointOnSurface lies 5.0 mm off the surface "
                             "(tolerance 1 mm)")

    def test_off_surface_within_tolerance_param_passes(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1005, 0, 500)))])
        out = surface_point_on_trimmed_surface(
            ctx, {"on_surface_tolerance_mm": 10.0})
        assert out == CheckOutcome()

    def test_missing_point_is_skipped_silently(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(None))])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_unbuildable_surface_is_unchecked(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1000, 0, 0),
                                                  radius_mm=None))])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out == CheckOutcome(
            unchecked=(Unchecked("no buildable surface", "cyl1", None),))

    def test_surface_without_id_reports_owner(self):
        surf = IrCylinder3D(id=None, origin=_pt(0, 0, 0), axis=_Z,
                            radius=Quantity(value=1000.0, unit="Umm"),
                            point_on_surface=_pt(1005, 0, 0))
        ctx = _ctx(panels=[_panel("p1", surf, guid="{G1}")])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [(f.element_id, f.guid) for f in out.findings] == [("p1", "{G1}")]


def _cyl_strip(deg0: float, deg1: float, step: float = 5.0) -> IrPolyLine3D:
    """Closed trim on the r=1000 mm z-axis cylinder between two world angles
    (degrees from +x), z = 0..1000 mm."""
    n = int(round((deg1 - deg0) / step))
    angles = [math.radians(deg0 + i * step) for i in range(n + 1)]
    bottom = [_pt(1000 * math.cos(a), 1000 * math.sin(a), 0) for a in angles]
    top = [_pt(1000 * math.cos(a), 1000 * math.sin(a), 1000)
           for a in reversed(angles)]
    return IrPolyLine3D(curve_length=None, vertices=bottom + top + [bottom[0]],
                        is_closed=True)


def _extruded(point: IrPoint3D, fbc=None) -> IrExtrudedSurface:
    """z=0 extrusion of the x-axis line 0..2000 mm along +y (u=x, v=y)."""
    return IrExtrudedSurface(
        id="ext1", base_curve=_line(_pt(0, 0), _pt(2000, 0)),
        sweep=IrVector3D(x=0.0, y=1.0, z=0.0),
        face_boundary_curve=fbc, point_on_surface=point)


def _outside(out: CheckOutcome) -> list[str]:
    return [f.message for f in out.findings]


class TestTrim:
    def test_point_inside_outer_contour_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(500, 500)), [_square()])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_point_outside_outer_contour_is_finding(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1500, 500)), [_square()])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out.unchecked == ()
        assert [(f.element_id, f.message) for f in out.findings] == [
            ("surf1", "PointOnSurface lies outside the trimmed surface "
                      "(500.0 mm from its boundary)")]

    def test_point_within_tolerance_of_boundary_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1000.5, 500)),
                                  [_square()])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_inside_any_of_several_panel_contours_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(2500, 500)),
                                  [_square(), _square(2000, 0)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_plate_outer_contour_used_and_owner_reported(self):
        plate = IrPlate(
            id="pl1", guidref="{PL1}",
            parent_ref=ParentRef(kind=ParentKind.VESSEL, id="v1"),
            outer_contour=_square(),
            unbounded_geometry=IrUnboundedGeometry(
                surface=_plane(_pt(1500, 500), sid=None)))
        ctx = _ctx(plates=[plate])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [(f.element_id, f.guid) for f in out.findings] == [
            ("pl1", "{PL1}")]

    def test_cylinder_trim_straddling_seam_passes(self):
        # The parametric seam of this cylinder is at world -y (270°); a
        # point at 272° has u ≈ -π while the trim's u values lie near +π.
        a = math.radians(272)
        point = _pt(1000 * math.cos(a), 1000 * math.sin(a), 500)
        ctx = _ctx(panels=[_panel("p1", _cylinder(point),
                                  [_cyl_strip(240, 300)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    @pytest.mark.parametrize("deg0, deg1", [(-290, 10), (-190, 150)])
    def test_cylinder_wide_trim_starting_past_antipode_passes(self, deg0, deg1):
        # Trims wider than 180° that contain the point's antipode must not
        # unwrap one period away from the point.
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1000, 0, 500)),
                                  [_cyl_strip(deg0, deg1)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_cylinder_point_opposite_trim_is_finding(self):
        point = _pt(0, 1000, 500)  # world +y, opposite the 240..300° strip
        ctx = _ctx(panels=[_panel("p1", _cylinder(point),
                                  [_cyl_strip(240, 300)])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert len(out.findings) == 1
        assert "outside the trimmed surface" in out.findings[0].message

    def test_face_boundary_curve_takes_precedence_inside(self):
        # FaceBoundaryCurve contains the point; the panel contour does not.
        surf = _extruded(_pt(500, 500), fbc=_square())
        ctx = _ctx(panels=[_panel("p1", surf, [_square(0, 2000)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_face_boundary_curve_takes_precedence_outside(self):
        # FaceBoundaryCurve excludes the point; the panel contour contains it.
        surf = _extruded(_pt(500, 500), fbc=_square(0, 2000))
        ctx = _ctx(panels=[_panel("p1", surf, [_square()])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [f.element_id for f in out.findings] == ["ext1"]

    def test_surface_ref_has_no_outer_contour_fallback(self):
        geom = _plane(_pt(1500, 500))
        panel = IrPanel(id="p1", outer_contours=[_square()],
                        unbounded_geometry=IrUnboundedGeometry(surface_ref="s1"))
        ctx = _ctx(panels=[panel],
                   surfaces={"s1": IrSurface(id="s1", geometry=geom)})
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_surface_collection_members_are_checked(self):
        bad = _cylinder(_pt(1005, 0, 0), sid="m1")
        coll = IrSurfaceCollection(
            id="c1", surfaces=[IrSurface(id="m1w", guidref="{M1}",
                                         geometry=bad)])
        panel = IrPanel(id="p1",
                        unbounded_geometry=IrUnboundedGeometry(surface_ref="c1"))
        ctx = _ctx(panels=[panel], collections={"c1": coll})
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [f.element_id for f in out.findings] == ["m1"]

    def test_inline_surface_shared_by_two_panels_has_no_fallback(self):
        shared = _plane(_pt(1500, 500))
        ctx = _ctx(panels=[_panel("p1", shared, [_square()]),
                           _panel("p2", shared, [_square(1000, 0)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_degenerate_boundary_is_unchecked(self):
        two_points = IrPolyLine3D(curve_length=None,
                                  vertices=[_pt(0, 0), _pt(1000, 0)])
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1500, 500)),
                                  [two_points])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out == CheckOutcome(
            unchecked=(Unchecked("unusable trim boundary", "surf1", None),))
