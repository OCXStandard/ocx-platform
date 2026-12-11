# OCX-GEO-005 — Catalogue hole contours planar and centered

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-005 |
| Title | Catalogue hole contours planar and centered |
| Category | curves_surfaces |
| Severity | warning |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/curves.py:catalogue_holes_planar` |
| Reviewed | no |

## Description

The `HoleShapeCatalogue` defines reusable hole shapes in a 2-dimensional local
uv space; each shape is later instantiated in the 3-D model through a
`Transformation`. Parametric shapes (`ParametricCircle`, `SymmetricalHole`,
`RectangularHole`, …) are inherently 2-D, but free-form `Contour` geometry is
not restricted — the best practice strongly recommends defining it as
two-dimensional by setting the Z component to zero, so the shape can be freely
reused in any orientation. This rule scans every element inside a
`HoleShapeCatalogue` that carries a `coordinates` attribute (contour line/arc
start, intermediate, and end points), converts the Z component to millimetres
using a best-effort UnitsML unit map, and emits a warning when |Z| exceeds the
configured tolerance (`tolerance_mm = 0.1`).

A second pass verifies **centering**: for every `Hole2D` entry with an
explicit contour, the XY bounding-box centre of all its coordinate points is
computed (unit-scaled to mm); if the centre deviates from the catalogue origin
by more than `center_tolerance_mm = 1.0` in X or Y, one warning is emitted per
hole. Purely parametric shapes (`ParametricCircle`, `RectangularHole`,
`SymmetricalHole`, …) carry no coordinate points and are centered by
construction, so they are skipped.

## Check logic (pseudo code)

```
# params from TOML: tolerance_mm = 0.1, center_tolerance_mm = 1.0
# helper _floats_of(raw): whitespace-split + float(); None on parse failure
# helper _unit_scales_mm(idx): map UnitsML Unit xml:id → mm scale, built from
#   //unitsml:Unit whose first .//unitsml:EnumeratedRootUnit has unit="meter";
#   scale = _PREFIX_TO_MM[prefix] with
#   {"": 1000.0, "m": 1.0, "c": 10.0, "d": 100.0, "k": 1_000_000.0}

tol        = float(params.get("tolerance_mm", 0.1))         # 0.1 mm
center_tol = float(params.get("center_tolerance_mm", 1.0))  # 1.0 mm
scales     = _unit_scales_mm(xml_index)

# pass 1 — planarity (per point)
for point in xpath("//ocx:HoleShapeCatalogue//*[@coordinates]"):
    coords = _floats_of(point.get("coordinates"))
    if coords is None or len(coords) != 3:
        continue                                        # silently skipped
    z_mm = coords[2] * scales.get(point.get("unit"), 1.0)
    if abs(z_mm) > tol:
        WARNING "catalogue hole point at line L has Z = {z_mm:.3f} mm;
                 contours must be planar (Z = 0)"

# pass 2 — centering (per Hole2D)
for hole in xpath("//ocx:HoleShapeCatalogue//ocx:Hole2D"):
    xs, ys = XY of all descendant @coordinates points, unit-scaled to mm
    if no points: continue      # purely parametric — centered by construction
    cx, cy = bounding-box centre of (xs, ys)
    if max(|cx|, |cy|) > center_tol:
        WARNING "catalogue hole contour bounding-box center is (cx, cy) mm;
                 contours must be centered at the catalogue origin
                 (tolerance 1.00 mm)"   (element_id = hole.@id)
```

## Flow

```mermaid
flowchart TD
    A["Collect all descendants of HoleShapeCatalogue with a coordinates attribute"] --> B{"coordinates parse as exactly 3 floats?"}
    B -->|no| S[skip]
    B -->|yes| C["z_mm = Z component times unit scale to mm"]
    C --> D{"abs of z_mm > 0.1 mm?"}
    D -->|yes| F["emit warning finding: contour point not in Z = 0 plane"]
    D -->|no| P[PASS]
    P --> E["For each Hole2D in the catalogue"]
    F --> E
    E --> G{"Any descendant coordinate points?"}
    G -->|no| Q["skip — parametric shape, centered by construction"]
    G -->|yes| H["cx, cy = XY bounding-box centre (mm)"]
    H --> I{"max of abs cx, abs cy > 1.0 mm?"}
    I -->|yes| J["emit warning finding: contour not centered at origin"]
    I -->|no| R[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/holeshapecatalogue.3docx (trimmed) -->
<ocx:HoleShapeCatalogue id="holes1">
    <!-- parametric shapes have no coordinates attributes → not inspected -->
    <ocx:Hole2D id="nplcid47" name="D450" ocx:GUIDRef="5ce047ec-e7a5-0d1a-c02e-aeb949769b52">
        <ocx:ParametricCircle id="nplcid47_shape">
            <ocx:Diameter numericvalue="0.45" unit="Um"/>
        </ocx:ParametricCircle>
    </ocx:Hole2D>
    <ocx:Hole2D id="id_8229" name="SL_WN_A1_000 / HP300x12" ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235">
        <ocx:Contour>
            <ocx:CompositeCurve3D id="id_8229_c" is2D="false">
                <ocx:Line3D id="line_3841" is2D="false">
                    <!-- the rule checks the Z (third) component of every coordinates attribute: 0.0 → PASS -->
                    <ocx:StartPoint coordinates="-0.01 0.025 0.0" unit="Um"/>
                    <ocx:EndPoint coordinates="-0.01 0.19 0.0" unit="Um"/>
                </ocx:Line3D>
                <ocx:CircumArc3D id="arc_3840" is2D="false">
                    <ocx:StartPoint coordinates="-0.035 0.0 0.0" unit="Um"/>
                    <ocx:IntermediatePoint coordinates="-0.0276777 0.0176777 0.0" unit="Um"/>
                    <ocx:EndPoint coordinates="-0.01 0.025 0.0" unit="Um"/>
                </ocx:CircumArc3D>
                <!-- … further Line3D / CircumArc3D segments trimmed, all with Z = 0.0 … -->
            </ocx:CompositeCurve3D>
        </ocx:Contour>
    </ocx:Hole2D>
</ocx:HoleShapeCatalogue>
```

### Violating

```xml
<ocx:HoleShapeCatalogue id="holes1">
    <ocx:Hole2D id="id_8229" name="SL_WN_A1_000 / HP300x12" ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235">
        <ocx:Contour>
            <ocx:CompositeCurve3D id="id_8229_c" is2D="false">
                <ocx:Line3D id="line_3841" is2D="false">
                    <ocx:StartPoint coordinates="-0.01 0.025 0.005" unit="Um"/>
                    <ocx:EndPoint coordinates="-0.01 0.19 0.0" unit="Um"/>
                </ocx:Line3D>
            </ocx:CompositeCurve3D>
        </ocx:Contour>
    </ocx:Hole2D>
</ocx:HoleShapeCatalogue>
<!-- VIOLATION: the StartPoint has Z = 0.005 Um = 5 mm, exceeding the 0.1 mm
     tolerance — catalogue hole contours must be planar (Z = 0) -->
```

```xml
<ocx:HoleShapeCatalogue id="holes1">
    <ocx:Hole2D id="id_8230" name="OffCentreSlot">
        <ocx:Contour>
            <ocx:CompositeCurve3D id="id_8230_c" is2D="false">
                <ocx:Line3D id="line_3842" is2D="false">
                    <ocx:StartPoint coordinates="0.0 0.0 0.0" unit="Um"/>
                    <ocx:EndPoint coordinates="0.1 0.05 0.0" unit="Um"/>
                </ocx:Line3D>
                <!-- … remaining segments trimmed, all within x = 0..0.1 Um … -->
            </ocx:CompositeCurve3D>
        </ocx:Contour>
    </ocx:Hole2D>
</ocx:HoleShapeCatalogue>
<!-- VIOLATION: all points lie in x = 0..100 mm, y = 0..50 mm, so the contour's
     bounding-box centre is (50, 25) mm instead of the catalogue origin —
     exceeding the 1.0 mm center tolerance. Catalogue hole contours must be
     centered at the origin so Transformations place them correctly. -->
```
