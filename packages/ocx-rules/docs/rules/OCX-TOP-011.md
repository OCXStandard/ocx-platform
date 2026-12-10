# OCX-TOP-011 — Web direction not in plate plane

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-011 |
| Title | Web direction not in plate plane |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/plausibility.py:web_not_in_plate` |
| Reviewed | no |

## Description

A stiffener's `Inclination` entries give the `WebDirection` of its bar
section at points along the trace line. A stiffener attached to a panel
stands on the plate, so its web should point roughly along the panel's
surface normal. A web that lies in the plane of the plate is physically
impossible — the profile would be "lying flat" in the plating — and is
typically an exporter bug, for example one direction vector copied onto many
parts. The check evaluates, for every inclination entry of each panel-owned
stiffener, the angle between the `WebDirection` and the panel surface normal
at the trace point nearest the entry's `Position` (the trace start when the
entry has no position). The angle uses `|web · normal|`, so a web along the
reversed normal counts as 0°. An angle of `max_angle_deg = 80.0` degrees or
more is reported as an error. Stiffeners without inclinations or without a
panel parent are not applicable; stiffeners whose evaluation point is more
than 50 mm (`_SURFACE_GAP_M = 0.05`) from every panel surface are treated as
free-standing and their entries are silently skipped. Missing panels, panels
without a buildable surface, unusable traces and evaluation errors are
reported as unchecked.

The angle computation (`_compute_web_angles`) is shared with
[OCX-TOP-012](OCX-TOP-012.md) and memoized once per `GeometryContext`:
OCX-TOP-011 reports angles `>= max_angle_deg`, while OCX-TOP-012 warns about
angles between its own `warn_angle_deg` and `max_angle_deg`. Each rule reads
its own `max_angle_deg`; with the shipped defaults (both 80°) the two rules
never report the same inclination. A user config that sets different limits
can make the rules overlap or leave a gap between them.

## Check logic (pseudo code)

```
_SURFACE_GAP_M = 0.05   # beyond this, the stiffener is free-standing

web_not_in_plate(context, params):
    max_deg = float(params.get("max_angle_deg", 80.0))
    # _web_angles(context): memoized _compute_web_angles per GeometryContext
    angles, unchecked = _web_angles(context)
    findings = for each (stiffener s, index i, angle) in angles
               where angle >= max_deg:
        FINDING "Inclination {i}: web direction is {angle:.1f}° from the
                 panel surface normal (lies in the plate plane; limit
                 {max_deg:.0f}°)"
                (element_id=s.id, guid=s.guidref)
    return CheckOutcome(findings, unchecked)

_compute_web_angles(context):          # shared with OCX-TOP-012
    angles_out = []
    for stiffener in vessel.stiffeners:
        parent = stiffener.parent_ref
        if not stiffener.inclinations or parent is None
                or parent.kind is not PANEL:
            continue                                    # not applicable
        panel = vessel.panels.get(parent.id)
        if panel is None:
            UNCHECKED "owning panel {parent.id} not found"; continue
        try:
            # _panel_surface_params: every inline patch in
            # UnboundedGeometry.surfaces, else GeometryContext.panel_surface
            # (inline surface, SurfaceRef, GridRef); cached per panel
            params = surface params of the panel
            if not params:
                UNCHECKED "no buildable panel surface"; continue
            poly = geometry.sample(stiffener.trace)
            if poly is None or empty:
                UNCHECKED "trace given only by reference (trace_refs)"
                          | "no outline or trace"
                          | "unsampleable outline or trace"
                continue
            positions = _inclination_positions(geometry, stiffener.inclinations)
            for i, (entry, pos) in enumerate(zip(inclinations, positions)):
                web = unit(entry.web_direction)
                if web is None: continue                # missing/zero/non-finite
                point = poly[0] if pos is None
                        else nearest point on poly to pos
                # _surface_normal_at: inverse-project point onto each panel
                # surface, keep the nearest; None if farther than 0.05 m
                normal = _surface_normal_at(params, point)
                if normal is None: continue             # free-standing
                cos = min(|web · normal|, 1.0)
                angles_out.append((stiffener, i, degrees(acos(cos))))
        except Exception as exc:
            UNCHECKED "evaluation failed: {exc}"
    return angles_out, unchecked
```

## Flow

```mermaid
flowchart TD
    A[For each stiffener] --> B{"Has inclinations and a panel parent?"}
    B -->|no| S[Skip - not applicable]
    B -->|yes| C{"Panel found with a buildable surface and a sampleable trace?"}
    C -->|no| U[Unchecked]
    C -->|yes| D[For each Inclination entry]
    D --> E{"WebDirection usable?"}
    E -->|no| N[Next entry]
    E -->|yes| G["Point = trace point nearest Position (trace start if none)"]
    G --> H{"Nearest panel surface within 0.05 m?"}
    H -->|no| N
    H -->|yes| I["angle = acos(|web · normal|)"]
    I --> J{"angle >= max_angle_deg (80°)?"}
    J -->|yes| F["Emit finding: web direction lies in the plate plane"]
    J -->|no| P[PASS - next entry]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel id="nplcid7" name="Sh-Extrude.1" ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891" ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:UnboundedGeometry>
        <!-- shell surface: flat bottom at z=0, bilge arc, vertical side at y=10 -->
        <ocx:UnboundedSurfaceRef localRef="nplcid16" ocx:refType="ocx:Surface"/>
    </ocx:UnboundedGeometry>
    <!-- ... LimitedBy, ComposedOf, OuterContour trimmed ... -->
    <ocx:StiffenedBy>
        <ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000" ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015" ocx:orientationRule="X-plane">
            <ocx:TraceLine>
                <ocx:CompositeCurve3D id="nplcid40" ocx:GUIDRef="a91dc115-eb88-464e-bddf-d913b7fec91c" is2D="false">
                    <ocx:Line3D id="nplcid41" is2D="false">
                        <ocx:StartPoint coordinates="1.0 0.0 0.0" unit="Um"/>
                        <ocx:EndPoint coordinates="1.0 3.9191836 0.0" unit="Um"/>
                    </ocx:Line3D>
                    <!-- ... bilge arc and side line trimmed ... -->
                </ocx:CompositeCurve3D>
            </ocx:TraceLine>
            <!-- on the flat bottom (normal along z) the web points along z: 0° -->
            <ocx:Inclination>
                <ocx:WebDirection direction="0.0 0.0 1.0"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
            </ocx:Inclination>
            <!-- ... intermediate entries follow the bilge normal (trimmed) ... -->
            <!-- on the vertical side (normal along y) the web points along -y: 0° -->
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
            <!-- TraceLine unchanged (trimmed) -->
            <ocx:Inclination>
                <!-- VIOLATION: on the flat bottom (normal along z) the web points
                     along y, i.e. 90° from the surface normal (>= 80°): the web
                     lies in the plate plane -> "Inclination 0: web direction is
                     90.0° from the panel surface normal (lies in the plate plane;
                     limit 80°)" -->
                <ocx:WebDirection direction="0.0 1.0 0.0"/>
                <ocx:FlangeDirection direction="-1.0 0.0 0.0"/>
                <ocx:Position coordinates="1.0 0.0 0.0" unit="Um"/>
            </ocx:Inclination>
            <!-- ... remaining entries unchanged (trimmed) ... -->
        </ocx:Stiffener>
    </ocx:StiffenedBy>
</ocx:Panel>
```
