# OCX-TOP-005 — Seam topology valid

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-005 |
| Title | Seam topology valid |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:seam_topology` |
| Reviewed | no |

## Description

Seams split a panel into plates, but seams carry no topology of their own —
so the seam pattern must let the receiving system derive closed plate
contours. The best practice therefore forbids a seam from terminating on a
hole contour: seams must not run boundary-to-hole, seam-to-hole, or
hole-to-hole (they may cross a hole entirely, end on the panel boundary, or
end on another seam). The implemented check inspects each panel that owns
seams: it samples the panel boundary curves, all seam trace lines, and all
placed hole outlines (from both the panel's and its plates' `CutBy` data).
For each seam endpoint it compares the distance to the nearest hole outline
against the distance to the nearest non-hole feature (panel boundary and the
other seams); a finding is raised when the endpoint is within the tolerance
(`tolerance_mm = 5.0`) of a hole outline *and* the hole is strictly closer
than any non-hole feature. In addition, the check verifies that each plate
owned by a seamed panel has a **closed outer contour**: the plate's
`OuterContour` curve is sampled and the gap between its first and last sample
points must not exceed the tolerance — an open contour means the seam pattern
failed to subdivide the panel into closed plate contours. Panels without
seams are not checked.

## Check logic (pseudo code)

```
tol_m = params["tolerance_mm"] (default 5.0) / 1000          # 0.005 m

for each (pid, panel) in context.vessel.panels:
    seams = [(sid, vessel.seams[sid]) for sid in panel.seam_ids if known]
    if no seams: continue

    # plate outer-contour closure — every plate of a seamed panel must have
    # a closed OuterContour (gap between first and last sample <= tol)
    for plate_id in panel.plate_ids:
        plate = vessel.plates.get(plate_id)
        if plate is None or plate.outer_contour is None: skip
        pts = GeometryContext.sample(plate.outer_contour, tol 0.001 m)
        if pts is None or len(pts) < 3: skip (debug log)
        gap = |pts[0] - pts[-1]|
        if gap > tol_m:
            FINDING "Plate outer contour is not closed: gap {gap*1000:.2f} mm
                     exceeds {tol_m*1000:.2f} mm"
                    (element_id=plate_id, guid=plate.guidref)

    # boundary polylines via _panel_boundary_samples (sample tol 0.001 m;
    # GeometryContext.boundary_curves + GeometryContext.sample);
    # unresolved refs are ignored here (only the count is dropped)
    boundary, _ = _panel_boundary_samples(context, panel)

    # hole outlines: panel.cut_by_holes/contours plus every owned plate's
    # cut_by_holes/contours, placed via _placed_hole_outlines
    # (_resolve_catalogue_hole + parametric_profile/sample + place_hole
    #  + _open_ring; see OCX-TOP-004)
    hole_outlines, _ = _placed_hole_outlines(context, cut_holes, cut_contours)

    seam_samples[sid] = GeometryContext.sample(seam.trace_line)
        (skip seams with unsampleable trace or < 2 points)

    if no hole_outlines: continue       # nothing a seam could land on

    for each (sid, pts) in seam_samples:
        non_hole = boundary + traces of all OTHER seams on this panel
        for (label, endpoint) in (("start", pts[0]), ("end", pts[-1])):
            d_hole  = min distance endpoint -> any hole outline
                      (point_polyline_distance, exact per segment)
            d_other = min distance endpoint -> any non-hole polyline
            if d_hole <= tol_m and d_hole < d_other:
                FINDING "Seam {label} endpoint lies on a hole contour
                         ({d_hole*1000:.2f} mm away, tolerance
                         {tol_m*1000:.2f} mm)"
                        (element_id=sid, guid=seam.guidref)
```

## Flow

```mermaid
flowchart TD
    A[For each panel with seams] --> B0["Check each plate's OuterContour closure: gap pts0..ptsN <= 5.0 mm"]
    B0 -->|open contour| B1[Emit finding: plate outer contour not closed]
    B0 --> B[Sample panel boundary curves]
    B --> C["Place hole outlines from panel + plate CutBy"]
    C --> D{Any hole outlines?}
    D -->|no| E[PASS — nothing to land on]
    D -->|yes| F[Sample each seam trace line]
    F --> G[For each seam endpoint: start and end]
    G --> H["d_hole = min dist to hole outlines; d_other = min dist to boundary + other seams"]
    H --> I{"d_hole <= tolerance_mm (5.0 mm) AND d_hole < d_other?"}
    I -->|yes| J[Emit finding: seam endpoint on hole contour]
    I -->|no| K[PASS]
```

Entity/reference relationships:

```mermaid
graph LR
    Panel -->|seam_ids| Seam
    Seam -->|TraceLine| SeamCurve[CompositeCurve3D]
    Panel -->|LimitedBy| Boundary[boundary curves]
    Panel -->|CutBy| Hole2DContour
    Panel -->|plate_ids| Plate
    Plate -->|CutBy| PlateHole[Hole2DContour / SlotContour]
    Plate -->|OuterContour| PlateContour[closed outer contour]
    Hole2DContour -->|HoleRef localRef| Hole2D[catalogue Hole2D]
    Hole2DContour -->|Transformation| Placement[3D placement frame]
    SeamCurve -. endpoints must NOT land on .-> Hole2D
    SeamCurve -. endpoints MAY land on .-> Boundary
    SeamCurve -. endpoints MAY land on .-> OtherSeam[other Seam traces]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/seam.3docx and seamref.3docx (trimmed) -->
<ocx:Seam id="id_63" name="Seam_1" ocx:GUIDRef="13c84908-32a2-46ad-8acb-c209b3da7ccf">
    <ocx:TraceLine>
        <ocx:CompositeCurve3D id="id_63_tl" is2D="false">
            <ocx:Line3D id="line_397" is2D="false">
                <!-- both endpoints extend past the panel boundary
                     (panel spans x = 0..10): they terminate on the panel
                     edge, not on any hole contour -->
                <ocx:StartPoint coordinates="10.5 0.5 0.0" unit="Um"/>
                <ocx:EndPoint coordinates="-0.5 0.5 0.0" unit="Um"/>
            </ocx:Line3D>
        </ocx:CompositeCurve3D>
    </ocx:TraceLine>
</ocx:Seam>
<!-- the panel references the seam as a boundary participant -->
<ocx:SeamRef localRef="nplcid5252" ocx:GUIDRef="37e9b2d2-8464-3ff9-4c9e-ec39582be1e5" ocx:refType="ocx:Seam">
    <ocx:ContourBounds>
        <ocx:ContourStart coordinates="10.5 0.5 0.0" unit="Um"/>
        <ocx:ContourEnd coordinates="-0.5 0.5 0.0" unit="Um"/>
    </ocx:ContourBounds>
</ocx:SeamRef>
```

### Violating

```xml
<ocx:Seam id="id_63" name="Seam_1" ocx:GUIDRef="13c84908-32a2-46ad-8acb-c209b3da7ccf">
    <ocx:TraceLine>
        <ocx:CompositeCurve3D id="id_63_tl" is2D="false">
            <ocx:Line3D id="line_397" is2D="false">
                <ocx:StartPoint coordinates="10.5 0.5 0.0" unit="Um"/>
                <ocx:EndPoint coordinates="4.5 0.5 0.75" unit="Um"/>
            </ocx:Line3D>
        </ocx:CompositeCurve3D>
    </ocx:TraceLine>
</ocx:Seam>
<!-- VIOLATION: the seam end point (4.5, 0.5, 0.75) stops on the edge of a hole
     cut into the panel (within the 5.0 mm tolerance of the placed hole outline,
     and closer to the hole than to the panel boundary or any other seam) —
     seams must not extend from a boundary/seam to a hole contour edge -->
```
