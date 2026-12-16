# Changelog — ocx-geometry

## 0.4.1 — 2026-12-16

### Added

- `sections_2d.section_contour_np(section, length)` → `(outer, holes)`
  numpy arrays.

### Changed

- `sections_2d` delegates to `ocx_model_core.sections`: bulb flats get a
  realistic Holland outline and tubes get holes. `section_polygon` still
  returns the outer ring only. A bulb flat whose geometry is impossible
  (e.g. an estimated nose radius ≤ 0) now gives `None`, so callers use
  `fallback_polygon()`.
- Bulb flats read `flange_width` as the overall bulb width including the
  web (bulb overhang c = w − t, Holland/OCX convention). Before, the
  outline treated it as the overhang from the web centreline, so outlines
  and PROP-003 results for existing models change slightly (the bulb is
  narrower by about half the web thickness).
- `measure.LengthResolver` subclasses the core `LengthResolver` and only
  adds `point()`; `_FALLBACK_TO_M` is still importable from `measure`.
- Requires `ocx-model-core>=0.9.1,<0.10` (adds `ocx_model_core.sections`).

## 0.4.0 — 2026-12-11

### Changed

- **Breaking:** `section_polygon` returns profiles in the OCX bar-section
  u-v frame: the root point (0, 0) is the lower-left corner of the section
  bounding box, so the shape lies in the first quadrant (u along the
  flange, v along the web). Before, the web was centred on u = 0.
  `fallback_polygon` follows the same convention. Callers place the
  profile with `SectionRef` `OffsetU`/`OffsetV`.
- Requires `ocx-model-core>=0.6,<0.10` (metadata only).

### Fixed

- `RectangularTube` sections get a profile polygon (solid outline) instead
  of `None`.

## 0.3.3 — 2026-12-10

### Changed

- Requires `ocx-model-core>=0.6,<0.9` (metadata only).

## 0.3.2 — 2026-11-27

### Changed

- Requires `ocx-model-core>=0.6,<0.8` (metadata only).

## 0.3.1 — 2026-11-17

### Changed

- Requires `ocx-model-core>=0.6,<0.7` (metadata only).

## 0.3.0 — 2026-11-15

### Added

- `grid.grid_plane(axis, location)`: axis-aligned grid plane (positive
  axis normal).
- `intersect.offset_plane` and `intersect.intersect_surface_plane`:
  surface ∩ plane as 3D polylines inside a uv window — analytic for
  planes, marching squares (saddle resolved by the cell centre) for every
  other surface.
- `SurfaceParam.uv_domain()`: parameter domain (NURBS knot domain;
  extruded `(0, base length, -inf, inf)`; sphere `v ∈ [0, π]`; cone `v`
  bounded at the apex; `None` when no finite bounds are needed).

## 0.2.0 — 2026-11-08

### Removed

- The tessellation modules `lscm`, `mesh_trim`, `uv_tessellator`,
  `bracket`, `sweep`, `backend`, `mesh` and `diagnostics`, and the
  package-level exports `ITessellator`, `RenderResult`,
  `TessellationOptions` and `PartMesh`. Rendering is no longer part of
  the public platform. Dropped dependencies `trimesh`, `networkx` and
  `rtree`.
- `measure.ordered_junction_gaps` (declared-order junction gaps) —
  superseded by `chained_junction_gaps`.

### Added

- `measure.chained_junction_gaps`: order-invariant junction-gap measure —
  segments may attach at either end of the growing chain and may be
  reversed, so declared segment order carries no meaning.

### Fixed

- NURBS curve sampling (`curves._sample_nurbs`): the adaptive sampler now
  seeds its parameter set with every distinct interior knot, so C0 corners
  (full-multiplicity knots, as CAD exports use for plate-contour corners)
  are sampled exactly. Previously the uniform 33-point seed could straddle
  a corner and the sag refinement stop below tolerance, chamfering plate
  corners by up to ~tol (≈7 cm).

## 0.1.0 — 2026-10-20

Initial release.

### Added

- Geometry evaluation kernel for the OCX IR, built on numpy with no
  display stack (depends only on `ocx-model-core`).
- `measure`: length, area and closure measurements on IR geometry,
  including `chain_polylines` and `chain_gap_details` (gap endpoint
  pairs for unclosed boundary chains).
- `curves`: sampling and evaluation of IR curves (lines, arcs, polylines,
  NURBS).
- `surfaces`: IR surface → parametric surface evaluation.
- `sweep`: profile sweeps along traces for stiffeners and pillars.
- `sections_2d`: 2-D section profile outlines.
- `uv_tessellator`: UV-domain triangulation of trimmed surfaces.
- `holes`: hole contour resolution and placement on surfaces.
- `mesh`: triangle-mesh containers and utilities.
- `backend`: numpy backend helpers for tessellation.
