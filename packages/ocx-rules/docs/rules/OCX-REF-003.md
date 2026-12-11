# OCX-REF-003 — Stiffener has one end configuration per end

| Field | Value |
|---|---|
| Rule ID | OCX-REF-003 |
| Title | Stiffener has one end configuration per end |
| Category | references |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/references.py:stiffener_end_configurations` |
| Reviewed | no |

## Description

A stiffener typically crosses several spans and may carry multiple
*penetrations*, but it has exactly two ends and therefore at most two *end
configurations* — one per end. In OCX 3.x the end cuts are encoded as
`EndCutEnd1` and `EndCutEnd2` child elements of the `Stiffener`. This rule
inspects every `Stiffener` in the document and counts its direct children whose
local name starts with `EndCut`, grouped per tag name. Two findings are
possible: a per-tag finding when the same end tag (e.g. `EndCutEnd1`) appears
more than once — two configurations claimed for the same end — and an overall
finding when the total number of `EndCut*` children exceeds two, i.e. more end
configurations than a stiffener has ends.

## Check logic (pseudo code)

```
stiffener_end_configurations(context):
    for st in xml_index.xpath("//ocx:Stiffener"):
        counts = {}                                  # per EndCut* tag name
        for child in st:                             # direct children only
            tag = localname(child.tag)
            if tag.startswith("EndCut"):             # EndCutEnd1, EndCutEnd2, ...
                counts[tag] += 1
        for (tag, n) in counts:
            if n > 1:
                emit Finding("<Stiffener> ... has {n} <{tag}> end configurations; "
                             "expected at most one per end", element_id=st.@id)
        if sum(counts.values()) > 2:
            emit Finding("<Stiffener> ... has more than two end configurations",
                         element_id=st.@id)
```

## Flow

```mermaid
flowchart TD
    A["Select all //ocx:Stiffener"] --> B[For each Stiffener]
    B --> C["Count direct children whose tag starts with EndCut, per tag"]
    C --> D{"Any tag counted > 1?"}
    D -->|yes| F1["Emit finding per tag: at most one per end"]
    D -->|no| E{Total EndCut children > 2?}
    F1 --> E
    E -->|yes| F2["Emit finding: more than two end configurations"]
    E -->|no| P[PASS - next Stiffener]
```

## Example

> ⚠ note: the `stiffener.3docx` stub carries no `EndCut*` children; the end-cut
> fragments below are taken from `endcutend1.3docx` / `endcutend2.3docx` and
> composed onto the stiffener for illustration.

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/stiffener.3docx + endcutend1.3docx + endcutend2.3docx (trimmed) -->
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000"
               ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:MaterialRef localRef="nplcid39" ocx:GUIDRef="ca4d7625-1deb-4b34-b572-0a1c2b40ec09" ocx:refType="ocx:Material"/>
    <!-- exactly one configuration for end 1 -->
    <ocx:EndCutEnd1 id="endcut_368" symmetricFlange="false" sniped="true">
        <ocx:CutbackDistance numericvalue="0.196397" unit="Um"/>
        <ocx:WebCutBackAngle numericvalue="45.0" unit="UDeg"/>
    </ocx:EndCutEnd1>
    <!-- exactly one configuration for end 2 -->
    <ocx:EndCutEnd2 id="endcut_369" symmetricFlange="false" sniped="true">
        <ocx:CutbackDistance numericvalue="0.196397" unit="Um"/>
        <ocx:WebCutBackAngle numericvalue="45.0" unit="UDeg"/>
    </ocx:EndCutEnd2>
</ocx:Stiffener>
```

### Violating

```xml
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000"
               ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:MaterialRef localRef="nplcid39" ocx:GUIDRef="ca4d7625-1deb-4b34-b572-0a1c2b40ec09" ocx:refType="ocx:Material"/>
    <ocx:EndCutEnd1 id="endcut_368" symmetricFlange="false" sniped="true">
        <ocx:CutbackDistance numericvalue="0.196397" unit="Um"/>
    </ocx:EndCutEnd1>
    <ocx:EndCutEnd1 id="endcut_370" symmetricFlange="false" sniped="true">
        <ocx:CutbackDistance numericvalue="0.25" unit="Um"/>
    </ocx:EndCutEnd1>
    <!-- VIOLATION: two <EndCutEnd1> children on the same Stiffener — two
         configurations declared for the same end (per-tag count 2 > 1) -->
    <ocx:EndCutEnd2 id="endcut_369" symmetricFlange="false" sniped="true">
        <ocx:CutbackDistance numericvalue="0.196397" unit="Um"/>
    </ocx:EndCutEnd2>
</ocx:Stiffener>
```
