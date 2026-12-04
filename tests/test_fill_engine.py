"""Upgrade engine: filler hook at the required-field pass."""
from __future__ import annotations

from pathlib import Path

import pytest
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.upgrade.engine import Upgrader
from ocx_model_core.upgrade.fillers.api import FillResult
from ocx_model_core.upgrade.fillers.units import UnitHelper

from tests.test_upgrade import make

FILL_MODEL = Path(__file__).parent / "data" / "fill" / "tr02_tc03_nast.3docx"


class _Filler:
    name = "fake"
    targets = ("BulbFlatT",)

    def __init__(self, values=None, error=None):
        self.values, self.error, self.calls = values or {}, error, []

    def fill(self, ctx):
        self.calls.append(ctx)
        if self.error:
            raise self.error
        return FillResult(
            values={k: ctx.quantity(k, v, "Um") for k, v in self.values.items()},
            notes={k: f"note {k}" for k in self.values})


def _bulb():
    return make("3.1.0", "BulbFlat", height=Quantity(0.2, "Um"),
                web_thickness=Quantity(0.01, "Um"), flange_width=Quantity(0.03785, "Um"))


def _upgrader(*fillers, target="3.2.0"):
    return Upgrader("3.1.0", target, fillers=fillers, units=UnitHelper.from_units_ml(None))


def test_filler_values_replace_placeholders_and_are_reported():
    up = _upgrader(_Filler({"bulb_angle": 0.5, "bulb_outer_radius": 0.008}))
    out = up.upgrade(_bulb())
    assert (out.bulb_angle.numericvalue, out.bulb_outer_radius.numericvalue) == (0.5, 0.008)
    assert {(f.cls, f.field, f.filler, f.note) for f in up.filled} == {
        ("BulbFlat", "bulb_angle", "fake", "note bulb_angle"),
        ("BulbFlat", "bulb_outer_radius", "fake", "note bulb_outer_radius")}
    assert not [s for s in up.synthesized if s.cls == "BulbFlat"]


def test_filler_sees_only_missing_required_fields():
    filler = _Filler()
    _upgrader(filler).upgrade(_bulb())
    (ctx,) = filler.calls
    assert ctx.missing == ("bulb_angle", "bulb_outer_radius")
    assert {"height", "web_thickness", "flange_width"} <= set(ctx.values)
    assert (ctx.source_version, ctx.target_version) == ("3.1.0", "3.2.0")


def test_values_for_fields_not_missing_are_ignored():
    up = _upgrader(_Filler({"height": 9.0, "bulb_angle": 0.5}))
    out = up.upgrade(_bulb())
    assert out.height.numericvalue == 0.2
    assert [f.field for f in up.filled] == ["bulb_angle"]
    assert [s.field for s in up.synthesized] == ["bulb_outer_radius"]


def test_raising_filler_falls_back_to_placeholder():
    up = _upgrader(_Filler(error=RuntimeError("boom")))
    out = up.upgrade(_bulb())
    assert out.bulb_angle.numericvalue == 0.0
    assert up.filled == []
    assert {s.field for s in up.synthesized} == {"bulb_angle", "bulb_outer_radius"}


def test_non_matching_filler_is_not_called():
    filler = _Filler()
    filler.targets = ("PlateT",)
    _upgrader(filler).upgrade(_bulb())
    assert filler.calls == []


def test_chained_hop_carries_fills_to_330rc1():
    up = _upgrader(_Filler({"bulb_angle": 0.5, "bulb_outer_radius": 0.008}), target="3.3.0rc1")
    out = up.upgrade(_bulb())
    assert out.bulb_angle.numericvalue == 0.5
    assert len(up.filled) == 2
    assert up._previous.filled == []


def test_units_default_from_root_units_ml():
    root = OcxParser().parse(str(FILL_MODEL))
    up = Upgrader("3.1.0", "3.2.0", fillers=())
    up.upgrade(root)
    assert isinstance(up.units, UnitHelper)
    assert up.units.angle_unit() == "URad"
    assert up.units.to_si(1.0, "Um") == pytest.approx(1.0)

class _RawFiller(_Filler):
    def __init__(self, result):
        super().__init__()
        self.result = result

    def fill(self, ctx):
        self.calls.append(ctx)
        return self.result(ctx) if callable(self.result) else self.result


@pytest.mark.parametrize("result", [
    None,
    {"bulb_angle": 0.5},
    FillResult(values=None),
    FillResult(values=[("bulb_angle", 0.5)]),
    lambda ctx: FillResult(values={"bulb_angle": ctx.quantity("bulb_angle", 0.5, "Um")},
                           notes=["note"]),
    FillResult(warnings=None),
], ids=["none", "dict", "values-none", "values-list", "notes-list", "warnings-none"])
def test_malformed_filler_result_falls_back_to_placeholder(result):
    up = _upgrader(_RawFiller(result))
    out = up.upgrade(_bulb())
    assert out.bulb_angle.numericvalue == 0.0
    assert up.filled == []
    assert {s.field for s in up.synthesized} == {"bulb_angle", "bulb_outer_radius"}


def test_mistyped_filler_values_fall_back_to_placeholder():
    def result(ctx):
        return FillResult(values={
            "bulb_angle": 0.5,
            "bulb_outer_radius": make("3.2.0", "BulbFlat", height=None),
        })

    up = _upgrader(_RawFiller(result))
    out = up.upgrade(_bulb())
    assert (out.bulb_angle.numericvalue, out.bulb_outer_radius.numericvalue) == (0.0, 0.0)
    assert up.filled == []
    assert {s.field for s in up.synthesized} == {"bulb_angle", "bulb_outer_radius"}


def test_well_typed_value_kept_beside_mistyped_one():
    def result(ctx):
        return FillResult(values={"bulb_angle": ctx.quantity("bulb_angle", 0.5, "Um"),
                                  "bulb_outer_radius": 0.008})

    up = _upgrader(_RawFiller(result))
    out = up.upgrade(_bulb())
    assert out.bulb_angle.numericvalue == 0.5
    assert [f.field for f in up.filled] == ["bulb_angle"]
    assert [s.field for s in up.synthesized if s.cls == "BulbFlat"] == ["bulb_outer_radius"]
