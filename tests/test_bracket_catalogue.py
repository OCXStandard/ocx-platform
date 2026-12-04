"""Bracket-catalogue pass: group identical parametric brackets (IR → IR)."""
from __future__ import annotations

import pytest
from ocx_model_core.catalogue import SkippedBracket, build_bracket_catalogue
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrCompositeCurve3D,
    IrLimitedByRef,
    IrLine3D,
    IrNurbs3D,
    IrPlane3D,
    IrPoint3D,
    IrUnit,
    IrVector3D,
    IrVessel,
    ParentKind,
    ParentRef,
    Quantity,
)

UNITS = {
    "Um": IrUnit("Um", "meter", "m", "D_L", 1.0, "m"),
    "Umm": IrUnit("Umm", "millimeter", "mm", "D_L", 0.001, "m"),
}


def _triangle(origin, u, v, arm_u, arm_v, unit, lift=0.0):
    """C1→C2→C3→C1 in global coordinates; *lift* moves C3 along U×V."""
    w = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])

    def pt(a, b, c=0.0):
        return IrPoint3D(*(origin[i] + a * u[i] + b * v[i] + c * w[i] for i in range(3)), unit)

    pts = [pt(0, 0), pt(arm_u, 0), pt(0, arm_v, lift)]
    return IrCompositeCurve3D(curve_length=None, segments=[
        IrLine3D(curve_length=None, start=pts[k], end=pts[(k + 1) % 3]) for k in range(3)])


def bracket(bid, origin=(0.0, 0.0, 0.0), u=(1.0, 0.0, 0.0), v=(0.0, 1.0, 0.0),
            arm_u=300.0, arm_v=300.0, unit="Umm", lift=0.0, **kw):
    fields = dict(
        id=bid, parent_ref=ParentRef(ParentKind.PANEL, "p1"),
        arm_length_u=Quantity(arm_u, unit), arm_length_v=Quantity(arm_v, unit),
        origin=IrPoint3D(*origin, unit), udirection=IrVector3D(*u), vdirection=IrVector3D(*v),
        outer_contour=_triangle(origin, u, v, arm_u, arm_v, unit, lift),
        plane=IrPlane3D(id=f"{bid}_pl", point_on_surface=IrPoint3D(*origin, unit)))
    fields.update(kw)
    return IrBracket(**fields)


def vessel(*brackets: IrBracket) -> IrVessel:
    ir = IrVessel(id="v1")
    ir.unit_registry.update(UNITS)
    ir.brackets.update({b.id: b for b in brackets})
    return ir


def _two_designs() -> IrVessel:
    return vessel(
        bracket("A1"),
        bracket("A2", origin=(5000.0, 0.0, 0.0), u=(0.0, 1.0, 0.0), v=(0.0, 0.0, 1.0)),
        bracket("B1", origin=(0.0, 5000.0, 0.0), arm_u=400.0, arm_v=250.0))


def test_identical_brackets_form_one_entry_per_design():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    assert [(e.id, e.name, e.instances) for e in report.entries] == [
        ("cbkt_1", "CB_300x300_1", ("A1", "A2")), ("cbkt_2", "CB_400x250_2", ("B1",))]
    assert report.instance_count == 3
    assert report.skipped == []
    assert list(ir.bracket_catalogue.brackets) == ["cbkt_1", "cbkt_2"]


def test_instances_reference_their_entry_and_keep_their_placement():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    a2 = ir.brackets["A2"]
    entry = report.entries[0]
    assert a2.catalogue_bracket_ref.local_ref == "cbkt_1"
    assert a2.catalogue_bracket_ref.guidref == entry.guidref
    assert a2.parameters_from_catalogue is True
    assert a2.transformation.origin == IrPoint3D(5000.0, 0.0, 0.0, "Umm")
    assert a2.transformation.primary_axis == IrVector3D(0.0, 1.0, 0.0)
    assert a2.transformation.secondary_axis == IrVector3D(0.0, 0.0, 1.0)
    assert a2.plane is None
    assert sorted(report.dropped_planes) == ["A1", "A2", "B1"]


def test_instances_get_three_placeholder_supports_along_the_nominal_sides():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    supports = ir.brackets["A2"].supports
    assert [s.position for s in supports] == [1, 2, 3]
    assert {s.ref.ref_type for s in supports} == {"FreeEdgeCurve3D"}
    s1, s2, s3 = (s.ref.curve for s in supports)
    assert (s1.start, s1.end) == (IrPoint3D(5000.0, 0.0, 0.0, "Umm"),
                                  IrPoint3D(5000.0, 300.0, 0.0, "Umm"))
    assert (s2.start, s2.end) == (s1.end, IrPoint3D(5000.0, 0.0, 300.0, "Umm"))
    assert (s3.start, s3.end) == (s2.end, s1.start)
    assert s1.curve_length == Quantity(300.0, "Umm")
    assert s2.curve_length.value == pytest.approx(300.0 * 2 ** 0.5)
    assert sorted(report.synthesized_supports) == ["A1", "A2", "B1"]


def test_entry_parameters_and_contour_are_in_the_local_frame():
    ir = _two_designs()
    build_bracket_catalogue(ir)
    entry = ir.bracket_catalogue.brackets["cbkt_1"]
    assert entry.origin == IrPoint3D(0.0, 0.0, 0.0, "Umm")
    assert (entry.udirection, entry.vdirection) == (IrVector3D(1.0, 0.0, 0.0),
                                                    IrVector3D(0.0, 1.0, 0.0))
    assert entry.arm_length_u == Quantity(300.0, "Umm")
    first = entry.outer_contour.segments[0]
    assert (first.start, first.end) == (IrPoint3D(0.0, 0.0, 0.0, "Umm"),
                                        IrPoint3D(300.0, 0.0, 0.0, "Umm"))


def test_values_are_compared_in_si_units():
    ir = vessel(bracket("A1"),
                bracket("A2", origin=(5.0, 0.0, 0.0), arm_u=0.3, arm_v=0.3, unit="Um"))
    report = build_bracket_catalogue(ir)
    assert [e.instances for e in report.entries] == [("A1", "A2")]


@pytest.mark.parametrize(("tol", "entries"), [(1e-6, 1), (1e-7, 2)])
def test_tolerance(tol, entries):
    ir = vessel(bracket("A1"), bracket("A2", arm_u=300.0005))  # 0.5 µm apart
    assert len(build_bracket_catalogue(ir, tol=tol).entries) == entries


@pytest.mark.parametrize(("kw", "reason"), [
    ({"v": (0.6, 0.8, 0.0)}, "non_orthogonal"),
    ({"lift": 10.0}, "contour_not_planar"),
    ({"has_edge_reinforcement": True}, "edge_reinforcement"),
    ({"flange_width": Quantity(50.0, "Umm")}, "edge_reinforcement"),
    ({"outer_contour": IrLine3D(curve_length=None, start=IrPoint3D(0, 0, 0, "Umm"),
                                end=IrPoint3D(1, 0, 0, "Umm"))}, "unsupported_contour"),
    ({"outer_contour": None}, "unsupported_contour"),
    ({"limited_by": [IrLimitedByRef(ref_type="PanelRef", local_ref="p1")]}, "limited_by"),
])
def test_non_conforming_brackets_stay_parametric(kw, reason):
    ir = vessel(bracket("A1"), bracket("X1", **kw))
    report = build_bracket_catalogue(ir)
    assert report.skipped == [SkippedBracket("X1", reason)]
    assert ir.brackets["X1"].catalogue_bracket_ref is None
    assert ir.brackets["X1"].plane is not None


def test_min_count_and_contour_mismatch():
    ir = vessel(bracket("A1"), bracket("A2", origin=(1000.0, 0.0, 0.0)),
                bracket("A3", outer_contour=_triangle((0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
                                                      (0.0, 1.0, 0.0), 300.0, 280.0, "Umm")),
                bracket("B1", arm_u=400.0))
    report = build_bracket_catalogue(ir, min_count=2)
    assert [e.instances for e in report.entries] == [("A1", "A2")]
    assert report.skipped == [SkippedBracket("A3", "contour_mismatch"),
                              SkippedBracket("B1", "below_min_count")]
    assert ir.brackets["B1"].catalogue_bracket_ref is None


def test_nurbs_contours_group_by_degree_knots_and_control_points():
    def nurbs(knots):
        pts = [IrPoint3D(x, y, 0.0, "Umm") for x, y in ((0, 0), (300, 0), (0, 300), (0, 0))]
        return IrNurbs3D(curve_length=Quantity(1024.26, "Umm"), degree=1, knot_vector=knots,
                         control_points=pts, weights=[1.0] * 4, form="Closed")
    uniform = [0.0, 0.0, 1.0, 2.0, 3.0, 3.0]
    ir = vessel(bracket("N1", outer_contour=nurbs(uniform)),
                bracket("N2", outer_contour=nurbs(uniform)),
                bracket("N3", outer_contour=nurbs([0.0, 0.0, 1.0, 2.5, 3.0, 3.0])))
    report = build_bracket_catalogue(ir)
    assert [e.instances for e in report.entries] == [("N1", "N2"), ("N3",)]
    contour = ir.bracket_catalogue.brackets["cbkt_1"].outer_contour
    assert isinstance(contour, IrNurbs3D) and contour.knot_vector == uniform


def test_guids_are_deterministic_and_order_independent():
    first = build_bracket_catalogue(vessel(bracket("A1"), bracket("A2")))
    second = build_bracket_catalogue(vessel(bracket("A2"), bracket("A1")))
    assert first.entries[0].guidref == second.entries[0].guidref
    assert first.entries[0].instances == ("A1", "A2")
    assert second.entries[0].instances == ("A2", "A1")


def test_brackets_without_parameters_are_ignored():
    ir = vessel(bracket("A1"), bracket("P1", origin=(1000.0, 0.0, 0.0)))
    ir.brackets["P1"].origin = None
    report = build_bracket_catalogue(ir)
    assert report.skipped == []
    assert [e.instances for e in report.entries] == [("A1",)]


def test_no_entries_leaves_the_vessel_unchanged():
    ir = vessel(bracket("X1", v=(0.6, 0.8, 0.0)))
    report = build_bracket_catalogue(ir)
    assert report.entries == [] and ir.bracket_catalogue is None


def test_min_count_below_one_raises():
    with pytest.raises(ConversionError, match="min_count"):
        build_bracket_catalogue(vessel(), min_count=0)
