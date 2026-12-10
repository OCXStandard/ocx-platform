# OCX-GEO-006 — Surface PointOnSurface on trimmed surface

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-006 |
| Title | Surface PointOnSurface on trimmed surface |
| Category | curves_surfaces |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/surfaces.py:surface_point_on_trimmed_surface` |
| Reviewed | no |

## Description

Every OCX surface (`Plane3D`, `Cylinder3D`, `ExtrudedSurface`, `NURBSSurface`,
…) carries a mandatory `PointOnSurface`. Receiving applications use it to pick
the relevant side/branch of the surface and as a reference point inside the
part's face, so it must lie on the surface itself and inside the trimmed region
that is actually used by the panel or plate. A point that is off the surface,
or on the surface but outside the trim, signals an inconsistent export.

The check collects the support surfaces of all panels and plates
(`UnboundedGeometry`): surfaces held inline, and surfaces reached through a
`SurfaceRef` (a `Surface`, or every member of a `SurfaceCollection`). `GridRef`
planes have no `PointOnSurface` and are not candidates. For each surface with a
`PointOnSurface`, the point is inverted onto the parametric surface and the 3-D
distance to its projection is compared with `on_surface_tolerance_mm = 1.0`.
If the point is on the surface, the check then tests it against the trim
boundary: the surface's `FaceBoundaryCurve` if present, otherwise the
`OuterContour`(s) of the single panel or plate that owns the surface inline.
Referenced (`SurfaceRef`) surfaces and inline surfaces shared by more than one
owner get no `OuterContour` fallback. The point passes when it lies inside any
boundary (tested as a polygon in the surface's uv space, seam-aware for
periodic surfaces such as cylinders) or within the tolerance of it. Surfaces
whose geometry cannot be built, whose inversion fails, or whose boundaries are
all unusable are reported as unchecked, not as findings.

## Check logic (pseudo code)

```
# params from TOML: on_surface_tolerance_mm = 1.0
tol_m = float(params.get("on_surface_tolerance_mm", 1.0)) / 1000

# _candidates(vessel): one entry per distinct surface object
owners = [(panel, panel.outer_contours) for each panel]
       + [(plate, [plate.outer_contour]) for each plate]
for owner, contours in owners:
    ug = owner.unbounded_geometry
    for s in inline surfaces of ug (ug.surfaces, else ug.surface):
        if s already a candidate: candidate.contours = None   # shared → no fallback
        else: add (s, element_id = s.id or owner.id,
                   guid = None if s.id else owner.guidref, contours)
    for (s, wrapper) in surfaces reached via ug.surface_ref
                        (Surface.geometry, or every SurfaceCollection member):
        if s already a candidate: candidate.contours = None
        else: add (s, element_id = s.id or wrapper.id,
                   guid = None if s.id else wrapper.guidref, contours = None)

for cand in candidates:
    pos = cand.surface.point_on_surface
    if pos is None: continue                                  # silently skipped
    param = geometry.surface_param(cand.surface)
    if param is None:
        UNCHECKED "no buildable surface"; continue
    p  = pos in metres
    uv = param.inverse(p); d = |param.evaluate(uv) - p|      # nan on exception
    if d not finite:
        UNCHECKED "surface inversion failed"; continue
    if d > tol_m:
        ERROR "PointOnSurface lies {d*1000:.1f} mm off the surface
               (tolerance {tol_m*1000:g} mm)"; continue

    boundaries = [surface.face_boundary_curve] if present else (cand.contours or [])
    if no boundaries: continue                                # nothing to test
    best = inf; usable = False
    for curve in boundaries:
        pts = geometry.sample(curve)
        if pts is None or len(pts) < 3: continue
        inside = _inside_uv(param, pts, uv)                   # skip curve on exception
        usable = True
        dist = 3-D distance from p to the closed polyline pts
        if inside or dist <= tol_m: PASS → next candidate
        best = min(best, dist)
    if not usable:
        UNCHECKED "unusable trim boundary"; continue
    ERROR "PointOnSurface lies outside the trimmed surface
           ({best*1000:.1f} mm from its boundary)"

# _inside_uv: map boundary points to uv with param.inverse; for periodic-u
# surfaces shift them onto the point's branch and unwrap; build a shapely
# Polygon(...).buffer(0) and test covers(point) — for periodic u also at
# u ± 2π.
```

## Flow

```mermaid
flowchart TD
    A["Collect support surfaces of panels and plates (inline + SurfaceRef)"] --> B["For each surface"]
    B --> C{"PointOnSurface present?"}
    C -->|no| S[skip]
    C -->|yes| D{"Surface buildable and point invertible?"}
    D -->|no| U["unchecked: no buildable surface / surface inversion failed"]
    D -->|yes| E{"distance to surface > tolerance?"}
    E -->|yes| F["Emit finding: PointOnSurface lies … mm off the surface"]
    E -->|no| G["Boundaries: FaceBoundaryCurve, else sole owner's OuterContour(s)"]
    G --> H{"any boundary?"}
    H -->|no| P[PASS]
    H -->|yes| I{"inside a boundary in uv, or within tolerance of it?"}
    I -->|yes| P
    I -->|no, no usable boundary| V["unchecked: unusable trim boundary"]
    I -->|no| J["Emit finding: PointOnSurface lies outside the trimmed surface"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/plane3d.3docx (trimmed);
     in a model this Plane3D sits in a Panel/Plate UnboundedGeometry -->
<ocx:Plane3D id="id_18_surf_f1">
    <!-- trim: rectangle in the plane y = 10 m, x = 0..9 m, z = 9.2..12 m -->
    <ocx:FaceBoundaryCurve isUVspace="false">
        <ocx:CompositeCurve3D id="id_18_surf_f1_fbc" is2D="false">
            <ocx:NURBS3D id="nurbs_3" is2D="false">
                <ocx:NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="false"/>
                <ocx:KnotVector value="0.0 0.0 9000.0 9000.0"/>
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 10.0 12.0" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="9.0 10.0 12.0" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <!-- … nurbs_4, nurbs_5, nurbs_6 close the rectangle via
                 (9, 10, 9.2) and (0, 10, 9.2) … -->
        </ocx:CompositeCurve3D>
    </ocx:FaceBoundaryCurve>
    <!-- y = 10 → on the plane; (x, z) = (4.5, 10.6) → inside the trim: PASS -->
    <ocx:PointOnSurface coordinates="4.5 10.0 10.6" unit="Um"/>
    <ocx:Normal direction="0.0 1.0 0.0"/>
    <ocx:UDirection direction="0.0 0.0 -1.0"/>
</ocx:Plane3D>
```

### Violating

```xml
<ocx:Plane3D id="id_18_surf_f1">
    <ocx:FaceBoundaryCurve isUVspace="false">
        <!-- … unchanged rectangle x = 0..9 m, z = 9.2..12 m in y = 10 m … -->
    </ocx:FaceBoundaryCurve>
    <!-- VIOLATION: y = 10.005 m is 5 mm off the plane y = 10 m, exceeding the
         1 mm tolerance → "PointOnSurface lies 5.0 mm off the surface
         (tolerance 1 mm)" -->
    <ocx:PointOnSurface coordinates="4.5 10.005 10.6" unit="Um"/>
    <ocx:Normal direction="0.0 1.0 0.0"/>
    <ocx:UDirection direction="0.0 0.0 -1.0"/>
</ocx:Plane3D>
```

```xml
<ocx:Plane3D id="id_18_surf_f1">
    <ocx:FaceBoundaryCurve isUVspace="false">
        <!-- … unchanged rectangle x = 0..9 m, z = 9.2..12 m in y = 10 m … -->
    </ocx:FaceBoundaryCurve>
    <!-- VIOLATION: on the plane, but x = 12 m lies 3 m beyond the trim edge
         x = 9 m → "PointOnSurface lies outside the trimmed surface
         (3000.0 mm from its boundary)" -->
    <ocx:PointOnSurface coordinates="12.0 10.0 10.6" unit="Um"/>
    <ocx:Normal direction="0.0 1.0 0.0"/>
    <ocx:UDirection direction="0.0 0.0 -1.0"/>
</ocx:Plane3D>
```
