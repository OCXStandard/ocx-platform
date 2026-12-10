# OCX-PROP-003 — Profile parameters close

| Field | Value |
|---|---|
| Rule ID | OCX-PROP-003 |
| Title | Profile parameters close |
| Category | properties |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/properties.py:profile_closed_section` |
| Reviewed | no |

## Description

Profile parameters (e.g. bulb flat) must reproduce a closed cross-section
contour. Importing systems that lack a catalogue must regenerate the 2D
section shape from the declared parameters alone, so — as the bulb-flat best
practice puts it — the net result of reconstructing the contour "should be a
set of lines that form a closed contour". This check builds a 2D profile
polygon for every section in the vessel's catalogue from its declared
parametric dimensions (`Height`, `Width`, `WebThickness`, `FlangeThickness`,
`FlangeWidth`, `LegLength`/`LegThickness`, `Diameter`, … depending on the
section type) using `ocx_geometry.sections_2d.section_polygon`, and then
validates the resulting ring with `ocx_geometry.topology2d.polygon_ok`
(Shapely: the ring must have at least 3 vertices, be a valid simple polygon
and enclose a strictly positive area). Sections whose profile cannot even be
built — unsupported section type, or a required dimension missing — are
skipped (lean-pass), not flagged. Only a built profile that fails polygon
validation produces an error finding, with Shapely's `explain_validity`
reason embedded in the message.

## Check logic (pseudo code)

```
profile_closed_section(context, params):      # no TOML params
    geo = context.geometry                    # GeometryContext
    for (sid, section) in context.vessel.sections:
        try:
            # ocx_geometry.sections_2d.section_polygon(section, geo.length):
            # dispatch on the IR section type; q = geo.length.qty resolves
            # each dimension Quantity to metres; returns None when any
            # required dimension is missing or the type is unknown.
            #   FlatBar:  rect(-w/2, w/2, 0, h)            needs h, w
            #   TSection: 8-point T outline                needs h, w, tw, tf
            #   LSection [+overshoot variants]: 6-point L  needs h, w, tw, tf
            #   BulbFlat: bulb_h = min(0.2 * h, h)         needs h, tw, flange_width
            #             6-point outline with flange knuckle at h - 0.4 * bulb_h
            #   Angle:    6-point outline                  needs leg_length, leg_thickness
            #   USection / ISection / ZSection: outlines   need h, w, tw, tf
            #   Tube / Round: 16-segment circle            need diameter
            #   Square:   rect(-h/2, h/2, 0, h)            needs h
            poly = section_polygon(section, geo.length)
        except any exception:                  skip section  # lean-pass
        if poly is None:                       skip section  # unbuildable
        # ocx_geometry.topology2d.polygon_ok(poly):
        #   returns None when Polygon(poly) is_valid and area > 0.0
        #   "fewer than 3 vertices" when len < 3
        #   shapely explain_validity(poly) for invalid/zero-area rings
        #   "unconstructible ring" for NaNs / wrong-shaped arrays
        reason = polygon_ok(poly)
        if reason is not None:
            emit Finding("Section profile is not a closed valid polygon:
                          <reason>", element_id=sid, guid=section.guidref)
```

GeometryContext services called: `length` (the shared `LengthResolver`, whose
`qty` converts each declared dimension to metres). No 3D surface or curve
evaluation is involved — the profile is validated purely in 2D.

## Flow

```mermaid
flowchart TD
    A[for each section in vessel catalogue] --> B["build 2D profile via section_polygon"]
    B --> C{build raised exception or returned None?}
    C -->|yes| S["skip section (lean-pass)"]
    C -->|no| D["validate ring with polygon_ok (shapely)"]
    D --> E{"valid simple polygon with area > 0?"}
    E -->|yes| P[PASS]
    E -->|no| F["emit error finding with shapely reason"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/barsection.3docx (trimmed) -->
<ocx:BarSection xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
                id="nplcid44" name="FL200x10"
                ocx:GUIDRef="2adf87a0-cdd7-4559-b777-de7d431f9000">
    <ocx:FlatBar>
        <!-- Height and Width are the required flat-bar parameters;
             they yield rect(-0.005, 0.005, 0, 0.2): a closed rectangle
             with positive area -> polygon_ok passes -->
        <ocx:Height numericvalue="0.2" unit="Um"/>
        <ocx:Width numericvalue="0.01" unit="Um"/>
    </ocx:FlatBar>
</ocx:BarSection>
```

A T-bar section carries four parameters, all of which are needed to build the
closed 8-point T outline:

```xml
<!-- Source: tests/data/ocx_320_stubs/tbar.3docx (trimmed) -->
<ocx:TBar xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd">
    <!-- all four dimensions inspected by section_polygon for a TSection -->
    <ocx:Height numericvalue="0.2" unit="Um"/>
    <ocx:Width numericvalue="0.08" unit="Um"/>
    <ocx:WebThickness numericvalue="0.01" unit="Um"/>
    <ocx:FlangeThickness numericvalue="0.015" unit="Um"/>
</ocx:TBar>
```

### Violating

```xml
<ocx:BarSection xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
                id="nplcid44" name="FL200x10"
                ocx:GUIDRef="2adf87a0-cdd7-4559-b777-de7d431f9000">
    <ocx:FlatBar>
        <ocx:Height numericvalue="0.2" unit="Um"/>
        <ocx:Width numericvalue="0.0" unit="Um"/>
    </ocx:FlatBar>
</ocx:BarSection>
<!-- VIOLATION: Width 0.0 collapses the profile to rect(0, 0, 0, 0.2), a
     zero-area degenerate ring -> polygon_ok rejects it and the check emits
     "Section profile is not a closed valid polygon" -->
```
