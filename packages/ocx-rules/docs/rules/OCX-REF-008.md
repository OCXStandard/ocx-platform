# OCX-REF-008 — Single hole representation

| Field | Value |
|---|---|
| Rule ID | OCX-REF-008 |
| Title | Single hole representation |
| Category | references |
| Severity | warning |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/references.py:hole_single_representation` |
| Reviewed | no |

## Description

Holes and slots are defined once in the 2D `HoleShapeCatalogue` (e.g. a `Hole2D`
wrapping a `RectangularHole`) and instantiated in 3D by reference — typically a
`HoleRef` inside a plate's `CutBy` list together with a 2D→3D transformation.
Alternatively a cut-out can be baked directly into the plate's `OuterContour`.
A given hole must use **one** of these representations, not both: if the same
catalogue hole GUID is referenced from `CutBy` *and* also appears on an element
under `OuterContour`, the material would effectively be removed twice and the
two representations can drift apart. For each `Plate`, the check collects the
normalized GUIDs of all `HoleRef` elements under `CutBy` and of all elements
under `OuterContour` carrying an `ocx:GUIDRef`, and warns on every GUID present
in both sets.

## Check logic (pseudo code)

```
hole_single_representation(context):
    for plate in xml_index.xpath("//ocx:Plate"):
        def guids(expr):                       # helper scoped to this plate
            return { normalize_guid(el.@ocx:GUIDRef)
                     for el in plate.xpath(expr, namespaces=nsmap)
                     if el.@ocx:GUIDRef }
        cut   = guids(".//ocx:CutBy//ocx:HoleRef")          # catalogue references
        outer = guids(".//ocx:OuterContour//*[@ocx:GUIDRef]") # embedded contour guids
        for guid in sorted(cut & outer):                     # intersection
            emit Finding("hole '{guid}' on Plate '{plate.@id}' appears both in "
                         "CutBy and in OuterContour; use a single representation",
                         element_id=plate.@id, guid=guid, severity=warning)
```

## Flow

```mermaid
flowchart TD
    A["Select all //ocx:Plate"] --> B[For each Plate]
    B --> C["cut = GUIDs of .//ocx:CutBy//ocx:HoleRef"]
    B --> D["outer = GUIDs under .//ocx:OuterContour with ocx:GUIDRef"]
    C --> E{"Intersection cut AND outer non-empty?"}
    D --> E
    E -->|yes| F["Emit warning per shared GUID: use a single representation"]
    E -->|no| P[PASS - next Plate]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/holeref.3docx + hole2d.3docx + composedof.3docx (trimmed) -->
<ocx:Plate id="nplcid22" name="Aluminum-5mm"
           ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <ocx:OuterContour>
        <!-- pure boundary curves, no hole GUID embedded here -->
        <ocx:Line3D id="nplcid23" is2D="false">
            <ocx:StartPoint coordinates="9.0 10.0 9.2" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 10.0 9.2" unit="Um"/>
        </ocx:Line3D>
    </ocx:OuterContour>
    <ocx:CutBy>
        <ocx:Hole2DContour id="id_482" name="Opn_1P" ocx:GUIDRef="e8661b62-7605-4338-b621-a9ee311c6f6d">
            <!-- the hole is referenced ONLY here (CutBy), by its catalogue GUID -->
            <ocx:HoleRef localRef="id_8229"
                         ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235"
                         ocx:refType="ocx:Hole2D"/>
        </ocx:Hole2DContour>
    </ocx:CutBy>
</ocx:Plate>
<!-- catalogue definition of the hole (HoleShapeCatalogue): -->
<ocx:Hole2D id="id_8229" name="1800X2000R150"
            ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235">
    <ocx:RectangularHole id="nplcid41_shape">
        <ocx:Height numericvalue="2.0" unit="Um"/>
        <ocx:Width numericvalue="1.8" unit="Um"/>
    </ocx:RectangularHole>
</ocx:Hole2D>
```

### Violating

```xml
<ocx:Plate id="nplcid22" name="Aluminum-5mm"
           ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
    <ocx:OuterContour>
        <ocx:Line3D id="nplcid23" is2D="false">
            <ocx:StartPoint coordinates="9.0 10.0 9.2" unit="Um"/>
            <ocx:EndPoint coordinates="0.0 10.0 9.2" unit="Um"/>
        </ocx:Line3D>
        <ocx:Hole2DContour id="id_482b" ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235"/>
        <!-- VIOLATION: the same hole GUID 829aa299-... is embedded in the
             OuterContour AND referenced from CutBy below — two representations
             of one hole -->
    </ocx:OuterContour>
    <ocx:CutBy>
        <ocx:Hole2DContour id="id_482" name="Opn_1P" ocx:GUIDRef="e8661b62-7605-4338-b621-a9ee311c6f6d">
            <ocx:HoleRef localRef="id_8229"
                         ocx:GUIDRef="829aa299-c113-4299-a03d-6936384ab235"
                         ocx:refType="ocx:Hole2D"/>
        </ocx:Hole2DContour>
    </ocx:CutBy>
</ocx:Plate>
```
