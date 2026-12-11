# OCX-REF-004 — Slot carries at most two LugPlateRef

| Field | Value |
|---|---|
| Rule ID | OCX-REF-004 |
| Title | Slot carries at most two LugPlateRef |
| Category | references |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/references.py:slot_lug_plate_refs` |
| Reviewed | no |

## Description

A slot is the cut-out used where a stiffener penetrates a plate; it is encoded
in OCX as `SlotParameters` on a `Penetration`. Where the slot is not directly
connected to the stiffener web, the shear connection is restored by welding lug
(collar) plates into the slot — one lug on either side of the stiffener at most.
Each lug is referenced from the slot through a `LugPlateRef`. A slot can
therefore carry at most two `LugPlateRef` references. The check collects every
`LugPlateRef` in the document, groups them by their parent element (normally
`SlotParameters`), and reports any parent that carries more than two.

## Check logic (pseudo code)

```
slot_lug_plate_refs(context):
    by_parent = {}
    for ref in xml_index.xpath("//ocx:LugPlateRef"):
        parent = ref.getparent()
        if parent is not None:
            by_parent[parent].append(ref)
    for (parent, refs) in by_parent:
        if len(refs) > 2:
            emit Finding("<{localname(parent)}> at line {parent.sourceline} carries "
                         "{len(refs)} <LugPlateRef> references; a slot has at most "
                         "two lug plates", element_id=parent.@id)
```

## Flow

```mermaid
flowchart TD
    A["Select all //ocx:LugPlateRef"] --> B[Group by parent element]
    B --> C[For each parent]
    C --> D{More than 2 LugPlateRef children?}
    D -->|yes| F["Emit finding: a slot has at most two lug plates"]
    D -->|no| P[PASS - next parent]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/slotparameters.3docx (trimmed) -->
<ocx:SlotParameters asymmetric="true" ocx:slotType="Direct">
    <ocx:Height numericvalue="0.263" unit="Um"/>
    <ocx:Width numericvalue="0.10931" unit="Um"/>
    <ocx:ConnectionLength numericvalue="0.29631" unit="Um"/>
    <!-- one LugPlateRef on this slot (count 1 <= 2): OK -->
    <ocx:LugPlateRef localRef="id_9195"
                     ocx:GUIDRef="33b3424c-45ec-4881-b5bc-b60e04fbf8c7"
                     ocx:refType="ocx:Plate">
        <ocx:ConnectionLength numericvalue="0.283238" unit="Um"/>
        <ocx:DistanceAbove numericvalue="0.0" unit="Um"/>
    </ocx:LugPlateRef>
</ocx:SlotParameters>
```

### Violating

```xml
<ocx:SlotParameters asymmetric="true" ocx:slotType="Direct">
    <ocx:Height numericvalue="0.263" unit="Um"/>
    <ocx:Width numericvalue="0.10931" unit="Um"/>
    <ocx:ConnectionLength numericvalue="0.29631" unit="Um"/>
    <ocx:LugPlateRef localRef="id_9195" ocx:GUIDRef="33b3424c-45ec-4881-b5bc-b60e04fbf8c7" ocx:refType="ocx:Plate"/>
    <ocx:LugPlateRef localRef="id_9196" ocx:GUIDRef="44c4535d-56fd-5992-c6cd-c71f15acb9d8" ocx:refType="ocx:Plate"/>
    <ocx:LugPlateRef localRef="id_9197" ocx:GUIDRef="55d5646e-67ae-6aa3-d7de-d82b26cdd0e9" ocx:refType="ocx:Plate"/>
    <!-- VIOLATION: the parent SlotParameters carries 3 LugPlateRef references
         (count 3 > 2) — a slot has at most two lug plates -->
</ocx:SlotParameters>
```
