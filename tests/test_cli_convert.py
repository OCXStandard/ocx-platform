"""CLI tests for `validator convert` (typer CliRunner)."""
from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from ocx_model_validator.cli import app
from typer.testing import CliRunner

convert_mod = importlib.import_module("ocx_model_core.convert")  # the package re-exports a convert() function

runner = CliRunner()
MODEL = Path(__file__).parent / "data" / "integrity" / "TR02_TC01_ai3dx.3docx"


@pytest.fixture()
def model(tmp_path: Path) -> Path:
    target = tmp_path / "model.3docx"
    target.write_bytes(MODEL.read_bytes())
    return target


@pytest.fixture()
def invalid(monkeypatch):
    monkeypatch.setattr(convert_mod, "validate_schema", lambda _p: SimpleNamespace(
        valid=False, error_count=1, errors=[SimpleNamespace(line=1, message="forced")]))


def test_default_output_name(model):
    result = runner.invoke(app, ["convert", str(model)])
    assert result.exit_code == 0, result.output
    assert (model.parent / "model_v320.3docx").exists()


def test_explicit_output(model, tmp_path):
    out = tmp_path / "upgraded.3docx"
    result = runner.invoke(app, ["convert", str(model), "-o", str(out), "--target", "3.2.0"])
    assert result.exit_code == 0, result.output
    assert out.exists()


def test_invalid_output_exits_1_and_is_not_written(model, invalid):
    result = runner.invoke(app, ["convert", str(model)])
    assert result.exit_code == 1
    assert not (model.parent / "model_v320.3docx").exists()


def test_force_keeps_invalid_output(model, invalid):
    result = runner.invoke(app, ["convert", str(model), "--force"])
    assert result.exit_code == 1
    assert (model.parent / "model_v320.3docx").exists()


def test_unsupported_version_exits_2(tmp_path):
    src = tmp_path / "legacy.3docx"
    src.write_text('<ocxXML xmlns="http://data.dnvgl.com/Schemas/ocxXMLSchema" '
                   'schemaVersion="2.8.6"/>', encoding="utf-8")
    assert runner.invoke(app, ["convert", str(src)]).exit_code == 2


def test_unwritable_output_exits_3(model, tmp_path):
    out = tmp_path / "missing-dir" / "out.3docx"
    assert runner.invoke(app, ["convert", str(model), "-o", str(out)]).exit_code == 3


FILL_MODEL = Path(__file__).parent / "data" / "fill" / "tr02_tc03_nast.3docx"


@pytest.fixture()
def bulb_model(tmp_path: Path) -> Path:
    target = tmp_path / "bulb.3docx"
    target.write_bytes(FILL_MODEL.read_bytes())
    return target


def test_fills_are_summarised(bulb_model):
    result = runner.invoke(app, ["convert", str(bulb_model)])
    assert result.exit_code == 0, result.output
    assert "2 filled" in result.output
    assert "Filled:" in result.output
    assert "hp-bulb-flat BulbFlat.bulb_outer_radius: 1" in result.output
    assert "r=7.950 mm" in result.output


def test_no_fill_all(bulb_model):
    result = runner.invoke(app, ["convert", str(bulb_model), "--no-fill", "all"])
    assert result.exit_code == 0, result.output
    assert "0 filled" in result.output
    assert "Filled:" not in result.output


def test_no_fill_by_name(bulb_model):
    result = runner.invoke(app, ["convert", str(bulb_model), "--no-fill", "hp-bulb-flat"])
    assert result.exit_code == 0, result.output
    assert "0 filled" in result.output


def test_no_fill_unknown_name_exits_2(bulb_model):
    result = runner.invoke(app, ["convert", str(bulb_model), "--no-fill", "nope"])
    assert result.exit_code == 2
    assert "No such option" not in result.output
    assert not (bulb_model.parent / "bulb_v320.3docx").exists()