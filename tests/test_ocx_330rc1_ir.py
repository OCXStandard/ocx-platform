"""Loader, factory and IR tests for OCX 3.3.0rc1 (draft) models."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from ocx_model_core.builders.factory import _BUILDER_REGISTRY, get_builder
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.model.ir import IrVessel
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader
from ocx_model_core.parsers.parser import OcxParser

from tests.ocx330rc1_fixtures import (
    BULB_FLAT_ID,
    PLATE_GUID,
    brackets_model,
    misc_model,
    stub_330rc1,
    write_model,
)

DRAFT_MODULE = "ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1"


class TestDraftBindingFallback:
    def test_rc1_resolves_to_draft_binding(self):
        module = DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "3.3.0rc1"))
        assert module.__name__ == DRAFT_MODULE
        assert module.OcxXml.Meta.namespace.endswith("//V330rc1//OCX_Schema.xsd")

    def test_unknown_version_still_raises(self):
        with pytest.raises(ModuleNotFoundError):
            DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "9.9.9"))


def build_ir(path):
    root = OcxParser().parse(str(path))
    return get_builder(root.schema_version).build(root)


class TestRegistration:
    def test_rc1_registered_explicitly(self):
        assert _BUILDER_REGISTRY[(3, 3)] is OcxV3Builder
        assert isinstance(get_builder("3.3.0rc1"), OcxV3Builder)

    def test_relabelled_stub_parses_and_builds(self, tmp_path):
        ir = build_ir(write_model(tmp_path, stub_330rc1()))
        assert ir.schema_version == "3.3.0rc1"
        assert "nplcid22" in ir.plates
        assert ir.materials and ir.sections


@pytest.fixture(scope="module")
def brackets_ir(tmp_path_factory):
    return build_ir(write_model(tmp_path_factory.mktemp("rc1"), brackets_model()))


class TestBracketTopology:
    def test_limited_by_topology(self, brackets_ir):
        b = brackets_ir.brackets["bkt_lim"]
        assert [(r.ref_type, r.local_ref) for r in b.limited_by] == [("GridRef", "F.0")]
        assert b.supports == []

    def test_ordered_supports(self, brackets_ir):
        b = brackets_ir.brackets["bkt_sup"]
        assert [s.position for s in b.supports] == [1, 2, 3]
        first = b.supports[0]
        assert (first.ref.ref_type, first.ref.local_ref, first.ref.guidref) == (
            "PlateRef", "nplcid22", PLATE_GUID)
        assert first.lap_distance.value == 0.05
        assert b.supports[1].lap_distance is None
        assert b.limited_by == []


class TestBracketParameters:
    def test_shape_copes_and_flange(self, brackets_ir):
        b = brackets_ir.brackets["bkt_sup"]
        assert b.bracket_shape == "Triangular"
        assert b.number_of_supports == 3
        assert (b.arm_length_u.value, b.arm_length_v.value) == (0.3, 0.25)
        assert b.unose.value == 0.02
        assert [(c.corner, c.cope_radius.value) for c in b.bracket_copes] == [(1, 0.03), (2, 0.05)]
        assert b.feature_cope is None
        assert b.has_edge_reinforcement is True
        assert (b.flange_width.value, b.flange_radius.value) == (0.075, 0.025)
        assert (b.flange_snipe_angle.value, b.flange_snipe_angle.unit) == (0.5236, "URad")
        assert b.flange_direction == "AgainstNormal"
        assert b.parameters_from_catalogue is False


class TestListValuedBracketFields:
    """3.3.0rc1 bindings declare PlateMaterial/Offset on Bracket as lists."""

    @pytest.mark.parametrize("bid", ["bkt_sup", "bkt_lim", "bkt_cat"])
    def test_plate_material_from_fixture(self, brackets_ir, bid):
        b = brackets_ir.brackets[bid]
        assert b.material_ref.local_ref == "nplcid21"
        assert (b.thickness.value, b.thickness.unit) == (0.01, "Um")

    def test_offset_and_thickness_additions_from_binding(self):
        from ocx_model_core._draft_bindings.ocx_330rc1 import ocx_330rc1 as m

        raw = SimpleNamespace(
            id="b1",
            plate_material=[m.PlateMaterial(
                local_ref="mat1",
                ref_type=next(iter(m.MaterialRefTypeT)),
                thickness=m.Thickness(numericvalue=0.012, unit="Um"),
                renewal_thickness=m.RenewalThickness(numericvalue=0.002, unit="Um"),
            )],
            offset=[m.Offset(numericvalue=0.005, unit="Um")],
        )
        b = OcxV3Builder()._build_bracket(raw, parent=None)
        assert b.material_ref.local_ref == "mat1"
        assert b.thickness.value == 0.012
        assert b.renewal_thickness.value == 0.002
        assert b.offset.value == 0.005


class TestListValuedEndCutCope:
    @staticmethod
    def _end_cut(cls_name, **kw):
        from ocx_model_core._draft_bindings.ocx_330rc1 import ocx_330rc1 as m

        return getattr(m, cls_name)(
            cutback_distance=m.CutbackDistance(numericvalue=0.05, unit="Um"),
            web_cut_back_angle=m.WebCutBackAngle(numericvalue=0.5, unit="URad"), **kw)

    def test_end_cut_without_cope(self):
        ec = OcxV3Builder()._build_end_cut(self._end_cut("EndCutEnd1", id="ec1", name="EC"))
        assert (ec.id, ec.name) == ("ec1", "EC")
        assert ec.feature_cope is None

    def test_end_cut_with_cope(self):
        from ocx_model_core._draft_bindings.ocx_330rc1 import ocx_330rc1 as m

        ec = OcxV3Builder()._build_end_cut(self._end_cut(
            "EndCutEnd2", id="ec2", feature_cope=[m.FeatureCope(
                cope_radius=m.CopeRadius(numericvalue=0.03, unit="Um"))]))
        assert ec.feature_cope is not None


class TestBracketCatalogue:
    def test_catalogue_is_built(self, brackets_ir):
        cat = brackets_ir.bracket_catalogue
        assert (cat.id, cat.name) == ("bktcat330", "Bracket catalogue")
        entry = cat.brackets["cbkt1"]
        assert entry.connection_kind == "PlatePlate"
        assert entry.customer_catalog_ref_name == "VENDOR-BKT-42"
        assert entry.bracket_shape == "Rectangular"
        assert entry.free_edge_radius.value == 0.4
        assert entry.origin.x == pytest.approx(0.750005)
        assert entry.outer_contour is not None

    def test_occurrence_resolves_catalogue_parameters(self, brackets_ir):
        b = brackets_ir.brackets["bkt_cat"]
        assert b.catalogue_bracket_ref.local_ref == "cbkt1"
        assert (b.transformation.origin.x, b.transformation.primary_axis.y) == (0.75, -1.0)
        assert b.parameters_from_catalogue is True
        assert (b.arm_length_u.value, b.arm_length_v.value) == (0.3, 0.25)
        assert b.free_edge_radius.value == 0.4
        assert (b.bracket_shape, b.number_of_supports) == ("Rectangular", 3)
        assert b.origin is None and b.udirection is None  # catalogue frame is local
        assert len(b.supports) == 3

    def test_unresolved_catalogue_ref_is_left_unresolved(self, tmp_path):
        ir = build_ir(write_model(tmp_path, brackets_model(catalogue_ref="missing")))
        b = ir.brackets["bkt_cat"]
        assert b.catalogue_bracket_ref.local_ref == "missing"
        assert b.parameters_from_catalogue is False
        assert b.arm_length_u is None


class TestMiscAdditions:
    def test_user_defined_purpose(self):
        arrangement = SimpleNamespace(
            compartment=[SimpleNamespace(id="c1", user_defined_purpose="Bait tank")],
            physical_space=[SimpleNamespace(id="ps1", user_defined_purpose="Gym")],
        )
        ir = IrVessel(id="v")
        builder = OcxV3Builder()
        builder._build_compartments(arrangement, ir)
        builder._build_physical_spaces(arrangement, ir)
        assert ir.compartments["c1"].user_defined_purpose == "Bait tank"
        assert ir.physical_spaces["ps1"].user_defined_purpose == "Gym"

    def test_bulb_flat_width_and_ellipse_hole(self, tmp_path):
        ir = build_ir(write_model(tmp_path, misc_model()))
        bulb = ir.sections[BULB_FLAT_ID]
        assert bulb.width.value == 0.038
        assert bulb.flange_width is None
        hole = ir.hole_shape_catalogue.holes["hole_e1"].parametric
        assert hole.variant == "ellipse"
        assert (hole.height.value, hole.width.value) == (0.4, 0.6)
