"""Loader, factory and IR tests for OCX 3.3.0rc1 (draft) models."""
from __future__ import annotations

import pytest
from ocx_model_core.builders.factory import _BUILDER_REGISTRY, get_builder
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader
from ocx_model_core.parsers.parser import OcxParser

from tests.ocx330rc1_fixtures import PLATE_GUID, brackets_model, stub_330rc1, write_model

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
