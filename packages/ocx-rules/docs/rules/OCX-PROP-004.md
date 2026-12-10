# OCX-PROP-004 — Renewal thickness on instance

| Field | Value |
|---|---|
| Rule ID | OCX-PROP-004 |
| Title | Renewal thickness on instance |
| Category | properties |
| Severity | error |
| Rule type | custom check |
| Requires | ir, xml |
| Supported schemas | 3.2, 3.3 |
| Implementation | `checks/properties.py:renewal_thickness_on_instance` |
| Reviewed | no |

## Description

Renewal thickness must be assigned to the individual part instance, not only
to a shared definition. Renewal thickness is calculated from the Rules'
corrosion allowances, which depend on each structural member's location in
compartments or tanks — so the same catalogue section used by many stiffeners
can legitimately have a different renewal thickness per instance. The best
practice therefore places `RenewalThickness` on the plate's `PlateMaterial`
and `WebRenewalThickness`/`FlangeRenewalThickness` on the per-instance
`SectionRef`. The IR builder only picks up instance-level renewal thickness
(part attributes or the per-instance `SectionRef`). This check works as a
document-wide contrapositive: if **any** part instance in the IR carries a
renewal thickness, the whole document passes; otherwise, every XML element
whose local name contains `RenewalThickness` is flagged — the values can then
only live on a shared definition, and one error finding is emitted per
declaration with its source line.

The rule carries a schema-support marker (`schemas = ["3.2", "3.3"]`):
`RenewalThickness` was introduced in schema 3.2.0, so on models declaring an
older `schemaVersion` the rule is skipped rather than silently passing.

## Check logic (pseudo code)

```
renewal_thickness_on_instance(context, params):   # no TOML params
    # helper _any_instance_renewal(vessel):
    #   for part in plates + brackets:
    #       if part.renewal_thickness is not None: return True
    #   for part in stiffeners + pillars + edge_reinforcements:
    #       if part.web_renewal_thickness is not None
    #          or part.flange_renewal_thickness is not None: return True
    #   return False
    if _any_instance_renewal(context.vessel):
        return []                                 # early exit: all good

    findings = []
    for el in context.xml_index.root.iter():      # whole-document XML scan
        tag = localname(el.tag)                   # strip namespace
        if "RenewalThickness" in tag:             # substring match, so it
                                                  # also catches Web-/Flange-
                                                  # RenewalThickness
            emit Finding("<tag> at line <el.sourceline> declares renewal
                          thickness on a shared definition only; assign it
                          to the individual part instance",
                          location=el.sourceline)
    return findings
    # a document with no RenewalThickness elements at all passes vacuously
```

No geometry services are used (`requires = ["ir", "xml"]`): the IR provides
the instance-level renewal fields, and `context.xml_index.root` provides the
raw lxml tree for the declaration scan.

## Flow

```mermaid
flowchart TD
    A[document] --> B{any IR part instance carries renewal thickness?}
    B -->|yes| P[PASS]
    B -->|no| C[scan every XML element in the document]
    C --> D{"element local name contains RenewalThickness?"}
    D -->|no| P2[no finding for this element]
    D -->|yes| E["emit error finding with tag and source line"]
```

## Example

> ⚠ note: none of the `ocx_320_stubs` files contains a `RenewalThickness`
> element (it is a draft-schema addition), so the compliant fragment below is
> a stub that passes vacuously — no renewal thickness is declared anywhere.
> The violating fragment adds the single defect: a renewal-thickness element
> on a shared catalogue definition while no instance carries one.

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/occurrence.3docx (trimmed) -->
<ocx:Occurrence xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
                id="occ_2" name="Shell" type="panel">
    <!-- per-instance references; instance-level renewal thickness would be
         carried on the referenced Plate's PlateMaterial or on the
         Stiffener's per-instance SectionRef -->
    <ocx:PlateRef localRef="id_19"
                  ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049"
                  ocx:refType="ocx:Plate"/>
    <ocx:StrStiffenerRef localRef="id_24"
                         ocx:GUIDRef="98cafff0-d8cc-4e57-982c-9c88d4450519"
                         ocx:refType="ocx:Stiffener"/>
</ocx:Occurrence>
<!-- no RenewalThickness element anywhere in the document: the XML scan finds
     nothing to flag, so the rule passes -->
```

### Violating

```xml
<ocx:Occurrence xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
                id="occ_2" name="Shell" type="panel">
    <ocx:PlateRef localRef="id_19"
                  ocx:GUIDRef="030d43b0-97b5-406a-aaa5-473ce9293049"
                  ocx:refType="ocx:Plate"/>
    <ocx:StrStiffenerRef localRef="id_24"
                         ocx:GUIDRef="98cafff0-d8cc-4e57-982c-9c88d4450519"
                         ocx:refType="ocx:Stiffener"/>
</ocx:Occurrence>
<!-- elsewhere in the same document, on the shared catalogue definition: -->
<ocx:BarSection id="nplcid44" name="FL200x10">
    <ocx:RenewalThickness numericvalue="0.0085" unit="Um"/>
</ocx:BarSection>
<!-- VIOLATION: RenewalThickness is declared only on the shared BarSection
     definition while no part instance carries a renewal thickness, so the
     check flags the <RenewalThickness> element with its source line -->
```
