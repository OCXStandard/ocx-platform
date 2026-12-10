# OCX-DOC-003 — Units fully declared

| Field | Value |
|---|---|
| Rule ID | OCX-DOC-003 |
| Title | Units fully declared |
| Category | document |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/document.py:unit_definitions` |
| Reviewed | no |

## Description

The OCX schema incorporates the UnitsML markup language so that every quantity
in the model references an unambiguous unit definition. A UnitsML `Unit` is
composed of a mandatory `xml:id` (the handle that `unit="…"` attributes on
quantities refer to) and a mandatory `UnitName` child element; the `UnitSymbol`
child is optional in the schema but its use is recommended for clarity. This
rule walks every `<unitsml:Unit>` in the document (via the XPath
`//unitsml:Unit`) and verifies that each one has a non-empty, document-unique
`xml:id` and a `UnitName` child. A missing or duplicate `xml:id` and a missing
`UnitName` each produce an error-level finding; a missing `UnitSymbol` produces
a finding whose message is prefixed `advisory:` — the rule itself is declared
with severity *error* in the catalogue, so only the message text distinguishes
the advisory case.

## Check logic (pseudo code)

```
_units(context):                         # shared helper
    return context.xml_index.xpath("//unitsml:Unit")
    # unitsml = "urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18"

unit_definitions(context):
    findings ← []
    seen ← {}                            # xml:ids encountered so far
    for unit in _units(context):
        uid ← unit.get("{http://www.w3.org/XML/1998/namespace}id")   # xml:id
        if uid is empty/missing:
            findings += Finding("<Unit> at line N has no xml:id")
        elif uid in seen:
            findings += Finding("<Unit> at line N has duplicate xml:id '<uid>'")
        else:
            seen.add(uid)

        children ← { localname(child.tag) for child in unit }        # direct children only
        if "UnitName" not in children:
            findings += Finding("<Unit> at line N has no UnitName")
        if "UnitSymbol" not in children:
            findings += Finding("advisory: <Unit> at line N has no UnitSymbol")
    return findings                      # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A["XPath //unitsml:Unit"] --> B[for each Unit]
    B --> C{xml:id present?}
    C -->|no| F1[emit finding: no xml:id]
    C -->|yes| D{xml:id already seen?}
    D -->|yes| F2[emit finding: duplicate xml:id]
    D -->|no| E[record xml:id]
    F1 --> G
    F2 --> G
    E --> G{UnitName child present?}
    G -->|no| F3[emit finding: no UnitName]
    G -->|yes| H{UnitSymbol child present?}
    F3 --> H
    H -->|no| F4[emit advisory finding: no UnitSymbol]
    H -->|yes| I[next Unit]
    F4 --> I
    I --> J{any findings after all Units?}
    J -->|yes| K[FAIL]
    J -->|no| P[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/unitsml_stubs/unitsml.xml and unit.xml (trimmed) -->
<unitsml:UnitSet xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <!-- inspected: xml:id is present and unique within the document -->
    <unitsml:Unit xml:id="u1" dimensionURL="ID1">
        <!-- inspected: mandatory UnitName child -->
        <unitsml:UnitName xml:lang="en-us">meter</unitsml:UnitName>
        <!-- inspected: UnitSymbol child (missing one is only advisory) -->
        <unitsml:UnitSymbol type="m"/>
    </unitsml:Unit>
    <unitsml:Unit xml:id="u2" dimensionURL="ID2">
        <unitsml:UnitName xml:lang="en-us">millimeter</unitsml:UnitName>
        <unitsml:UnitSymbol type="mm"/>
        <unitsml:RootUnits>
            <unitsml:EnumeratedRootUnit unit="meter" prefix="m" powerNumerator="1"/>
        </unitsml:RootUnits>
    </unitsml:Unit>
</unitsml:UnitSet>
```

### Violating

```xml
<unitsml:UnitSet xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <unitsml:Unit xml:id="u1" dimensionURL="ID1">
        <unitsml:UnitName xml:lang="en-us">meter</unitsml:UnitName>
        <unitsml:UnitSymbol type="m"/>
    </unitsml:Unit>
    <unitsml:Unit xml:id="u1" dimensionURL="ID2">
        <!-- VIOLATION: duplicate xml:id 'u1' — every Unit must carry a unique xml:id -->
        <unitsml:UnitName xml:lang="en-us">millimeter</unitsml:UnitName>
        <unitsml:UnitSymbol type="mm"/>
    </unitsml:Unit>
</unitsml:UnitSet>
```
