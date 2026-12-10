# OCX-GEO-003 — NURBS knot multiplicity

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-003 |
| Title | NURBS knot multiplicity |
| Category | curves_surfaces |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/curves.py:nurbs_knot_multiplicity` |
| Reviewed | no |

## Description

The number of times a knot value is duplicated is called the knot's
*multiplicity*. The standard way to keep a knot vector well-formed is to limit
duplicate values to no more than the degree — e.g. for a degree-3 curve, four
identical interior knots are unacceptable. Clamped end knots are the exception:
the first and last knot value may be repeated `degree + 1` times so that the
curve interpolates its end control points. This rule inspects every
`KnotVector` (curves) and `UknotVector` / `VknotVector` (surface directions),
pairs it with the sibling `NURBSproperties` / `U_NURBSproperties` /
`V_NURBSproperties` element in the same parent to obtain the degree, groups the
knot values into runs of exactly equal consecutive values, and reports a
finding for every run that exceeds its limit: `degree + 1` for the first and
last run, `degree` for any interior run. Knot vectors whose values are not a
numeric list, that are empty, or whose degree cannot be determined are skipped
here — those malformed cases are reported by OCX-GEO-002 / OCX-GEO-001.

## Check logic (pseudo code)

```
# helper _floats_of(raw): whitespace-split + float(); None on parse failure
# helper _knot_vectors(idx): for each kv in xpath
#   //ocx:KnotVector | //ocx:UknotVector | //ocx:VknotVector
#   look up the sibling properties element in kv's parent via
#   {KnotVector: NURBSproperties, UknotVector: U_NURBSproperties,
#    VknotVector: V_NURBSproperties}
#   yield (kv, parent, degree = _int_of(props, "degree") or None)

for (kv, parent, degree) in _knot_vectors(xml_index):
    values = _floats_of(kv.get("value"))
    if values is None or degree is None or values is empty:
        continue            # GEO-002 / GEO-001 report the malformed cases

    runs = [1]              # lengths of runs of exactly equal (==) values
    for consecutive pairs (a, b) in values:
        if b == a: runs[-1] += 1
        else:      runs.append(1)

    for i, run in enumerate(runs):
        limit = degree + 1  if i is first or last run  else degree
        if run > limit:
            FINDING "<parent-tag> has knot multiplicity {run} exceeding
                     the allowed {limit} (degree {degree})"
```

## Flow

```mermaid
flowchart TD
    A["Collect KnotVector, UknotVector, VknotVector"] --> B["pair with sibling NURBSproperties to get degree"]
    B --> C{"values numeric and non-empty, degree known?"}
    C -->|no| S["skip — GEO-001 / GEO-002 cover malformed cases"]
    C -->|yes| D["group values into runs of equal consecutive knots"]
    D --> E{"first or last run?"}
    E -->|yes| F["limit = degree + 1"]
    E -->|no| G["limit = degree"]
    F --> H{"run length > limit?"}
    G --> H
    H -->|yes| I["emit finding: multiplicity exceeds limit"]
    H -->|no| J[PASS]
```

> ⚠ note: the standalone `uknotvector.3docx` / `vknotvector.3docx` stubs
> contain only the bare knot-vector element with no sibling
> `U_NURBSproperties` / `V_NURBSproperties`; against such a fragment the
> degree resolves to `None` and the check skips. The example below therefore
> uses `nurbs3d.3docx`, where `KnotVector` and `NURBSproperties` share a parent.

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/nurbs3d.3docx (trimmed) -->
<ocx:NURBS3D id="nplcid56" is2D="false">
    <!-- degree = 5: interior multiplicity limit 5, end limit 6 -->
    <ocx:NURBSproperties degree="5" numCtrlPts="27" numKnots="33" form="Open" isRational="false"/>
    <!-- end runs have multiplicity 6 (= degree + 1, allowed for clamped ends);
         interior runs have multiplicity 3 (<= degree 5) → PASS -->
    <ocx:KnotVector value="-5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -3437.6325838 -3437.6325838 -3437.6325838 -1876.7047369 -1876.7047369 -1876.7047369 -430.8569931 -430.8569931 -430.8569931 514.6677318 514.6677318 514.6677318 1780.0374836 1780.0374836 1780.0374836 2979.3393901 2979.3393901 2979.3393901 4092.2227317 4092.2227317 4092.2227317 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531"/>
</ocx:NURBS3D>
```

### Violating

```xml
<ocx:NURBS3D id="nplcid56" is2D="false">
    <ocx:NURBSproperties degree="5" numCtrlPts="27" numKnots="33" form="Open" isRational="false"/>
    <ocx:KnotVector value="-5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -3437.6325838 -3437.6325838 -3437.6325838 -3437.6325838 -3437.6325838 -3437.6325838 -430.8569931 -430.8569931 -430.8569931 514.6677318 514.6677318 514.6677318 1780.0374836 1780.0374836 1780.0374836 2979.3393901 2979.3393901 2979.3393901 4092.2227317 4092.2227317 4092.2227317 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531"/>
</ocx:NURBS3D>
<!-- VIOLATION: interior knot -3437.6325838 now repeats 6 times, exceeding the interior multiplicity limit of 5 (the degree) -->
```
