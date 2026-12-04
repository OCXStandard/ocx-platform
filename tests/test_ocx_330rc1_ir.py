"""Loader, factory and IR tests for OCX 3.3.0rc1 (draft) models."""
from __future__ import annotations

import pytest
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader

DRAFT_MODULE = "ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1"


class TestDraftBindingFallback:
    def test_rc1_resolves_to_draft_binding(self):
        module = DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "3.3.0rc1"))
        assert module.__name__ == DRAFT_MODULE
        assert module.OcxXml.Meta.namespace.endswith("//V330rc1//OCX_Schema.xsd")

    def test_unknown_version_still_raises(self):
        with pytest.raises(ModuleNotFoundError):
            DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "9.9.9"))
