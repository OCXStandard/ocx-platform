# OCX-REF-006 — Exactly one root coordinate system

| Field | Value |
|---|---|
| Rule ID | OCX-REF-006 |
| Title | Exactly one root coordinate system |
| Category | references |
| Severity | error |
| Rule type | primitive: `cardinality` |
| Requires | xml |
| Implementation | `primitives/content.py:cardinality` |
| Reviewed | no |

## Description

An OCX model has exactly one global (root) coordinate system — the right-handed
vessel coordinate system with X positive forwards, Y positive to port and Z
positive upwards, carrying the ship's reference planes (frames, longitudinals,
decks). Any number of *local* coordinate systems may exist, but they are nested
beneath the root. This rule enforces that the `Vessel` element carries exactly
one direct `CoordinateSystem` child: zero means the model has no global frame of
reference, two or more make positions ambiguous. The check is the shared
cardinality primitive configured with both a lower and an upper bound of 1,
counting only *direct* `ocx:CoordinateSystem` children of each `//ocx:Vessel`
element (so nested local systems deeper in the tree are not counted).

## Check logic (pseudo code)

```
cardinality(context, params):            # TOML params inlined as literals
    xpath = "//ocx:Vessel"
    child = "ocx:CoordinateSystem"
    min   = 1
    max   = 1
    for el in xml_index.xpath("//ocx:Vessel"):          # element nodes only
        count = len(el.xpath("./ocx:CoordinateSystem", namespaces=nsmap))  # direct children
        if count < 1:
            emit Finding("<Vessel> ... has {count} <ocx:CoordinateSystem> children, "
                         "expected at least 1", element_id=el.@id)
        elif count > 1:
            emit Finding("<Vessel> ... has {count} <ocx:CoordinateSystem> children, "
                         "expected at most 1", element_id=el.@id)
```

## Flow

```mermaid
flowchart TD
    A["Select all //ocx:Vessel elements"] --> B[For each Vessel]
    B --> C["Count direct ocx:CoordinateSystem children"]
    C --> D{count < 1?}
    D -->|yes| F1["Emit finding: expected at least 1"]
    D -->|no| E{count > 1?}
    E -->|yes| F2["Emit finding: expected at most 1"]
    E -->|no| P[PASS - exactly one root system]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/vessel.3docx (trimmed) -->
<ocx:Vessel id="nplcid1" name="ocx-vessel"
            ocx:GUIDRef="ed2382d3-104e-47c6-bb3b-61e40b456428">
    <ocx:DistanceTolerance numericvalue="1.0" unit="Umm"/>
    <ocx:AngleTolerance numericvalue="0.05" unit="URad"/>
    <!-- exactly one direct CoordinateSystem child of Vessel: count = 1 -->
    <ocx:CoordinateSystem id="nplcid6"
                          ocx:GUIDRef="3b48285c-2b29-4d8e-999d-013f7b3a4417"
                          isGlobal="true">
        <ocx:XRefPlanes isMainSystem="true" isReversed="false">
            <ocx:RefPlane id="F.-33" name="Frame.-33" ocx:GUIDRef="0fb56c7d-1d3e-4aa1-8366-0e113698fdff" displayGrid="true">
                <ocx:ReferenceLocation numericvalue="-19.8" unit="Um"/>
            </ocx:RefPlane>
        </ocx:XRefPlanes>
    </ocx:CoordinateSystem>
</ocx:Vessel>
```

### Violating

```xml
<ocx:Vessel id="nplcid1" name="ocx-vessel"
            ocx:GUIDRef="ed2382d3-104e-47c6-bb3b-61e40b456428">
    <ocx:DistanceTolerance numericvalue="1.0" unit="Umm"/>
    <ocx:CoordinateSystem id="nplcid6"
                          ocx:GUIDRef="3b48285c-2b29-4d8e-999d-013f7b3a4417"
                          isGlobal="true"/>
    <ocx:CoordinateSystem id="nplcid6b"
                          ocx:GUIDRef="4c59396d-3c3a-5e9f-aaae-124a8c4b5528"
                          isGlobal="true"/>
    <!-- VIOLATION: the Vessel carries 2 direct CoordinateSystem children
         (count 2 > max 1) — there must be exactly one root coordinate system -->
</ocx:Vessel>
```
