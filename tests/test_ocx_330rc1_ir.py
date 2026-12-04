"""Loader, factory and IR tests for OCX 3.3.0rc1 (draft) models."""
from __future__ import annotations

import pytest
from ocx_model_core.builders.factory import _BUILDER_REGISTRY, get_builder
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader
from ocx_model_core.parsers.parser import OcxParser

from tests.ocx330rc1_fixtures import brackets_model, stub_330rc1, write_model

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
