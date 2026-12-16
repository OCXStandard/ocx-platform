# Changelog — ocx-model-core

## 0.9.1 — 2026-12-16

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
- `contour_properties` also returns `None` when a hole is not inside the
  outer ring or crosses it or another hole.
- `ocx_model_core.model.units.LengthResolver` (moved from
  `ocx_geometry.measure`) with the new `angle_rad()`.
- `IrCylinder3D.face_boundary_curve` and `IrCone3D.face_boundary_curve`,
  filled by the v3 builder from the surface's FaceBoundaryCurve
  (previously dropped).

### Changed

- The `hp-bulb-flat` filler takes its HP catalogue data and r-estimator from
  `ocx_model_core.sections.holland`; behaviour is unchanged.

## 0.9.0 — 2026-12-11

### Added

- `IrStiffener.section_offset_u`/`section_offset_v` and the same on
  `IrPillar`: the `SectionRef` `OffsetU`/`OffsetV` (shift of the section
  root point from the trace), read by the v3 builder. `None` when absent.

## 0.8.0 — 2026-12-10

### Added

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
  - The built-in `point-on-surface` filler sets a missing NURBS
    `PointOnSurface` to the corner control point `P[0][0]`, which lies
    exactly on a clamped NURBS surface, instead of the (0,0,0)
    placeholder. Unclamped surfaces keep the placeholder and get a warning.
- OCX 3.3.0 draft support as release candidate `3.3.0rc1`: vendored XSD
  (`schemas/ocx_330rc1/`), a generated draft binding in `_draft_bindings/`
  used by `DynamicLoader` when the `ocx` package lacks the version, namespace
  detection of `rcN` versions, and `OcxV3Builder` registered for `(3, 3)`.
- IR: `IrBracket` gains `bracket_shape`, `bracket_copes` (`IrBracketCope`),
  `flange_snipe_angle`, `flange_direction`, `limited_by`, ordered `supports`
  (`IrBracketSupport`), `catalogue_bracket_ref`, `transformation` and
  `parameters_from_catalogue`; `IrVessel.bracket_catalogue`
  (`IrBracketCatalogue` / `IrCatalogueBracket`);
  `IrCompartment` / `IrPhysicalSpace.user_defined_purpose`;
  `IrBulbFlatSection.width`. All appended with empty defaults.
- `IrLimitedByRef.ref_type` adds `PlateRef`, `PillarRef`, `BracketRef`.
- Conversion to OCX **3.3.0rc1** on request (`open_conversion(…, target="3.3.0rc1")`,
  `validator convert --target 3.3.0rc1`): a chained upgrade (source → 3.2.0 →
  3.3.0rc1) and `OcxV33rc1Serializer`. `--target latest` stays 3.2.0
  (`latest_version()` skips release candidates). `upgrade.engine.binding_module`
  resolves through `DynamicLoader`, so it finds the draft binding.
- Bracket catalogue pass `ocx_model_core.catalogue.build_bracket_catalogue`
  (`ConversionSession.catalogue_brackets`, `convert(…, bracket_catalogue=True)`,
  `validator convert --bracket-catalogue [--min-count N] [--catalogue-tol T]`).
  It collects identical orthogonal brackets with planar NURBS/composite contours
  into `ClassCatalogue/BracketCatalogue` entries, and writes those brackets as
  catalogue instances (`CatalogueBracketRef` + `Transformation`). Instances
  without supports get three placeholder `FreeEdgeCurve3D` supports, because the
  schema requires them. `ConversionResult.catalogue` holds the `CatalogueReport`
  (entries, skipped brackets with reasons, synthesized supports, dropped planes).
  `OcxV33rc1Serializer.postprocess` re-sorts the segments of written
  `CompositeCurve3D`s (catalogue contours, instance support limits) into chain
  order, so mixed-type composites (e.g. Line + CircumArc) keep their segment
  order in the XML.
- `IOcxSerializer.postprocess` hook. The serializer field writers
  (`set_field`/`set_ref`/`ensure`) write item 0 of list-typed fields.
- IR: `IrPlate.unbounded_geometry` carries the plate's own OCX
  `UnboundedGeometry` (GUIDRef-only SurfaceRefs resolved like panels').

### Changed

- `IrBracket.limited_by` is populated from the Bracket `LimitedBy` element,
  which also exists in OCX 3.0–3.2. Brackets parsed from 3.0–3.2 models
  therefore now carry their `LimitedBy` references (previously always
  empty); all other 3.0–3.2 IR output is unchanged.

### Fixed

- `IrCompositeCurve3D.segments` and multi-curve contours (`Contour3D_T`,
  e.g. `OuterContour`) now follow the XML document order of their curve
  children for every schema version. The bindings keep one list per curve
  type, so mixed chains (e.g. Line, CircumArc, Line) used to come back
  grouped by type. `OcxParser` wraps those per-type lists in
  `parsers.parser.CurveList`, which records the order as `document_order`
  (some bindings are slotted, so nothing is attached to binding instances).
  `OcxV3Builder` uses that order and falls back to grouping by type when the
  lists were edited after parsing.
- Converted models now carry `xsi:schemaLocation` on the root element
  (the target namespace URL twice, as in the source models).
- Converting to 3.3.0rc1 turns the bracket `FeatureCope` (deprecated on
  brackets in 3.3) into a `BracketCope` at corner 1, the bracket origin.
  This applies to plain `BracketParameters` and to bracket-catalogue entries.
  The upgrade `RuleSet` gains `fills`, exact values for target-required
  fields such as `BracketCope@corner`.

### Removed

- The stale vendored `schemas/ocx_330/` and its `"3.3.0"` entry in
  `SUPPORTED_VERSIONS` (replaced by `"3.3.0rc1"`).

## 0.7.1 — 2026-11-28

### Added

- `IrVessel` gains `guidref`, populated from the Vessel `GUIDRef` exactly as
  written in the file (`None` when absent). It is the last field of the
  dataclass, so positional construction is unchanged.

## 0.7.0 — 2026-11-27

### Added

- Schema conversion of OCX 3.0.0 / 3.0.1 / 3.1.0 / 3.2.0 models to 3.2.0:
  `open_conversion(src)` (edit `session.ir`, then `session.write(dst)`) and
  `convert(src, dst)`. Lossless: values without a 3.2.0 home and placeholders
  for newly required fields are reported in `ConversionResult.dropped` /
  `.synthesized`; the output is XSD-validated before it is kept, and the
  temporary file is always cleaned up.
- Steel grades: the 3.2.0 `GradeValue` only has A, B, D, AH, DH, EH. A/B/D
  are kept; A32/36/40 → AH, D32/36/40 → DH, E/F32/36/40 → EH and C → B are
  approximations and are reported as dropped (the strength/toughness level
  is lost).
- `GUIDRef`s in legacy formats (braces, no hyphens; ≤ 3.1.0 allows any
  spacing characters) are reformatted to the 3.2.0 8-4-4-4-12 pattern with
  the hex digits unchanged; only values that are not 32 hex digits are
  dropped and reported.
- An empty `<ReferenceSurfaces/>` (valid up to 3.1.0, invalid in 3.2.0) is
  omitted; it carries no data.
- IR edits: clearing a part's material/section ref clears only the ref
  attributes (the `PlateMaterial`/`SectionRef` element and its
  thickness/scantlings are kept); deleting an element (e.g. a panel) whose
  child parts are still in the IR raises `ConversionError` (no cascading
  deletes).
- `ocx_model_core.upgrade` (rule-driven binding upgrader) and
  `ocx_model_core.serializers` (IR overlay, choice-order restoration).
- `ConversionError(ValueError)`.

### Fixed

- OCX 3.0.x HalfRoundBar `Width` and OCX < 3.2.0 SuperElliptical
  `Width`/`Height` are now read as `diameter` / `major_diameter` /
  `minor_diameter` (legacy super-elliptical holes gain geometry).

## 0.6.1 — 2026-11-20

### Added

- `IrPlate` gains `offset`, populated from the plate's `Offset` element
  (material offset from the parent surface, positive along its normal).

### Fixed

- OCX 2.8.6 points (`<X/><Y/><Z/>` quantity children) and vectors
  (`x`/`y`/`z` attributes) were read as (0,0,0); the 2.8.6 normalisation
  pass now exposes them as the 3.x `coordinates`/`unit` and `direction`.
- Panel `SurfaceRef`s that carry only a `GUIDRef` resolve to the id of the
  referenced surface or surface collection (kept as the GUID when
  unresolved). `IrSurfaceCollection` gains `guidref`.

## 0.6.0 — 2026-11-16

### Added

- Panel `functionType` inheritance is resolved in the IR: plates,
  brackets, stiffeners, pillars and edge reinforcements without their own
  `functionType` take the panel's; a child value overrides it. New
  `function_type_inherited` flag on those IR classes; `IrBracket` gains
  `function_type`.
- `IrBracket` gains `outer_contour`, `plane` and `offset`, populated
  from the bracket's `OuterContour`, `UnboundedGeometry/Plane3D` and
  `Offset` elements.

### Fixed

- `IrUnboundedGeometry.surfaces` keeps every inline surface of an
  `UnboundedGeometry` (the builder used to keep only the first, so a hull
  shell panel made of many NURBS patches came out as its flat bottom
  patch). `surface` is still the first of them.

- `UnboundedGeometry` surface/grid references are list-valued in the
  3.0.x/3.1.x bindings and were read as raw lists, leaving panel surfaces
  unresolved (all plates skipped when rendering such models); the builder
  now unwraps the first element.
- `CutBy`/`PlateCutBy` `SlotContour` entries are now read into
  `cut_by_holes` alongside `Hole2DContour` (identical shape), so slot
  cut-outs are subtracted in downstream area checks.

## 0.5.0 — 2026-10-20

Initial release as a standalone workspace package, split out of the former
monolithic `ocx-model-validator`. For the pre-split history see the
workspace-root `CHANGELOG.md`.

### Added

- `OcxParser`: parses `.3docx` files by detecting the `schemaVersion` and
  dynamically loading the matching versioned `ocx` data-binding module via
  `DynamicLoader` / `DeclarationOfOcxImport` (no static binding imports).
- Builder layer: `get_builder(version)` factory with `_BUILDER_REGISTRY`
  dispatch and major-version fallback.
  - `OcxV3Builder` handles all OCX 3.x models (reads 3.2.0 element names
    first, falling back to 3.1.0 names).
  - `Ocx286Builder` handles the legacy 2.8.6 namespace, normalising
    list-vs-scalar field differences before delegating to the v3 logic.
- Schema-neutral IR: frozen dataclasses rooted at `IrVessel`, with all
  structural parts (panels, plates, stiffeners, brackets, pillars,
  materials, sections, compartments) in flat dicts keyed by `id`;
  children carry `ParentRef` back-references. Panel `OuterContour` curves
  are built into `IrPanel.outer_contours`.
- Units: `UnitConverter` and `build_unit_registry` resolve raw OCX unit id
  strings (e.g. `"Umm"`) to SI.
- Offline XSD validation (`validation/schema.py`) against vendored OCX and
  UnitsML schemas (3.1.0, 3.2.0, and 2.8.6 with its single XSD-1.1
  `xs:assert` stripped for lxml compatibility).
- `writeback`: apply scantling reports back onto `.3docx` files.
- `generate_stubs`: repo-internal script generating XML test stubs from
  models in `./models/`.
- Exception hierarchy in `exeptions.py`: `XmlParserError`, `SourceError`,
  `DynamicLoaderError`, `ConverterError` / `ConverterWarning`.
