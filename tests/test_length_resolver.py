"""Pure-Python LengthResolver in ocx_model_core.model.units."""
from __future__ import annotations

import math

import pytest
from loguru import logger
from ocx_model_core.model.ir.base import IrUnit, Quantity
from ocx_model_core.model.units import LengthResolver


def _warnings(fn):
    records: list[str] = []
    sink = logger.add(lambda msg: records.append(msg.record["message"]), level="WARNING")
    try:
        result = fn()
    finally:
        logger.remove(sink)
    return result, records


def _unit(uid: str, factor: float, si: str) -> IrUnit:
    return IrUnit(id=uid, name=uid, symbol=uid, dimension_url=None, to_si_factor=factor,
                  si_symbol=si)


def test_qty_uses_fallback_factors_without_registry():
    assert LengthResolver(None).qty(Quantity(250.0, "Umm")) == pytest.approx(0.25)
    assert LengthResolver(None).qty(None) is None


def test_qty_prefers_registry_factor():
    registry = {"Ufoot": _unit("Ufoot", 0.3048, "m")}
    assert LengthResolver(registry).qty(Quantity(2.0, "Ufoot")) == pytest.approx(0.6096)


def test_angle_rad_from_degree_and_radian_ids():
    lr = LengthResolver(None)
    assert lr.angle_rad(Quantity(30.0, "Udeg")) == pytest.approx(math.radians(30))
    assert lr.angle_rad(Quantity(0.5, "URad")) == pytest.approx(0.5)
    assert lr.angle_rad(None) is None


def test_angle_rad_uses_registry_si_factor():
    registry = {"Ugon": _unit("Ugon", math.pi / 200, "rad")}
    assert LengthResolver(registry).angle_rad(Quantity(100.0, "Ugon")) == pytest.approx(
        math.pi / 2)


def test_unknown_angle_unit_is_degrees_and_warns_once():
    lr = LengthResolver(None)

    def two_calls():
        return lr.angle_rad(Quantity(90.0, "Ux")), lr.angle_rad(Quantity(90.0, "Ux"))

    (a, b), warnings = _warnings(two_calls)
    assert a == b == pytest.approx(math.pi / 2)
    assert sum("Ux" in w for w in warnings) == 1
