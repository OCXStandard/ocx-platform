# OCX Schema Upgrade (3.x → 3.2.0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Convert OCX 3.0.0 / 3.0.1 / 3.1.0 / 3.2.0 `.3docx` models losslessly to schema 3.2.0 via `open_conversion` / `convert` and a `validator convert` CLI command, with an editable IR in between.

**Architecture:** The source xsdata binding tree is upgraded field-by-field into the 3.2.0 bindings by a generic, rule-driven `Upgrader` (renames, reported drops, enum maps, reported placeholders for newly required fields) — this "skeleton" carries every non-owned element losslessly. The IR built from the source is the editable layer; a serializer overlays only the IR fields that differ from a baseline snapshot onto the skeleton (plus material/section additions and deletions). xsdata renders the XML, an lxml pass restores source order inside unbounded `xs:choice` groups, and the result is XSD-validated before it is moved into place.

**Tech Stack:** Python 3.12, xsdata dataclass bindings (`ocx.ocx_3x0`), lxml, loguru, Typer, pytest, uv workspace.

**Spec:** `docs/superpowers/specs/2026-11-26-ocx-schema-upgrade-design.md`

**Provenance:** every module below was prototyped and run before this plan was written: all 345 parseable 3.0.0/3.1.0 stubs upgrade; the five fixtures (3.0.0 full model, two 3.1.0, two native 3.2.0) pass success criteria 1–4 and idempotence; all tests in this plan pass against that code. Copy the code verbatim.

---

## Conventions for every task

- Run everything from the repo root `C:\PythonDev\ocx-platform` with `uv run …` (never pip).
- Logging: `from loguru import logger` only. Exceptions live in `ocx_model_core/exeptions.py` (the typo is intentional — do not rename).
- `pytest` excludes the `integration` marker by default (`-m "not integration and not browser"` in `addopts`); run integration tests with `-m integration`.
- Commit after each task with a `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>` trailer.

## File map

| File | Responsibility |
|---|---|
| `packages/ocx-model-core/src/ocx_model_core/exeptions.py` (modify) | add `ConversionError(ValueError)` |
| `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (modify) | legacy dimension names (HalfRoundBar Width, SuperElliptical Width/Height) |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/__init__.py` | package marker |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/rules.py` | per-source-version rename/drop tables, enum maps, required-field fills |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py` | `Upgrader`: generic binding → binding copy driven by `rules.py`; drop/synthesis reports |
| `packages/ocx-model-core/src/ocx_model_core/serializers/__init__.py` | package marker |
| `packages/ocx-model-core/src/ocx_model_core/serializers/base.py` | `IOcxSerializer` ABC, `OWNED_COLLECTIONS`, `OverlayStats` |
| `packages/ocx-model-core/src/ocx_model_core/serializers/fields.py` | IR value → binding value setters |
| `packages/ocx-model-core/src/ocx_model_core/serializers/mappers.py` | per-collection owned-field tables; minimal-write `apply_mapper` |
| `packages/ocx-model-core/src/ocx_model_core/serializers/v32_serializer.py` | `OcxV32Serializer`: index, overlay, add, delete |
| `packages/ocx-model-core/src/ocx_model_core/serializers/factory.py` | `get_serializer`, `latest_version` registry |
| `packages/ocx-model-core/src/ocx_model_core/serializers/order.py` | restore source order inside unbounded choice groups |
| `packages/ocx-model-core/src/ocx_model_core/convert.py` | public API: `ConversionSession`, `open_conversion`, `convert`, `ConversionResult` |
| `packages/ocx-model-core/src/ocx_model_core/__init__.py` (modify) | export the conversion API; version 0.7.0 |
| `packages/ocx-model-validator/src/ocx_model_validator/cli.py` (modify) | `validator convert` command |
| `tests/test_builder_cutby.py` (modify) | legacy dimension-name tests |
| `tests/test_upgrade.py` | Upgrader tests |
| `tests/test_serializers.py` | overlay / mapper tests |
| `tests/test_order.py` | order-restoration tests |
| `tests/test_convert.py` | public API tests |
| `tests/test_cli_convert.py` | CLI tests |
| `tests/test_convert_acceptance.py` | success criteria 1–4, idempotence, edits |
| `tests/data/convert/tr04_tc13_ai3dx.3docx`, `tests/data/convert/tr05_tc04a_mbrh.3docx` | native 3.2.0 fixtures (copied from the gitignored `models/`) |
| READMEs, CHANGELOGs, `.github/copilot-instructions.md`, `pyproject.toml`s | docs + version bumps |

---

### Task 1: Builder — legacy dimension names

OCX 3.0.x calls the HalfRoundBar diameter `Width`; OCX < 3.2.0 calls the SuperElliptical diameters `Width`/`Height`. The IR follows 3.2.0 shapes, so the builder must read the legacy names into `diameter` / `major_diameter` / `minor_diameter` — otherwise the IR of a converted model would differ from the IR of its source (criterion 2). `ocx_geometry.holes` reads only the diameters, so this also gives legacy super-elliptical holes geometry.

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_parametric_hole` ≈ line 898; `_build_section` HalfRoundBar branch ≈ line 1232)
- Test: `tests/test_builder_cutby.py` (append)

- [x] **Step 1: Write the failing tests** — append to the end of `tests/test_builder_cutby.py` (it already defines `NS`, `_b`, `_qty`, `_hole2d`):

```python
class HalfRoundBar(NS):
    pass


class TestLegacyDimensionNames:
    """OCX < 3.2.0 names: HalfRoundBar Width (3.0.x), SuperElliptical Width/Height."""

    def test_half_round_bar_width_is_the_diameter(self):
        section = _b()._build_section(
            HalfRoundBar(id="s1", width=_qty(50.0, "Umm"), height=_qty(25.0, "Umm")))
        assert (section.diameter.value, section.diameter.unit) == (50.0, "Umm")

    def test_half_round_bar_diameter_wins(self):
        section = _b()._build_section(
            HalfRoundBar(id="s1", diameter=_qty(60.0, "Umm"), width=_qty(50.0, "Umm")))
        assert section.diameter.value == 60.0

    def test_super_elliptical_width_height_are_the_diameters(self):
        hole = _b()._parametric_hole(_hole2d("h1", super_elliptical=NS(
            width=_qty(0.8), height=_qty(0.4), exponent=2.5)))
        assert (hole.major_diameter.value, hole.minor_diameter.value) == (0.8, 0.4)
        assert hole.width is None and hole.height is None

    def test_rectangular_hole_keeps_width_and_height(self):
        hole = _b()._parametric_hole(_hole2d("h1", rectangular_hole=NS(
            width=_qty(0.8), height=_qty(0.4))))
        assert (hole.width.value, hole.height.value) == (0.8, 0.4)
        assert hole.major_diameter is None
```

- [x] **Step 2: Run them to verify the new-behaviour tests fail**

Run: `uv run pytest tests/test_builder_cutby.py -k Legacy`
Expected: 2 failed (`test_half_round_bar_width_is_the_diameter`, `test_super_elliptical_width_height_are_the_diameters`), 2 passed.

- [x] **Step 3: Implement** — in `_parametric_hole`, replace the loop body after `if p is None: continue`:

```python
            if p is None:
                continue
            height = self._qty(getattr(p, "height", None))
            width = self._qty(getattr(p, "width", None))
            major = self._qty(getattr(p, "major_diameter", None))
            minor = self._qty(getattr(p, "minor_diameter", None))
            if attr == "super_elliptical":
                # OCX < 3.2.0 names the SuperElliptical diameters Width/Height.
                major, minor = major or width, minor or height
                width = height = None
            return IrParametricHole(
                variant=attr,
                height=height,
                width=width,
                radius=self._qty(getattr(p, "radius", None)),
                fillet_radius=self._qty(getattr(p, "fillet_radius", None)),
                diameter=self._qty(getattr(p, "diameter", None)),
                major_diameter=major,
                minor_diameter=minor,
                displacement=self._qty(getattr(p, "displacement", None)),
                exponent=_exponent(getattr(p, "exponent", None)))
```

and in `_build_section` replace the `HalfRoundBar` branch:

```python
        if stype == "HalfRoundBar":
            return IrHalfRoundSection(
                id=sid, name=name, guidref=guid, section_type=stype, catalogue_reference=catalogue_reference,
                # OCX 3.0.x names the HalfRoundBar diameter Width.
                diameter=self._qty(
                    getattr(data, "diameter", None) or getattr(data, "width", None)),
            )
```

- [x] **Step 4: Run the builder tests and the full suite**

Run: `uv run pytest tests/test_builder_cutby.py -k Legacy` → 4 passed.
Run: `uv run pytest -q` → all pass (verified: no existing test or integrity golden depends on the old values).

- [x] **Step 5: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_builder_cutby.py
git commit -m "fix(core): read legacy HalfRoundBar/SuperElliptical dimension names" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: Upgrade package — `ConversionError`, rules and `Upgrader`

`Upgrader(source_version)` copies a source binding tree into the 3.2.0 binding classes field by field. `rules.py` supplies renames (matched along the source class MRO, so a key on `ReferenceBaseT` covers every reference type), drops (reported, optionally silent when a predicate holds), enum value maps (approximate mappings are reported), and fields the 3.2.0 XSD requires but xsdata declares optional. Required target fields with no source value are filled with neutral placeholders (`[0,0,0]`, `0`, `False`, `""`, unit `"Um"`) and reported as `SynthesizedField`. Every report carries the id of the nearest id-bearing owner (`owner_is_self` when that object holds the field directly) — the acceptance test uses this to normalise IRs. Any non-empty source field that is neither copied, renamed nor dropped raises `ConversionError` (no silent loss); a value equal to the field's default is skipped. Non-GUID `GUIDRef` values are dropped (3.2.0 enforces the GUID pattern). Same source and target version → the object is returned unchanged.

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/exeptions.py`
- Create: `packages/ocx-model-core/src/ocx_model_core/upgrade/__init__.py`, `upgrade/rules.py`, `upgrade/engine.py`
- Test: `tests/test_upgrade.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_upgrade.py`:

```python
"""Upgrader: OCX 3.0.x/3.1.0 binding trees → 3.2.0 binding trees."""
from __future__ import annotations

import dataclasses
import enum
import typing
from pathlib import Path

import pytest

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.upgrade.engine import Upgrader, binding_module, hint_members
from ocx_model_core.upgrade.rules import ruleset

DATA = Path(__file__).parent / "data"
GUID = "a3d938c1-ec8d-4de6-9309-8bba79589d96"


def make(version: str, cls_name: str, **kw):
    """A *version* binding object; Quantity/str values become binding values."""
    cls = getattr(binding_module(version), cls_name)
    hints = typing.get_type_hints(cls)
    args = {f.name: None for f in dataclasses.fields(cls)
            if f.init and f.default is dataclasses.MISSING
            and f.default_factory is dataclasses.MISSING}
    for name, value in kw.items():
        member = hint_members(hints[name])[0]
        if isinstance(value, Quantity):
            value = member(numericvalue=value.value, unit=value.unit)
        elif isinstance(member, type) and issubclass(member, enum.Enum):
            value = member(value)
        args[name] = value
    return cls(**args)


def _stubs(version: str) -> list[Path]:
    folder = DATA / f"ocx_{version.replace('.', '')}_stubs"
    return [p for p in sorted(folder.glob("*.3docx")) if p.stat().st_size < 1_000_000]


@pytest.mark.parametrize("version", ["3.0.0", "3.1.0"])
def test_every_stub_upgrades(version):
    decl = DeclarationOfOcxImport(name="ocx", version=version)
    upgraded = 0
    for stub in _stubs(version):
        try:
            obj = OcxParser().parse_from_string(
                xml_str=stub.read_text(encoding="utf-8"), declaration=decl)
        except Exception:  # a few stubs are not parseable in isolation
            continue
        out = Upgrader(version).upgrade(obj)
        assert type(out).__module__ == "ocx.ocx_320.ocx_320", stub.name
        upgraded += 1
    assert upgraded > 100


def test_round_bar_height_renamed_to_diameter():
    out = Upgrader("3.1.0").upgrade(make("3.1.0", "RoundBar", height=Quantity(40.0, "Umm")))
    assert type(out).__name__ == "RoundBar"
    assert (out.diameter.numericvalue, out.diameter.unit) == (40.0, "Umm")


def test_plane_origin_renamed_to_point_on_surface():
    plane = make("3.1.0", "Plane3D", id="pl1")
    plane.origin = make("3.1.0", "Origin", coordinates=[1.0, 2.0, 3.0], unit="Um")
    out = Upgrader("3.1.0").upgrade(plane)
    assert out.point_on_surface.coordinates == [1.0, 2.0, 3.0]


def test_half_round_bar_width_becomes_diameter_and_half_height_is_silent():
    up = Upgrader("3.0.0")
    out = up.upgrade(make("3.0.0", "HalfRoundBar",
                          width=Quantity(50.0, "Umm"), height=Quantity(25.0, "Umm")))
    assert out.diameter.numericvalue == 50.0
    assert up.dropped == []


def test_half_round_bar_inconsistent_height_is_reported():
    up = Upgrader("3.0.0")
    up.upgrade(make("3.0.0", "HalfRoundBar",
                    width=Quantity(50.0, "Umm"), height=Quantity(30.0, "Umm")))
    assert [(d.cls, d.field) for d in up.dropped] == [("HalfRoundBar", "height")]


@pytest.mark.parametrize(("grade", "expected", "reported"), [
    ("A", "A", False), ("A36", "AH", False), ("E40", "EH", False), ("F32", None, True)])
def test_grade_map(grade, expected, reported):
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Material", id="m1", grade=grade))
    assert type(out).__name__ == "Steel"
    assert (out.grade.value if out.grade else None) == expected
    assert [d.field for d in up.dropped] == (["grade"] if reported else [])


@pytest.mark.parametrize(("purpose", "expected", "reported"), [
    ("Ballast", "ballast_tank", False), ("Fuel", "tank", True)])
def test_compartment_purpose_map(purpose, expected, reported):
    up = Upgrader("3.0.0")  # 3.1.0 already uses the 3.2.0 purpose values
    out = up.upgrade(make("3.0.0", "Compartment", id="c1", compartment_purpose=purpose))
    assert out.compartment_purpose.value == expected
    assert [d.owner_id for d in up.dropped] == (["c1"] if reported else [])


def test_non_guid_guidref_is_dropped_and_reported():
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Plate", id="p1", guidref="not-a-guid"))
    (drop,) = up.dropped
    assert (drop.owner_id, drop.owner_is_self, drop.field) == ("p1", True, "guidref")
    assert drop.reason == "GUIDRef is not a GUID"
    # Plate GUIDRef is required in 3.2.0: a reported placeholder replaces it.
    assert out.guidref == ""
    assert ("Plate", "guidref") in {(s.cls, s.field) for s in up.synthesized}


def test_guid_guidref_is_kept():
    up = Upgrader("3.1.0")
    assert up.upgrade(make("3.1.0", "Plate", id="p1", guidref=GUID)).guidref == GUID
    assert up.dropped == []


def test_required_field_is_synthesized_and_reported():
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Plane3D", id="pl1"))
    assert out.point_on_surface.coordinates == [0.0, 0.0, 0.0]
    assert out.point_on_surface.unit == "Um"
    assert ("Plane3D", "point_on_surface", "pl1") in {
        (s.cls, s.field, s.owner_id) for s in up.synthesized}


def test_web_stiffener_contour_bounds_is_dropped():
    ref = make("3.1.0", "WebStiffenerRef", local_ref="s1")
    ref.contour_bounds = make("3.1.0", "ContourBounds")
    up = Upgrader("3.1.0")
    up.upgrade(ref)
    assert [(d.cls, d.field) for d in up.dropped] == [("WebStiffenerRef", "contour_bounds")]


def test_unmapped_field_raises():
    ref = make("3.1.0", "WebStiffenerRef", local_ref="s1")
    ref.contour_bounds = make("3.1.0", "ContourBounds")
    up = Upgrader("3.1.0")
    up.rules = dataclasses.replace(up.rules, drops={})
    with pytest.raises(ConversionError, match="unmapped WebStiffenerRef.contour_bounds"):
        up.upgrade(ref)


def test_same_version_is_passthrough():
    obj = object()
    assert Upgrader("3.2.0").upgrade(obj) is obj


@pytest.mark.parametrize("version", ["2.8.6", "3.3.0"])
def test_unsupported_source_version_raises(version):
    with pytest.raises(ConversionError, match="unsupported source version"):
        ruleset(version)


def test_element_renames_per_family():
    r31 = Upgrader("3.1.0").element_renames()
    r30 = Upgrader("3.0.0").element_renames()
    assert r31[("RoundBar", "Height")] == "Diameter"
    assert r31[(None, "PhysicalProperties")] == "MassProperties"
    assert ("Occurrence", "HoleRef") not in r31
    assert r30[("Occurrence", "HoleRef")] == "HoleContourRef"
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_upgrade.py -q`
Expected: collection error — `ImportError: cannot import name 'ConversionError'`.

- [ ] **Step 3: Add the exception** — append to `packages/ocx-model-core/src/ocx_model_core/exeptions.py`:

```python


class ConversionError(ValueError):
    """Schema conversion failed (unsupported version, unmappable field, IR-only part)."""
```

- [ ] **Step 4: Create the package** — `packages/ocx-model-core/src/ocx_model_core/upgrade/__init__.py`:

```python
"""Binding → binding up-conversion of OCX 3.x models to the latest schema."""
```

- [ ] **Step 5: Create `upgrade/rules.py`**

```python
"""Per-source-version rule tables for upgrading OCX 3.x bindings to 3.2.0."""
from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ocx_model_core.exeptions import ConversionError

TARGET_VERSION = "3.2.0"

GUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


@dataclass(frozen=True)
class Drop:
    """A source field with no 3.2.0 home; dropped silently when *silent_if* holds."""
    reason: str
    silent_if: Callable[[Any], bool] | None = None


@dataclass(frozen=True)
class RuleSet:
    """Rename and drop rules, keyed ``(binding class name | None, field)``.

    Keys are matched along the source class MRO, so a key on a base type
    (``ReferenceBaseT``) covers every subclass.
    """
    source_version: str
    field_renames: Mapping[tuple[str | None, str], str]
    drops: Mapping[tuple[str, str], Drop] = field(default_factory=dict)


def _half_of_width(obj: Any) -> bool:
    h, w = getattr(obj, "height", None), getattr(obj, "width", None)
    return (h is not None and w is not None and h.unit == w.unit
            and abs(h.numericvalue - w.numericvalue / 2) < 1e-9)


_COMMON_RENAMES = {
    (None, "physical_properties"): "mass_properties",
    ("PhysicalPropertiesT", "dry_weight"): "moulded_dry_weight",
    ("PhysicalPropertiesT", "center_of_gravity"): "moulded_center_of_gravity",
    ("MaterialCatalogueT", "material"): "steel",
    ("Plane3DT", "origin"): "point_on_surface",
    ("UnboundedGeometryT", "grid_ref"): "unbounded_grid_ref",
    ("UnboundedGeometryT", "surface_ref"): "unbounded_surface_ref",
    ("OccurrenceT", "stiffener_ref"): "str_stiffener_ref",
    ("OccurrenceT", "seam_ref"): "str_seam_ref",
    ("OccurrenceT", "edge_reinforcement_ref"): "str_edge_reinforcement_ref",
    ("RoundBarT", "height"): "diameter",
    ("SuperEllipticalT", "width"): "major_diameter",
    ("SuperEllipticalT", "height"): "minor_diameter",
}
_V30X_RENAMES = {
    ("OccurrenceT", "hole_ref"): "hole_contour_ref",
    ("HalfRoundBarT", "width"): "diameter",
}
_GONE = "attribute removed in 3.2.0"
_HALF_ROUND = Drop("HalfRoundBar Height removed in 3.2.0 (Diameter = Width)", _half_of_width)

RULESETS: dict[str, RuleSet] = {
    "3.0.0": RuleSet("3.0.0", {**_COMMON_RENAMES, **_V30X_RENAMES}, {
        ("ReferenceBaseT", "name"): Drop("ref name " + _GONE),
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "position"): Drop("element removed in 3.2.0"),
        ("HalfRoundBarT", "height"): _HALF_ROUND,
    }),
    "3.0.1": RuleSet("3.0.1", {**_COMMON_RENAMES, **_V30X_RENAMES}, {
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "position"): Drop("element removed in 3.2.0"),
        ("HalfRoundBarT", "height"): _HALF_ROUND,
    }),
    "3.1.0": RuleSet("3.1.0", {
        **_COMMON_RENAMES, ("PlateCutByT", "outer_contour"): "inner_contour",
    }, {
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "contour_bounds"): Drop("element removed in 3.2.0"),
    }),
}

# Values without a target type hint (root elements) are retyped by name.
CLASS_RENAMES = {
    "Material": "Steel",
    "PhysicalProperties": "MassProperties",
    "DryWeight": "MouldedDryWeight",
    "CenterOfGravity": "MouldedCenterOfGravity",
}

# enum class name -> source value -> (target value | None, exact)
ENUM_MAPS: dict[str, dict[str, tuple[str | None, bool]]] = {
    "CompartmentPurposeValue": {
        "Cargo": ("cargo_compartment", True),
        "Ballast": ("ballast_tank", True),
        "Machinery": ("machinery_compartment", True),
        "Void": ("void", True),
        "Passageway": ("passageway", True),
        "Access": ("access_trunk", True),
        "Freshwater": ("tank", False),
        "Fuel": ("tank", False),
        "Lube": ("tank", False),
        "Other": ("user_defined", False),
        "Miscellaneous": ("user_defined", False),
    },
    "GradeValue": {
        "A": ("A", True), "B": ("B", True), "D": ("D", True),
        "A32": ("AH", True), "A36": ("AH", True), "A40": ("AH", True),
        "D32": ("DH", True), "D36": ("DH", True), "D40": ("DH", True),
        "E32": ("EH", True), "E36": ("EH", True), "E40": ("EH", True),
        "C": (None, False),
        "F32": (None, False), "F36": (None, False), "F40": (None, False),
    },
}

# Fields the 3.2.0 XSD requires but xsdata declares optional.
REQUIRED_FILL = frozenset({
    ("BoundedRefT", "contour_bounds"),
    ("BoundedRefT", "offset"),
    ("BoundedRefT", "offset_direction"),
    ("SurfaceT", "point_on_surface"),
    ("SurfaceT", "normal"),
})


def ruleset(source_version: str, target_version: str = TARGET_VERSION) -> RuleSet:
    """Rules upgrading *source_version* to *target_version*."""
    if target_version != TARGET_VERSION:
        raise ConversionError(f"unsupported target version {target_version!r}")
    try:
        return RULESETS[source_version]
    except KeyError:
        raise ConversionError(f"unsupported source version {source_version!r}") from None
```

- [ ] **Step 6: Create `upgrade/engine.py`**

```python
"""Generic binding → binding up-converter (OCX 3.x → 3.2.0)."""
from __future__ import annotations

import dataclasses
import enum
import importlib
import re
import types
import typing
from dataclasses import dataclass
from typing import Any
from xml.etree.ElementTree import QName

from loguru import logger
from xsdata.formats.dataclass.models.generics import AnyElement, DerivedElement

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.rules import (
    CLASS_RENAMES,
    ENUM_MAPS,
    GUID_RE,
    REQUIRED_FILL,
    TARGET_VERSION,
    Drop,
    ruleset,
)


@dataclass(frozen=True)
class DroppedField:
    """A source value with no (exact) home in the target schema.

    ``owner_id`` is the id of the nearest id-bearing binding object holding
    the field; ``owner_is_self`` is True when that object holds it directly.
    """
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str
    value: str
    reason: str


@dataclass(frozen=True)
class SynthesizedField:
    """A target-required value filled with a neutral placeholder."""
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str


def binding_module(version: str) -> types.ModuleType:
    """The versioned xsdata module, e.g. ``ocx.ocx_320.ocx_320``."""
    d = version.replace(".", "")
    return importlib.import_module(f"ocx.ocx_{d}.ocx_{d}")


def hint_members(hint: Any) -> list[Any]:
    """All non-None member types of *hint*, with ``list[...]`` unwrapped."""
    if hint is None or hint is type(None):
        return []
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        return [m for a in typing.get_args(hint) for m in hint_members(a)]
    if origin is list:
        return hint_members(typing.get_args(hint)[0])
    return [hint]


def _is_list(hint: Any) -> bool:
    origin = typing.get_origin(hint)
    if origin is list:
        return True
    if origin in (typing.Union, types.UnionType):
        return any(_is_list(a) for a in typing.get_args(hint))
    return False


def _no_default(f: dataclasses.Field) -> bool:
    return f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING


Owner = tuple[str | None, bool]


class Upgrader:
    """Copy a source binding tree into the target binding classes.

    Fields are copied by name; :mod:`rules` supplies renames, drops, enum
    value maps and required-field fills. Any non-empty source field that is
    neither copied, renamed nor dropped raises :class:`ConversionError`.
    """

    def __init__(self, source_version: str, target_version: str = TARGET_VERSION):
        self.source_version = source_version
        self.target_version = target_version
        self.same = source_version == target_version
        self.dropped: list[DroppedField] = []
        self.synthesized: list[SynthesizedField] = []
        if self.same:
            return
        self.rules = ruleset(source_version, target_version)
        self.src = binding_module(source_version)
        self.dst = binding_module(target_version)
        self._sns = self.src.OcxXml.Meta.namespace
        self._dns = self.dst.OcxXml.Meta.namespace
        self._hints: dict[type, dict[str, Any]] = {}

    # -- public -----------------------------------------------------------

    def upgrade(self, obj: Any) -> Any:
        """Upgrade a binding object (root or any element); same version → unchanged."""
        if self.same:
            return obj
        out = self._value(obj, None, type(obj).__name__, (None, False))
        if hasattr(out, "schema_version"):
            out.schema_version = self.target_version
        return out

    def element_renames(self) -> dict[tuple[str | None, str], str]:
        """``(parent XML name | None, source XML name) → target XML name``."""
        if self.same:
            return {}
        out: dict[tuple[str | None, str], str] = {}
        for (cname, fname), new in self.rules.field_renames.items():
            src = self._xml_name(self.src, cname, fname)
            dst = self._xml_name(self.dst, cname, new)
            if src and dst and src != dst:
                parent = cname.removesuffix("T") if cname else None
                out[(parent, src)] = dst
        return out

    # -- helpers ----------------------------------------------------------

    @staticmethod
    def _xml_name(module: types.ModuleType, cname: str | None, fname: str) -> str | None:
        classes = ([getattr(module, cname, None)] if cname else
                   [c for c in vars(module).values()
                    if isinstance(c, type) and dataclasses.is_dataclass(c)])
        for c in classes:
            if c is None:
                continue
            for f in dataclasses.fields(c):
                if f.name == fname:
                    return f.metadata.get("name")
        return None

    def _type_hints(self, cls: type) -> dict[str, Any]:
        if cls not in self._hints:
            self._hints[cls] = typing.get_type_hints(cls)
        return self._hints[cls]

    def _rename(self, cls: type, fname: str) -> str:
        renames = self.rules.field_renames
        for c in cls.__mro__:
            if (c.__name__, fname) in renames:
                return renames[(c.__name__, fname)]
        return renames.get((None, fname), fname)

    def _drop(self, cls: type, fname: str) -> Drop | None:
        for c in cls.__mro__:
            if (c.__name__, fname) in self.rules.drops:
                return self.rules.drops[(c.__name__, fname)]
        return None

    def _requalify(self, q: Any) -> Any:
        text = q.text if isinstance(q, QName) else q
        prefix = "{" + self._sns + "}"
        if isinstance(text, str) and text.startswith(prefix):
            return QName("{" + self._dns + "}" + text[len(prefix):])
        return q

    def _report_drop(self, path: str, owner: Owner, cls: str, fname: str,
                     value: Any, reason: str) -> None:
        rec = DroppedField(path, owner[0], owner[1], cls, fname, str(value)[:200], reason)
        logger.warning("Dropped {}.{} at {}: {} ({})", cls, fname, path, rec.value, reason)
        self.dropped.append(rec)

    # -- recursion --------------------------------------------------------

    def _value(self, v: Any, hint: Any, path: str, owner: Owner) -> Any:
        if v is None:
            return None
        if isinstance(v, list):
            return [self._value(x, hint, f"{path}[{i}]", owner) for i, x in enumerate(v)]
        if isinstance(v, enum.Enum):
            return self._enum(v, hint, path, owner)
        if isinstance(v, DerivedElement):
            qname = self._requalify(QName(v.qname)).text if v.qname else v.qname
            return DerivedElement(qname=qname, value=self._value(v.value, None, path, owner),
                                  type=v.type)
        if isinstance(v, AnyElement):
            return v
        if isinstance(v, QName):
            return self._requalify(v)
        if dataclasses.is_dataclass(v):
            return self._dataclass(v, hint, path, owner)
        return v

    def _enum(self, v: enum.Enum, hint: Any, path: str, owner: Owner) -> Any:
        name = type(v).__name__
        cands = [c for c in hint_members(hint) if isinstance(c, type) and issubclass(c, enum.Enum)]
        cls = cands[0] if len(cands) == 1 else getattr(self.dst, name, None)
        if cls is None:
            raise ConversionError(f"{path}: no target enum for {name}")
        fname = re.sub(r"\[\d+\]$", "", path.rsplit("/", 1)[-1])
        mapping = ENUM_MAPS.get(name, {})
        if v.value in mapping:
            new, exact = mapping[v.value]
            if new is None:
                self._report_drop(path, owner, name, fname, v.value,
                                  f"no {self.target_version} {name} member")
                return None
            if not exact:
                self._report_drop(path, owner, name, fname, v.value,
                                  f"approximated as {new}")
            return cls(new)
        try:
            return cls(self._requalify(v.value))
        except ValueError:
            if v.name in cls.__members__:
                return cls[v.name]
            raise ConversionError(f"{path}: {name}.{v.name} has no target value") from None

    def _target_class(self, v: Any, hint: Any, path: str) -> type:
        cands = [c for c in hint_members(hint) if dataclasses.is_dataclass(c)]
        if len(cands) == 1:
            return cands[0]
        name = type(v).__name__
        for c in cands:
            if c.__name__ == name:
                return c
        c = getattr(self.dst, CLASS_RENAMES.get(name, name), None)
        if c is not None and dataclasses.is_dataclass(c) and (not cands or c in cands):
            return c
        raise ConversionError(f"{path}: no target class for {name}")

    def _required(self, cls: type, f: dataclasses.Field) -> bool:
        if f.metadata.get("required") or _no_default(f):
            return True
        return any((c.__name__, f.name) in REQUIRED_FILL for c in cls.__mro__)

    def _synthesize(self, hint: Any, fname: str, path: str) -> Any:
        if _is_list(hint):
            return [0.0, 0.0, 0.0]
        c = hint_members(hint)[0]
        if dataclasses.is_dataclass(c):
            th = self._type_hints(c)
            return c(**{
                f.name: self._synthesize(th[f.name], f.name, f"{path}/{f.name}")
                for f in dataclasses.fields(c)
                if f.init and (f.metadata.get("required") or f.metadata.get("tokens")
                               or f.name == "unit" or _no_default(f))})
        if c is bool:
            return False
        if c in (float, int):
            return c(0)
        if c is str:
            return "Um" if fname == "unit" else ""
        raise ConversionError(f"{path}: cannot synthesize a {c!r} value")

    def _dataclass(self, obj: Any, hint: Any, path: str, owner: Owner) -> Any:
        cls = self._target_class(obj, hint, path)
        own_id = getattr(obj, "id", None)
        here: Owner = (own_id, True) if own_id else (owner[0], False)
        th = self._type_hints(cls)
        target_fields = {f.name for f in dataclasses.fields(cls) if f.init}
        kw: dict[str, Any] = {}
        for f in dataclasses.fields(obj):
            val = getattr(obj, f.name)
            if val is None or (isinstance(val, list) and not val):
                continue
            name = self._rename(type(obj), f.name)
            if name == "guidref" and isinstance(val, str) and not GUID_RE.fullmatch(val):
                self._report_drop(path, here, type(obj).__name__, f.name, val,
                                  "GUIDRef is not a GUID")
                continue
            if name in target_fields:
                nv = self._value(val, th[name], f"{path}/{f.name}", here)
                if _is_list(th[name]) and not isinstance(nv, list):
                    nv = [nv]
                elif not _is_list(th[name]) and isinstance(nv, list):
                    if len(nv) > 1:
                        raise ConversionError(f"{path}/{f.name}: {len(nv)} values for a scalar")
                    nv = nv[0] if nv else None
                kw[name] = nv
                continue
            drop = self._drop(type(obj), f.name)
            if drop is None:
                if f.default is not dataclasses.MISSING and val == f.default:
                    continue
                raise ConversionError(
                    f"{path}: unmapped {type(obj).__name__}.{f.name}={val!r}"[:300])
            if drop.silent_if is not None and drop.silent_if(obj):
                continue
            self._report_drop(path, here, type(obj).__name__, f.name, val, drop.reason)
        for f in dataclasses.fields(cls):
            if f.init and f.name not in kw and self._required(cls, f):
                kw[f.name] = self._synthesize(th[f.name], f.name, f"{path}/{f.name}")
                self.synthesized.append(
                    SynthesizedField(path, here[0], here[1], cls.__name__, f.name))
        try:
            return cls(**kw)
        except TypeError as exc:
            raise ConversionError(f"{path}: cannot build {cls.__name__}: {exc}") from exc
```

- [ ] **Step 7: Run the tests**

Run: `uv run pytest tests/test_upgrade.py -q`
Expected: 21 passed (`test_every_stub_upgrades` takes ≈2 minutes — it parses and upgrades every 3.0.0 and 3.1.0 stub).

- [ ] **Step 8: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/exeptions.py packages/ocx-model-core/src/ocx_model_core/upgrade tests/test_upgrade.py
git commit -m "feat(core): rule-driven OCX 3.x -> 3.2.0 binding upgrader" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Serializers — overlay IR edits onto the upgraded skeleton

`OcxV32Serializer.serialize(ir, baseline, skeleton)` indexes the skeleton by `(collection, id)`, then per owned collection: removes elements whose id is in the baseline but not the IR, overlays owned fields that differ from the baseline (minimal write — an unedited IR leaves the skeleton byte-identical; comparing against the skeleton instead would write pre-upgrade values back, e.g. grade `A36` over the upgraded `AH`), and adds new materials (`Steel`/`Aluminium`) and sections (`BarSection` with the choice shape). Structural parts cannot be added (their XSD-required geometry is not owned) → `ConversionError`. Ids in `ir.duplicate_ids` are left alone; dict keys that are not the object's own id (sections indexed by GUID) are ignored. Quantities keep their OCX unit id. An inherited `functionType` (`function_type_inherited`) is the panel's and is never written onto the part.

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/serializers/__init__.py`, `serializers/base.py`, `serializers/fields.py`, `serializers/mappers.py`, `serializers/v32_serializer.py`, `serializers/factory.py`
- Test: `tests/test_serializers.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_serializers.py`:

```python
"""OCX 3.2.0 serializer: minimal-write overlay, additions and deletions."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
from xsdata.formats.dataclass.serializers import XmlSerializer

from ocx_model_core.builders.factory import get_builder
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.base import OWNED_COLLECTIONS, OverlayStats
from ocx_model_core.serializers.mappers import section_choice_attr
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer, _index
from ocx_model_core.upgrade.engine import Upgrader

# 3.1.0 model: 1 plate (inherited functionType), 6 stiffeners, 12 sections, 1 material
MODEL = Path(__file__).parent / "data" / "integrity" / "TR02_TC04_ai3dx.3docx"


@pytest.fixture()
def model():
    root = OcxParser().parse(str(MODEL))
    ir = get_builder(root.schema_version).build(root)
    baseline = {c: copy.deepcopy(getattr(ir, c)) for c in OWNED_COLLECTIONS}
    return ir, baseline, Upgrader(root.schema_version).upgrade(root)


def _xml(obj) -> str:
    return XmlSerializer().render(obj)


def test_unchanged_ir_leaves_skeleton_untouched(model):
    ir, baseline, skeleton = model
    before = _xml(skeleton)
    assert OcxV32Serializer().serialize(ir, baseline, skeleton) == OverlayStats(0, 0, 0)
    assert _xml(skeleton) == before


def test_thickness_edit_keeps_its_unit(model):
    ir, baseline, skeleton = model
    pid = next(iter(ir.plates))
    unit = ir.plates[pid].thickness.unit
    ir.plates[pid].thickness = Quantity(99.0, unit)
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).overlaid == 1
    thickness = _index(skeleton)[("plates", pid)].binding.plate_material.thickness
    assert (thickness.numericvalue, thickness.unit) == (99.0, unit)


def test_inherited_function_type_is_not_written(model):
    ir, baseline, skeleton = model
    plate = next(iter(ir.plates.values()))
    assert plate.function_type_inherited
    binding = _index(skeleton)[("plates", plate.id)].binding
    before = binding.function_type
    plate.function_type = "changed on the panel"
    OcxV32Serializer().serialize(ir, baseline, skeleton)
    assert binding.function_type == before


def test_material_is_added_to_the_catalogue(model):
    ir, baseline, skeleton = model
    new = copy.deepcopy(next(iter(ir.materials.values())))
    new.id, new.guidref, new.grade = "m_new", None, "AH"
    ir.materials["m_new"] = new
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).added == 1
    steel = _index(skeleton)[("materials", "m_new")].binding
    assert type(steel).__name__ == "Steel"
    assert steel.grade.value == "AH"
    assert steel.density.numericvalue == new.density.value


def test_section_is_added_to_the_catalogue(model):
    ir, baseline, skeleton = model
    src = next(s for k, s in ir.sections.items() if s.id == k)
    new = copy.deepcopy(src)
    new.id, new.guidref = "s_new", None
    ir.sections["s_new"] = new
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).added == 1
    bar = _index(skeleton)[("sections", "s_new")].binding
    shape = getattr(bar, section_choice_attr(src.section_type))
    assert shape.height.numericvalue == src.height.value


def test_structural_part_cannot_be_added(model):
    ir, baseline, skeleton = model
    new = copy.deepcopy(next(iter(ir.plates.values())))
    new.id = "p_new"
    ir.plates["p_new"] = new
    with pytest.raises(ConversionError, match="structural parts cannot be created"):
        OcxV32Serializer().serialize(ir, baseline, skeleton)


def test_deleted_stiffener_is_removed(model):
    ir, baseline, skeleton = model
    sid = next(iter(ir.stiffeners))
    del ir.stiffeners[sid]
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).removed == 1
    assert ("stiffeners", sid) not in _index(skeleton)


@pytest.mark.parametrize(("section_type", "attr"), [
    ("FlatBar", "flat_bar"), ("LBarOF", "lbar_of"), ("UBar", "ubar"), ("Unknown", None)])
def test_section_choice_attr(section_type, attr):
    assert section_choice_attr(section_type) == attr
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_serializers.py -q`
Expected: collection error — `ModuleNotFoundError: No module named 'ocx_model_core.serializers'`.

- [ ] **Step 3: Create the package** — `serializers/__init__.py`:

```python
"""IR → target-version binding serializers (overlay onto an upgraded skeleton)."""
```

- [ ] **Step 4: Create `serializers/base.py`**

```python
"""Serializer interface: overlay an IrVessel onto a target-version binding tree."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ocx_model_core.model.ir import IrVessel

# IR collections a serializer owns (overlay, add, delete).
OWNED_COLLECTIONS: tuple[str, ...] = (
    "plates", "brackets", "stiffeners", "pillars", "edge_reinforcements",
    "panels", "materials", "sections")


@dataclass(frozen=True)
class OverlayStats:
    overlaid: int = 0
    added: int = 0
    removed: int = 0


class IOcxSerializer(ABC):
    """Writes IR edits into a binding tree of one target schema version."""

    @abstractmethod
    def target_version(self) -> str:
        """The schema version this serializer produces, e.g. ``"3.2.0"``."""

    @abstractmethod
    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        """Overlay *ir* onto *skeleton* in place.

        *baseline* maps each owned collection name to its IR objects as
        built; only fields whose value differs from the baseline are
        written, ids missing from *ir* are deleted and new ids are added.
        """
```

- [ ] **Step 5: Create `serializers/fields.py`**

```python
"""Build target-binding values from IR values (used by the mappers)."""
from __future__ import annotations

import dataclasses
import enum
import typing
from functools import cache
from typing import Any

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.engine import hint_members
from ocx_model_core.model.ir import IrCog, IrMassProperties, Quantity, Ref


@cache
def type_hints(cls: type) -> dict[str, Any]:
    return typing.get_type_hints(cls)


def new_binding(cls: type, **kw: Any) -> Any:
    """Instantiate *cls*, passing ``None`` for init fields without a default."""
    for f in dataclasses.fields(cls):
        if (f.init and f.name not in kw and f.default is dataclasses.MISSING
                and f.default_factory is dataclasses.MISSING):
            kw[f.name] = None
    return cls(**kw)


def _target(hint: Any) -> Any:
    members = hint_members(hint)
    if not members:
        raise ConversionError(f"no target type in {hint!r}")
    return members[0]


def to_binding(value: Any, hint: Any) -> Any:
    """Convert an IR value to the binding type of *hint*."""
    if value is None:
        return None
    cls = _target(hint)
    if isinstance(value, Quantity):
        return new_binding(cls, numericvalue=value.value, unit=value.unit)
    if isinstance(value, IrCog):
        return new_binding(cls, coordinates=[value.x, value.y, value.z], unit=value.unit)
    if isinstance(value, IrMassProperties):
        th = type_hints(cls)
        return new_binding(cls, **{
            "moulded_dry_weight": to_binding(value.moulded_dry_weight, th["moulded_dry_weight"]),
            "moulded_center_of_gravity": to_binding(
                value.moulded_cog, th["moulded_center_of_gravity"]),
            "physical_dry_weight": to_binding(value.physical_dry_weight, th["physical_dry_weight"]),
            "physical_center_of_gravity": to_binding(
                value.physical_cog, th["physical_center_of_gravity"]),
        })
    if isinstance(cls, type) and issubclass(cls, enum.Enum):
        return cls(value)
    return value


def set_field(obj: Any, name: str, value: Any) -> None:
    """``obj.name = value`` converted to the field's binding type."""
    setattr(obj, name, to_binding(value, type_hints(type(obj))[name]))


def set_ref(obj: Any, name: str, ref: Ref | None) -> None:
    """Point ``obj.name`` (a *Ref binding) at *ref*, keeping its other fields."""
    if ref is None:
        setattr(obj, name, None)
        return
    current = getattr(obj, name)
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        setattr(obj, name, current)
    current.local_ref = ref.local_ref
    current.guidref = ref.guidref


def ensure(obj: Any, name: str) -> Any:
    """``obj.name``, created empty when absent."""
    current = getattr(obj, name)
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        setattr(obj, name, current)
    return current
```

- [ ] **Step 6: Create `serializers/mappers.py`**

```python
"""Per-IR-type field tables: which binding field each owned IR field writes.

A mapper writes an owned field only when the IR value differs from the
baseline (the IR as built); for additions the baseline is ``None`` and every
non-``None`` owned field is written.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ocx_model_core.serializers.fields import ensure, set_field, set_ref

Writer = Callable[[Any, Any, Any], None]  # (binding, ir_obj, value)


def _attr(name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_field(b, name, v)
    return write


def _function_type(b: Any, o: Any, v: Any) -> None:
    # An inherited functionType is the panel's; the part element carries none.
    if not o.function_type_inherited:
        set_field(b, "function_type", v)


def _on(child: str, name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_field(ensure(b, child), name, v)
    return write


def _ref(name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_ref(b, name, v)
    return write


def _if_field(name: str, writer: Writer) -> Writer:
    """Write only when the binding class has *name* (Steel vs Aluminium)."""
    def write(b: Any, o: Any, v: Any) -> None:
        if hasattr(b, name):
            writer(b, o, v)
    return write


_PART_COMMON: tuple[tuple[str, Writer], ...] = (
    ("name", _attr("name")),
    ("guidref", _attr("guidref")),
    ("function_type", _function_type),
    ("mass_properties", _attr("mass_properties")),
)
_PLATE_LIKE = _PART_COMMON + (
    ("material_ref", _ref("plate_material")),
    ("thickness", _on("plate_material", "thickness")),
    ("renewal_thickness", _on("plate_material", "renewal_thickness")),
    ("voluntary_thickness_addition", _on("plate_material", "voluntary_thickness_addition")),
    ("offset", _attr("offset")),
)
_SECTION_SCANTLINGS = tuple(
    (n, _on("section_ref", n)) for n in (
        "web_renewal_thickness", "flange_renewal_thickness",
        "voluntary_web_thickness_addition", "voluntary_flange_thickness_addition"))
_LINEAR = _PART_COMMON + (
    ("material_ref", _ref("material_ref")),
    ("section_ref", _ref("section_ref")),
) + _SECTION_SCANTLINGS

_MATERIAL_FIELDS = (
    "name", "guidref", "density", "youngs_modulus", "poisson_ratio", "grade",
    "yield_stress", "ultimate_stress", "unwelded_yield_strength", "welded_yield_strength",
    "unwelded_tensile_strength", "welded_tensile_strength", "alloy_designation")

FIELD_MAPS: dict[str, tuple[tuple[str, Writer], ...]] = {
    "plates": _PLATE_LIKE + (("net_area", _attr("net_area")),),
    "brackets": _PLATE_LIKE,
    "stiffeners": _LINEAR + (("orientation_rule", _attr("orientation_rule")),),
    "pillars": _LINEAR,
    "edge_reinforcements": _LINEAR + (("orientation_rule", _attr("orientation_rule")),),
    "panels": (("name", _attr("name")), ("guidref", _attr("guidref")),
               ("function_type", _attr("function_type"))),
    "materials": tuple((n, _if_field(n, _attr(n))) for n in _MATERIAL_FIELDS) + (
        ("thermal_expansion", _attr("thermal_expansion_coefficient")),),
    "sections": (("name", _attr("name")), ("guidref", _attr("guidref")),
                 ("catalogue_reference", _attr("catalogue_reference"))),
}

# IrSection base fields; every other IrSection field is a bar dimension.
_SECTION_BASE = frozenset({"id", "name", "guidref", "section_type", "catalogue_reference"})


def section_choice_attr(section_type: str | None) -> str | None:
    """IR ``section_type`` ("LBarOF") → BarSection choice field ("lbar_of")."""
    from ocx_model_core.builders.v3_builder import _BAR_SECTION_CHOICE_ATTRS
    if not section_type:
        return None
    key = section_type.lower()
    return next((a for a in _BAR_SECTION_CHOICE_ATTRS if a.replace("_", "") == key), None)


def _section_dimensions(b: Any, ir: Any, base: Any) -> int:
    attr = section_choice_attr(ir.section_type)
    shape = getattr(b, attr, None) if attr else None
    if shape is None:
        return 0
    n = 0
    for name, value in vars(ir).items():
        if name in _SECTION_BASE or not hasattr(shape, name):
            continue
        if base is not None and getattr(base, name, None) == value:
            continue
        if base is None and value is None:
            continue
        set_field(shape, name, value)
        n += 1
    return n


def apply_mapper(collection: str, binding: Any, ir: Any, base: Any) -> int:
    """Write the owned fields of *ir* that differ from *base*; return the count."""
    n = 0
    for attr, write in FIELD_MAPS[collection]:
        value = getattr(ir, attr, None)
        if base is not None and getattr(base, attr, None) == value:
            continue
        if base is None and value is None:
            continue
        write(binding, ir, value)
        n += 1
    if collection == "sections":
        n += _section_dimensions(binding, ir, base)
    return n
```

- [ ] **Step 7: Create `serializers/v32_serializer.py`**

```python
"""OCX 3.2.0 serializer: overlay IR edits onto an upgraded 3.2.0 binding tree."""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any

from loguru import logger
from xsdata.formats.dataclass.models.generics import DerivedElement

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.serializers.base import OWNED_COLLECTIONS, IOcxSerializer, OverlayStats
from ocx_model_core.serializers.fields import ensure, new_binding, type_hints
from ocx_model_core.serializers.mappers import apply_mapper, section_choice_attr
from ocx_model_core.upgrade.engine import binding_module, hint_members
from ocx_model_core.model.ir import IrVessel

# binding class name -> owned IR collection
_KINDS: dict[str, str] = {
    "Plate": "plates", "Bracket": "brackets", "Stiffener": "stiffeners",
    "Pillar": "pillars", "EdgeReinforcement": "edge_reinforcements", "Panel": "panels",
    "Steel": "materials", "Aluminium": "materials", "BarSection": "sections",
}


@dataclasses.dataclass
class _Slot:
    binding: Any
    holder: Any   # binding object whose field holds it
    field: str
    item: Any     # the list item (the binding or its DerivedElement wrapper)


def _index(root: Any) -> dict[tuple[str, str], _Slot]:
    """``(collection, id) → slot`` for every owned element of the binding tree."""
    out: dict[tuple[str, str], _Slot] = {}
    stack = [root]
    while stack:
        obj = stack.pop()
        for f in dataclasses.fields(obj):
            value = getattr(obj, f.name)
            for item in value if isinstance(value, list) else [value]:
                inner = item.value if isinstance(item, DerivedElement) else item
                if not dataclasses.is_dataclass(inner) or isinstance(inner, type):
                    continue
                kind = _KINDS.get(type(inner).__name__)
                oid = getattr(inner, "id", None)
                if kind and oid:
                    out.setdefault((kind, oid), _Slot(inner, obj, f.name, item))
                stack.append(inner)
    return out


def _keyed(objs: Mapping[str, Any]) -> dict[str, Any]:
    """Objects whose dict key is their own id (sections are also keyed by GUID)."""
    return {k: o for k, o in objs.items() if getattr(o, "id", None) == k}


class OcxV32Serializer(IOcxSerializer):
    def target_version(self) -> str:
        return "3.2.0"

    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        skeleton.schema_version = self.target_version()
        index = _index(skeleton)
        duplicates = set(ir.duplicate_ids)
        overlaid = added = removed = 0
        for coll in OWNED_COLLECTIONS:
            current = _keyed(getattr(ir, coll))
            base = _keyed(baseline.get(coll, {}))
            for oid in sorted(base.keys() - current.keys()):
                slot = index.get((coll, oid))
                if slot is None or oid in duplicates:
                    continue
                held = getattr(slot.holder, slot.field)
                if isinstance(held, list):
                    held.remove(slot.item)
                else:
                    setattr(slot.holder, slot.field, None)
                removed += 1
            for oid, obj in current.items():
                if oid in duplicates:
                    continue
                if oid in base:
                    slot = index.get((coll, oid))
                    if slot is not None and apply_mapper(coll, slot.binding, obj, base[oid]):
                        overlaid += 1
                    continue
                self._add(coll, obj, skeleton)
                added += 1
        logger.info("Overlay: {} overlaid, {} added, {} removed", overlaid, added, removed)
        return OverlayStats(overlaid, added, removed)

    def _add(self, coll: str, obj: Any, skeleton: Any) -> None:
        mod = binding_module(self.target_version())
        catalogue = ensure(skeleton, "class_catalogue")
        if coll == "materials":
            cls = mod.Aluminium if obj.material_type == "aluminium" else mod.Steel
            binding = new_binding(cls, id=obj.id)
            apply_mapper(coll, binding, obj, None)
            mats = ensure(catalogue, "material_catalogue")
            getattr(mats, "aluminium" if cls is mod.Aluminium else "steel").append(binding)
            return
        if coll == "sections":
            attr = section_choice_attr(obj.section_type)
            if attr is None:
                raise ConversionError(
                    f"section {obj.id!r}: cannot create a BarSection of type {obj.section_type!r}")
            binding = new_binding(mod.BarSection, id=obj.id)
            shape_cls = hint_members(type_hints(mod.BarSection)[attr])[0]
            setattr(binding, attr, new_binding(shape_cls))
            apply_mapper(coll, binding, obj, None)
            xsections = catalogue.xsection_catalogue
            if xsections is None:
                xsections = new_binding(mod.XsectionCatalogue, id="xsection_catalogue",
                                        name="XsectionCatalogue")
                catalogue.xsection_catalogue = xsections
            xsections.bar_section.append(binding)
            return
        raise ConversionError(
            f"{coll} {obj.id!r} exists only in the IR; structural parts cannot be created "
            "(their geometry is not owned by the serializer)")
```

- [ ] **Step 8: Create `serializers/factory.py`**

```python
"""Serializer registry, mirroring ``builders/factory.py``."""
from __future__ import annotations

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.serializers.base import IOcxSerializer
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer

_SERIALIZER_REGISTRY: dict[str, type[IOcxSerializer]] = {
    "3.2.0": OcxV32Serializer,
}


def latest_version() -> str:
    """Highest registered target schema version."""
    return max(_SERIALIZER_REGISTRY, key=lambda v: tuple(int(p) for p in v.split(".")))


def get_serializer(version: str) -> IOcxSerializer:
    """Serializer for *version* (``"latest"`` → :func:`latest_version`)."""
    if version == "latest":
        version = latest_version()
    try:
        return _SERIALIZER_REGISTRY[version]()
    except KeyError:
        raise ConversionError(
            f"unsupported target version {version!r}; "
            f"supported: {', '.join(sorted(_SERIALIZER_REGISTRY))}") from None
```

- [ ] **Step 9: Run the tests**

Run: `uv run pytest tests/test_serializers.py -q`
Expected: 11 passed.

- [ ] **Step 10: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/serializers tests/test_serializers.py
git commit -m "feat(core): OCX 3.2.0 serializer overlaying IR edits onto the upgraded tree" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: Choice-group order restoration

xsdata stores the members of an `xs:choice maxOccurs="unbounded"` group in one list per element type, so interleaved children (composite-curve segments, `Occurrence` refs, …) come back grouped by type. `restore_choice_order` reads the interleavable groups from the target XSDs (unbounded `xs:choice`/`xs:sequence`, and unbounded refs to an abstract head with several substitution members such as `MetallicMaterial` → `Steel | Aluminium`), keys every element as `(nearest ancestor id, element name, own id|localRef|GUIDRef, occurrence)` — translating source names through `Upgrader.element_renames()` — and stable-sorts each run of same-group siblings by source document index. Unmatched elements (IR additions) keep their relative order at the end of the run.

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/serializers/order.py`
- Test: `tests/test_order.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_order.py`:

```python
"""Choice-group order restoration after xsdata serialization."""
from __future__ import annotations

from lxml import etree

from ocx_model_core.serializers.order import restore_choice_order, target_xsds

NS = 'xmlns:ocx="urn:test"'


def _order(xml: bytes, parent: str) -> list[str]:
    root = etree.fromstring(xml)
    (el,) = root.iter(f"{{urn:test}}{parent}")
    return [c.get("id") or c.get("localRef") for c in el]


def _restore(src: str, out: str, renames=None) -> bytes:
    return restore_choice_order(src.encode(), out.encode(), target_xsds("3.2.0"), renames)


def test_interleaved_composite_curve_segments_are_restored():
    src = (f'<ocx:Root {NS}><ocx:CompositeCurve3D id="cc">'
           '<ocx:Line3D id="l1"/><ocx:CircumArc3D id="a1"/><ocx:Line3D id="l2"/>'
           '</ocx:CompositeCurve3D></ocx:Root>')
    out = (f'<ocx:Root {NS}><ocx:CompositeCurve3D id="cc">'
           '<ocx:Line3D id="l1"/><ocx:Line3D id="l2"/><ocx:CircumArc3D id="a1"/>'
           '</ocx:CompositeCurve3D></ocx:Root>')
    assert _order(_restore(src, out), "CompositeCurve3D") == ["l1", "a1", "l2"]


SRC_OCC = (f'<ocx:Root {NS}><ocx:Occurrence id="o">'
           '<ocx:StiffenerRef localRef="s1"/><ocx:PlateRef localRef="p1"/>'
           '<ocx:StiffenerRef localRef="s2"/></ocx:Occurrence></ocx:Root>')
OUT_OCC = (f'<ocx:Root {NS}><ocx:Occurrence id="o">'
           '<ocx:PlateRef localRef="p1"/><ocx:StrStiffenerRef localRef="s1"/>'
           '<ocx:StrStiffenerRef localRef="s2"/><ocx:PlateRef localRef="p_new"/>'
           '</ocx:Occurrence></ocx:Root>')


def test_renamed_elements_are_matched_through_renames():
    renames = {("Occurrence", "StiffenerRef"): "StrStiffenerRef"}
    assert _order(_restore(SRC_OCC, OUT_OCC, renames), "Occurrence") == [
        "s1", "p1", "s2", "p_new"]


def test_unmatched_elements_keep_their_order_at_the_end():
    assert _order(_restore(SRC_OCC, OUT_OCC), "Occurrence") == ["p1", "s1", "s2", "p_new"]
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_order.py -q`
Expected: collection error — `ModuleNotFoundError: No module named 'ocx_model_core.serializers.order'`.

- [ ] **Step 3: Create `serializers/order.py`**

```python
"""Restore source document order inside unbounded xs:choice groups."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from lxml import etree

from ocx_model_core.validation.schema import _SCHEMAS_DIR, _UNITSML_FILE, SUPPORTED_VERSIONS

XS = "{http://www.w3.org/2001/XMLSchema}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@lru_cache(maxsize=None)
def choice_groups(xsd_paths: tuple[Path, ...]) -> tuple[frozenset[str], ...]:
    """Element local names of every ``xs:choice maxOccurs="unbounded"``.

    Abstract head elements are expanded to their (transitive)
    substitution-group members.
    """
    trees = [etree.parse(str(p)) for p in xsd_paths]
    members: dict[str, set[str]] = defaultdict(set)
    abstract: set[str] = set()
    for el in (e for t in trees for e in t.iter(f"{XS}element")):
        name = el.get("name")
        if name is None or el.getparent().tag != f"{XS}schema":
            continue
        if el.get("abstract") == "true":
            abstract.add(name)
        head = el.get("substitutionGroup")
        if head:
            members[_local(head.split(":")[-1])].add(name)

    def expand(name: str) -> set[str]:
        out = set() if name in abstract else {name}
        for m in members.get(name, ()):
            out |= expand(m)
        return out

    groups = []
    for ch in (c for t in trees for c in t.iter(f"{XS}choice", f"{XS}sequence")):
        if ch.get("maxOccurs") != "unbounded":
            continue
        names: set[str] = set()
        for el in ch.iter(f"{XS}element"):
            ref = el.get("ref")
            if ref:
                names |= expand(ref.split(":")[-1])
        if names:
            groups.append(frozenset(names))
    # A repeated reference to an abstract head (e.g. MetallicMaterial →
    # Steel | Aluminium) interleaves its substitution members the same way.
    for el in (e for t in trees for e in t.iter(f"{XS}element")):
        ref = el.get("ref")
        if ref and el.get("maxOccurs") == "unbounded":
            names = expand(ref.split(":")[-1])
            if len(names) > 1:
                groups.append(frozenset(names))
    return tuple(groups)


def target_xsds(version: str) -> tuple[Path, ...]:
    """The bundled OCX and UnitsML XSDs of *version*."""
    folder = _SCHEMAS_DIR / SUPPORTED_VERSIONS[version]
    return (folder / "OCX_Schema.xsd", folder / _UNITSML_FILE)


def _own_key(el) -> str | None:
    for attr in el.attrib:
        if _local(attr) in ("id", "localRef", "GUIDRef"):
            return el.attrib[attr]
    return None


def _ancestor_id(el) -> str | None:
    p = el.getparent()
    while p is not None:
        if p.get("id") is not None:
            return p.get("id")
        p = p.getparent()
    return None


def _index(root, renames: dict[tuple[str | None, str], str]) -> dict[tuple, int]:
    """(ancestor id, translated name, own key, occurrence) -> document index."""
    seen: dict[tuple, int] = defaultdict(int)
    out: dict[tuple, int] = {}
    for i, el in enumerate(root.iter(etree.Element)):
        name = _local(el.tag)
        parent = el.getparent()
        pname = _local(parent.tag) if parent is not None else None
        name = renames.get((pname, name), renames.get((None, name), name))
        base = (_ancestor_id(el), name, _own_key(el))
        k = base + (seen[base],)
        seen[base] += 1
        out[k] = i
    return out


def _keys(root) -> dict:
    seen: dict[tuple, int] = defaultdict(int)
    out: dict = {}  # element -> key; holding the proxies keeps them stable
    for el in root.iter(etree.Element):
        base = (_ancestor_id(el), _local(el.tag), _own_key(el))
        out[el] = base + (seen[base],)
        seen[base] += 1
    return out


def restore_choice_order(source_xml: bytes, output_xml: bytes, xsd_paths: tuple[Path, ...],
                         renames: dict[tuple[str | None, str], str] | None = None) -> bytes:
    """Reorder runs of choice-group siblings in *output_xml* to source order."""
    groups = choice_groups(tuple(xsd_paths))
    src_index = _index(etree.fromstring(source_xml), renames or {})
    out_root = etree.fromstring(output_xml)
    out_keys = _keys(out_root)

    for parent in list(out_root.iter(etree.Element)):
        children = [c for c in parent if isinstance(c.tag, str)]
        i = 0
        while i < len(children):
            name = _local(children[i].tag)
            cands = [g for g in groups if name in g]
            j = i + 1
            while cands and j < len(children):
                nxt = [g for g in cands if _local(children[j].tag) in g]
                if not nxt:
                    break
                cands, j = nxt, j + 1
            if j - i > 1 and cands:
                run = children[i:j]
                tails = [c.tail for c in run]
                order = sorted(
                    range(len(run)),
                    key=lambda k: (0, src_index[out_keys[run[k]]], k)
                    if out_keys[run[k]] in src_index else (1, k, k))
                anchor = run[0].getprevious()
                for c in run:
                    parent.remove(c)
                insert_at = 0 if anchor is None else parent.index(anchor) + 1
                for n, k in enumerate(order):
                    run[k].tail = tails[n]
                    parent.insert(insert_at + n, run[k])
            i = j
    return etree.tostring(out_root, xml_declaration=True, encoding="utf-8")
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_order.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/serializers/order.py tests/test_order.py
git commit -m "feat(core): restore source order inside unbounded XSD choice groups" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Public API — `open_conversion` / `convert`

`ConversionSession` parses the source, rejects unsupported versions, builds the IR, snapshots the owned collections as the baseline and upgrades the binding tree to the skeleton. `write(dst)` overlays a deep copy of the skeleton, renders it, restores choice order, writes a temp file `.{stem}.tmp{suffix}` next to `dst`, validates it against the target XSD and moves it into place when valid / not validated / `force=True` — otherwise deletes it and returns `output=None`. `dst` must differ from the source.

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/convert.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/__init__.py`
- Test: `tests/test_convert.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_convert.py`:

```python
"""Public conversion API: open_conversion / convert."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import importlib

convert_mod = importlib.import_module("ocx_model_core.convert")  # the package re-exports a convert() function
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.parsers.parser import OcxParser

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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_convert.py -q`
Expected: collection error — `ModuleNotFoundError: No module named 'ocx_model_core.convert'`.

- [ ] **Step 3: Create `convert.py`**

```python
"""Convert OCX 3.x models to the latest (or a given) schema version.

::

    session = open_conversion("model.3docx")   # parse, build IR, upgrade
    session.ir.plates["p1"].thickness = Quantity(14.0, "Umm")
    result = session.write("model_v320.3docx")

    convert("model.3docx", "model_v320.3docx")  # one-shot
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger
from xsdata.formats.dataclass.serializers import XmlSerializer
from xsdata.formats.dataclass.serializers.config import SerializerConfig

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.serializers.base import OWNED_COLLECTIONS
from ocx_model_core.serializers.factory import get_serializer, latest_version
from ocx_model_core.serializers.order import restore_choice_order, target_xsds
from ocx_model_core.upgrade.engine import DroppedField, SynthesizedField, Upgrader
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.model.ir import IrVessel
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.validation.schema import validate_schema

SOURCE_VERSIONS: tuple[str, ...] = ("3.0.0", "3.0.1", "3.1.0", "3.2.0")
_UNITSML_NS = "urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18"


@dataclass
class ConversionResult:
    source_version: str
    target_version: str
    output: Path | None
    valid: bool | None  # None when validation was skipped
    error_count: int = 0
    overlaid: int = 0
    added: int = 0
    removed: int = 0
    dropped: list[DroppedField] = field(default_factory=list)
    synthesized: list[SynthesizedField] = field(default_factory=list)


class ConversionSession:
    """A parsed source model, its editable IR and the upgraded skeleton."""

    def __init__(self, src: str | Path, target: str = "latest"):
        self.source = Path(src)
        self.target_version = latest_version() if target == "latest" else target
        self._serializer = get_serializer(self.target_version)
        self.source_xml = self.source.read_bytes()
        root = OcxParser().parse(str(self.source))
        self.source_version = root.schema_version
        if self.source_version not in SOURCE_VERSIONS:
            raise ConversionError(
                f"unsupported source version {self.source_version!r}; "
                f"supported: {', '.join(SOURCE_VERSIONS)}")
        self.ir: IrVessel = get_builder(self.source_version).build(root)
        self.baseline = {c: copy.deepcopy(getattr(self.ir, c)) for c in OWNED_COLLECTIONS}
        upgrader = Upgrader(self.source_version, self.target_version)
        self.skeleton = upgrader.upgrade(root)
        self.dropped = list(upgrader.dropped)
        self.synthesized = list(upgrader.synthesized)
        self._element_renames = upgrader.element_renames()
        logger.info("Opened {} ({} → {}): {} dropped, {} synthesized", self.source,
                    self.source_version, self.target_version, len(self.dropped),
                    len(self.synthesized))

    def to_xml(self) -> bytes:
        """Overlay the IR onto a copy of the skeleton and serialize it."""
        skeleton = copy.deepcopy(self.skeleton)
        self._stats = self._serializer.serialize(self.ir, self.baseline, skeleton)
        xml = XmlSerializer(config=SerializerConfig(indent="  ")).render(
            skeleton, ns_map={"ocx": type(skeleton).Meta.namespace, "unitsml": _UNITSML_NS})
        return restore_choice_order(self.source_xml, xml.encode("utf-8"),
                                    target_xsds(self.target_version), self._element_renames)

    def write(self, dst: str | Path, validate: bool = True,
              force: bool = False) -> ConversionResult:
        """Write the converted model to *dst*.

        The output goes to a temporary file next to *dst*, is validated
        against the target XSD (unless *validate* is False) and is moved
        into place when valid or *force* is set; otherwise it is deleted
        and ``ConversionResult.output`` is ``None``.
        """
        dst = Path(dst)
        if dst.resolve() == self.source.resolve():
            raise ConversionError(f"output {dst} must differ from the source")
        data = self.to_xml()
        tmp = dst.with_name(f".{dst.stem}.tmp{dst.suffix}")
        tmp.write_bytes(data)
        valid: bool | None = None
        error_count = 0
        if validate:
            check = validate_schema(tmp)
            valid, error_count = check.valid, check.error_count
            for err in check.errors[:20]:
                logger.error("{}:{}: {}", dst.name, err.line, err.message)
        if valid is not False or force:
            os.replace(tmp, dst)
            output: Path | None = dst
        else:
            tmp.unlink()
            output = None
        return ConversionResult(
            self.source_version, self.target_version, output, valid, error_count,
            self._stats.overlaid, self._stats.added, self._stats.removed,
            list(self.dropped), list(self.synthesized))


def open_conversion(src: str | Path, target: str = "latest") -> ConversionSession:
    """Parse *src*, build its IR and upgrade its binding tree to *target*."""
    return ConversionSession(src, target)


def convert(src: str | Path, dst: str | Path, target: str = "latest",
            validate: bool = True, force: bool = False) -> ConversionResult:
    """Convert *src* to *target* and write it to *dst*."""
    return open_conversion(src, target).write(dst, validate=validate, force=force)
```

- [ ] **Step 4: Export the API** — in `packages/ocx-model-core/src/ocx_model_core/__init__.py`, extend the docstring's Public API list with

```
open_conversion — parse + upgrade a model; edit .ir, then .write(dst)
convert         — one-shot conversion to the latest (or a given) schema
```

add `ConversionError` to the Exceptions line, import

```python
from ocx_model_core.convert import ConversionResult, ConversionSession, convert, open_conversion
```

(after the `builders.factory` import), add `ConversionError` to the `exeptions` import, and append `"open_conversion", "convert", "ConversionSession", "ConversionResult", "ConversionError"` to `__all__`.

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/test_convert.py -q` → 7 passed.
Run: `uv run python -c "import ocx_model_core; print(ocx_model_core.convert)"` → prints the function (no circular-import error).

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/convert.py packages/ocx-model-core/src/ocx_model_core/__init__.py tests/test_convert.py
git commit -m "feat(core): open_conversion/convert public API" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: CLI — `validator convert`

`validator convert MODEL [-o OUT] [--target VERSION] [--no-validate] [--force]`. Without `-o` the output is `<stem>_v<target digits>.3docx` beside the model (an existing file is overwritten). Exit codes: 0 converted (valid or not validated), 1 output XSD-invalid (written only with `--force`), 2 cannot convert, 3 cannot write.

**Files:**
- Modify: `packages/ocx-model-validator/src/ocx_model_validator/cli.py` (module docstring; new command before `entrypoint`)
- Test: `tests/test_cli_convert.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_cli_convert.py`:

```python
"""CLI tests for `validator convert` (typer CliRunner)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from ocx_model_validator.cli import app
from typer.testing import CliRunner

import importlib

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
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_cli_convert.py -q`
Expected: 5 failed, 1 passed (`No such command 'convert'` is a usage error with exit code 2, so `test_unsupported_version_exits_2` passes vacuously until the command exists).

- [ ] **Step 3: Implement** — add this line to the usage list in the module docstring of `cli.py` (after the `validate rules` line):

```
    validator convert MODEL.3docx [-o OUT.3docx] [--target VERSION] [--no-validate] [--force]
```

and insert the command directly above `def entrypoint()`:

```python
@app.command("convert")
def convert_cmd(
    model: Path = _MODEL_ARG,
    output: Path | None = typer.Option(
        None, "--output", "-o",
        help="Output file (default: MODEL_v<target digits>.3docx beside the model; "
             "an existing file is overwritten)."),
    target: str = typer.Option(
        "latest", "--target", help="Target schema version (default: latest supported)."),
    no_validate: bool = typer.Option(
        False, "--no-validate", help="Skip XSD validation of the output."),
    force: bool = typer.Option(
        False, "--force", help="Keep the output even when it fails XSD validation."),
) -> None:
    """Convert an OCX 3.x model to the latest (or --target) schema version.

    Exit codes: 0 = converted (and valid), 1 = output XSD-invalid (kept only
    with --force), 2 = cannot convert, 3 = cannot write the output.
    """
    from ocx_model_core.convert import open_conversion
    from ocx_model_core.exeptions import (
        ConversionError,
        SchemaVersionError,
        SourceError,
        XmlParserError,
    )

    try:
        session = open_conversion(model, target)
        digits = session.target_version.replace(".", "")
        dst = output or model.with_name(f"{model.stem}_v{digits}.3docx")
        result = session.write(dst, validate=not no_validate, force=force)
    except (ConversionError, SchemaVersionError, SourceError, XmlParserError) as exc:
        logger.error("{}", exc)
        raise typer.Exit(code=2) from exc
    except OSError as exc:
        logger.error("Cannot write the output: {}", exc)
        raise typer.Exit(code=3) from exc

    status = {True: "valid", False: f"INVALID ({result.error_count} errors)",
              None: "not validated"}[result.valid]
    typer.echo(f"{model.name} {result.source_version} -> {result.target_version}: {status}; "
               f"{len(result.dropped)} dropped, {len(result.synthesized)} synthesized")
    typer.echo(f"Written: {result.output}" if result.output else "Output not written.")
    raise typer.Exit(code=1 if result.valid is False else 0)
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_cli_convert.py tests/test_cli_validate.py -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-model-validator/src/ocx_model_validator/cli.py tests/test_cli_convert.py
git commit -m "feat(validator): validator convert command" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 7: Acceptance tests (success criteria 1–4)

Criterion 2 compares the IR built from the output with the IR built from the source after `normalise()` resets, on both sides, every field named in a drop/synthesis report (on the owner, or on everything nested below it when `owner_is_self` is false), maps `contour_bounds` to its three IR fields, translates the source's compartment purpose and grade through `ENUM_MAPS` (exact renames are not reported), reduces QName enum values to the local name, and ignores `IrMaterial.material_type` and the root `schema_version`. Criterion 3 diffs integrity manifests of those normalised IRs. Criterion 4 compares a canonical XML form (attribute defaults dropped, numbers rounded to 9 digits, QName prefixes stripped, `xsi:schemaLocation` ignored).

**Files:**
- Create: `tests/data/convert/tr04_tc13_ai3dx.3docx`, `tests/data/convert/tr05_tc04a_mbrh.3docx`
- Test: `tests/test_convert_acceptance.py`

- [ ] **Step 1: Copy the native 3.2.0 fixtures** (the `models/` folder is gitignored; these are consortium test-round models of 42 and 69 KB):

```powershell
New-Item -ItemType Directory tests\data\convert -Force
Copy-Item models\TR04\tr04_tc13_ai3dx.3docx, models\TR05\tr05_tc04a_mbrh.3docx tests\data\convert\
```

- [ ] **Step 2: Write the acceptance tests** — create `tests/test_convert_acceptance.py`:

```python
"""Acceptance: the spec's success criteria 1–4 and idempotence on full models.

1. the output is XSD-valid 3.2.0;
2. the IR built from the output equals the IR built from the source, after
   resetting the reported (dropped / synthesized) fields on both sides;
3. integrity manifests of the two normalised IRs show no change;
4. a native 3.2.0 model round-trips XML-equivalent.
"""
from __future__ import annotations

import copy
import dataclasses
import enum
import math
from collections import defaultdict
from pathlib import Path
from xml.etree.ElementTree import QName

import pytest
from lxml import etree

from ocx_integrity.diff import diff_manifests
from ocx_integrity.manifest import build_manifest
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.order import target_xsds
from ocx_model_core.upgrade.rules import ENUM_MAPS
from ocx_model_core.validation.schema import validate_schema

DATA = Path(__file__).parent / "data"
FIXTURES: dict[str, list[Path]] = {
    "3.0.x": [DATA / "ocx_300_stubs" / "ocxxml.3docx"],
    "3.1.0": [DATA / "integrity" / "TR02_TC01_ai3dx.3docx",
              DATA / "integrity" / "TR02_TC04_ai3dx.3docx"],
    "3.2.0": [DATA / "convert" / "tr04_tc13_ai3dx.3docx",
              DATA / "convert" / "tr05_tc04a_mbrh.3docx"],
}
# The 26 MB 3.0.0 model takes minutes: run it with `-m integration`.
CASES = [pytest.param(p, marks=pytest.mark.integration, id=p.stem) for p in FIXTURES["3.0.x"]]
CASES += [pytest.param(p, id=p.stem) for p in FIXTURES["3.1.0"] + FIXTURES["3.2.0"]]


# -- criterion 2: IR normalisation ----------------------------------------

# A reported binding field → the IR fields it populates (default: same name).
IR_FIELDS = {"contour_bounds": ("contour_start", "contour_end", "contour_mid_point")}
# Exact renames are not reported, so the source side is translated instead.
_PURPOSE = {k: v for k, (v, _exact) in ENUM_MAPS["CompartmentPurposeValue"].items()}
_GRADE = {k: v for k, (v, _exact) in ENUM_MAPS["GradeValue"].items()}


def _norm_value(v, nested, resets_self, resets_nested):
    if isinstance(v, enum.Enum):
        v = v.value
    if isinstance(v, QName):  # e.g. ocx_ref_type: compare the local name
        return v.text.rsplit("}", 1)[-1]
    if isinstance(v, list):
        return [_norm_value(x, nested, resets_self, resets_nested) for x in v]
    if isinstance(v, dict):
        return {k: _norm_value(x, nested, resets_self, resets_nested) for k, x in v.items()}
    if isinstance(v, tuple):
        return tuple(_norm_value(x, nested, resets_self, resets_nested) for x in v)
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        _norm(v, nested, resets_self, resets_nested)
    return v


def _norm(obj, inherited, resets_self, resets_nested):
    oid = getattr(obj, "id", None)
    has_id = isinstance(oid, str) and bool(oid)
    drop = (resets_self.get(oid, set()) | resets_nested.get(oid, set())) if has_id else inherited
    nested = (inherited | resets_nested.get(oid, set())) if has_id else inherited
    for f in dataclasses.fields(obj):
        new = None if f.name in drop else _norm_value(
            getattr(obj, f.name), nested, resets_self, resets_nested)
        object.__setattr__(obj, f.name, new)
    purpose = getattr(obj, "compartment_purpose", None)
    if isinstance(purpose, str) and purpose in _PURPOSE:
        object.__setattr__(obj, "compartment_purpose", _PURPOSE[purpose])
    if type(obj).__name__ == "IrMaterial":
        object.__setattr__(obj, "material_type", None)
        if obj.grade in _GRADE:
            object.__setattr__(obj, "grade", _GRADE[obj.grade])


def normalise(ir, reports):
    """Deep copy of *ir* with every reported field reset to ``None``."""
    ir = copy.deepcopy(ir)
    resets_self, resets_nested = defaultdict(set), defaultdict(set)
    for r in reports:
        target = resets_self if r.owner_is_self else resets_nested
        target[r.owner_id].update(IR_FIELDS.get(r.field, (r.field,)))
    _norm(ir, frozenset(), resets_self, resets_nested)
    object.__setattr__(ir, "schema_version", None)
    return ir


def plain(v):
    if isinstance(v, float) and math.isnan(v):
        return "nan"
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return (type(v).__name__, {f.name: plain(getattr(v, f.name)) for f in dataclasses.fields(v)})
    return v


def first_diff(a, b, path=""):
    """Path of the first difference between two :func:`plain` trees, or None."""
    if type(a) is not type(b):
        return f"{path}: {str(a)[:150]} != {str(b)[:150]}"
    if isinstance(a, tuple) and len(a) == 2 and isinstance(a[1], dict):
        return first_diff(a[1], b[1], f"{path}<{a[0]}>")
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k) != b.get(k):
                return first_diff(a.get(k), b.get(k), f"{path}.{k}")
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_diff(x, y, f"{path}[{i}]")
        return None
    return None if a == b else f"{path}: {str(a)[:150]} != {str(b)[:150]}"


def build(path: Path):
    root = OcxParser().parse(str(path))
    return get_builder(root.schema_version).build(root)


# -- criterion 4: XML canonical form ---------------------------------------

XSI_LOC = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"


def _defaults() -> dict[str, set[str]]:
    """XSD attribute defaults by local name (an omitted default == written default)."""
    out: dict[str, set[str]] = defaultdict(set)
    for xsd in target_xsds("3.2.0"):
        for a in etree.parse(str(xsd)).iter("{http://www.w3.org/2001/XMLSchema}attribute"):
            if a.get("default") is not None:
                out[(a.get("name") or a.get("ref", "")).split(":")[-1]].add(a.get("default"))
    return out


def _num(v):
    if v in ("true", "false"):
        return (1.0,) if v == "true" else (0.0,)
    try:
        return tuple("nan" if x.lower() == "nan" else round(float(x), 9) for x in v.split())
    except ValueError:
        return v


def canon(el, defaults):
    attrs = {}
    for k, v in el.attrib.items():
        if k == XSI_LOC:
            continue
        nv = _num(v)
        lk = etree.QName(k).localname
        if any(_num(d) == nv for d in defaults.get(lk, ())):
            continue
        if ":" in v and not v.startswith("http"):
            nv = v.split(":", 1)[1]  # QName values: prefixes may differ
        attrs[lk] = nv
    text = (el.text or "").strip()
    return (etree.QName(el).localname, tuple(sorted(attrs.items())),
            _num(text) if text else None,
            tuple(canon(c, defaults) for c in el if isinstance(c.tag, str)))


def first_xml_diff(a, b, path=""):
    if a[:3] != b[:3]:
        return f"{path}/{a[0]}: {a[:3]} != {b[:3]}"
    if len(a[3]) != len(b[3]):
        return f"{path}/{a[0]}: {len(a[3])} children != {len(b[3])}"
    for x, y in zip(a[3], b[3]):
        d = first_xml_diff(x, y, f"{path}/{a[0]}")
        if d:
            return d
    return None


# -- tests -----------------------------------------------------------------

@pytest.mark.parametrize("family", sorted(FIXTURES))
def test_fixture_present_per_source_family(family):
    assert any(p.exists() for p in FIXTURES[family]), family


@pytest.fixture(scope="module", params=CASES)
def converted(request, tmp_path_factory):
    src = request.param
    dst = tmp_path_factory.mktemp("convert") / f"{src.stem}_v320.3docx"
    return src, dst, convert(src, dst)


def test_criterion_1_output_is_schema_valid(converted):
    _src, dst, result = converted
    assert result.output == dst
    check = validate_schema(dst)
    assert check.valid, [e.message for e in check.errors[:5]]


def test_criterion_2_ir_is_preserved(converted):
    src, dst, result = converted
    reports = result.dropped + result.synthesized
    a, b = normalise(build(src), reports), normalise(build(dst), reports)
    assert first_diff(plain(a), plain(b)) is None


def test_criterion_3_integrity_manifest_is_clean(converted):
    src, dst, result = converted
    reports = result.dropped + result.synthesized
    key = b"k" * 32
    report = diff_manifests(
        build_manifest(normalise(build(src), reports), key, created="x"),
        build_manifest(normalise(build(dst), reports), key, created="x"))
    assert report.clean, (report.added[:3], report.removed[:3], list(report.changed.items())[:3])


def test_conversion_is_idempotent(converted, tmp_path):
    _src, dst, _result = converted
    again = tmp_path / "again.3docx"
    assert convert(dst, again).valid
    assert again.read_bytes() == dst.read_bytes()


@pytest.mark.parametrize("src", FIXTURES["3.2.0"], ids=lambda p: p.stem)
def test_criterion_4_native_320_round_trip_is_xml_equivalent(src, tmp_path):
    dst = tmp_path / "out.3docx"
    assert convert(src, dst).valid
    defaults = _defaults()
    a = canon(etree.parse(str(src)).getroot(), defaults)
    b = canon(etree.parse(str(dst)).getroot(), defaults)
    assert first_xml_diff(a, b) is None


def test_ir_edits_survive_conversion(tmp_path):
    session = open_conversion(FIXTURES["3.1.0"][1])
    ir = session.ir
    pid = next(iter(ir.plates))
    ir.plates[pid].thickness = Quantity(99.0, ir.plates[pid].thickness.unit)
    material = copy.deepcopy(next(iter(ir.materials.values())))
    material.id, material.guidref, material.grade = "m_new", None, "AH"
    ir.materials["m_new"] = material
    section = copy.deepcopy(next(s for k, s in ir.sections.items() if s.id == k))
    section.id, section.guidref = "s_new", None
    ir.sections["s_new"] = section
    removed = next(iter(ir.stiffeners))
    del ir.stiffeners[removed]

    result = session.write(tmp_path / "edited.3docx")

    assert result.valid
    assert (result.overlaid, result.added, result.removed) == (1, 2, 1)
    edited = build(result.output)
    assert edited.plates[pid].thickness.value == 99.0
    assert edited.materials["m_new"].grade == "AH"
    assert "s_new" in edited.sections
    assert removed not in edited.stiffeners
```

- [ ] **Step 3: Run the default (non-integration) acceptance tests**

Run: `uv run pytest tests/test_convert_acceptance.py -q`
Expected: 22 passed, 4 deselected.

- [ ] **Step 4: Run the 3.0.0 full-model acceptance**

Run: `uv run pytest tests/test_convert_acceptance.py -m integration -q`
Expected: 4 passed (several minutes — 26 MB model; ≈20 000 dropped and ≈9 000 synthesized fields, all reported).

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q` → all pass.

- [ ] **Step 6: Commit**

```bash
git add tests/data/convert tests/test_convert_acceptance.py
git commit -m "test: conversion acceptance (criteria 1-4, idempotence, edits)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 8: Docs and versions

**Files:**
- Modify: `packages/ocx-model-core/pyproject.toml`, `packages/ocx-model-core/src/ocx_model_core/__init__.py` (`0.6.1` → `0.7.0`)
- Modify: `packages/ocx-model-validator/pyproject.toml`, `packages/ocx-model-validator/src/ocx_model_validator/__init__.py` (`0.7.0` → `0.8.0`)
- Modify: both `CHANGELOG.md`s, both `README.md`s, `.github/copilot-instructions.md`, `uv.lock`

- [ ] **Step 1: Bump versions** — set `version = "0.7.0"` in `packages/ocx-model-core/pyproject.toml` and `__version__ = "0.7.0"` in `ocx_model_core/__init__.py`; set `version = "0.8.0"` / `__version__ = "0.8.0"` for ocx-model-validator. Then run `uv lock`.

- [ ] **Step 2: `packages/ocx-model-core/CHANGELOG.md`** — insert above `## 0.6.1`:

```markdown
## 0.7.0 — <today's date>

### Added

- Schema conversion of OCX 3.0.0 / 3.0.1 / 3.1.0 / 3.2.0 models to 3.2.0:
  `open_conversion(src)` (edit `session.ir`, then `session.write(dst)`) and
  `convert(src, dst)`. Lossless: values without a 3.2.0 home and placeholders
  for newly required fields are reported in `ConversionResult.dropped` /
  `.synthesized`; the output is XSD-validated before it is kept.
- `ocx_model_core.upgrade` (rule-driven binding upgrader) and
  `ocx_model_core.serializers` (IR overlay, choice-order restoration).
- `ConversionError(ValueError)`.

### Fixed

- OCX 3.0.x HalfRoundBar `Width` and OCX < 3.2.0 SuperElliptical
  `Width`/`Height` are now read as `diameter` / `major_diameter` /
  `minor_diameter` (legacy super-elliptical holes gain geometry).
```

- [ ] **Step 3: `packages/ocx-model-validator/CHANGELOG.md`** — insert above `## 0.7.0`:

```markdown
## 0.8.0 — <today's date>

### Added

- `validator convert MODEL [-o OUT] [--target VERSION] [--no-validate] [--force]`:
  convert an OCX 3.x model to the latest schema (default output
  `<stem>_v320.3docx` beside the model). Exit codes: 0 converted,
  1 output invalid (kept only with `--force`), 2 cannot convert,
  3 cannot write.
```

- [ ] **Step 4: READMEs** — append to `packages/ocx-model-core/README.md`:

````markdown

## Converting models to the latest schema

```python
from ocx_model_core import convert, open_conversion
from ocx_model_core.model.ir import Quantity

result = convert("model.3docx", "model_v320.3docx")   # 3.0.x / 3.1.0 / 3.2.0 → 3.2.0
print(result.valid, len(result.dropped), len(result.synthesized))

session = open_conversion("model.3docx")               # edit the IR on the way
session.ir.plates["p1"].thickness = Quantity(14.0, "Umm")
session.write("model_v320.3docx")
```

Owned IR fields (scantlings, materials, sections, names, refs) are written
back when edited; everything else is carried over from the source. Values
with no 3.2.0 home and placeholders for newly required fields are reported,
never silently lost.
````

and in `packages/ocx-model-validator/README.md` change the description's first sentence to list conversion:

```markdown
Validate OCX `.3docx` ship model files: schema validation, model reports
(frame table, compartments, panels, plates, stiffeners, brackets, pillars,
BOM), conversion to the latest OCX schema (`validator convert`) and the
`validator` / `ocx-validate` CLI. The `ocx-mcp` MCP server
lives in [OCXStandard/ocx-mcp](https://github.com/OCXStandard/ocx-mcp).
```

- [ ] **Step 5: `.github/copilot-instructions.md`** — in the layout tree, under `writeback.py`, add:

```
│   │       ├── convert.py       ← open_conversion/convert: OCX 3.x → latest schema
│   │       ├── upgrade/         ← rule-driven binding → binding upgrader (rules.py, engine.py)
│   │       ├── serializers/     ← IR overlay onto the upgraded tree + choice-order restore
```

and in the CLI block, after the `validator validate rules` entry:

```bash
# Convert OCX 3.0.x/3.1.0/3.2.0 to the latest schema (exit 0 ok / 1 output invalid / 2 cannot convert / 3 cannot write)
validator convert model.3docx [-o out.3docx] [--target 3.2.0] [--no-validate] [--force]
```

- [ ] **Step 6: Verify and commit**

Run: `uv run pytest -q` → all pass. Run: `uv run validator convert tests/data/integrity/TR02_TC01_ai3dx.3docx -o $env:TEMP\tc01_v320.3docx` → exit 0, prints `valid`.

```bash
git add packages/ocx-model-core packages/ocx-model-validator .github/copilot-instructions.md uv.lock
git commit -m "docs: schema conversion; bump ocx-model-core 0.7.0, ocx-model-validator 0.8.0" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

## Spec coverage

| Spec item | Task |
|---|---|
| Upgrader rules, drops, enum maps, synthesis, `ConversionError`, same-version passthrough | 2 |
| Builder legacy fallbacks | 1 |
| Serializer base/factory/fields/mappers/v32 overlay (edit, add, structural add error, delete, minimal write, inherited functionType) | 3 |
| Choice-order restoration | 4 |
| `open_conversion` / `convert` / `ConversionResult`, temp-file + validate + force | 5 |
| CLI `validator convert`, default name, exit codes 0/1/2/3 | 6 |
| Acceptance criteria 1–4, idempotence, family guard, 3.0.0 under `integration` | 7 |
| Docs | 8 |
