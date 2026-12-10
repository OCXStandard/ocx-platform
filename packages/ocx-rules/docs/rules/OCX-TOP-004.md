# OCX-TOP-004 — Holes do not split plates

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-004 |
| Title | Holes do not split plates |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:hole_not_splitting_plate` |
| Reviewed | no |

## Description

Holes may lie wholly or partially within a plate's boundary, but a hole must
never cut completely across a plate so that the plate's geometry falls into
two disjoint regions — if that result is intended, the model should use two
separate panels instead. This check examines every plate with `CutBy` data.
It maps the plate's outer contour and every placed hole outline into the UV
parameter space of the owning panel's support surface (via
`GeometryContext.surface_param` / `panel_surface`), then uses a 2-D
shapely-based region count: if splitting the outer polygon by the hole
outlines yields more than one region, a finding is raised. Catalogue holes
are resolved by reference, profiled (parametric or sampled contour) and
transformed into 3-D through their placement frame; interior rings are opened
(the exactly-repeated closing point dropped) so that normal interior holes do
not count as splitters. Plates on periodic or unbuildable surfaces, and holes
that cannot be placed, are skipped (lean-pass). This rule has no tolerance
parameter.

## Check logic (pseudo code)

```
for each (pid, plate) in context.vessel.plates:
    if plate has no cut_by_holes and no cut_by_contours: continue

    panel = vessel.panels[plate.parent_ref.id]      # ParentKind.PANEL
    if panel is None: skip plate (no owning panel)

    param = GeometryContext.surface_param(GeometryContext.panel_surface(panel))
    if param is None:    skip plate (no buildable panel surface)
    if param.periodic_u: skip plate (periodic surface, ambiguous UV mapping)

    outline = GeometryContext.sample(plate.outer_contour)   # tol 0.001 m
    if outline is None or len(outline) < 3: skip plate

    # _placed_hole_outlines(context, cut_by_holes, cut_by_contours, tol_m=0.001):
    #   for each catalogue-hole cut (hc):
    #     hole = _resolve_catalogue_hole(vessel, hc.hole_ref)
    #       - look up catalogue.holes[ref.local_ref],
    #         fall back to matching guidref among catalogue holes
    #     profile = parametric_profile(hole.parametric, geo.length, 0.001)
    #               or GeometryContext.sample(hole.contour, 0.001)
    #     placed  = place_hole(profile, hc.transformation, geo.length)
    #               (maps 2D profile onto Origin/PrimaryAxis/SecondaryAxis)
    #     unplaceable -> counted as skipped; else outline = _open_ring(placed)
    #   for each inline cut-by contour: sample directly, _open_ring(pts)
    #   _open_ring: drop an exactly-repeated closing point (|p0-pN| < 1e-12)
    #     so shapely split keeps interior holes as ONE region while a ring
    #     crossing the plate outline still splits it
    holes_3d, skipped = _placed_hole_outlines(context,
                                              plate.cut_by_holes,
                                              plate.cut_by_contours)
    if no holes_3d: continue

    outline_uv = param.inverse(outline)         # 3D -> UV
    cuts_uv    = [param.inverse(h) for h in holes_3d]
    on any UV-mapping exception: skip plate (lean pass)

    # region_count (ocx_geometry.topology2d): shapely split of the outer
    # polygon by the cut polylines; degenerate inputs degrade to 1
    n = region_count(outline_uv, cuts_uv)
    if n > 1:
        FINDING "Hole splits plate into {n} regions"
                (element_id=pid, guid=plate.guidref)
```

## Flow

```mermaid
flowchart TD
    A[For each plate with CutBy data] --> B{Owning panel resolvable?}
    B -->|no| S[Skip plate — lean pass]
    B -->|yes| C["Build panel surface param (surface_param)"]
    C --> D{Param buildable and not periodic in U?}
    D -->|no| S
    D -->|yes| E[Sample plate OuterContour]
    E --> F["Resolve + profile + place hole outlines (_placed_hole_outlines)"]
    F --> G{Any placed hole outlines?}
    G -->|no| H[PASS]
    G -->|yes| I["Map outline and holes to UV (param.inverse)"]
    I --> J["region_count: shapely split of outer polygon by cuts"]
    J --> K{regions > 1?}
    K -->|yes| L[Emit finding: hole splits plate]
    K -->|no| H
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/plate.3docx, holeref.3docx, hole2d.3docx (trimmed) -->
<ocx:Plate id="nplcid22" name="Aluminum-5mm" ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <!-- the plate's outer boundary polygon, mapped into panel UV space -->
    <ocx:OuterContour>
        <ocx:Line3D id="nplcid25" is2D="false">
            <ocx:StartPoint coordinates="9.0 10.0 12.0" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 10.0 12.0" unit="Um"/>
        </ocx:Line3D>
        <ocx:Line3D id="nplcid30" is2D="false">
            <ocx:StartPoint coordinates="9.0 0.0 0.0" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 0.0 0.0" unit="Um"/>
        </ocx:Line3D>
        <!-- ... remaining closing segments trimmed ... -->
    </ocx:OuterContour>
    <ocx:CutBy>
        <ocx:Hole2DContour id="id_482" name="Opn_1P">
            <!-- resolved via localRef (fallback: GUIDRef) in the HoleShapeCatalogue -->
            <ocx:HoleRef localRef="nplcid41" ocx:GUIDRef="43df492f-6975-931a-66ed-ae0cf54637a2" ocx:refType="ocx:Hole2D"/>
            <ocx:Transformation>
                <!-- placement frame: 1.8 x 2.0 m hole placed well inside the
                     ~9 x ~24 m plate -> interior hole, still ONE region -->
                <ocx:Origin coordinates="4.5 5.0 1.0" unit="Um"/>
                <ocx:PrimaryAxis direction="0.0 1.0 0.0"/>
                <ocx:SecondaryAxis direction="0.0 0.0 1.0"/>
            </ocx:Transformation>
        </ocx:Hole2DContour>
    </ocx:CutBy>
</ocx:Plate>
```

> ⚠ note: the `plate.3docx` stub carries no `CutBy` element; the `CutBy`
> block above is composed from `hole2dcontour.3docx` / `holeref.3docx` /
> `hole2d.3docx` with the hole placed inside the plate.

### Violating

```xml
<ocx:Plate id="nplcid22" name="Aluminum-5mm" ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <ocx:OuterContour>
        <!-- same ~9 m wide plate outline as above (trimmed) -->
    </ocx:OuterContour>
    <ocx:CutBy>
        <ocx:Hole2DContour id="id_482" name="Opn_1P">
            <!-- a 12.0 m wide hole spans the full 9 m plate width -->
            <ocx:HoleRef localRef="nplcid41_wide" ocx:refType="ocx:Hole2D"/>
            <ocx:Transformation>
                <ocx:Origin coordinates="4.5 5.0 1.0" unit="Um"/>
                <ocx:PrimaryAxis direction="1.0 0.0 0.0"/>
                <ocx:SecondaryAxis direction="0.0 1.0 0.0"/>
            </ocx:Transformation>
        </ocx:Hole2DContour>
    </ocx:CutBy>
</ocx:Plate>
<!-- VIOLATION: the placed hole outline crosses the plate's outer contour on both
     sides, so region_count returns 2 — the hole cuts the plate into disjoint regions -->
```
