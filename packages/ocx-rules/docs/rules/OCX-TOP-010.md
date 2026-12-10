# OCX-TOP-010 — Inclination position on trace

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-010 |
| Title | Inclination position on trace |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/plausibility.py:inclination_position_on_trace` |
| Reviewed | no |

## Description

An `Inclination` entry fixes the orientation of a bar section (its
`WebDirection` and optional `FlangeDirection`) at a `Position` along the
member's trace line. The position is only meaningful if it lies on that
trace: a position far from the `TraceLine` cannot be mapped to a station on
the member, so the receiving system cannot place the cross-section frame.
Such data is well-formed but physically implausible — typically an exporter
bug, for example positions copied from another part or written in the wrong
coordinate system. This check runs over all stiffeners and pillars that have
at least one inclination entry. It samples the part's trace into a polyline
(`GeometryContext.sample`), converts each inclination `Position` to metres,
and flags every position whose distance to the nearest point on the polyline
exceeds `position_tolerance_mm = 50.0` (TOML parameter, default 50 mm).
Positions with non-finite coordinates are flagged separately; missing or
unparseable positions are skipped. Parts whose trace cannot be sampled
(trace given only by reference, no trace, unsampleable trace) or whose
evaluation raises an exception are reported as unchecked, not as findings.

## Check logic (pseudo code)

```
inclination_position_on_trace(context, params):
    tol_mm = float(params.get("position_tolerance_mm", 50.0))
    tol_m  = tol_mm / 1000
    out = OutcomeCollector("OCX-TOP-010")

    for part in vessel.stiffeners + vessel.pillars:
        if not part.inclinations: continue
        try:
            poly = geometry.sample(part.trace)          # (N, 3) metres
            if poly is None or len(poly) == 0:
                # _curve_unusable(part, part.trace):
                #   trace None + trace_refs -> "trace given only by reference (trace_refs)"
                #   trace None              -> "no outline or trace"
                #   otherwise               -> "unsampleable outline or trace"
                UNCHECKED _curve_unusable(part, part.trace)
                          (element_id=part.id, guid=part.guidref)
                continue

            # _inclination_positions(geo, entries): each entry.position ->
            # GeometryContext.length.point(pos) as a (3,) array in metres;
            # missing/unparseable positions become None
            positions = _inclination_positions(geometry, part.inclinations)

            for (i, pos) in enumerate(positions):
                if pos is None: continue
                if not all coordinates of pos are finite:
                    FINDING "Inclination {i} position has non-finite coordinates"
                            (element_id=part.id, guid=part.guidref)
                    continue
                # _nearest_on_polyline(poly, pos): closest point on any
                # polyline segment (projection clamped to [0, 1]) and its distance
                _, dist = _nearest_on_polyline(poly, pos)
                if dist > tol_m:
                    FINDING "Inclination {i} position is {dist:.3f} m off the
                             trace (tolerance {tol_mm:.0f} mm)"
                            (element_id=part.id, guid=part.guidref)
        except Exception as exc:
            UNCHECKED "evaluation failed: {exc}"
                      (element_id=part.id, guid=part.guidref)

    return out.outcome()
```

## Flow

```mermaid
flowchart TD
    A[For each stiffener and pillar] --> B{"Has Inclination entries?"}
    B -->|no| C[Skip part]
    B -->|yes| D["Sample trace to polyline (GeometryContext.sample)"]
    D --> E{"Polyline usable?"}
    E -->|no| U["Unchecked: _curve_unusable reason"]
    E -->|yes| F["Resolve positions to metres (_inclination_positions)"]
    F --> G[For each position]
    G --> H{"Position missing?"}
    H -->|yes| G
    H -->|no| I{"Coordinates finite?"}
    I -->|no| J["Emit finding: Inclination i position has non-finite coordinates"]
    I -->|yes| K["Distance to nearest polyline point (_nearest_on_polyline)"]
    K --> L{"dist > position_tolerance_mm / 1000?"}
    L -->|yes| M["Emit finding: Inclination i position is d m off the trace"]
    L -->|no| P[PASS - next position]
    D -.->|exception| X["Unchecked: evaluation failed"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/stiffener.3docx (trimmed) -->
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:TraceLine>
        <!-- trace lies in the plane x = 1.0 m: straight, arc, straight -->
        <ocx:CompositeCurve3D id="nplcid40" ocx:GUIDRef="a91dc115-eb88-464e-bddf-d913b7fec91c" is2D="false">
            <ocx:Line3D id="nplcid41" is2D="false">
                <ocx:StartPoint coordinates="1.0 0.0 0.0" unit="Um"/>
                <ocx:EndPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
            </ocx:Line3D>
            <ocx:Line3D id="nplcid43" is2D="false">
                <ocx:StartPoint coordinates="1.0 10.0 9.2" unit="Um"/>
                <ocx:EndPoint coordinates="1.0 10.0 12.0" unit="Um"/>
            </ocx:Line3D>
            <ocx:CircumArc3D id="nplcid42" is2D="false">
                <ocx:StartPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
                <ocx:IntermediatePoint coordinates="1.0 8.3424168 3.6860103" unit="Um"/>
                <ocx:EndPoint coordinates="1.0 10.0 9.2" unit="Um"/>
            </ocx:CircumArc3D>
        </ocx:CompositeCurve3D>
    </ocx:TraceLine>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <!-- coincides with the trace start point: distance 0 m -->
        <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.2103464 0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <!-- on the arc segment, well within 50 mm of the sampled trace -->
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
    <!-- ... further inclination entries along the arc (trimmed) ... -->
</ocx:Stiffener>
```

### Violating

```xml
<ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015">
    <ocx:TraceLine>
        <!-- same trace as above, in the plane x = 1.0 m (trimmed) -->
    </ocx:TraceLine>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 0.0 1.0"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <!-- VIOLATION: x moved from 1.0 to 2.0 m; the nearest trace point is the
             start (1.0, 0.0, 0.0), 1.000 m away > 50 mm -> finding
             "Inclination 0 position is 1.000 m off the trace (tolerance 50 mm)" -->
        <ocx:Position coordinates="2.0 0.0 0.0" unit="Um"/>
    </ocx:Inclination>
    <ocx:Inclination>
        <ocx:WebDirection direction="0.0 -0.2103464 0.9776269"/>
        <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
        <ocx:Position coordinates="1.0 3.9645869 0.0194744" unit="Um"/>
    </ocx:Inclination>
</ocx:Stiffener>
```
