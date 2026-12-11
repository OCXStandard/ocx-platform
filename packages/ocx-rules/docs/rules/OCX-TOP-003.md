# OCX-TOP-003 — Hole contours closed

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-003 |
| Title | Hole contours closed |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:hole_contours_closed` |
| Reviewed | no |

## Description

Holes and openings in the `HoleShapeCatalogue` are defined once in a 2-D
catalogue space and instantiated many times in 3-D model space. For material
to be removable, a hole's defining shape must be a closed contour: parametric
hole shapes must produce a valid simple polygon, and explicit `Contour`
geometry must start and end at the same point. This check iterates the
catalogue's `Hole2D` entries. Parametric shapes (circle, rectangular, etc.)
are expanded to a polygon with `parametric_profile` and validated with
shapely's polygon validity test; explicit contours are sampled and the
distance between the first and last sample point is compared against the
configured tolerance (`tolerance_mm = 0.1`). Holes whose profile cannot be
built or whose contour cannot be sampled are skipped (lean-pass). If the
model has no hole shape catalogue, the check returns no findings.

## Check logic (pseudo code)

```
tol_m = params["tolerance_mm"] (default 0.1) / 1000          # 0.0001 m
catalogue = context.vessel.hole_shape_catalogue
if catalogue is None: return []

for each (hid, hole) in catalogue.holes:
    if hole.parametric is not None:
        # parametric_profile (ocx_geometry.holes): closed (N, 2) polygon
        # in metres centred on the local origin; uses
        # GeometryContext.length (LengthResolver) and sample tol 0.001 m
        ring = parametric_profile(hole.parametric, geometry.length, 0.001)
        if ring is None: skip hole (profile not buildable)
        # polygon_ok (ocx_geometry.topology2d): shapely Polygon validity;
        # returns None if valid simple polygon with area > 0, else a reason
        reason = polygon_ok(ring)
        if reason is not None:
            FINDING "Parametric hole profile is not a valid closed
                     polygon: {reason}" (element_id=hid, guid=hole.guidref)
        continue

    if hole.contour is None: continue
    pts = GeometryContext.sample(hole.contour)   # default tol 0.001 m
    if pts is None or len(pts) < 2: skip hole (unsampleable)
    gap = |pts[0] - pts[-1]|
    if gap > tol_m:
        FINDING "Hole contour is not closed: closure gap
                 {gap*1000:.2f} mm exceeds {tol_m*1000:.2f} mm"
                (element_id=hid, guid=hole.guidref)
```

## Flow

```mermaid
flowchart TD
    A[HoleShapeCatalogue present?] -->|no| Z[PASS — nothing to check]
    A -->|yes| B[For each Hole2D in catalogue]
    B --> C{Parametric shape?}
    C -->|yes| D["parametric_profile -> 2D polygon"]
    D --> E{"polygon_ok valid?"}
    E -->|no| F[Emit finding: invalid closed polygon]
    E -->|yes| G[PASS]
    C -->|no| H{Explicit contour present?}
    H -->|no| G
    H -->|yes| I["Sample contour (0.001 m)"]
    I --> J{"gap first-to-last > tolerance_mm (0.1 mm)?"}
    J -->|yes| K[Emit finding: contour not closed]
    J -->|no| G
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/hole2dcontour.3docx and outercontour.3docx (trimmed) -->
<!-- Catalogue hole: a parametric rectangular shape must form a valid closed polygon -->
<ocx:Hole2D id="nplcid41" name="1800X2000R150" ocx:GUIDRef="43df492f-6975-931a-66ed-ae0cf54637a2">
    <ocx:RectangularHole id="nplcid41_shape">
        <!-- positive height/width yield a valid simple polygon -->
        <ocx:Height numericvalue="2.0" unit="Um"/>
        <ocx:Width numericvalue="1.8" unit="Um"/>
        <ocx:FilletRadius numericvalue="0.15" unit="Um"/>
    </ocx:RectangularHole>
</ocx:Hole2D>
<!-- Explicit contour hole: segments must close (first sample == last sample) -->
<ocx:OuterContour>
    <ocx:Line3D id="nplcid28" is2D="false">
        <ocx:StartPoint coordinates="0.0 0.0 0.0" unit="Um"/>
        <ocx:EndPoint coordinates="0.0 3.9191836 0.0" unit="Um"/>
    </ocx:Line3D>
    <ocx:CircumArc3D id="nplcid26" is2D="false">
        <ocx:StartPoint coordinates="0.0 3.9191836 0.0" unit="Um"/>
        <ocx:IntermediatePoint coordinates="0.0 8.3424168 3.6860103" unit="Um"/>
        <ocx:EndPoint coordinates="0.0 10.0 9.2" unit="Um"/>
    </ocx:CircumArc3D>
    <ocx:Line3D id="nplcid24" is2D="false">
        <ocx:StartPoint coordinates="0.0 10.0 9.2" unit="Um"/>
        <!-- last segment returns to the start point: closure gap 0 -->
        <ocx:EndPoint coordinates="0.0 0.0 0.0" unit="Um"/>
    </ocx:Line3D>
</ocx:OuterContour>
```

> ⚠ note: the stub set has no catalogue hole with an explicit `Contour`
> child; the closed-contour fragment above is adapted from
> `outercontour.3docx` to illustrate the sampled-closure branch.

### Violating

```xml
<ocx:OuterContour>
    <ocx:Line3D id="nplcid28" is2D="false">
        <ocx:StartPoint coordinates="0.0 0.0 0.0" unit="Um"/>
        <ocx:EndPoint coordinates="0.0 3.9191836 0.0" unit="Um"/>
    </ocx:Line3D>
    <ocx:CircumArc3D id="nplcid26" is2D="false">
        <ocx:StartPoint coordinates="0.0 3.9191836 0.0" unit="Um"/>
        <ocx:IntermediatePoint coordinates="0.0 8.3424168 3.6860103" unit="Um"/>
        <ocx:EndPoint coordinates="0.0 10.0 9.2" unit="Um"/>
    </ocx:CircumArc3D>
    <ocx:Line3D id="nplcid24" is2D="false">
        <ocx:StartPoint coordinates="0.0 10.0 9.2" unit="Um"/>
        <ocx:EndPoint coordinates="0.0 0.2 0.0" unit="Um"/>
    </ocx:Line3D>
</ocx:OuterContour>
<!-- VIOLATION: the contour ends at (0, 0.2, 0) instead of returning to (0, 0, 0),
     leaving a 200 mm closure gap > tolerance 0.1 mm — the hole contour is open -->
```
