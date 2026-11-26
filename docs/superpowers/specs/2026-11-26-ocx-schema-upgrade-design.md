# OCX 3.x → latest schema conversion — design

Date: 2026-11-26
Status: approved (pending spec review)

## Goal

Convert OCX 3.0.0, 3.0.1, 3.1.0 and 3.2.0 models to the latest supported
schema version (today 3.2.0) by mapping IR objects onto the target xsdata
binding classes and serializing the result to XML — **losslessly**.

Success criteria (all must hold for every full-model fixture):

1. The output validates against the bundled target XSD.
2. `build(convert(src)) == build(src)`, modulo the closed list of
   upgrade-normalised fields: `IrVessel.schema_version`, and
   `IrMaterial.material_type` (`None` → `"steel"` for legacy `Material`).
   Any other difference is a failure.
3. `ocx-integrity diff` between manifests of source and output (same key)
   reports no changes (aspect hashes do not include either normalised
   field; differing `source` metadata is ignored).
4. 3.2.0 → IR → 3.2.0 is XML-equivalent after canonicalisation (C14N,
   attribute order, insignificant whitespace and explicit-vs-default values
   normalised).

## Decisions

| Topic | Decision |
|---|---|
| Fidelity | Lossless: everything in the source with a target equivalent survives |
| Sources | 3.0.0, 3.0.1, 3.1.0, 3.2.0 (round-trip / normalise). 2.8.6 and rc versions rejected |
| Target | "latest" = highest registered serializer; designed so a future 3.3 needs only a new serializer + rename table |
| Approach | IR-primary + residual passthrough (B). Rejected: full IR enrichment (A, ~4× IR growth: 534 binding classes / 2,576 fields vs 83 IR classes / 618 fields); direct binding→binding only (C, IR not the source) |
| Placement | `ocx-model-core` (`upgrade/`, `serializers/`, `convert.py`); CLI `validator convert` in `ocx-model-validator` |
| IR edits | Edits, additions and deletions of id-bearing IR objects are serialized |
| Fixtures | User provides small 3.0.x and native 3.2.0 models; trimmed copies committed under `tests/data/convert/` |

## Architecture

```
src.3docx ─OcxParser─► raw 3.x binding ─┬─ OcxV3Builder ─► IrVessel
                                        └─ upgrade ─► raw target binding ("skeleton")
IrVessel + skeleton ─ serializer (overlay) ─► target binding ─ XmlSerializer ─► out.3docx
```

The IR is the source of truth for every field it models ("IR wins"). The
skeleton supplies everything the IR does not model, so the IR stays shallow
and can be enriched incrementally — each IR addition shrinks the residual.

## Components

### `ocx_model_core/upgrade/` — binding → binding up-converter

- `upgrade(raw_root, target_version) -> target_root`: recursively walks the
  source dataclass tree, instantiates the same-named class from the target
  binding module (loaded via `DynamicLoader`) and copies fields by name.
- `renames.py`: declarative per-(source, target) table for the real schema
  differences between 3.0/3.1 and 3.2.0:
  `Material`/`MaterialT` → `Steel` (legacy materials carry steel-type
  fields: grade, yield/ultimate stress);
  `PhysicalProperties`/`PhysicalPropertiesT`/`DryWeight` → `MassProperties`
  (dry weight and CoG mapped to the *moulded* fields, matching the builder);
  `Plane3D.Origin` → `PointOnSurface`; `Occurrence` `str_*Ref` renames;
  `UnboundedGridRef`/`UnboundedSurfaceRef`; `ConnectedBracketRefT` (3.0.x).
  The full list is derived by diffing the bindings during implementation
  (class *and* field level), not just the class names listed here.
- Any non-empty source field without a target mapping raises
  `ConversionError` — never silent loss.
- Same-version input is returned unchanged.

### `ocx_model_core/serializers/` — IR → target binding

- `base.py`: `IOcxSerializer` ABC with `target_version()` and
  `serialize(ir, skeleton) -> target_root`.
- `factory.py`: `get_serializer(version)` and `latest_version()` backed by a
  `_SERIALIZER_REGISTRY`, mirroring `builders/factory.py`.
- `v32_serializer.py`: `OcxV32Serializer`, the overlay engine plus one mapper
  per IR type (`IrPlate → Plate`, `IrStiffener → Stiffener`, `IrPanel →
  Panel`, `IrMaterial → Steel|Aluminium` by `material_type`, `None` → `Steel`, `IrSection → BarSection/...`, …).
  Each mapper declares the binding fields it **owns**; it is the exact
  inverse of the corresponding `OcxV3Builder._build_*` method.

### `ocx_model_core/convert.py` — public API

```python
convert(src: str | Path, dst: str | Path, target: str = "latest",
        validate: bool = True, force: bool = False) -> ConversionResult
```

Parses `src`, builds the IR, upgrades the raw root to the skeleton,
serializes, writes `dst` with xsdata `XmlSerializer`, and (if `validate`)
runs `validation.schema` on the output. `dst` must differ from `src` (same
rule as `writeback.py`). `ConversionResult` reports source/target versions,
counts of overlaid / IR-only / removed objects and the output path. A
lower-level `convert_ir(ir, skeleton, target)` is exposed for callers that
edit the IR before serializing.

### CLI — `validator convert`

`validator convert model.3docx [-o out.3docx] [--target 3.2.0] [--no-validate]
[--force]`. Without `-o` the output is a sibling of the source named
`<stem>_v<target digits>.3docx` (e.g. `model_v320.3docx`); an existing file
at that path is overwritten. Exit codes: 0 converted and valid, 1 output invalid (written only
with `--force`), 2 cannot convert (unsupported version, `ConversionError`),
3 cannot write.

## Overlay rules

- **Matching:** skeleton elements ↔ IR objects by `id`, per IR collection
  (panels, plates, brackets, stiffeners, pillars, edge reinforcements, seams,
  members, materials, sections, compartments, physical spaces, cargoes,
  coordinate systems, reference surfaces, …).
- **Owned fields** are overwritten from the IR; **non-owned** fields are left
  as in the skeleton.
- **Id-less sub-trees** (e.g. a plate's contour or surface) belong to their
  nearest id-bearing ancestor. If that ancestor's mapper owns the sub-tree it
  is rebuilt from the IR; otherwise it is kept from the skeleton.
- **IR-only objects** (id not in skeleton) are emitted from the IR alone and
  appended to the correct parent (`IrPanel`/`ParentRef`). If the XSD requires
  data the IR lacks, `ConversionError`.
- **Deleted objects** (skeleton id not in the IR) are removed from the
  skeleton.
- **Inverse semantics:** flattened IR data is re-nested
  (`IrMassProperties` → `MassProperties`, flattened wrappers such as
  `SplitBy`, `TraceLine`, `XRefPlanes`). Children with
  `function_type_inherited=True` do **not** get a `functionType` written, so
  the value stays inherited from the panel.
- **Quantities** are written with their original OCX unit id — no SI
  normalisation.
- **Root/header:** `schemaVersion` set to the target, target namespace;
  header otherwise preserved.

## Error handling

- New `ConversionError(ValueError)` in `exeptions.py`: unsupported source
  version (2.8.6, rc, unknown), unmappable source field, IR-only object
  missing XSD-required data.
- Output XSD validation on by default; on failure the file is not written
  unless `force=True`.
- All logging via `loguru`.

## Testing

- **Unit (per-entity stubs in `tests/data/ocx_*_stubs`):** up-converter and
  rename table per source version; `ConversionError` on an unmappable field.
- **Unit (mappers):** per IR type — owned fields written, non-owned fields
  untouched, `function_type_inherited` not emitted, units preserved.
- **Unit (overlay):** IR edit, IR-only addition, deletion.
- **Acceptance (full models: the two 3.1.0 TR02 models in
  `tests/data/integrity/` plus user-provided 3.0.x and native 3.2.0 models in
  `tests/data/convert/`):** success criteria 1–4.
- **CLI:** exit codes 0 / 1 / 2.

## Out of scope

- 2.8.6 and release-candidate sources.
- Downgrading to older versions.
- Enriching the IR beyond what the overlay needs (the residual covers it).
- Replacing `writeback.py` (it can migrate to `convert_ir` later).
