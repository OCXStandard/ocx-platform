# ocx-rdf

Converts an OCX model to an RDF **engineering graph** and anchors every part
to its [`ocx-integrity`](../ocx-integrity) part hash. The design is
`docs/superpowers/specs/2026-11-28-ocx-rdf-engineering-graph-design.md`.

Part of the ocx-platform workspace. See the repository root README.

## CLI

```bash
ocx-rdf convert model.3docx -o model.trig [--manifest FILE | --key FILE] [--format trig|nquads]
ocx-rdf ontology -o DIR      # writes ocxo.ttl, ocxf.ttl, ocxi.ttl
```

`--format` defaults from the output suffix (`.trig`, `.nq`), else TriG.

Exit codes:
- `0`: ok.
- `1`: the model does not match the manifest.
- `2`: cannot run (parse/build failure, bad key, unreadable or invalid
  manifest, duplicate part IDs, both `--manifest` and `--key`, or any
  unexpected internal error). Unexpected errors are logged with a traceback
  that never prints local values, so key material cannot leak.
- `3`: cannot write output. No partial file is left behind.

Warnings never fail a conversion. They are logged and written to the meta
graph.

## What is written

Three named graphs per revision:

| Graph | Content |
|---|---|
| `{revision}/eng` | Parts, topology, SI quantities, function and tightness concepts |
| `{revision}/integrity` | One `ocxi:PartState` per manifest part, and the `ocxi:Revision` with the Merkle root. Only written when hashes are available |
| `{revision}/meta` | PROV activity: source file, versions, verification mode, warnings |

Excerpt of `ocx-rdf convert tests/data/integrity/TR02_TC01_ai3dx.3docx -o
model.trig --key yard.key` (triples omitted, hashes shortened with `…`):

```turtle
<https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/rev/abc6cbe5…/eng> {
    <urn:uuid:d52a35be-6e85-437c-b6f6-0a85bd6448d7> a ocxo:Panel ;
        rdfs:label "Dk-BasePlane" ;
        ocxo:composedOf <urn:uuid:e442e27e-d804-4dc1-b18e-8624addc0005> ;
        ocxo:dryWeight "7850.000"^^xsd:decimal ;
        ocxo:functionType ocxf:DECK ;
        ocxo:limitedBy <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/id/F.0>,
            <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/id/L.0>,
            <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/id/X.10000mm>,
            <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/id/Y.10000mm> ;
        ocxo:partOfModel <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b> ;
        ocxo:tightness ocxo:Undefined .

    <urn:uuid:e442e27e-d804-4dc1-b18e-8624addc0005> a ocxo:Plate ;
        rdfs:label "-10mm" ;
        ocxo:dryWeight "7850.000"^^xsd:decimal ;
        ocxo:functionType ocxf:DECK ;
        ocxo:functionTypeInherited "true"^^xsd:boolean ;
        ocxo:hasMaterial <urn:uuid:e9c81222-18a8-4b33-a491-e6578cbe6715> ;
        ocxo:partOfModel <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b> ;
        ocxo:thickness "0.010000"^^xsd:decimal .
}

<https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/rev/abc6cbe5…/integrity> {
    <https://w3id.org/ocx/state/sha256/a0321365…> a ocxi:PartState ;
        prov:specializationOf <urn:uuid:e442e27e-d804-4dc1-b18e-8624addc0005> ;
        ocxi:geometryHash "552255e8…" ;
        ocxi:idSource "guid" ;
        ocxi:identityHash "76537c02…" ;
        ocxi:inRevision <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/rev/abc6cbe5…> ;
        ocxi:kind "plate" ;
        ocxi:materialHash "846b5c93…" ;
        ocxi:partHash "a0321365…" ;
        ocxi:physicalHash "eda28ddc…" ;
        ocxi:scantlingsHash "e38efdcd…" ;
        ocxi:stateOf <urn:uuid:e442e27e-d804-4dc1-b18e-8624addc0005> .

    <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b/rev/abc6cbe5…> a ocxi:Revision ;
        ocxi:merkleRoot "abc6cbe5…" ;
        ocxi:partCount "3"^^xsd:integer ;
        ocxi:profile "ocx-hash/1" ;
        ocxi:revisionOf <https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b> .
}
```

The part hashes depend on the key, so another key gives other state IRIs and
another revision IRI for the same model.

## Identity

| Thing | IRI |
|---|---|
| Model | `https://w3id.org/ocx/model/{vessel GUID}` (canonical lowercase) |
| Model, vessel without a usable GUID | `https://w3id.org/ocx/model/{percent-encoded vessel XML id}` |
| Object with GUID | `urn:uuid:{guid}` (canonical lowercase) |
| Object without GUID | `{model}/id/{percent-encoded XML id}` |
| Part state | `https://w3id.org/ocx/state/sha256/{part_hash}` |
| Revision | `{model}/rev/{merkle root}`, or `{model}/rev/file-{file sha256}` without hashes |

- The model IRI comes from the Vessel `GUIDRef` (`IrVessel.guidref`). If it
  is missing, not a valid UUID or the nil UUID, the vessel XML `id` is used
  instead, with the warning `the vessel has no GUID; the model IRI is built
  from its document-local id and may collide with other models`.
- Part IRIs use the same GUID-else-XML-id rule as the integrity manifest
  (`ocx_integrity.records.common.part_id`), so a part's IRI and its manifest
  key always agree. Materials, sections, reference planes and physical
  spaces follow the same rule. The vessel part is the model IRI.
- A GUID that is not a valid UUID gives a `{model}/id/…` IRI and the warning
  `N GUID(s) are not valid UUIDs; model-local IRIs were used`.
- Objects without a GUID are counted in one warning: `N object(s) have no
  GUID; their IRIs are not stable across exports`.
- Facts hang on the stable part IRI inside a per-revision graph. A **part
  state** identifies one exact content of a part. Cite it from findings and
  approvals, and prove it against the root with `ocx-integrity prove` /
  `check`.
- The output contains no blank nodes.

## Where the hashes come from

- `--key FILE` (or `$OCX_INTEGRITY_KEY`): hashes are recomputed from the
  model. `ocxi:verification "key"`.
- `--manifest FILE`: hashes are taken from the manifest; no key is needed,
  and `--manifest` wins over `$OCX_INTEGRITY_KEY`. The hashes cannot be
  re-verified without the key, so the manifest is checked against the model:
  the part IDs must be the same set, and each entry's `kind` and `id_source`
  must equal the model's (IRIs are always derived from the model). Otherwise
  the conversion stops with exit `1`. A manifest in which two parts share a
  part hash is rejected (exit `2`). A different source-file SHA-256 is only
  a warning. `ocxi:verification "unverified"`.
- Neither: no integrity graph, and the revision IRI is built from the file
  SHA-256. `ocxi:verification "none"`.

## Quantities

SI values are `xsd:decimal` at the `ocx-hash/1` precision, produced by the
same quantizer as the hashed canonical records. A literal in the graph equals
the value in a disclosure bundle digit for digit. The quantity properties in
`ocxo.ttl` name their unit with `qudt:hasUnit`. A value with an unknown unit
is skipped with a warning.

## Output formats and determinism

Files are UTF-8 with LF line endings.

- **N-Quads** (`.nq`): lines are sorted. The same input gives the same bytes,
  apart from the `prov:endedAtTime` timestamp in the meta graph. Use N-Quads
  for diffing and canonical comparison.
- **TriG** (`.trig`): every typed literal is written in the quoted
  `"lexical"^^datatype` form, so exact lexical forms survive (rdflib's
  shorthand would rewrite `"355000000"^^xsd:decimal` as `355000000.0`). The
  order of graphs and subjects is not byte-deterministic between runs.

The exact-literal guarantee holds for files written by `write_dataset` or
the CLI. `dataset.serialize(format="trig")` uses rdflib's shorthand.

## Python API

```python
from pathlib import Path

from ocx_integrity import build_manifest, load_key
from ocx_integrity.manifest import source_info
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.parsers.parser import OcxParser
from ocx_rdf import convert_vessel, write_dataset

path = Path("model.3docx")
root = OcxParser().parse(str(path))
vessel = get_builder(root.schema_version).build(root)

source = source_info(path, vessel.schema_version)
manifest = build_manifest(vessel, load_key(Path("yard.key")), source=source)
result = convert_vessel(vessel, source=source, manifest=manifest, verified=True)

print(result.revision)
for warning in result.warnings:
    print("warning:", warning)
write_dataset(result.dataset, "model.nq", "nquads")
```

Pass `verified=True` only when the manifest was built from the key for this
very vessel. For a manifest loaded from a file, leave it `False`. Without
`manifest`, no integrity graph is written.

`convert_vessel` raises:

- `ocx_integrity.DuplicatePartIdError` when two objects of the model share
  an integrity part ID, with or without a manifest.
- `ocx_integrity.IntegrityError` when two parts of the given manifest share
  a part hash.
- `ocx_rdf.ManifestMismatchError` when the given manifest and the model
  differ in their part IDs, or in a part's `kind` or `id_source`.

A given manifest is checked whether or not `verified` is set. Only
`ManifestMismatchError` is an `ocx_rdf.RdfError`. `DuplicatePartIdError` is
a subclass of `ocx_integrity.IntegrityError`, so
`except (RdfError, IntegrityError)` catches all three.

## Mapping

`ocx_rdf.mapping.MAPPING` is a tuple of `KindMap` entries (data only), one
per kind: panel, plate, stiffener, bracket, pillar, edge reinforcement, seam,
compartment, physical space, material, section and reference plane. The
engine (`ocx_rdf.engine`) walks it. Two things are written by engine code
instead: the vessel node and the reference-plane `ocxo:axis`. Every panel
is linked from the vessel with `<model> ocxo:hasPart <panel>` (the panel
entry sets `vessel_child`), and so is any other part whose parent is the
vessel. Parts owned by a panel are linked from the panel with
`ocxo:composedOf` or `ocxo:stiffenedBy`, not from the vessel. Catalogue
entries that the builder registers under both id and GUID are visited once
(`ocx_rdf.engine.iter_objects`).

A function-type value that is not in the `ocxf` vocabulary still maps by the
naming rule (runs of non-alphanumeric characters become `_`), with a
warning. An unresolved reference gives a warning and no triple.

A mapping warning ends with the kind and the integrity part ID of the
object it concerns (`… on plate e442e27e-d804-4dc1-b18e-8624addc0005`): the
GUID as written in the model, else the XML id. This is the ID that
`ocx-integrity` warnings and the manifest use, and the one the object's IRI
is built from.

The mapper has been exercised on real models of OCX 2.8.6, 3.0.0, 3.1.0 and
3.2.0.

## Relation to the Semantic Bridge proposal

This package implements the engineering layer of the proposal
`docs/OCX Semantic Bridge Ontology, Mapping, Reference Implementation and Plan.md`,
with these deviations: a table-driven mapper over the IR instead of RML over
XPath; `xsd:decimal` instead of `xsd:double`; part-state nodes and
Merkle-root revisions; all schema versions the builders support. The mirror
layer, derived quantities, SHACL QA and the conformance suite are not
implemented. For a changed-part list between revisions use
`ocx-integrity diff`.

## Known limitations

- Two exports that share a vessel GUID share the model IRI, and therefore
  the `{model}/id/…` namespace of their GUID-less objects. This is by
  design. A vessel without a usable GUID falls back to its XML `id`, which
  other models may share.
- `ocxo:limitedBy` is unordered. Only limits that point at mapped objects
  (panel, stiffener, seam, edge reinforcement, grid/reference plane) are
  written; surface, edge-curve and free-curve limits are skipped silently.
- Geometry is not mapped; it stays in the OCX file.
- Compartment boundaries are not mapped (there is no `ocxo:boundedBy`): the
  IR's face references identify the face itself, not a bounding panel.
- `ocxo:dryWeight` is the exporter-declared moulded dry weight. The centre
  of gravity and the 3.2.0 physical dry weight are not mapped.
- Sections carry their main dimensions only.
- Materials, sections, reference planes and physical spaces have no part
  state.

## Regenerating the function vocabulary

`ocxf.ttl` is generated from the `functionType` enumeration in the vendored
OCX 3.2.0 XSD (repo-internal script):

```bash
uv run python -m ocx_rdf.ontology.generate_ocxf
```
