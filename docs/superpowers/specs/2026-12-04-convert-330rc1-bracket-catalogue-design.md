# Convert to OCX 3.3.0rc1 with a bracket catalogue — design

**Status:** approved 2026-12-04
**Builds on:** `2026-12-04-ocx-330rc1-ir-support-design.md` (3.3.0rc1 parse + IR)

## Goal

Extend the converter (`validator convert` / `ocx_model_core.convert`) so a
3.0.x–3.2.0 model can be written as OCX **3.3.0rc1**, and optionally
collect identical brackets into a `BracketCatalogue` and turn them into
catalogue instances (`CatalogueBracketRef` + `Transformation`).

Acceptance model: `models/TR02/TR02_TC08_nast.3docx` (3.1.0, 112 brackets,
all `BracketParameters`, all in panel `ComposedOf`). Probe results: U ⟂ V
for every bracket, contours are single `NURBS3D`, and mapped into the
local frame `(Origin, U, V, U×V)` every bracket of a parameter group has an
identical control polygon (max deviation 0.0, z = 0). Expected outcome:
**4 catalogue entries** (56 + 28 + 27 + 1 instances).

## Non-goals

- Converting *from* 3.3.0rc1 (`SOURCE_VERSIONS` stays 3.0.0–3.2.0).
- Making 3.3.0rc1 the `latest` target.
- Cataloguing anything other than brackets.
- Changing integrity / RDF / rules packages.

## 3.3.0rc1 schema facts used

- `Bracket_T` is a choice of two sequences:
  1. `BracketParameters, PlateMaterial, Offset?, OuterContour, UnboundedGeometry?, CutBy?, InnerContour*, StiffenedBy?`
  2. `CatalogueBracketRef, Transformation, PlateMaterial, Offset?, OuterContour, CutBy?, InnerContour*, StiffenedBy?`
- `ClassCatalogue/BracketCatalogue?` → `CatalogueBracket+`
  (`DescriptionBase_T` + `GUIDRef`, optional `connectionKind`,
  `customerCatalogRefName`) → `CatalogueBracketParameters, OuterContour`.
- `CatalogueBracketParameters_T`: `ArmLengthU, ArmLengthV, UDirection,
  VDirection, Origin, Unose?, Vnose?, FreeEdgeRadius?, (FeatureCope |
  BracketCope{1..5})?`, attributes `numberOfSupports`, `bracketShape?`. No
  edge-reinforcement data. Catalogue frame convention: Origin (0,0,0),
  U = (1,0,0), V = (0,1,0); contour in the z = 0 plane.
- `Transformation_T`: `Origin, PrimaryAxis (U), SecondaryAxis (V)` in
  global coordinates.
- `CatalogueBracketRef_T`: `refType` fixed `ocx:CatalogueBracket`.
- In the generated binding, `BracketT` lists `catalogue_bracket_ref` and
  `transformation` **after** `plate_material`/`offset`/`outer_contour`, so
  xsdata emits branch-2 children in an invalid order (verified) — a
  post-serialization reorder is required.

## Part 1 — 3.3.0rc1 conversion target

**Upgrade (chained).** `Upgrader` supports target `3.3.0rc1` by chaining:
source → 3.2.0 with the existing rule sets, then a 3.2.0 → 3.3.0rc1 hop.
The hop's rule set is nearly empty because 3.3 is mostly additive. The
exception is the bracket cope: the single, unplaced 3.2.0
`BracketParameters/FeatureCope` (deprecated on brackets in 3.3) is renamed to
`BracketCope` with `corner="1"`, the bracket origin, via a rule-set `fills`
entry. Catalogue entries get the same mapping. Fields that are
scalar in 3.2.0 but lists in 3.3.0rc1 (`Bracket.plate_material`, `offset`,
`outer_contour`, `cut_by`, `stiffened_by`; `EndCut*.feature_cope`) are
wrapped into one-item lists — generically by the engine if it does not
already. Dropped/synthesized reports of both hops are concatenated;
`element_renames()` merges both hops (composition of renames) for choice
order restore. `ruleset()` / `TARGET_VERSION` gain the hop without
changing 3.2.0 behaviour.

**Binding lookup.** `upgrade.engine.binding_module()` resolves through
`DynamicLoader` (`DeclarationOfOcxImport("ocx", version)`) so the draft
binding under `ocx_model_core._draft_bindings` is found.

**Serializer.** `OcxV33rc1Serializer(OcxV32Serializer)` overrides
`target_version()` and adds the bracket-catalogue handling (Part 3).
Registered as `_SERIALIZER_REGISTRY["3.3.0rc1"]`. `latest_version()` ignores
release candidates (non-numeric version parts), so `--target latest` stays
`3.2.0`; 3.3.0rc1 is only used when requested explicitly.
`target_xsds("3.3.0rc1")` already resolves via `SUPPORTED_VERSIONS`.

## Part 2 — catalogue pass (`ocx_model_core/catalogue/brackets.py`)

```python
build_bracket_catalogue(ir: IrVessel, *, tol: float = 1e-6,
                        min_count: int = 1) -> CatalogueReport
```

Pure IR → IR (mutates `ir`), no bindings.

**Candidates:** brackets with parameters (not already catalogue instances).
A candidate **conforms** when:
- U and V are orthogonal (|U·V| ≤ tol after normalisation);
- the outer contour is a single NURBS or composite curve whose points lie
  in the local frame's z = 0 plane (|z| ≤ tol);
- it has no edge reinforcement (`has_edge_reinforcement` false and no
  flange data) — `CatalogueBracketParameters` cannot carry it.

**Grouping key** (values unit-normalised to SI): arm lengths U/V, Unose,
Vnose, free-edge radius, cope (FeatureCope or BracketCopes), bracket
shape, number of supports, plus the local-frame contour (curve kinds,
degree and knots exact; control points and weights within `tol`).
Material, thickness, offset, supports and limits are *not* in the key —
they stay on the instance.

**Entries:** groups with ≥ `min_count` members become `IrCatalogueBracket`s
in `ir.bracket_catalogue`, numbered in document order of their first member:
`id = "cbkt_<n>"`, `name = "CB_<armU>x<armV>_<n>"` (arm lengths in mm), GUID
= UUIDv5 over the sorted member ids (deterministic). Parameters come from
the first member with Origin (0,0,0), U (1,0,0), V (0,1,0); the template
contour is the first member's contour mapped to the local frame.

**Instances:** `catalogue_bracket_ref = entry.id`, `transformation =
(Origin, U, V)` from the bracket's own parameters (global), and
`parameters_from_catalogue = True`. The bracket keeps its global
`OuterContour`, `PlateMaterial`, `Offset`, `CutBy`, `InnerContour`,
`StiffenedBy` (all allowed or required on branch 2). `UnboundedGeometry`
is not allowed on branch 2 and is dropped and reported (the plane is
implied by the transformation).

**Non-conforming** brackets stay parametric. `CatalogueReport` lists
entries (id, name, instance count) and skipped brackets with a reason:
`non_orthogonal`, `contour_not_planar`, `contour_mismatch`,
`edge_reinforcement`, `unsupported_contour`, `below_min_count`.

## Part 3 — serialization, API, CLI

**Serializer.** For IR catalogue entries the serializer writes
`ClassCatalogue/BracketCatalogue/CatalogueBracket` (parameters + 2D
`OuterContour` as `NURBS3D`/`CompositeCurve3D` with z = 0). For each
bracket whose `catalogue_bracket_ref` differs from the baseline it sets
`bracket_parameters = None`, `unbounded_geometry = None`, and writes
`CatalogueBracketRef(localRef, refType="ocx:CatalogueBracket", GUIDRef)` and
`Transformation(Origin, PrimaryAxis, SecondaryAxis)`. The catalogue pass runs
after the session baseline is captured, so these are ordinary IR edits.

**Branch order fix.** After `restore_choice_order`, an lxml step moves
`CatalogueBracketRef` and `Transformation` to the front of every `Bracket`
that has them. The existing XSD validation of the written file remains the
safety net.

**API.**
```python
s = open_conversion("m.3docx", target="3.3.0rc1")
report = s.catalogue_brackets(tol=1e-6, min_count=1)
s.write("m_330rc1.3docx")
convert(src, dst, target="3.3.0rc1", bracket_catalogue=True)  # one-shot
```
`ConversionResult` gains `catalogue: CatalogueReport | None`.

**CLI.** `validator convert model.3docx --target 3.3.0rc1
--bracket-catalogue [--min-count N] [--catalogue-tol T]` prints a catalogue
summary (entries, instances, skipped brackets with reasons).

**Errors.** `--bracket-catalogue` (or `catalogue_brackets()`) with a target
older than 3.3 raises `ConversionError` → exit 2. Other exit codes are
unchanged (0 ok / 1 output invalid / 2 cannot convert / 3 cannot write).

## Testing

- `tests/test_bracket_catalogue.py` — unit tests on IR objects: grouping by
  key, tolerance, each skip reason, `min_count`, deterministic ids/GUIDs,
  instance fields.
- `tests/test_convert_330rc1.py` — an in-code 3.1.0 fixture (composed from
  the `ocx_310` stubs) with brackets of two designs plus one
  non-orthogonal bracket: convert to 3.3.0rc1 with and without the catalogue;
  output validates against the vendored 3.3.0rc1 XSD; re-parsing yields
  `bracket_catalogue` entries and resolved catalogue parameters; the
  non-conforming bracket keeps `BracketParameters`; branch-2 element order
  is correct. Plus: `--target latest` still yields 3.2.0; catalogue with a
  3.2.0 target → `ConversionError`; CLI flags and exit codes.
- Opt-in acceptance: convert `models/TR02/TR02_TC08_nast.3docx` (skipped if
  absent — `models/` is git-ignored and the file exceeds the 2 MB
  pre-commit limit): valid output, 4 entries, 112 instances, plate /
  stiffener / panel counts unchanged.
- Existing conversion tests must keep passing unchanged.

## Docs

`packages/ocx-model-core/CHANGELOG.md` (Unreleased), `.github/copilot-
instructions.md` (layout: `catalogue/`; CLI: new flags), `README.md`
convert section.
