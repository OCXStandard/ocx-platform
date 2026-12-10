# OCX-REF-005 — Connectivity is explicit

| Field | Value |
|---|---|
| Rule ID | OCX-REF-005 |
| Title | Connectivity is explicit |
| Category | references |
| Severity | error |
| Rule type | custom check |
| Requires | xml, ir |
| Implementation | `checks/references.py:explicit_connectivity` |
| Reviewed | no |

## Description

Structural connectivity is the explicit, topological record of which structural
entities meet — expressed as references between elements, never inferred from
coincident coordinates at import time. In OCX, a Panel declares its connectivity
through its `LimitedBy` boundary references (`GridRef`, `OcxItemPtr`/panel
references, etc.). A model that omits these references forces the receiving
system to reconstruct connectivity by tolerance-dependent proximity search,
which is lossy and non-deterministic. The implemented check is a **heuristic on
the IR**: it looks at all panels in the built `IrVessel`. If *no* panel declares
any `LimitedBy` boundaries, the model is assumed to deliberately exchange
geometry only (which the topology wiki notes is permitted as a minimum) and the
rule passes with no findings. But if *some* panels declare `LimitedBy` while
others do not, every panel without boundaries is reported — mixed usage
indicates connectivity was dropped for those panels rather than omitted by
policy.

## Check logic (pseudo code)

```
explicit_connectivity(context):
    panels = context.vessel.panels.values()         # IR panels (lazy-built IrVessel)
    if not any(p.limited_by for p in panels):
        return []        # early exit: no panel anywhere declares boundaries -> PASS
    for p in panels:
        if not p.limited_by:
            emit Finding("Panel '{p.name or p.id}' declares no LimitedBy boundary "
                         "references while other panels do; connectivity must be "
                         "encoded explicitly", element_id=p.id, guid=p.guidref)
```

## Flow

```mermaid
flowchart TD
    A[Build IrVessel and collect all panels] --> B{Does any panel have LimitedBy entries?}
    B -->|no| P1["PASS - geometry-only exchange, no findings"]
    B -->|yes| C[For each panel]
    C --> D{Panel has LimitedBy entries?}
    D -->|yes| P2[PASS - next panel]
    D -->|no| F["Emit finding: connectivity must be encoded explicitly"]
```

```mermaid
graph LR
    P1["Panel 'tbhd'"] -->|LimitedBy GridRef F.0| G1["ReferencePlane F.0"]
    P1 -->|LimitedBy GridRef X.9000| G2["ReferencePlane X.9000"]
    P1 -->|LimitedBy GridRef Z.12000| G3["ReferencePlane Z.12000"]
    P2["Panel 'deck'"] -. no LimitedBy -> finding .-> X["connectivity lost"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <!-- explicit connectivity: the panel's boundaries are declared as references -->
    <ocx:LimitedBy>
        <ocx:GridRef localRef="F.0" ocx:GUIDRef="c9f8942d-5681-48e5-898b-fe09a4daa03a" ocx:refType="ocx:ReferencePlane">
            <ocx:Offset numericvalue="0.0" unit="Um"/>
        </ocx:GridRef>
        <ocx:GridRef localRef="X.9000" ocx:GUIDRef="054f7f3c-025b-452d-ad0e-5dd476612300" ocx:refType="ocx:ReferencePlane">
            <ocx:Offset numericvalue="0.0" unit="Um"/>
        </ocx:GridRef>
        <ocx:GridRef localRef="Z.12000" ocx:GUIDRef="01cbc064-5813-4132-a7b4-1e3ef8bd1728" ocx:refType="ocx:ReferencePlane">
            <ocx:Offset numericvalue="0.0" unit="Um"/>
        </ocx:GridRef>
    </ocx:LimitedBy>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:LimitedBy>
        <ocx:GridRef localRef="F.0" ocx:GUIDRef="c9f8942d-5681-48e5-898b-fe09a4daa03a" ocx:refType="ocx:ReferencePlane"/>
    </ocx:LimitedBy>
</ocx:Panel>
<ocx:Panel id="nplcid8" name="Deck-no-boundaries"
           ocx:GUIDRef="c845d482-7340-5faf-b868-7ab12fc9f902"
           ocx:functionType="DECK" ocx:tightness="Undefined">
    <!-- VIOLATION: this panel has no LimitedBy element while a sibling panel
         declares boundaries — its connectivity is left to proximity inference -->
</ocx:Panel>
```
