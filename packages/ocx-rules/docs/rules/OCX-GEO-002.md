# OCX-GEO-002 — NURBS knots non-decreasing

| Field | Value |
|---|---|
| Rule ID | OCX-GEO-002 |
| Title | NURBS knots non-decreasing |
| Category | curves_surfaces |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/curves.py:nurbs_knots_non_decreasing` |
| Reviewed | no |

## Description

The knot vector of a NURBS curve or surface is a list of parameter values that
must form a non-decreasing sequence: each knot must stay the same or get larger
as you go down the list. A decreasing step makes the B-spline basis functions
undefined and the geometry unevaluable. This rule inspects every `KnotVector`
(curves) and every `UknotVector` / `VknotVector` (surface directions), parses
the whitespace-separated `value` attribute as floats, and reports a finding
when the list is not numeric or when any value is smaller than its predecessor.
Equal consecutive values (knot multiplicity) are allowed here — multiplicity
limits are checked separately by OCX-GEO-003.

## Check logic (pseudo code)

```
# helper _floats_of(raw): None if raw is None; split on whitespace and
#   float() every token; None if any token fails to parse
# helper _knot_vectors(idx): for each kv in xpath
#   //ocx:KnotVector | //ocx:UknotVector | //ocx:VknotVector
#   find the matching sibling properties element in kv's parent via
#   {KnotVector: NURBSproperties, UknotVector: U_NURBSproperties,
#    VknotVector: V_NURBSproperties}
#   and yield (kv, parent, degree = _int_of(props, "degree") or None)

for (kv, parent, _degree) in _knot_vectors(xml_index):     # degree unused here
    values = _floats_of(kv.get("value"))
    if values is None:
        FINDING "<parent-tag> at line L KnotVector is not a numeric list"
    elif any(b < a for consecutive pairs (a, b) in values):
        FINDING "<parent-tag> at line L knot vector is not non-decreasing"
```

## Flow

```mermaid
flowchart TD
    A["Collect KnotVector, UknotVector, VknotVector elements"] --> B["parse value attribute as float list"]
    B --> C{"parses as numeric list?"}
    C -->|no| F1["emit finding: not a numeric list"]
    C -->|yes| D{"any pair with next value smaller than previous?"}
    D -->|yes| F2["emit finding: not non-decreasing"]
    D -->|no| E[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/knotvector.3docx (trimmed) -->
<!-- the rule parses the value attribute: every value >= its predecessor → PASS -->
<!-- (repeated values are allowed; multiplicity is OCX-GEO-003's concern) -->
<ocx:KnotVector value="-5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -3437.6325838 -3437.6325838 -3437.6325838 -1876.7047369 -1876.7047369 -1876.7047369 -430.8569931 -430.8569931 -430.8569931 514.6677318 514.6677318 514.6677318 1780.0374836 1780.0374836 1780.0374836 2979.3393901 2979.3393901 2979.3393901 4092.2227317 4092.2227317 4092.2227317 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531"/>
```

### Violating

```xml
<ocx:KnotVector value="-5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -5128.2323531 -3437.6325838 -3437.6325838 -3437.6325838 -1876.7047369 -1876.7047369 -1876.7047369 -430.8569931 -430.8569931 -430.8569931 514.6677318 514.6677318 514.6677318 1780.0374836 1780.0374836 1780.0374836 2979.3393901 2979.3393901 2979.3393901 4092.2227317 4092.2227317 4092.2227317 5128.2323531 5128.2323531 5128.2323531 5128.2323531 5128.2323531 -430.8569931"/>
<!-- VIOLATION: the last knot (-430.8569931) is smaller than its predecessor (5128.2323531), so the sequence is not non-decreasing -->
```
