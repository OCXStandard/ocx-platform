# OCX-TOP-001 — Panel LimitedBy closes

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-001 |
| Title | Panel LimitedBy closes |
| Category | topology |
| Severity | error |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/topology.py:panel_limited_by_closed` |
| Reviewed | no |

## Description

A panel's boundary is declared topologically through its `LimitedBy` list: each
entry references a bounding object (a grid reference plane, a seam, a stiffener
trace, or an inline `FreeEdgeCurve3D`). Taken together, those bounding objects
must resolve to one closed geometric contour that trims the panel's unbounded
support surface into a finite face. If the resolved boundary curves do not
join end-to-end into a closed ring, the receiving system cannot trim the
surface and the panel geometry is ambiguous. This check samples every
resolvable explicit boundary curve of each panel, greedily chains the sampled
polylines into a single loop, and reports a finding when the largest junction
or closure gap exceeds the configured tolerance (`tolerance_mm = 1.0`).
Panels with unresolvable or unsampleable boundary references are skipped
(lean-pass): closure cannot be proven or disproven for them.

## Check logic (pseudo code)

```
tol_m = params["tolerance_mm"] (default 1.0) / 1000          # 0.001 m

for each (pid, panel) in context.vessel.panels:
    if panel.limited_by is empty: continue

    # _panel_boundary_samples(context, panel, tol_m=0.001):
    #   curves, unresolved = GeometryContext.boundary_curves(panel)
    #     - per ref, GeometryContext.boundary_curve_for_ref resolves:
    #         FreeEdgeCurve3D -> inline curve
    #         SeamRef         -> seam.trace_line
    #         StiffenerRef    -> stiffener.trace
    #         anything else (e.g. GridRef) -> unresolved (counted)
    #   each curve sampled with GeometryContext.sample(curve, 0.001 m)
    #   samples with < 2 points also count as unresolved
    samples, skipped = _panel_boundary_samples(context, panel)

    if skipped > 0:  skip panel (unresolved refs — lean pass)
    if no samples:   skip panel (no sampleable boundary)

    # chain_polylines (ocx_geometry.measure): greedily attach each
    # polyline at its nearest endpoint to the growing chain tail;
    # gaps = one entry per junction + one final closure gap (end -> start)
    ring, gaps = chain_polylines(samples)
    if ring is None: continue

    worst = max(gaps)
    if worst > tol_m:
        FINDING "Panel boundary is not closed: largest gap
                 {worst*1000:.2f} mm exceeds {tol_m*1000:.2f} mm"
                (element_id=pid, guid=panel.guidref)
```

## Flow

```mermaid
flowchart TD
    A[For each panel with LimitedBy] --> B["Resolve boundary curves (boundary_curves)"]
    B --> C{Any unresolved or unsampleable refs?}
    C -->|yes| D[Skip panel — lean pass]
    C -->|no| E["Sample curves at 0.001 m tolerance"]
    E --> F["chain_polylines: greedy end-to-end chain + gaps"]
    F --> G{"max gap > tolerance_mm (1.0 mm)?"}
    G -->|yes| H[Emit finding: boundary not closed]
    G -->|no| I[PASS]
```

Entity/reference relationships:

```mermaid
graph LR
    Panel -->|LimitedBy| GridRef
    Panel -->|LimitedBy| SeamRef
    Panel -->|LimitedBy| StiffenerRef
    Panel -->|LimitedBy| FreeEdgeCurve3D
    GridRef -.->|localRef, no explicit curve| ReferencePlane
    SeamRef -->|localRef| Seam
    Seam -->|TraceLine| CompositeCurve3D
    StiffenerRef -->|localRef| Stiffener
    Stiffener -->|TraceLine| Trace[CompositeCurve3D]
    FreeEdgeCurve3D -->|inline| Curve[curve geometry]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel id="nplcid7" name="Sh-Extrude.1" ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <!-- LimitedBy entries resolve to boundary curves that must chain into one closed ring -->
    <ocx:LimitedBy>
        <ocx:GridRef localRef="F.0" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <!-- segment runs (0,0,0) -> (0,10,12) -->
                <ocx:ContourStart coordinates="0.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="X.9000" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="9.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="Z.12000" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <!-- joins X.9000 end (9,10,12) to F.0 end (0,10,12): no gap -->
                <ocx:ContourStart coordinates="9.0 10.0 12.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="L.0" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <!-- closes the ring back to (0,0,0) -->
                <ocx:ContourStart coordinates="9.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 0.0 0.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
    </ocx:LimitedBy>
</ocx:Panel>
```

> ⚠ note: in this stub all `LimitedBy` entries are `GridRef`s, which carry no
> explicit curve for `boundary_curve_for_ref` — the implemented check would
> skip this panel as unresolved. The fragment still illustrates the closed
> contour the rule demands; a `FreeEdgeCurve3D`/`SeamRef` boundary would be
> checked geometrically.

### Violating

```xml
<ocx:Panel id="nplcid7" name="Sh-Extrude.1" ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <ocx:LimitedBy>
        <ocx:GridRef localRef="F.0" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="0.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="X.9000" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="9.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="Z.12000" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.0 10.0 12.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 10.0 12.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
        <ocx:GridRef localRef="L.0" ocx:refType="ocx:ReferencePlane">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.0 0.0 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 0.5 0.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:GridRef>
    </ocx:LimitedBy>
</ocx:Panel>
<!-- VIOLATION: the last boundary segment ends at (0, 0.5, 0) instead of (0, 0, 0),
     leaving a 500 mm closure gap > tolerance 1.0 mm — the contour does not close -->
```
