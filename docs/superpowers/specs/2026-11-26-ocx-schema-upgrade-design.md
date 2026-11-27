# OCX 3.x → latest schema conversion — design

Date: 2026-11-26
Status: approved

## Goal

Convert OCX 3.0.0, 3.0.1, 3.1.0 and 3.2.0 models to the latest supported
schema version (today 3.2.0) by mapping IR objects onto the target xsdata
binding classes and serializing the result to XML — **losslessly** for
everything the target schema can represent.

Success criteria (all must hold for every full-model fixture):

1. The output validates against the bundled target XSD.
2. `normalise(build(convert(src))) == normalise(build(src))`. `normalise`
   is a test helper that applies exactly this closed list:
   - `IrVessel.schema_version` cleared;
   - `IrMaterial.material_type` cleared (`None` → `"steel"` for legacy
     `Material`);
   - enum values replaced by their value, QName values by their local name
     (enums of different binding modules never compare equal);
   - `float('nan') == float('nan')`;
   - every field reported in `ConversionResult.dropped` or
     `ConversionResult.synthesized` reset to `None` on **both** sides. A
     report carries `owner_id` (nearest id-bearing binding ancestor) and
     `owner_is_self`; the reset applies to attribute `field` of the IR
     object with that id when `owner_is_self`, otherwise to attribute
     `field` of every IR object nested inside it. IR attribute names equal
     binding field names for every reported field except
     `contour_bounds`, which resets `contour_start`/`contour_end`/
     `contour_mid_point`;
   - source-side `compartment_purpose` and `IrMaterial.grade` values
     translated through the `RuleSet` enum maps (exact renames such as
     `Cargo`→`cargo_compartment` are not reported).
   Any other difference is a failure. Prototype: criteria 2 and 3 hold on
   all five fixtures (both TR02 3.1.0 models, both native 3.2.0 models and
   the 3.0.0 model).
3. `ocx-integrity diff` between manifests built (same key) from the two
   **normalised** IRs of criterion 2 reports no changes. Integrity hashes
   cover `material_type` and the synthesized placeholders, so raw manifests
   legitimately differ.
4. 3.2.0 → IR → 3.2.0 is XML-equivalent after canonicalisation: blank text
   and comments removed, attribute order ignored, numeric attribute values
   (including space-separated lists) compared as floats, attributes absent on
   one side but equal to their XSD-declared default on the other ignored,
   and `xsi:schemaLocation` ignored.

## Decisions

| Topic | Decision |
|---|---|
| Fidelity | Lossless for everything with a 3.2.0 equivalent; fields with no home in 3.2.0 are dropped, logged and reported |
| Sources | 3.0.0, 3.0.1, 3.1.0, 3.2.0 (round-trip / normalise). 2.8.6, rc and unknown versions rejected |
| Target | "latest" = highest registered serializer (3.2.0; a 3.3.0 XSD is bundled but no `ocx_330` binding exists yet) |
| Approach | IR-primary + residual passthrough (B). Rejected: full IR enrichment (A, ~4× IR growth: 534 binding classes / 2,576 fields vs 83 IR classes / 618 fields); binding→binding only (C, IR not the source) |
| Placement | `ocx-model-core` (`upgrade/`, `serializers/`, `convert.py`); CLI `validator convert` in `ocx-model-validator` |
| IR edits | Edits, additions and deletions of id-bearing IR objects are serialized |
| Legacy `Material` | → `Steel` (its fields are steel-type: grade, yield/ultimate stress) |
| 3.0.x `HalfRoundBar` Height/Width | `Diameter = Width`; `Height` dropped silently when it equals `Width/2`, otherwise dropped and reported |
| 3.0.x/3.1 `RoundBar.Height` | → `Diameter` |
| 3.0/3.1 `SuperElliptical` Height/Width | `MajorDiameter = Width`, `MinorDiameter = Height` |
| 3.1 `PlateCutBy/OuterContour` | → `PlateCutBy/InnerContour` (rename restricted to that parent) |
| `EdgeReinforcementRef` `GUIDRef` | Dropped and reported (3.2.0 has no such attribute) |
| `GUIDRef` in a legacy format (≤ 3.1.0 allows 32 hex digits with any spacing characters, e.g. `{BA3A77C2-…}` or no hyphens) | Reformatted to 8-4-4-4-12; hex digits and case are unchanged |
| `GUIDRef` values that are not GUIDs (not 32 hex digits; e.g. a 3.0.0 exporter writes section names into `SectionRef/@GUIDRef`) | Dropped and reported |
| Empty `<ReferenceSurfaces/>` (allowed up to 3.1.0; 3.2.0 requires at least one surface) | Omitted silently — it carries no data and is optional on `Vessel` |
| New XSD-required 3.2.0 content (`BoundedRef` `ContourBounds`/`Offset`/`OffsetDirection`, `Surface` `PointOnSurface`/`Normal`, `RefPlane@displayGrid`, `BulbFlat` `FlangeWidth`/`BulbAngle`/`BulbOuterRadius`, …) | Filled with neutral placeholders (zeros, `false`, unit `Um`), as native exporters do; each one reported as a `SynthesizedField` |
| `GradeValue` (16 → 6 members) | `A`,`B`,`D` kept; `A32/36/40`→`AH`, `D32/36/40`→`DH`, `E32/36/40`→`EH`, `F32/36/40`→`EH`, `C`→`B` — all approximated and reported (the strength/toughness level is lost); an enum value with no target on a required field raises `ConversionError` |
| 3.0.x `CompartmentPurposeValue` | `Cargo`→`cargo_compartment`, `Ballast`→`ballast_tank`, `Machinery`→`machinery_compartment`, `Void`→`void`, `Passageway`→`passageway`, `Access`→`access_trunk` (exact); `Freshwater`/`Fuel`/`Lube`→`tank`, `Other`/`Miscellaneous`→`user_defined` (approximated and reported) |
| Choice-group order | Restored by a post-serialization lxml pass (see below); upstream binding regeneration rejected |
| Fixtures | 3.1.0: `tests/data/integrity/TR02_TC0{1,4}_ai3dx.3docx`; native 3.2.0: `tr04_tc13_ai3dx.3docx` and `tr05_tc04a_mbrh.3docx` (consortium test-round models, 42/69 KB) copied to `tests/data/convert/`; 3.0.0: the committed full model `tests/data/ocx_300_stubs/ocxxml.3docx` (26 MB, source itself XSD-invalid, so criterion 1 is the output only) under the `integration` marker |

## Architecture

```
src.3docx ─OcxParser─► raw 3.x binding ─┬─ OcxV3Builder ─► IrVessel (+ baseline snapshot of owned collections)
                                        └─ Upgrader ─► raw 3.2.0 binding ("skeleton")
IrVessel + skeleton ─ OcxV32Serializer (overlay) ─► 3.2.0 binding
    ─ XmlSerializer ─► XML ─ restore_choice_order(source XML) ─► out.3docx ─ XSD validation
```

The IR is the source of truth for every field a mapper owns ("IR wins").
The skeleton supplies everything else, so the IR stays shallow and can be
enriched incrementally — each IR addition shrinks the residual.

## Components

### `ocx_model_core/upgrade/` — binding → binding up-converter

- `Upgrader(source_version, target_version)`; `upgrade(obj)` recursively
  walks the source dataclass tree and copies fields by name into target
  classes. The target class of a value is taken from the **target field's
  type hint** when that is a single dataclass, otherwise from the
  same-named class in the target module. Enums are converted by value;
  scalar↔list cardinality differences are reconciled (a list of >1 into a
  scalar is an error). Same-version input is returned unchanged.
- `rules.py`: per-source-version `RuleSet` with
  - **field renames** `(class, field) → field`, looked up along the source
    class MRO: `physical_properties → mass_properties`,
    `dry_weight → moulded_dry_weight`,
    `center_of_gravity → moulded_center_of_gravity`,
    `MaterialCatalogue.material → steel`, `Plane3D.origin → point_on_surface`,
    `UnboundedGeometry.grid_ref/surface_ref → unbounded_grid_ref/unbounded_surface_ref`,
    `Occurrence.stiffener_ref/seam_ref/edge_reinforcement_ref → str_*`,
    `Occurrence.hole_ref → hole_contour_ref` (3.0.x),
    `RoundBar.height → diameter` (3.0.x, 3.1.0),
    `HalfRoundBar.width → diameter` (3.0.x),
    `SuperElliptical.width/height → major_diameter/minor_diameter`,
    `PlateCutBy.outer_contour → inner_contour` (3.1.0);
  - **class renames** for values without a target type hint (root
    elements): `Material → Steel`, `PhysicalProperties → MassProperties`,
    `DryWeight → MouldedDryWeight`, `CenterOfGravity →
    MouldedCenterOfGravity`;
  - **enum value maps** `(enum class, value) → (value | None, exact)`:
    `GradeValue` and `CompartmentPurposeValue` (see Decisions); `None` or
    inexact mappings are reported as drops; a value that converts to `None`
    is never written — the required-field pass fills it or raises
    `ConversionError`;
  - **drops** `(class, field) → reason`, consulted only when the target has
    no such field: 3.0.0 ref `name` attributes, ref `guidref` attributes
    the 3.2.0 refs no longer carry (`EdgeReinforcementRef`),
    `WebStiffenerRef` `position`/`contour_bounds`, 3.0.x
    `HalfRoundBar.height` (silent when `== width / 2`);
  - **required fill** `(class, field)` along the target MRO: fields the
    3.2.0 XSD requires but xsdata declares optional (`BoundedRefT`
    `contour_bounds`/`offset`/`offset_direction`, `SurfaceT`
    `point_on_surface`/`normal`). Together with fields xsdata marks
    required (`metadata["required"]` or no default), a missing value is
    synthesized recursively (dataclass → its required fields, `bool` →
    `False`, number → `0`, token list → `[0.0, 0.0, 0.0]`, `unit` →
    `"Um"`) and recorded as a `SynthesizedField`.
- A non-empty source field that is neither copied, renamed nor dropped
  raises `ConversionError` — never silent loss. A value equal to the
  source field default whose target lacks the field is skipped silently
  (xsdata cannot distinguish an absent attribute from its default). Every
  drop is logged and recorded as a `DroppedField(path, owner_id,
  owner_is_self, cls, field, value, reason)`; synthesized values as
  `SynthesizedField(path, owner_id, owner_is_self, cls, field)`.
- `element_renames`: `(parent XML name | None, source XML name) → target
  XML name` (from the field renames' metadata), used by the
  order-restoration pass; parent-restricted because `OuterContour` is only
  renamed under `PlateCutBy`.
- Prototype result: with these rules every 3.0.0 and 3.1.0 stub upgrades;
  both TR02 3.1.0 models and the full 3.0.0 model upgrade to schema-valid
  3.2.0; six native 3.2.0 models round-trip XML-equivalent (criterion 4)
  after order restoration.

### Builder legacy fallbacks (`OcxV3Builder`)

Needed so criterion 2 holds for 3.0.x/3.1 sources:
`_build_section` `HalfRoundBar`: `diameter = diameter or width`;
`_parametric_hole` `super_elliptical`: `major = major_diameter or width`,
`minor = minor_diameter or height`, and `width`/`height` are then cleared
(the IR follows the 3.2.0 shape, which has no SuperElliptical Width/Height;
`ocx_geometry.holes` reads only the diameters, so legacy super-elliptical
holes also gain geometry).

### `ocx_model_core/serializers/` — IR → target binding

- `base.py`: `IOcxSerializer` ABC with `target_version()` and
  `serialize(ir, baseline, skeleton) -> OverlayStats`.
- `factory.py`: `get_serializer(version)` and `latest_version()` backed by a
  `_SERIALIZER_REGISTRY`, mirroring `builders/factory.py`.
- `fields.py`: setters (`set_attr`, `set_enum`, `set_qty`, `set_ref`,
  `set_mass`) that build target binding values from IR values.
  **Minimal write against a baseline:** `open_conversion` keeps a deep copy
  of the owned IR collections as built; a mapper writes an owned field only
  when the current IR value differs from the baseline value (for additions
  the baseline is `None`). An unedited IR therefore leaves the skeleton
  exactly as upgraded — comparing against the skeleton instead would write
  pre-upgrade values back (e.g. grade `A36` over the upgraded `AH`).
- `mappers.py`: one mapper per IR type. v1 ownership:
  - plates/brackets: `name`, `guidref`, `function_type` (not when
    `function_type_inherited`), `PlateMaterial` ref + `Thickness`,
    `RenewalThickness`, `VoluntaryThicknessAddition`, `MassProperties`,
    `NetArea` (plates), `Offset`;
  - stiffeners/pillars/edge reinforcements: `name`, `guidref`,
    `function_type` (same rule), `MaterialRef`, `SectionRef` + its four
    renewal/voluntary quantities, `MassProperties`, `orientationRule`
    (stiffeners, edge reinforcements);
  - panels: `name`, `guidref`, `function_type`;
  - materials: `Steel`/`Aluminium` scalars and quantities (create supported);
  - sections: `BarSection` `name`/`guidref`/`catalogueReference` and the bar
    dimension quantities (create supported).
  Geometry, bracket parameters, `LimitedBy`, arrangement, design view and
  metadata are not owned in v1 and stay as in the skeleton.
- `v32_serializer.py`: `OcxV32Serializer` overlay engine (index skeleton by
  collection + id, overlay, delete, add).

### `ocx_model_core/serializers/order.py` — choice-group order restoration

xsdata stores the members of an `xs:choice maxOccurs="unbounded"` group in
one list per element type, so interleaved children (composite-curve
segments, `LimitedBy` refs, …) come back grouped by type. After
serialization an lxml pass:

1. reads the interleavable groups (sets of element names) from the target
   OCX and UnitsML XSDs: every `xs:choice` or `xs:sequence` with
   `maxOccurs="unbounded"` (UnitsML `Dimension` uses the latter), and every
   unbounded reference to an abstract head with several substitution
   members (`MetallicMaterial` → `Steel` | `Aluminium`);
2. keys every element in source and output as
   `(nearest proper ancestor id, element name, own id | localRef | GUIDRef, occurrence)`,
   translating source names through `element_renames`;
3. for each maximal run of output siblings whose names all belong to one
   choice group, stable-sorts the run by the matching source document index
   (unmatched elements — IR additions — keep their relative order at the
   end of the run).

### `ocx_model_core/convert.py` — public API

```python
session = open_conversion(src, target="latest")   # ConversionSession
session.ir                                         # editable IrVessel
result = session.write(dst, validate=True, force=False)

convert(src, dst, target="latest", validate=True, force=False) -> ConversionResult
```

`ConversionSession` holds the source path and XML, the IR, the baseline
snapshot of the owned collections, the skeleton and the drops. Deletions are
`baseline − current` ids, additions `current − baseline` ids, so objects the
builder skipped are never mistaken for deletions. `write` overlays,
serializes, restores order, writes a temp file next to `dst`, validates it,
and moves it into place (valid, `validate=False`, or `force=True`) or
deletes it. `dst` must differ from `src`. `ConversionResult`: source/target
versions, output path (or `None`), `valid`, `error_count`, overlaid /
added / removed counts, `dropped` and `synthesized`.

### CLI — `validator convert`

`validator convert model.3docx [-o out.3docx] [--target 3.2.0] [--no-validate]
[--force]`. Without `-o` the output is a sibling of the source named
`<stem>_v<target digits>.3docx` (e.g. `model_v320.3docx`); an existing file
at that path is overwritten. Exit codes: 0 converted and valid, 1 output
invalid (written only with `--force`), 2 cannot convert (unsupported
version, `ConversionError`), 3 cannot write.

## Overlay rules

- **Matching:** skeleton elements ↔ IR objects by `id` per collection
  (plates, brackets, stiffeners, pillars, edge reinforcements, panels,
  materials, sections). Ids in `IrVessel.duplicate_ids` are not overlaid.
  IR dict keys that differ from the object's `id` (sections indexed by
  GUID) are ignored.
- **Owned fields** are overwritten from the IR (minimal-write); non-owned
  fields stay as in the skeleton.
- **Additions:** materials and sections are created from the IR and
  appended to the class catalogue. Structural parts cannot be created
  (their XSD-required geometry is not owned) → `ConversionError`.
- **Deletions:** skeleton elements of deleted ids are removed from their
  parent list.
- **Quantities** keep their OCX unit id — no SI normalisation.
- **Root:** `schemaVersion` set to the target; the target namespace comes
  from the target binding; header preserved.

## Error handling

- New `ConversionError(ValueError)` in `exeptions.py`: unsupported source
  or target version, unmappable source field, target object that cannot be
  constructed, structural IR-only object.
- Output XSD validation on by default; an invalid output is not kept unless
  `force=True`.
- All logging via `loguru`.

## Testing

- **Upgrader:** per-entity stubs (`tests/data/ocx_*_stubs`) for every rename
  and drop rule; enum value maps; placeholder synthesis; `ConversionError`
  on an unmappable field; every stub of every source version upgrades
  without error.
- **Order pass:** synthetic XML with an interleaved composite curve and a
  renamed element.
- **Setters/mappers:** unchanged IR leaves the skeleton untouched; edits
  write the right field with the original unit; inherited `functionType`
  not emitted.
- **Overlay:** edit, add (section, material), structural add error, delete.
- **Acceptance:** success criteria 1–4 on the fixtures listed under
  Decisions (criterion 4 on the native 3.2.0 ones); the 3.0.0 model runs
  under the `integration` marker; a guard test requires at least one
  fixture per source family (3.0.x, 3.1.0, 3.2.0) to exist.
- **CLI:** exit codes 0 / 1 / 2 and the default output name.

## Known issues (out of scope)

- `OcxV3Builder._build_contour` also groups composite-curve segments by
  type. Fixing it changes IR segment order and integrity hashes; tracked
  separately.

## Out of scope

- 2.8.6 and release-candidate sources; downgrades; a 3.3.0 target.
- Owning geometry, bracket parameters, `LimitedBy`, arrangement, design view
  or metadata in the serializer (the residual covers them losslessly).
- Replacing `writeback.py` (it can migrate to `open_conversion` later).
