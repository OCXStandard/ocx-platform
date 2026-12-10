# OCX-REF-001 — All references resolve

| Field | Value |
|---|---|
| Rule ID | OCX-REF-001 |
| Title | All references resolve |
| Category | references |
| Severity | error |
| Rule type | primitive: `ref_resolves` |
| Requires | xml |
| Implementation | `primitives/references.py:ref_resolves` |
| Reviewed | no |

## Description

Every `*Ref` attribute (reference) in an OCX document must resolve to an existing
object in the same document. OCX uses topology — explicit relationships between
schema element instances — to convey design intent such as connectivity and
geometric trimming (e.g. a Panel's `LimitedBy` set referencing other Panels and
reference planes). This only works if every reference actually points to an
element that exists. A reference is any element whose local name ends in `Ref`
(e.g. `PlateRef`, `GridRef`, `HoleRef`) **or** that carries an `ocx:refType` or
`localRef` attribute; targets are identified by a GUID (`ocx:GUIDRef` on an
identity element) or a local `id`. A dangling reference breaks the topology
graph and forces the receiving system to fall back to lossy proximity
inference. This rule checks every indexed reference occurrence against the
document-wide identity index.

## Check logic (pseudo code)

```
# XmlIndex is built once per document (shared by all content rules):
#   scan every element in document order:
#     tag = localname(element)
#     guid = normalize_guid(element.@ocx:GUIDRef)   # strip {braces}/whitespace, lowercase
#     if tag ends with "Ref" OR element has @ocx:refType OR element has @localRef:
#         record RefInfo(tag, local_ref=@localRef, guid, ref_type, sourceline)
#     else:                                          # identity element
#         if element.@id:           by_id[@id] = element       (first wins)
#         if guid:                  by_guid[guid] = element    (first wins)

ref_resolves(context):
    idx = context.xml_index
    findings = []
    for ref in idx.refs:
        if ref.guid is not None:
            # GUID first; fall back to localRef against the id set
            if ref.guid in idx.by_guid or (ref.local_ref and ref.local_ref in idx.by_id):
                continue
            findings += Finding("<{ref.tag}> ... does not resolve: no element with GUIDRef '{ref.guid}'")
        elif ref.local_ref is not None and ref.local_ref not in idx.by_id:
            findings += Finding("<{ref.tag}> ... does not resolve: no element with id '{ref.local_ref}'")
        # refs carrying neither @ocx:GUIDRef nor @localRef are skipped
    return findings
```

## Flow

```mermaid
flowchart TD
    A[Scan document into XmlIndex] --> B[For each indexed reference]
    B --> C{Has GUIDRef?}
    C -->|yes| D{"GUID in by_guid, or localRef in by_id?"}
    D -->|yes| P[PASS - next ref]
    D -->|no| F1["Emit finding: no element with that GUIDRef"]
    C -->|no| E{Has localRef?}
    E -->|no| P
    E -->|yes| G{localRef in by_id?}
    G -->|yes| P
    G -->|no| F2["Emit finding: no element with that id"]
```

```mermaid
graph LR
    PR["PlateRef (localRef=id_19, GUIDRef=030d43b0-...)"] -->|resolves to| PL["Plate (id=id_19, ocx:GUIDRef=030d43b0-...)"]
    MR["MaterialRef (localRef=nplcid39, GUIDRef=ca4d7625-...)"] -->|resolves to| MA["Material (id=nplcid39, ocx:GUIDRef=ca4d7625-...)"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/plateref.3docx and materialref.3docx (trimmed) -->
<!-- Reference elements: localname ends in 'Ref', carries localRef + ocx:GUIDRef -->
<ocx:PlateRef localRef="id_19"
              ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049"
              ocx:refType="ocx:Plate"/>
<ocx:MaterialRef localRef="nplcid39"
                 ocx:GUIDRef="ca4d7625-1deb-4b34-b572-0a1c2b40ec09"
                 ocx:refType="ocx:Material"/>
<!-- ...elsewhere in the same document, the identity targets exist: -->
<ocx:Plate id="id_19" ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049">...</ocx:Plate>
<ocx:Material id="nplcid39" ocx:GUIDRef="ca4d7625-1deb-4b34-b572-0a1c2b40ec09">...</ocx:Material>
```

### Violating

```xml
<ocx:PlateRef localRef="id_19"
              ocx:GUIDRef="ffffffff-0000-0000-0000-000000000000"
              ocx:refType="ocx:Plate"/>
<!-- VIOLATION: no element in the document carries GUIDRef
     ffffffff-0000-0000-0000-000000000000 and localRef id_19 does not exist
     either — the reference does not resolve -->
```
