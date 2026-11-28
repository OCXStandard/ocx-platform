# OCX → RDF engineering graph with integrity anchoring — design

**Date:** 2026-11-28
**Status:** implemented

## Goal

Implement the first slice of
`docs/OCX Semantic Bridge Ontology, Mapping, Reference Implementation and Plan.md`
(the *proposal*): turn an OCX model into an RDF **engineering graph**, and
align it with `ocx-integrity` so that every part in the graph is anchored to
its salted **part hash** and the revision to the manifest **Merkle root**.

In scope:

- **A. Engineering graph** — ocxo classes, topology, SI quantities, function
  and tightness concepts, written as TriG or N-Quads.
- **B. Integrity alignment** — stable part IRIs derived from the integrity
  part ID, per-revision *part state* nodes whose IRI is the part hash, and
  the Merkle root on the revision.
- **C. Ontology artefacts** — `ocxo`, `ocxf` and `ocxi` Turtle files.

Out of scope (each a later spec): the lossless mirror layer and
`ocxo:sourceElement`, derived quantities (span, spacing, orientation, zone),
SHACL graph QA, an RDF-level diff, the conformance suite, the HTTP service,
QUDT/PROV/LIS-14 alignment files beyond the terms used here.

## Alignment with the proposal

The proposal is followed except where it conflicts with `ocx-integrity` or
with how this repository already works.

| Proposal | This design | Why |
|---|---|---|
| Object IRI only; revision = file SHA-256 | Stable part IRI **plus** a part-state node `…/state/sha256/{part_hash}`; revision = Merkle root | The part hash is the canonical, provable reference to one exact part content; the stable IRI keeps identity across revisions |
| IRI from `GUIDRef`, else `id` | Same rule, taken from `ocx_integrity` `part_id()`; the model IRI from the Vessel `GUIDRef`, else its `id` | Graph IRIs and manifest keys can never drift apart |
| RML over XPath, one mapping per schema version | Declarative mapping **table** over the IR | The IR is already schema-neutral (2.8.6–3.2.0), and it is what the hashes are computed from. RML can be published later and tested against this implementation |
| `xsd:double` SI values | `xsd:decimal` at the `ocx-hash/1` precision | Each literal equals the value in the hashed canonical record, so a disclosure bundle compares to the graph digit for digit |
| Builds on `ocx-reader`, `ocx-unitsml` | Builds on `ocx-model-core` | Parser, builders and unit registry already exist here |
| OCX 3.1.0 and 3.2.0 | Every version the builders support | Free with the IR |
| `ocx2rdf diff` over IRIs and triples | Not built; `ocx-integrity diff` gives the changed-part list per aspect | Already implemented and independent of serialization |
| Package `ocx2rdf` | Workspace member `ocx-rdf` | Repository naming convention |

The proposal document itself is not edited.

## Decisions

| Topic | Decision |
|---|---|
| Packaging | New workspace member `ocx-rdf` → `ocx-integrity` → `ocx-model-core` |
| RDF library | `rdflib` (Dataset with named graphs) |
| Mapper | Generic engine driven by a data table; per-kind code only for the vessel node and ref-plane axis |
| Hash source | `--manifest FILE` or `--key FILE`; neither → no state nodes |
| Facts | On the stable part IRI, inside a per-revision named graph |
| Blank nodes | None anywhere in the output |
| Geometry | By reference only; nothing geometric is mapped |

## Package layout

```
packages/ocx-rdf/
  pyproject.toml           ← deps: ocx-model-core, ocx-integrity, rdflib, typer, loguru
  README.md
  src/ocx_rdf/
    __init__.py            ← public API: convert_vessel, ConversionResult, write_dataset
    namespaces.py          ← OCXO, OCXF, OCXI, MODEL_BASE, STATE_BASE
    iris.py                ← IriPolicy: model, part, state, revision, graph IRIs
    mapping.py             ← MAPPING table (data only)
    engine.py              ← walks MAPPING over an IrVessel → engineering graph
    concepts.py            ← functionType / tightness value → concept IRI
    integrity.py           ← state nodes + revision from a Manifest
    meta.py                ← PROV activity for the conversion
    convert.py             ← convert_vessel(): orchestrates the passes
    writer.py              ← TriG / N-Quads serialization
    errors.py              ← RdfError, ManifestMismatchError
    cli.py                 ← `ocx-rdf` entrypoint
    ontology/
      ocxo.ttl  ocxf.ttl  ocxi.ttl     ← package data
      generate_ocxf.py     ← repo-internal: regenerates ocxf.ttl from the 3.2.0 XSD
```

`ocx-rdf` never imports `ocx_geometry` or `ocx_model_validator`.

## Namespaces and IRI policy

```
ocxo:  https://w3id.org/ocx/onto#           engineering ontology
ocxf:  https://w3id.org/ocx/function#       function vocabulary
ocxi:  https://w3id.org/ocx/integrity#      integrity terms
```

| Thing | IRI |
|---|---|
| Model | `https://w3id.org/ocx/model/{vessel GUID}` (canonical lowercase), from `IrVessel.guidref` |
| Model, vessel without a usable GUID | `https://w3id.org/ocx/model/{percent-encoded IrVessel.id}`; one warning |
| Part with GUID | `urn:uuid:{guid}` (canonical lowercase) |
| Part without GUID | `{model}/id/{xml id}`; one summary warning with the count: `N object(s) have no GUID; their IRIs are not stable across exports` (objects include ref planes, materials and sections) |
| Part state | `https://w3id.org/ocx/state/sha256/{part_hash hex}` |
| Revision, hashes available | `{model}/rev/{merkle root hex}` |
| Revision, no hashes | `{model}/rev/file-{sha256 of the .3docx}` |
| Named graphs | `{revision}/eng`, `{revision}/integrity`, `{revision}/meta` |

Rules:

- The part IRI is computed from `ocx_integrity.records.common.part_id(obj)`.
  For every part kind in the manifest, the string that keys the manifest
  entry is the same string the IRI is built from.
- The vessel part is the model IRI. Its manifest key is `vessel:{id}`.
- Materials, sections, ref planes and physical spaces use the same
  GUID-else-id rule. They are not manifest parts (materials and sections are
  inlined into the records of the parts that use them), so they have no
  state node.
- A GUID that is not a syntactically valid UUID falls back to
  `{model}/id/{percent-encoded value}`, also reported as one summary warning.
- IRI path segments are percent-encoded.
- The model IRI is built from the Vessel `GUIDRef` (`IrVessel.guidref`). If
  it is missing, not a valid UUID or the nil UUID, the model IRI falls back
  to the vessel XML `id`, with the warning `the vessel has no GUID; the model
  IRI is built from its document-local id and may collide with other models`.
- Two exports that share a vessel GUID share the model IRI and therefore the
  `{model}/id/…` namespace of their GUID-less objects. This is by design.

## Mapping table

`MAPPING` is a tuple with one entry per kind. Each entry names the `IrVessel`
collection, the ocxo class (or a class chosen from a field), and a list of
field mappings. Two things are not table-driven and are written by the
engine directly: the vessel node (class and label), and the ref-plane
`axis`, which comes from the coordinate system rather than from a field of
the ref plane.

```python
FieldMap("thickness", OCXO.thickness, V.QUANTITY)
FieldMap("material_ref", OCXO.hasMaterial, V.REF)
FieldMap("function_type", OCXO.functionType, V.CONCEPT, scheme="function")
FieldMap("name", RDFS.label, V.LITERAL)
```

Value kinds:

| Kind | IR value | Triple object |
|---|---|---|
| `LITERAL` | str / bool / int / float | plain or typed literal |
| `QUANTITY` | `Quantity` | `xsd:decimal`, SI, via `ocx_integrity.quantize.Quantizer` |
| `REF` | `Ref`, id, or list of either | IRI of the resolved target |
| `CONCEPT` | enumeration string | concept IRI |

Field names in the table are the exact IR attribute names; the
implementation plan fixes them by reading the IR dataclasses. `None`, empty
strings and empty lists produce no triple.

Coverage:

| Kind | Class | Properties |
|---|---|---|
| vessel | `ocxo:Vessel` | label |
| panel | `ocxo:Panel` | label, functionType, tightness, composedOf (plates, brackets, pillars, edge reinforcements, seams), stiffenedBy, limitedBy |
| plate | `ocxo:Plate` | label, functionType, hasMaterial, thickness |
| stiffener | `ocxo:Stiffener` | label, functionType, hasMaterial, hasSection |
| bracket | `ocxo:Bracket` | label, functionType, hasMaterial, thickness |
| pillar | `ocxo:Pillar` | label, functionType, hasMaterial, hasSection |
| edge_reinforcement | `ocxo:EdgeReinforcement` | label, functionType, hasMaterial, hasSection |
| seam | `ocxo:Seam` | label |
| compartment | `ocxo:Compartment` | label, compartmentPurpose. Boundaries are not mapped: the IR's face references identify the face itself, not a bounding panel |
| physical_space | `ocxo:PhysicalSpace` | label |
| material | `ocxo:Steel` / `ocxo:Aluminium` / `ocxo:Material` by `material_type` | label, grade, density, yieldStress, ultimateStress, youngsModulus, poissonRatio |
| section | `ocxo:CrossSection` subtype by section type, else `ocxo:CrossSection` | label, main dimensions (height, width, wall/web/flange thickness, flange width, diameter, overshoot, leg length/thickness); bulb radii and angle are not mapped |
| ref_plane | `ocxo:RefPlane` | label, axis, referenceLocation |

Additional rules:

- Every part also gets `ocxo:partOfModel <model>`.
- `ocxo:hasPart` is declared as the super-property of `composedOf` and
  `stiffenedBy`; the mapper does not materialise it.
- Every panel gets `<model> ocxo:hasPart <panel>`: `IrPanel` has no
  `ParentRef` because a panel is always a direct child of the vessel (the
  panel `KindMap` sets `vessel_child`). Other children whose `ParentRef` is
  the vessel get `<model> ocxo:hasPart <part>` as well. Parts owned by a
  panel are reached through `composedOf` / `stiffenedBy`.
- The exporter-declared **moulded** dry weight maps to `ocxo:dryWeight` on
  panels and parts that carry it (for 3.0/3.1 models the builder puts the
  legacy dry weight there). The 3.2.0 physical dry weight and the centre of
  gravity are not mapped.
- `function_type_inherited` true → the `functionType` triple is still
  written (the IR holds the effective value) and `ocxo:functionTypeInherited
  true` is added.
- `limitedBy` is written as unordered triples; the order is not preserved in
  this slice. Only limits that point at mapped objects (panel, stiffener,
  seam, edge reinforcement, grid/ref plane) are written; surface, edge-curve
  and free-curve limits are geometry and are skipped without a warning.
- **Unresolved reference** → warning, no triple, no node.
- **Unknown unit** → warning, that triple skipped.
- A mapping warning ends with `on {kind} {part ID}`, the integrity part ID
  (GUID as stored, else XML id), so it can be joined to the node and to
  `ocx-integrity` warnings.
- **Concept values**: `ocxf:` local name is the enumeration value with every
  run of non-alphanumeric characters replaced by `_`
  (`"BRACKET: End bracket"` → `ocxf:BRACKET_End_bracket`). A value missing
  from `ocxf.ttl` still maps by the same rule, with a warning. Tightness
  maps to `ocxo:WaterTight`, `ocxo:GasTight`, `ocxo:NonTight`,
  `ocxo:Undefined`.

## Integrity graph

Written to `{revision}/integrity` when a manifest is available.

```turtle
<https://w3id.org/ocx/state/sha256/ab12…>
    a ocxi:PartState ;
    ocxi:stateOf       <urn:uuid:…> ;
    prov:specializationOf <urn:uuid:…> ;
    ocxi:inRevision    <…/rev/{root}> ;
    ocxi:partHash      "ab12…" ;
    ocxi:kind          "plate" ;
    ocxi:idSource      "guid" ;
    ocxi:identityHash  "…" ; ocxi:materialHash "…" ; ocxi:scantlingsHash "…" ;
    ocxi:geometryHash  "…" ; ocxi:physicalHash "…" .

<…/rev/{root}>
    a ocxi:Revision ;
    ocxi:revisionOf  <model> ;
    ocxi:merkleRoot  "…" ;
    ocxi:profile     "ocx-hash/1" ;
    ocxi:partCount   1234 .
```

- One state node per manifest part, including the vessel part.
- Only the aspect hashes present in the manifest entry are written.
- A state is cited by findings and approvals; it identifies one exact
  content and can be proven against the root with an `ocx-integrity`
  disclosure bundle.
- Two parts with identical content have different part hashes, because
  salts are derived per part ID; state IRIs are therefore unique per part.

## Meta graph

`{revision}/meta`, always written:

```turtle
<{revision}/conversion> a prov:Activity ;
    prov:used            <{revision}/source> ;
    prov:generated       <{revision}/eng> , <{revision}/integrity> ;
    prov:endedAtTime     "…"^^xsd:dateTime ;
    ocxo:mapperVersion   "0.1.0" ;
    ocxo:ontologyVersion "0.1.0" ;
    ocxi:verification    "key" .      # "key" | "unverified" | "none"

<{revision}/source> a prov:Entity ;
    ocxo:fileName "model.3docx" ; ocxo:fileSha256 "…" ; ocxo:schemaVersion "3.1.0" .
```

Each conversion warning is an `ocxo:warning` string literal on the activity.

## Data flow

```
.3docx ─ OcxParser + get_builder ─► IrVessel
                                      │
        --key K      ─ build_manifest ┤
        --manifest F ─ load_manifest  ┤─► Manifest | None
                                      ▼
   IriPolicy ─► engine (MAPPING) ─► {rev}/eng
             ─► integrity         ─► {rev}/integrity     (if Manifest)
             ─► meta              ─► {rev}/meta
                                      ▼
                              writer ─► .trig / .nq
```

`convert_vessel(vessel, *, source, manifest=None, verified=False)` returns a
`ConversionResult(dataset, revision_iri, warnings)`. `verified` is true only
when the manifest was built from the key in this run; with `manifest=None`
it is ignored and the verification value is `"none"`. The CLI is a thin
wrapper over it.

### Manifest checks

- `--key`: the manifest is rebuilt from the model, so every state is
  verified. `ocxi:verification "key"`.
- `--manifest`: hashes cannot be recomputed without the key. The set of part
  IDs in the model must equal the set in the manifest, and each entry's
  `kind` and `id_source` must equal the model's (these fields are not
  verifiable from the file alone, so IRIs are always derived from the
  model); otherwise `ManifestMismatchError`, nothing written. A manifest in
  which two parts share a part hash is rejected as invalid.
  `ocxi:verification "unverified"`.
  A different source file SHA-256 is a warning only, because re-serialization
  does not change the hashes.
- Neither: `ocxi:verification "none"`, no integrity graph.

## CLI

```
ocx-rdf convert model.3docx -o model.trig [--manifest FILE | --key FILE] [--format trig|nquads]
ocx-rdf ontology -o DIR
```

- `--format` defaults from the output suffix (`.trig`, `.nq`), else TriG.
- The key may also come from `OCX_INTEGRITY_KEY`, as in `ocx-integrity`.
  `--manifest` wins over the environment key.
- TriG is written with every typed literal in the quoted
  `"lexical"^^datatype` form, so exact lexical forms survive (rdflib's
  shorthand would rewrite `"355000000"^^xsd:decimal` as `355000000.0`). The
  order of graphs and subjects in TriG is not byte-deterministic.
- N-Quads lines are sorted: the same input gives the same bytes, apart from
  the `prov:endedAtTime` timestamp in the meta graph.
- Files are UTF-8 with LF line endings.
- `ontology` copies the three Turtle files into `DIR`.

Exit codes: `0` ok · `1` model does not match the manifest · `2` cannot run
(parse/build failure, bad key, unsupported manifest profile, duplicate part
IDs, both `--manifest` and `--key`, any unexpected internal error) · `3`
cannot write output. Unexpected errors are logged with a traceback that never
prints local values, so key material cannot leak.

## Ontology artefacts

- **`ocxo.ttl`** — the classes and properties in the coverage table, the
  tightness individuals, `ocxo:WatertightPanel` as in the proposal. OWL 2 RL
  only. Each quantity property carries `qudt:hasUnit` (m, Pa, kg, kg/m³,
  unitless for `ocxo:poissonRatio`).
  `owl:versionInfo` matches `ocxo:ontologyVersion`.
- **`ocxf.ttl`** — one `skos:Concept` per `functionType` enumeration value in
  the vendored OCX 3.2.0 XSD, `skos:prefLabel` = the original value,
  `skos:definition` = the XSD documentation, `skos:broader` to the family
  concept for two-level values, all in `ocxf:FunctionTypes`. Generated by
  `generate_ocxf.py` and committed.
- **`ocxi.ttl`** — `PartState`, `Revision` and the properties used in the
  integrity and meta graphs.

The mapper takes its term IRIs from `namespaces.py`; a test guarantees every
term used by `MAPPING`, `integrity.py` and `meta.py` is declared in the
Turtle files.

## Error handling

- Parse and build failures surface as core exceptions → exit 2.
- Key and manifest errors surface as `ocx_integrity` exceptions → exit 2.
- `ManifestMismatchError` lists up to 20 missing, 20 extra and 20 altered part IDs → exit 1.
- Output write failure → exit 3; no partial file is left behind.
- Warnings never fail the conversion; they are logged with `loguru` and
  written to the meta graph.

## Testing (shared `tests/`)

- `test_rdf_iris.py` — GUID → `urn:uuid`, missing GUID → `{model}/id/…` with
  warning, invalid GUID fallback, percent-encoding, revision IRI with and
  without a manifest.
- `test_rdf_mapping.py` — synthetic `IrVessel` (panel, plate, stiffener,
  material, section): expected triple set in `eng`; thickness in mm and in m
  gives the identical literal; unresolved reference and unknown unit give a
  warning and no triple; inherited function type flag.
- `test_rdf_concepts.py` — every enumeration value in the 3.2.0 XSD maps to
  a concept declared in `ocxf.ttl`; unknown value warns.
- `test_rdf_integrity.py` — one state node per manifest part; hashes and
  root equal the manifest; `--key` and `--manifest` paths give the same
  `eng` and `integrity` graphs; part-ID mismatch raises; no manifest → no
  integrity graph.
- `test_rdf_ontology.py` — the three Turtle files parse; every mapped term is
  declared; `generate_ocxf` output equals the committed `ocxf.ttl`.
- `test_rdf_cli.py` — exit codes 0, 1, 2 and 3 on a synthetic vessel.
- `test_rdf_model.py` — `tests/data/integrity/TR02_TC01_ai3dx.3docx`: convert with a
  key, parse the TriG back, node counts per class equal the IR counts, no
  blank nodes.

Graphs contain no blank nodes, so expected and actual graphs are compared as
plain triple sets.

## Documentation

- `packages/ocx-rdf/README.md` — usage, IRI policy, deviations from the
  proposal, known limitations.
- `.github/copilot-instructions.md` — layout, dependency direction, import
  rule and CLI section.
- Root `pyproject.toml` / `uv.lock` — new workspace member.
