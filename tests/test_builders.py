"""Tests for builders — factory, IOcxBuilder contract, OcxV3Builder."""
from __future__ import annotations

import pytest
from ocx_model_core.builders.base import UnsupportedSchemaVersionError
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.model.ir import IrVessel, ParentKind, ParentRef


class TestBuilderFactory:

    def test_get_builder_300_returns_v3(self):
        b = get_builder("3.0.0")
        assert isinstance(b, OcxV3Builder)

    def test_get_builder_310_returns_v3(self):
        b = get_builder("3.1.0")
        assert isinstance(b, OcxV3Builder)

    def test_get_builder_320_returns_v3(self):
        b = get_builder("3.2.0")
        assert isinstance(b, OcxV3Builder)

    def test_get_builder_286_returns_v286(self):
        from ocx_model_core.builders.v286_builder import Ocx286Builder

        assert isinstance(get_builder("2.8.6"), Ocx286Builder)

    def test_get_builder_unknown_28x_minor_falls_back_to_v286(self):
        from ocx_model_core.builders.v286_builder import Ocx286Builder

        assert isinstance(get_builder("2.9.1"), Ocx286Builder)

    def test_get_builder_unknown_major_raises(self):
        with pytest.raises(UnsupportedSchemaVersionError):
            get_builder("9.0.0")

    def test_get_builder_junk_string_raises(self):
        with pytest.raises(UnsupportedSchemaVersionError):
            get_builder("not-a-version")

    def test_get_builder_empty_string_raises(self):
        with pytest.raises(UnsupportedSchemaVersionError):
            get_builder("")

    def test_each_call_returns_new_instance(self):
        b1 = get_builder("3.0.0")
        b2 = get_builder("3.0.0")
        assert b1 is not b2


class TestOcxV3BuilderContract:

    def test_supported_versions(self):
        b = OcxV3Builder()
        versions = b.supported_versions()
        assert (3, 0) in versions
        assert (3, 1) in versions
        assert (3, 3) in versions

    def test_build_raises_on_missing_vessel(self):
        class FakeRoot:
            schema_version = "3.0.0"
            vessel = None
        b = OcxV3Builder()
        with pytest.raises(ValueError, match="no <Vessel>"):
            b.build(FakeRoot())

    def test_build_carries_the_vessel_guidref(self):
        class FakeVessel:
            id = "nplcid1"
            name = "Ship"
            guidref = "{5A2B5C8F-83C0-4179-96AF-45E4278D954B}"

        class FakeRoot:
            schema_version = "3.1.0"
            vessel = FakeVessel()

        ir = OcxV3Builder().build(FakeRoot())
        assert ir.id == "nplcid1"
        assert ir.guidref == "{5A2B5C8F-83C0-4179-96AF-45E4278D954B}"

    def test_build_without_vessel_guidref_is_none(self):
        class FakeVessel:
            id = "V1"

        class FakeRoot:
            schema_version = "3.1.0"
            vessel = FakeVessel()

        assert OcxV3Builder().build(FakeRoot()).guidref is None


class TestOcxV3BuilderFromStub:
    """Builder primitive helper unit tests."""

    def test_v3_builder_qty_returns_none_for_none(self):
        b = OcxV3Builder()
        assert b._qty(None) is None

    def test_v3_builder_qty_valid(self):
        from ocx_model_core.model.ir import Quantity
        b = OcxV3Builder()

        class _Q:
            numericvalue = 12.5
            unit = "Umm"
        result = b._qty(_Q())
        assert isinstance(result, Quantity)
        assert result.value == 12.5
        assert result.unit == "Umm"

    def test_v3_builder_qty_non_numeric_returns_none(self):
        b = OcxV3Builder()

        class _Q:
            numericvalue = "not-a-number"
            unit = "Umm"
        assert b._qty(_Q()) is None

    def test_v3_builder_qty_none_value_returns_none(self):
        b = OcxV3Builder()

        class _Q:
            numericvalue = None
            unit = "Umm"
        assert b._qty(_Q()) is None


class _StubVector3D:
    def __init__(self, direction):
        self.direction = direction


class _StubPoint3D:
    def __init__(self, coordinates, unit="Um"):
        self.coordinates = coordinates
        self.unit = unit


class _StubInclination:
    def __init__(self, web_direction=None, flange_direction=None, position=None):
        self.web_direction = web_direction
        self.flange_direction = flange_direction
        self.position = position


class _StubStiffenerWithInclination:
    id = "S1"
    name = "L1"
    guidref = None
    physical_properties = None
    material_ref = None
    section_ref = None
    function_type = None
    end_cut_end1 = None
    end_cut_end2 = None
    trace_line = None
    inclination = [
        _StubInclination(
            web_direction=_StubVector3D([0.0, 0.0, 1.0]),
            position=_StubPoint3D([10.0, 0.0, 5.0]),
        )
    ]


def test_build_stiffener_extracts_inclinations():
    builder = OcxV3Builder()
    parent = ParentRef(kind=ParentKind.VESSEL, id="V1")
    s = builder._build_stiffener(_StubStiffenerWithInclination(), parent)
    assert len(s.inclinations) == 1
    inc = s.inclinations[0]
    assert inc.web_direction.z == 1.0
    assert inc.flange_direction is None
    assert inc.position.x == 10.0


def test_build_stiffener_without_inclination_defaults_empty():
    class _Bare(_StubStiffenerWithInclination):
        inclination = None

    builder = OcxV3Builder()
    parent = ParentRef(kind=ParentKind.VESSEL, id="V1")
    s = builder._build_stiffener(_Bare(), parent)
    assert s.inclinations == []


class _StubQuantity:
    numericvalue = 10.0
    unit = "Um"


class _StubRefPlane:
    def __init__(self, pid, display_grid=None):
        self.id = pid
        self.name = f"plane-{pid}"
        self.reference_location = _StubQuantity()
        self.display_grid = display_grid


class _StubXRefPlanes:
    def __init__(self, planes):
        self.ref_plane = planes


class _StubCoordinateSystem:
    id = "cs1"
    name = None
    is_global = True
    local_cartesian = None
    yref_planes = None
    zref_planes = None

    def __init__(self, planes):
        self.xref_planes = _StubXRefPlanes(planes)


def test_build_coordinate_system_extracts_display_grid():
    builder = OcxV3Builder()
    ir = IrVessel(id="V1")
    cs = _StubCoordinateSystem([
        _StubRefPlane("rp1", display_grid=True),
        _StubRefPlane("rp2", display_grid=False),
        _StubRefPlane("rp3"),
    ])
    builder._build_coordinate_system(cs, ir)
    assert ir.ref_planes["rp1"].display_grid is True
    assert ir.ref_planes["rp2"].display_grid is False
    assert ir.ref_planes["rp3"].display_grid is None


class _Line3D:
    def __init__(self, p1, p2):
        self.start_point = _StubPoint3D(p1)
        self.end_point = _StubPoint3D(p2)
        self.curve_length = None
        self.id = None


class _StubFaceBoundaryCurve:
    def __init__(self, lines):
        self.line3_d = lines


class _StubCompartmentFace:
    def __init__(self, fid, lines):
        self.id = fid
        self.guidref = None
        self.face_boundary_curve = _StubFaceBoundaryCurve(lines)


class _StubCompartmentQty:
    def __init__(self, value, unit):
        self.numericvalue = value
        self.unit = unit


class _StubCompartmentProperties:
    center_of_gravity = None
    volume = None

    def __init__(self):
        self.filling_height = _StubCompartmentQty(9.0, "Um")
        self.air_pipe_height = _StubCompartmentQty(10.5, "Um")
        self.relief_valve_pressure = _StubCompartmentQty(25.0, "UkPa")


class _StubCompartment:
    id = "C1"
    name = "Tank 1"
    guidref = None
    compartment_purpose = None
    liquid_cargo = None
    gaseous_cargo = None
    bulk_cargo = None
    unit_cargo = None

    def __init__(self):
        self.compartment_properties = _StubCompartmentProperties()
        self.compartment_face = [
            _StubCompartmentFace("F1", [_Line3D([0.0, 0.0, 0.0], [10.0, 0.0, 0.0])]),
            _StubCompartmentFace("F2", [_Line3D([10.0, 5.0, 2.0], [0.0, 5.0, 2.0])]),
        ]


class _StubArrangement:
    def __init__(self):
        self.compartment = [_StubCompartment()]
        self.physical_space = []


def test_build_compartment_extracts_face_boundary_curves_and_properties():
    builder = OcxV3Builder()
    ir = IrVessel(id="V1")
    builder._build_compartments(_StubArrangement(), ir)
    c = ir.compartments["C1"]
    assert len(c.face_boundary_curves) == 2
    assert c.face_boundary_curves[0].start.x == 0.0
    assert c.face_boundary_curves[0].end.x == 10.0
    assert c.air_pipe_height.value == 10.5
    assert c.air_pipe_height.unit == "Um"
    assert c.relief_valve_pressure.value == 25.0
    assert c.relief_valve_pressure.unit == "UkPa"


def test_build_pillar_extracts_dry_weight():
    class _PP:
        center_of_gravity = None

        def __init__(self):
            self.dry_weight = _StubCompartmentQty(300.0, "UKg")

    class _StubPillar:
        id = "PI1"
        name = "Pillar 1"
        guidref = None
        material_ref = None
        section_ref = None
        function_type = None

        def __init__(self):
            self.physical_properties = _PP()

    builder = OcxV3Builder()
    parent = ParentRef(kind=ParentKind.VESSEL, id="V1")
    p = builder._build_pillar(_StubPillar(), parent)
    assert p.mass_properties.moulded_dry_weight.value == 300.0
    assert p.mass_properties.moulded_dry_weight.unit == "UKg"


class _StubContourBounds:
    def __init__(self):
        self.contour_start = _StubPoint3D([0.0, 0.0, 0.0])
        self.contour_end = _StubPoint3D([5.0, 0.0, 0.0])
        self.contour_mid_point = _StubPoint3D([2.5, 0.0, 0.0])


class _StubSeamRefWithBounds:
    def __init__(self, bounds):
        self.local_ref = "seam1"
        self.guidref = "g-seam1"
        self.ref_type = "ocx:SeamRef"
        self.contour_bounds = bounds


class _StubLimitedBy:
    def __init__(self, seam_refs):
        self.seam_ref = seam_refs


class _StubPanelWithBounds:
    def __init__(self, bounds):
        self.id = "p1"
        self.name = "P1"
        self.limited_by = _StubLimitedBy([_StubSeamRefWithBounds(bounds)])


def test_limited_by_contour_bounds_start_end_extracted():
    builder = OcxV3Builder()
    panel = builder._build_panel(
        _StubPanelWithBounds(_StubContourBounds()), IrVessel(id="V1"), "V1")
    ref = panel.limited_by[0]
    assert ref.contour_start is not None and ref.contour_start.x == 0.0
    assert ref.contour_end is not None and ref.contour_end.x == 5.0
    assert ref.contour_mid_point is not None and ref.contour_mid_point.x == 2.5


def test_limited_by_contour_bounds_absent_degrades_to_none():
    builder = OcxV3Builder()
    panel = builder._build_panel(_StubPanelWithBounds(None), IrVessel(id="V1"), "V1")
    ref = panel.limited_by[0]
    assert ref.contour_start is None and ref.contour_end is None
    assert ref.contour_mid_point is None


class _StubOuterContour:
    def __init__(self):
        self.line3_d = _Line3D([0.0, 0.0, 0.0], [1.0, 0.0, 0.0])


def test_panel_outer_contours_built():
    builder = OcxV3Builder()
    raw = _StubPanelWithBounds(None)
    raw.outer_contour = [_StubOuterContour()]
    panel = builder._build_panel(raw, IrVessel(id="V1"), "V1")
    assert len(panel.outer_contours) == 1


def test_panel_without_outer_contour_is_empty_list():
    builder = OcxV3Builder()
    panel = builder._build_panel(_StubPanelWithBounds(None), IrVessel(id="V1"), "V1")
    assert panel.outer_contours == []

class TestBuildBracketGeometry:
    """_build_bracket extracts OuterContour, Plane3D and Offset."""

    @staticmethod
    def _raw_bracket():
        class Point3D:
            def __init__(self, *c):
                self.coordinates = list(c)
                self.unit = "Um"

        class Vector3D:
            def __init__(self, *d):
                self.direction = list(d)

        class Line3D:
            def __init__(self, a, b):
                self.start_point = a
                self.end_point = b

        class OuterContour:
            line3_d = [Line3D(Point3D(0, 0, 0), Point3D(1, 0, 0)),
                       Line3D(Point3D(1, 0, 0), Point3D(1, 1, 0)),
                       Line3D(Point3D(1, 1, 0), Point3D(0, 0, 0))]

        class Plane3D:
            point_on_surface = Point3D(0, 0, 0)
            normal = Vector3D(0, 0, 1)

        class UnboundedGeometry:
            plane3_d = Plane3D()

        class Offset:
            numericvalue = 0.005
            unit = "Um"

        class Bracket:
            id = "br1"
            name = "BR1"
            outer_contour = OuterContour()
            unbounded_geometry = UnboundedGeometry()
            offset = Offset()

        return Bracket()

    def test_bracket_geometry_fields_extracted(self):
        from ocx_model_core.model.ir.geometry import IrPlane3D

        b = OcxV3Builder()
        parent = ParentRef(kind=ParentKind.VESSEL, id="v1")
        ir = b._build_bracket(self._raw_bracket(), parent)
        assert ir is not None
        assert ir.outer_contour is not None
        assert isinstance(ir.plane, IrPlane3D)
        assert ir.plane.normal is not None
        assert ir.offset is not None

    def test_bracket_geometry_fields_default_none(self):
        class Bracket:
            id = "br2"

        b = OcxV3Builder()
        parent = ParentRef(kind=ParentKind.VESSEL, id="v1")
        ir = b._build_bracket(Bracket(), parent)
        assert ir.outer_contour is None
        assert ir.plane is None
        assert ir.offset is None


def test_real_model_vessel_guidref_is_read():
    from pathlib import Path

    from tests.conftest import _build_session

    model = Path(__file__).resolve().parent / "data" / "integrity" / "TR02_TC01_ai3dx.3docx"
    _, ir = _build_session(str(model))
    assert ir.id == "nplcid1"
    assert ir.guidref == "5a2b5c8f-83c0-4179-96af-45e4278d954b"


def test_ir_vessel_positional_arguments_are_id_name_schema_version():
    vessel = IrVessel("V1", "Ship", "3.1.0")
    assert vessel.schema_version == "3.1.0"
    assert vessel.guidref is None
