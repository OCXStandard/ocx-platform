# OCX-TOP-012 — Web direction close to surface normal

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-012 |
| Title | Web direction close to surface normal |
| Category | topology |
| Severity | warning |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/plausibility.py:web_near_normal` |
| Reviewed | no |

## Description

A stiffener's `Inclination` entries give the local orientation of its bar
section along the trace line; the `WebDirection` normally stands (nearly)
perpendicular to the plate it stiffens, i.e. close to the normal of the
owning panel's surface. A web that leans far away from the surface normal is
legal but unusual, and often points to an exporter bug (for example a
direction copied from another part or expressed in the wrong frame), so
larger inclinations are reported as warnings for review.

The check evaluates every stiffener that has inclination entries and a panel
parent. For each entry with a usable `WebDirection`, it takes the trace point
nearest the inclination `Position` (the trace start when there is no
position), finds the nearest support surface of the owning panel, and
computes the angle between the web direction and that surface's normal (sign
ignored, so a flipped normal is equivalent). A finding is emitted per entry
whose angle is strictly between `warn_angle_deg = 30.0` and
`max_angle_deg = 80.0`. Angles at or above `max_angle_deg` are not reported
here: with the shipped defaults (both rules use 80°) they belong to the
sibling error rule OCX-TOP-011 (`web_not_in_plate`, "web lies in the plate
plane"). Each rule reads its own `max_angle_deg`, so a user config with
different limits can make the rules overlap or leave a gap. Both rules share the
same angle computation (`_compute_web_angles`), memoized once per
`GeometryContext`, so they also report the same unchecked parts.

## Check logic (pseudo code)

```
web_near_normal(context, params):
    warn_deg = params.warn_angle_deg   (default 30.0)
    max_deg  = params.max_angle_deg    (default 80.0)
    angles, unchecked = _web_angles(context)   # memoized per GeometryContext
    for (stiffener, i, angle) in angles:
        if warn_deg < angle < max_deg:
            FINDING "Inclination {i}: web direction is {angle:.1f}° from the
                     panel surface normal (warning above {warn_deg:.0f}°)"
                    (element_id=stiffener.id, guid=stiffener.guidref)
    return findings + unchecked

_compute_web_angles(context):          # shared with OCX-TOP-011
    _SURFACE_GAP_M = 0.05
    for each stiffener in vessel.stiffeners:
        if no inclinations or parent is not a PANEL: continue  # not applicable
        panel = vessel.panels[parent.id]
        if panel missing:
            UNCHECKED "owning panel {parent.id} not found"; continue
        try:
            # every inline UnboundedGeometry.surfaces patch, else
            # GeometryContext.panel_surface (inline, SurfaceRef, GridRef);
            # cached per panel
            params = _panel_surface_params(geo, panel)
            if params empty:
                UNCHECKED "no buildable panel surface"; continue
            poly = geo.sample(stiffener.trace)
            if poly is None or empty:
                UNCHECKED "trace given only by reference (trace_refs)"
                       | "no outline or trace"
                       | "unsampleable outline or trace"
                continue
            positions = _inclination_positions(geo, stiffener.inclinations)
            for i, (entry, pos):
                web = unit(entry.web_direction)
                if web is None (missing, zero or non-finite): continue
                point = poly[0] if pos is None
                        else nearest point on poly to pos
                # nearest surface via inverse projection; None if the
                # closest surface is farther than 0.05 m (free-standing)
                normal = _surface_normal_at(params, point)
                if normal is None: continue
                angle = degrees(acos(min(|web · normal|, 1.0)))
                record (stiffener, i, angle)
        except Exception as exc:
            UNCHECKED "evaluation failed: {exc}"
```

## Flow

```mermaid
flowchart TD
    A[For each stiffener] --> B{"Has inclinations and a panel parent?"}
    B -->|no| S[Skip - not applicable]
    B -->|yes| C{"Panel found, surface buildable, trace sampleable?"}
    C -->|no| U[Report as unchecked]
    C -->|yes| D[For each inclination entry]
    D --> E{"Usable WebDirection and surface within 50 mm?"}
    E -->|no| N[Skip entry]
    E -->|yes| G["Angle = acos(|web . normal|) at trace point nearest Position"]
    G --> H{"30° < angle < 80°?"}
    H -->|yes| F["Emit finding: Inclination i: web direction is X° from the panel surface normal (warning above 30°)"]
    H -->|"<= 30°"| P[PASS - next entry]
    H -->|">= 80°"| T["Left to OCX-TOP-011"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/ocxxml.3docx (trimmed) -->
<ocx:Panel id="nplcid7" name="Sh-Extrude.1" ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891" ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:UnboundedGeometry>
        <!-- extruded shell surface; its normal turns from +Z (bottom) to -Y (side) -->
        <ocx:UnboundedSurfaceRef localRef="nplcid16" ocx:refType="ocx:Surface"/>
    </ocx:UnboundedGeometry>
    <ocx:StiffenedBy>
        <ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015" ocx:orientationRule="X-plane">
            <ocx:TraceLine>
                <ocx:CompositeCurve3D id="nplcid40" ocx:GUIDRef="a91dc115-eb88-464e-bddf-d913b7fec91c" is2D="false">
                    <ocx:Line3D id="nplcid41" is2D="false">
                        <ocx:StartPoint coordinates="1.0 0.0 0.0" unit="Um"/>
                        <ocx:EndPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
                    </ocx:Line3D>
                    <ocx:Line3D id="nplcid43" is2D="false">
                        <ocx:StartPoint coordinates="1.0 10.0 9.2" unit="Um"/>
                        <ocx:EndPoint coordinates="1.0 10.0 12.0" unit="Um"/>
                    </ocx:Line3D>
                    <ocx:CircumArc3D id="nplcid42" is2D="false">
                        <ocx:StartPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
                        <ocx:IntermediatePoint coordinates="1.0 8.3424168 3.6860103" unit="Um"/>
                        <ocx:EndPoint coordinates="1.0 10.0 9.2" unit="Um"/>
                    </ocx:CircumArc3D>
                </ocx:CompositeCurve3D>
            </ocx:TraceLine>
            <!-- each WebDirection follows the local shell normal:
                 all angles to the surface normal stay below 30° -->
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 0.0 1.0"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
            </ocx:Inclination>
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 -0.5111407 0.8594971"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 5.111407 0.6050295" unit="Um"/>
            </ocx:Inclination>
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 -1.0 0.0"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 10.0 12.0" unit="Um"/>
            </ocx:Inclination>
        </ocx:Stiffener>
    </ocx:StiffenedBy>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel id="nplcid7" name="Sh-Extrude.1" ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891" ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:UnboundedGeometry>
        <ocx:UnboundedSurfaceRef localRef="nplcid16" ocx:refType="ocx:Surface"/>
    </ocx:UnboundedGeometry>
    <ocx:StiffenedBy>
        <ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015" ocx:orientationRule="X-plane">
            <ocx:TraceLine>
                <!-- unchanged -->
            </ocx:TraceLine>
            <ocx:Inclination>
                <!-- VIOLATION: at the flat bottom (surface normal +Z) the web
                     (0, -0.7071068, 0.7071068) is 45° from the normal:
                     above warn_angle_deg 30 and below max_angle_deg 80 →
                     "Inclination 0: web direction is 45.0° from the panel
                     surface normal (warning above 30°)" -->
                <ocx:WebDirection direction="0.0 -0.7071068 0.7071068"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
            </ocx:Inclination>
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 -0.5111407 0.8594971"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 5.111407 0.6050295" unit="Um"/>
            </ocx:Inclination>
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 -1.0 0.0"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 10.0 12.0" unit="Um"/>
            </ocx:Inclination>
        </ocx:Stiffener>
    </ocx:StiffenedBy>
</ocx:Panel>
```
