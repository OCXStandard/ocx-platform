# OCX 3.3.0rc1 parse + IR support — design

Date: 2026-12-04
Status: approved (brainstorming)

## Goal

Parse OCX 3.3.0 draft models into the schema-neutral IR. The 3.3.0 schema is
an unreleased draft on `OCXStandard/OCX_Schema@working_draft`; no 3.3.0
bindings exist on PyPI. We ship it as release candidate **3.3.0rc1**, with a
locally generated, committed data binding.

### Scope

In scope: vendored XSD, draft binding, loader fallback, version detection,
builder registration, builder + IR extensions for the 3.3.0 changes, tests.

Out of scope: converter/upgrader/serializer targets (`latest_version()` stays
3.2.0), downstream consumers (reports, rules, integrity records, RDF
mapping), `conftest.py` stub discovery.

## 3.2.0 → 3.3.0 draft delta (source of truth for the IR work)

Structural diff of `schemas/ocx_320` vs `working_draft` commit
`59c8ba4c82701b5a5ba7751ad91f185862cde76f`:

- **Brackets.** `Bracket_T` becomes a choice of two modes:
  - *parametric*: `BracketParameters`, `PlateMaterial`, `Offset?`,
    `OuterContour`, `UnboundedGeometry?`, `BracketTopology?`, `CutBy?`,
    `InnerContour*`, `StiffenedBy?`;
  - *catalogue*: `CatalogueBracketRef`, `Transformation`, `PlateMaterial`,
    `Offset?`, `OuterContour`, `BracketSupports`, `CutBy?`, `InnerContour*`,
    `StiffenedBy?`.
  - `BracketTopology` = choice of `LimitedBy` | `BracketSupports`;
    `BracketSupports` = `Support1Limit`…`Support5Limit` (`SupportLimit_T`:
    one of PanelRef/PlateRef/StiffenerRef/EdgeReinforcementRef/PillarRef/
    BracketRef/FreeEdgeCurve3D, plus optional `LapDistance`).
  - `BracketParameters_T` now extends `CatalogueBracketParameters_T`
    (ArmLengthU/V, U/VDirection, Origin, Unose?, Vnose?, FreeEdgeRadius?,
    choice FeatureCope | BracketCope{1..5}; `numberOfSupports`,
    `bracketShape` ∈ {Triangular, Rectangular}) and adds
    `FlangeEdgeReinforcement?`, `hasEdgeReinforcement`, `reinforcementType`.
  - `BracketCope_T` = `FeatureCope_T` + `corner` (1..5).
  - `FlangeEdgeReinforcement_T` adds `FlangeSnipeAngle?` and
    `flangeDirection` ∈ {WithNormal, AgainstNormal}.
  - New `ClassCatalogue/BracketCatalogue` → `CatalogueBracket*`
    (`CatalogueBracketParameters`, `OuterContour`, `GUIDRef`,
    `connectionKind`, `customerCatalogRefName`).
- `Compartment_T`, `PhysicalSpace_T`: new `userDefinedPurpose`.
- `BulbFlat_T`: choice `Width` | `FlangeWidth`.
- `Ellipse_T` (parametric hole): choice `Height`+`Width` |
  `MajorDiameter`+`MinorDiameter`.
- `GUIDRef` moved into `ReferenceBase_T` / new `GUIDReferenceBase_T` /
  `GUIDBoundedRef_T`; `MaterialRefType_T`; `LugPlaterRef_T` →
  `LugPlateRef_T`. Expected to be binding-attribute neutral (verify after
  generation).

## Decisions

| Topic | Decision |
| --- | --- |
| Version | Draft namespace `V330` → `V330rc1`, `schemaVersion` fixed `3.3.0rc1`, binding module `ocx_330rc1` (matches existing `ocx_320rc*` convention). |
| Binding location | Committed in `ocx_model_core/_draft_bindings/ocx_330rc1/`; `DynamicLoader` falls back to it. |
| Builder | Extend `OcxV3Builder` in place; register `(3, 3)`. |
| Catalogue brackets | Reference + catalogue in IR, scalar parameters resolved onto `IrBracket` with `parameters_from_catalogue=True`. |
| Tests | Hand-written 3.3.0rc1 fixtures in a dedicated test file; `conftest.py` unchanged. |

## 1. Schema, binding, loading

- **Vendored XSD.** Fetch `ocx/OCX_Schema.xsd` from `working_draft` (commit
  above). Edit `targetNamespace` and `xmlns:ocx` `//V330//` → `//V330rc1//`
  and `schemaVersion` `fixed="3.3.0"` → `fixed="3.3.0rc1"`. Store in
  `schemas/ocx_330rc1/` with the UnitsML XSD and a `README.md` recording the
  source commit and the edits. Delete the stale `schemas/ocx_330/`. In
  `validation/schema.py` replace `"3.3.0": "ocx_330"` with
  `"3.3.0rc1": "ocx_330rc1"`.
- **Binding.** Generate with
  `uvx --from ocx_databinding databinding generate <xsd> ocx 3.3.0rc1`
  (one-off tool run, not a project dependency). Commit the generated
  `__init__.py` + `ocx_330rc1.py` as
  `ocx_model_core/_draft_bindings/ocx_330rc1/`, with an
  `_draft_bindings/__init__.py` and `README.md` (how to regenerate; delete the
  folder once `ocx` 3.3.0 is on PyPI). Exclude `_draft_bindings/` from ruff.
- **Loader.** `DynamicLoader._load(declaration)`: when the declaration starts
  with `ocx.` and the module cannot be found (`find_spec` returns `None` or
  raises `ModuleNotFoundError`), retry
  `ocx_model_core._draft_bindings.<rest>`; on success log a single warning
  that a draft binding is used. When neither exists, the original
  `ModuleNotFoundError` is re-raised (unchanged behaviour). The parser and
  `import_class` inherit the fallback; the upgrade engine imports bindings
  directly and does not (conversion is out of scope).
- **Version detection.** `_NAMESPACE_RE` accepts an optional `rcN` suffix:
  `//V330rc1//` → `"3.3.0rc1"`.
- **Factory.** `_BUILDER_REGISTRY[(3, 3)] = OcxV3Builder` (`"3.3.0rc1"`
  already parses to `(3, 3)`).

## 2. IR changes

All new fields are **appended** to existing dataclasses with `None` / `[]` /
`False` defaults, so positional construction and 3.0–3.2 output are
unchanged.

New types:

- `IrBracketCope(IrFeatureCope)`: `corner: int | None = None`.
- `IrBracketSupport`: `position: int` (1..5), `ref: IrLimitedByRef`,
  `lap_distance: Quantity | None = None`. `IrLimitedByRef.ref_type`
  vocabulary gains `"PlateRef"`, `"PillarRef"`, `"BracketRef"` (docstring
  updated).
- `IrCatalogueBracket`: `id`, `name`, `guidref`, `connection_kind`,
  `customer_catalog_ref_name`, `arm_length_u`, `arm_length_v`, `unose`,
  `vnose`, `free_edge_radius`, `number_of_supports`, `bracket_shape`,
  `feature_cope`, `bracket_copes`, `origin`, `udirection`, `vdirection`,
  `outer_contour`.
- `IrBracketCatalogue`: `id`, `name`,
  `brackets: dict[str, IrCatalogueBracket]`.

Extended types:

- `IrBracket`: `bracket_shape`, `bracket_copes: list[IrBracketCope]`,
  `flange_snipe_angle`, `flange_direction`,
  `limited_by: list[IrLimitedByRef]`, `supports: list[IrBracketSupport]`,
  `catalogue_bracket_ref: Ref | None`,
  `transformation: IrTransformation | None`,
  `parameters_from_catalogue: bool = False`.
- `IrVessel.bracket_catalogue: IrBracketCatalogue | None`.
- `IrCompartment.user_defined_purpose`, `IrPhysicalSpace.user_defined_purpose`.
- `IrBulbFlatSection.width` (separate from `flange_width`; no aliasing).
- `Ellipse` hole `Height`/`Width` map to the existing
  `IrParametricHole.height` / `width`.

Export the new types from `model/ir/__init__.py`.

**Catalogue resolution.** For a bracket with `CatalogueBracketRef`, look up
`IrVessel.bracket_catalogue.brackets[local_ref]` and copy the scalar
parameters onto `IrBracket` (arm lengths, noses, free-edge radius,
`number_of_supports`, `bracket_shape`, `feature_cope`, `bracket_copes`), set
`parameters_from_catalogue=True`. `origin` / `udirection` / `vdirection`
stay `None`: the catalogue frame is local, and consumers combine
`catalogue_bracket_ref` with `transformation` if they need it. An
unresolvable ref logs a warning and leaves the flag `False`.

## 3. Builder, error handling, testing

**Builder (`OcxV3Builder`).**

- Build `bracket_catalogue` from `ClassCatalogue.bracket_catalogue` before
  any structural parts.
- Extract the panel's inline LimitedBy parsing into
  `_limited_by_refs(limited_by) -> list[IrLimitedByRef]`, used by panels and
  brackets; extend its attribute table with plate, pillar and bracket refs.
- `_bracket_params(bp)` returns the shared parameter fields for both
  parametric brackets and catalogue entries.
- `_build_bracket_supports(raw)` reads `support1_limit`…`support5_limit`
  into `IrBracketSupport`.
- `Transformation` uses the existing transformation helper.
- Compartment, physical-space, bulb-flat and ellipse builders read their new
  attributes.
- All raw access via `getattr(obj, "field", None)`.

**Error handling / logging (loguru).** Draft-binding fallback warns once per
module. Unresolved catalogue ref warns with the bracket id. No new
exceptions; a missing draft binding still ends in the existing
`DynamicLoaderError` / parse failure.

**Testing.** `tests/test_ocx_330rc1_schema.py` (XSD; replaces
`tests/test_ocx330_bracket_schema.py`, which targeted the stale `ocx_330`
schema) and `tests/test_ocx_330rc1_ir.py` (loader, factory, IR). Fixture
documents are composed in code by `tests/ocx330rc1_fixtures.py` from the
3.2.0 stub relabelled to 3.3.0rc1 (no static files; `conftest.py`
untouched):

- `brackets_model()`: parametric bracket with `Support1..3Limit`,
  `BracketCope`, flange snipe angle + direction; parametric bracket with
  `LimitedBy` topology; catalogue bracket + `BracketCatalogue`.
- `misc_model()`: BulbFlat with `Width`, Ellipse hole with `Height`/`Width`.
- Compartment / physical-space `userDefinedPurpose` use inline stub objects
  (their mandatory XML sub-trees are too heavy for a fixture).

Tests:

- each fixture validates against the vendored `ocx_330rc1` XSD;
- the loader resolves `ocx.ocx_330rc1.ocx_330rc1` via the fallback;
- namespace-only detection yields `"3.3.0rc1"`;
- `get_builder("3.3.0rc1")` returns `OcxV3Builder`;
- IR assertions for every new field, including resolved catalogue
  parameters with `parameters_from_catalogue=True`.

**Done when** `uv run pytest` and `uv run ruff check` pass, and the new
fixtures parse into an IR with every 3.3.0 feature populated.
