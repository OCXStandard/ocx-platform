# OCX-GEO-006 — Surface PointOnSurface lies on the trimmed surface

Date: 2026-12-05 · Status: approved design

## 1. Goal

In OCX 3.2.0 every surface (`Surface_T` → `Plane3D`, `Cylinder3D`,
`Cone3D`, `Sphere3D`, `ExtrudedSurface`, `NURBSSurface`) carries a
**mandatory** `PointOnSurface` — "the point on the surface where the surface
normal vector is defined". A new best-practice rule verifies that this point
lies on the surface **and inside its trimmed region**, for every surface used
as a Panel or Plate `UnboundedGeometry`.

Out of scope: the *optional* `PointOnSurface` directly on `Panel`/`Plate`
(multiple-solution disambiguation); surfaces not reached from any
UnboundedGeometry; GridRef reference planes; a converter filler that computes
a real point instead of the `(0,0,0)` placeholder (follow-up).

## 2. Evidence (probe over `models/`, 2026-12-05)

- Native 3.2.0 export `exportR5_cadmatic_tc14` (2888 NURBS patches in a
  shared SurfaceCollection): max off-surface distance 0 mm; 2876/2888 points
  inside their own `FaceBoundaryCurve`, but only 789 inside the referencing
  panel's OuterContour — the collection is shared by many panels, so the
  patch's own boundary is the right trim.
- Converted `*_v320` models: NURBS/Extruded `PointOnSurface` up to 180 m off
  the surface. Cause: the converter synthesizes the required
  `SurfaceT.point_on_surface` as `(0,0,0)` (`upgrade/engine.py::_synthesize`).
  The rule correctly flags these.

## 3. Rule

`packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/curves_surfaces.toml`:

```toml
[[rule]]
id          = "OCX-GEO-006"
title       = "Surface PointOnSurface on trimmed surface"
description = "The mandatory PointOnSurface of every surface used as a Panel or Plate UnboundedGeometry must lie on the surface (within tolerance) and inside its trimmed region: the surface's FaceBoundaryCurve, else the OuterContour of the single panel/plate that owns the surface inline."
source      = "surfaces"
category    = "curves_surfaces"
severity    = "error"
requires    = ["ir", "geometry"]
[rule.check]
custom                  = "ocx_rules.packs.best_practice.checks:surface_point_on_trimmed_surface"
on_surface_tolerance_mm = 1.0
```

## 4. Algorithm

New module `checks/surfaces.py`, exported from `checks/__init__.py`.

**Candidate collection** (deduplicated by object identity, first owner wins
the bookkeeping):

- For each Panel and Plate with `unbounded_geometry`:
  - inline surfaces (`ug.surfaces`, else `ug.surface`) → owner = that
    element (its OuterContour(s) are the trim fallback);
  - `ug.surface_ref` → `vessel.surfaces[ref].geometry`, or every member
    `geometry` of `vessel.surface_collections[ref]` → owner = None (shared;
    no OuterContour fallback).
  - `ug.grid_ref` → ignored.
- An inline surface object reached from more than one element (not expected)
  has its owner cleared → no OuterContour fallback.

**Per surface** (`tol = on_surface_tolerance_mm / 1000`, metres):

1. `point_on_surface is None` → skip silently (3.1-era surfaces; the schema
   check covers the mandatory element).
2. `param = geo.surface_param(surface)`; None → `unchecked("no buildable
   surface")`.
3. `p = geo.length.point(point_on_surface)`; `uv = param.inverse(p)`;
   `d = ‖param.evaluate(uv) − p‖`. Non-finite `d` → unchecked
   ("surface inversion failed"). `d > tol` → finding
   "PointOnSurface lies {d mm} off the surface (tolerance {tol mm})";
   stop (no trim check).
4. Trim boundary: sample `surface.face_boundary_curve` (Extruded/NURBS); else,
   if the surface has an owner, the owner's OuterContour(s) (panel:
   `outer_contours`, any of them may contain the point; plate:
   `outer_contour`); else no trim check → pass.
5. Map boundary samples to uv with `param.inverse`; if `param.periodic_u`,
   unwrap boundary u relative to the point's u (shift by multiples of 2π into
   `(u_p − π, u_p + π]`, then `np.unwrap` along the ring). Point passes if it
   lies inside the shapely `Polygon(uv).buffer(0)`, or its 3-D distance to
   the sampled boundary polyline (`point_polyline_distance`) is ≤ tol.
   Otherwise finding "PointOnSurface lies outside the trimmed surface
   ({dist mm} from its boundary)". Unbuildable polygon (< 3 samples, shapely
   error) → unchecked ("unusable trim boundary").

**Finding/unchecked identity**: the surface's own `id` (guid None); if the
surface has no id, the owner element's id/guid.

All geometry failures degrade to `unchecked`, never raise (lean-pass policy).

## 5. Tests

New `tests/test_rules_checks_surfaces.py`, IR built inline (pattern of
`tests/test_rules_checks_properties.py`):

- Plane panel, point inside OuterContour → pass.
- Plane panel, point on the plane but outside OuterContour → "outside
  trimmed" finding; within tol of the boundary → pass.
- Cylinder, point off the surface by 5 mm → "off the surface" finding;
  tolerance param 10 mm → pass.
- Cylinder whose trim straddles the u seam (periodic unwrap) → pass.
- Surface with FaceBoundaryCurve takes precedence over OuterContour.
- SurfaceRef to a shared surface without FaceBoundaryCurve → on-surface check
  only (no OuterContour fallback).
- `point_on_surface=None` → no finding, no unchecked.
- Unbuildable surface → unchecked "no buildable surface".
- Pack test: `tests/test_rules_best_practice_pack.py` rule count 40 → 41 and
  the new param default.

Real-model smoke (not committed): `exportR5_cadmatic_tc14` ≈12 trim
findings, 0 off-surface; converted `TR03_TC14_cadhu_v320` ≈2884 off-surface.

## 6. Docs

- `CHANGELOG.md` and `packages/ocx-rules/CHANGELOG.md` (Unreleased/Added).
- `.github/copilot-instructions.md` rule-count line (recount implemented vs
  total from the catalogue at implementation time).
