# Changelog — ocx-rdf

## 0.1.1 — 2026-12-11

- Requires `ocx-model-core>=0.7.1,<0.10` (metadata only).

## 0.1.0 — 2026-11-28

- Requires `ocx-model-core>=0.7.1,<0.9` (reads `IrVessel.guidref`) and
  `ocx-integrity>=0.3.2,<0.4`; `rdflib>=7.6` (the TriG writer uses
  `TurtleSerializer.get_pname`, new in 7.6.0).
- `convert_vessel`: `IrVessel` → RDF dataset with three named graphs per
  revision: `{revision}/eng` (parts, topology, SI quantities as
  `xsd:decimal` at the `ocx-hash/1` precision, function and tightness
  concepts), `{revision}/integrity` (one `ocxi:PartState` per manifest part
  and the `ocxi:Revision` with the Merkle root) and `{revision}/meta` (PROV
  activity with source file, versions, verification mode and warnings).
- IRI policy: model IRI from the vessel GUID (fallback: vessel XML id, with
  a warning); part IRIs from the integrity part ID (`urn:uuid:{guid}`, else
  `{model}/id/{xml id}`); part-state IRIs from the part hash; revision IRI
  from the Merkle root, or from the file SHA-256 without hashes.
- Declarative `MAPPING` table (tuple of `KindMap`) for panels, plates,
  stiffeners, brackets, pillars, edge reinforcements, seams, compartments,
  physical spaces, materials, sections and reference planes.
- A manifest given without a key is checked against the model: same part
  IDs, same `kind` and `id_source` per part, no shared part hashes.
- `write_dataset`: TriG with exact literal forms, or sorted N-Quads; UTF-8,
  LF line endings, no partial file on failure.
- Ontology files `ocxo.ttl`, `ocxf.ttl` (generated from the OCX 3.2.0 XSD)
  and `ocxi.ttl`.
- `ocx-rdf` CLI: `convert`, `ontology`.
