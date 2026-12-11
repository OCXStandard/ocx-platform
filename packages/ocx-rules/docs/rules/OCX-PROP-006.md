# OCX-PROP-006 — Position/COG not shared across parts

| Field | Value |
|---|---|
| Rule ID | OCX-PROP-006 |
| Title | Position/COG not shared across parts |
| Category | properties |
| Severity | warning |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/plausibility.py:shared_positions_and_cogs` |
| Reviewed | no |

## Description

Every structural part carries its own placement data: each `Inclination`
of a stiffener or pillar has a `Position` on that part's trace, and the
`MassProperties` of plates, stiffeners and pillars hold a
`MouldedCenterOfGravity` that is specific to the part's geometry. When the
same point turns up on many different parts, the values were almost
certainly copied by the exporter (a typical exporter copy bug) rather than
computed per part, and downstream weight, centre-of-gravity and section
calculations are wrong although the file is schema-valid.

The check collects two pools of 3-D points in metres: the inclination
positions of all stiffeners and pillars, and the moulded COGs of all plates,
stiffeners and pillars. Each point is snapped to a grid with a cell size of
`tolerance_mm` (default `tolerance_mm = 1.0`); points in the same cell form
one group. A part is counted at most once per group (a part repeating its own
position does not count twice), and parts are distinguished by object
identity, so parts with duplicate ids still count separately. Every group
holding at least `min_parts` parts (default `min_parts = 3`) produces one
warning finding per part in the group. COGs are pooled across part kinds, so
a plate, a stiffener and a pillar sharing a COG are reported together.
Non-finite points are ignored, and a non-positive `tolerance_mm` raises a
`ValueError`.

## Check logic (pseudo code)

```
shared_positions_and_cogs(context, params):
    tol_mm = params.tolerance_mm (default 1.0)
    if not tol_mm > 0:
        raise ValueError("OCX-PROP-006: tolerance_mm must be > 0, got <tol_mm>")
    step_m    = tol_mm / 1000
    min_parts = params.min_parts (default 3)
    positions = _Pool("Inclination position", step_m)
    cogs      = _Pool("Moulded COG", step_m)

    for part in vessel.stiffeners + vessel.pillars:
        try:
            for pos in _inclination_positions(geometry, part.inclinations):
                # position converted to metres via geometry.length.point;
                # None when missing or unparseable
                if pos is not None:
                    positions.add(part, pos)
        except Exception as exc:
            unchecked(part, "inclination positions failed: <exc>")

    for part in vessel.plates + vessel.stiffeners + vessel.pillars:
        cog = part.mass_properties.moulded_cog   # None when absent
        if cog is None:
            continue
        try:
            cogs.add(part, cog converted to metres (x, y, z in cog.unit))
        except Exception as exc:
            unchecked(part, "COG evaluation failed: <exc>")

    for finding in positions.findings(min_parts) + cogs.findings(min_parts):
        emit finding
    return outcome

_Pool.add(part, value):
    if any coordinate of value is not finite:
        return                                  # ignored
    key = (round(x / step_m), round(y / step_m), round(z / step_m))
    group[key][id(part)] = part                 # once per part object per key
    first_value[key] = first_value[key] or value

_Pool.findings(min_parts):
    for key, parts in groups:
        if len(parts) < min_parts:
            continue
        v = first_value[key]
        for p in parts:
            emit Finding("<label> (<v.x:.3f>, <v.y:.3f>, <v.z:.3f>) is shared
                          by <len(parts)> parts",
                         element_id=p.id, guid=p.guidref)
```

Grouping is by grid cell, not by pairwise distance: two points closer than
`tolerance_mm` that straddle a cell boundary fall into different groups, and
the reported coordinates are those of the first point added to the cell.

## Flow

```mermaid
flowchart TD
    A["stiffeners + pillars: inclination positions<br/>plates + stiffeners + pillars: moulded COGs"] --> B[convert to metres]
    B --> C{finite?}
    C -->|no| I[ignore value]
    C -->|yes| D["snap to grid of tolerance_mm<br/>add part once per cell"]
    D --> E{"cell holds >= min_parts parts?"}
    E -->|no| P[PASS - no finding]
    E -->|yes| F["Emit finding per part: '&lt;label&gt; (x, y, z) is shared by N parts'"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/stiffener.3docx (trimmed) -->
<ocx:Stiffener xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
               id="nplcid9" name="ShVStf-Y=1000"
               ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
    </ocx:MassProperties>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.2103464 0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
</ocx:Stiffener>
<!-- the COG and the inclination positions are specific to this stiffener;
     no other part shares them, so no grid cell reaches min_parts = 3 -->
```

### Violating

```xml
<ocx:Stiffener xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
               id="nplcid9" name="ShVStf-Y=1000"
               ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
    </ocx:MassProperties>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.2103464 0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
</ocx:Stiffener>
<!-- elsewhere in the same document, two other parts: -->
<ocx:Stiffener id="nplcid10" name="ShVStf-Y=2000">
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
        <!-- VIOLATION: COG copied from nplcid9 -->
        <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
    </ocx:MassProperties>
</ocx:Stiffener>
<ocx:Stiffener id="nplcid11" name="ShVStf-Y=3000">
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
        <!-- VIOLATION: COG copied from nplcid9 -->
        <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
    </ocx:MassProperties>
</ocx:Stiffener>
<!-- three parts share one moulded COG (>= min_parts = 3): each of nplcid9,
     nplcid10 and nplcid11 gets the warning
     "Moulded COG (1.000, 6.875, 4.213) is shared by 3 parts" -->
```
