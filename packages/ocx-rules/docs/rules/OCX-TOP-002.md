# OCX-TOP-002 — Composite curves continuous

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-002 |
| Title | Composite curves continuous |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:composite_curve_continuous` |
| Reviewed | no |

## Description

A `CompositeCurve3D` is a curve composed of `Line3D`, `CircumArc3D`,
`PolyLine3D` and/or `NURBS3D` segments. Per the OCX best practice, the
segments are sorted end-to-end and the composite must be continuous across
every segment junction. This check collects every `CompositeCurve3D`
reachable in the model — from panel boundaries (resolved and inline
`LimitedBy` curves), seam trace lines, stiffener and pillar traces, plate
outer contours, and catalogue hole contours — de-duplicated by Python object
identity. Each curve's segments are sampled and chained with an
order-invariant, orientation-invariant greedy algorithm; a finding is raised
when any junction gap in the best chain exceeds the configured tolerance
(`tolerance_mm = 0.1`). Curves with any unsampleable segment, or with fewer
than two sampleable segments, are skipped.

## Check logic (pseudo code)

```
tol_m = params["tolerance_mm"] (default 0.1) / 1000          # 0.0001 m

# _composite_curves(context): collect all IrCompositeCurve3D as
# (owner_id, guid, curve), de-duplicated by id(curve), from:
#   - panels: GeometryContext.boundary_curves(panel) results
#             + inline panel.limited_by[i].curve
#   - seams:      seam.trace_line
#   - stiffeners: stiffener.trace
#   - pillars:    pillar.trace
#   - plates:     plate.outer_contour
#   - hole_shape_catalogue holes: hole.contour

for each (owner_id, guid, curve) in _composite_curves(context):
    samples = []
    for seg in curve.segments:
        pts = GeometryContext.sample(seg)       # default tol 0.001 m
        if pts is None or len(pts) < 2:
            samples = None; break               # skip whole curve
        samples.append(pts)
    if samples is None or len(samples) < 2: continue

    # chained_junction_gaps (ocx_geometry.measure): greedy best chain —
    # each segment may attach at EITHER end of the growing chain and may
    # be reversed; declared segment order carries no meaning.
    # Returns one gap per junction (no closure gap).
    gaps = chained_junction_gaps(samples)
    bad = [g for g in gaps if g > tol_m]
    if bad:
        FINDING "Composite curve segments are not continuous: worst
                 junction gap {max(bad)*1000:.2f} mm exceeds
                 {tol_m*1000:.2f} mm"
                (element_id=owner_id, guid=guid)
```

## Flow

```mermaid
flowchart TD
    A[Collect all CompositeCurve3D in model] --> B[Dedup by object identity]
    B --> C[For each composite curve]
    C --> D["Sample every segment (0.001 m)"]
    D --> E{All segments sampleable, >= 2 segments?}
    E -->|no| F[Skip curve]
    E -->|yes| G["chained_junction_gaps: order/orientation-invariant chain"]
    G --> H{"Any junction gap > tolerance_mm (0.1 mm)?"}
    H -->|yes| I[Emit finding: not continuous]
    H -->|no| J[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/compositecurve3d.3docx (trimmed) -->
<ocx:CompositeCurve3D id="nplcid40" ocx:GUIDRef="a91dc115-eb88-464e-bddf-d913b7fec91c" is2D="false">
    <ocx:Line3D id="nplcid41" is2D="false">
        <ocx:StartPoint coordinates="1.0 0.0 0.0" unit="Um"/>
        <!-- end point meets the arc start exactly -->
        <ocx:EndPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
    </ocx:Line3D>
    <!-- declared out of order: the check chains segments order- and
         orientation-independently, so this still passes -->
    <ocx:Line3D id="nplcid43" is2D="false">
        <ocx:StartPoint coordinates="1.0 10.0 9.2" unit="Um"/>
        <ocx:EndPoint coordinates="1.0 10.0 12.0" unit="Um"/>
    </ocx:Line3D>
    <ocx:CircumArc3D id="nplcid42" is2D="false">
        <!-- joins line nplcid41 end (1, 3.9191836, 0) with zero gap -->
        <ocx:StartPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
        <ocx:IntermediatePoint coordinates="1.0 8.3424168 3.6860103" unit="Um"/>
        <!-- joins line nplcid43 start (1, 10, 9.2) with zero gap -->
        <ocx:EndPoint coordinates="1.0 10.0 9.2" unit="Um"/>
    </ocx:CircumArc3D>
</ocx:CompositeCurve3D>
```

### Violating

```xml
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
        <ocx:StartPoint coordinates="1.0 3.95 0.0" unit="Um"/>
        <ocx:IntermediatePoint coordinates="1.0 8.3424168 3.6860103" unit="Um"/>
        <ocx:EndPoint coordinates="1.0 10.0 9.2" unit="Um"/>
    </ocx:CircumArc3D>
</ocx:CompositeCurve3D>
<!-- VIOLATION: the arc starts at (1, 3.95, 0) instead of (1, 3.9191836, 0),
     leaving a ~30.8 mm junction gap > tolerance 0.1 mm — segments not continuous -->
```
