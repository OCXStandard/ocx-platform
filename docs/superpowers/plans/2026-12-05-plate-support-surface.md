# Plate Support Surface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** OCX-PROP-001 and OCX-TOP-004 also check plates that have no owning panel, using the plate's own `UnboundedGeometry`, the panel surface, or a plane fitted to a planar outer contour.

**Architecture:** `IrPlate` gains `unbounded_geometry` (filled by the existing `_build_unbounded`). `GeometryContext.plate_surface(plate, planarity_tol_m)` resolves the support surface in order own → panel → fitted plane. Both rules call it instead of looking up the panel and read a new `planarity_tolerance_mm` param.

**Tech Stack:** Python 3.12, uv workspace, numpy, pytest, ruff. Spec: `docs/superpowers/specs/2026-12-05-plate-support-surface-design.md`.

---

## Conventions (read first)

- Windows PowerShell; run everything from the repo root `C:\PythonDev\ocx-platform` with `uv run ...`.
- Targeted tests: `uv run pytest -q -p no:logging <files>`; lint: `uv run ruff check packages tests`.
- Full suite (~3.5 min): `uv run pytest -q -p no:logging` — baseline 1598 passed, 42 skipped.
- `git add` explicit paths only (the tree has unrelated untracked files). Every commit message ends with
  `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`.
- Logging is `loguru` only. Builders read raw attributes with `getattr(obj, "x", None)`.
- `models/` is git-ignored; real models exist locally under `models/TR02`, `models/TR05`.

## File map

| File | Change |
|---|---|
| `packages/ocx-model-core/src/ocx_model_core/model/ir/structural.py` | `IrPlate.unbounded_geometry` |
| `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` | `_build_plate` fills it; `_resolve_surface_guid_refs` covers plates |
| `packages/ocx-rules/src/ocx_rules/geometry_context.py` | `_unbounded_surface`, `plate_surface`, `_fitted_plane` |
| `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/properties.py` | PROP-001 uses `plate_surface` |
| `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/topology.py` | TOP-004 uses `plate_surface` |
| `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/properties.toml`, `topology.toml` | `planarity_tolerance_mm = 1.0` |
| `tests/test_builder_320_gap.py` | IR tests |
| `tests/test_rules_plate_surface.py` (new) | `plate_surface` tests |
| `tests/test_rules_checks_properties.py`, `tests/test_rules_checks_topology.py` | rule tests |
| `CHANGELOG.md` | entry |

---

### Task 0: Branch and baseline counts

- [ ] **Step 1: Create the branch**

```powershell
git checkout -b feat/plate-support-surface
```

- [ ] **Step 2: Record baseline rule counts on the real models** (needed for the before/after report in Task 5)

```powershell
foreach ($m in 'models/TR02/TR02_TC08_nast.3docx','models/TR05/tr05_tc09_nast.3docx','models/TR05/tr05_tc09_mbrh.3docx') {
  foreach ($r in 'OCX-PROP-001','OCX-TOP-004') {
    "== $m $r"; uv run validator validate rules $m --rule $r 2>&1 | Select-Object -Last 15
  }
}
```

Save the output to the session workspace (not the repo) or keep it in the report. Note findings and unchecked counts per model/rule (unchecked reasons "no owning panel" are the target).

---

### Task 1: `IrPlate.unbounded_geometry` in the IR

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/structural.py` (`IrPlate`, ~line 76)
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_build_plate` ~line 1316, `_resolve_surface_guid_refs` ~line 725)
- Test: `tests/test_builder_320_gap.py` (append)

- [ ] **Step 1: Write the failing tests** — append to `tests/test_builder_320_gap.py` (it already defines `NS`, `_b`, `PARENT`, `Plane3D`, `_plane`):

```python
def test_build_plate_reads_own_unbounded_geometry():
    """A plate (typically one parented to the Vessel) may carry its own
    UnboundedGeometry; rules use it as the plate's support surface."""
    raw = NS(id="PL1", unbounded_geometry=NS(
        plane3_d=[_plane("S1", 2.0)], nurbssurface=None, extruded_surface=None,
        sphere3_d=None, cone3_d=None, cylinder3_d=None))
    plate = _b()._build_plate(raw, PARENT)
    assert plate.unbounded_geometry.surface.id == "S1"


def test_build_plate_without_unbounded_geometry_is_none():
    assert _b()._build_plate(NS(id="PL1"), PARENT).unbounded_geometry is None


def test_plate_guid_surface_ref_resolved_to_surface_id():
    from ocx_model_core.model.ir import IrPlate, IrSurface, IrUnboundedGeometry, IrVessel
    ir = IrVessel(id="V1")
    ir.surfaces["S1"] = IrSurface(id="S1", guidref="G1", geometry=None)
    ir.plates["PL1"] = IrPlate(id="PL1", parent_ref=PARENT,
                               unbounded_geometry=IrUnboundedGeometry(surface_ref="G1"))
    OcxV3Builder._resolve_surface_guid_refs(ir)
    assert ir.plates["PL1"].unbounded_geometry.surface_ref == "S1"
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run pytest -q -p no:logging tests/test_builder_320_gap.py -k "unbounded_geometry or guid_surface_ref"`
Expected: FAIL — `AttributeError: 'IrPlate' object has no attribute 'unbounded_geometry'` / unexpected keyword.

- [ ] **Step 3: Implement**

In `IrPlate` (structural.py), directly after `point_on_surface`:

```python
    point_on_surface: IrPoint3D | None = None
    # The plate's own support surface (optional in OCX; common on plates
    # parented directly to the Vessel).
    unbounded_geometry: IrUnboundedGeometry | None = None
```

In `OcxV3Builder._build_plate`, add after `point_on_surface=...`:

```python
            unbounded_geometry=self._build_unbounded(getattr(raw, "unbounded_geometry", None)),
```

Replace the body loop of `_resolve_surface_guid_refs` (currently `for panel in ir.panels.values(): ...`) and its docstring:

```python
    @staticmethod
    def _resolve_surface_guid_refs(ir: IrVessel) -> None:
        """Point GUIDRef-only panel/plate SurfaceRefs at the referenced surface/collection id."""
        by_guid: dict[str, str] = {}
        for coll in ir.surface_collections.values():
            for member in coll.surfaces:
                if member.guidref and member.id:
                    by_guid[member.guidref] = member.id
        by_guid.update({s.guidref: s.id for s in ir.surfaces.values() if s.guidref})
        by_guid.update({c.guidref: c.id for c in ir.surface_collections.values() if c.guidref})
        for part in (*ir.panels.values(), *ir.plates.values()):
            ug = part.unbounded_geometry
            if ug is not None and ug.surface_ref in by_guid:
                part.unbounded_geometry = dataclasses.replace(
                    ug, surface_ref=by_guid[ug.surface_ref])
```

- [ ] **Step 4: Run the tests to verify they pass, plus the builder/integrity suites (integrity records map fields explicitly, so manifests must not change)**

Run: `uv run pytest -q -p no:logging tests/test_builder_320_gap.py tests/test_ir_builder.py tests/test_builder_cutby.py tests/test_builder_sections_extension.py tests/test_integrity*.py`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/model/ir/structural.py packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_builder_320_gap.py
git commit -m "feat(ir): read Plate UnboundedGeometry into IrPlate`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: `GeometryContext.plate_surface`

**Files:**
- Modify: `packages/ocx-rules/src/ocx_rules/geometry_context.py` (`panel_surface` ~line 95)
- Create: `tests/test_rules_plate_surface.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_rules_plate_surface.py`:

```python
"""GeometryContext.plate_surface: own surface -> panel surface -> fitted plane."""
from __future__ import annotations

import pytest
from ocx_model_core.model.ir import (
    IrCompositeCurve3D,
    IrLine3D,
    IrPanel,
    IrPlane3D,
    IrPlate,
    IrPoint3D,
    IrUnboundedGeometry,
    IrUnit,
    IrVector3D,
    IrVessel,
    ParentKind,
    ParentRef,
)
from ocx_rules.geometry_context import GeometryContext

_UNITS = {"Umm": IrUnit(id="Umm", name="millimetre", symbol="mm",
                        dimension_url="D_L", to_si_factor=0.001, si_symbol="m")}
VESSEL = ParentRef(kind=ParentKind.VESSEL, id="v1")
PANEL = ParentRef(kind=ParentKind.PANEL, id="pan1")


def _pt(x: float, y: float, z: float = 0.0) -> IrPoint3D:
    return IrPoint3D(x=x, y=y, z=z, unit="Umm")


def _closed(*pts: IrPoint3D) -> IrCompositeCurve3D:
    return IrCompositeCurve3D(curve_length=None, segments=[
        IrLine3D(curve_length=None, start=pts[i], end=pts[(i + 1) % len(pts)])
        for i in range(len(pts))])


def _plane(pid: str, z_mm: float) -> IrPlane3D:
    return IrPlane3D(id=pid, point_on_surface=_pt(0, 0, z_mm),
                     normal=IrVector3D(x=0.0, y=0.0, z=1.0))


SQUARE_Z2 = _closed(_pt(0, 0, 2000), _pt(1000, 0, 2000),
                    _pt(1000, 1000, 2000), _pt(0, 1000, 2000))
# One corner lifted 50 mm: best-fit residuals ~12.5 mm.
WARPED = _closed(_pt(0, 0), _pt(1000, 0), _pt(1000, 1000, 50), _pt(0, 1000))


def _geo(plate: IrPlate, panel: IrPanel | None = None) -> GeometryContext:
    vessel = IrVessel(id="v1", unit_registry=dict(_UNITS))
    if panel is not None:
        vessel.panels[panel.id] = panel
    vessel.plates[plate.id] = plate
    return GeometryContext(vessel)


def _panel(surface: IrPlane3D | None) -> IrPanel:
    return IrPanel(id="pan1", plate_ids=["pl1"],
                   unbounded_geometry=(IrUnboundedGeometry(surface=surface)
                                       if surface is not None else None))


class TestPlateSurface:
    def test_own_surface_wins_over_panel_surface(self):
        own = _plane("own", 0.0)
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=SQUARE_Z2,
                        unbounded_geometry=IrUnboundedGeometry(surface=own))
        assert _geo(plate, _panel(_plane("pan", 5.0))).plate_surface(plate) is own

    def test_panel_surface_when_plate_has_none(self):
        pan = _plane("pan", 5.0)
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=WARPED)
        assert _geo(plate, _panel(pan)).plate_surface(plate) is pan

    def test_vessel_plate_uses_own_surface(self):
        own = _plane("own", 2000.0)
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED,
                        unbounded_geometry=IrUnboundedGeometry(surface=own))
        assert _geo(plate).plate_surface(plate) is own

    def test_planar_contour_gets_fitted_plane_in_metres(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=SQUARE_Z2)
        surface = _geo(plate).plate_surface(plate)
        assert isinstance(surface, IrPlane3D)
        assert surface.point_on_surface.unit == "Um"
        assert surface.point_on_surface.z == pytest.approx(2.0)
        assert abs(surface.normal.z) == pytest.approx(1.0)

    def test_fitted_plane_used_when_panel_has_no_surface(self):
        plate = IrPlate(id="pl1", parent_ref=PANEL, outer_contour=SQUARE_Z2)
        assert isinstance(_geo(plate, _panel(None)).plate_surface(plate), IrPlane3D)

    def test_non_planar_contour_gives_none(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED)
        assert _geo(plate).plate_surface(plate) is None

    def test_planarity_tolerance_is_respected(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=WARPED)
        surface = _geo(plate).plate_surface(plate, planarity_tol_m=0.02)
        assert isinstance(surface, IrPlane3D)

    def test_collinear_contour_gives_none(self):
        line = IrCompositeCurve3D(curve_length=None, segments=[
            IrLine3D(curve_length=None, start=_pt(0, 0), end=_pt(500, 0)),
            IrLine3D(curve_length=None, start=_pt(500, 0), end=_pt(1000, 0))])
        plate = IrPlate(id="pl1", parent_ref=VESSEL, outer_contour=line)
        assert _geo(plate).plate_surface(plate) is None

    def test_no_contour_gives_none(self):
        plate = IrPlate(id="pl1", parent_ref=VESSEL)
        assert _geo(plate).plate_surface(plate) is None
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_rules_plate_surface.py`
Expected: FAIL — `AttributeError: 'GeometryContext' object has no attribute 'plate_surface'`.

- [ ] **Step 3: Implement** in `geometry_context.py`.

Add `ParentKind` to the runtime import and `IrPlate`, `IrUnboundedGeometry` to the `TYPE_CHECKING` import:

```python
from ocx_model_core.model.ir import IrPlane3D, IrPoint3D, IrVector3D, ParentKind
```

```python
if TYPE_CHECKING:
    from ocx_model_core.model.ir import (
        IrCurve3D,
        IrLimitedByRef,
        IrPanel,
        IrPlate,
        IrRefPlane,
        IrSurface3D,
        IrUnboundedGeometry,
        IrVessel,
        Quantity,
    )
```

Replace `panel_surface` with:

```python
    def panel_surface(self, panel: "IrPanel") -> "IrSurface3D | None":
        """Resolve a panel's support surface geometry, or None."""
        return self._unbounded_surface(panel.unbounded_geometry)

    def plate_surface(self, plate: "IrPlate",
                      planarity_tol_m: float = 0.001) -> "IrSurface3D | None":
        """Resolve a plate's support surface, or None.

        Order: the plate's own UnboundedGeometry, the owning panel's surface,
        then a plane fitted to the outer contour when every sample lies
        within *planarity_tol_m* of it. Plates parented to the Vessel have
        no panel, so they rely on the first and last options.
        """
        surface = self._unbounded_surface(plate.unbounded_geometry)
        if surface is not None:
            return surface
        pr = plate.parent_ref
        if pr is not None and pr.kind == ParentKind.PANEL:
            panel = self.vessel.panels.get(pr.id)
            if panel is not None:
                surface = self.panel_surface(panel)
                if surface is not None:
                    return surface
        return self._fitted_plane(plate.outer_contour, planarity_tol_m)

    def _fitted_plane(self, curve: "IrCurve3D | None",
                      tol_m: float) -> IrPlane3D | None:
        """Least-squares plane (metres) through a planar contour, or None."""
        pts = self.sample(curve)
        if pts is None or len(pts) < 3:
            return None
        centroid = pts.mean(axis=0)
        _, sing, vt = np.linalg.svd(pts - centroid)
        if sing[0] <= 0.0 or sing[1] <= 1e-9 * sing[0]:
            return None  # all points coincide or are collinear
        normal = vt[2]
        if float(np.abs((pts - centroid) @ normal).max()) > tol_m:
            return None
        return IrPlane3D(
            point_on_surface=IrPoint3D(x=float(centroid[0]), y=float(centroid[1]),
                                       z=float(centroid[2]), unit="Um"),
            normal=IrVector3D(x=float(normal[0]), y=float(normal[1]),
                              z=float(normal[2])))

    def _unbounded_surface(self, ug: "IrUnboundedGeometry | None"
                           ) -> "IrSurface3D | None":
        """Inline surface, else SurfaceRef (surface / single-member
        collection), else GridRef reference plane."""
        if ug is None:
            return None
        if ug.surface is not None:
            return ug.surface
        v = self.vessel
        if ug.surface_ref is not None:
            s = v.surfaces.get(ug.surface_ref)
            if s is not None:
                return s.geometry
            coll = v.surface_collections.get(ug.surface_ref)
            if coll is not None and len(coll.surfaces) == 1:
                return coll.surfaces[0].geometry
        if ug.grid_ref is not None:
            rp = v.ref_planes.get(ug.grid_ref)
            if rp is not None:
                return self._ref_plane_geometry(rp)
        return None
```

(The `_unbounded_surface` body is the former `panel_surface` body moved verbatim, with `panel.unbounded_geometry` replaced by the `ug` argument.)

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_rules_plate_surface.py tests/test_rules_geometry_context.py tests/test_rules_geometry_context_grid.py tests/test_geometry_context_refs.py`
Expected: all PASS (existing `panel_surface` behaviour unchanged).

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-rules/src/ocx_rules/geometry_context.py tests/test_rules_plate_surface.py
git commit -m "feat(rules): GeometryContext.plate_surface with fitted-plane fallback`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: OCX-PROP-001 uses `plate_surface`

**Files:**
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/properties.py` (`plate_weight_consistent`)
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/properties.toml` (OCX-PROP-001)
- Test: `tests/test_rules_checks_properties.py` (`TestPlateWeightConsistent`)

- [ ] **Step 1: Update/add tests** in `TestPlateWeightConsistent`. Add a module-level helper next to `_square_outline`:

```python
def _warped_outline() -> IrCompositeCurve3D:
    """1 m square with one corner lifted 50 mm: no plane fits within 1 mm."""
    a, b, c, d = _pt(0, 0), _pt(1000, 0), _pt(1000, 1000, 50), _pt(0, 1000)
    return IrCompositeCurve3D(curve_length=None, segments=[
        _line(a, b), _line(b, c), _line(c, d), _line(d, a)])
```

Replace `test_no_owning_panel_unchecked` and `test_no_buildable_surface_unchecked` with:

```python
    def _vessel_plate(self, ctx, **changes):
        ctx.vessel.plates["pl1"] = replace(
            ctx.vessel.plates["pl1"],
            parent_ref=ParentRef(kind=ParentKind.VESSEL, id="v1"), **changes)
        return ctx

    def test_vessel_plate_consistent_passes_via_fitted_plane(self):
        ctx = self._vessel_plate(self._ctx_with_plate(declared_kg=78.5))
        assert plate_weight_consistent(ctx, self.PARAMS) == CheckOutcome()

    def test_vessel_plate_inconsistent_fails_via_fitted_plane(self):
        ctx = self._vessel_plate(self._ctx_with_plate(declared_kg=90.0))
        (finding,) = plate_weight_consistent(ctx, self.PARAMS).findings
        assert finding.element_id == "pl1"

    def test_vessel_plate_uses_own_unbounded_geometry(self):
        ctx = self._vessel_plate(
            self._ctx_with_plate(declared_kg=90.0),
            unbounded_geometry=IrUnboundedGeometry(surface=_Z_PLANE))
        (finding,) = plate_weight_consistent(ctx, self.PARAMS).findings
        assert "78.50" in finding.message

    def test_no_support_surface_unchecked(self):
        ctx = self._vessel_plate(self._ctx_with_plate(declared_kg=78.5),
                                 outer_contour=_warped_outline())
        assert plate_weight_consistent(ctx, self.PARAMS).unchecked == (
            Unchecked("no support surface", "pl1", "gpl1"),)

    def test_planarity_tolerance_param(self):
        ctx = self._vessel_plate(self._ctx_with_plate(declared_kg=78.5),
                                 outer_contour=_warped_outline())
        outcome = plate_weight_consistent(
            ctx, {**self.PARAMS, "planarity_tolerance_mm": 20.0})
        assert outcome.unchecked == ()

    def test_no_buildable_surface_unchecked(self):
        ctx = self._ctx_with_plate(declared_kg=78.5)
        ctx.vessel.panels["pan1"] = replace(
            ctx.vessel.panels["pan1"],
            unbounded_geometry=IrUnboundedGeometry(surface=IrPlane3D(id="bad")))
        assert plate_weight_consistent(ctx, self.PARAMS).unchecked == (
            Unchecked("no buildable support surface", "pl1", "gpl1"),)
```

(`IrPlane3D(id="bad")` has no point/normal, so `surface_param` returns None.)

- [ ] **Step 2: Run to verify the new expectations fail**

Run: `uv run pytest -q -p no:logging tests/test_rules_checks_properties.py -k PlateWeight`
Expected: FAIL (old "no owning panel"/"no buildable panel surface" reasons).

- [ ] **Step 3: Implement** — in `plate_weight_consistent`, read the param next to `tol`:

```python
    tol = float(params.get("relative_tolerance", 0.02))
    planarity_tol_m = float(params.get("planarity_tolerance_mm", 1.0)) / 1000.0
```

and replace the block from `panel = None` through the `if param is None:` check with:

```python
        surface = geo.plate_surface(plate, planarity_tol_m)
        if surface is None:
            out.unchecked("no support surface", pid, plate.guidref)
            continue
        param = geo.surface_param(surface)
        if param is None:
            out.unchecked("no buildable support surface", pid, plate.guidref)
            continue
```

In `properties.toml` OCX-PROP-001 `[rule.check]`, add:

```toml
planarity_tolerance_mm = 1.0
```

and extend its `description` to: `"Plate weight must equal surface area x thickness x material density within tolerance, after all cuts and splits. The support surface is the plate's own unbounded geometry, else its panel's, else a plane fitted to a planar outer contour."`

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_rules_checks_properties.py tests/test_rules_catalogue*.py`
Expected: all PASS. `uv run ruff check packages tests` clean (`ParentKind` is still used by PROP-002).

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/properties.py packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/properties.toml tests/test_rules_checks_properties.py
git commit -m "feat(rules): OCX-PROP-001 checks plates without an owning panel`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: OCX-TOP-004 uses `plate_surface`

**Files:**
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/topology.py` (`hole_not_splitting_plate`, ~line 277)
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/topology.toml` (OCX-TOP-004, ~line 40)
- Test: `tests/test_rules_checks_topology.py` (`TestHoleNotSplittingPlate`)

- [ ] **Step 1: Update/add tests.** Add next to `_square_outline` in the test module:

```python
def _warped_outline() -> IrCompositeCurve3D:
    """1 m square with one corner lifted 50 mm: no plane fits within 1 mm."""
    a, b, c, d = _pt(0, 0), _pt(1000, 0), _pt(1000, 1000, 50), _pt(0, 1000)
    return IrCompositeCurve3D(curve_length=None, segments=[
        _line(a, b), _line(b, c), _line(c, d), _line(d, a)])
```

In `TestHoleNotSplittingPlate` replace `test_plate_without_buildable_surface_unchecked` and `test_no_owning_panel_unchecked` with:

```python
    def _to_vessel(self, ctx, **changes):
        plate = ctx.vessel.plates["pl1"]
        ctx.vessel.plates["pl1"] = dataclasses.replace(
            plate, parent_ref=ParentRef(kind=ParentKind.VESSEL, id="v1"), **changes)
        return ctx

    def test_plate_without_buildable_surface_unchecked(self):
        ctx = self._ctx_with_plate(_rect_hole(2000.0, 100.0), 500.0, 500.0,
                                   surface=IrPlane3D(id="bad"))
        assert hole_not_splitting_plate(ctx, {}) == CheckOutcome(unchecked=(
            Unchecked("no buildable support surface", "pl1", "gpl1"),))

    def test_vessel_plate_hole_inside_passes(self):
        ctx = self._to_vessel(self._ctx_with_plate(_circle_hole(100.0), 500.0, 500.0))
        assert hole_not_splitting_plate(ctx, {}) == CheckOutcome()

    def test_vessel_plate_splitting_hole_fails(self):
        ctx = self._to_vessel(
            self._ctx_with_plate(_rect_hole(2000.0, 100.0), 500.0, 500.0))
        (finding,) = hole_not_splitting_plate(ctx, {}).findings
        assert finding.element_id == "pl1"

    def test_no_support_surface_unchecked(self):
        ctx = self._to_vessel(
            self._ctx_with_plate(_circle_hole(100.0), 500.0, 500.0),
            outer_contour=_warped_outline())
        assert hole_not_splitting_plate(ctx, {}).unchecked == (
            Unchecked("no support surface", "pl1", "gpl1"),)
```

Ensure `IrPlane3D` is imported in the test module (it already defines `_Z_PLANE = IrPlane3D(...)`).

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest -q -p no:logging tests/test_rules_checks_topology.py -k HoleNotSplitting`
Expected: FAIL.

- [ ] **Step 3: Implement** — at the top of `hole_not_splitting_plate`:

```python
    out = OutcomeCollector("OCX-TOP-004")
    planarity_tol_m = float(params.get("planarity_tolerance_mm", 1.0)) / 1000.0
```

and replace the block from `panel = None` through the `if param is None:` check with:

```python
        surface = geo.plate_surface(plate, planarity_tol_m)
        if surface is None:
            out.unchecked("no support surface", pid, plate.guidref)
            continue
        param = geo.surface_param(surface)
        if param is None:
            out.unchecked("no buildable support surface", pid, plate.guidref)
            continue
```

If `ParentKind` or `vessel` becomes unused in `topology.py`, ruff will flag it — remove only what ruff reports as unused.

In `topology.toml` OCX-TOP-004 `[rule.check]` add `planarity_tolerance_mm = 1.0` below the `custom = ...` line.

- [ ] **Step 4: Run tests**

Run: `uv run pytest -q -p no:logging tests/test_rules_checks_topology.py tests/test_rules_plate_surface.py tests/test_rules_catalogue*.py` and `uv run ruff check packages tests`
Expected: all PASS, ruff clean.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/topology.py packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/topology.toml tests/test_rules_checks_topology.py
git commit -m "feat(rules): OCX-TOP-004 checks plates without an owning panel`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Docs, full suite, real-model smoke

**Files:**
- Modify: `CHANGELOG.md` (Unreleased section)

- [ ] **Step 1: CHANGELOG** — under the Unreleased "Added"/"Changed" heading (follow the file's existing structure), add:

```markdown
- OCX-PROP-001 and OCX-TOP-004 now also check plates without an owning panel
  (e.g. plates parented to the Vessel). The support surface is the plate's own
  `UnboundedGeometry`, else the owning panel's surface, else a plane fitted to
  a planar outer contour (new rule param `planarity_tolerance_mm`, default 1.0).
  Unchecked reasons are now "no support surface" / "no buildable support surface".
- `IrPlate.unbounded_geometry` carries the plate's own OCX `UnboundedGeometry`.
```

- [ ] **Step 2: Full suite and lint**

Run: `uv run pytest -q -p no:logging` (wait ≥ 300 s) and `uv run ruff check packages tests`
Expected: 0 failures (≈1598 + new tests passed), ruff clean. If anything fails, check whether master fails the same way before changing code.

- [ ] **Step 3: Real-model smoke** — rerun the Task 0 loop and compare per model/rule: findings and unchecked counts before → after, and the remaining unchecked reasons. Expected: the "no owning panel" unchecked entries are gone; vessel-level plates in TC08 nast and tc09 nast are checked through their own surfaces; mbrh tc09 plates are checked through fitted planes where planar. New findings are expected and must be reported (with a couple of example messages), not suppressed.

- [ ] **Step 4: Commit**

```powershell
git add CHANGELOG.md
git commit -m "docs: changelog for plate support surface in PROP-001/TOP-004`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```
