# OCX-REF-007 — Panel represented as OccurrenceGroup

| Field | Value |
|---|---|
| Rule ID | OCX-REF-007 |
| Title | Panel represented as OccurrenceGroup |
| Category | references |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/references.py:panel_as_occurrence_group` |
| Reviewed | no |

## Description

The `DesignView` carries a hierarchical (parent–child) organisation of the 3D
model as nested `OccurrenceGroup` and `Occurrence` elements. A Panel is itself a
container of structure (plates, stiffeners, seams, …), so in the DesignView it
must appear as an `OccurrenceGroup` — a node that can hold children — never as a
leaf `Occurrence`. The check scans the document for every `PanelRef` that is a
*direct child* of an `Occurrence` element and emits a finding for each one: a
`PanelRef` on a direct `Occurrence` means the panel was flattened to a leaf and
its contained parts can no longer be organised beneath it. `PanelRef` elements
attached to an `OccurrenceGroup` (or used elsewhere, e.g. in `LimitedBy`) are
not reported.

## Check logic (pseudo code)

```
panel_as_occurrence_group(context):
    for ref in xml_index.xpath("//ocx:Occurrence/ocx:PanelRef"):   # direct child only
        raw_guid = ref.@ocx:GUIDRef
        emit Finding("<PanelRef> at line {ref.sourceline} is attached to a direct "
                     "<Occurrence>; a Panel must be represented as an OccurrenceGroup",
                     guid=normalize_guid(raw_guid) if raw_guid else None)
    # no PanelRef under a direct Occurrence -> no findings -> PASS
```

## Flow

```mermaid
flowchart TD
    A["Evaluate //ocx:Occurrence/ocx:PanelRef"] --> B{Any matches?}
    B -->|no| P[PASS]
    B -->|yes| C[For each matched PanelRef]
    C --> F["Emit finding: Panel must be an OccurrenceGroup, not a direct Occurrence"]
```

```mermaid
graph LR
    DV[DesignView] --> OG["OccurrenceGroup 'Shell' + PanelRef - OK"]
    OG --> O1["Occurrence 'Plate' with PlateRef - OK leaf"]
    OG --> O2["Occurrence 'Stiffener' with StrStiffenerRef - OK leaf"]
    DV --> OX["Occurrence with direct PanelRef child - FINDING"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/occurrencegroup.3docx + panelref.3docx (trimmed) -->
<ocx:OccurrenceGroup id="occgroup_1" name="tc04a_v320" type="vessel">
    <!-- the Panel appears as an OccurrenceGroup node carrying the PanelRef -->
    <ocx:OccurrenceGroup id="occgroup_2" name="Shell" type="panel">
        <ocx:PanelRef localRef="id_10"
                      ocx:GUIDRef="a28e61b0-2668-4ab5-9249-5b8b6b3b7f6a"
                      ocx:refType="ocx:Panel"/>
        <!-- leaf parts of the panel sit in Occurrence children: OK -->
        <ocx:Occurrence id="occ_2" name="Shell" type="panel">
            <ocx:PlateRef localRef="id_19" ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049" ocx:refType="ocx:Plate"/>
            <ocx:StrStiffenerRef localRef="id_24" ocx:GUIDRef="98cafff0-d8cc-4e57-982c-9c88d4450519" ocx:refType="ocx:Stiffener"/>
        </ocx:Occurrence>
    </ocx:OccurrenceGroup>
</ocx:OccurrenceGroup>
```

### Violating

```xml
<ocx:OccurrenceGroup id="occgroup_1" name="tc04a_v320" type="vessel">
    <ocx:Occurrence id="occ_2" name="Shell" type="panel">
        <ocx:PanelRef localRef="id_10"
                      ocx:GUIDRef="a28e61b0-2668-4ab5-9249-5b8b6b3b7f6a"
                      ocx:refType="ocx:Panel"/>
        <!-- VIOLATION: the PanelRef is a direct child of an Occurrence —
             a Panel must be represented as an OccurrenceGroup -->
        <ocx:PlateRef localRef="id_19" ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049" ocx:refType="ocx:Plate"/>
    </ocx:Occurrence>
</ocx:OccurrenceGroup>
```
