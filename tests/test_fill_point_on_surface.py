"""Built-in point-on-surface filler: a real PointOnSurface for clamped NURBS surfaces."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from ocx_model_core.upgrade.engine import binding_module
from ocx_model_core.upgrade.fillers.api import FillContext
from ocx_model_core.upgrade.fillers.point_on_surface import PointOnSurfaceFiller
from ocx_model_core.upgrade.fillers.units import UnitHelper

M = binding_module("3.2.0")
CLAMPED = [0.0, 0.0, 1.0, 1.0]


def _props(cls, n):
    return cls(degree=1, num_ctrl_pts=n, num_knots=n + 2, form=M.CurveFormEnum.OPEN,
               is_rational=False)


def _nurbs(uknots=CLAMPED, vknots=CLAMPED, unit="Umm"):
    rows = [M.ControlPtList(control_point=[
        M.ControlPoint(coordinates=[1000.0 * i, 500.0 * j, 7.0], unit=unit, weight=1.0)
        for j in range(2)]) for i in range(2)]
    return {"u_nurbsproperties": _props(M.UNurbsproperties, 2),
            "uknot_vector": M.UknotVector(value=list(uknots)),
            "v_nurbsproperties": _props(M.VNurbsproperties, 2),
            "vknot_vector": M.VknotVector(value=list(vknots)),
            "control_pt_list": rows}


def _ctx(values=None, missing=("point_on_surface",)):
    units = UnitHelper.from_units_ml(SimpleNamespace(unit_set=SimpleNamespace(unit=[])))
    return FillContext(source=None, values=_nurbs() if values is None else values,
                       missing=missing, target_cls=M.Nurbssurface,
                       path="OcxXml/Vessel/Panel/UnboundedGeometry/NURBSSurface",
                       owner_id="srf1", source_version="3.1.0", target_version="3.2.0",
                       units=units)


def test_targets_nurbs_surfaces():
    assert PointOnSurfaceFiller.name == "point-on-surface"
    assert PointOnSurfaceFiller.targets == ("NurbssurfaceT",)


def test_clamped_surface_gets_its_corner_control_point():
    res = PointOnSurfaceFiller().fill(_ctx())
    pos = res.values["point_on_surface"]
    # compare by name: other suites' parses reload the binding module
    assert type(pos).__name__ == "PointOnSurface"
    assert pos.coordinates == [0.0, 0.0, 7.0]
    assert pos.unit == "Umm"
    assert "corner" in res.notes["point_on_surface"]
    assert res.warnings == []


@pytest.mark.parametrize("uknots, vknots", [
    ([0.0, 0.5, 1.0, 1.0], CLAMPED),   # u start not clamped
    (CLAMPED, [0.0, 0.0, 1.0, 1.5]),   # v end not clamped
])
def test_unclamped_surface_is_not_filled(uknots, vknots):
    res = PointOnSurfaceFiller().fill(_ctx(_nurbs(uknots, vknots)))
    assert res.values == {}
    assert any("clamped" in w for w in res.warnings)


def test_present_point_is_left_alone():
    assert PointOnSurfaceFiller().fill(_ctx(missing=())).values == {}


def test_missing_control_points_is_not_filled():
    values = {**_nurbs(), "control_pt_list": []}
    res = PointOnSurfaceFiller().fill(_ctx(values))
    assert res.values == {}
    assert res.warnings


START = [4000.0, 3000.0, 2000.0]


def _curve(cls, **kw):
    return cls(id="c", curve_length=M.CurveLength(numericvalue=1.0, unit="Um"), **kw)


def _pt(cls, xyz=START):
    return cls(coordinates=list(xyz), unit="Umm")


def _nurbs3d(knots):
    pts = [M.ControlPoint(coordinates=list(START), unit="Umm", weight=1.0),
           M.ControlPoint(coordinates=[9.0, 9.0, 9.0], unit="Umm", weight=1.0)]
    return _curve(M.Nurbs3D, nurbsproperties=_props(M.Nurbsproperties, 2),
                     knot_vector=M.KnotVector(value=knots),
                     control_pt_list=M.ControlPtList(control_point=pts))


def _line():
    return _curve(M.Line3D, start_point=_pt(M.StartPoint), end_point=_pt(M.EndPoint, [9, 9, 9]))


BOUNDARY_KINDS = {
    "line": {"line3_d": [_line()]},
    "polyline": {"poly_line3_d": [_curve(M.PolyLine3D, point3_d=[_pt(M.Point3D), _pt(M.Point3D, [9, 9, 9])])]},
    "arc": {"circum_arc3_d": [_curve(M.CircumArc3D, start_point=_pt(M.StartPoint),
                                            intermediate_point=_pt(M.IntermediatePoint, [5, 5, 5]),
                                            end_point=_pt(M.EndPoint, [9, 9, 9]))]},
    "nurbs": {"nurbs3_d": [_nurbs3d(CLAMPED)]},
    "composite": {"composite_curve3_d": [_curve(M.CompositeCurve3D, nurbs3_d=[_nurbs3d(CLAMPED)])]},
}


def _with_boundary(curves, is_uvspace=False, **surface):
    fbc = M.FaceBoundaryCurve(is_uvspace=is_uvspace, **curves)
    return {**_nurbs(**surface), "face_boundary_curve": [fbc]}


@pytest.mark.parametrize("kind", sorted(BOUNDARY_KINDS))
def test_trim_boundary_start_point_is_preferred(kind):
    res = PointOnSurfaceFiller().fill(_ctx(_with_boundary(BOUNDARY_KINDS[kind])))
    pos = res.values["point_on_surface"]
    assert (pos.coordinates, pos.unit) == (START, "Umm")
    assert "trim boundary" in res.notes["point_on_surface"]


def test_boundary_point_fills_an_unclamped_surface():
    values = _with_boundary(BOUNDARY_KINDS["line"], uknots=[0.0, 0.5, 1.0, 1.0])
    res = PointOnSurfaceFiller().fill(_ctx(values))
    assert res.values["point_on_surface"].coordinates == START
    assert res.warnings == []


@pytest.mark.parametrize("values", [
    _with_boundary(BOUNDARY_KINDS["line"], is_uvspace=True),       # uv, not model space
    _with_boundary({"nurbs3_d": [_nurbs3d([0.0, 0.5, 1.0, 1.0])]}),  # unclamped curve
], ids=["uv-space", "unclamped-curve"])
def test_unusable_boundary_falls_back_to_corner(values):
    res = PointOnSurfaceFiller().fill(_ctx(values))
    assert res.values["point_on_surface"].coordinates == [0.0, 0.0, 7.0]
    assert "corner" in res.notes["point_on_surface"]
