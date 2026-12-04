# Converter Fill Plugins Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the OCX converter fill new required target values with
pluggable "filler" functions. The first one is a built-in HP bulb-flat
filler for `BulbAngle` and `BulbOuterRadius`.

**Architecture:** A new package `ocx_model_core.upgrade.fillers`
contains:

- the plugin API (`api.py`);
- a unit helper (`units.py`);
- discovery through built-ins plus the `ocx_model_core.fillers` entry
  points (`registry.py`);
- the built-in `hp-bulb-flat` filler (`hp_bulb_flat.py`).

`Upgrader._dataclass` calls matching fillers for missing required fields
before it falls back to placeholders. `ConversionSession` loads the
fillers, reports `filled`, and declares a `URad` unit when one had to be
invented. The CLI gets `--no-fill`.

**Tech Stack:** Python 3.12, xsdata bindings (`ocx` package + draft
3.3.0rc1 binding), loguru, typer, pytest. Run everything with `uv`.

**Spec:** `docs/superpowers/specs/2026-12-04-converter-fill-plugins-design.md`

**Conventions (read first):**
- Work in the repo root on PowerShell. Tests run with
  `uv run pytest -q -p no:logging <selector>`; lint with
  `uv run ruff check packages tests`.
- Logging uses `from loguru import logger`; never `print`.
- Binding classes for OCX 3.2.0 are slotted, so never set new attributes
  on binding objects. Constructing new binding objects is fine.
- Commit messages end with the trailer
  `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`.
  `git add` explicit paths only, because the tree has unrelated untracked
  files.
- `models/` is git-ignored. Tests use files under `tests/data/` only.

## File structure

| File | Responsibility |
|---|---|
| Create `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py` | Re-export the public filler API + module docstring "Writing a filler" |
| Create `.../upgrade/fillers/api.py` | `FillContext`, `FillResult`, `FilledField`, `Filler` protocol |
| Create `.../upgrade/fillers/units.py` | `UnitHelper` (unit ids → SI, angle-unit choice), `declare_radian` |
| Create `.../upgrade/fillers/registry.py` | `ENTRY_POINT_GROUP`, `available_fillers`, `load_fillers` |
| Create `.../upgrade/fillers/hp_bulb_flat.py` | HP estimator, catalogue c, `HpBulbFlatFiller` |
| Modify `.../upgrade/engine.py` | Filler hook in `_dataclass`; `filled`; pass fillers/units through chained hops |
| Modify `.../upgrade/__init__.py` | Export `Filler`, `FillContext`, `FillResult`, `FilledField`, `UnitHelper`, `load_fillers`, `available_fillers` |
| Modify `.../convert.py` | `fillers` / `disable_fillers` args, `filled` on session + result, `declare_radian` |
| Modify `packages/ocx-model-validator/src/ocx_model_validator/cli.py` | `--no-fill`, "Filled" summary |
| Create `tests/data/fill/tr02_tc03_nast.3docx` | Copy of `models/TR02/TR02_TC03_nast.3docx` (3.1.0, one HP200x10 BulbFlat) |
| Create `tests/test_fill_hp_bulb_flat.py`, `tests/test_fillers.py`, `tests/test_fill_engine.py`, `tests/test_convert_fill.py` | Tests |
| Modify `tests/test_cli_convert.py` | CLI tests |
| Modify `packages/ocx-model-core/CHANGELOG.md`, `README.md`, `.github/copilot-instructions.md` | Docs |

---

### Task 0: Feature branch and test model

- [ ] **Step 1: Branch**

```powershell
git switch -c feat/converter-fill-plugins
```

- [ ] **Step 2: Vendor the test model**

```powershell
New-Item -ItemType Directory -Force tests/data/fill | Out-Null
Copy-Item models/TR02/TR02_TC03_nast.3docx tests/data/fill/tr02_tc03_nast.3docx
git add tests/data/fill/tr02_tc03_nast.3docx
git commit -m "test: vendor TR02_TC03_nast (HP200x10 bulb flat) for fill tests" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 1: Filler API types and UnitHelper

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py`
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/api.py`
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/units.py`
- Test: `tests/test_fillers.py`

- [ ] **Step 1: Write the failing tests** (`tests/test_fillers.py`)

```python
"""Filler plugin API: UnitHelper, FillContext, discovery."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from ocx_model_core.upgrade.engine import binding_module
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
    root = m.OcxXml(units_ml=m.UnitsMl(unit_set=m.UnitSet(unit=[])))
    declare_radian(root, m)
    declare_radian(root, m)
    units = root.units_ml.unit_set.unit
    assert [u.id for u in units] == ["URad"]
    eru = units[0].root_units.enumerated_root_unit[0]
    assert eru.unit == m.EnumeratedRootUnitTypeUnit.RADIAN


def test_declare_radian_creates_units_ml():
    m = binding_module("3.2.0")
    root = m.OcxXml()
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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_fillers.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_model_core.upgrade.fillers'`

- [ ] **Step 3: Implement**

`packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/units.py`:

```python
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
```

`packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/api.py`:

```python
"""Filler plugin API: the contract between the upgrade engine and fillers."""
from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from ocx_model_core.upgrade.fillers.units import UnitHelper


def _member(hint: Any) -> type:
    args = [a for a in typing.get_args(hint) if a is not type(None)]
    return args[0] if args else hint


@dataclass(frozen=True)
class FillContext:
    """What a filler sees for one target object.

    ``values`` holds the target field values already built (target binding
    objects, renamed to target field names); ``missing`` the required
    target fields still without a value.
    """
    source: Any
    values: Mapping[str, Any]
    missing: tuple[str, ...]
    target_cls: type
    path: str
    owner_id: str | None
    source_version: str
    target_version: str
    units: UnitHelper

    def quantity(self, field_name: str, value: float, unit: str) -> Any:
        """A target binding for *field_name* with ``numericvalue``/``unit`` set."""
        cls = _member(typing.get_type_hints(self.target_cls)[field_name])
        return cls(numericvalue=value, unit=unit)


@dataclass
class FillResult:
    """Values (target field → target binding value), notes and warnings."""
    values: dict[str, Any] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FilledField:
    """A target-required value supplied by a filler."""
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str
    value: str
    filler: str
    note: str
    warnings: tuple[str, ...] = ()


@runtime_checkable
class Filler(Protocol):
    """A plugin that supplies missing required target values."""
    name: str
    targets: tuple[str, ...]

    def fill(self, ctx: FillContext) -> FillResult: ...
```

`packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py`
(the guide is completed in Task 7):

```python
"""Converter fill plugins: supply new required target values."""
from ocx_model_core.upgrade.fillers.api import FillContext, FilledField, Filler, FillResult
from ocx_model_core.upgrade.fillers.units import UnitHelper

__all__ = ["FillContext", "FillResult", "FilledField", "Filler", "UnitHelper"]
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_fillers.py`
Expected: all PASS. If `OcxXml()` needs required args, construct it the
way `tests/test_upgrade.py::make` does (pass `None` for every field
without a default).

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/fillers tests/test_fillers.py
git commit -m "feat(upgrade): filler plugin API and unit helper" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: HP estimator and the `hp-bulb-flat` filler

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py`
- Test: `tests/test_fill_hp_bulb_flat.py`

- [ ] **Step 1: Write the failing tests** (`tests/test_fill_hp_bulb_flat.py`)

```python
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
    assert isinstance(angle, M.BulbAngle)
    assert (angle.numericvalue, angle.unit) == (pytest.approx(math.radians(30)), "URad")
    assert isinstance(radius, M.BulbOuterRadius)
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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_fill_hp_bulb_flat.py`
Expected: FAIL with `ModuleNotFoundError ... hp_bulb_flat`

- [ ] **Step 3: Implement**
  (`packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py`)

```python
"""Built-in ``hp-bulb-flat`` filler: BulbAngle and BulbOuterRadius of HP profiles.

OCX 3.2.0 made ``BulbFlat/BulbAngle`` and ``BulbFlat/BulbOuterRadius``
required; 3.0.x/3.1.0 models usually omit them. For Holland profiles (HP
bulb flats, UNE-EN 10067:1997) the bulb angle is 30° and the outer radius
r follows from the height b, the bulb width c and the web thickness t by
the quadratic response surface fitted in
``docs/superpowers/Holland_profiles_with_r_estimator.xlsx`` (sheet
"r Estimator", 54 catalogue profiles from the SUALSA technical sheet:
R² 0.99963, RMSE 0.094 mm, max |residual| 0.306 mm).

c is ``FlangeWidth`` (or ``Width``) minus ``WebThickness``; without a width
it is the catalogue c of the HP size with the nearest b. The estimate is
an engineering approximation, not a catalogue value. Check it before
using it for strength calculations.
"""
from __future__ import annotations

import math

from ocx_model_core.upgrade.fillers.api import FillContext, FillResult

ANGLE_DEG = 30.0

# r [mm] = I + b·B + c·C + t·T + b²·BB + c²·CC + t²·TT + bc·BC + bt·BT + ct·CT
_I = -0.15272999280553445
_B, _C, _T = -0.011774794892696843, 0.3910630391856966, -0.009493608918706665
_BB, _CC, _TT = -0.0020790543534541977, -0.0791210926710602, -0.007021158539162279
_BC, _BT, _CT = 0.025749480435316455, 0.0050090281828079316, -0.030695450266620287

# HP catalogue (b, c) in mm, UNE-EN 10067:1997.
CATALOGUE_C: tuple[tuple[float, float], ...] = (
    (80, 14.0), (100, 15.5), (120, 17.0), (140, 19.0), (160, 22.0), (180, 25.0),
    (200, 28.0), (220, 31.0), (240, 34.0), (260, 37.0), (280, 40.0), (300, 43.0),
    (320, 46.0), (340, 49.0), (370, 53.5), (400, 58.0), (430, 62.5))

RANGE = {"b": (80.0, 430.0), "c": (14.0, 62.5), "t": (5.0, 20.0)}


def estimate_radius_mm(b: float, c: float, t: float) -> float:
    """Estimated HP bulb outer radius r [mm] from b, c, t [mm]."""
    return (_I + _B * b + _C * c + _T * t + _BB * b * b + _CC * c * c + _TT * t * t
            + _BC * b * c + _BT * b * t + _CT * c * t)


def catalogue_c(b: float) -> float:
    """Catalogue bulb width c of the HP size with the nearest height (ties → smaller b)."""
    return min(CATALOGUE_C, key=lambda e: (abs(e[0] - b), e[0]))[1]


def _fmt(x: float) -> str:
    return f"{x:.4g}"


class HpBulbFlatFiller:
    """Fill a missing ``BulbAngle`` (30°) and ``BulbOuterRadius`` (estimator)."""

    name = "hp-bulb-flat"
    targets = ("BulbFlatT",)

    def fill(self, ctx: FillContext) -> FillResult:
        res = FillResult()
        height, web = ctx.values.get("height"), ctx.values.get("web_thickness")
        if height is None or web is None:
            return res
        units = ctx.units

        def mm(q) -> float:
            return units.to_si(q.numericvalue, q.unit) * 1000.0

        if "bulb_angle" in ctx.missing:
            unit = units.angle_unit()
            value = ANGLE_DEG if units.is_degree(unit) else math.radians(ANGLE_DEG)
            res.values["bulb_angle"] = ctx.quantity("bulb_angle", value, unit)
            res.notes["bulb_angle"] = f"{ANGLE_DEG:g} deg (HP standard bulb angle)"
        if "bulb_outer_radius" not in ctx.missing:
            return res
        b, t = mm(height), mm(web)
        width = ctx.values.get("width") or ctx.values.get("flange_width")
        if width is None:
            c, origin = catalogue_c(b), "; c from catalogue (no width)"
        else:
            c, origin = mm(width) - t, ""
        inputs = {"b": b, "c": c, "t": t}
        outside = [f"{k}={_fmt(v)}" for k, v in inputs.items()
                   if not RANGE[k][0] <= v <= RANGE[k][1]]
        if outside:
            res.warnings.append(
                f"{', '.join(outside)} mm outside the HP estimator range "
                "(b 80-430, c 14-62.5, t 5-20 mm)")
        r = estimate_radius_mm(b, c, t)
        if r <= 0:
            res.warnings.append(f"estimated r={r:.3f} mm <= 0; BulbOuterRadius not filled")
            return res
        res.values["bulb_outer_radius"] = ctx.quantity(
            "bulb_outer_radius", units.from_si(r / 1000.0, height.unit), height.unit)
        res.notes["bulb_outer_radius"] = (
            f"r={r:.3f} mm from b={_fmt(b)}, c={_fmt(c)}, t={_fmt(t)} mm (HP estimator){origin}")
        return res
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_fill_hp_bulb_flat.py`
Expected: all PASS. `_fmt` uses `:.4g`, so the float noise in
`0.03785*1000-10` prints as `27.85`. `test_non_positive_radius_is_not_filled`
uses b=80, c=0.1, t=5, where the estimate is r ≈ −12.39 mm.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py tests/test_fill_hp_bulb_flat.py
git commit -m "feat(upgrade): built-in hp-bulb-flat filler (HP radius estimator)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Discovery (`registry.py`)

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/registry.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py`
- Test: `tests/test_fillers.py` (append)

- [ ] **Step 1: Append failing tests** to `tests/test_fillers.py`

```python
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.fillers import registry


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


def test_builtin_hp_bulb_flat_is_loaded_by_default(eps):
    assert [f.name for f in registry.load_fillers()] == ["hp-bulb-flat"]


def test_entry_point_instance_and_factory_are_loaded(eps):
    eps += [_EP("a", _Fake("plugin-a")), _EP("b", lambda: _Fake("plugin-b"))]
    assert [f.name for f in registry.load_fillers()] == ["hp-bulb-flat", "plugin-a", "plugin-b"]


def test_duplicate_name_first_wins(eps):
    eps.append(_EP("dup", _Fake("hp-bulb-flat")))
    fillers = registry.load_fillers()
    assert len(fillers) == 1 and type(fillers[0]).__name__ == "HpBulbFlatFiller"


def test_broken_or_invalid_entry_points_are_skipped(eps):
    eps += [_EP("x", error=ImportError("boom")), _EP("y", object())]
    assert [f.name for f in registry.load_fillers()] == ["hp-bulb-flat"]


def test_disable_by_name_and_all(eps):
    eps.append(_EP("a", _Fake("plugin-a")))
    assert [f.name for f in registry.load_fillers({"hp-bulb-flat"})] == ["plugin-a"]
    assert registry.load_fillers({"all"}) == []


def test_unknown_disabled_name_raises(eps):
    with pytest.raises(ConversionError, match="unknown filler 'nope'.*hp-bulb-flat"):
        registry.load_fillers({"nope"})
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_fillers.py`
Expected: FAIL with `ImportError: cannot import name 'registry'`

- [ ] **Step 3: Implement**
  (`packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/registry.py`)

```python
"""Filler discovery: built-ins, then the ``ocx_model_core.fillers`` entry points."""
from __future__ import annotations

from collections.abc import Collection, Iterator
from importlib.metadata import entry_points
from typing import Any

from loguru import logger

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.fillers.api import Filler

ENTRY_POINT_GROUP = "ocx_model_core.fillers"


def _builtin() -> list[Filler]:
    from ocx_model_core.upgrade.fillers.hp_bulb_flat import HpBulbFlatFiller
    return [HpBulbFlatFiller()]


def _is_filler(obj: Any) -> bool:
    return (isinstance(getattr(obj, "name", None), str)
            and isinstance(getattr(obj, "targets", None), tuple)
            and callable(getattr(obj, "fill", None)))


def _plugins() -> Iterator[Filler]:
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        try:
            obj = ep.load()
            if isinstance(obj, type) or (callable(obj) and not _is_filler(obj)):
                obj = obj()
        except Exception as exc:  # a broken plugin never breaks conversion
            logger.warning("Cannot load filler entry point {!r}: {}", ep.name, exc)
            continue
        if not _is_filler(obj):
            logger.warning("Entry point {!r} is not a filler (needs name, targets, fill)",
                           ep.name)
            continue
        yield obj


def available_fillers() -> list[Filler]:
    """All discovered fillers, built-ins first; a duplicate name keeps the first."""
    out: dict[str, Filler] = {}
    for filler in [*_builtin(), *_plugins()]:
        if filler.name in out:
            logger.warning("Duplicate filler name {!r} ignored", filler.name)
            continue
        out[filler.name] = filler
    return list(out.values())


def load_fillers(disabled: Collection[str] = ()) -> list[Filler]:
    """Discovered fillers minus *disabled* names (``"all"`` disables every filler).

    An unknown name in *disabled* raises :class:`ConversionError`.
    """
    fillers = available_fillers()
    names = [f.name for f in fillers]
    unknown = sorted(set(disabled) - set(names) - {"all"})
    if unknown:
        raise ConversionError(
            f"unknown filler {', '.join(map(repr, unknown))}; "
            f"available: {', '.join(names) or 'none'}")
    if "all" in disabled:
        return []
    return [f for f in fillers if f.name not in disabled]
```

Update `fillers/__init__.py` to also export the registry:

```python
"""Converter fill plugins: supply new required target values."""
from ocx_model_core.upgrade.fillers.api import FillContext, FilledField, Filler, FillResult
from ocx_model_core.upgrade.fillers.registry import (
    ENTRY_POINT_GROUP,
    available_fillers,
    load_fillers,
)
from ocx_model_core.upgrade.fillers.units import UnitHelper

__all__ = ["ENTRY_POINT_GROUP", "FillContext", "FillResult", "FilledField", "Filler",
           "UnitHelper", "available_fillers", "load_fillers"]
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_fillers.py tests/test_fill_hp_bulb_flat.py`
Expected: all PASS

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/fillers tests/test_fillers.py
git commit -m "feat(upgrade): discover fillers from built-ins and entry points" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: Engine hook

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py`
  (`Upgrader.__init__`, `upgrade`, required-field loop at the end of
  `_dataclass`, new `_run_fillers`)
- Test: `tests/test_fill_engine.py`

- [ ] **Step 1: Write the failing tests** (`tests/test_fill_engine.py`)

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_fill_engine.py`
Expected: FAIL with `TypeError: Upgrader.__init__() got an unexpected keyword argument 'fillers'`

- [ ] **Step 3: Implement** in `engine.py`

Imports (add):

```python
from collections.abc import Sequence
from types import MappingProxyType

from ocx_model_core.upgrade.fillers.api import FillContext, FilledField, Filler
from ocx_model_core.upgrade.fillers.units import UnitHelper
```

(`types` is already imported as a module, so import
`MappingProxyType` by name as shown. Do not shadow `types`.)

Replace `__init__` header and body start:

```python
    def __init__(self, source_version: str, target_version: str = TARGET_VERSION,
                 fillers: Sequence[Filler] = (), units: UnitHelper | None = None):
        self.source_version = source_version
        self.target_version = target_version
        self.same = source_version == target_version
        self.fillers: tuple[Filler, ...] = tuple(fillers)
        self.units = units
        self.dropped: list[DroppedField] = []
        self.synthesized: list[SynthesizedField] = []
        self.filled: list[FilledField] = []
        # A chained target (3.3.0rc1) is reached via its predecessor (3.2.0).
        self._previous: Upgrader | None = None
        if self.same:
            return
        via = CHAINED_TARGETS.get(target_version)
        if via is not None and source_version != via:
            self._previous = Upgrader(source_version, via, fillers=self.fillers)
            source_version = via
        self.hop_source = source_version
        ...  # rest unchanged
```

Replace `upgrade`:

```python
    def upgrade(self, obj: Any) -> Any:
        """Upgrade a binding object (root or any element); same version → unchanged."""
        if self.same:
            return obj
        if self.units is None:
            self.units = UnitHelper.from_units_ml(getattr(obj, "units_ml", None))
        if self._previous is not None:
            self._previous.units = self.units
            obj = self._previous.upgrade(obj)
            self.dropped[:0] = self._previous.dropped
            self.synthesized[:0] = self._previous.synthesized
            self.filled[:0] = self._previous.filled
            self._previous.dropped, self._previous.synthesized = [], []
            self._previous.filled = []
        out = self._value(obj, None, type(obj).__name__, (None, False))
        if hasattr(out, "schema_version"):
            out.schema_version = self.target_version
        return out
```

Replace the required-field loop at the end of `_dataclass` (the
`for f in dataclasses.fields(cls): if f.init and f.name not in kw and self._required(cls, f): ...`
block) with:

```python
        missing: list[str] = []
        for f in dataclasses.fields(cls):
            if f.init and f.name not in kw and self._required(cls, f):
                fill = next((self.rules.fills[(c.__name__, f.name)] for c in cls.__mro__
                             if (c.__name__, f.name) in self.rules.fills), None)
                if fill is not None:
                    kw[f.name] = fill
                    continue
                missing.append(f.name)
        if missing and self.fillers:
            self._run_fillers(obj, cls, kw, missing, path, here)
        for name in missing:
            if name in kw:
                continue
            kw[name] = self._synthesize(th[name], name, f"{path}/{name}")
            self.synthesized.append(SynthesizedField(path, here[0], here[1], cls.__name__, name))
```

Add the method (below `_synthesize`):

```python
    def _run_fillers(self, obj: Any, cls: type, kw: dict[str, Any], missing: list[str],
                     path: str, here: Owner) -> None:
        """Let matching fillers supply *missing* required fields into *kw*."""
        names = {c.__name__ for c in cls.__mro__}
        for filler in self.fillers:
            left = tuple(n for n in missing if n not in kw)
            if not left:
                return
            if names.isdisjoint(filler.targets):
                continue
            ctx = FillContext(obj, MappingProxyType(dict(kw)), left, cls, path, here[0],
                              self.hop_source, self.target_version, self.units)
            try:
                result = filler.fill(ctx)
            except Exception as exc:  # a plugin never fails a conversion
                logger.warning("Filler {} failed at {}: {}", filler.name, path, exc)
                continue
            for warning in result.warnings:
                logger.warning("Filler {} at {}: {}", filler.name, path, warning)
            for name, value in result.values.items():
                if name not in left or value is None:
                    logger.debug("Filler {}: {}.{} is not missing; value ignored",
                                 filler.name, cls.__name__, name)
                    continue
                kw[name] = value
                shown = (f"{value.numericvalue} {value.unit}"
                         if hasattr(value, "numericvalue") else str(value)[:200])
                self.filled.append(FilledField(
                    path, here[0], here[1], cls.__name__, name, shown, filler.name,
                    result.notes.get(name, ""), tuple(result.warnings)))
```

Also update the class docstring to say that fillers run before
placeholders:

```python
    """Copy a source binding tree into the target binding classes.

    Fields are copied by name; :mod:`rules` supplies renames, drops, enum
    value maps and required-field fills. Required target fields still
    missing are offered to the matching *fillers*
    (:mod:`ocx_model_core.upgrade.fillers`), then synthesized as
    placeholders. Any non-empty source field that is neither copied,
    renamed nor dropped raises :class:`ConversionError`.
    """
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_fill_engine.py tests/test_upgrade.py tests/test_fillers.py`
Expected: all PASS. If there is a circular import
(`engine` → `fillers.api` → `fillers.units` → `model.units`), check
that `fillers/__init__` importing `registry` does not import `engine`.
It must not.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py tests/test_fill_engine.py
git commit -m "feat(upgrade): run fillers for missing required fields before placeholders" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Conversion API (`convert.py`)

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/convert.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/__init__.py`
- Test: `tests/test_convert_fill.py`

- [ ] **Step 1: Write the failing tests** (`tests/test_convert_fill.py`)

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_convert_fill.py`
Expected: FAIL. `result.filled` does not exist, and `convert()` has no
`disable_fillers` argument.

- [ ] **Step 3: Implement** in `convert.py`

Imports:

```python
from collections.abc import Collection, Sequence

from ocx_model_core.upgrade.engine import DroppedField, SynthesizedField, Upgrader, binding_module
from ocx_model_core.upgrade.fillers import FilledField, Filler, load_fillers
from ocx_model_core.upgrade.fillers.units import declare_radian
```

`ConversionResult`: append `filled` as the **last** field, so callers
that pass `catalogue` positionally keep working:

```python
    catalogue: CatalogueReport | None = None  # set when brackets were catalogued
    filled: list[FilledField] = field(default_factory=list)
```

`ConversionSession.__init__`:

```python
    def __init__(self, src: str | Path, target: str = "latest",
                 fillers: Sequence[Filler] | None = None,
                 disable_fillers: Collection[str] = ()):
        if fillers is None:
            fillers = load_fillers(disable_fillers)
        self.source = Path(src)
        ...  # unchanged down to the upgrade
        upgrader = Upgrader(self.source_version, self.target_version, fillers=fillers)
        self.skeleton = upgrader.upgrade(root)
        self.dropped = list(upgrader.dropped)
        self.synthesized = list(upgrader.synthesized)
        self.filled = list(upgrader.filled)
        if upgrader.units is not None and upgrader.units.needs_radian:
            declare_radian(self.skeleton, binding_module(self.target_version))
        self._element_renames = upgrader.element_renames()
        self.catalogue: CatalogueReport | None = None
        logger.info("Opened {} ({} → {}): {} dropped, {} synthesized, {} filled", self.source,
                    self.source_version, self.target_version, len(self.dropped),
                    len(self.synthesized), len(self.filled))
```

`write(...)` return: pass `filled=list(self.filled)` as a keyword:

```python
        return ConversionResult(
            self.source_version, self.target_version, output, valid, error_count,
            self._stats.overlaid, self._stats.added, self._stats.removed,
            list(self.dropped), list(self.synthesized), self.catalogue,
            filled=list(self.filled))
```

`open_conversion` and `convert`:

```python
def open_conversion(src: str | Path, target: str = "latest",
                    fillers: Sequence[Filler] | None = None,
                    disable_fillers: Collection[str] = ()) -> ConversionSession:
    """Parse *src*, build its IR and upgrade its binding tree to *target*.

    *fillers* None loads all discovered fillers minus *disable_fillers*
    (``"all"`` disables every filler); an explicit sequence is used as given.
    """
    return ConversionSession(src, target, fillers=fillers, disable_fillers=disable_fillers)


def convert(src: str | Path, dst: str | Path, target: str = "latest",
            validate: bool = True, force: bool = False, bracket_catalogue: bool = False,
            catalogue_tol: float = 1e-6, min_count: int = 1,
            fillers: Sequence[Filler] | None = None,
            disable_fillers: Collection[str] = ()) -> ConversionResult:
    """Convert *src* to *target* and write it to *dst*.

    With *bracket_catalogue* identical brackets are first collected into a
    ``BracketCatalogue`` (needs an OCX 3.3 target). *fillers* /
    *disable_fillers* as in :func:`open_conversion`.
    """
    session = open_conversion(src, target, fillers=fillers, disable_fillers=disable_fillers)
    ...
```

`upgrade/__init__.py`:

```python
"""Binding → binding up-conversion of OCX 3.x models to the latest schema."""
from ocx_model_core.upgrade.fillers import (
    FillContext,
    FilledField,
    Filler,
    FillResult,
    UnitHelper,
    available_fillers,
    load_fillers,
)

__all__ = ["FillContext", "FillResult", "FilledField", "Filler", "UnitHelper",
           "available_fillers", "load_fillers"]
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_convert_fill.py tests/test_convert.py tests/test_convert_330rc1.py`
Expected: all PASS. If `test_missing_angle_unit_is_declared` fails
validation, check the order inside UnitSet in the output, which must be
`Unit*`. Also check that `restore_choice_order` did not move the new unit.
Debug with `validate_schema`, which prints the errors.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/convert.py packages/ocx-model-core/src/ocx_model_core/upgrade/__init__.py tests/test_convert_fill.py
git commit -m "feat(convert): fillers / disable_fillers and filled report in the conversion API" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: CLI `--no-fill` and the "Filled" summary

**Files:**
- Modify: `packages/ocx-model-validator/src/ocx_model_validator/cli.py`
  (`convert_cmd`, module docstring line 17)
- Test: `tests/test_cli_convert.py` (append)

- [ ] **Step 1: Append failing tests**

```python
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
```

Note: the error message from `load_fillers` goes through
`logger.error`. Loguru may write to the real stderr, outside
CliRunner's capture, so the test asserts only the exit code.

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_cli_convert.py`
Expected: the new tests FAIL with "No such option: --no-fill" and a
missing "filled" in the output.

- [ ] **Step 3: Implement** in `cli.py`

Add the option after `catalogue_tol`:

```python
    no_fill: list[str] | None = typer.Option(
        None, "--no-fill",
        help="Disable a filler by name (repeatable); 'all' disables every filler."),
```

In the body:

```python
        session = open_conversion(model, target, disable_fillers=no_fill or ())
```

The summary line and the block:

```python
    typer.echo(f"{model.name} {result.source_version} -> {result.target_version}: {status}; "
               f"{len(result.dropped)} dropped, {len(result.synthesized)} synthesized, "
               f"{len(result.filled)} filled")
    if result.filled:
        _echo_filled(result.filled)
```

The helper (next to `_echo_catalogue`):

```python
def _echo_filled(filled) -> None:
    """Print fills grouped by filler and field, with a sample note and all warnings."""
    groups: dict[tuple[str, str, str], list] = {}
    for f in filled:
        groups.setdefault((f.filler, f.cls, f.field), []).append(f)
    typer.echo("Filled:")
    for (filler, cls, fname), items in sorted(groups.items()):
        note = next((f.note for f in items if f.note), "")
        typer.echo(f"  {filler} {cls}.{fname}: {len(items)}" + (f"  (e.g. {note})" if note else ""))
    for warning in sorted({w for f in filled for w in f.warnings}):
        typer.echo(f"  warning: {warning}")
```

Update the usage line in the module docstring (line 17):

```
    validator convert MODEL.3docx [-o OUT.3docx] [--target VERSION] [--no-validate] [--force] [--no-fill NAME|all]...
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_cli_convert.py`
Expected: all PASS. Existing tests that assert the old summary line
exactly (`"... synthesized"` at the end of the line) need updating.
Search with `grep "synthesized" tests/test_cli_convert.py` and append
`, 0 filled` where a test matches the whole line.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-validator/src/ocx_model_validator/cli.py tests/test_cli_convert.py
git commit -m "feat(cli): validator convert --no-fill and a Filled summary" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 7: Docs, full suite, lint

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py` (docstring guide)
- Modify: `packages/ocx-model-core/CHANGELOG.md` (Unreleased → Added)
- Modify: `README.md` (CLI block, around line 231)
- Modify: `.github/copilot-instructions.md` (layout tree under `upgrade/`, CLI block)

- [ ] **Step 1: Filler guide docstring.** Replace the first line of
  `fillers/__init__.py` with:

```python
"""Converter fill plugins: supply new required target values.

When the target schema requires a field the source cannot carry, the
upgrade engine offers it to every *filler* whose ``targets`` name a class
in the target class's MRO (e.g. ``"BulbFlatT"``); only fields still
missing are filled, and anything a filler leaves out (or raises on) gets
the neutral placeholder, reported as ``synthesized``.

Writing a filler::

    from ocx_model_core.upgrade import FillContext, FillResult

    class MyFiller:
        name = "my-filler"                 # unique; used by --no-fill
        targets = ("BulbFlatT",)           # target binding class names

        def fill(self, ctx: FillContext) -> FillResult:
            res = FillResult()
            if "bulb_angle" in ctx.missing:
                unit = ctx.units.angle_unit()
                res.values["bulb_angle"] = ctx.quantity("bulb_angle", 0.5, unit)
                res.notes["bulb_angle"] = "why this value"
            return res

Register it in your package's ``pyproject.toml``::

    [project.entry-points."ocx_model_core.fillers"]
    my-filler = "my_pkg.fillers:MyFiller"

The entry point may name an instance or a zero-argument factory/class.
Read inputs from ``ctx.values`` (target bindings already converted), and
convert their units with ``ctx.units.to_si``/``from_si``. Built-in
fillers load first, and a duplicate name is ignored. Disable fillers with
``open_conversion(..., disable_fillers={"name"})`` or
``validator convert --no-fill name`` (``all`` disables every filler).
"""
```

- [ ] **Step 2: CHANGELOG** (`packages/ocx-model-core/CHANGELOG.md`). Add
  under `## Unreleased` → `### Added` at the top of the list:

```markdown
- Converter fill plugins (`ocx_model_core.upgrade.fillers`): required
  target fields that the source cannot carry are offered to *fillers*
  before the converter falls back to placeholders. Fillers are discovered
  from built-ins plus the `ocx_model_core.fillers` entry-point group.
  `open_conversion`/`convert` take `fillers=` / `disable_fillers=`, and
  `ConversionResult.filled` lists `FilledField`s. CLI:
  `validator convert --no-fill NAME|all` and a "Filled" summary.
  - The built-in `hp-bulb-flat` filler sets the BulbFlat `BulbAngle`
    (30°, in the document's angle unit; `URad` is declared when the
    document has none) and `BulbOuterRadius` (HP radius estimator from
    b, c = width − t, and t; R² 0.9996) when converting 3.0.x/3.1.0
    models to 3.2.0+.
```

- [ ] **Step 3: README** (`README.md`). After the `--bracket-catalogue`
  line (around line 232), add:

```
# required values new in the target (e.g. BulbFlat BulbAngle/BulbOuterRadius) are
# filled by plugins (built-in: hp-bulb-flat); disable with --no-fill NAME or --no-fill all
validator convert model.3docx --no-fill hp-bulb-flat
```

- [ ] **Step 4: copilot-instructions** (`.github/copilot-instructions.md`).
  In the layout tree, change the line
  `│   │       ├── upgrade/         ← rule-driven binding → binding upgrader (rules.py, engine.py)`
  to

```
│   │       ├── upgrade/         ← rule-driven binding → binding upgrader (rules.py, engine.py,
│   │       │                      fillers/ = plugins for new required values, entry points
│   │       │                      "ocx_model_core.fillers"; built-in hp-bulb-flat)
```

  In the CLI block, change the convert line to:

```
validator convert model.3docx [-o out.3docx] [--target 3.2.0] [--no-validate] [--force] [--no-fill NAME|all]
```

- [ ] **Step 5: Full suite and lint**

Run: `uv run ruff check packages tests`
Expected: `All checks passed!` (fix import order etc. if not)

Run: `uv run pytest -q -p no:logging` (about 3 min)
Expected: all pass (previous baseline: 1539 passed plus the 2 cope tests
and the new tests). Any failure in existing conversion tests that assert
BulbFlat placeholders (`grep -rn "bulb_angle\|BulbAngle" tests`) is
expected behaviour change. Update those assertions to the filled values,
or pass `disable_fillers={"all"}` where the test is about placeholders.

- [ ] **Step 6: Real-model smoke check** (not committed)

```powershell
uv run validator convert models/TR02/TR02_TC03_nast.3docx -o $env:TEMP/tc03_v320.3docx
uv run validator convert models/TR02/TR02_TC03_ae3d.3docx -o $env:TEMP/tc03_ae3d_v320.3docx
```

Expected: both valid, with a "Filled:" block listing hp-bulb-flat.

- [ ] **Step 7: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/__init__.py packages/ocx-model-core/CHANGELOG.md README.md .github/copilot-instructions.md
git commit -m "docs: converter fill plugins (guide, changelog, README, instructions)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```
