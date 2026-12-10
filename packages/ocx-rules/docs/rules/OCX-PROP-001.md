# OCX-PROP-001 — Plate weight consistent

| Field | Value |
|---|---|
| Rule ID | OCX-PROP-001 |
| Title | Plate weight consistent |
| Category | properties |
| Severity | warning |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/properties.py:plate_weight_consistent` |
| Reviewed | no |

## Description

Plate weight must equal surface area × thickness × material density within
tolerance, after all cuts and splits. The OCX Interoperability Forum uses
weight and centre of gravity as the key *explicit* statistics for validating
an exchange: for a plate's declared weight to be correct, many *implicit*
properties must have been processed correctly — the material catalogue lookup,
the plate's outer-contour geometry on the panel support surface, and the holes
cut out of the plate. This check independently recomputes the plate's dry
weight from its geometry (net area after subtracting placed hole outlines),
its declared thickness and the referenced material's density, and compares the
result against the declared moulded (or physical) dry weight. A relative
deviation above the configured tolerance (`relative_tolerance = 0.02`, i.e.
2 %) raises a warning finding. The check follows a lean-pass policy: any plate
for which a required input (declared weight, thickness, material density,
owning panel, buildable panel surface, sampleable outer contour) is missing or
degenerate is silently skipped with a debug log, never flagged.

## Check logic (pseudo code)

```
plate_weight_consistent(context, params):
    tol = params.relative_tolerance            # TOML: 0.02
    geo = context.geometry                     # GeometryContext
    for (pid, plate) in context.vessel.plates:
        # helper _declared_weight_kg: moulded dry weight first,
        # physical dry weight as fallback, converted to SI kg
        declared = geo.to_si(plate.mass_properties.moulded_dry_weight
                             or plate.mass_properties.physical_dry_weight)
        if declared is None or declared <= 0.0:        skip plate
        thickness = geo.length.qty(plate.thickness)    # metres
        if thickness is None:                          skip plate
        material = vessel.materials[plate.material_ref.local_ref]
        density  = geo.to_si(material.density)         # kg/m^3
        if density is None:                            skip plate
        panel = vessel.panels[plate.parent_ref.id]     # ParentKind.PANEL only
        if panel is None:                              skip plate
        # GeometryContext services: panel_surface + surface_param
        param = geo.surface_param(geo.panel_surface(panel))
        if param is None:                              skip plate
        if param.periodic_u:                           skip plate  # ambiguous UV
        # GeometryContext service: sample (curve -> polyline, tol 0.001 m)
        outline = geo.sample(plate.outer_contour)
        if outline is None or len(outline) < 3:        skip plate
        # helper _placed_hole_outlines (shared with topology checks):
        #   catalogue holes -> parametric/sampled profile mapped through the
        #   placement frame; inline CutBy contours sampled directly;
        #   unplaceable holes are counted and ignored in the area
        (holes_3d, skipped) = _placed_hole_outlines(
            context, plate.cut_by_holes, plate.cut_by_contours)
        try:
            # helper _open_uv: drop a repeated closing point when
            # |first - last| < 1e-12 (surface_area wants open rings)
            outline_uv = _open_uv(param.inverse(outline))
            holes_uv   = [_open_uv(param.inverse(h)) for h in holes_3d]
            area = surface_area(param, outline_uv, holes_uv)   # ocx_geometry.measure
        except any exception:                          skip plate
        if area is not finite or area <= 0.0:          skip plate
        computed = area * thickness * density
        if abs(computed - declared) / declared > tol:  # tol = 0.02
            emit Finding("Plate declared dry weight ... deviates from
                          computed area x thickness x density by more
                          than 2%", element_id=pid, guid=plate.guidref)
```

GeometryContext services called: `to_si`, `length.qty` (via `LengthResolver`),
`panel_surface`, `surface_param`, `sample`. Area integration uses
`ocx_geometry.measure.surface_area` on the UV-space outline/holes obtained via
`SurfaceParam.inverse`.

## Flow

```mermaid
flowchart TD
    A[for each plate in vessel] --> B{declared dry weight > 0?}
    B -->|no| S[skip plate]
    B -->|yes| C{thickness and material density resolved?}
    C -->|no| S
    C -->|yes| D{owning panel with buildable non-periodic surface?}
    D -->|no| S
    D -->|yes| E[sample outer contour and place hole outlines]
    E --> F{outline sampleable and UV area finite and positive?}
    F -->|no| S
    F -->|yes| G["computed = area x thickness x density"]
    G --> H{"|computed - declared| / declared > 0.02?"}
    H -->|yes| I[emit warning finding]
    H -->|no| P[PASS]
```

## Example

> ⚠ note: the stubs carry the inputs the rule reads (MassProperties,
> PlateMaterial/Thickness, OuterContour); the referenced `Material`
> definition (`localRef="nplcid21"`, density 2700 kg/m³ aluminium) and the
> owning `Panel` surface live elsewhere in the full model and are not part of
> the `plate.3docx` stub.

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/plate.3docx (trimmed) -->
<ocx:Plate xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid22" name="Aluminum-5mm"
           ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <ocx:MassProperties>
        <!-- declared dry weight compared against area x thickness x density:
             165.599896 m2 x 0.005 m x 2700 kg/m3 = 2235.60 kg  ✓ within 2 % -->
        <ocx:MouldedDryWeight numericvalue="2235.5985955" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="4.5 6.9391348 4.148657" unit="Um"/>
    </ocx:MassProperties>
    <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
    <ocx:OuterContour>
        <!-- sampled and inverse-mapped onto the panel surface to compute the area -->
        <ocx:Line3D id="nplcid25" is2D="false">
            <ocx:CurveLength numericvalue="9.0" unit="Um"/>
            <ocx:StartPoint coordinates="9.0 10.0 12.0" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 10.0 12.0" unit="Um"/>
        </ocx:Line3D>
        <!-- ... remaining contour segments trimmed ... -->
    </ocx:OuterContour>
    <ocx:PlateMaterial localRef="nplcid21"
                       ocx:GUIDRef="1ec84366-868e-4b93-9c6a-4f36709eeaee"
                       ocx:refType="ocx:Material">
        <!-- thickness factor of the weight computation -->
        <ocx:Thickness numericvalue="0.005" unit="Um"/>
    </ocx:PlateMaterial>
</ocx:Plate>
```

### Violating

```xml
<ocx:Plate xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid22" name="Aluminum-5mm"
           ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="1800.0" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="4.5 6.9391348 4.148657" unit="Um"/>
    </ocx:MassProperties>
    <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
    <ocx:OuterContour>
        <ocx:Line3D id="nplcid25" is2D="false">
            <ocx:CurveLength numericvalue="9.0" unit="Um"/>
            <ocx:StartPoint coordinates="9.0 10.0 12.0" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 10.0 12.0" unit="Um"/>
        </ocx:Line3D>
        <!-- ... remaining contour segments trimmed ... -->
    </ocx:OuterContour>
    <ocx:PlateMaterial localRef="nplcid21"
                       ocx:GUIDRef="1ec84366-868e-4b93-9c6a-4f36709eeaee"
                       ocx:refType="ocx:Material">
        <ocx:Thickness numericvalue="0.005" unit="Um"/>
    </ocx:PlateMaterial>
</ocx:Plate>
<!-- VIOLATION: declared dry weight 1800 kg deviates from the computed
     area x thickness x density = 2235.60 kg by ~19.5 %, far above the 2 % tolerance -->
```
