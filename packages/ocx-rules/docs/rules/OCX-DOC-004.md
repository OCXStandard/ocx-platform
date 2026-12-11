# OCX-DOC-004 — Unit and dimension references resolve

| Field | Value |
|---|---|
| Rule ID | OCX-DOC-004 |
| Title | Unit and dimension references resolve |
| Category | document |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/document.py:unit_refs_resolve` |
| Reviewed | no |

## Description

Every quantity in an OCX model inherits from the abstract `Quantity` base class
and carries a mandatory `unit` attribute of type `xs:IDREF` that must reference
a UnitsML `Unit` declared in the document's `UnitSet` (e.g.
`<ocx:Lpp numericvalue="232.0" unit="Um"/>`). In addition, a `Unit` may point
at a `Dimension` in the `DimensionSet` via its `dimensionURL` attribute. Dangling
references make the model's measures un-interpretable. This check collects the
`xml:id` of every declared `<unitsml:Unit>`, then scans every element in the
document for a `unit` attribute and reports each value that does not resolve to
a declared Unit. UnitsML-namespace elements are skipped, because on elements
like `EnumeratedRootUnit` the `unit` attribute is an enumeration name
(`"meter"`, `"knot"`, …), not a reference. Dimension checking is conditional:
only when at least one `<unitsml:Dimension>` is declared does the check verify
that each Unit's `dimensionURL` names a declared Dimension id — if the document
declares no Dimensions at all, `dimensionURL` attributes are not validated.

## Check logic (pseudo code)

```
unit_refs_resolve(context):
    idx ← context.xml_index
    declared ← { u.get(xml:id) for u in xpath("//unitsml:Unit") } minus {None}
    findings ← []

    # pass 1 — every unit="…" reference outside the UnitsML namespace
    for el in idx.root.iter():                 # whole document
        if el.tag is not a string              # skip comments / PIs
           or el.tag starts with "{urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18":
            continue                           # UnitsML 'unit' attrs are enumeration names
        ref ← el.get("unit")
        if ref and ref not in declared:
            findings += Finding("<localname> at line N references undeclared unit '<ref>'")

    # pass 2 — Unit.dimensionURL → Dimension/xml:id (only if Dimensions exist)
    dims ← { d.get(xml:id) for d in xpath("//unitsml:Dimension") } minus {None}
    if dims is non-empty:
        for unit in xpath("//unitsml:Unit"):
            durl ← unit.get("dimensionURL")
            if durl and durl not in dims:
                findings += Finding("<Unit> at line N references undeclared dimension '<durl>'")

    return findings                            # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A[collect declared Unit xml:ids] --> B[iterate all document elements]
    B --> C{element in UnitsML namespace?}
    C -->|yes| B2[skip — unit attr is an enumeration name]
    C -->|no| D{has unit attribute?}
    D -->|no| B
    D -->|yes| E{value in declared Unit ids?}
    E -->|no| F1[emit finding: undeclared unit]
    E -->|yes| B
    B2 --> B
    F1 --> B
    B --> G[collect declared Dimension xml:ids]
    G --> H{any Dimensions declared?}
    H -->|no| P[done — PASS if no findings]
    H -->|yes| I[for each Unit with dimensionURL]
    I --> J{dimensionURL in Dimension ids?}
    J -->|no| F2[emit finding: undeclared dimension]
    J -->|yes| P
    F2 --> P
```

```mermaid
flowchart TD
    Q["ocx:Lpp unit='Um'"] -->|IDREF| U["unitsml:Unit xml:id='Um'"]
    U -->|dimensionURL| D["unitsml:Dimension xml:id='D_L'"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/unitsml_stubs/unit.xml and dimension.xml (trimmed, ids aligned) -->
<unitsml:UnitsML xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <unitsml:UnitSet>
        <!-- inspected: dimensionURL="ID_F" must name a declared Dimension xml:id -->
        <unitsml:Unit xml:id="u1" dimensionURL="ID_F">
            <unitsml:UnitName xml:lang="en-us">meter</unitsml:UnitName>
            <unitsml:UnitSymbol type="m"/>
        </unitsml:Unit>
    </unitsml:UnitSet>
    <unitsml:DimensionSet>
        <!-- inspected: the declared Dimension the dimensionURL above resolves to -->
        <unitsml:Dimension xml:id="ID_F" dimensionless="false">
            <unitsml:Length symbol="L" powerNumerator="1"/>
            <unitsml:Mass symbol="M" powerNumerator="1"/>
            <unitsml:Time symbol="T" powerNumerator="1"/>
        </unitsml:Dimension>
    </unitsml:DimensionSet>
</unitsml:UnitsML>
```

### Violating

```xml
<unitsml:UnitsML xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <unitsml:UnitSet>
        <unitsml:Unit xml:id="u1" dimensionURL="ID_X">
            <!-- VIOLATION: dimensionURL 'ID_X' does not resolve to any declared Dimension xml:id -->
            <unitsml:UnitName xml:lang="en-us">meter</unitsml:UnitName>
            <unitsml:UnitSymbol type="m"/>
        </unitsml:Unit>
    </unitsml:UnitSet>
    <unitsml:DimensionSet>
        <unitsml:Dimension xml:id="ID_F" dimensionless="false">
            <unitsml:Length symbol="L" powerNumerator="1"/>
            <unitsml:Mass symbol="M" powerNumerator="1"/>
            <unitsml:Time symbol="T" powerNumerator="1"/>
        </unitsml:Dimension>
    </unitsml:DimensionSet>
</unitsml:UnitsML>
```
