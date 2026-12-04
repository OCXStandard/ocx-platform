"""Built-in hp-bulb-flat filler and the HP radius estimator."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from ocx_model_core.upgrade.engine import binding_module
from ocx_model_core.upgrade.fillers.api import FillContext
from ocx_model_core.upgrade.fillers.hp_bulb_flat import (
    HpBulbFlatFiller,
    catalogue_c,
    estimate_radius_mm,
)
from ocx_model_core.upgrade.fillers.units import UnitHelper

# docs/superpowers/Holland_profiles_with_r_estimator.xlsx, sheet "HP Profiles": (b, t, c, r) mm
HP_PROFILES = [
    (80, 5, 14, 4), (80, 6, 14, 4), (100, 7, 15.5, 4.5), (100, 8, 15.5, 4.5),
    (120, 6, 17, 5), (120, 7, 17, 5), (120, 8, 17, 5), (140, 7, 19, 5.5),
    (140, 8, 19, 5.5), (140, 10, 19, 5.5), (160, 7, 22, 6), (160, 8, 22, 6),
    (160, 9, 22, 6), (160, 11, 22, 6), (180, 8, 25, 7), (180, 9, 25, 7),
    (180, 10, 25, 7), (180, 11, 25, 7), (200, 9, 28, 8), (200, 10, 28, 8),
    (200, 11, 28, 8), (200, 12, 28, 8), (220, 10, 31, 9), (220, 11, 31, 9),
    (220, 12, 31, 9), (240, 10, 34, 10), (240, 11, 34, 10), (240, 12, 34, 10),
    (260, 10, 37, 11), (260, 11, 37, 11), (260, 12, 37, 11), (280, 11, 40, 12),
    (280, 12, 40, 12), (280, 13, 40, 12), (300, 11, 43, 13), (300, 12, 43, 13),
    (300, 13, 43, 13), (320, 12, 46, 14), (320, 13, 46, 14), (320, 14, 46, 14),
    (340, 12, 49, 15), (340, 13, 49, 15), (340, 14, 49, 15), (370, 13, 53.5, 16.5),
    (370, 14, 53.5, 16.5), (370, 15, 53.5, 16.5), (400, 14, 58, 18), (400, 15, 58, 18),
    (400, 16, 58, 18), (430, 14, 62.5, 19.5), (430, 15, 62.5, 19.5),
    (430, 17, 62.5, 19.5), (430, 19, 62.5, 19.5), (430, 20, 62.5, 19.5),
]

M = binding_module("3.2.0")


def _units(angle=("URad", "radian")):
    def unit(uid, root):
        eru = SimpleNamespace(unit=SimpleNamespace(value=root), prefix=None, power_numerator=1)
        return SimpleNamespace(id=uid, unit_name=[], unit_symbol=[], dimension_url=None,
                               root_units=SimpleNamespace(enumerated_root_unit=[eru]))
    units = [unit("Um", "meter")] + ([unit(*angle)] if angle else [])
    return UnitHelper.from_units_ml(SimpleNamespace(unit_set=SimpleNamespace(unit=units)))


def _ctx(units=None, width_m=0.03785, height_m=0.2, t_m=0.01,
         missing=("bulb_angle", "bulb_outer_radius")):
    values = {"height": M.Height(numericvalue=height_m, unit="Um"),
              "web_thickness": M.WebThickness(numericvalue=t_m, unit="Um")}
    if width_m is not None:
        values["flange_width"] = M.FlangeWidth(numericvalue=width_m, unit="Um")
    return FillContext(source=None, values=values, missing=missing, target_cls=M.BulbFlat,
                       path="OcxXml/BulbFlat", owner_id="nplcid7", source_version="3.1.0",
                       target_version="3.2.0", units=units or _units())


def test_estimator_reproduces_workbook_hp200x10():
    assert estimate_radius_mm(200, 28, 10) == pytest.approx(8.072334, abs=1e-6)


def test_estimator_residuals_within_workbook_max():
    worst = max(abs(estimate_radius_mm(b, c, t) - r) for b, t, c, r in HP_PROFILES)
    assert len(HP_PROFILES) == 54
    assert worst <= 0.31


@pytest.mark.parametrize("b, c", [(80, 14), (200, 28), (430, 62.5), (195, 28), (85, 14)])
def test_catalogue_c_nearest_b(b, c):
    assert catalogue_c(b) == c


def test_catalogue_c_tie_takes_smaller_b():
    assert catalogue_c(90) == 14  # equidistant from 80 and 100


def test_fills_angle_in_radians_and_radius_in_height_unit():
    res = HpBulbFlatFiller().fill(_ctx())
    angle, radius = res.values["bulb_angle"], res.values["bulb_outer_radius"]
    # compare by name: other suites' parses reload the binding module, so M's classes may be stale
    assert type(angle).__name__ == "BulbAngle"
    assert (angle.numericvalue, angle.unit) == (pytest.approx(math.radians(30)), "URad")
    assert type(radius).__name__ == "BulbOuterRadius"
    assert radius.unit == "Um"
    assert radius.numericvalue == pytest.approx(estimate_radius_mm(200, 27.85, 10) / 1000)
    assert radius.numericvalue == pytest.approx(0.0079501, abs=1e-7)
    assert res.notes["bulb_outer_radius"] == "r=7.950 mm from b=200, c=27.85, t=10 mm (HP estimator)"
    assert res.notes["bulb_angle"] == "30 deg (HP standard bulb angle)"
    assert res.warnings == []


def test_degree_only_document_gets_30():
    res = HpBulbFlatFiller().fill(_ctx(units=_units(angle=("u_degrees", "arc_degree"))))
    assert (res.values["bulb_angle"].numericvalue, res.values["bulb_angle"].unit) == (30.0, "u_degrees")


def test_no_angle_unit_uses_urad_and_flags_it():
    units = _units(angle=None)
    res = HpBulbFlatFiller().fill(_ctx(units=units))
    assert res.values["bulb_angle"].unit == "URad"
    assert units.needs_radian is True


def test_no_width_takes_catalogue_c():
    res = HpBulbFlatFiller().fill(_ctx(width_m=None))
    assert res.values["bulb_outer_radius"].numericvalue == pytest.approx(
        estimate_radius_mm(200, 28, 10) / 1000)
    assert "c from catalogue (no width)" in res.notes["bulb_outer_radius"]


def test_width_field_preferred_over_flange_width():
    ctx = _ctx(width_m=None)
    values = dict(ctx.values, width=SimpleNamespace(numericvalue=0.03785, unit="Um"))
    ctx = FillContext(**{**ctx.__dict__, "values": values})
    res = HpBulbFlatFiller().fill(ctx)
    assert res.values["bulb_outer_radius"].numericvalue == pytest.approx(0.0079501, abs=1e-7)


def test_out_of_range_still_estimates_and_warns():
    # b=450, c=86-22=64, t=22 -> r≈18.84 mm, all three outside the fitted range
    res = HpBulbFlatFiller().fill(_ctx(height_m=0.45, width_m=0.086, t_m=0.022))
    assert res.values["bulb_outer_radius"].numericvalue == pytest.approx(0.018836, abs=1e-5)
    assert any("outside" in w and "b=450" in w and "t=22" in w for w in res.warnings)


def test_non_positive_radius_is_not_filled():
    res = HpBulbFlatFiller().fill(_ctx(height_m=0.08, width_m=0.0051, t_m=0.005))
    assert "bulb_outer_radius" not in res.values
    assert any("r=" in w and "<= 0" in w for w in res.warnings)


def test_only_missing_fields_are_returned():
    res = HpBulbFlatFiller().fill(_ctx(missing=("bulb_outer_radius",)))
    assert set(res.values) == {"bulb_outer_radius"}


def test_missing_inputs_return_empty_result():
    ctx = _ctx()
    ctx = FillContext(**{**ctx.__dict__, "values": {"height": ctx.values["height"]}})
    assert HpBulbFlatFiller().fill(ctx).values == {}


def test_unreadable_radius_input_keeps_angle():
    ctx = _ctx()
    values = dict(ctx.values, height=M.Height(numericvalue=0.2, unit="Uxx"))
    ctx = FillContext(**{**ctx.__dict__, "values": values})
    res = HpBulbFlatFiller().fill(ctx)
    assert "bulb_angle" in res.values
    assert "bulb_outer_radius" not in res.values
    assert any("BulbOuterRadius" in w for w in res.warnings)
