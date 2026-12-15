"""Builder dual-path tests: OCX 3.2.0 names first, 3.1.0 fallback."""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.model.ir import (
    IrCone3D,
    IrCylinder3D,
    IrExtrudedSurface,
    IrNurbsSurface,
    IrSphere3D,
    ParentKind,
    ParentRef,
    Ref,
)

PARENT = ParentRef(kind=ParentKind.VESSEL, id="V1")


def _b() -> OcxV3Builder:
    return OcxV3Builder()


def _qty(value, unit):
    return NS(numericvalue=value, unit=unit)


def _cog(x, y, z, unit="Um"):
    return NS(coordinates=[x, y, z], unit=unit)


def test_mass_properties_from_320_element():
    raw = NS(mass_properties=NS(
        moulded_dry_weight=_qty(1200.0, "UKg"),
        physical_dry_weight=_qty(1250.0, "UKg"),
        moulded_center_of_gravity=_cog(1.0, 2.0, 3.0),
        physical_center_of_gravity=_cog(1.1, 2.1, 3.1),
    ))
    mp = _b()._mass_properties(raw)
    assert mp.moulded_dry_weight.value == 1200.0
    assert mp.physical_dry_weight.value == 1250.0
    assert mp.moulded_cog.x == 1.0
    assert mp.physical_cog.z == 3.1


def test_mass_properties_falls_back_to_physical_properties():
    raw = NS(physical_properties=NS(
        dry_weight=_qty(300.0, "UKg"),
        center_of_gravity=_cog(5.0, 6.0, 7.0),
    ))
    mp = _b()._mass_properties(raw)
    assert mp.moulded_dry_weight.value == 300.0
    assert mp.moulded_cog.y == 6.0
    assert mp.physical_dry_weight is None
    assert mp.physical_cog is None


def test_mass_properties_absent_returns_none():
    assert _b()._mass_properties(NS()) is None


def test_build_plate_populates_mass_properties():
    raw = NS(id="PL1", name="p", guidref=None, plate_material=None,
             net_area=None, function_type=None, outer_contour=None,
             mass_properties=NS(
                 moulded_dry_weight=_qty(42.0, "UKg"),
                 physical_dry_weight=None,
                 moulded_center_of_gravity=None,
                 physical_center_of_gravity=None))
    plate = _b()._build_plate(raw, PARENT)
    assert plate.mass_properties.moulded_dry_weight.value == 42.0


def _material_root(**mc_kwargs):
    defaults = {"material": [], "steel": [], "aluminium": []}
    defaults.update(mc_kwargs)
    return NS(class_catalogue=NS(material_catalogue=NS(**defaults)))


def test_build_materials_steel_and_aluminium_320():
    from ocx_model_core.model.ir import IrVessel
    steel = NS(id="M1", name="NV A36", guidref=None, grade=NS(value="A36"),
               density=_qty(7850.0, "Ukgoverm3"),
               yield_stress=_qty(355.0, "UNOvermm2"),
               ultimate_stress=_qty(490.0, "UNOvermm2"),
               youngs_modulus=_qty(206000.0, "UNOvermm2"),
               poisson_ratio=_qty(0.3, "Unitless"),
               thermal_expansion_coefficient=None)
    alu = NS(id="M2", name="AW-5083", guidref=None,
             density=_qty(2660.0, "Ukgoverm3"),
             unwelded_yield_strength=_qty(125.0, "UNOvermm2"),
             welded_yield_strength=_qty(115.0, "UNOvermm2"),
             unwelded_tensile_strength=_qty(275.0, "UNOvermm2"),
             welded_tensile_strength=_qty(270.0, "UNOvermm2"),
             alloy_designation="5083",
             youngs_modulus=None, poisson_ratio=None,
             thermal_expansion_coefficient=None)
    root = _material_root(steel=[steel], aluminium=[alu])
    ir = IrVessel(id="v1")
    _b()._build_materials(root, ir)
    m1, m2 = ir.materials["M1"], ir.materials["M2"]
    assert m1.material_type == "steel"
    assert m1.grade == "A36" and m1.yield_stress.value == 355.0
    assert m2.material_type == "aluminium"
    assert m2.unwelded_yield_strength.value == 125.0
    assert m2.welded_tensile_strength.value == 270.0
    assert m2.alloy_designation == "5083"


def test_build_materials_legacy_material_fallback():
    from ocx_model_core.model.ir import IrVessel
    legacy = NS(id="M9", name="steel", guidref=None, grade=None,
                density=_qty(7850.0, "Ukgoverm3"),
                yield_stress=_qty(235.0, "UNOvermm2"),
                ultimate_stress=None, youngs_modulus=None,
                poisson_ratio=None, thermal_expansion=None)
    root = _material_root(material=[legacy])
    ir = IrVessel(id="v1")
    _b()._build_materials(root, ir)
    m = ir.materials["M9"]
    assert m.material_type is None
    assert m.yield_stress.value == 235.0


def test_plate_material_renewal_thickness():
    raw = NS(id="PL2", name=None, guidref=None,
             plate_material=NS(local_ref="M1", guidref=None,
                               thickness=_qty(12.0, "Umm"),
                               renewal_thickness=_qty(10.5, "Umm"),
                               voluntary_thickness_addition=_qty(1.0, "Umm")),
             net_area=None, function_type=None, outer_contour=None)
    plate = _b()._build_plate(raw, PARENT)
    assert plate.thickness.value == 12.0
    assert plate.renewal_thickness.value == 10.5
    assert plate.voluntary_thickness_addition.value == 1.0


def test_plate_offset():
    raw = NS(id="PL3", name=None, guidref=None, plate_material=None,
             net_area=None, function_type=None, outer_contour=None,
             offset=_qty(-6.0, "Umm"))
    plate = _b()._build_plate(raw, PARENT)
    assert (plate.offset.value, plate.offset.unit) == (-6.0, "Umm")


def test_stiffener_section_ref_scantlings():
    raw = NS(id="ST2", name=None, guidref=None, material_ref=None,
             function_type=None, end_cut_end1=None, end_cut_end2=None,
             trace_line=None, inclination=None,
             section_ref=NS(local_ref="SEC1", guidref=None,
                            web_renewal_thickness=_qty(6.0, "Umm"),
                            flange_renewal_thickness=_qty(7.0, "Umm"),
                            voluntary_web_thickness_addition=_qty(0.5, "Umm"),
                            voluntary_flange_thickness_addition=_qty(0.7, "Umm")))
    st = _b()._build_stiffener(raw, PARENT)
    assert st.section_ref.local_ref == "SEC1"
    assert st.web_renewal_thickness.value == 6.0
    assert st.flange_renewal_thickness.value == 7.0
    assert st.voluntary_web_thickness_addition.value == 0.5
    assert st.voluntary_flange_thickness_addition.value == 0.7


def test_pillar_section_ref_offsets():
    raw = NS(id="PI2", name=None, guidref=None, material_ref=None,
             function_type=None, trace_line=None, inclination=None,
             section_ref=NS(local_ref="SEC1", guidref=None,
                            offset_u=_qty(-0.15, "Um"),
                            offset_v=_qty(-0.12, "Um")))
    pillar = _b()._build_pillar(raw, PARENT)
    assert (pillar.section_offset_u.value, pillar.section_offset_u.unit) == (-0.15, "Um")
    assert pillar.section_offset_v.value == -0.12


def test_stiffener_section_ref_offsets():
    raw = NS(id="ST3", name=None, guidref=None, material_ref=None,
             function_type=None, end_cut_end1=None, end_cut_end2=None,
             trace_line=None, inclination=None,
             section_ref=NS(local_ref="SEC1", guidref=None,
                            offset_u=_qty(0.0, "Um"),
                            offset_v=_qty(0.02, "Um")))
    st = _b()._build_stiffener(raw, PARENT)
    assert st.section_offset_u.value == 0.0
    assert st.section_offset_v.value == 0.02


def test_round_bar_height_fallback():
    class RoundBar(NS):
        pass
    sec = RoundBar(id="S_RB", name=None, guidref=None,
                   height=_qty(30.0, "Umm"))
    ir_sec = _b()._build_section(sec)
    assert ir_sec.diameter.value == 30.0


def test_bar_section_catalogue_reference():
    class FlatBar(NS):
        pass
    class BarSection(NS):
        pass
    bar = BarSection(id="S_FB", name="FB100", guidref=None,
                     catalogue_reference="EN10058-FB100x10",
                     flat_bar=FlatBar(height=_qty(100.0, "Umm"),
                                      width=_qty(10.0, "Umm")))
    ir_sec = _b()._build_section(bar)
    assert ir_sec.catalogue_reference == "EN10058-FB100x10"
    assert ir_sec.height.value == 100.0


def _pt3(x, y, z, unit="Um"):
    return NS(coordinates=[x, y, z], unit=unit)


def _dir3(x, y, z):
    return NS(direction=[x, y, z])


def test_plane3d_point_on_surface_320():
    class Plane3D(NS):
        pass
    p = Plane3D(id="P1", point_on_surface=_pt3(4.5, -5.7, 1.5),
                normal=_dir3(1.0, 0.0, 0.0), udirection=None)
    ir = _b()._build_surface(p)
    assert ir.point_on_surface.x == 4.5
    assert ir.normal.x == 1.0


def test_plane3d_origin_fallback_310():
    class Plane3D(NS):
        pass
    p = Plane3D(id="P2", origin=_pt3(0.0, 1.0, 2.0),
                normal=_dir3(0.0, 0.0, 1.0), udirection=None)
    ir = _b()._build_surface(p)
    assert ir.point_on_surface.y == 1.0


class Sphere3D(NS):
    pass


class Cone3D(NS):
    pass


class Cylinder3D(NS):
    pass


class ExtrudedSurface(NS):
    pass


class NurbsSurface(NS):
    pass


class Line3D(NS):
    pass


@pytest.mark.parametrize(
    ("surface_cls", "ir_cls", "attrs"),
    [
        (Sphere3D, IrSphere3D, {"id": "S1", "radius": _qty(2.0, "Um")}),
        (Cone3D, IrCone3D, {"id": "CO1", "base_radius": _qty(2.0, "Um"), "tip_radius": _qty(0.5, "Um")}),
        (Cylinder3D, IrCylinder3D, {"id": "C1", "radius": _qty(2.0, "Um"), "height": _qty(10.0, "Um")}),
        (ExtrudedSurface, IrExtrudedSurface, {"id": "E1"}),
        (NurbsSurface, IrNurbsSurface, {"id": "N1"}),
    ],
)
def test_surfaces_extract_normal_and_point_on_surface(surface_cls, ir_cls, attrs):
    surface = surface_cls(
        normal=_dir3(1.0, 0.0, 0.0),
        point_on_surface=_pt3(2.0, 0.0, 5.0),
        **attrs,
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, ir_cls)
    assert ir.normal.x == 1.0
    assert ir.point_on_surface.z == 5.0


class BaseCurve(NS):
    pass


class Sweep(NS):
    pass


def test_extruded_surface_unwraps_320_basecurve_and_sweep_wrappers():
    """3.2.0 wraps the base curve in BaseCurve and the sweep in Sweep (Vector3D + SweepLength)."""
    surface = ExtrudedSurface(
        id="E2",
        normal=_dir3(0.0, 0.0, 1.0),
        point_on_surface=_pt3(0.0, 0.0, 0.0),
        base_curve=BaseCurve(line3_d=[
            Line3D(id="L1", start_point=_pt3(0.0, 0.0, 0.0), end_point=_pt3(1.0, 0.0, 0.0)),
            Line3D(id="L2", start_point=_pt3(1.0, 0.0, 0.0), end_point=_pt3(1.0, 1.0, 0.0)),
        ]),
        sweep=Sweep(vector3_d=_dir3(1.0, 0.0, 0.0), sweep_length=_qty(12.0, "Um")),
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, IrExtrudedSurface)
    assert ir.base_curve is not None
    assert len(ir.base_curve.segments) == 2
    assert (ir.sweep.x, ir.sweep.y, ir.sweep.z) == (1.0, 0.0, 0.0)


def test_extruded_surface_accepts_310_bare_curve_and_vector():
    """3.1.0 shape: base_curve is a bare curve element, sweep a bare Vector3D."""
    surface = ExtrudedSurface(
        id="E3",
        normal=_dir3(0.0, 0.0, 1.0),
        point_on_surface=_pt3(0.0, 0.0, 0.0),
        base_curve=Line3D(id="L1", start_point=_pt3(0.0, 0.0, 0.0),
                          end_point=_pt3(2.0, 0.0, 0.0)),
        sweep=_dir3(0.0, 1.0, 0.0),
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, IrExtrudedSurface)
    assert ir.base_curve is not None
    assert ir.base_curve.end.x == 2.0
    assert (ir.sweep.x, ir.sweep.y, ir.sweep.z) == (0.0, 1.0, 0.0)


def test_nurbs_surface_populates_degrees_knots_and_control_grid():
    """NURBSSurface u/v properties, knot vectors and the u-major control grid."""
    surface = NurbsSurface(
        id="N2",
        normal=_dir3(0.0, -1.0, 0.0),
        point_on_surface=_pt3(5.0, 10.0, 10.6),
        u_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        v_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        uknot_vector=NS(value=[0.0, 0.0, 2800.0, 2800.0]),
        vknot_vector=NS(value=[0.0, 0.0, 10000.0, 10000.0]),
        control_pt_list=[NS(control_point=[
            _pt3(10.0, 10.0, 12.0), _pt3(0.0, 10.0, 12.0),
            _pt3(10.0, 10.0, 9.2), _pt3(0.0, 10.0, 9.2),
        ])],
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, IrNurbsSurface)
    assert ir.u_degree == 1
    assert ir.v_degree == 1
    assert ir.u_knot_vector == [0.0, 0.0, 2800.0, 2800.0]
    assert ir.v_knot_vector == [0.0, 0.0, 10000.0, 10000.0]
    # Flat ControlPtList is u-major: rows are fixed-u, varying v.
    assert len(ir.control_points) == 2
    assert len(ir.control_points[0]) == 2
    assert ir.control_points[0][1].x == 0.0
    assert ir.control_points[1][0].z == 9.2


def test_nurbs_surface_keeps_face_boundary_curve():
    """A FaceBoundaryCurve wrapper on a NURBSSurface lands in the IR."""
    surface = NurbsSurface(
        id="N4",
        normal=_dir3(0.0, -1.0, 0.0),
        point_on_surface=_pt3(0.0, 0.0, 0.0),
        u_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        v_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        uknot_vector=NS(value=[0.0, 0.0, 1.0, 1.0]),
        vknot_vector=NS(value=[0.0, 0.0, 1.0, 1.0]),
        control_pt_list=[NS(control_point=[
            _pt3(0.0, 0.0, 0.0), _pt3(0.0, 1.0, 0.0),
            _pt3(1.0, 0.0, 0.0), _pt3(1.0, 1.0, 0.0),
        ])],
        face_boundary_curve=NS(line3_d=[
            Line3D(id="B1", start_point=_pt3(0.0, 0.0, 0.0),
                   end_point=_pt3(1.0, 0.0, 0.0)),
            Line3D(id="B2", start_point=_pt3(1.0, 0.0, 0.0),
                   end_point=_pt3(1.0, 1.0, 0.0)),
        ]),
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, IrNurbsSurface)
    assert ir.face_boundary_curve is not None
    assert len(ir.face_boundary_curve.segments) == 2


_CURVED_PRIMITIVES = [
    (Cone3D, IrCone3D, {"id": "CO2", "base_radius": _qty(2.0, "Um"), "tip_radius": _qty(0.5, "Um")}),
    (Cylinder3D, IrCylinder3D, {"id": "C2", "radius": _qty(2.0, "Um"), "height": _qty(10.0, "Um")}),
]


@pytest.mark.parametrize(("surface_cls", "ir_cls", "attrs"), _CURVED_PRIMITIVES)
def test_curved_primitive_keeps_face_boundary_curve(surface_cls, ir_cls, attrs):
    """A FaceBoundaryCurve on a Cylinder3D/Cone3D lands in the IR."""
    surface = surface_cls(
        normal=_dir3(1.0, 0.0, 0.0),
        point_on_surface=_pt3(2.0, 0.0, 0.0),
        face_boundary_curve=NS(line3_d=[
            Line3D(id="B1", start_point=_pt3(0.0, 0.0, 0.0),
                   end_point=_pt3(1.0, 0.0, 0.0)),
            Line3D(id="B2", start_point=_pt3(1.0, 0.0, 0.0),
                   end_point=_pt3(1.0, 1.0, 0.0)),
        ]),
        **attrs,
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, ir_cls)
    assert ir.face_boundary_curve is not None
    assert len(ir.face_boundary_curve.segments) == 2


@pytest.mark.parametrize(("surface_cls", "ir_cls", "attrs"), _CURVED_PRIMITIVES)
def test_curved_primitive_without_face_boundary_curve_is_none(surface_cls, ir_cls, attrs):
    surface = surface_cls(
        normal=_dir3(1.0, 0.0, 0.0),
        point_on_surface=_pt3(2.0, 0.0, 0.0),
        **attrs,
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, ir_cls)
    assert ir.face_boundary_curve is None


def test_nurbs_surface_mismatched_grid_yields_empty_control_points():
    """A control-point count that disagrees with numCtrlPts u*v degrades to []."""
    surface = NurbsSurface(
        id="N3",
        normal=_dir3(0.0, -1.0, 0.0),
        point_on_surface=_pt3(0.0, 0.0, 0.0),
        u_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        v_nurbsproperties=NS(degree=1, num_ctrl_pts=2, num_knots=4),
        uknot_vector=NS(value=[0.0, 0.0, 1.0, 1.0]),
        vknot_vector=NS(value=[0.0, 0.0, 1.0, 1.0]),
        control_pt_list=[NS(control_point=[_pt3(0.0, 0.0, 0.0)])],
    )
    ir = _b()._build_surface(surface)
    assert isinstance(ir, IrNurbsSurface)
    assert ir.control_points == []


def test_ref_extracts_offset_and_direction():
    raw = NS(local_ref="X1", guidref="g-1",
             offset=_qty(50.0, "Umm"), offset_direction=_dir3(0.0, 1.0, 0.0))
    ref = _b()._ref(raw)
    assert ref.offset.value == 50.0
    assert ref.offset_direction.y == 1.0


def test_unbounded_geometry_320_ref_names():
    ug = NS(plane3_d=None, nurbssurface=None, extruded_surface=None,
            sphere3_d=None, cone3_d=None, cylinder3_d=None,
            unbounded_grid_ref=[NS(local_ref="GR1", guidref=None)],
            unbounded_surface_ref=[NS(local_ref="SR1", guidref=None)])
    ir_ug = _b()._build_unbounded(ug)
    assert ir_ug.grid_ref == "GR1"
    assert ir_ug.surface_ref == "SR1"


class Plane3D(NS):
    """Raw surface stand-in; _build_surface dispatches on the class name."""


def _plane(pid, z):
    return Plane3D(id=pid, point_on_surface=NS(coordinates=[0.0, 0.0, z], unit="Um"),
                   normal=NS(direction=[0.0, 0.0, 1.0]), udirection=None)


def test_unbounded_geometry_keeps_every_inline_surface():
    """A panel may carry several surface patches (e.g. bottom, bilge and side
    of a hull shell); dropping all but the first flattens the panel."""
    ug = NS(plane3_d=[_plane("S1", 0.0), _plane("S2", 5.0)], nurbssurface=None,
            extruded_surface=None, sphere3_d=None, cone3_d=None, cylinder3_d=None)
    ir_ug = _b()._build_unbounded(ug)
    assert [s.id for s in ir_ug.surfaces] == ["S1", "S2"]
    assert ir_ug.surface.id == "S1"


def test_unbounded_geometry_310_list_valued_refs():
    """3.0.0/3.1.0 bindings declare grid_ref/surface_ref as lists too."""
    ug = NS(plane3_d=None, nurbssurface=None, extruded_surface=None,
            sphere3_d=None, cone3_d=None, cylinder3_d=None,
            grid_ref=[NS(local_ref="GR1", guidref=None)],
            surface_ref=[NS(local_ref="SR1", guidref=None)])
    ir_ug = _b()._build_unbounded(ug)
    assert ir_ug.grid_ref == "GR1"
    assert ir_ug.surface_ref == "SR1"


def test_occurrence_320_str_refs_and_lists():
    occ = NS(id="O1", name="occ", type_value=None,
             plate_ref=[NS(local_ref="PL1", guidref=None)],
             str_stiffener_ref=[NS(local_ref="ST1", guidref=None)],
             str_seam_ref=[NS(local_ref="SM1", guidref=None)],
             str_edge_reinforcement_ref=[NS(local_ref="ER1", guidref=None)],
             bracket_ref=[], pillar_ref=[], hole_contour_ref=[],
             lug_plate_ref=[], connected_bracket_ref=[])
    ir_occ = _b()._build_occurrence(occ)
    assert ir_occ.plate_ref.local_ref == "PL1"
    assert ir_occ.stiffener_ref.local_ref == "ST1"
    assert ir_occ.seam_ref.local_ref == "SM1"
    assert ir_occ.edge_reinforcement_ref.local_ref == "ER1"


def test_stiffener_trace_refs_and_orientation_rule():
    tl = NS(composite_curve3_d=None, edge_curve_ref=None,
            stiffener_ref=None, panel_ref=NS(local_ref="PN1", guidref=None),
            seam_ref=None, surface_ref=None, grid_ref=None,
            edge_reinforcement_ref=None)
    raw = NS(id="ST3", name=None, guidref=None, material_ref=None,
             section_ref=None, function_type=None, end_cut_end1=None,
             end_cut_end2=None, inclination=None, trace_line=tl,
             orientation_rule=NS(value="PERPENDICULAR"))
    st = _b()._build_stiffener(raw, PARENT)
    assert st.orientation_rule == "PERPENDICULAR"
    assert st.trace_refs[0].local_ref == "PN1"


def test_edge_reinforcement_trace_refs_and_orientation_rule():
    tl = NS(composite_curve3_d=None, edge_curve_ref=None,
            stiffener_ref=None, panel_ref=NS(local_ref="PN2", guidref=None),
            seam_ref=None, surface_ref=None, grid_ref=None,
            edge_reinforcement_ref=None)
    raw = NS(id="ER3", name=None, guidref=None, material_ref=None,
             section_ref=None, function_type=None, trace_line=[tl],
             orientation_rule=NS(value="ALIGNED"))
    er = _b()._build_edge_reinforcement(raw, PARENT)
    assert er.orientation_rule == "ALIGNED"
    assert er.trace_refs[0].local_ref == "PN2"


def test_plate_point_on_surface_and_outer_contour_list():
    contour = NS(line3_d=[Line3D(curve_length=None, id=None,
                                 start_point=_pt3(0, 0, 0),
                                 end_point=_pt3(1, 0, 0))],
                 composite_curve3_d=None, nurbs3_d=None, poly_line3_d=None,
                 circum_arc3_d=None, ellipse3_d=None, circle3_d=None,
                 circum_circle3_d=None)
    raw = NS(id="PL3", name=None, guidref=None, plate_material=None,
             net_area=None, function_type=None,
             outer_contour=[contour],
             point_on_surface=_pt3(0.5, 0.0, 0.0))
    plate = _b()._build_plate(raw, PARENT)
    assert plate.point_on_surface.x == 0.5
    assert plate.outer_contour is not None


def test_plate_cut_by_inner_contour():
    hole = NS(line3_d=[Line3D(curve_length=None, id=None,
                              start_point=_pt3(0, 0, 0),
                              end_point=_pt3(0, 1, 0))],
              composite_curve3_d=None, nurbs3_d=None, poly_line3_d=None,
              circum_arc3_d=None, ellipse3_d=None, circle3_d=None,
              circum_circle3_d=None)
    raw = NS(id="PL4", name=None, guidref=None, plate_material=None,
             net_area=None, function_type=None, outer_contour=None,
             plate_cut_by=NS(inner_contour=[hole], outer_contour=None,
                             hole2_dcontour=[], slot_contour=[]))
    plate = _b()._build_plate(raw, PARENT)
    assert len(plate.cut_by_contours) == 1


def test_limited_by_offset_and_contour_mid_point():
    from ocx_model_core.model.ir import IrVessel
    lb_ref = NS(local_ref="PN9", guidref=None, ref_type="ocx:PanelRef",
                offset=_qty(10.0, "Umm"),
                offset_direction=_dir3(0.0, 0.0, 1.0),
                contour_bounds=NS(contour_start=None, contour_end=None,
                                  contour_mid_point=_pt3(1.0, 2.0, 3.0)))
    raw = NS(id="PN10", name=None, guidref=None, function_type=None,
             tightness=None, composed_of=None, stiffened_by=None,
             split_by=None, unbounded_geometry=None,
             limited_by=NS(panel_ref=[lb_ref], stiffener_ref=[],
                           seam_ref=[], surface_ref=[], edge_curve_ref=[],
                           grid_ref=[], edge_reinforcement_ref=[],
                           free_edge_curve3_d=[]))
    ir = IrVessel(id="v1")
    panel = _b()._build_panel(raw, ir, "v1")
    r = panel.limited_by[0]
    assert r.offset.value == 10.0
    assert r.offset_direction.z == 1.0
    assert r.contour_mid_point.y == 2.0


def test_hole2d_ellipse_parametric_variant():
    from ocx_model_core.model.ir import IrVessel
    hole = NS(id="H1", name=None, guidref=None, contour=None,
              ellipse=NS(major_diameter=_qty(100.0, "Umm"),
                         minor_diameter=_qty(50.0, "Umm")),
              rectangular_mickey_mouse_ears=None, rectangular_hole=None,
              super_elliptical=None, symmetrical_hole=None,
              parametric_circle=None)
    cat = NS(id="HC1", name=None, hole2_d=[hole])
    ir = IrVessel(id="v1")
    _b()._build_hole_catalogue(cat, ir)
    assert ir.hole_shape_catalogue.holes["H1"].parametric.variant == "ellipse"


def test_penetration_bracket_ref_field():
    from ocx_model_core.model.ir import IrPenetration
    p = IrPenetration(id="PEN1", bracket_ref=Ref(local_ref="BR1"))
    assert p.bracket_ref.local_ref == "BR1"


def test_principal_particulars_minimum_ballast_draught():
    from ocx_model_core.model.ir import IrVessel
    pp = NS(lpp=None, rule_length=None, block_coefficient=None,
            moulded_breadth=None, moulded_depth=None, scantling_draught=None,
            design_speed=None, freeboard_length=None,
            normal_ballast_draught=None, heavy_ballast_draught=None,
            minimum_ballast_draught=_qty(5.2, "Um"),
            length_of_waterline=None, upper_deck_area=None,
            freeboard_type=None)
    vessel_raw = NS(ship_designation=None, tonnage_data=None,
                    statutory_data=None, builder_information=None,
                    classification_data=NS(society_name="DNV",
                                           principal_particulars=pp))
    ir = IrVessel(id="v1")
    _b()._build_metadata(vessel_raw, ir)
    assert ir.principal_particulars.minimum_ballast_draught.value == 5.2


def test_bulk_cargo_density():
    from ocx_model_core.model.ir import IrVessel
    comp = NS(id="C1", guidref=None,
              liquid_cargo=None, gaseous_cargo=None, unit_cargo=None,
              bulk_cargo=NS(bulk_cargo_type=None,
                            density=_qty(1600.0, "Ukgoverm3"),
                            stowage_factor=None, permeability=None,
                            angle_of_repose=None))
    ir = IrVessel(id="v1")
    _b()._build_cargoes_for_compartment(comp, ir)
    assert ir.bulk_cargoes["C1/bulk/0"].density.value == 1600.0


def test_build_plate_reads_own_unbounded_geometry():
    """A plate (typically one parented to the Vessel) may carry its own
    UnboundedGeometry; rules use it as the plate's support surface."""
    raw = NS(id="PL1", unbounded_geometry=NS(
        plane3_d=[_plane("S1", 2.0)], nurbssurface=None, extruded_surface=None,
        sphere3_d=None, cone3_d=None, cylinder3_d=None))
    plate = _b()._build_plate(raw, PARENT)
    assert plate.unbounded_geometry.surface.id == "S1"


def test_build_plate_without_unbounded_geometry_is_none():
    assert _b()._build_plate(NS(id="PL1"), PARENT).unbounded_geometry is None


def test_plate_guid_surface_ref_resolved_to_surface_id():
    from ocx_model_core.model.ir import IrPlate, IrSurface, IrUnboundedGeometry, IrVessel
    ir = IrVessel(id="V1")
    ir.surfaces["S1"] = IrSurface(id="S1", guidref="G1", geometry=None)
    ir.plates["PL1"] = IrPlate(id="PL1", parent_ref=PARENT,
                               unbounded_geometry=IrUnboundedGeometry(surface_ref="G1"))
    OcxV3Builder._resolve_surface_guid_refs(ir)
    assert ir.plates["PL1"].unbounded_geometry.surface_ref == "S1"