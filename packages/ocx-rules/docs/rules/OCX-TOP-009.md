# OCX-TOP-009 — Stiffener inclinations consistent

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-009 |
| Title | Stiffener inclinations consistent |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:stiffener_inclinations` |
| Reviewed | no |

## Description

An `Inclination` series defines the orientation of a bar section along a
stiffener's (or pillar's) trace line: at each `Position`, a `WebDirection`
(normal vector) and optional `FlangeDirection` (binormal vector) give the
local cross-section frame, with linear interpolation between samples. For the
target system to reconstruct the member, the series must be well-formed: two
entries at the same position are ambiguous, and a web or flange vector that
suddenly points the opposite way between consecutive samples produces a
physically impossible twist. This check runs over all stiffeners and pillars
with at least two inclination entries. It flags (a) any pair of entries whose
positions coincide within 1e-6 m (`_DUP_POSITION_TOL_M`) and (b) the first
consecutive pair of entries whose `WebDirection` or `FlangeDirection` vectors
have a negative dot product (a flip of more than 90 degrees). The rule
declares no TOML parameters; both thresholds are fixed in the implementation.

## Check logic (pseudo code)

```
_DUP_POSITION_TOL_M = 1e-6

members = vessel.stiffeners + vessel.pillars
for each (mid, member) in members:
    entries = member.inclinations (or [])
    if len(entries) < 2: continue

    # _inclination_positions(geo, entries): each entry.position ->
    # GeometryContext.length.point(pos) as an (3,) array in metres;
    # missing/unparseable positions become None (lean pass per entry)
    positions = _inclination_positions(geometry, entries)

    # duplicate positions: first (i, j) pair, i < j, both not None,
    # with |positions[i] - positions[j]| < 1e-6 m
    if such a pair (i, j) exists:
        FINDING "Duplicate inclination position: entries {i} and {j}
                 are less than 1e-06 m apart"
                (element_id=mid, guid=member.guidref)

    for (field, label) in (("web_direction", "Web"),
                           ("flange_direction", "Flange")):
        # _direction_flip(entries, field): walk entries in order; skip
        # entries without the vector or with non-finite / near-zero
        # (|v| < 1e-12) vectors; return the first consecutive usable pair
        # (prev_idx, i) whose dot product is negative, else None
        flip = _direction_flip(entries, field)
        if flip is not None:
            FINDING "{label} direction flips between inclination entries
                     {flip[0]} and {flip[1]} (negative dot product)"
                    (element_id=mid, guid=member.guidref)
```

## Flow

```mermaid
flowchart TD
    A[For each stiffener and pillar] --> B{">= 2 Inclination entries?"}
    B -->|no| C[Skip member]
    B -->|yes| D["Resolve positions to metres (_inclination_positions)"]
    D --> E{"Any two positions < 1e-6 m apart?"}
    E -->|yes| F[Emit finding: duplicate position]
    E -->|no| G[Check direction series]
    F --> G
    G --> H["_direction_flip on WebDirection and FlangeDirection"]
    H --> I{"Consecutive vectors with negative dot product?"}
    I -->|yes| J[Emit finding: direction flips]
    I -->|no| K[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/stiffener.3docx (trimmed) -->
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:Inclination>
        <!-- web vectors rotate gradually: consecutive dot products stay positive -->
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <!-- positions are all distinct (> 1e-6 m apart) -->
        <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.2103464 0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.5111407 0.8594971"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 5.111407 0.6050295" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -1.0 0.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 10.0 12.0" unit="Um"/>
    </ocx:Inclination>
</ocx:Stiffener>
```

### Violating

```xml
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.2103464 -0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.5111407 0.8594971"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 5.111407 0.6050295" unit="Um"/>
    </ocx:Inclination>
</ocx:Stiffener>
<!-- VIOLATION: the second WebDirection (0, 0.2103464, -0.9776269) is the negation
     of a smooth continuation — its dot product with the first entry's
     (0, 0, 1) is negative, so the web direction flips between entries 0 and 1 -->
```
