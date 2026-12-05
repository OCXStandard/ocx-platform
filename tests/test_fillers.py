"""Filler plugin API: UnitHelper, FillContext, discovery."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.engine import binding_module
from ocx_model_core.upgrade.fillers import registry
from ocx_model_core.upgrade.fillers.api import FillContext
from ocx_model_core.upgrade.fillers.units import RADIAN_ID, UnitHelper, declare_radian


def _unit(uid, root, factor_prefix=None):
    """A duck-typed UnitsML Unit with a single enumerated root unit."""
    eru = SimpleNamespace(unit=SimpleNamespace(value=root), prefix=factor_prefix,
                          power_numerator=1)
    return SimpleNamespace(id=uid, unit_name=[SimpleNamespace(value=uid)],
                           unit_symbol=[SimpleNamespace(type_value=uid)],
                           dimension_url=None,
                           root_units=SimpleNamespace(enumerated_root_unit=[eru]))


def _units_ml(*units):
    return SimpleNamespace(unit_set=SimpleNamespace(unit=list(units)))


def test_unit_helper_converts_to_and_from_si():
    units = UnitHelper.from_units_ml(_units_ml(_unit("Um", "meter")))
    assert units.to_si(0.2, "Um") == pytest.approx(0.2)
    assert units.from_si(0.2, "Um") == pytest.approx(0.2)


def test_unit_helper_unknown_unit_raises():
    with pytest.raises(KeyError):
        UnitHelper.from_units_ml(None).to_si(1.0, "Ufoo")


def test_angle_unit_prefers_radian():
    units = UnitHelper.from_units_ml(_units_ml(
        _unit("Um", "meter"), _unit("u_degrees", "arc_degree"), _unit("u_rad", "radian")))
    assert units.angle_unit() == "u_rad"
    assert not units.is_degree("u_rad")
    assert units.needs_radian is False


def test_angle_unit_falls_back_to_degree():
    units = UnitHelper.from_units_ml(_units_ml(_unit("u_degrees", "arc_degree")))
    assert units.angle_unit() == "u_degrees"
    assert units.is_degree("u_degrees")


def test_angle_unit_invents_radian_when_none_declared():
    units = UnitHelper.from_units_ml(_units_ml(_unit("Um", "meter")))
    assert units.angle_unit() == RADIAN_ID == "URad"
    assert units.needs_radian is True


def test_declare_radian_adds_unit_once():
    m = binding_module("3.2.0")
    root = m.OcxXml(header=None, class_catalogue=None,
                    units_ml=m.UnitsMl(unit_set=m.UnitSet(unit=[])))
    declare_radian(root, m)
    declare_radian(root, m)
    units = root.units_ml.unit_set.unit
    assert [u.id for u in units] == ["URad"]
    eru = units[0].root_units.enumerated_root_unit[0]
    assert eru.unit == m.EnumeratedRootUnitTypeUnit.RADIAN


def test_declare_radian_creates_units_ml():
    m = binding_module("3.2.0")
    root = m.OcxXml(header=None, class_catalogue=None, units_ml=None)
    declare_radian(root, m)
    assert [u.id for u in root.units_ml.unit_set.unit] == ["URad"]


def test_fill_context_quantity_builds_target_binding():
    m = binding_module("3.2.0")
    ctx = FillContext(source=None, values={}, missing=("bulb_angle",),
                      target_cls=m.BulbFlat, path="p", owner_id=None,
                      source_version="3.1.0", target_version="3.2.0",
                      units=UnitHelper.from_units_ml(None))
    q = ctx.quantity("bulb_angle", math.pi / 6, "URad")
    assert isinstance(q, m.BulbAngle)
    assert (q.numericvalue, q.unit) == (pytest.approx(math.pi / 6), "URad")


class _Fake:
    def __init__(self, name):
        self.name, self.targets = name, ("BulbFlatT",)

    def fill(self, ctx):
        raise NotImplementedError


class _EP:
    def __init__(self, name, obj=None, error=None):
        self.name, self._obj, self._error = name, obj, error

    def load(self):
        if self._error:
            raise self._error
        return self._obj


@pytest.fixture()
def eps(monkeypatch):
    found: list[_EP] = []
    monkeypatch.setattr(registry, "entry_points",
                        lambda group: found if group == registry.ENTRY_POINT_GROUP else [])
    return found


def test_builtins_are_loaded_by_default(eps):
    assert [f.name for f in registry.load_fillers()] == ["hp-bulb-flat", "point-on-surface"]


def test_entry_point_instance_and_factory_are_loaded(eps):
    eps += [_EP("a", _Fake("plugin-a")), _EP("b", lambda: _Fake("plugin-b"))]
    assert [f.name for f in registry.load_fillers()] == [
        "hp-bulb-flat", "point-on-surface", "plugin-a", "plugin-b"]


def test_duplicate_name_first_wins(eps):
    eps.append(_EP("dup", _Fake("hp-bulb-flat")))
    fillers = registry.load_fillers()
    assert len(fillers) == 2 and type(fillers[0]).__name__ == "HpBulbFlatFiller"


def test_broken_or_invalid_entry_points_are_skipped(eps):
    eps += [_EP("x", error=ImportError("boom")), _EP("y", object())]
    assert [f.name for f in registry.load_fillers()] == ["hp-bulb-flat", "point-on-surface"]


def test_disable_by_name_and_all(eps):
    eps.append(_EP("a", _Fake("plugin-a")))
    assert [f.name for f in registry.load_fillers({"hp-bulb-flat", "point-on-surface"})] == [
        "plugin-a"]
    assert registry.load_fillers({"all"}) == []


def test_unknown_disabled_name_raises(eps):
    with pytest.raises(ConversionError, match="unknown filler 'nope'.*hp-bulb-flat"):
        registry.load_fillers({"nope"})