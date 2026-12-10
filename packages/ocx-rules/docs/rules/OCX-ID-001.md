# OCX-ID-001 — Structural objects carry GUIDRef and id

| Field | Value |
|---|---|
| Rule ID | OCX-ID-001 |
| Title | Structural objects carry GUIDRef and id |
| Category | identity |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `packs/best_practice/checks/identity.py:entitybase_has_guid_and_id` |
| Reviewed | no |

## Description

Within the OCX schema, elements representing "structural" objects are derived
from the abstract `EntityBase` element and are required to carry both a
globally unique identifier (`ocx:GUIDRef`) and a local identifier (`id`). The
GUID guarantees that two objects with the same value can safely be assumed to
be the same object across OCX data exchanges — this is also the foundation of
the version-management workflow (detecting added/modified/deleted objects by
GUID comparison). The local `id` uniquely identifies the object within the
scope of the one exchange document and is the target of `localRef` references.
This rule scans every element in the document whose local name is on a fixed
list of EntityBase-derived structural tags (Vessel, Panel, Plate, Bracket,
Stiffener, Pillar, Seam, Member, EdgeReinforcement, Compartment,
PhysicalSpace, Material, Steel, Aluminium, Hole2D) and reports an error
finding for each one that is missing its `id`, its `ocx:GUIDRef`, or both.

## Check logic (pseudo code)

```
ENTITY_TAGS = { "Vessel", "Panel", "Plate", "Bracket", "Stiffener", "Pillar",
                "Seam", "Member", "EdgeReinforcement", "Compartment",
                "PhysicalSpace", "Material", "Steel", "Aluminium", "Hole2D" }

guid_attr = "{<ocx namespace detected from document root>}GUIDRef"
findings  = []

# helper _tagged_elements(context):
#   iterate every element under xml_index.root (document order);
#   yield (localname(el.tag), el), skipping comments/PIs (localname == "")
for (tag, el) in _tagged_elements(context):
    if tag not in ENTITY_TAGS:
        continue                                   # non-structural element — skip
    missing = []
    if not el.get("id"):                           # absent OR empty string
        missing.append("id")
    if not el.get(guid_attr):                      # absent OR empty ocx:GUIDRef
        missing.append("GUIDRef")
    if missing:
        findings.append(Finding(
            message    = "<{tag}> at line {el.sourceline} is missing {' and '.join(missing)}",
            element_id = el.get("id"),
            location   = el.sourceline))

return findings        # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A[Iterate all elements in document] --> B{localname in ENTITY_TAGS?}
    B -->|no| A
    B -->|yes| C{id attribute present and non-empty?}
    C -->|no| E[add 'id' to missing list]
    C -->|yes| D{"ocx:GUIDRef present and non-empty?"}
    E --> D
    D -->|no| F[add 'GUIDRef' to missing list]
    D -->|yes| G{missing list empty?}
    F --> G
    G -->|no| H["emit error finding (tag, line, missing attrs)"]
    G -->|yes| A
    H --> A
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7"
           name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <!-- ^ Panel is EntityBase-derived: both id and ocx:GUIDRef are present -->
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <!-- ^ Plate also carries both id and ocx:GUIDRef -->
            <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7"
           name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <ocx:ComposedOf>
        <ocx:Plate name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <!-- VIOLATION: <Plate> is an EntityBase-derived structural object but has no id attribute -->
            <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```
