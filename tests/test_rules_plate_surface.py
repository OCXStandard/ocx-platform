"""GeometryContext.plate_surface: own surface -> panel surface -> fitted plane."""
from __future__ import annotations

import pytest
from ocx_model_core.model.ir import (
    IrCompositeCurve3D,
    IrLine3D,
    IrPanel,
    IrPlane3D,
    IrPlate,
    IrPoint3D,
    IrUnboundedGeometry,
    IrUnit,
    IrVector3D,
    IrVessel,
    ParentKind,
    ParentRef,
)
from ocx_rules.geometry_context import GeometryContext

_UNITS = {"Umm": IrUnit(id="Umm", name="millimetre", symbol="mm",
                        dimension_url="D_L", to_si_factor=0.001, si_symbol="m")}
VESSEL = ParentRef(kind=ParentKind.VESSEL, id="v1")
PANEL = ParentRef(kind=ParentKind.PANEL, id="pan1")


def _pt(x: float, y: float, z: float = 0.0) -> IrPoint3D:
    return IrPoint3D(x=x, y=y, z=z, unit="Umm")


def _closed(*pts: IrPoint3D) -> IrCompositeCurve3D:
    return IrCompositeCurve3D(curve_length=None, segments=[
        IrLine3D(curve_length=None, start=pts[i], end=pts[(i + 1) % len(pts)])
        for i in range(len(pts))])


def _plane(pid: str, z_mm: float) -> IrPlane3D:
    return IrPlane3D(id=pid, point_on_surface=_pt(0, 0, z_mm),
                     normal=IrVector3D(x=0.0, y=0.0, z=1.0))


SQUARE_Z2 = _closed(_pt(0, 0, 2000), _pt(1000, 0, 2000),
                    _pt(1000, 1000, 2000), _pt(0, 1000, 2000))
# One corner lifted 50 mm: best-fit residuals ~12.5 mm.
WARPED = _closed(_pt(0, 0), _pt(1000, 0), _pt(1000, 1000, 50), _pt(0, 1000))


def _geo(plate: IrPlate, panel: IrPanel | None = None) -> GeometryContext:
    vessel = IrVessel(id="v1", unit_registry=dict(_UNITS))
    if panel is not None:
        vessel.panels[panel.id] = panel
    vessel.plates[plate.id] = plate
    return GeometryContext(vessel)


def _panel(surface: IrPlane3D | None) -> IrPanel:
    return IrPanel(id="pan1", plate_ids=["pl1"],
                   unbounded_geometry=(IrUnboundedGeometry(surface=surface)
                                       if surface is not None else None))


class TestPlateSurface:
    def test_own_surface_wins_over_panel_surface(self):
        own = _plane("own", 0.0)
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=SQUARE_Z2,
                        unbounded_geometry=IrUnboundedGeometry(surface=own))
        assert _geo(plate, _panel(_plane("pan", 5.0))).plate_surface(plate) is own

    def test_panel_surface_when_plate_has_none(self):
        pan = _plane("pan", 5.0)
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=WARPED)
        assert _geo(plate, _panel(pan)).plate_surface(plate) is pan

    def test_vessel_plate_uses_own_surface(self):
        own = _plane("own", 2000.0)
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED,
                        unbounded_geometry=IrUnboundedGeometry(surface=own))
        assert _geo(plate).plate_surface(plate) is own

    def test_planar_contour_gets_fitted_plane_in_metres(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=SQUARE_Z2)
        surface = _geo(plate).plate_surface(plate)
        assert isinstance(surface, IrPlane3D)
        assert surface.point_on_surface.unit == "Um"
        assert surface.point_on_surface.z == pytest.approx(2.0)
        assert abs(surface.normal.z) == pytest.approx(1.0)

    def test_fitted_plane_used_when_panel_has_no_surface(self):
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=SQUARE_Z2)
        assert isinstance(_geo(plate, _panel(None)).plate_surface(plate), IrPlane3D)

    def test_non_planar_contour_gives_none(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED)
        assert _geo(plate).plate_surface(plate) is None

    def test_planarity_tolerance_is_respected(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED)
        surface = _geo(plate).plate_surface(plate, planarity_tol_m=0.02)
        assert isinstance(surface, IrPlane3D)

    def test_collinear_contour_gives_none(self):
        line = IrCompositeCurve3D(curve_length=None, segments=[
            IrLine3D(curve_length=None, start=_pt(0, 0), end=_pt(500, 0)),
            IrLine3D(curve_length=None, start=_pt(500, 0), end=_pt(1000, 0))])
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=line)
        assert _geo(plate).plate_surface(plate) is None

    def test_no_contour_gives_none(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL)
        assert _geo(plate).plate_surface(plate) is None
