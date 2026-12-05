"""Unit lookup for fillers: unit ids of the source document → SI, angle units."""
from __future__ import annotations

import types
from collections.abc import Mapping
from typing import Any

from ocx_model_core.model.units import build_unit_registry

RADIAN_ID = "URad"
_ANGLE_ROOTS = ("radian", "arc_degree")


def _root_names(raw_unit: Any) -> tuple[str, ...]:
    """Names of the enumerated root units of a single-root, unprefixed unit."""
    roots = getattr(getattr(raw_unit, "root_units", None), "enumerated_root_unit", None) or []
    if len(roots) != 1 or getattr(roots[0], "prefix", None) is not None:
        return ()
    if (getattr(roots[0], "power_numerator", 1) or 1) != 1:
        return ()
    unit = roots[0].unit
    return (str(getattr(unit, "value", unit)),)


class UnitHelper:
    """Unit ids declared by the source document, for value conversion.

    ``needs_radian`` becomes True when :meth:`angle_unit` had to return
    :data:`RADIAN_ID` because the document declares no angle unit; the
    caller must then declare it (see :func:`declare_radian`).
    """

    def __init__(self, factors: Mapping[str, float], roots: Mapping[str, tuple[str, ...]]):
        self._factors = dict(factors)
        self._roots = dict(roots)
        self.needs_radian = False

    @classmethod
    def from_units_ml(cls, units_ml: Any) -> UnitHelper:
        if units_ml is None:
            return cls({}, {})
        registry = build_unit_registry(units_ml)
        raw = getattr(getattr(units_ml, "unit_set", None), "unit", None) or []
        roots = {u.id: _root_names(u) for u in raw if getattr(u, "id", None)}
        return cls({uid: u.to_si_factor for uid, u in registry.items()}, roots)

    def to_si(self, value: float, unit_id: str) -> float:
        """*value* in *unit_id* → SI; ``KeyError`` for an undeclared unit."""
        return value * self._factors[unit_id]

    def from_si(self, value: float, unit_id: str) -> float:
        """SI *value* → *unit_id*; ``KeyError`` for an undeclared unit."""
        return value / self._factors[unit_id]

    def is_degree(self, unit_id: str) -> bool:
        return self._roots.get(unit_id) == ("arc_degree",)

    def angle_unit(self) -> str:
        """A declared radian unit, else a degree unit, else :data:`RADIAN_ID`."""
        for root in _ANGLE_ROOTS:
            for uid, names in self._roots.items():
                if names == (root,):
                    return uid
        self.needs_radian = True
        return RADIAN_ID


def declare_radian(root: Any, module: types.ModuleType) -> None:
    """Add the :data:`RADIAN_ID` unit to *root*'s UnitsML unit set (once).

    *module* is the target binding module. ``dimensionURL`` is optional and
    omitted.
    """
    unit = module.Unit(
        id=RADIAN_ID,
        unit_name=[module.UnitName(value="radian", lang="en-us")],
        unit_symbol=[module.UnitSymbol(type_value="rad", content=[])],
        root_units=module.RootUnits(enumerated_root_unit=[module.EnumeratedRootUnit(
            unit=module.EnumeratedRootUnitTypeUnit.RADIAN, power_numerator=1)]))
    if root.units_ml is None:
        root.units_ml = module.UnitsMl(unit_set=module.UnitSet(unit=[unit]))
    elif root.units_ml.unit_set is None:
        root.units_ml.unit_set = module.UnitSet(unit=[unit])
    elif all(u.id != RADIAN_ID for u in root.units_ml.unit_set.unit):
        root.units_ml.unit_set.unit.append(unit)
