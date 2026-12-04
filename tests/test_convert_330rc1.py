"""Convert 3.x models to OCX 3.3.0rc1, with and without a bracket catalogue."""
from __future__ import annotations

from pathlib import Path

import pytest
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.factory import latest_version

from tests.ocx310_bracket_fixtures import write_model_310_with_brackets

CONVERT_MODELS = sorted((Path(__file__).parent / "data" / "convert").glob("*.3docx"))


def _ir(path: Path):
    root = OcxParser().parse(str(path))
    return root.schema_version, get_builder(root.schema_version).build(root)


@pytest.fixture()
def model(tmp_path: Path) -> Path:
    return write_model_310_with_brackets(tmp_path / "brackets_310.3docx")


@pytest.mark.parametrize("src", CONVERT_MODELS, ids=lambda p: p.stem)
def test_convert_to_330rc1_is_valid(src, tmp_path):
    result = convert(src, tmp_path / "out.3docx", target="3.3.0rc1")
    assert result.valid is True, result.error_count
    assert result.target_version == "3.3.0rc1"
    assert _ir(tmp_path / "out.3docx")[0] == "3.3.0rc1"


def test_latest_target_is_still_320():
    assert latest_version() == "3.2.0"


def test_bracket_model_without_catalogue_keeps_parametric_brackets(model, tmp_path):
    out = tmp_path / "plain.3docx"
    assert convert(model, out, target="3.3.0rc1").valid is True
    _, ir = _ir(out)
    assert ir.bracket_catalogue is None
    assert all(b.catalogue_bracket_ref is None for b in ir.brackets.values())


def test_bracket_thickness_edit_on_330rc1_target(model, tmp_path):
    # Bracket PlateMaterial/Offset are lists in 3.3.0rc1; the mappers write item 0.
    session = open_conversion(model, target="3.3.0rc1")
    session.ir.brackets["BKA1"].thickness = Quantity(12.0, "u2")
    session.ir.brackets["BKA1"].offset = Quantity(5.0, "u2")
    result = session.write(tmp_path / "edited.3docx")
    assert result.valid is True and result.overlaid == 1
    _, ir = _ir(tmp_path / "edited.3docx")
    assert ir.brackets["BKA1"].thickness == Quantity(12.0, "u2")
    assert ir.brackets["BKA1"].offset == Quantity(5.0, "u2")
