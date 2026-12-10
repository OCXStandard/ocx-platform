# OCX-GEO-001 — NURBS control-point count

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-001 |
| Title | NURBS control-point count |
| Category | curves_surfaces |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/curves.py:nurbs_control_points` |
| Reviewed | no |

## Description

A NURBS curve is defined by its degree, a set of weighted control points, and a
knot vector. The control points must be a list of at least `degree + 1` points —
equivalently, the number of control points must be greater than or equal to the
*order* (`order = degree + 1`) of the curve. A degree-3 (cubic) NURBS therefore
needs at least 4 control points. This rule verifies that relation for every
`NURBSproperties` element (curves) and for the per-direction
`U_NURBSproperties` / `V_NURBSproperties` elements (surfaces). For curves the
actual `ControlPoint` elements inside `ControlPtList` are counted, falling back
to the declared `numCtrlPts` attribute when the list is absent; for surface
U/V directions the control-point grid cannot be counted per direction, so the
declared `numCtrlPts` is trusted. A `NURBSproperties` element without a parsable
integer `degree` attribute is itself reported as a finding.

## Check logic (pseudo code)

```
# helper _int_of(el, attr): int(el.get(attr)), or None on TypeError/ValueError
# helper _nurbs_nodes(idx): xpath
#   //ocx:NURBSproperties | //ocx:U_NURBSproperties | //ocx:V_NURBSproperties

for props in _nurbs_nodes(xml_index):
    parent  = props.getparent()
    degree  = _int_of(props, "degree")
    if degree is None:
        FINDING "<parent-tag> at line L <props-tag> has no integer 'degree'"
        continue
    if props-tag == "NURBSproperties":                       # curve
        points = parent.xpath("./ocx:ControlPtList/ocx:ControlPoint")
        count  = len(points)  or  _int_of(props, "numCtrlPts")  or  0
    else:                                                    # U_/V_NURBSproperties
        # surface direction: per-direction grid not countable → trust attribute
        count  = _int_of(props, "numCtrlPts") or 0
    if count < degree + 1:                                   # the validity relation
        FINDING "<parent-tag> has {count} control points ({props-tag});
                 a degree-{degree} NURBS needs at least {degree + 1}"
```

## Flow

```mermaid
flowchart TD
    A["Collect NURBSproperties, U_NURBSproperties, V_NURBSproperties"] --> B{"integer degree attribute?"}
    B -->|no| F1["emit finding: no integer degree"]
    B -->|yes| C{"element is NURBSproperties?"}
    C -->|yes| D["count = len of ControlPtList/ControlPoint, else numCtrlPts, else 0"]
    C -->|"no (U/V surface direction)"| E["count = numCtrlPts, else 0"]
    D --> G{"count < degree + 1?"}
    E --> G
    G -->|yes| F2["emit finding: too few control points"]
    G -->|no| H[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/nurbs3d.3docx (trimmed) -->
<ocx:NURBS3D id="nplcid56" is2D="false">
    <!-- degree = 5 → at least degree + 1 = 6 control points required -->
    <ocx:NURBSproperties degree="5" numCtrlPts="27" numKnots="33" form="Open" isRational="false"/>
    <ocx:ControlPtList>
        <!-- the rule counts these ControlPoint elements: 27 >= 6 → PASS -->
        <ocx:ControlPoint coordinates="3.0 3.9191836 0.0" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 4.2699401 0.1494217" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 4.6127324 0.3152001" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 4.9489648 0.4977459" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 5.5800095 0.8812496" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 6.1690362 1.3178502" unit="Um" weight="1.0"/>
        <!-- … 21 further ControlPoint elements (27 in total) trimmed … -->
        <ocx:ControlPoint coordinates="3.0 10.0 9.2" unit="Um" weight="1.0"/>
    </ocx:ControlPtList>
</ocx:NURBS3D>
```

### Violating

```xml
<ocx:NURBS3D id="nplcid56" is2D="false">
    <ocx:NURBSproperties degree="5" numCtrlPts="27" numKnots="33" form="Open" isRational="false"/>
    <ocx:ControlPtList>
        <ocx:ControlPoint coordinates="3.0 3.9191836 0.0" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 4.2699401 0.1494217" unit="Um" weight="1.0"/>
        <ocx:ControlPoint coordinates="3.0 10.0 9.2" unit="Um" weight="1.0"/>
    </ocx:ControlPtList>
</ocx:NURBS3D>
<!-- VIOLATION: only 3 ControlPoint elements counted, but degree 5 requires at least 6 (degree + 1) -->
```
