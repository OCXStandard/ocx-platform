# OCX-ID-004 — Geometry objects carry a local id

| Field | Value |
|---|---|
| Rule ID | OCX-ID-004 |
| Title | Geometry objects carry a local id |
| Category | identity |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `packs/best_practice/checks/identity.py:idbase_has_id` |
| Reviewed | no |

## Description

"Geometry" elements in the OCX schema (curves and surfaces) are derived from
the abstract `IDBase` element. Unlike EntityBase-derived structural objects
they are not required to carry a GUID, but they must carry a local `id` that
is unique within the exchange document, so that other elements can refer to
them (e.g. an `UnboundedSurfaceRef` pointing at a `Surface` by `localRef`).
This rule scans every element in the document whose local name is on a fixed
list of IDBase-derived geometry tags (NURBS3D, NURBSSurface, PolyLine3D,
Line3D, CircumArc3D, Circle3D, Ellipse3D, CompositeCurve3D, Plane3D,
Cylinder3D, Cone3D, Sphere3D, ExtrudedSurface, Surface, SurfaceCollection)
and reports an error finding for each one whose `id` attribute is absent or
empty. The optional `name` attribute is not considered — a name never
substitutes for an identifier.

## Check logic (pseudo code)

```
GEOMETRY_TAGS = { "NURBS3D", "NURBSSurface", "PolyLine3D", "Line3D",
                  "CircumArc3D", "Circle3D", "Ellipse3D", "CompositeCurve3D",
                  "Plane3D", "Cylinder3D", "Cone3D", "Sphere3D",
                  "ExtrudedSurface", "Surface", "SurfaceCollection" }

findings = []

# helper _tagged_elements(context):
#   iterate every element under xml_index.root (document order);
#   yield (localname(el.tag), el), skipping comments/PIs (localname == "")
for (tag, el) in _tagged_elements(context):
    if tag in GEOMETRY_TAGS and not el.get("id"):      # absent OR empty id
        findings.append(Finding(
            message  = "<{tag}> at line {el.sourceline} is missing a local id",
            location = el.sourceline))

return findings        # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A[Iterate all elements in document] --> B{localname in GEOMETRY_TAGS?}
    B -->|no| A
    B -->|yes| C{id attribute present and non-empty?}
    C -->|yes| A
    C -->|no| D["emit error finding (tag, line)"]
    D --> A
    A --> E{any findings?}
    E -->|no| F[PASS]
    E -->|yes| G[FAIL with findings]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/line3d.3docx (trimmed) -->
<ocx:Line3D xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
            id="nplcid18" is2D="false">
    <!-- ^ Line3D is IDBase-derived geometry: local id is present (no GUID required) -->
    <ocx:CurveLength numericvalue="13.3275751" unit="Um"/>
    <ocx:StartPoint coordinates="-2.0 -9.4083915 0.0" unit="Um"/>
    <ocx:EndPoint coordinates="-2.0 3.9191836 0.0" unit="Um"/>
</ocx:Line3D>
```

### Violating

```xml
<ocx:Line3D xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
            is2D="false">
    <!-- VIOLATION: <Line3D> is an IDBase-derived geometry object but has no id attribute -->
    <ocx:CurveLength numericvalue="13.3275751" unit="Um"/>
    <ocx:StartPoint coordinates="-2.0 -9.4083915 0.0" unit="Um"/>
    <ocx:EndPoint coordinates="-2.0 3.9191836 0.0" unit="Um"/>
</ocx:Line3D>
```
