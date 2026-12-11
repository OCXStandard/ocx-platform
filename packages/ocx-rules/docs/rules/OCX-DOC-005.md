# OCX-DOC-005 — Enumerated root units preferred

| Field | Value |
|---|---|
| Rule ID | OCX-DOC-005 |
| Title | Enumerated root units preferred |
| Category | document |
| Severity | warning |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/document.py:enumerated_root_units` |
| Reviewed | no |

## Description

UnitsML provides the `RootUnits` mechanism for defining a unit in terms of its
components, and it is strongly recommended that the `EnumeratedRootUnit`
element be used whenever the unit exists in UnitsML's extensive enumeration of
root units (e.g. `meter` with prefix `m` for millimetre); `ExternalRootUnit`
is reserved for units outside that list. This warning-level rule approximates
that recommendation with a fixed allow-list of 17 common unit symbols
(`m, mm, cm, dm, km, g, kg, t, N, kN, MN, Pa, kPa, MPa, s, deg, rad`). For
every `<unitsml:Unit>` it reads the `type` attribute of the `UnitSymbol`
child(ren) — note: the symbol is taken from the `type` attribute, not from the
element text, and when several `UnitSymbol` children exist the last one wins.
If that symbol is in the allow-list but the Unit contains no
`EnumeratedRootUnit` descendant anywhere beneath it, a finding is emitted.
Units without a `UnitSymbol`, or whose symbol is not in the allow-list, are
never flagged.

## Check logic (pseudo code)

```
COMMON_ROOT_SYMBOLS = { "m", "mm", "cm", "dm", "km", "g", "kg", "t",
                        "N", "kN", "MN", "Pa", "kPa", "MPa", "s", "deg", "rad" }

enumerated_root_units(context):
    findings ← []
    for unit in xpath("//unitsml:Unit"):
        symbol ← None
        for child in unit:                       # direct children only
            if localname(child.tag) == "UnitSymbol":
                symbol ← child.get("type")       # attribute 'type', not element text;
                                                 # last UnitSymbol child wins
        if symbol in COMMON_ROOT_SYMBOLS:
            enumerated ← unit.xpath(".//unitsml:EnumeratedRootUnit")   # any descendant
            if enumerated is empty:
                findings += Finding("<Unit> '<xml:id>' (symbol '<symbol>') at line N
                                     should declare an EnumeratedRootUnit")
    return findings                              # empty list ⇒ PASS (warning severity)
```

## Flow

```mermaid
flowchart TD
    A["XPath //unitsml:Unit"] --> B[for each Unit]
    B --> C["read type attribute of last UnitSymbol child"]
    C --> D{symbol in COMMON_ROOT_SYMBOLS?}
    D -->|no| B
    D -->|yes| E{EnumeratedRootUnit descendant present?}
    E -->|yes| B
    E -->|no| F[emit warning finding]
    F --> B
    B --> G{any findings?}
    G -->|yes| H[WARN]
    G -->|no| P[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/unitsml_stubs/unitsml.xml, rootunits.xml and enumeratedrootunit.xml (trimmed) -->
<unitsml:UnitSet xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <unitsml:Unit xml:id="u2" dimensionURL="ID2">
        <unitsml:UnitName xml:lang="en-us">millimeter</unitsml:UnitName>
        <!-- inspected: UnitSymbol type 'mm' is one of the common root symbols -->
        <unitsml:UnitSymbol type="mm"/>
        <unitsml:RootUnits>
            <!-- inspected: an EnumeratedRootUnit is declared for this common symbol -->
            <unitsml:EnumeratedRootUnit unit="meter" prefix="m" powerNumerator="1"/>
        </unitsml:RootUnits>
    </unitsml:Unit>
</unitsml:UnitSet>
```

### Violating

```xml
<unitsml:UnitSet xmlns:unitsml="urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18">
    <unitsml:Unit xml:id="u2" dimensionURL="ID2">
        <unitsml:UnitName xml:lang="en-us">millimeter</unitsml:UnitName>
        <unitsml:UnitSymbol type="mm"/>
        <!-- VIOLATION: symbol 'mm' is a common root symbol but the Unit declares no EnumeratedRootUnit -->
    </unitsml:Unit>
</unitsml:UnitSet>
```
