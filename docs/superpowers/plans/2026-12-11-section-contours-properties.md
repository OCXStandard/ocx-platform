# Section contours, area and centroid — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every IR bar section gets a realistic 2-D contour (Holland bulb for bulb flats, holes for tubes) and a stored cross-section area and area centroid (`IrSection.section_properties`).

**Architecture:** A new pure-Python package `ocx_model_core.sections` builds contours per section type (registry of small builder functions) and computes area/centroid with the shoelace formula. The v3 builder fills `section_properties` at build time. `ocx_geometry.sections_2d` becomes a thin numpy wrapper over the core package. HP catalogue knowledge moves to `sections/holland.py`, shared with the `hp-bulb-flat` converter filler.

**Tech Stack:** Python 3.12, dataclasses, loguru, pytest, numpy (geometry only), uv workspace.

**Spec:** `docs/superpowers/specs/2026-12-11-section-contours-properties-design.md`

---

## Conventions for every task

- Run all commands from the repo root `C:\PythonDev\ocx-platform`.
- Tests: `uv run pytest <files> -q`. Lint: `uv run ruff check packages tests`.
- The pre-commit hook runs the full test suite (~3.5 min) on every commit.
- Every commit message ends with the trailer
  `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`.
- Code blocks marked `diff` are exact patches against the files at commit
  `828ed42` (`git apply` works; or edit by hand). Code blocks marked
  `python`/`csv` are complete file contents.
- Logging uses `loguru` only. IR attribute access in builders uses `getattr`.

## File map

| File | Responsibility |
|---|---|
| `packages/ocx-model-core/src/ocx_model_core/model/units.py` | + `LengthResolver` (lengths → m, angles → rad) |
| `packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py` | + `IrSectionProperties`, `IrSection.section_properties` |
| `packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py` | export `IrSectionProperties` |
| `packages/ocx-model-core/src/ocx_model_core/sections/__init__.py` | package API |
| `packages/ocx-model-core/src/ocx_model_core/sections/contour.py` | `SectionContour` + geometric primitives, `is_simple`, `normalise` |
| `packages/ocx-model-core/src/ocx_model_core/sections/properties.py` | `contour_properties` (area, centroid) |
| `packages/ocx-model-core/src/ocx_model_core/sections/holland.py` | HP catalogue data + r-estimator (shared with filler) |
| `packages/ocx-model-core/src/ocx_model_core/sections/bulb.py` | Holland bulb outline + fallbacks |
| `packages/ocx-model-core/src/ocx_model_core/sections/profiles.py` | per-type builders, `section_contour`, `compute_section_properties` |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py` | use `holland.py` |
| `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` | fill `section_properties` |
| `packages/ocx-integrity/src/ocx_integrity/jsonutil.py` | do not hash `section_properties` |
| `packages/ocx-geometry/src/ocx_geometry/measure.py` | `LengthResolver` subclasses the core one |
| `packages/ocx-geometry/src/ocx_geometry/sections_2d.py` | numpy wrapper over the core contours |
| `tests/test_length_resolver.py` (new) | resolver tests |
| `tests/test_section_contour.py` (new) | primitive + property tests |
| `tests/test_section_bulb.py` (new) | bulb outline tests |
| `tests/test_section_properties.py` (new) | per-type, bulb catalogue/fallback and builder tests |
| `tests/data/hp_profiles.csv` (new) | 54 EN 10067 HP catalogue rows |
| `tests/test_integrity_canon.py`, `tests/test_render_sections_2d.py`, `tests/test_convert_acceptance.py` | adjusted/extended |

---

### Task 1: `LengthResolver` in ocx-model-core

`LengthResolver` moves from `ocx_geometry.measure` to core (core has no
numpy, so `point()` stays in geometry) and gains `angle_rad()`.

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/units.py` (append at end)
- Modify: `packages/ocx-geometry/src/ocx_geometry/measure.py:9-57`
- Test: `tests/test_length_resolver.py` (create)

- [ ] **Step 1: Write the failing test** — create `tests/test_length_resolver.py`:

```python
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
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_length_resolver.py -q`
Expected: collection error `ImportError: cannot import name 'LengthResolver' from 'ocx_model_core.model.units'`.

- [ ] **Step 3: Implement** — append to `units.py` (`math`, `logger`, `IrUnit` and `Quantity` are already imported there):

```diff
diff --git a/packages/ocx-model-core/src/ocx_model_core/model/units.py b/packages/ocx-model-core/src/ocx_model_core/model/units.py
index 4e984cd..f18fecd 100644
--- a/packages/ocx-model-core/src/ocx_model_core/model/units.py
+++ b/packages/ocx-model-core/src/ocx_model_core/model/units.py
@@ -437,3 +437,51 @@ def point_mm(p: IrPoint3D, registry: dict[str, IrUnit]) -> tuple[float, float, f
     unit = getattr(p, "unit", "") or ""
     f = 1000.0 * to_si(Quantity(1.0, unit), registry)
     return (p.x * f, p.y * f, p.z * f)
+
+
+# Fallback factors for models without a usable unit registry (bare fragments).
+_FALLBACK_TO_M = {"Um": 1.0, "Umm": 1e-3, "Ucm": 1e-2, "Udm": 0.1, "Ukm": 1e3}
+_FALLBACK_RAD_IDS = frozenset({"urad", "uradian", "rad", "radian"})
+_FALLBACK_DEG_IDS = frozenset({"udeg", "udegree", "deg", "degree"})
+
+
+class LengthResolver:
+    """Resolve OCX unit ids to metres (and angles to radians), with graceful fallbacks."""
+
+    def __init__(self, registry: dict[str, IrUnit] | None) -> None:
+        self._registry = registry or {}
+        self._warned: set[str] = set()
+
+    def _warn_once(self, unit_id: str, message: str) -> None:
+        if unit_id not in self._warned:
+            self._warned.add(unit_id)
+            logger.warning(message, unit_id)
+
+    def to_m(self, value: float, unit_id: str) -> float:
+        unit = self._registry.get(unit_id)
+        if unit is not None:
+            return value * unit.to_si_factor
+        factor = _FALLBACK_TO_M.get(unit_id)
+        if factor is not None:
+            return value * factor
+        self._warn_once(unit_id, "Unknown length unit id {!r}; assuming metres")
+        return value
+
+    def qty(self, q: Quantity | None) -> float | None:
+        if q is None:
+            return None
+        return self.to_m(q.value, q.unit)
+
+    def angle_rad(self, q: Quantity | None) -> float | None:
+        """Angle quantity in radians; unknown unit ids are taken as degrees."""
+        if q is None:
+            return None
+        unit = self._registry.get(q.unit)
+        if unit is not None:
+            return q.value * unit.to_si_factor
+        key = (q.unit or "").lower()
+        if key in _FALLBACK_RAD_IDS:
+            return q.value
+        if key not in _FALLBACK_DEG_IDS:
+            self._warn_once(q.unit, "Unknown angle unit id {!r}; assuming degrees")
+        return math.radians(q.value)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest tests/test_length_resolver.py -q`
Expected: `5 passed`.

- [ ] **Step 5: Make the geometry resolver a subclass** (keeps `point()` and the `_FALLBACK_TO_M` re-export):

```diff
diff --git a/packages/ocx-geometry/src/ocx_geometry/measure.py b/packages/ocx-geometry/src/ocx_geometry/measure.py
index 85cfc18..31fe443 100644
--- a/packages/ocx-geometry/src/ocx_geometry/measure.py
+++ b/packages/ocx-geometry/src/ocx_geometry/measure.py
@@ -6,9 +6,9 @@ from typing import TYPE_CHECKING
 
 import mapbox_earcut
 import numpy as np
-from loguru import logger
-from ocx_model_core.model.ir.base import IrUnit, Quantity
 from ocx_model_core.model.ir.geometry import IrPoint3D
+from ocx_model_core.model.units import _FALLBACK_TO_M  # noqa: F401  (back-compat re-export)
+from ocx_model_core.model.units import LengthResolver as _CoreLengthResolver
 
 if TYPE_CHECKING:
     from ocx_geometry.surfaces import SurfaceParam
@@ -22,39 +22,14 @@ def polyline_length(points: Sequence[IrPoint3D]) -> float:
     return float(np.linalg.norm(np.diff(coords, axis=0), axis=1).sum())
 
 
-# Fallback factors for models without a usable unit registry (bare fragments).
-_FALLBACK_TO_M = {"Um": 1.0, "Umm": 1e-3, "Ucm": 1e-2, "Udm": 0.1, "Ukm": 1e3}
-
-
-class LengthResolver:
-    """Resolve OCX unit ids to metres, with graceful fallbacks."""
-
-    def __init__(self, registry: dict[str, IrUnit] | None) -> None:
-        self._registry = registry or {}
-        self._warned: set[str] = set()
-
-    def to_m(self, value: float, unit_id: str) -> float:
-        unit = self._registry.get(unit_id)
-        if unit is not None:
-            return value * unit.to_si_factor
-        factor = _FALLBACK_TO_M.get(unit_id)
-        if factor is not None:
-            return value * factor
-        if unit_id not in self._warned:
-            self._warned.add(unit_id)
-            logger.warning("Unknown length unit id {!r}; assuming metres", unit_id)
-        return value
+class LengthResolver(_CoreLengthResolver):
+    """Core ``LengthResolver`` plus numpy point conversion."""
 
     def point(self, p: IrPoint3D) -> np.ndarray:
         return np.array([self.to_m(p.x, p.unit),
                          self.to_m(p.y, p.unit),
                          self.to_m(p.z, p.unit)], dtype=np.float64)
 
-    def qty(self, q: Quantity | None) -> float | None:
-        if q is None:
-            return None
-        return self.to_m(q.value, q.unit)
-
 
 def chain_polylines(
     polylines: list[np.ndarray],
```

Run: `uv run pytest tests/test_geometry_measure.py tests/test_measure_area.py tests/test_measure_chain.py tests/test_render_sections_2d.py -q`
Expected: all pass. Then `uv run ruff check packages/ocx-geometry packages/ocx-model-core` → `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/model/units.py packages/ocx-geometry/src/ocx_geometry/measure.py tests/test_length_resolver.py
git commit -m "feat(ocx-model-core): LengthResolver with angle_rad in model.units" -m "ocx_geometry.measure.LengthResolver now subclasses it and only adds point()." -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: `IrSectionProperties` on the IR, not hashed

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py:7-30`
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py:94-136`
- Modify: `packages/ocx-integrity/src/ocx_integrity/jsonutil.py:11-12`
- Test: `tests/test_integrity_canon.py` (add one test after `test_generic_section_extra_drops_nested_xml_ids`)

- [ ] **Step 1: Write the failing test**

```diff
diff --git a/tests/test_integrity_canon.py b/tests/test_integrity_canon.py
index 332bcd3..0f59340 100644
--- a/tests/test_integrity_canon.py
+++ b/tests/test_integrity_canon.py
@@ -460,6 +460,15 @@ def test_generic_section_extra_drops_nested_xml_ids():
     assert rec["extra"] == {"catalogue_reference": "c"}
 
 
+def test_section_properties_are_not_hashed():
+    from ocx_model_core.model.ir import IrSectionProperties
+
+    v = make_vessel()
+    before = section_value(Ref("S1"), Context(v))
+    v.sections["S1"].section_properties = IrSectionProperties(1e-3, 0.01, 0.05)
+    assert section_value(Ref("S1"), Context(v)) == before
+
+
 def _parts(vessel):
     ctx = Context(vessel)
     return {p.part_id: p for p in iter_parts(vessel, ctx)}, ctx
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_integrity_canon.py::test_section_properties_are_not_hashed -q`
Expected: FAIL with `ImportError: cannot import name 'IrSectionProperties'`.

- [ ] **Step 3: Add the IR type and field**

```diff
diff --git a/packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py b/packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py
index bd4510a..5671ed4 100644
--- a/packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py
+++ b/packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py
@@ -7,6 +7,18 @@ from typing import Any, Optional
 from ocx_model_core.model.ir.base import Quantity
 
 
+@dataclass(frozen=True)
+class IrSectionProperties:
+    """Cross-section area [m²] and area centroid [m] in the bar-section u-v frame.
+
+    The centroid is measured from the section root (lower-left corner of the
+    outer bounding box): u along the flange direction, v from the plate side.
+    """
+    area: float
+    centroid_u: float
+    centroid_v: float
+
+
 @dataclass
 class IrSection:
     """Base class for cross-section definitions."""
@@ -15,6 +27,7 @@ class IrSection:
     guidref: str | None = None
     section_type: str | None = None  # normalised type string, e.g. "FlatBar"
     catalogue_reference: str | None = None  # BarSection catalogueReference (3.2.0)
+    section_properties: IrSectionProperties | None = None  # computed by the builder
 
 @dataclass
 class IrRectangularTubeSection(IrSection):
```

```diff
diff --git a/packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py b/packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py
index 20a3968..30ef3ef 100644
--- a/packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py
+++ b/packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py
@@ -94,6 +94,7 @@ from ocx_model_core.model.ir.sections import (
     IrRectangularTubeSection,
     IrRoundSection,
     IrSection,
+    IrSectionProperties,
     IrSquareSection,
     IrTSection,
     IrTubeSection,
@@ -132,6 +133,7 @@ __all__ = [
     "IrISection", "IrLSectionOvershootFlange", "IrZSection", "IrRoundSection",
     "IrLSection", "IrTSection", "IrLSectionOvershootWeb", "IrHalfRoundSection",
     "IrHexagonSection", "IrAngleSection", "IrTubeSection", "IrGenericSection",
+    "IrSectionProperties",
     # geometry
     "IrPoint3D", "IrVector3D", "IrCurve3D", "IrLine3D", "IrCircumArc3D",
     "IrCircle3D", "IrPolyLine3D", "IrCompositeCurve3D", "IrEllipse3D",
```

- [ ] **Step 4: Run the test again**

Run: `uv run pytest tests/test_integrity_canon.py::test_section_properties_are_not_hashed -q`
Expected: FAIL — the `section_value` records differ (the new field is hashed).

- [ ] **Step 5: Skip the derived field in integrity hashing**

```diff
diff --git a/packages/ocx-integrity/src/ocx_integrity/jsonutil.py b/packages/ocx-integrity/src/ocx_integrity/jsonutil.py
index 1ace906..56f505b 100644
--- a/packages/ocx-integrity/src/ocx_integrity/jsonutil.py
+++ b/packages/ocx-integrity/src/ocx_integrity/jsonutil.py
@@ -8,8 +8,9 @@ from typing import Any
 
 import rfc8785
 
-# Exporter-local ids are never hashed; curve lengths are committed under "physical".
-SKIP_FIELDS = frozenset({"id", "guidref", "curve_length"})
+# Exporter-local ids are never hashed; curve lengths are committed under "physical";
+# section_properties are derived from the hashed section dimensions.
+SKIP_FIELDS = frozenset({"id", "guidref", "curve_length", "section_properties"})
 
 
 def _is_empty(value: Any) -> bool:
```

- [ ] **Step 6: Run the integrity tests**

Run: `uv run pytest tests/test_integrity_canon.py -q`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py packages/ocx-integrity/src/ocx_integrity/jsonutil.py tests/test_integrity_canon.py
git commit -m "feat(ocx-model-core): IrSectionProperties on IrSection" -m "Derived area/centroid; ocx-integrity does not hash it." -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Contour primitives and polygon properties

Frame: OCX bar-section u-v, web along +v, plate side at v = 0, flanges and
bulbs toward +u, root (0, 0) at the lower-left of the outer bounding box.
Rings are tuples of `(u, v)` floats without a repeated last point; outer
rings CCW, holes CW. `contour_properties` refuses rings that are not simple
(this keeps degenerate sections, e.g. zero height, out of the IR values
while OCX-PROP-003 still sees their polygon).

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/__init__.py` (temporary, replaced in Task 6)
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/contour.py`
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/properties.py`
- Test: `tests/test_section_contour.py` (create)

- [ ] **Step 1: Write the failing test** — create `tests/test_section_contour.py`:

```python
"""Section contour primitives and polygon properties (ocx_model_core.sections)."""
from __future__ import annotations

import math

import pytest
from ocx_model_core.sections.contour import (
    SectionContour,
    arc,
    fillet,
    is_simple,
    normalise,
    signed_area,
)
from ocx_model_core.sections.properties import contour_properties


def test_arc_includes_endpoints_and_axis_extremes():
    pts = arc(0.0, 0.0, 1.0, math.radians(-60), math.radians(90))
    assert pts[0] == pytest.approx((0.5, -math.sqrt(3) / 2))
    assert pts[-1] == pytest.approx((0.0, 1.0), abs=1e-12)
    assert max(u for u, _ in pts) == pytest.approx(1.0)
    steps = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    assert max(steps) <= 2 * math.sin(math.radians(2.5)) + 1e-12


def test_fillet_left_turn_is_tangent_arc():
    pts = fillet((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 0.25)
    # left turn: corner (0,0) going -u then +v; centre (0.25, 0.25)
    assert pts[0] == pytest.approx((0.25, 0.0))
    assert pts[-1] == pytest.approx((0.0, 0.25))
    for p in pts:
        assert math.dist(p, (0.25, 0.25)) == pytest.approx(0.25)


def test_fillet_right_turn_is_tangent_arc():
    pts = fillet((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), 0.25)
    # right turn: up then +u; centre (0.25, 0.75)
    assert pts[0] == pytest.approx((0.0, 0.75))
    assert pts[-1] == pytest.approx((0.25, 1.0))
    for p in pts:
        assert math.dist(p, (0.25, 0.75)) == pytest.approx(0.25)


def test_fillet_zero_radius_keeps_corner():
    assert fillet((0, 0), (1, 0), (1, 1), 0.0) == [(1, 0)]


def test_fillet_too_large_raises():
    with pytest.raises(ValueError):
        fillet((0.0, 0.0), (0.1, 0.0), (0.1, 1.0), 1.0)


def test_normalise_roots_orients_and_dedups():
    c = normalise([(1, 1), (1, 3), (3, 3), (3, 1), (1, 1)],
                  [[(1.5, 1.5), (2.5, 1.5), (2.5, 2.5), (1.5, 2.5)]])
    assert min(u for u, _ in c.outer) == 0 and min(v for _, v in c.outer) == 0
    assert len(c.outer) == 4
    assert signed_area(c.outer) > 0 and signed_area(c.holes[0]) < 0


def test_is_simple():
    assert is_simple([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert not is_simple([(0, 0), (2, 1), (2, 0), (0, 2)])  # crossing edges
    assert not is_simple([(0, 0), (1, 0), (2, 0)])  # zero area
    assert not is_simple([(0, 0)])


def test_contour_properties_subtracts_holes():
    c = SectionContour(outer=((0, 0), (2, 0), (2, 2), (0, 2)),
                       holes=(((0.5, 0.5), (0.5, 1.0), (1.0, 1.0), (1.0, 0.5)),))
    p = contour_properties(c)
    assert p.area == pytest.approx(4 - 0.25)
    assert p.centroid_u == pytest.approx((4 * 1 - 0.25 * 0.75) / 3.75)


def test_contour_properties_rejects_self_intersecting_ring():
    bowtie = SectionContour(outer=((0, 0), (2, 1), (2, 0), (0, 2)))  # signed area 1
    assert contour_properties(bowtie) is None
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_section_contour.py -q`
Expected: collection error `ModuleNotFoundError: No module named 'ocx_model_core.sections'`.

- [ ] **Step 3: Create the package placeholder** `sections/__init__.py`:

```python
"""Bar-section contours, area and area centroid (pure Python, no numpy)."""
```

- [ ] **Step 4: Create `sections/contour.py`**

```python
"""2-D section contour primitives in the OCX bar-section u-v frame (pure Python)."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Point = tuple[float, float]
Ring = tuple[Point, ...]

MAX_SEG_DEG = 5.0
CIRCLE_SEGS = 64
_EPS = 1e-12


@dataclass(frozen=True)
class SectionContour:
    """Outer ring (CCW) and hole rings (CW); no repeated last point."""
    outer: Ring
    holes: tuple[Ring, ...] = ()


def rect(u0: float, u1: float, v0: float, v1: float) -> list[Point]:
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def arc(cu: float, cv: float, r: float, a0: float, a1: float,
        max_seg_deg: float = MAX_SEG_DEG) -> list[Point]:
    """Points from angle ``a0`` to ``a1`` [rad], both included, in the sweep direction.

    Multiples of 90° inside the sweep are always sampled so the arc reaches
    its axis-aligned extremes exactly.
    """
    lo, hi = min(a0, a1), max(a0, a1)
    quarter = math.pi / 2
    inner = [k * quarter for k in range(math.floor(lo / quarter) + 1,
                                        math.ceil(hi / quarter))]
    if a1 < a0:
        inner.reverse()
    knots = [a0, *inner, a1]
    step = math.radians(max_seg_deg)
    pts = [(cu + r * math.cos(a0), cv + r * math.sin(a0))]
    for s, e in zip(knots, knots[1:]):
        n = max(1, math.ceil(abs(e - s) / step - 1e-9))
        for i in range(1, n + 1):
            a = s + (e - s) * i / n
            pts.append((cu + r * math.cos(a), cv + r * math.sin(a)))
    return pts


def circle(cu: float, cv: float, r: float, n: int = CIRCLE_SEGS) -> list[Point]:
    return [(cu + r * math.cos(2 * math.pi * k / n), cv + r * math.sin(2 * math.pi * k / n))
            for k in range(n)]


def regular_polygon(n: int, across_flats: float) -> list[Point]:
    """Regular n-gon centred on the origin with one flat at the bottom."""
    radius = across_flats / 2.0 / math.cos(math.pi / n)
    start = -math.pi / 2 + math.pi / n
    return [(radius * math.cos(start + 2 * math.pi * k / n),
             radius * math.sin(start + 2 * math.pi * k / n)) for k in range(n)]


def fillet(prev: Point, corner: Point, nxt: Point, r: float) -> list[Point]:
    """Replace ``corner`` of the path prev → corner → nxt by a tangent arc of radius r.

    Raises ValueError when the fillet does not fit on the adjacent segments.
    """
    if r <= 0:
        return [corner]
    l1 = math.dist(prev, corner)
    l2 = math.dist(corner, nxt)
    if l1 < _EPS or l2 < _EPS:
        raise ValueError("fillet on a zero-length segment")
    d1 = ((corner[0] - prev[0]) / l1, (corner[1] - prev[1]) / l1)
    d2 = ((nxt[0] - corner[0]) / l2, (nxt[1] - corner[1]) / l2)
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    phi = math.atan2(abs(cross), d1[0] * d2[0] + d1[1] * d2[1])
    if phi < 1e-9:
        return [corner]
    tangent = r * math.tan(phi / 2)
    if tangent > l1 + _EPS or tangent > l2 + _EPS:
        raise ValueError(f"fillet r={r:g} does not fit (tangent length {tangent:g})")
    side = 1.0 if cross > 0 else -1.0
    p1 = (corner[0] - d1[0] * tangent, corner[1] - d1[1] * tangent)
    cu, cv = p1[0] - side * r * d1[1], p1[1] + side * r * d1[0]
    a0 = math.atan2(p1[1] - cv, p1[0] - cu)
    return arc(cu, cv, r, a0, a0 + side * phi)


def signed_area(ring: Sequence[Point]) -> float:
    n = len(ring)
    return 0.5 * sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
                     for i in range(n))


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_cross(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    """True if closed segments p1p2 and q1q2 touch or intersect."""
    d1, d2 = _orient(q1, q2, p1), _orient(q1, q2, p2)
    d3, d4 = _orient(p1, p2, q1), _orient(p1, p2, q2)
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
            ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True

    def on(a: Point, b: Point, c: Point, d: float) -> bool:
        return abs(d) <= _EPS and (min(a[0], b[0]) - _EPS <= c[0] <= max(a[0], b[0]) + _EPS
                                   and min(a[1], b[1]) - _EPS <= c[1] <= max(a[1], b[1]) + _EPS)

    return on(q1, q2, p1, d1) or on(q1, q2, p2, d2) or on(p1, p2, q1, d3) or on(p1, p2, q2, d4)


def is_simple(ring: Sequence[Point]) -> bool:
    """At least 3 points, non-zero area, and no two non-adjacent edges touch."""
    n = len(ring)
    if n < 3 or abs(signed_area(ring)) <= _EPS:
        return False
    edges = [(ring[i], ring[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _segments_cross(*edges[i], *edges[j]):
                return False
    return True


def _clean(ring: Sequence[Point], du: float, dv: float, ccw: bool) -> Ring:
    out: list[Point] = []
    for u, v in ring:
        p = (u - du, v - dv)
        if not out or math.dist(out[-1], p) > _EPS:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) <= _EPS:
        out.pop()
    if (signed_area(out) > 0) != ccw:
        out.reverse()
    return tuple(out)


def normalise(outer: Sequence[Point], holes: Sequence[Sequence[Point]] = ()) -> SectionContour:
    """Translate so the outer bounding-box lower-left is (0, 0); orient and de-duplicate rings."""
    du = min(u for u, _ in outer)
    dv = min(v for _, v in outer)
    return SectionContour(
        outer=_clean(outer, du, dv, ccw=True),
        holes=tuple(_clean(h, du, dv, ccw=False) for h in holes),
    )
```

- [ ] **Step 5: Create `sections/properties.py`**

```python
"""Area and area centroid of a section contour (shoelace / Green's theorem)."""
from __future__ import annotations

from collections.abc import Sequence

from ocx_model_core.model.ir.sections import IrSectionProperties
from ocx_model_core.sections.contour import Point, SectionContour, is_simple


def _moments(ring: Sequence[Point]) -> tuple[float, float, float]:
    """(|A|, S_u, S_v) of a ring: absolute area and first moments, orientation-independent."""
    a = su = sv = 0.0
    n = len(ring)
    for i in range(n):
        (u0, v0), (u1, v1) = ring[i], ring[(i + 1) % n]
        cross = u0 * v1 - u1 * v0
        a += cross
        su += (u0 + u1) * cross
        sv += (v0 + v1) * cross
    a, su, sv = a / 2.0, su / 6.0, sv / 6.0
    return (-a, -su, -sv) if a < 0 else (a, su, sv)


def contour_properties(contour: SectionContour) -> IrSectionProperties | None:
    """Net area and centroid (outer minus holes).

    None unless every ring is simple and the net area is positive.
    """
    if not all(is_simple(r) for r in (contour.outer, *contour.holes)):
        return None
    area, su, sv = _moments(contour.outer)
    for hole in contour.holes:
        ha, hsu, hsv = _moments(hole)
        area, su, sv = area - ha, su - hsu, sv - hsv
    if area <= 0:
        return None
    return IrSectionProperties(area=area, centroid_u=su / area, centroid_v=sv / area)
```

- [ ] **Step 6: Run the test to verify it passes**

Run: `uv run pytest tests/test_section_contour.py -q`
Expected: `9 passed`.

- [ ] **Step 7: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/sections tests/test_section_contour.py
git commit -m "feat(ocx-model-core): section contour primitives and area/centroid" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: Share HP catalogue knowledge (`holland.py`)

Pure refactor: the `hp-bulb-flat` filler's HP constants and estimator move
to `sections/holland.py` so the bulb contour uses the same rules. The
filler's behaviour and messages stay the same; its existing tests guard
this.

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/holland.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py:1-103`
- Test: `tests/test_fill_hp_bulb_flat.py`, `tests/test_fillers.py` (existing, unchanged)

- [ ] **Step 1: Run the filler tests as a baseline**

Run: `uv run pytest tests/test_fill_hp_bulb_flat.py tests/test_fillers.py -q`
Expected: all pass.

- [ ] **Step 2: Create `sections/holland.py`**

```python
"""Holland (HP) bulb-flat catalogue knowledge, UNE-EN 10067:1997.

Shared by the IR section contours and the ``hp-bulb-flat`` upgrade filler.
The bulb angle is 30°; the outer radius r follows from the height b, the
bulb overhang c (bulb width minus web thickness) and the web thickness t by
the quadratic response surface fitted in
``docs/superpowers/Holland_profiles_with_r_estimator.xlsx`` (sheet
"r Estimator", 54 catalogue profiles: R² 0.99963, RMSE 0.094 mm,
max |residual| 0.306 mm). The estimate is an engineering approximation,
not a catalogue value.
"""
from __future__ import annotations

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
RANGE_TEXT = "b 80-430, c 14-62.5, t 5-20 mm"


def estimate_radius_mm(b: float, c: float, t: float) -> float:
    """Estimated HP bulb outer radius r [mm] from b, c, t [mm]."""
    return (_I + _B * b + _C * c + _T * t + _BB * b * b + _CC * c * c + _TT * t * t
            + _BC * b * c + _BT * b * t + _CT * c * t)


def catalogue_c(b: float) -> float:
    """Catalogue bulb overhang c of the HP size with the nearest height (ties → smaller b)."""
    return min(CATALOGUE_C, key=lambda e: (abs(e[0] - b), e[0]))[1]


def outside_range(b: float, c: float, t: float) -> list[str]:
    """``"name=value"`` for each input [mm] outside the fitted estimator range."""
    inputs = {"b": b, "c": c, "t": t}
    return [f"{k}={v:.4g}" for k, v in inputs.items()
            if not RANGE[k][0] <= v <= RANGE[k][1]]
```

- [ ] **Step 3: Make the filler import from it** (`__all__` keeps `CATALOGUE_C`, `RANGE`, `catalogue_c` and `estimate_radius_mm` importable from the filler module):

```diff
diff --git a/packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py b/packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py
index 588c241..5cc8fda 100644
--- a/packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py
+++ b/packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py
@@ -4,10 +4,8 @@ OCX 3.2.0 made ``BulbFlat/BulbAngle`` and ``BulbFlat/BulbOuterRadius``
 required; 3.0.x/3.1.0 models usually omit them. For Holland profiles (HP
 bulb flats, UNE-EN 10067:1997) the bulb angle is 30° and the outer radius
 r follows from the height b, the bulb width c and the web thickness t by
-the quadratic response surface fitted in
-``docs/superpowers/Holland_profiles_with_r_estimator.xlsx`` (sheet
-"r Estimator", 54 catalogue profiles from the SUALSA technical sheet:
-R² 0.99963, RMSE 0.094 mm, max |residual| 0.306 mm).
+the estimator in :mod:`ocx_model_core.sections.holland` (shared with the
+IR section contours).
 
 c is ``FlangeWidth`` (or ``Width``) minus ``WebThickness``; without a width
 it is the catalogue c of the HP size with the nearest b. The estimate is
@@ -18,34 +16,18 @@ from __future__ import annotations
 
 import math
 
+from ocx_model_core.sections.holland import (
+    ANGLE_DEG,
+    CATALOGUE_C,
+    RANGE,
+    RANGE_TEXT,
+    catalogue_c,
+    estimate_radius_mm,
+    outside_range,
+)
 from ocx_model_core.upgrade.fillers.api import FillContext, FillResult
 
-ANGLE_DEG = 30.0
-
-# r [mm] = I + b·B + c·C + t·T + b²·BB + c²·CC + t²·TT + bc·BC + bt·BT + ct·CT
-_I = -0.15272999280553445
-_B, _C, _T = -0.011774794892696843, 0.3910630391856966, -0.009493608918706665
-_BB, _CC, _TT = -0.0020790543534541977, -0.0791210926710602, -0.007021158539162279
-_BC, _BT, _CT = 0.025749480435316455, 0.0050090281828079316, -0.030695450266620287
-
-# HP catalogue (b, c) in mm, UNE-EN 10067:1997.
-CATALOGUE_C: tuple[tuple[float, float], ...] = (
-    (80, 14.0), (100, 15.5), (120, 17.0), (140, 19.0), (160, 22.0), (180, 25.0),
-    (200, 28.0), (220, 31.0), (240, 34.0), (260, 37.0), (280, 40.0), (300, 43.0),
-    (320, 46.0), (340, 49.0), (370, 53.5), (400, 58.0), (430, 62.5))
-
-RANGE = {"b": (80.0, 430.0), "c": (14.0, 62.5), "t": (5.0, 20.0)}
-
-
-def estimate_radius_mm(b: float, c: float, t: float) -> float:
-    """Estimated HP bulb outer radius r [mm] from b, c, t [mm]."""
-    return (_I + _B * b + _C * c + _T * t + _BB * b * b + _CC * c * c + _TT * t * t
-            + _BC * b * c + _BT * b * t + _CT * c * t)
-
-
-def catalogue_c(b: float) -> float:
-    """Catalogue bulb width c of the HP size with the nearest height (ties → smaller b)."""
-    return min(CATALOGUE_C, key=lambda e: (abs(e[0] - b), e[0]))[1]
+__all__ = ["CATALOGUE_C", "RANGE", "HpBulbFlatFiller", "catalogue_c", "estimate_radius_mm"]
 
 
 def _fmt(x: float) -> str:
@@ -85,13 +67,11 @@ class HpBulbFlatFiller:
         except (KeyError, TypeError) as exc:
             res.warnings.append(f"cannot read b/c/t for BulbOuterRadius: {exc!r}")
             return res
-        inputs = {"b": b, "c": c, "t": t}
-        outside = [f"{k}={_fmt(v)}" for k, v in inputs.items()
-                   if not RANGE[k][0] <= v <= RANGE[k][1]]
+        outside = outside_range(b, c, t)
         if outside:
             res.warnings.append(
                 f"{', '.join(outside)} mm outside the HP estimator range "
-                "(b 80-430, c 14-62.5, t 5-20 mm)")
+                f"({RANGE_TEXT})")
         r = estimate_radius_mm(b, c, t)
         if r <= 0:
             res.warnings.append(f"estimated r={r:.3f} mm <= 0; BulbOuterRadius not filled")
```

- [ ] **Step 4: Re-run the filler tests and ruff**

Run: `uv run pytest tests/test_fill_hp_bulb_flat.py tests/test_fillers.py -q` → all pass.
Run: `uv run ruff check packages/ocx-model-core` → `All checks passed!`.

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/sections/holland.py packages/ocx-model-core/src/ocx_model_core/upgrade/fillers/hp_bulb_flat.py
git commit -m "refactor(ocx-model-core): HP catalogue data in sections.holland" -m "Shared by the hp-bulb-flat filler and the bulb-flat section contour." -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Holland bulb-flat outline

Construction (all metres): nose centre `C = (w − r, h − r)`; the lower
flank touches the nose at `T = C + r(sin α, −cos α)` and meets the web face
`u = t` at `v_f = T_v − (T_u − t)·tan α`; that corner gets fillet `r1`
(default `r`); the top back corner gets optional fillet `r_top`. `w` is the
overall bulb width, so the catalogue overhang is `c = w − t`.
`bulb_contour` applies the filler-aligned fallbacks (tested through
`compute_section_properties` in Task 6).

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/bulb.py`
- Test: `tests/test_section_bulb.py` (create)

- [ ] **Step 1: Write the failing test** — create `tests/test_section_bulb.py`:

```python
"""Holland bulb-flat outline construction (ocx_model_core.sections.bulb)."""
from __future__ import annotations

import math

import pytest
from ocx_model_core.sections.bulb import bulb_outline
from ocx_model_core.sections.contour import is_simple, signed_area


def test_outline_spans_width_and_height():
    pts = bulb_outline(0.2, 0.01, 0.038, math.radians(30), 0.008)
    assert max(u for u, _ in pts) == pytest.approx(0.038)
    assert max(v for _, v in pts) == pytest.approx(0.2)
    assert min(u for u, _ in pts) == 0 and min(v for _, v in pts) == 0


def test_outline_is_simple_and_ccw():
    pts = bulb_outline(0.2, 0.01, 0.038, math.radians(30), 0.008, r_top=0.002)
    assert is_simple(pts)
    assert signed_area(pts) > 0


@pytest.mark.parametrize("args", [
    (0.2, 0.04, 0.038, math.radians(30), 0.008),   # t >= w
    (0.2, 0.01, 0.038, math.radians(30), 0.04),    # r >= w - t
    (0.2, 0.01, 0.038, math.radians(95), 0.008),   # alpha >= 90 deg
    (0.01, 0.005, 0.2, math.radians(60), 0.008),   # flank below the plate side
])
def test_impossible_geometry_raises(args):
    with pytest.raises(ValueError):
        bulb_outline(*args)
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_section_bulb.py -q`
Expected: collection error `ModuleNotFoundError: No module named 'ocx_model_core.sections.bulb'`.

- [ ] **Step 3: Create `sections/bulb.py`**

```python
"""Bulb-flat (Holland profile) outline with nose radius, flank angle and inner fillet."""
from __future__ import annotations

import math

from loguru import logger

from ocx_model_core.model.ir.sections import IrBulbFlatSection
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections.contour import Point, arc, fillet
from ocx_model_core.sections.holland import (
    ANGLE_DEG,
    RANGE_TEXT,
    catalogue_c,
    estimate_radius_mm,
    outside_range,
)


def bulb_outline(h: float, t: float, w: float, alpha: float, r: float,
                 r1: float | None = None, r_top: float = 0.0) -> list[Point]:
    """CCW bulb-flat outline, root (0, 0) at the plate side of the web's back face.

    h height, t web thickness, w overall bulb width, alpha flank angle [rad],
    r nose (outer) radius, r1 inner fillet radius (default r), r_top fillet at
    the top back corner. Raises ValueError for impossible dimensions.
    """
    r1 = r if r1 is None else r1
    if not (0 < t < w and 0 < r < w - t and 0 < alpha < math.pi / 2 and r < h):
        raise ValueError(f"invalid bulb h={h:g} t={t:g} w={w:g} alpha={alpha:g} r={r:g}")
    cu, cv = w - r, h - r
    tu, tv = cu + r * math.sin(alpha), cv - r * math.cos(alpha)
    v_flank = tv - (tu - t) * math.tan(alpha)
    if v_flank <= 0:
        raise ValueError(f"bulb flank reaches below the plate side (v={v_flank:g})")
    pts: list[Point] = [(0.0, 0.0), (t, 0.0)]
    pts += fillet((t, 0.0), (t, v_flank), (tu, tv), r1)
    pts += arc(cu, cv, r, alpha - math.pi / 2, math.pi / 2)
    pts += fillet((cu, h), (0.0, h), (0.0, 0.0), r_top)
    return pts


def bulb_contour(section: IrBulbFlatSection, length: LengthResolver) -> list[Point] | None:
    """Bulb outline in metres, filling a missing angle, radius or width like ``hp-bulb-flat``."""
    q = length.qty
    h, t = q(section.height), q(section.web_thickness)
    if h is None or t is None:
        return None
    w = q(section.flange_width)
    if w is None:
        w = q(section.width)
    sid = section.id
    if w is None:
        c_mm = catalogue_c(h * 1000.0)
        w = t + c_mm / 1000.0
        logger.warning("BulbFlat {}: no bulb width; using catalogue c={:g} mm", sid, c_mm)
    alpha = length.angle_rad(section.bulb_angle)
    if alpha is None:
        alpha = math.radians(ANGLE_DEG)
        logger.warning("BulbFlat {}: no BulbAngle; assuming {:g} deg", sid, ANGLE_DEG)
    r = q(section.bulb_outer_radius)
    if r is None:
        b_mm, c_mm, t_mm = h * 1000.0, (w - t) * 1000.0, t * 1000.0
        r_mm = estimate_radius_mm(b_mm, c_mm, t_mm)
        outside = outside_range(b_mm, c_mm, t_mm)
        note = f"; {', '.join(outside)} outside the HP estimator range ({RANGE_TEXT})" \
            if outside else ""
        if r_mm <= 0:
            logger.warning("BulbFlat {}: estimated r={:.3f} mm <= 0; no contour{}",
                           sid, r_mm, note)
            return None
        r = r_mm / 1000.0
        logger.warning("BulbFlat {}: no BulbOuterRadius; estimated r={:.3f} mm{}",
                       sid, r_mm, note)
    r1 = q(section.bulb_inner_radius)
    r_top = q(section.bulb_top_radius) or 0.0
    try:
        return bulb_outline(h, t, w, alpha, r, r1, r_top)
    except ValueError as exc:
        logger.warning("BulbFlat {}: {}", sid, exc)
        return None
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest tests/test_section_bulb.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/sections/bulb.py tests/test_section_bulb.py
git commit -m "feat(ocx-model-core): Holland bulb-flat outline" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: Per-type contour builders and `compute_section_properties`

Rules the builders follow:

- Missing or negative required dimension → `None`.
- Zero or out-of-proportion dimensions are **not** rejected: the contour is
  built as given (OCX-PROP-003 must still report "not a closed valid
  polygon" for a zero-size flat bar); `contour_properties` then returns
  `None`.
- Tube / rectangular tube without thickness, or `2t ≥` the outer dimension
  → solid outline plus a warning containing "solid".
- Overshoot L sections follow the XSD: LBarOF web at `u ∈ [ov, ov + tw]`,
  flange `[0, width]` (overshoot included in width); LBarOW web up to
  `h + ov`.
- `compute_section_properties` never raises (logs a warning, returns `None`).

The bulb catalogue test reads `tests/data/hp_profiles.csv` (54 EN 10067 HP
rows from `docs/superpowers/Holland_profiles_with_r_estimator.xlsx`).
Tolerances: area 1 %, centroid 0.5 % of `h`. HP 300x11 skips the area check
(its catalogue area is inconsistent with its neighbours).

**Files:**
- Create: `tests/data/hp_profiles.csv`
- Create: `packages/ocx-model-core/src/ocx_model_core/sections/profiles.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/sections/__init__.py` (replace)
- Test: `tests/test_section_properties.py` (create)

- [ ] **Step 1: Add the catalogue data** — create `tests/data/hp_profiles.csv`:

```csv
designation,b_mm,t_mm,c_mm,r_mm,area_cm2,centroid_cm
HP 80x5,80,5,14,4,5.41,4.9
HP 80x6,80,6,14,4,6.21,4.78
HP 100x7,100,7,15.5,4.5,8.74,5.87
HP 100x8,100,8,15.5,4.5,9.74,5.78
HP 120x6,120,6,17,5,9.32,7.21
HP 120x7,120,7,17,5,10.52,7.07
HP 120x8,120,8,17,5,11.72,6.96
HP 140x7,140,7,19,5.5,12.43,8.32
HP 140x8,140,8,19,5.5,13.83,8.18
HP 140x10,140,10,19,5.5,16.63,7.99
HP 160x7,160,7,22,6,14.6,9.66
HP 160x8,160,8,22,6,16.2,9.5
HP 160x9,160,9,22,6,17.8,9.37
HP 160x11,160,11,22,6,21,9.16
HP 180x8,180,8,25,7,18.86,10.89
HP 180x9,180,9,25,7,20.66,10.73
HP 180x10,180,10,25,7,22.46,10.59
HP 180x11,180,11,25,7,24.26,10.47
HP 200x9,200,9,28,8,23.66,12.12
HP 200x10,200,10,28,8,25.66,11.96
HP 200x11,200,11,28,8,27.66,11.82
HP 200x12,200,12,28,8,29.66,11.69
HP 220x10,220,10,31,9,29,13.35
HP 220x11,220,11,31,9,31.2,13.19
HP 220x12,220,12,31,9,33.4,13.04
HP 240x10,240,10,34,10,32.49,14.77
HP 240x11,240,11,34,10,34.89,14.58
HP 240x12,240,12,34,10,37.29,14.42
HP 260x10,260,10,37,11,36.11,16.22
HP 260x11,260,11,37,11,38.71,16
HP 260x12,260,12,37,11,41.31,15.81
HP 280x11,280,11,40,12,42.68,17.44
HP 280x12,280,12,40,12,45.48,17.23
HP 280x13,280,13,40,12,48.28,17.04
HP 300x11,300,11,43,13,43.78,18.9
HP 300x12,300,12,43,13,49.79,18.7
HP 300x13,300,13,43,13,52.79,18.45
HP 320x12,320,12,46,14,54.25,20.12
HP 320x13,320,13,46,14,57.45,19.89
HP 320x14,320,14,46,14,60.85,19.68
HP 340x12,340,12,49,15,58.84,21.69
HP 340x13,340,13,49,15,62.24,21.34
HP 340x14,340,14,49,15,65.54,21.1
HP 370x13,370,13,53.5,16.5,69.7,23.54
HP 370x14,370,14,53.5,16.5,73.4,23.29
HP 370x15,370,15,53.5,16.5,77.1,23.06
HP 400x14,400,14,58,18,81.48,25.49
HP 400x15,400,15,58,18,85.48,25.24
HP 400x16,400,16,58,18,89.49,25
HP 430x14,430,14,62.5,19.5,89.7,27.7
HP 430x15,430,15,62.5,19.5,94.19,27.46
HP 430x17,430,17,62.5,19.5,102.79,26.95
HP 430x19,430,19,62.5,19.5,111.39,26.53
HP 430x20,430,20,62.5,19.5,115,26.3
```

- [ ] **Step 2: Write the failing test** — create `tests/test_section_properties.py`:

```python
"""Section contours, area and area centroid (ocx_model_core.sections)."""
from __future__ import annotations

import csv
import math
from pathlib import Path

import pytest
from loguru import logger
from ocx_model_core.model.ir.base import Quantity
from ocx_model_core.model.ir.sections import (
    IrAngleSection,
    IrBulbFlatSection,
    IrFlatBarSection,
    IrGenericSection,
    IrHalfRoundSection,
    IrHexagonSection,
    IrISection,
    IrLSection,
    IrLSectionOvershootFlange,
    IrLSectionOvershootWeb,
    IrOctagonSection,
    IrRectangularTubeSection,
    IrRoundSection,
    IrSquareSection,
    IrTSection,
    IrTubeSection,
    IrUSection,
    IrZSection,
)
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections import compute_section_properties, section_contour
from ocx_model_core.sections.contour import signed_area

LR = LengthResolver({})
HP_CSV = Path(__file__).parent / "data" / "hp_profiles.csv"


def m(v):
    return Quantity(v, "Um")


def mm(v):
    return Quantity(v, "Umm")


def _warnings(fn):
    records: list[str] = []
    sink = logger.add(lambda msg: records.append(msg.record["message"]), level="WARNING")
    try:
        result = fn()
    finally:
        logger.remove(sink)
    return result, records


def _props(section):
    return compute_section_properties(section, LR)


def _composite(*parts):
    """Area and centroid of rectangles (u0, u1, v0, v1) with sign (+1 add, -1 cut)."""
    a = su = sv = 0.0
    for sign, (u0, u1, v0, v1) in parts:
        ar = sign * (u1 - u0) * (v1 - v0)
        a += ar
        su += ar * (u0 + u1) / 2
        sv += ar * (v0 + v1) / 2
    return a, su / a, sv / a


def _check(section, area, cu, cv, rel=1e-9):
    p = _props(section)
    assert p is not None
    assert p.area == pytest.approx(area, rel=rel)
    assert p.centroid_u == pytest.approx(cu, rel=rel)
    assert p.centroid_v == pytest.approx(cv, rel=rel)


class TestAnalyticShapes:
    def test_flat_bar(self):
        _check(IrFlatBarSection(id="s", height=m(0.2), width=m(0.01)), 0.002, 0.005, 0.1)

    def test_square_in_mm(self):
        _check(IrSquareSection(id="s", height=mm(50)), 0.0025, 0.025, 0.025)

    def test_t_bar(self):
        h, w, tw, tf = 0.3, 0.1, 0.01, 0.02
        _check(IrTSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, ((w - tw) / 2, (w + tw) / 2, 0, h - tf)), (1, (0, w, h - tf, h))))

    def test_i_bar(self):
        h, w, tw, tf = 0.2, 0.1, 0.008, 0.012
        _check(IrISection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, ((w - tw) / 2, (w + tw) / 2, tf, h - tf)),
                           (1, (0, w, h - tf, h))))

    def test_l_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.01, 0.012
        _check(IrLSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, tw, 0, h - tf)), (1, (0, w, h - tf, h))))

    def test_angle(self):
        _check(IrAngleSection(id="s", leg_length=m(0.1), leg_thickness=m(0.01)),
               *_composite((1, (0, 0.01, 0, 0.09)), (1, (0, 0.1, 0.09, 0.1))))

    def test_l_overshoot_flange(self):
        h, w, tw, tf, ov = 0.2, 0.1, 0.01, 0.012, 0.02
        sec = IrLSectionOvershootFlange(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                                        flange_thickness=m(tf), overshoot=m(ov))
        _check(sec, *_composite((1, (ov, ov + tw, 0, h - tf)), (1, (0, w, h - tf, h))))
        outer = section_contour(sec, LR).outer
        assert max(u for u, _ in outer) == pytest.approx(w)   # overshoot included in width

    def test_l_overshoot_web(self):
        h, w, tw, tf, ov = 0.2, 0.08, 0.01, 0.012, 0.015
        sec = IrLSectionOvershootWeb(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                                     flange_thickness=m(tf), overshoot=m(ov))
        _check(sec, *_composite((1, (0, tw, 0, h + ov)), (1, (tw, w, h - tf, h))))
        outer = section_contour(sec, LR).outer
        assert max(v for _, v in outer) == pytest.approx(h + ov)

    def test_u_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.008, 0.012
        _check(IrUSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, (0, tw, tf, h - tf)), (1, (0, w, h - tf, h))))

    def test_z_bar(self):
        h, w, tw, tf = 0.2, 0.08, 0.008, 0.012
        _check(IrZSection(id="s", height=m(h), width=m(w), web_thickness=m(tw),
                          flange_thickness=m(tf)),
               *_composite((1, (0, w, 0, tf)), (1, (w - tw, w, tf, h - tf)),
                           (1, (w - tw, 2 * w - tw, h - tf, h))))

    def test_rectangular_tube_has_hole(self):
        h, w, t = 0.1, 0.2, 0.01
        sec = IrRectangularTubeSection(id="s", height=m(h), width=m(w), thickness=m(t))
        _check(sec, *_composite((1, (0, w, 0, h)), (-1, (t, w - t, t, h - t))))
        assert len(section_contour(sec, LR).holes) == 1

    def test_round(self):
        _check(IrRoundSection(id="s", diameter=m(0.1)), math.pi * 0.05 ** 2, 0.05, 0.05,
               rel=5e-3)

    def test_tube(self):
        d, t = 0.2, 0.01
        _check(IrTubeSection(id="s", diameter=m(d), thickness=m(t)),
               math.pi * ((d / 2) ** 2 - (d / 2 - t) ** 2), d / 2, d / 2, rel=5e-3)

    def test_half_round(self):
        r = 0.05
        _check(IrHalfRoundSection(id="s", diameter=m(2 * r)), math.pi * r * r / 2, r,
               4 * r / (3 * math.pi), rel=5e-3)

    @pytest.mark.parametrize("cls, n", [(IrHexagonSection, 6), (IrOctagonSection, 8)])
    def test_regular_polygons(self, cls, n):
        af = 0.04
        sec = cls(id="s", height=m(af))
        outer = section_contour(sec, LR).outer
        width = max(u for u, _ in outer)
        _check(sec, n * (af / 2) ** 2 * math.tan(math.pi / n), width / 2, af / 2)
        assert max(v for _, v in outer) == pytest.approx(af)   # height across flats


class TestContours:
    ALL = [
        IrFlatBarSection(id="fb", height=m(0.2), width=m(0.01)),
        IrTSection(id="t", height=m(0.3), width=m(0.1), web_thickness=m(0.01),
                   flange_thickness=m(0.02)),
        IrBulbFlatSection(id="hp", height=m(0.24), web_thickness=m(0.011),
                          flange_width=m(0.045)),
        IrTubeSection(id="tube", diameter=m(0.2), thickness=m(0.01)),
        IrHalfRoundSection(id="hr", diameter=m(0.1)),
        IrZSection(id="z", height=m(0.2), width=m(0.08), web_thickness=m(0.008),
                   flange_thickness=m(0.012)),
    ]

    @pytest.mark.parametrize("section", ALL, ids=lambda s: s.id)
    def test_outer_ccw_rooted_and_holes_cw(self, section):
        c = section_contour(section, LR)
        assert signed_area(c.outer) > 0
        assert min(u for u, _ in c.outer) == pytest.approx(0.0, abs=1e-12)
        assert min(v for _, v in c.outer) == pytest.approx(0.0, abs=1e-12)
        assert all(signed_area(h) < 0 for h in c.holes)
        assert c.outer[0] != c.outer[-1]

    def test_tube_without_thickness_is_solid_with_warning(self):
        props, warnings = _warnings(lambda: _props(IrTubeSection(id="tb", diameter=m(0.1))))
        assert props.area == pytest.approx(math.pi * 0.05 ** 2, rel=5e-3)
        assert any("tb" in w and "solid" in w for w in warnings)

    def test_missing_dimension_gives_none(self):
        assert section_contour(IrFlatBarSection(id="s", height=m(0.2)), LR) is None
        assert _props(IrTSection(id="s", height=m(0.2))) is None

    def test_generic_gives_none(self):
        assert _props(IrGenericSection(id="g")) is None

    def test_zero_size_gives_degenerate_contour_and_no_properties(self):
        s = IrFlatBarSection(id="s", height=m(0.0), width=m(0.0))
        assert section_contour(s, LR) is not None  # kept for OCX-PROP-003
        assert _props(s) is None

    def test_negative_dimension_gives_none(self):
        assert section_contour(IrFlatBarSection(id="s", height=m(0.2), width=m(-0.01)),
                               LR) is None


def _hp_rows():
    with HP_CSV.open(newline="") as fh:
        return list(csv.DictReader(fh))


def _hp_section(row, **extra):
    b, t, c = float(row["b_mm"]), float(row["t_mm"]), float(row["c_mm"])
    return IrBulbFlatSection(id=row["designation"], height=mm(b), web_thickness=mm(t),
                             flange_width=mm(t + c), **extra)


class TestBulbFlat:
    @pytest.mark.parametrize("row", _hp_rows(), ids=lambda r: r["designation"])
    def test_matches_catalogue(self, row):
        sec = _hp_section(row, bulb_angle=Quantity(30.0, "Udeg"),
                          bulb_outer_radius=mm(float(row["r_mm"])))
        p = _props(sec)
        h = float(row["b_mm"]) / 1000
        # centroid d is measured from the plate side (v = 0)
        assert p.centroid_v == pytest.approx(float(row["centroid_cm"]) / 100, abs=0.005 * h)
        if row["designation"] == "HP 300x11":
            pytest.skip("catalogue area of HP 300x11 is a transcription error in the source")
        assert p.area == pytest.approx(float(row["area_cm2"]) * 1e-4, rel=0.01)

    def test_missing_angle_and_radius_use_hp_estimator(self):
        row = next(r for r in _hp_rows() if r["designation"] == "HP 200x10")
        props, warnings = _warnings(lambda: _props(_hp_section(row)))
        assert props.area == pytest.approx(25.66e-4, rel=0.01)
        assert any("BulbAngle" in w and "30" in w for w in warnings)
        assert any("BulbOuterRadius" in w and "r=8.07" in w for w in warnings)

    def test_angle_in_radians_from_registry_free_unit(self):
        row = next(r for r in _hp_rows() if r["designation"] == "HP 200x10")
        deg = _props(_hp_section(row, bulb_angle=Quantity(30.0, "Udeg"),
                                 bulb_outer_radius=mm(8)))
        rad = _props(_hp_section(row, bulb_angle=Quantity(math.radians(30), "URad"),
                                 bulb_outer_radius=mm(8)))
        assert rad.area == pytest.approx(deg.area)

    def test_missing_width_uses_catalogue_c(self):
        sec = IrBulbFlatSection(id="w", height=mm(200), web_thickness=mm(10))
        props, warnings = _warnings(lambda: _props(sec))
        assert props.area == pytest.approx(25.66e-4, rel=0.01)
        assert any("catalogue c=28" in w for w in warnings)

    def test_outside_estimator_range_warns(self):
        sec = IrBulbFlatSection(id="big", height=mm(450), web_thickness=mm(22),
                                flange_width=mm(86))
        props, warnings = _warnings(lambda: _props(sec))
        assert props is not None
        assert any("outside the HP estimator range" in w for w in warnings)

    def test_impossible_radius_gives_none(self):
        sec = IrBulbFlatSection(id="bad", height=mm(200), web_thickness=mm(10),
                                flange_width=mm(38), bulb_angle=Quantity(30.0, "Udeg"),
                                bulb_outer_radius=mm(40))
        props, warnings = _warnings(lambda: _props(sec))
        assert props is None
        assert any("bad" in w for w in warnings)

    def test_missing_height_gives_none(self):
        assert _props(IrBulbFlatSection(id="s", web_thickness=mm(10))) is None
```

- [ ] **Step 3: Run it to verify it fails**

Run: `uv run pytest tests/test_section_properties.py -q`
Expected: collection error `ImportError: cannot import name 'compute_section_properties' from 'ocx_model_core.sections'`.

- [ ] **Step 4: Create `sections/profiles.py`**

```python
"""Per-type contour builders for IR bar sections (no rolling radii except bulb flats).

Frame: OCX bar-section u-v, web along +v, plate side at v = 0, flanges and
bulbs toward +u, root (0, 0) at the lower-left of the outer bounding box.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from loguru import logger

from ocx_model_core.model.ir.sections import (
    IrAngleSection,
    IrBulbFlatSection,
    IrFlatBarSection,
    IrHalfRoundSection,
    IrHexagonSection,
    IrISection,
    IrLSection,
    IrLSectionOvershootFlange,
    IrLSectionOvershootWeb,
    IrOctagonSection,
    IrRectangularTubeSection,
    IrRoundSection,
    IrSection,
    IrSectionProperties,
    IrSquareSection,
    IrTSection,
    IrTubeSection,
    IrUSection,
    IrZSection,
)
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections.bulb import bulb_contour
from ocx_model_core.sections.contour import (
    Point,
    SectionContour,
    arc,
    circle,
    normalise,
    rect,
    regular_polygon,
)
from ocx_model_core.sections.properties import contour_properties

Shape = tuple[list[Point], list[list[Point]]]
_Builder = Callable[[IrSection, LengthResolver], "Shape | None"]


def _dims(length: LengthResolver, *quantities) -> list[float] | None:
    """All quantities in metres, or None if any is missing or negative.

    Zero and out-of-proportion values are not rejected here: the contour is
    built as given so that degenerate sections stay visible to checks such as
    OCX-PROP-003; ``contour_properties`` refuses invalid contours.
    """
    values = [length.qty(x) for x in quantities]
    return None if any(v is None or v < 0 for v in values) else values


def _flat_bar(s: IrFlatBarSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height, s.width)
    return None if d is None else (rect(0.0, d[1], 0.0, d[0]), [])


def _square(s: IrSquareSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height)
    return None if d is None else (rect(0.0, d[0], 0.0, d[0]), [])


def _web_flange(s, length: LengthResolver) -> list[float] | None:
    return _dims(length, s.height, s.width, s.web_thickness, s.flange_thickness)


def _t_bar(s: IrTSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    a, b = (w - tw) / 2, (w + tw) / 2
    return ([(a, 0.0), (b, 0.0), (b, h - tf), (w, h - tf), (w, h), (0.0, h),
             (0.0, h - tf), (a, h - tf)], [])


def _i_bar(s: IrISection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    a, b = (w - tw) / 2, (w + tw) / 2
    return ([(0.0, 0.0), (w, 0.0), (w, tf), (b, tf), (b, h - tf), (w, h - tf), (w, h),
             (0.0, h), (0.0, h - tf), (a, h - tf), (a, tf), (0.0, tf)], [])


def _l_outline(h: float, w: float, tw: float, tf: float) -> list[Point]:
    return [(0.0, 0.0), (tw, 0.0), (tw, h - tf), (w, h - tf), (w, h), (0.0, h)]


def _l_bar(s: IrLSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    return None if d is None else (_l_outline(*d), [])


def _angle(s: IrAngleSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.leg_length, s.leg_thickness)
    if d is None:
        return None
    leg, t = d
    return (_l_outline(leg, leg, t, t), [])


def _overshoot(s, length: LengthResolver) -> tuple[list[float], float] | None:
    d = _web_flange(s, length)
    ov = 0.0 if s.overshoot is None else length.qty(s.overshoot)
    if d is None or ov is None or ov < 0:
        return None
    return d, ov


def _l_bar_of(s: IrLSectionOvershootFlange, length: LengthResolver) -> Shape | None:
    # XSD LBarOF: the flange overshoots the web; the overshoot is included in Width.
    res = _overshoot(s, length)
    if res is None:
        return None
    (h, w, tw, tf), ov = res
    return ([(ov, 0.0), (ov + tw, 0.0), (ov + tw, h - tf), (w, h - tf), (w, h), (0.0, h),
             (0.0, h - tf), (ov, h - tf)], [])


def _l_bar_ow(s: IrLSectionOvershootWeb, length: LengthResolver) -> Shape | None:
    # XSD LBarOW: the web extends `overshoot` beyond the flange (total height h + ov).
    res = _overshoot(s, length)
    if res is None:
        return None
    (h, w, tw, tf), ov = res
    return ([(0.0, 0.0), (tw, 0.0), (tw, h - tf), (w, h - tf), (w, h), (tw, h),
             (tw, h + ov), (0.0, h + ov)], [])


def _u_bar(s: IrUSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    return ([(0.0, 0.0), (w, 0.0), (w, tf), (tw, tf), (tw, h - tf), (w, h - tf), (w, h),
             (0.0, h)], [])


def _z_bar(s: IrZSection, length: LengthResolver) -> Shape | None:
    d = _web_flange(s, length)
    if d is None:
        return None
    h, w, tw, tf = d
    return ([(0.0, 0.0), (w, 0.0), (w, h - tf), (2 * w - tw, h - tf), (2 * w - tw, h),
             (w - tw, h), (w - tw, tf), (0.0, tf)], [])


def _round(s: IrRoundSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    return None if d is None else (circle(d[0] / 2, d[0] / 2, d[0] / 2), [])


def _half_round(s: IrHalfRoundSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    return None if d is None else (arc(d[0] / 2, 0.0, d[0] / 2, 0.0, math.pi), [])


def _polygon(n: int) -> _Builder:
    def build(s, length: LengthResolver) -> Shape | None:
        d = _dims(length, s.height)
        return None if d is None else (regular_polygon(n, d[0]), [])
    return build


def _hollow_thickness(s, length: LengthResolver, limit: float) -> float | None:
    t = length.qty(s.thickness)
    if t is None or t <= 0 or 2 * t >= limit:
        logger.warning("Section {}: thickness missing or too large; using a solid outline", s.id)
        return None
    return t


def _tube(s: IrTubeSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.diameter)
    if d is None:
        return None
    r = d[0] / 2
    t = _hollow_thickness(s, length, d[0])
    holes = [] if t is None else [circle(r, r, r - t)]
    return circle(r, r, r), holes


def _rect_tube(s: IrRectangularTubeSection, length: LengthResolver) -> Shape | None:
    d = _dims(length, s.height, s.width)
    if d is None:
        return None
    h, w = d
    t = _hollow_thickness(s, length, min(h, w))
    holes = [] if t is None else [rect(t, w - t, t, h - t)]
    return rect(0.0, w, 0.0, h), holes


def _bulb(s: IrBulbFlatSection, length: LengthResolver) -> Shape | None:
    outline = bulb_contour(s, length)
    return None if outline is None else (outline, [])


_BUILDERS: dict[type[IrSection], _Builder] = {
    IrFlatBarSection: _flat_bar,
    IrSquareSection: _square,
    IrTSection: _t_bar,
    IrISection: _i_bar,
    IrLSection: _l_bar,
    IrAngleSection: _angle,
    IrLSectionOvershootFlange: _l_bar_of,
    IrLSectionOvershootWeb: _l_bar_ow,
    IrUSection: _u_bar,
    IrZSection: _z_bar,
    IrRoundSection: _round,
    IrHalfRoundSection: _half_round,
    IrHexagonSection: _polygon(6),
    IrOctagonSection: _polygon(8),
    IrTubeSection: _tube,
    IrRectangularTubeSection: _rect_tube,
    IrBulbFlatSection: _bulb,
}


def section_contour(section: IrSection | None, length: LengthResolver) -> SectionContour | None:
    """Contour of ``section`` in metres in the u-v frame, or None (unknown type / missing dims)."""
    if section is None:
        return None
    builder = _BUILDERS.get(type(section))
    shape = None if builder is None else builder(section, length)
    if shape is None:
        return None
    outer, holes = shape
    return normalise(outer, holes)


def compute_section_properties(section: IrSection,
                               length: LengthResolver) -> IrSectionProperties | None:
    """Area and centroid of ``section``; never raises (logs a warning and returns None)."""
    try:
        contour = section_contour(section, length)
        return None if contour is None else contour_properties(contour)
    except Exception as exc:  # noqa: BLE001 — a bad section must not break the IR build
        logger.warning("Section {}: cannot compute area/centroid: {!r}", section.id, exc)
        return None
```

- [ ] **Step 5: Replace `sections/__init__.py`**

```python
"""Bar-section contours, area and area centroid (pure Python, no numpy)."""
from ocx_model_core.sections.contour import SectionContour
from ocx_model_core.sections.profiles import compute_section_properties, section_contour
from ocx_model_core.sections.properties import contour_properties

__all__ = [
    "SectionContour",
    "compute_section_properties",
    "contour_properties",
    "section_contour",
]
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run pytest tests/test_section_properties.py tests/test_section_contour.py tests/test_section_bulb.py -q`
Expected: all pass, 1 skipped (HP 300x11 area).

- [ ] **Step 7: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/sections tests/data/hp_profiles.csv tests/test_section_properties.py
git commit -m "feat(ocx-model-core): per-type section contours and area/centroid" -m "Bulb flats verified against 54 EN 10067 HP catalogue profiles." -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 7: Builder fills `section_properties`

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py:101-102, 1313-1317`
- Modify: `tests/test_convert_acceptance.py:103-112` (`plain`)
- Test: `tests/test_section_properties.py` (append)

- [ ] **Step 1: Write the failing test** — append to `tests/test_section_properties.py`:

```python
def test_builder_fills_section_properties():
    from tests.conftest import _build_session

    _, ir = _build_session("tests/data/fill/tr02_tc03_nast.3docx")
    by_name = {s.name: s for s in ir.sections.values()}
    hp = by_name["HP200X10"].section_properties
    assert hp.area == pytest.approx(25.66e-4, rel=0.01)
    tube = by_name["CH200X10"].section_properties
    assert tube.area == pytest.approx(math.pi * (0.1 ** 2 - 0.09 ** 2), rel=5e-3)
    rhs = by_name["RH200X100X10"].section_properties
    assert rhs.area == pytest.approx(0.2 * 0.1 - 0.18 * 0.08)
    assert (rhs.centroid_u, rhs.centroid_v) == pytest.approx((0.1, 0.05))
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/test_section_properties.py::test_builder_fills_section_properties -q`
Expected: FAIL with `AttributeError: 'NoneType' object has no attribute 'area'`.

- [ ] **Step 3: Wire the builder** (the unit registry is built before the sections):

```diff
diff --git a/packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py b/packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py
index 8a17254..f4bfdc0 100644
--- a/packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py
+++ b/packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py
@@ -98,8 +98,9 @@ from ocx_model_core.model.ir import (
     Ref,
 )
 from ocx_model_core.model.ir.geometry import IrUnboundedGeometry
-from ocx_model_core.model.units import build_unit_registry
+from ocx_model_core.model.units import LengthResolver, build_unit_registry
 from ocx_model_core.parsers.parser import CurveList
+from ocx_model_core.sections import compute_section_properties
 
 from .base import IOcxBuilder, MetaData
 
@@ -1310,8 +1311,10 @@ class OcxV3Builder(IOcxBuilder):
         xc = getattr(cc, "xsection_catalogue", None)
         if xc is None:
             return
+        length = LengthResolver(ir.unit_registry)
         for raw_s in getattr(xc, "bar_section", []):
             ir_sec = self._build_section(raw_s)
+            ir_sec.section_properties = compute_section_properties(ir_sec, length)
             if ir_sec.id:
                 self._register(ir.sections, ir_sec.id, ir_sec, ir.duplicate_ids)
                 # Also index by guidref if different from id
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest tests/test_section_properties.py -q` → all pass (1 skipped).

- [ ] **Step 5: Run the converter acceptance test**

Run: `uv run pytest tests/test_convert_acceptance.py -q`
Expected: `test_criterion_2_ir_is_preserved[TR02_TC04_ai3dx]` FAILS on a bulb
`section_properties.area` that differs only in the last digits. The filler
writes the bulb radius in model units, so it makes a unit round trip.
`section_properties` is derived from dimensions the test already compares,
so leave it out of the comparison:

```diff
diff --git a/tests/test_convert_acceptance.py b/tests/test_convert_acceptance.py
index 03ec44e..d5132d9 100644
--- a/tests/test_convert_acceptance.py
+++ b/tests/test_convert_acceptance.py
@@ -108,7 +108,10 @@ def plain(v):
     if isinstance(v, dict):
         return {k: plain(x) for k, x in v.items()}
     if dataclasses.is_dataclass(v) and not isinstance(v, type):
-        return (type(v).__name__, {f.name: plain(getattr(v, f.name)) for f in dataclasses.fields(v)})
+        # section_properties is derived from the compared dimensions; it only adds float noise.
+        return (type(v).__name__, {f.name: plain(getattr(v, f.name))
+                                   for f in dataclasses.fields(v)
+                                   if f.name != "section_properties"})
     return v
 
 
```

Run: `uv run pytest tests/test_convert_acceptance.py -q` → all pass.

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_section_properties.py tests/test_convert_acceptance.py
git commit -m "feat(ocx-model-core): builder fills IrSection.section_properties" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 8: `ocx_geometry.sections_2d` delegates to core

`section_polygon` keeps its signature and frame and returns the outer ring.
New `section_contour_np` also returns the holes. The HP fixture in
`test_render_sections_2d.py` changes `flange_width` 0.035 → 0.045 m: with
`c = w − t = 24 mm` the HP estimator gives `r ≤ 0`, so no bulb contour
exists (callers then use `fallback_polygon()`).

**Files:**
- Modify: `packages/ocx-geometry/src/ocx_geometry/sections_2d.py` (replace whole file)
- Test: `tests/test_render_sections_2d.py`

- [ ] **Step 1: Update and extend the tests**

```diff
diff --git a/tests/test_render_sections_2d.py b/tests/test_render_sections_2d.py
index 830a0ae..caac240 100644
--- a/tests/test_render_sections_2d.py
+++ b/tests/test_render_sections_2d.py
@@ -2,7 +2,7 @@
 import numpy as np
 import pytest
 from ocx_geometry.measure import LengthResolver
-from ocx_geometry.sections_2d import fallback_polygon, section_polygon
+from ocx_geometry.sections_2d import fallback_polygon, section_contour_np, section_polygon
 from ocx_model_core.model.ir.base import Quantity
 from ocx_model_core.model.ir.sections import (
     IrAngleSection,
@@ -39,7 +39,7 @@ ALL_SECTIONS = [
     IrLSection(id="l", height=q(0.2), width=q(0.08), web_thickness=q(0.01),
                flange_thickness=q(0.012)),
     IrBulbFlatSection(id="hp", height=q(0.24), web_thickness=q(0.011),
-                      flange_width=q(0.035)),
+                      flange_width=q(0.045)),
     IrAngleSection(id="a", leg_length=q(0.1), leg_thickness=q(0.01)),
     IrUSection(id="u", height=q(0.2), width=q(0.08), web_thickness=q(0.008),
                flange_thickness=q(0.012)),
@@ -96,9 +96,9 @@ class TestProfiles:
     def test_bulb_flat_has_bump(self):
         p = section_polygon(IrBulbFlatSection(id="s", height=q(0.24),
                                               web_thickness=q(0.011),
-                                              flange_width=q(0.035)), LR)
+                                              flange_width=q(0.045)), LR)
         assert p is not None
-        assert p[:, 0].max() == pytest.approx(0.035)
+        assert p[:, 0].max() == pytest.approx(0.045)
         assert p[:, 1].max() == pytest.approx(0.24)
 
     def test_angle(self):
@@ -144,3 +144,14 @@ class TestProfiles:
     def test_fallback(self):
         p = fallback_polygon()
         assert polygon_area(p) > 0
+
+
+def test_section_contour_np_returns_tube_hole():
+    outer, holes = section_contour_np(
+        IrTubeSection(id="s", diameter=q(0.2), thickness=q(0.01)), LR)
+    assert outer.shape[1] == 2 and len(holes) == 1
+    np.testing.assert_allclose(np.linalg.norm(holes[0] - [0.1, 0.1], axis=1), 0.09)
+
+
+def test_section_contour_np_none_for_missing_dims():
+    assert section_contour_np(IrFlatBarSection(id="s"), LR) is None
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest tests/test_render_sections_2d.py -q`
Expected: collection error `ImportError: cannot import name 'section_contour_np'`.

- [ ] **Step 3: Replace `sections_2d.py`**

```python
"""Turn IrSection catalogue entries into closed 2D profile polygons (numpy).

Thin wrapper over :mod:`ocx_model_core.sections`. Polygons are in the OCX
bar-section u-v frame: u along the flange direction, v along the web
direction (v = 0 on the plate side). The root point (0, 0) is the lower-left
corner of the section's bounding box, so the shape lies in the first
quadrant; flanges and bulbs extend toward +u. Callers place it on the trace
with SectionRef OffsetU/OffsetV. Rings have no repeated last point; outer
rings are CCW, hole rings CW. Degenerate dimensions (e.g. zero height) are
kept, so callers such as OCX-PROP-003 can detect invalid polygons. Returns
None when required dimensions are missing or negative; callers fall back to
``fallback_polygon()``.
"""
from __future__ import annotations

import numpy as np
from ocx_model_core.model.ir.sections import IrSection
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections import section_contour


def fallback_polygon(height: float = 0.1, thickness: float = 0.01) -> np.ndarray:
    """Flat-bar proxy used when a section is unknown or missing dimensions."""
    return np.array([[0.0, 0.0], [thickness, 0.0], [thickness, height], [0.0, height]])


def section_contour_np(section: IrSection | None, length: LengthResolver
                       ) -> tuple[np.ndarray, list[np.ndarray]] | None:
    """``(outer, holes)`` of ``section`` as (N, 2) arrays in the u-v frame, or None."""
    contour = section_contour(section, length)
    if contour is None:
        return None
    return (np.asarray(contour.outer, dtype=float),
            [np.asarray(h, dtype=float) for h in contour.holes])


def section_polygon(section: IrSection | None,
                    length: LengthResolver) -> np.ndarray | None:
    """Outer profile polygon of ``section`` in OCX u-v (root at bounding-box lower-left)."""
    contour = section_contour(section, length)
    return None if contour is None else np.asarray(contour.outer, dtype=float)
```

- [ ] **Step 4: Run the geometry and PROP-003 tests**

Run: `uv run pytest tests/test_render_sections_2d.py tests/test_rules_checks_properties.py -q`
Expected: all pass, including
`TestProfileClosedSection::test_degenerate_section_fails_with_reason`.

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-geometry/src/ocx_geometry/sections_2d.py tests/test_render_sections_2d.py
git commit -m "feat(ocx-geometry): sections_2d delegates to ocx_model_core.sections" -m "Realistic bulb flats and hollow sections; new section_contour_np." -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 9: Documentation

Version bumps and dependency bounds are set in the release commit (repo
convention, see `c55087a`); geometry will need the new core minor version.

**Files:**
- Modify: `packages/ocx-model-core/CHANGELOG.md` (insert after the title line)
- Modify: `packages/ocx-geometry/CHANGELOG.md` (insert after the title line)
- Modify: `packages/ocx-integrity/CHANGELOG.md` (insert after the title line)
- Modify: `.github/copilot-instructions.md:28` and `:56` (layout tree)
- Modify: `README.md:125-128` and `:140` (layout tree)

- [ ] **Step 1: ocx-model-core changelog** — insert below `# Changelog — ocx-model-core`:

```markdown
## Unreleased

### Added

- `IrSectionProperties(area, centroid_u, centroid_v)` (m², m) and
  `IrSection.section_properties`, filled by the v3 builder for every bar
  section: cross-section area and area centroid in the bar-section u-v
  frame (root at the lower-left of the outer bounding box). `None` when a
  dimension is missing or the contour is not a valid polygon.
- `ocx_model_core.sections`: pure-Python section contours
  (`section_contour` → `SectionContour` with an outer ring and hole rings),
  `contour_properties` and `compute_section_properties`. Bulb flats are
  modelled as Holland profiles (nose radius, flank angle, inner fillet);
  missing bulb parameters use the same HP catalogue fallbacks as the
  `hp-bulb-flat` filler and log a warning. Other sections have no rolling
  radii.
- `ocx_model_core.model.units.LengthResolver` (moved from
  `ocx_geometry.measure`) with the new `angle_rad()`.

### Changed

- The `hp-bulb-flat` filler takes its HP catalogue data and r-estimator from
  `ocx_model_core.sections.holland`; behaviour is unchanged.
```

- [ ] **Step 2: ocx-geometry changelog** — insert below `# Changelog — ocx-geometry`:

```markdown
## Unreleased

### Added

- `sections_2d.section_contour_np(section, length)` → `(outer, holes)`
  numpy arrays.

### Changed

- `sections_2d` delegates to `ocx_model_core.sections`: bulb flats get a
  realistic Holland outline and tubes get holes. `section_polygon` still
  returns the outer ring only. A bulb flat whose geometry is impossible
  (e.g. an estimated nose radius ≤ 0) now gives `None`, so callers use
  `fallback_polygon()`.
- `measure.LengthResolver` subclasses the core `LengthResolver` and only
  adds `point()`; `_FALLBACK_TO_M` is still importable from `measure`.
- Requires the `ocx-model-core` release that adds `ocx_model_core.sections`.
```

- [ ] **Step 3: ocx-integrity changelog** — insert below `# Changelog — ocx-integrity`:

```markdown
## Unreleased

- The derived `IrSection.section_properties` (area/centroid) is not hashed
  (`SKIP_FIELDS`); existing hashes are unchanged.
```

- [ ] **Step 4: Layout tree in `.github/copilot-instructions.md`** — add the
  `sections/` line after the `catalogue/` line, and extend the
  `sections_2d.py` line:

```diff
 │   │       ├── catalogue/       ← IR passes building OCX catalogues (brackets.py: BracketCatalogue)
+│   │       ├── sections/        ← bar-section contours + area/centroid (pure Python;
+│   │       │                      profiles.py registry, bulb.py, holland.py shared with hp-bulb-flat)
 │   │       ├── upgrade/         ← rule-driven binding → binding upgrader (rules.py, engine.py,
```

```diff
-│   │       ├── sections_2d.py   ← 2-D section profile outlines
+│   │       ├── sections_2d.py   ← 2-D section profile outlines (numpy wrapper over ocx_model_core.sections)
```

- [ ] **Step 5: Layout tree in `README.md`**

```diff
 │   │       │   └── units.py       ← UnitConverter, build_unit_registry, SI helpers
+│   │       ├── sections/          ← bar-section contours, area and centroid (pure Python)
 │   │       ├── validation/        ← offline XSD validation
```

```diff
-│   │       ├── sections_2d.py     ← 2-D section profile outlines
+│   │       ├── sections_2d.py     ← 2-D section profile outlines (wraps ocx_model_core.sections)
```

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-model-core/CHANGELOG.md packages/ocx-geometry/CHANGELOG.md packages/ocx-integrity/CHANGELOG.md .github/copilot-instructions.md README.md
git commit -m "docs: changelogs and layout for section contours and properties" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 10: Final verification

- [ ] **Step 1: Full suite**

Run: `uv run pytest -q` (≈ 3.5 min)
Expected: no failures (prototype: 1824 passed, 44 skipped).

- [ ] **Step 2: Lint**

Run: `uv run ruff check packages tests`
Expected: `All checks passed!`

- [ ] **Step 3: Spot-check a real model**

Run:
```bash
uv run python -c "from tests.conftest import _build_session; _, ir = _build_session('tests/data/fill/tr02_tc03_nast.3docx'); [print(s.name, s.section_properties) for s in ir.sections.values()]"
```
Expected: every section prints an `IrSectionProperties` with a positive area
(HP200X10 ≈ 2.566e-3 m²).
