"""Convert 3.x models to OCX 3.3.0rc1, with and without a bracket catalogue."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from lxml import etree
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.catalogue import build_bracket_catalogue
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import IrCircumArc3D, IrCompositeCurve3D, IrLine3D, IrPoint3D, Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.factory import latest_version
from ocx_model_core.validation.schema import validate_schema
from ocx_model_validator.cli import app
from typer.testing import CliRunner

from tests.ocx310_bracket_fixtures import CATALOGUED, NON_ORTHOGONAL, write_model_310_with_brackets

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


NS = "https://3docx.org/fileadmin//ocx_schema//V330rc1//OCX_Schema.xsd"
_COPE = ('<ocx:FeatureCope><ocx:CopeRadius numericvalue="25.0" unit="u2"/>'
         '<ocx:CopeHeight numericvalue="30.0" unit="u2"/></ocx:FeatureCope>')


@pytest.fixture()
def coped_model(model: Path) -> Path:
    """Every bracket of :func:`model` with a (3.2.0-style, unplaced) FeatureCope."""
    text = model.read_text(encoding="utf-8")
    model.write_text(text.replace("</ocx:BracketParameters>",
                                  _COPE + "</ocx:BracketParameters>"), encoding="utf-8")
    return model


def _assert_corner1_copes(params: list) -> None:
    assert params
    for p in params:
        assert p.find(f"{{{NS}}}FeatureCope") is None
        copes = p.findall(f"{{{NS}}}BracketCope")
        assert [c.get("corner") for c in copes] == ["1"]
        assert copes[0].find(f"{{{NS}}}CopeRadius").get("numericvalue") == "25.0"
        assert copes[0].find(f"{{{NS}}}CopeHeight").get("numericvalue") == "30.0"


def test_bracket_feature_cope_becomes_corner1_bracket_cope(coped_model, tmp_path):
    out = tmp_path / "plain.3docx"
    result = convert(coped_model, out, target="3.3.0rc1")
    assert result.valid is True, result.error_count
    assert not [s for s in result.synthesized if s.field == "corner"]
    _assert_corner1_copes(etree.parse(str(out)).findall(f".//{{{NS}}}BracketParameters"))
    _, ir = _ir(out)
    for b in ir.brackets.values():
        assert b.feature_cope is None
        assert [c.corner for c in b.bracket_copes] == [1]


def test_catalogue_feature_cope_becomes_corner1_bracket_cope(coped_model, tmp_path):
    out = tmp_path / "catalogue.3docx"
    _, result = _write_catalogued(coped_model, out)
    assert result.valid is True, result.error_count
    tree = etree.parse(str(out))
    _assert_corner1_copes(tree.findall(f".//{{{NS}}}CatalogueBracketParameters")
                          + tree.findall(f".//{{{NS}}}BracketParameters"))


def _write_catalogued(model: Path, out: Path):
    session = open_conversion(model, target="3.3.0rc1")
    report = build_bracket_catalogue(session.ir)
    return report, session.write(out)


def test_catalogue_conversion_is_valid_and_round_trips(model, tmp_path):
    out = tmp_path / "catalogue.3docx"
    report, result = _write_catalogued(model, out)
    assert result.valid is True, result.error_count
    assert result.overlaid >= len(CATALOGUED)
    assert [e.instances for e in report.entries] == [("BKA1", "BKA2"), ("BKB1",)]
    assert [(s.id, s.reason) for s in report.skipped] == [(NON_ORTHOGONAL, "non_orthogonal")]
    assert validate_schema(out).valid
    _, ir = _ir(out)
    assert list(ir.bracket_catalogue.brackets) == ["cbkt_1", "cbkt_2"]
    for bid in CATALOGUED:
        b = ir.brackets[bid]
        assert b.parameters_from_catalogue is True
        assert b.transformation is not None
        assert [s.position for s in b.supports] == [1, 2, 3]
    assert ir.brackets["BKA2"].catalogue_bracket_ref.local_ref == "cbkt_1"
    assert ir.brackets["BKB1"].arm_length_u == Quantity(400.0, "u2")
    assert ir.brackets[NON_ORTHOGONAL].catalogue_bracket_ref is None
    assert ir.brackets[NON_ORTHOGONAL].origin is not None


def test_catalogue_instances_use_branch_two_element_order(model, tmp_path):
    out = tmp_path / "catalogue.3docx"
    _write_catalogued(model, out)
    tree = etree.parse(str(out))
    bracket = tree.find(f".//{{{NS}}}Bracket[@id='BKA1']")
    assert [etree.QName(c).localname for c in bracket] == [
        "MassProperties", "CatalogueBracketRef", "Transformation", "PlateMaterial", "Offset",
        "OuterContour", "Support1Limit", "Support2Limit", "Support3Limit"]
    plain = tree.find(f".//{{{NS}}}Bracket[@id='{NON_ORTHOGONAL}']")
    assert plain.find(f"{{{NS}}}BracketParameters") is not None


def test_mixed_composite_contour_keeps_segment_order(model, tmp_path):
    # Line, CircumArc, Line: xsdata groups segments by type unless postprocessed.
    session = open_conversion(model, target="3.3.0rc1")
    build_bracket_catalogue(session.ir)
    entries = session.ir.bracket_catalogue.brackets
    p = [IrPoint3D(*xy, 0.0, "u2") for xy in ((0.0, 0.0), (300.0, 0.0), (0.0, 300.0))]
    mid = IrPoint3D(200.0, 200.0, 0.0, "u2")
    contour = IrCompositeCurve3D(curve_length=None, segments=[
        IrLine3D(curve_length=None, start=p[0], end=p[1]),
        IrCircumArc3D(curve_length=Quantity(450.0, "u2"), start=p[1], intermediate=mid,
                      end=p[2]),
        IrLine3D(curve_length=None, start=p[2], end=p[0])])
    entries["cbkt_1"] = dataclasses.replace(entries["cbkt_1"], outer_contour=contour)
    out = tmp_path / "mixed.3docx"
    assert session.write(out).valid is True
    assert validate_schema(out).valid
    tree = etree.parse(str(out))
    comp = tree.find(f".//{{{NS}}}CatalogueBracket[@id='cbkt_1']/{{{NS}}}OuterContour"
                     f"/{{{NS}}}CompositeCurve3D")
    assert [(etree.QName(c).localname, c.get("id")) for c in comp] == [
        ("CurveLength", None), ("Line3D", "cbkt_1_contour_1"),
        ("CircumArc3D", "cbkt_1_contour_2"), ("Line3D", "cbkt_1_contour_3")]
    # Re-parsed in document order, the segments chain end to start.
    ends = [(seg.find(f"{{{NS}}}StartPoint").get("coordinates"),
             seg.find(f"{{{NS}}}EndPoint").get("coordinates")) for seg in comp[1:]]
    assert [tuple(tuple(map(float, c.split()))[:2] for c in e) for e in ends] == [
        ((0.0, 0.0), (300.0, 0.0)), ((300.0, 0.0), (0.0, 300.0)), ((0.0, 300.0), (0.0, 0.0))]

def test_convert_one_shot_reports_the_catalogue(model, tmp_path):
    result = convert(model, tmp_path / "c.3docx", target="3.3.0rc1", bracket_catalogue=True)
    assert result.valid is True, result.error_count
    assert [e.instances for e in result.catalogue.entries] == [("BKA1", "BKA2"), ("BKB1",)]
    assert convert(model, tmp_path / "p.3docx", target="3.3.0rc1").catalogue is None


def test_catalogue_needs_a_33_target(model):
    session = open_conversion(model, target="3.2.0")
    with pytest.raises(ConversionError, match="3.3 target"):
        session.catalogue_brackets()


def test_catalogue_runs_once_per_session(model):
    session = open_conversion(model, target="3.3.0rc1")
    session.catalogue_brackets()
    with pytest.raises(ConversionError, match="already catalogued"):
        session.catalogue_brackets()

runner = CliRunner()


def test_cli_bracket_catalogue(model, tmp_path):
    out = tmp_path / "cli.3docx"
    result = runner.invoke(app, ["convert", str(model), "-o", str(out), "--target", "3.3.0rc1",
                                 "--bracket-catalogue", "--min-count", "2"])
    assert result.exit_code == 0, result.output
    assert "Bracket catalogue: 1 entries, 2 instances, 2 skipped" in result.output
    assert "skipped (below_min_count): 1" in result.output
    assert "skipped (non_orthogonal): 1" in result.output
    assert out.exists()


def test_cli_bracket_catalogue_with_320_target_exits_2(model, tmp_path):
    result = runner.invoke(app, ["convert", str(model), "-o", str(tmp_path / "x.3docx"),
                                 "--bracket-catalogue"])
    assert result.exit_code == 2
    assert not (tmp_path / "x.3docx").exists()


TC08 = Path(__file__).resolve().parents[1] / "models" / "TR02" / "TR02_TC08_nast.3docx"


@pytest.mark.skipif(not TC08.exists(), reason="acceptance model models/TR02/TR02_TC08_nast.3docx "
                                              "is not available (git-ignored)")
def test_tc08_acceptance(tmp_path):
    session = open_conversion(TC08, target="3.3.0rc1")
    counts = {c: len(getattr(session.ir, c)) for c in ("plates", "stiffeners", "panels",
                                                         "brackets")}
    report = session.catalogue_brackets()
    assert sorted(len(e.instances) for e in report.entries) == [1, 27, 28, 56]
    assert report.instance_count == 112 and report.skipped == []
    result = session.write(tmp_path / "tc08_330rc1.3docx")
    assert result.valid is True, result.error_count
    _, ir = _ir(tmp_path / "tc08_330rc1.3docx")
    assert {c: len(getattr(ir, c)) for c in counts} == counts
    assert len(ir.bracket_catalogue.brackets) == 4
    assert sum(b.catalogue_bracket_ref is not None for b in ir.brackets.values()) == 112
