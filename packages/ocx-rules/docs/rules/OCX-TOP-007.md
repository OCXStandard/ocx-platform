# OCX-TOP-007 — Compartments disjoint

**Status: deferred — stub implementation**

| Field | Value |
|---|---|
| Rule ID | OCX-TOP-007 |
| Title | Compartments disjoint |
| Category | topology |
| Severity | warning |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/geometry_stubs.py:compartments_disjoint` (stub) |
| Reviewed | no |

## Description

Compartments and physical spaces partition the vessel volume: each should
represent a distinct subregion, with adjacent spaces sharing their bounding
objects rather than overlapping. The source wiki page notes that spaces
should not overlap, while acknowledging legitimate exceptions where one space
is totally enclosed in another (such as a fuel-oil day tank) — which is why
this rule carries `warning` severity rather than `error`. The check is
currently a **deferred stub**: it raises `CheckNotImplemented`, so the rule
reports as not-implemented and produces no findings. No parameters are
declared for this rule.

## Check logic (pseudo code)

```
# ACTUAL stub behaviour (geometry_stubs.py):
# compartments_disjoint = _stub("Compartments do not physically overlap")

def compartments_disjoint(context, params):
    raise CheckNotImplemented("Compartments do not physically overlap")
# -> the rule engine records the rule as NOT IMPLEMENTED / skipped;
#    no compartment volumes are compared, no Finding is ever emitted.
```

### Intended logic (not yet implemented)

Per the TOML description and the compartment source wiki page, the eventual
check should:

- Build (or approximate) the enclosed volume of every `Compartment`
  (from its `CompartmentFace` surfaces) and every `PhysicalSpace`
  (from its `Cell`/`CellBoundary` objects).
- Test each pair of spaces for physical volume overlap: adjacent spaces must
  only share boundary objects, not interior volume.
- Emit a warning finding for any overlapping pair, while allowing for the
  documented exception of a space fully enclosed in another (e.g. a day
  tank inside a larger tank).

## Flow

```mermaid
flowchart TD
    A[Rule OCX-TOP-007 invoked] --> B["compartments_disjoint stub"]
    B --> C[raise CheckNotImplemented]
    C --> D["Rule reported as deferred / not implemented — no findings"]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/physicalspace.3docx (trimmed) -->
<ocx:PhysicalSpace id="id_719" name="SW Ballast_1S" ocx:GUIDRef="1852c76d-17d2-404c-8eac-b8d17ff52afc"
                   ocx:compartmentPurpose="ballast_tank">
    <ocx:CompartmentProperties>
        <!-- distinct volume claimed by this space -->
        <ocx:CenterOfGravity coordinates="5.0963391 -7.4089355 0.8284431" unit="Um"/>
        <ocx:Volume numericvalue="44.8263926" unit="Um3"/>
    </ocx:CompartmentProperties>
    <ocx:Cell id="id_719_c1" ocx:GUIDRef="13e95dec-6d23-2ec9-288f-11183384d4ad">
        <!-- the space's volume is bounded by shared structural panels;
             adjacent spaces reference the SAME panels instead of overlapping -->
        <ocx:CellBoundary localRef="id_13" ocx:refType="ocx:Panel">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.75 -6.02 1.5" unit="Um"/>
                <ocx:ContourEnd coordinates="9.75 -6.02 1.5" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:CellBoundary>
        <ocx:CellBoundary localRef="id_10" ocx:refType="ocx:Panel">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.75 -9.9346721 1.5" unit="Um"/>
                <ocx:ContourEnd coordinates="9.75 -9.9346721 1.5" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:CellBoundary>
        <ocx:CellBoundary localRef="id_18" ocx:refType="ocx:Panel">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="0.0 -5.16 0.0" unit="Um"/>
                <ocx:ContourEnd coordinates="0.0 -5.16 0.0" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:CellBoundary>
    </ocx:Cell>
</ocx:PhysicalSpace>
```

### Violating

```xml
<ocx:PhysicalSpace id="id_719" name="SW Ballast_1S" ocx:GUIDRef="1852c76d-17d2-404c-8eac-b8d17ff52afc"
                   ocx:compartmentPurpose="ballast_tank">
    <ocx:CompartmentProperties>
        <ocx:CenterOfGravity coordinates="5.0963391 -7.4089355 0.8284431" unit="Um"/>
        <ocx:Volume numericvalue="44.8263926" unit="Um3"/>
    </ocx:CompartmentProperties>
    <ocx:Cell id="id_719_c1" ocx:GUIDRef="13e95dec-6d23-2ec9-288f-11183384d4ad">
        <ocx:CellBoundary localRef="id_13" ocx:refType="ocx:Panel">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.75 -6.02 1.5" unit="Um"/>
                <ocx:ContourEnd coordinates="9.75 -6.02 1.5" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:CellBoundary>
    </ocx:Cell>
</ocx:PhysicalSpace>
<ocx:PhysicalSpace id="id_720" name="SW Ballast_2S" ocx:GUIDRef="2852c76d-17d2-404c-8eac-b8d17ff52afd"
                   ocx:compartmentPurpose="ballast_tank">
    <ocx:CompartmentProperties>
        <!-- same centre of gravity region and overlapping bounded volume
             as id_719: the two spaces claim the same subregion -->
        <ocx:CenterOfGravity coordinates="5.0963391 -7.4089355 0.8284431" unit="Um"/>
        <ocx:Volume numericvalue="44.8263926" unit="Um3"/>
    </ocx:CompartmentProperties>
    <ocx:Cell id="id_720_c1">
        <ocx:CellBoundary localRef="id_13" ocx:refType="ocx:Panel">
            <ocx:ContourBounds>
                <ocx:ContourStart coordinates="9.75 -6.02 1.5" unit="Um"/>
                <ocx:ContourEnd coordinates="9.75 -6.02 1.5" unit="Um"/>
            </ocx:ContourBounds>
        </ocx:CellBoundary>
    </ocx:Cell>
</ocx:PhysicalSpace>
<!-- VIOLATION: id_720 encloses the same physical volume as id_719 (identical
     bounded region) without being a legitimate enclosed sub-space — the two
     compartments physically overlap instead of being disjoint -->
```

> ⚠ note: because the check is a deferred stub, neither example currently
> produces a finding — the violating fragment shows what the intended logic
> would flag.
