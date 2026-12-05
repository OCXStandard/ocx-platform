"""Tests for OCX-GEO-006 (checks/surfaces.py)."""
from __future__ import annotations

from types import SimpleNamespace

from ocx_model_core.model.ir import (
    IrCompositeCurve3D,
    IrCylinder3D,
    IrLine3D,
    IrPanel,
    IrPlane3D,
    IrPoint3D,
    IrUnboundedGeometry,
    IrUnit,
    IrVector3D,
    IrVessel,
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
