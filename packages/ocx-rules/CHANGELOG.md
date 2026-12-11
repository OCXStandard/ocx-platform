# Changelog — ocx-rules

## 0.2.1 — 2026-12-11

### Changed

- Requires `ocx-model-core>=0.8,<0.10` and `ocx-geometry>=0.3.3,<0.5`
  (metadata only; OCX-PROP-003 measures section area, which the
  `ocx-geometry` 0.4 u-v frame does not change).

## 0.2.0 — 2026-12-11

### Fixed

- `RuleManager.rules`/`run` raise `ConfigError` for requested rule ids that
  no pack defines (e.g. the removed `OCX-PROP-005`) instead of silently
  running nothing; `validator validate rules --rule` then exits 2.

### Removed

- `OCX-PROP-005` (part COG within part geometry): its bounding-box test
  produced false positives.

### Added

- `OCX-GEO-006` (error): the mandatory `PointOnSurface` of each panel/plate
  support surface must lie on the surface (`on_surface_tolerance_mm`,
  default 1.0) and inside its trim boundary — the `FaceBoundaryCurve`, else
  the `OuterContour` of the single panel/plate owning the surface inline.
  Surfaces reached via `SurfaceRef` or shared by several elements have no
  `OuterContour` fallback. Converter-filled `(0,0,0)` placeholders in
  upgraded models are reported as off-surface.
- Unchecked elements: checks may return `CheckOutcome(findings, unchecked)`;
  `RuleResult.unchecked` lists elements a check could not evaluate (with a
  reason) without changing PASSED/FAILED. `OutcomeCollector` builds outcomes
  inside checks. All 14 geometry-dependent best-practice checks report
  unchecked elements (unsampleable/reference-only traces, missing surfaces,
  thickness or density, caught exceptions, …).
- Exporter plausibility rules (`checks/plausibility.py`):
  `OCX-TOP-010` inclination Position must lie on the trace (error,
  50 mm); `OCX-TOP-011` stiffener WebDirection must not lie in the panel
  surface plane (error, ≥ 80° from the normal); `OCX-TOP-012` WebDirection
  more than 30° from the surface normal (warning);
  `OCX-PROP-006` inclination positions / MouldedCOGs shared by ≥ 3 parts
  (warning, one finding per part). Web checks use every inline patch of
  multi-surface panels (`UnboundedGeometry.surfaces`).
- Per-rule schema-support markers: rules may declare
  `schemas = ["3.2", "3.3"]` in their TOML definition; the
  `RuleManager` skips rules not applicable to the loaded model's
  schema family (`ValidationContext.schema_version`), reporting them
  as `SKIPPED` with the reason. Rules without the marker run on all
  versions. `OCX-PROP-004` (TraceLine on stiffeners) is the first
  rule restricted this way (3.2/3.3 only).
- `OCX-GEO-005`: in addition to planarity, catalogue hole contours
  are now verified to be **centered** at the catalogue origin — XY
  bounding-box centre within the new `center_tolerance_mm` parameter
  (default 1.0 mm), one finding per `Hole2D`. Purely parametric
  shapes are centered by construction and skipped.
- `OCX-TOP-005`: seamed panels are now also verified to have
  **closed plate outer contours** — the gap between the first and
  last sample of each plate's `OuterContour` must not exceed
  `tolerance_mm`, closing the "pattern must subdivide the panel into
  closed plate contours" aspect of the rule.
- `OCX-TOP-001` checks panels bounded by `GridRef`s instead of reporting
  them unchecked: grid planes (with `Offset`) are intersected with the
  panel surface, all boundaries (plus surface parameter-domain edges) are
  polygonized in the surface's uv space, and the union of the faces inside
  the panel's OuterContour must match that contour ("not closed"
  otherwise, also for L/U/T-shaped panels) and be bounded by every
  LimitedBy boundary (one "does not bound the panel" finding per stray
  boundary; GridRefs are measured by analytic plane distance, so planes
  lying on a surface edge count). Location-only
  grid ref planes are synthesized from their coordinate-system axis, also
  for `UnboundedGeometry/GridRef` panel surfaces; this also lets
  `OCX-TOP-011`/`OCX-TOP-012` evaluate stiffeners on location-only
  grid-plane panels, which were previously unchecked. Unresolvable GridRefs
  are reported as dangling; GridRef panels without an OuterContour stay
  unchecked ("cannot determine panel extent"), as do those whose
  OuterContour is not a valid polygon ("unusable OuterContour").
- `OCX-PROP-001` and `OCX-TOP-004` also check plates without an owning
  panel (e.g. plates parented to the Vessel) via
  `GeometryContext.plate_surface`: the plate's own `UnboundedGeometry`,
  else the owning panel's surface, else a plane fitted to a planar outer
  contour (new param `planarity_tolerance_mm`, default 1.0).

### Fixed

- `OCX-REF-002`: the cardinality check now counts `Plate` elements
  inside `ComposedOf` (`ocx:ComposedOf/ocx:Plate`) instead of the
  wrapper elements — an empty `<ocx:ComposedOf/>` no longer
  satisfies the rule.

- `OCX-TOP-002`: composite-curve continuity is now order-invariant —
  junction gaps are measured on the best end-to-end chain
  (`chained_junction_gaps`) instead of declared segment order, which
  false-flagged exporters emitting segments out of order.
- `OCX-PROP-002`: panel weight/CoG reconciliation now sums **all**
  children parented to the panel (plates, stiffeners, edge
  reinforcements, brackets, pillars) instead of plates only.
- `OCX-TOP-008`: the fixed 90° normal-angle threshold is replaced by a
  shared-edge handedness test (`sign((t × d) · n)` with strict-majority
  voting; ties pass), so consistently oriented sharp knuckles no longer
  produce findings while flipped faces still do. The
  `angle_tolerance_deg` parameter is removed; the median normal angle is
  kept in the finding message for diagnosability. Shared-edge sampling
  hardened for curved seams (nearest-neighbour point chaining, evenly
  spread sample stations, bounded dedup).

### Changed

- Requires `ocx-model-core>=0.8,<0.9` (reads `IrPlate.unbounded_geometry`)
  and `ocx-geometry>=0.3.3,<0.4` (grid planes and surface/plane
  intersection).
- `OCX-PROP-001` / `OCX-TOP-004`: unchecked reasons renamed ("no owning
  panel" / "no buildable panel surface" → "no support surface" /
  "no buildable support surface"). Plates whose panel surface does not
  resolve are now checked against a plane fitted to their outer contour
  instead of being reported unchecked; a plate's own `UnboundedGeometry`
  takes precedence over its panel's.

## 0.1.1 — 2026-11-27

### Changed

- Requires `ocx-model-core>=0.6,<0.8` (metadata only).

## 0.1.0 — 2026-10-20

Initial release.

### Added

- Rule model: `RuleSpec`, `RuleResult`, `Finding`, `Severity`,
  `RuleStatus`.
- `ValidationContext` with lazy lxml tree and lazy `IrVessel` build, plus
  `XmlIndex` — a shared single-pass identity/reference document scan.
- TOML rule catalogues with load-time validation (`catalogue.py`) and
  parameterized check primitives (`PRIMITIVE_REGISTRY`).
- `RuleManager`: entry-point pack discovery and rule execution.
- User TOML configuration: disable rules, override severities and
  parameters (`config.py`).
- `GeometryContext`: geometry services for checks, loading `ocx-geometry`
  lazily when installed (including per-ref boundary curve resolution).
- Built-in `best_practice` pack: 34 of 36 rules implemented (24 content +
  10 geometry); compartment rules OCX-TOP-006/007 are deferred stubs.
