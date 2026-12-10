# OCX-TOP-006 — Compartment boundaries closed

**Status: deferred — stub implementation**

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-006 |
| Title | Compartment boundaries closed |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/geometry_stubs.py:compartment_closure` (stub) |
| Reviewed | no |

## Description

A `Compartment` is a closed space of the vessel capacity plan defined by
enclosing `CompartmentFace` geometries, while a `PhysicalSpace` is bounded by
`CellBoundary` references to structural objects (panels, grids). For either
representation to be valid, the `FaceBoundaryCurve` of every compartment face
must be a fully closed curve, every `ContourBound` must be a fully closed
curve, and the set of `CellBoundary` objects of a cell must form a closed
geometric volume. This rule is declared in the catalogue with
`tolerance_mm = 1.0`, but the check is currently a **deferred stub**: it
raises `CheckNotImplemented`, so the rule reports as not-implemented and
produces no findings.

## Check logic (pseudo code)

```
# ACTUAL stub behaviour (geometry_stubs.py):
# compartment_closure = _stub("CompartmentFace/ContourBound curves closed; "
#                             "CellBoundary forms a closed volume")

def compartment_closure(context, params):
    raise CheckNotImplemented(
        "CompartmentFace/ContourBound curves closed; "
        "CellBoundary forms a closed volume")
# -> the rule engine records the rule as NOT IMPLEMENTED / skipped;
#    no compartment is inspected, no Finding is ever emitted.
```

### Intended logic (not yet implemented)

Per the TOML description and the compartment source wiki page, the eventual
check should:

- For every `Compartment`, verify that each `CompartmentFace`'s
  `FaceBoundaryCurve` forms a fully closed curve (closure gap within the
  configured `tolerance_mm = 1.0`), so the unbounded face surface can be
  trimmed to a finite face.
- Verify that each `ContourBound` on boundary references defines a fully
  closed curve.
- For every `PhysicalSpace` cell, verify that the set of `CellBoundary`
  objects (panels, grids, …) encloses a closed geometric volume with no gaps
  between adjacent boundary faces.

## Flow

```mermaid
flowchart TD
    A[Rule OCX-TOP-006 invoked] --> B["compartment_closure stub"]
    B --> C[raise CheckNotImplemented]
    C --> D["Rule reported as deferred / not implemented — no findings"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/compartmentface.3docx (trimmed) -->
<ocx:CompartmentFace id="id_7833_f1" ocx:GUIDRef="14c7456d-940e-5de7-3497-7729fc914000">
    <ocx:UnboundedGeometry>
        <ocx:UnboundedGridRef localRef="FR0" ocx:refType="ocx:ReferencePlane"/>
    </ocx:UnboundedGeometry>
    <!-- the FaceBoundaryCurve must be a fully closed curve -->
    <ocx:FaceBoundaryCurve isUVspace="false">
        <ocx:CompositeCurve3D id="id_7833_f1_bc" is2D="false">
            <ocx:NURBS3D id="nurbs_42" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 0.0 1.5" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 5.16 1.5" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <ocx:NURBS3D id="nurbs_43" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 5.16 1.5" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 5.16 0.0" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <ocx:NURBS3D id="nurbs_44" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 5.16 0.0" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 0.0 0.0" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <ocx:NURBS3D id="nurbs_45" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 0.0 0.0" unit="Um" weight="1.0"/>
                    <!-- last segment returns to the first point (0, 0, 1.5):
                         the boundary curve closes -->
                    <ocx:ControlPoint coordinates="0.0 0.0 1.5" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
        </ocx:CompositeCurve3D>
    </ocx:FaceBoundaryCurve>
</ocx:CompartmentFace>
```

### Violating

```xml
<ocx:CompartmentFace id="id_7833_f1" ocx:GUIDRef="14c7456d-940e-5de7-3497-7729fc914000">
    <ocx:UnboundedGeometry>
        <ocx:UnboundedGridRef localRef="FR0" ocx:refType="ocx:ReferencePlane"/>
    </ocx:UnboundedGeometry>
    <ocx:FaceBoundaryCurve isUVspace="false">
        <ocx:CompositeCurve3D id="id_7833_f1_bc" is2D="false">
            <ocx:NURBS3D id="nurbs_42" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 0.0 1.5" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 5.16 1.5" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <ocx:NURBS3D id="nurbs_43" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 5.16 1.5" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 5.16 0.0" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
            <ocx:NURBS3D id="nurbs_44" is2D="false">
                <ocx:ControlPtList>
                    <ocx:ControlPoint coordinates="0.0 5.16 0.0" unit="Um" weight="1.0"/>
                    <ocx:ControlPoint coordinates="0.0 0.0 0.0" unit="Um" weight="1.0"/>
                </ocx:ControlPtList>
            </ocx:NURBS3D>
        </ocx:CompositeCurve3D>
    </ocx:FaceBoundaryCurve>
</ocx:CompartmentFace>
<!-- VIOLATION: the closing segment (nurbs_45) is missing, so the FaceBoundaryCurve
     ends at (0, 0, 0) and never returns to its start (0, 0, 1.5) — the compartment
     face boundary is not a fully closed curve -->
```

> ⚠ note: because the check is a deferred stub, neither example currently
> produces a finding — the violating fragment shows what the intended logic
> would flag.
