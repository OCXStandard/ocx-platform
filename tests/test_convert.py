"""Public conversion API: open_conversion / convert."""
from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.parsers.parser import OcxParser

# ``ocx_model_core.convert`` the attribute is the exported function, which
# shadows the submodule; fetch the module itself to monkeypatch it.
convert_mod = importlib.import_module("ocx_model_core.convert")

MODEL = Path(__file__).parent / "data" / "integrity" / "TR02_TC01_ai3dx.3docx"
LEGACY_286 = '<ocxXML xmlns="http://data.dnvgl.com/Schemas/ocxXMLSchema" schemaVersion="2.8.6"/>'


def _invalid(_path):
    return SimpleNamespace(valid=False, error_count=1,
                           errors=[SimpleNamespace(line=1, message="forced error")])


def test_convert_writes_a_valid_320_model(tmp_path):
    dst = tmp_path / "out.3docx"
    result = convert(MODEL, dst)
    assert (result.source_version, result.target_version) == ("3.1.0", "3.2.0")
    assert result.valid is True and result.output == dst
    assert OcxParser().parse(str(dst)).schema_version == "3.2.0"


@pytest.mark.parametrize("target", ["3.2.0", "3.3.0rc1"])
def test_root_carries_schema_location_of_target(tmp_path, target):
    from lxml import etree
    dst = tmp_path / "out.3docx"
    convert(MODEL, dst, target=target, validate=False)
    root = etree.parse(str(dst)).getroot()
    ns = etree.QName(root).namespace
    assert f"V{target.replace('.', '')}" in ns
    loc = root.get("{http://www.w3.org/2001/XMLSchema-instance}schemaLocation")
    assert loc == f"{ns} {ns}"


def test_output_must_differ_from_source(tmp_path):
    src = tmp_path / "m.3docx"
    src.write_bytes(MODEL.read_bytes())
    with pytest.raises(ConversionError, match="must differ"):
        convert(src, src)


def test_unsupported_source_version_raises(tmp_path):
    src = tmp_path / "legacy.3docx"
    src.write_text(LEGACY_286, encoding="utf-8")
    with pytest.raises(ConversionError, match="unsupported source version '2.8.6'"):
        open_conversion(src)


def test_unsupported_target_version_raises():
    with pytest.raises(ConversionError, match="unsupported target version"):
        open_conversion(MODEL, target="3.3.0")


def test_invalid_output_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_mod, "validate_schema", _invalid)
    dst = tmp_path / "out.3docx"
    result = convert(MODEL, dst)
    assert (result.valid, result.error_count, result.output) == (False, 1, None)
    assert list(tmp_path.iterdir()) == []


def test_invalid_output_is_kept_with_force(tmp_path, monkeypatch):
    monkeypatch.setattr(convert_mod, "validate_schema", _invalid)
    dst = tmp_path / "out.3docx"
    result = convert(MODEL, dst, force=True)
    assert result.valid is False and result.output == dst and dst.exists()


def test_validation_can_be_skipped(tmp_path):
    result = convert(MODEL, tmp_path / "out.3docx", validate=False)
    assert result.valid is None and result.output.exists()


def test_temp_file_removed_when_validation_raises(tmp_path, monkeypatch):
    def _boom(_path):
        raise ConversionError("validator crashed")

    monkeypatch.setattr(convert_mod, "validate_schema", _boom)
    with pytest.raises(ConversionError, match="validator crashed"):
        convert(MODEL, tmp_path / "out.3docx")
    assert list(tmp_path.iterdir()) == []
