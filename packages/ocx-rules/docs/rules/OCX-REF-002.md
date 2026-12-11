# OCX-REF-002 — Panel contains at least one plate

| Field | Value |
|---|---|
| Rule ID | OCX-REF-002 |
| Title | Panel contains at least one plate |
| Category | references |
| Severity | error |
| Rule type | primitive: `cardinality` |
| Requires | xml |
| Implementation | `primitives/content.py:cardinality` |
| Reviewed | no |

## Description

The Panel is the central structural concept in OCX: it carries unbounded
geometry, boundaries (`LimitedBy`), stiffening (`StiffenedBy`) and — crucially —
its physical plating through the `ComposedOf` composition. A Panel without any
plates has no material realisation and cannot be rule-checked or manufactured.
This rule therefore requires every `Panel` element to carry at least one
`Plate` inside its `ComposedOf` composition. The check is a parameterized
cardinality primitive: it counts the `ocx:ComposedOf/ocx:Plate` grandchildren
of each element matched by `//ocx:Panel` and reports any Panel whose count
falls below the configured minimum of 1. An empty `<ocx:ComposedOf/>` wrapper
does **not** satisfy the rule — actual `Plate` elements are counted.

## Check logic (pseudo code)

```
cardinality(context, params):            # TOML params inlined as literals
    xpath = "//ocx:Panel"
    child = "ocx:ComposedOf/ocx:Plate"
    min   = 1
    max   = (not set)
    for el in xml_index.xpath("//ocx:Panel"):          # element nodes only
        count = len(el.xpath("./ocx:ComposedOf/ocx:Plate", namespaces=nsmap))
        if count < 1:
            emit Finding("<Panel> at line {el.sourceline} has {count} <ocx:ComposedOf/ocx:Plate> children, "
                         "expected at least 1", element_id=el.@id)
        # no max bound configured for this rule
```

## Flow

```mermaid
flowchart TD
    A["Select all //ocx:Panel elements"] --> B[For each Panel]
    B --> C["Count ocx:ComposedOf/ocx:Plate grandchildren"]
    C --> D{count >= 1?}
    D -->|yes| P[PASS - next Panel]
    D -->|no| F["Emit finding: expected at least 1 Plate inside ComposedOf"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:UnboundedGeometry>
        <ocx:UnboundedSurfaceRef localRef="nplcid16" ocx:refType="ocx:Surface"/>
    </ocx:UnboundedGeometry>
    <!-- the rule counts Plate elements inside ComposedOf: here count = 1 -->
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <!-- plate content trimmed -->
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:UnboundedGeometry>
        <ocx:UnboundedSurfaceRef localRef="nplcid16" ocx:refType="ocx:Surface"/>
    </ocx:UnboundedGeometry>
    <!-- VIOLATION: the Panel has no ComposedOf child at all (count = 0 < min 1) —
         it contains no plates -->
</ocx:Panel>
```

```xml
<ocx:Panel id="nplcid8" name="Sh-Extrude.2"
           ocx:GUIDRef="c845d482-7340-5f0f-b868-7ab12fc2f902"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <!-- VIOLATION: an empty ComposedOf wrapper contains no Plate elements
         (count = 0 < min 1) -->
    <ocx:ComposedOf/>
</ocx:Panel>
```
