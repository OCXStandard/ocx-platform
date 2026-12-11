# OCX-TOP-008 — Surface normals and boundaries consistent

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-008 |
| Title | Surface normals and boundaries consistent |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:surface_normals_and_boundaries` |
| Reviewed | no |

## Description

A `SurfaceCollection` represents a complex shape such as the hull as a set of
NURBS/plane patches. All member normals must point in the same general sense
(all "inward" or all "outward"); a member whose orientation is reversed
relative to its neighbours breaks downstream offsetting, trimming and
meshing. Simply comparing normal vectors is not enough — at a sharp knuckle
two correctly-oriented faces can have normals almost opposite each other, so
knuckles must be permitted. The implemented check therefore compares
*handedness*: at sampled stations along each shared boundary between two
adjacent members it evaluates each surface's normal and an in-plane probe
direction toward that face's interior, and forms the scalar triple product
`(tangent x probe) . normal` for both faces. Because the probes point into
opposite sides of the shared edge, consistently oriented faces give
*opposite* signs regardless of knuckle angle; a same-sign product indicates
reversed orientation, and a strict majority of same-sign samples across the
shared edge flags the pair (ties pass). Adjacency is
detected via symmetric boundary-to-boundary proximity with an internal
tolerance of 0.001 m (`_ADJACENCY_TOL_M`). The rule declares no TOML
parameters; all tolerances are module constants.

## Check logic (pseudo code)

```
_ADJACENCY_TOL_M   = 0.001   # boundary proximity making two members adjacent
_MAX_SHARED_SAMPLES = 5      # normal evaluations per adjacent pair
_MAX_CLOSE_POINTS  = 400     # dedup workload cap for the close-point set

for each (cid, collection) in context.vessel.surface_collections:
    members = []
    for surf in collection.surfaces:
        boundary = GeometryContext.sample(surf.geometry.face_boundary_curve)
        param    = GeometryContext.surface_param(surf.geometry)
        skip member if param is None or boundary is None or len < 2
        members.append((surf, param, bnd, bnd.mean, bnd.min, bnd.max))
    if len(members) < 2: skip collection

    for each unordered member pair (A, B):
        # AABB prefilter: boxes farther apart than 0.001 m cannot share
        if any(lo_A - hi_B > 0.001) or any(lo_B - hi_A > 0.001): continue

        # symmetric point-to-segment proximity (covers T-configurations):
        d_AB = points_polyline_distances(bnd_A, bnd_B)
        d_BA = points_polyline_distances(bnd_B, bnd_A)
        close = points with distance <= 0.001 m, sorted by distance
        if close is empty: continue                       # not adjacent
        if len(close) > 400: thin with an even stride

        # dedup close points to > 0.001 m apart; need >= 2 (else point
        # contact only -> skip pair)
        uniq = deduplicated close points
        # order points by nearest-neighbour chain seeded at the extreme
        # projection onto the bounding-box diagonal (robust on curved edges)
        arr = chain-ordered uniq
        stations = midpoints + unit tangents of consecutive distinct points
        if len(stations) > 5: pick 5 evenly spread (np.linspace indices)

        votes = []; angles = []
        for (p, t) in stations:
            # _normal_at(param, p): uv = param.inverse(p);
            # du, dv = param.first_derivs(uv); n = normalize(cross(du, dv))
            # (None when |n| < 1e-12 or non-finite)
            na = _normal_at(param_A, p); nb = _normal_at(param_B, p)
            # _probe_into(p, centroid, n): centroid - p projected into the
            # tangent plane of n, normalized (None when |d| < 1e-9)
            da = _probe_into(p, centroid_A, na)
            db = _probe_into(p, centroid_B, nb)
            skip sample if any of na/nb/da/db is None
            sa = cross(t, da) . na
            sb = cross(t, db) . nb
            if |sa| < 1e-3 or |sb| < 1e-3: skip (degenerate handedness)
            # probes point into opposite sides of the shared edge, so
            # consistent orientation gives OPPOSITE signs; same-sign
            # (sa * sb > 0) is a flipped/inconsistent vote
            votes.append(sa * sb > 0)
            angles.append(angle between na and nb in degrees)

        if no votes: skip pair
        flipped = count of True votes                 # sum(votes)
        if flipped > len(votes) - flipped:            # strict majority; ties pass
            FINDING "Surface orientation reverses across the shared
                     boundary with member {B.id} in collection {cid}
                     (normals {median(angles):.1f} deg apart)"
                    (element_id=A.id, guid=A.guidref)
```

## Flow

```mermaid
flowchart TD
    A[For each SurfaceCollection] --> B["Build members: surface_param + sampled FaceBoundaryCurve"]
    B --> C{At least 2 buildable members?}
    C -->|no| D[Skip collection]
    C -->|yes| E[For each member pair]
    E --> F{"AABB boxes within 0.001 m?"}
    F -->|no| G[Not adjacent — next pair]
    F -->|yes| H["Find boundary points within 0.001 m (both directions)"]
    H --> I{">= 2 distinct shared points?"}
    I -->|no| G
    I -->|yes| J["Chain points, take up to 5 midpoint stations"]
    J --> K["Per station: normals via _normal_at, probes via _probe_into, handedness sign cross(t,probe).n"]
    K --> L{"Strict majority of same-sign samples sa*sb > 0?"}
    L -->|yes| M[Emit finding: orientation reverses]
    L -->|no| N[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/surfacecollection.3docx / nurbssurface.3docx / normal.3docx (trimmed) -->
<ocx:SurfaceCollection id="hullgroup2001_layer-01" ocx:GUIDRef="CE1A744A-219D-00C4-42BA-5E016C882DD7">
    <ocx:NURBSSurface id="hullgroup2001_layer-01patch0">
        <!-- shared boundary with the adjacent patch: adjacency is detected
             from sampled FaceBoundaryCurve proximity (0.001 m) -->
        <ocx:FaceBoundaryCurve isUVspace="false">
            <ocx:CompositeCurve3D id="hullgroup2001_layer-01patch0bounds0composite" is2D="false">
                <ocx:NURBS3D id="hullgroup2001_layer-01patch0bounds0compositenurbs1" is2D="false">
                    <ocx:NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="true"/>
                    <ocx:KnotVector value="0.0 0.0 9000.0 9000.0"/>
                    <ocx:ControlPtList>
                        <ocx:ControlPoint coordinates="9.0 10.0 12.0" unit="uMeter" weight="1.0"/>
                        <ocx:ControlPoint coordinates="0.0 10.0 12.0" unit="uMeter" weight="1.0"/>
                    </ocx:ControlPtList>
                </ocx:NURBS3D>
                <!-- ... remaining boundary segments trimmed ... -->
            </ocx:CompositeCurve3D>
        </ocx:FaceBoundaryCurve>
        <ocx:PointOnSurface coordinates="5.0 10.0 10.6" unit="uMeter"/>
        <!-- declared normal consistent with the surface parametrization;
             the check derives the normal from cross(dS/du, dS/dv) -->
        <ocx:Normal direction="0.0 -1.0 0.0"/>
        <ocx:U_NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="true"/>
        <ocx:UknotVector value="0.0 0.0 2800.0 2800.0"/>
        <ocx:V_NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="true"/>
        <ocx:VknotVector value="0.0 0.0 10000.0 10000.0"/>
        <ocx:ControlPtList>
            <ocx:ControlPoint coordinates="10.0 10.0 12.0" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="0.0 10.0 12.0" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="10.0 10.0 9.2" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="0.0 10.0 9.2" unit="uMeter" weight="1.0"/>
        </ocx:ControlPtList>
    </ocx:NURBSSurface>
    <!-- ... adjacent patches with the same orientation sense (trimmed) ... -->
</ocx:SurfaceCollection>
```

### Violating

```xml
<ocx:SurfaceCollection id="hullgroup2001_layer-01" ocx:GUIDRef="CE1A744A-219D-00C4-42BA-5E016C882DD7">
    <ocx:NURBSSurface id="hullgroup2001_layer-01patch0">
        <ocx:FaceBoundaryCurve isUVspace="false">
            <!-- same shared boundary as above (trimmed) -->
        </ocx:FaceBoundaryCurve>
        <ocx:PointOnSurface coordinates="5.0 10.0 10.6" unit="uMeter"/>
        <ocx:Normal direction="0.0 -1.0 0.0"/>
        <ocx:U_NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="true"/>
        <ocx:UknotVector value="0.0 0.0 2800.0 2800.0"/>
        <ocx:V_NURBSproperties degree="1" numCtrlPts="2" numKnots="4" form="Open" isRational="true"/>
        <ocx:VknotVector value="0.0 0.0 10000.0 10000.0"/>
        <ocx:ControlPtList>
            <ocx:ControlPoint coordinates="10.0 10.0 9.2" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="0.0 10.0 9.2" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="10.0 10.0 12.0" unit="uMeter" weight="1.0"/>
            <ocx:ControlPoint coordinates="0.0 10.0 12.0" unit="uMeter" weight="1.0"/>
        </ocx:ControlPtList>
    </ocx:NURBSSurface>
    <!-- ... adjacent patches keep the original orientation (trimmed) ... -->
</ocx:SurfaceCollection>
<!-- VIOLATION: the control-point rows of this patch are swapped, reversing its
     V direction and hence its parametric normal relative to its neighbours —
     the handedness products sa*sb turn same-sign at the shared boundary, and a
     strict majority of same-sign samples emits the finding -->
```
