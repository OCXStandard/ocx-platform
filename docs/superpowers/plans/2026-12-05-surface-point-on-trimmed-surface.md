# OCX-GEO-006 Surface PointOnSurface on Trimmed Surface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add best-practice rule OCX-GEO-006: the mandatory `PointOnSurface` of every panel/plate support surface (`Surface_T`) must lie on the surface (1 mm) and inside its trim boundary.

**Architecture:** One custom check `surface_point_on_trimmed_surface` in a new module `checks/surfaces.py`. It collects candidate surfaces from panel/plate `unbounded_geometry` (inline + `SurfaceRef`), measures the point's distance to the surface via the `SurfaceParam` round trip (`evaluate(inverse(p))`), then tests the point against the trim boundary (FaceBoundaryCurve, else the sole owner's OuterContour) in the surface's uv space with shapely.

**Tech Stack:** Python 3.12, numpy, shapely 2.2, `ocx_geometry` (`SurfaceParam`, `point_polyline_distance`), `ocx_rules` (`OutcomeCollector`, `GeometryContext`), pytest, uv.

**Spec:** `docs/superpowers/specs/2026-12-05-surface-point-on-trimmed-surface-design.md`

**Conventions (read once):**
- Run everything from the repo root `C:\PythonDev\ocx-platform` in PowerShell.
- Tests: `uv run pytest <path> -q -p no:logging`. Lint: `uv run ruff check packages tests`.
- `git add` explicit paths only. Every commit message ends with a blank line and
  `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`.
- Lengths: IR points are in model units (`"Umm"` in tests); `GeometryContext`
  returns metres. Messages report millimetres.
- `models/` is git-ignored — never `git add` anything under it.

---

## File structure

| File | Responsibility |
|---|---|
| Create `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/surfaces.py` | Candidate collection + on-surface + trim check |
| Modify `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/__init__.py` | Export the check |
| Modify `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/curves_surfaces.toml` | Catalogue entry |
| Create `tests/test_rules_checks_surfaces.py` | Unit tests for the check |
| Modify `tests/test_rules_best_practice_pack.py` | Rule counts 40→41, curves_surfaces 5→6, param default |
| Modify `CHANGELOG.md`, `packages/ocx-rules/CHANGELOG.md` | Unreleased/Added entries |

---

### Task 0: Branch

- [ ] **Step 1: Create the feature branch from master**

```powershell
git checkout master
git checkout -b feat/geo-006-point-on-surface
```

Expected: `Switched to a new branch 'feat/geo-006-point-on-surface'`.

---

### Task 1: On-surface check, catalogue entry, export

**Files:**
- Create: `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/surfaces.py`
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/__init__.py`
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/curves_surfaces.toml` (append after OCX-GEO-005, end of file)
- Create: `tests/test_rules_checks_surfaces.py`
- Modify: `tests/test_rules_best_practice_pack.py:8-22` and add a test after `test_geo_005_declares_center_tolerance`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_rules_checks_surfaces.py`:

```python
"""Tests for OCX-GEO-006 (checks/surfaces.py)."""
from __future__ import annotations

from types import SimpleNamespace

from ocx_model_core.model.ir import (
    IrCompositeCurve3D,
    IrCylinder3D,
    IrLine3D,
    IrPanel,
    IrPlane3D,
    IrPoint3D,
    IrUnboundedGeometry,
    IrUnit,
    IrVector3D,
    IrVessel,
    Quantity,
)
from ocx_rules.geometry_context import GeometryContext
from ocx_rules.model import CheckOutcome, Unchecked
from ocx_rules.packs.best_practice.checks import surface_point_on_trimmed_surface

_UNITS = {
    "Umm": IrUnit(id="Umm", name="millimetre", symbol="mm",
                  dimension_url="D_L", to_si_factor=0.001, si_symbol="m"),
}
_Z = IrVector3D(x=0.0, y=0.0, z=1.0)
_X = IrVector3D(x=1.0, y=0.0, z=0.0)


def _pt(x: float, y: float, z: float = 0.0) -> IrPoint3D:
    return IrPoint3D(x=x, y=y, z=z, unit="Umm")


def _line(p0: IrPoint3D, p1: IrPoint3D) -> IrLine3D:
    return IrLine3D(curve_length=None, start=p0, end=p1)


def _square(x0: float = 0.0, y0: float = 0.0,
            size: float = 1000.0) -> IrCompositeCurve3D:
    """Closed square contour in the z=0 plane (mm)."""
    a, b = _pt(x0, y0), _pt(x0 + size, y0)
    c, d = _pt(x0 + size, y0 + size), _pt(x0, y0 + size)
    return IrCompositeCurve3D(curve_length=None, segments=[
        _line(a, b), _line(b, c), _line(c, d), _line(d, a)])


def _plane(point: IrPoint3D | None, sid: str | None = "surf1") -> IrPlane3D:
    return IrPlane3D(id=sid, point_on_surface=point, normal=_Z, udirection=_X)


def _cylinder(point: IrPoint3D | None, radius_mm: float | None = 1000.0,
              sid: str = "cyl1") -> IrCylinder3D:
    radius = None if radius_mm is None else Quantity(value=radius_mm, unit="Umm")
    return IrCylinder3D(id=sid, origin=_pt(0, 0, 0), axis=_Z,
                        radius=radius, point_on_surface=point)


def _panel(pid: str, surface, contours=(), guid: str | None = None) -> IrPanel:
    return IrPanel(id=pid, guidref=guid,
                   unbounded_geometry=IrUnboundedGeometry(surface=surface),
                   outer_contours=list(contours))


def _ctx(panels=(), plates=(), surfaces=None, collections=None):
    v = IrVessel(id="v1", unit_registry=dict(_UNITS))
    for p in panels:
        v.panels[p.id] = p
    for p in plates:
        v.plates[p.id] = p
    v.surfaces.update(surfaces or {})
    v.surface_collections.update(collections or {})
    return SimpleNamespace(vessel=v, geometry=GeometryContext(v))


_PARAMS = {"on_surface_tolerance_mm": 1.0}


class TestOnSurface:
    def test_point_on_plane_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(500, 500)))])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_point_off_cylinder_is_finding(self):
        # radius 1000 mm, point at 1005 mm from the axis → 5 mm off
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1005, 0, 500)))])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out.unchecked == ()
        assert len(out.findings) == 1
        f = out.findings[0]
        assert f.element_id == "cyl1"
        assert f.guid is None
        assert f.message == ("PointOnSurface lies 5.0 mm off the surface "
                             "(tolerance 1 mm)")

    def test_off_surface_within_tolerance_param_passes(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1005, 0, 500)))])
        out = surface_point_on_trimmed_surface(
            ctx, {"on_surface_tolerance_mm": 10.0})
        assert out == CheckOutcome()

    def test_missing_point_is_skipped_silently(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(None))])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_unbuildable_surface_is_unchecked(self):
        ctx = _ctx(panels=[_panel("p1", _cylinder(_pt(1000, 0, 0),
                                                  radius_mm=None))])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out == CheckOutcome(
            unchecked=(Unchecked("no buildable surface", "cyl1", None),))

    def test_surface_without_id_reports_owner(self):
        surf = IrCylinder3D(id=None, origin=_pt(0, 0, 0), axis=_Z,
                            radius=Quantity(value=1000.0, unit="Umm"),
                            point_on_surface=_pt(1005, 0, 0))
        ctx = _ctx(panels=[_panel("p1", surf, guid="{G1}")])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [(f.element_id, f.guid) for f in out.findings] == [("p1", "{G1}")]
```

Modify `tests/test_rules_best_practice_pack.py`:

```python
EXPECTED_CATEGORIES = {
    "identity": 5,
    "document": 5,
    "references": 8,
    "curves_surfaces": 6,
    "topology": 12,
    "properties": 5,
}


class TestBestPracticePack:
    def test_loads_41_rules(self):
        pack = load_pack()
        assert pack.name == "best_practice"
        assert len(pack.rules) == 41
```

and add after `test_geo_005_declares_center_tolerance`:

```python
    def test_geo_006_declares_on_surface_tolerance(self):
        by_id = {r.rule_id: r for r in load_pack().rules}
        spec = by_id["OCX-GEO-006"]
        assert spec.params["on_surface_tolerance_mm"] == 1.0
        assert spec.severity is Severity.ERROR
        assert "geometry" in spec.requires
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_rules_checks_surfaces.py tests/test_rules_best_practice_pack.py -q -p no:logging`
Expected: collection ERROR in `test_rules_checks_surfaces.py` — `ImportError: cannot import name 'surface_point_on_trimmed_surface'`; pack tests fail on 40 != 41.

- [ ] **Step 3: Create `checks/surfaces.py`**

```python
"""OCX-GEO-006: a surface's PointOnSurface must lie on its trimmed surface.

Candidate surfaces are the support surfaces of panels and plates
(``unbounded_geometry``): inline patches and those reached through a
SurfaceRef (a Surface or every member of a SurfaceCollection). GridRef
planes have no PointOnSurface and are ignored.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ocx_rules.model import CheckOutcome, Finding, OutcomeCollector

_RULE = "OCX-GEO-006"


@dataclass
class _Candidate:
    surface: object
    element_id: str | None
    guid: str | None
    # The sole owner's OuterContour curves; None when the surface is
    # referenced or shared (no OuterContour fallback then).
    contours: tuple | None


def _inline(ug) -> tuple:
    if ug is None:
        return ()
    if ug.surfaces:
        return tuple(ug.surfaces)
    return (ug.surface,) if ug.surface is not None else ()


def _referenced(vessel, ug) -> list:
    """``(geometry, wrapper)`` pairs for a SurfaceRef (wrapper has id/guidref)."""
    ref = ug.surface_ref if ug is not None else None
    if not ref:
        return []
    surf = vessel.surfaces.get(ref)
    if surf is not None:
        return [(surf.geometry, surf)] if surf.geometry is not None else []
    coll = vessel.surface_collections.get(ref)
    if coll is None:
        return []
    return [(m.geometry, m) for m in coll.surfaces if m.geometry is not None]


def _candidates(vessel) -> list[_Candidate]:
    found: dict[int, _Candidate] = {}
    owners = [(p, tuple(p.outer_contours)) for p in vessel.panels.values()]
    owners += [(p, (p.outer_contour,) if p.outer_contour is not None else ())
               for p in vessel.plates.values()]
    for owner, contours in owners:
        ug = owner.unbounded_geometry
        for s in _inline(ug):
            if id(s) in found:
                found[id(s)].contours = None
                continue
            found[id(s)] = _Candidate(
                s, s.id or owner.id, None if s.id else owner.guidref, contours)
        for s, wrapper in _referenced(vessel, ug):
            if id(s) in found:
                found[id(s)].contours = None
                continue
            found[id(s)] = _Candidate(
                s, s.id or wrapper.id, None if s.id else wrapper.guidref, None)
    return list(found.values())


def _check_one(geo, cand: _Candidate, tol_m: float,
               out: OutcomeCollector) -> None:
    pos = getattr(cand.surface, "point_on_surface", None)
    if pos is None:
        return
    param = geo.surface_param(cand.surface)
    if param is None:
        out.unchecked("no buildable surface", cand.element_id, cand.guid)
        return
    p = np.asarray(geo.length.point(pos), dtype=float)
    try:
        uv = np.asarray(param.inverse(p[None, :]), dtype=float)
        d = float(np.linalg.norm(param.evaluate(uv)[0] - p))
    except Exception:
        d = math.nan
    if not math.isfinite(d):
        out.unchecked("surface inversion failed", cand.element_id, cand.guid)
        return
    if d > tol_m:
        out.add(Finding(
            message=(f"PointOnSurface lies {d * 1000:.1f} mm off the surface "
                     f"(tolerance {tol_m * 1000:g} mm)"),
            element_id=cand.element_id, guid=cand.guid))
        return


def surface_point_on_trimmed_surface(context, params) -> CheckOutcome:
    """OCX-GEO-006: PointOnSurface on the surface and inside its trim."""
    out = OutcomeCollector(_RULE)
    tol_m = float(params.get("on_surface_tolerance_mm", 1.0)) / 1000.0
    for cand in _candidates(context.vessel):
        _check_one(context.geometry, cand, tol_m, out)
    return out.outcome()
```

- [ ] **Step 4: Export the check**

In `checks/__init__.py` add the import block (alphabetical by module, after the
`references` import and before `topology`):

```python
from ocx_rules.packs.best_practice.checks.surfaces import (
    surface_point_on_trimmed_surface,
)
```

and add `"surface_point_on_trimmed_surface",` to `__all__` just before
`"surface_normals_and_boundaries",` (keep the list alphabetical):

```python
    "stiffener_end_configurations", "stiffener_inclinations",
    "surface_normals_and_boundaries", "surface_point_on_trimmed_surface",
    "unit_definitions", "unit_refs_resolve",
```

- [ ] **Step 5: Add the catalogue entry**

Append to `rules/curves_surfaces.toml` (after OCX-GEO-005, keep one blank line between rules):

```toml

[[rule]]
id          = "OCX-GEO-006"
title       = "Surface PointOnSurface on trimmed surface"
description = "The mandatory PointOnSurface of a panel or plate support surface must lie on the surface (within the tolerance) and inside its trim boundary: the FaceBoundaryCurve, else the OuterContour of the single panel or plate that owns the surface inline."
source      = "surfaces"
category    = "curves_surfaces"
severity    = "error"
requires    = ["ir", "geometry"]
[rule.check]
custom                  = "ocx_rules.packs.best_practice.checks:surface_point_on_trimmed_surface"
on_surface_tolerance_mm = 1.0
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/test_rules_checks_surfaces.py tests/test_rules_best_practice_pack.py -q -p no:logging`
Expected: all PASS.

If `test_geometry_rules_declare_geometry_requirement` or a catalogue loader
error mentions `source`, check the existing allowed `source` values with
`Select-String -Path packages\ocx-rules\src\ocx_rules\catalogue.py -Pattern source`
and report back rather than inventing a new value.

- [ ] **Step 7: Lint and commit**

```powershell
uv run ruff check packages tests
git add packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/surfaces.py packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/__init__.py packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/curves_surfaces.toml tests/test_rules_checks_surfaces.py tests/test_rules_best_practice_pack.py
git commit -m "feat(rules): OCX-GEO-006 PointOnSurface on-surface check" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: Trim-boundary check

**Files:**
- Modify: `packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/surfaces.py`
- Modify: `tests/test_rules_checks_surfaces.py`

- [ ] **Step 1: Write the failing tests**

In `tests/test_rules_checks_surfaces.py`:

1. Add `import math` after `from __future__ import annotations` (stdlib
   block, before `from types import SimpleNamespace`).
2. Extend the `ocx_model_core.model.ir` import to also include
   `IrExtrudedSurface`, `IrPlate`, `IrPolyLine3D`, `IrSurface`,
   `IrSurfaceCollection`, `ParentKind`, `ParentRef` (keep alphabetical order).
3. Append:

```python
def _cyl_strip(deg0: float, deg1: float, step: float = 5.0) -> IrPolyLine3D:
    """Closed trim on the r=1000 mm z-axis cylinder between two world angles
    (degrees from +x), z = 0..1000 mm."""
    n = int(round((deg1 - deg0) / step))
    angles = [math.radians(deg0 + i * step) for i in range(n + 1)]
    bottom = [_pt(1000 * math.cos(a), 1000 * math.sin(a), 0) for a in angles]
    top = [_pt(1000 * math.cos(a), 1000 * math.sin(a), 1000)
           for a in reversed(angles)]
    return IrPolyLine3D(curve_length=None, vertices=bottom + top + [bottom[0]],
                        is_closed=True)


def _extruded(point: IrPoint3D, fbc=None) -> IrExtrudedSurface:
    """z=0 extrusion of the x-axis line 0..2000 mm along +y (u=x, v=y)."""
    return IrExtrudedSurface(
        id="ext1", base_curve=_line(_pt(0, 0), _pt(2000, 0)),
        sweep=IrVector3D(x=0.0, y=1.0, z=0.0),
        face_boundary_curve=fbc, point_on_surface=point)


def _outside(out: CheckOutcome) -> list[str]:
    return [f.message for f in out.findings]


class TestTrim:
    def test_point_inside_outer_contour_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(500, 500)), [_square()])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_point_outside_outer_contour_is_finding(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1500, 500)), [_square()])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out.unchecked == ()
        assert [(f.element_id, f.message) for f in out.findings] == [
            ("surf1", "PointOnSurface lies outside the trimmed surface "
                      "(500.0 mm from its boundary)")]

    def test_point_within_tolerance_of_boundary_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1000.5, 500)),
                                  [_square()])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_inside_any_of_several_panel_contours_passes(self):
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(2500, 500)),
                                  [_square(), _square(2000, 0)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_plate_outer_contour_used_and_owner_reported(self):
        plate = IrPlate(
            id="pl1", guidref="{PL1}",
            parent_ref=ParentRef(kind=ParentKind.VESSEL, id="v1"),
            outer_contour=_square(),
            unbounded_geometry=IrUnboundedGeometry(
                surface=_plane(_pt(1500, 500), sid=None)))
        ctx = _ctx(plates=[plate])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [(f.element_id, f.guid) for f in out.findings] == [
            ("pl1", "{PL1}")]

    def test_cylinder_trim_straddling_seam_passes(self):
        # The parametric seam of this cylinder is at world -y (270°); a
        # point at 272° has u ≈ -π while the trim's u values lie near +π.
        a = math.radians(272)
        point = _pt(1000 * math.cos(a), 1000 * math.sin(a), 500)
        ctx = _ctx(panels=[_panel("p1", _cylinder(point),
                                  [_cyl_strip(240, 300)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_cylinder_point_opposite_trim_is_finding(self):
        point = _pt(0, 1000, 500)  # world +y, opposite the 240..300° strip
        ctx = _ctx(panels=[_panel("p1", _cylinder(point),
                                  [_cyl_strip(240, 300)])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert len(out.findings) == 1
        assert "outside the trimmed surface" in out.findings[0].message

    def test_face_boundary_curve_takes_precedence_inside(self):
        # FaceBoundaryCurve contains the point; the panel contour does not.
        surf = _extruded(_pt(500, 500), fbc=_square())
        ctx = _ctx(panels=[_panel("p1", surf, [_square(0, 2000)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_face_boundary_curve_takes_precedence_outside(self):
        # FaceBoundaryCurve excludes the point; the panel contour contains it.
        surf = _extruded(_pt(500, 500), fbc=_square(0, 2000))
        ctx = _ctx(panels=[_panel("p1", surf, [_square()])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [f.element_id for f in out.findings] == ["ext1"]

    def test_surface_ref_has_no_outer_contour_fallback(self):
        geom = _plane(_pt(1500, 500))
        panel = IrPanel(id="p1", outer_contours=[_square()],
                        unbounded_geometry=IrUnboundedGeometry(surface_ref="s1"))
        ctx = _ctx(panels=[panel],
                   surfaces={"s1": IrSurface(id="s1", geometry=geom)})
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_surface_collection_members_are_checked(self):
        bad = _cylinder(_pt(1005, 0, 0), sid="m1")
        coll = IrSurfaceCollection(
            id="c1", surfaces=[IrSurface(id="m1w", guidref="{M1}",
                                         geometry=bad)])
        panel = IrPanel(id="p1",
                        unbounded_geometry=IrUnboundedGeometry(surface_ref="c1"))
        ctx = _ctx(panels=[panel], collections={"c1": coll})
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert [f.element_id for f in out.findings] == ["m1"]

    def test_inline_surface_shared_by_two_panels_has_no_fallback(self):
        shared = _plane(_pt(1500, 500))
        ctx = _ctx(panels=[_panel("p1", shared, [_square()]),
                           _panel("p2", shared, [_square(1000, 0)])])
        assert surface_point_on_trimmed_surface(ctx, _PARAMS) == CheckOutcome()

    def test_degenerate_boundary_is_unchecked(self):
        two_points = IrPolyLine3D(curve_length=None,
                                  vertices=[_pt(0, 0), _pt(1000, 0)])
        ctx = _ctx(panels=[_panel("p1", _plane(_pt(1500, 500)),
                                  [two_points])])
        out = surface_point_on_trimmed_surface(ctx, _PARAMS)
        assert out == CheckOutcome(
            unchecked=(Unchecked("unusable trim boundary", "surf1", None),))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_rules_checks_surfaces.py -q -p no:logging`
Expected: FAIL — `test_point_outside_outer_contour_is_finding`,
`test_plate_outer_contour_used_and_owner_reported`,
`test_cylinder_point_opposite_trim_is_finding`,
`test_face_boundary_curve_takes_precedence_outside`,
`test_degenerate_boundary_is_unchecked` (no trim logic yet). The pass-type
tests already pass. All `TestOnSurface` tests still pass.

- [ ] **Step 3: Implement the trim check**

In `checks/surfaces.py` add imports (ruff isort order: third-party block):

```python
import numpy as np
from ocx_geometry.topology2d import point_polyline_distance
from shapely.geometry import Point, Polygon
```

Add these helpers above `_check_one`:

```python
def _trim_boundaries(cand: _Candidate) -> tuple:
    fbc = getattr(cand.surface, "face_boundary_curve", None)
    if fbc is not None:
        return (fbc,)
    return cand.contours or ()


def _inside_uv(param, pts: np.ndarray, uv_p: np.ndarray) -> bool:
    """True when ``uv_p`` lies inside the boundary ``pts`` mapped to uv."""
    buv = np.asarray(param.inverse(pts), dtype=float)
    if param.periodic_u:
        # Put the boundary on the point's branch of the periodic u, then
        # make it continuous so a trim across the seam stays one polygon.
        u = uv_p[0] + np.mod(buv[:, 0] - uv_p[0] + math.pi, 2 * math.pi) - math.pi
        buv[:, 0] = np.unwrap(u)
    if not np.all(np.isfinite(buv)):
        raise ValueError("non-finite boundary uv")
    return bool(Polygon(buv).buffer(0).covers(Point(uv_p)))
```

Replace the final `return` of the `if d > tol_m:` block's tail in `_check_one`
by appending the trim test, so `_check_one` ends as:

```python
    if d > tol_m:
        out.add(Finding(
            message=(f"PointOnSurface lies {d * 1000:.1f} mm off the surface "
                     f"(tolerance {tol_m * 1000:g} mm)"),
            element_id=cand.element_id, guid=cand.guid))
        return

    boundaries = _trim_boundaries(cand)
    if not boundaries:
        return
    best = math.inf
    usable = False
    for curve in boundaries:
        pts = geo.sample(curve)
        if pts is None or len(pts) < 3:
            continue
        try:
            inside = _inside_uv(param, pts, uv[0])
        except Exception:
            continue
        usable = True
        dist = point_polyline_distance(p, np.vstack([pts, pts[:1]]))
        if inside or dist <= tol_m:
            return
        best = min(best, dist)
    if not usable:
        out.unchecked("unusable trim boundary", cand.element_id, cand.guid)
        return
    out.add(Finding(
        message=(f"PointOnSurface lies outside the trimmed surface "
                 f"({best * 1000:.1f} mm from its boundary)"),
        element_id=cand.element_id, guid=cand.guid))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_rules_checks_surfaces.py tests/test_rules_best_practice_pack.py -q -p no:logging`
Expected: all PASS.

If `test_cylinder_trim_straddling_seam_passes` fails, print
`param.inverse(...)` for the point and the boundary to confirm the seam is at
world −y (`CylinderParam` picks `x = _any_perp(z) = +y`, `y = -x`, so
`u = ±π` at world −y) before changing anything.

- [ ] **Step 5: Lint and commit**

```powershell
uv run ruff check packages tests
git add packages/ocx-rules/src/ocx_rules/packs/best_practice/checks/surfaces.py tests/test_rules_checks_surfaces.py
git commit -m "feat(rules): OCX-GEO-006 trim-boundary test" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Docs, full suite, real-model smoke

**Files:**
- Modify: `CHANGELOG.md` (Unreleased → Added)
- Modify: `packages/ocx-rules/CHANGELOG.md` (Unreleased → Added)
- Check only: `.github/copilot-instructions.md:68-70`

- [ ] **Step 1: Changelog entries**

`packages/ocx-rules/CHANGELOG.md`, under `## Unreleased` → `### Added` (first bullet):

```markdown
- `OCX-GEO-006` (error): the mandatory `PointOnSurface` of each panel/plate
  support surface must lie on the surface (`on_surface_tolerance_mm`,
  default 1.0) and inside its trim boundary — the `FaceBoundaryCurve`, else
  the `OuterContour` of the single panel/plate owning the surface inline.
  Surfaces reached via `SurfaceRef` or shared by several elements have no
  `OuterContour` fallback. Converter-filled `(0,0,0)` placeholders in
  upgraded models are reported as off-surface.
```

`CHANGELOG.md`, under `## Unreleased` → `### Added` (append a bullet):

```markdown
- `ocx-rules`: new rule `OCX-GEO-006` — a surface's `PointOnSurface` must
  lie on the trimmed surface.
```

- [ ] **Step 2: Verify the rule-count line**

Run:

```powershell
@'
from loguru import logger
logger.remove()
from ocx_rules.packs.best_practice import load_pack
rs = load_pack().rules
impl = [r for r in rs if r.rule_id not in {"OCX-TOP-006", "OCX-TOP-007"}]
geo = [r for r in impl if "geometry" in r.requires]
print(len(rs), len(impl), len(impl) - len(geo), len(geo))
'@ | uv run python -
```

Expected: `41 39 24 15`. That matches `.github/copilot-instructions.md:68-69`
("39 of 41 rules implemented — 24 content + 15 geometry"), so leave the file
unchanged. If the numbers differ, update those two lines to match.

- [ ] **Step 3: Full suite and lint**

Run: `uv run pytest -q -p no:logging` (≈3.5 min)
Expected: `1636 passed, 42 skipped` — baseline was 1616 passed /
42 skipped; this plan adds 19 tests in the new file and 1 in the pack test
file. Zero failures.

Run: `uv run ruff check packages tests`
Expected: `All checks passed!`

- [ ] **Step 4: Real-model smoke (models/ is git-ignored; skip if absent)**

```powershell
uv run validator validate rules models\exportR5_cadmatic_tc14.3docx --rule OCX-GEO-006 2>$null | Select-Object -Last 15
uv run validator validate rules models\converted\TR03_TC14_cadhu_v320.3docx --rule OCX-GEO-006 2>$null | Select-Object -Last 15
```

Expected (from the design probe):
- `exportR5_cadmatic_tc14`: about 12 findings, all "outside the trimmed
  surface"; 0 "off the surface".
- `TR03_TC14_cadhu_v320`: about 2884 "off the surface" findings (the
  converter's `(0,0,0)` placeholder).

Report the actual counts. Large deviations (e.g. hundreds of trim findings on
cadmatic tc14) mean a bug — stop and report instead of committing.

- [ ] **Step 5: Commit**

```powershell
git add CHANGELOG.md packages/ocx-rules/CHANGELOG.md
git commit -m "docs: changelog for OCX-GEO-006" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

## Out of scope

- Converter filler computing a real `PointOnSurface` instead of `(0,0,0)`
  (`packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py:302`).
- Surfaces not reachable from a panel/plate `unbounded_geometry`.
