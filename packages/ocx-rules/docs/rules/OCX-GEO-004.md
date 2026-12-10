# OCX-GEO-004 — Closed polylines well-formed

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-004 |
| Title | Closed polylines well-formed |
| Category | curves_surfaces |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/curves.py:polyline_closed` |
| Reviewed | no |

## Description

A `PolyLine3D` is a list of 3-D points defining consecutive linear segments.
To form a closed contour, the first position must be repeated at the end — a
segment end position must coincide with its neighbour segment's start position.
This rule verifies the closure claim: for every `PolyLine3D` whose `isClosed`
attribute equals `"true"` (case-insensitive), it collects the direct `Point3D`
children, converts each point's coordinates to millimetres using a best-effort
UnitsML unit map, and reports a finding when the Euclidean distance between the
first and the last point exceeds the configured tolerance (`tolerance_mm = 0.1`
from the rule catalogue). A `Point3D` with a `coordinates` attribute that is
not exactly three floats is itself reported as malformed, and the polyline is
then skipped. Polylines not marked closed, or with fewer than two parsed
points, are not checked.

## Check logic (pseudo code)

```
# params from TOML: tolerance_mm = 0.1
# helper _floats_of(raw): whitespace-split + float(); None on parse failure
# helper _unit_scales_mm(idx): map UnitsML Unit xml:id → mm scale, built from
#   //unitsml:Unit whose first .//unitsml:EnumeratedRootUnit has unit="meter";
#   scale = _PREFIX_TO_MM[prefix] with
#   {"": 1000.0, "m": 1.0, "c": 10.0, "d": 100.0, "k": 1_000_000.0}

tol    = float(params.get("tolerance_mm", 0.1))        # 0.1 mm
scales = _unit_scales_mm(xml_index)

for pl in xpath("//ocx:PolyLine3D"):
    if lowercase(pl.get("isClosed") or "") != "true":
        continue                                        # only closed polylines
    points = []
    for p in pl.xpath("./ocx:Point3D"):                 # direct children only
        coords = _floats_of(p.get("coordinates"))
        if coords is None or len(coords) != 3:
            FINDING "<PolyLine3D> has a Point3D with malformed coordinates"
            mark malformed; stop collecting points
        scale = scales.get(p.get("unit"), 1.0)          # default 1.0 if unknown
        points.append([c * scale for c in coords])      # now in mm
    if malformed or len(points) < 2:
        continue
    gap = euclidean_distance(points[0], points[-1])     # math.dist, in mm
    if gap > tol:
        FINDING "<PolyLine3D> is marked closed but first and last points
                 are {gap:.3f} mm apart (tolerance 0.1 mm)"
```

## Flow

```mermaid
flowchart TD
    A["Collect PolyLine3D elements"] --> B{"isClosed equals true?"}
    B -->|no| S["skip — open polylines not checked"]
    B -->|yes| C["parse direct Point3D children, scale coordinates to mm"]
    C --> D{"any Point3D with malformed coordinates?"}
    D -->|yes| F1["emit finding: malformed coordinates, skip polyline"]
    D -->|no| E{"fewer than 2 points?"}
    E -->|yes| S2[skip]
    E -->|no| G["gap = distance of first to last point in mm"]
    G --> H{"gap > 0.1 mm?"}
    H -->|yes| F2["emit finding: marked closed but endpoints apart"]
    H -->|no| P[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/polyline3d.3docx (trimmed) -->
<!-- no isClosed="true" attribute → the closure check does not apply; an open
     polyline passes. (A closed polyline must additionally repeat its first
     Point3D coordinates at the end within 0.1 mm.) -->
<ocx:PolyLine3D id="nplcid9482" ocx:GUIDRef="82920fd6-b006-4b7b-901a-cce6aeaa4826" is2D="false">
    <ocx:CurveLength numericvalue="5.42405" unit="Um"/>
    <!-- the rule reads the coordinates and unit of each direct Point3D child -->
    <ocx:Point3D coordinates="90.41993 -11.03564 1.8" unit="Um"/>
    <ocx:Point3D coordinates="90.3089 -11.05473 1.8" unit="Um"/>
    <ocx:Point3D coordinates="90.22 -11.07 1.8" unit="Um"/>
</ocx:PolyLine3D>
```

### Violating

```xml
<ocx:PolyLine3D id="nplcid9482" ocx:GUIDRef="82920fd6-b006-4b7b-901a-cce6aeaa4826" is2D="false" isClosed="true">
    <ocx:CurveLength numericvalue="5.42405" unit="Um"/>
    <ocx:Point3D coordinates="90.41993 -11.03564 1.8" unit="Um"/>
    <ocx:Point3D coordinates="90.3089 -11.05473 1.8" unit="Um"/>
    <ocx:Point3D coordinates="90.22 -11.07 1.8" unit="Um"/>
</ocx:PolyLine3D>
<!-- VIOLATION: isClosed="true" but the first point is not repeated at the end —
     first and last points are ~202.9 mm apart, far above the 0.1 mm tolerance -->
```
