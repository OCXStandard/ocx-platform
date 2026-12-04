"""End-to-end: fillers in open_conversion / convert."""
from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
from lxml import etree
from ocx_model_core.convert import convert
from ocx_model_core.exeptions import ConversionError

MODEL = Path(__file__).parent / "data" / "fill" / "tr02_tc03_nast.3docx"
URAD_BLOCK = re.compile(rb'<unitsml:Unit xml:id="URad".*?</unitsml:Unit>\s*', re.S)


def _bulb(path: Path):
    root = etree.parse(str(path)).getroot()
    (bulb,) = root.iter("{*}BulbFlat")
    return {etree.QName(c).localname: (float(c.get("numericvalue")), c.get("unit"))
            for c in bulb}, root


@pytest.mark.parametrize("target", ["3.2.0", "3.3.0rc1"])
def test_hp200x10_is_filled_and_valid(tmp_path, target):
    result = convert(MODEL, tmp_path / "out.3docx", target=target)
    assert result.valid is True
    values, _ = _bulb(tmp_path / "out.3docx")
    assert values["BulbAngle"][0] == pytest.approx(math.radians(30))
    assert values["BulbAngle"][1] == "URad"
    assert values["BulbOuterRadius"] == (pytest.approx(0.0079501, abs=1e-7), "Um")
    assert {(f.field, f.filler) for f in result.filled} == {
        ("bulb_angle", "hp-bulb-flat"), ("bulb_outer_radius", "hp-bulb-flat")}
    assert not [s for s in result.synthesized if s.cls == "BulbFlat"]


def test_disable_all_restores_placeholders(tmp_path):
    result = convert(MODEL, tmp_path / "out.3docx", disable_fillers={"all"})
    values, _ = _bulb(tmp_path / "out.3docx")
    assert values["BulbAngle"][0] == 0.0 and values["BulbOuterRadius"][0] == 0.0
    assert result.filled == []
    assert {s.field for s in result.synthesized if s.cls == "BulbFlat"} == {
        "bulb_angle", "bulb_outer_radius"}


def test_explicit_empty_fillers(tmp_path):
    result = convert(MODEL, tmp_path / "out.3docx", fillers=[])
    assert result.filled == []


def test_unknown_disabled_filler_raises(tmp_path):
    with pytest.raises(ConversionError, match="unknown filler"):
        convert(MODEL, tmp_path / "out.3docx", disable_fillers={"nope"})


def test_missing_angle_unit_is_declared(tmp_path):
    src = tmp_path / "no_rad.3docx"
    data, n = URAD_BLOCK.subn(b"", MODEL.read_bytes())
    assert n == 1
    src.write_bytes(data)
    result = convert(src, tmp_path / "out.3docx")
    assert result.valid is True
    values, root = _bulb(tmp_path / "out.3docx")
    assert values["BulbAngle"][1] == "URad"
    ids = [u.get("{http://www.w3.org/XML/1998/namespace}id") for u in root.iter("{*}Unit")]
    assert ids.count("URad") == 1
