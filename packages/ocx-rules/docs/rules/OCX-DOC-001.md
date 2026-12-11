# OCX-DOC-001 — schemaLocation names the namespace/XSD tuple

| Field | Value |
|---|---|
| Rule ID | OCX-DOC-001 |
| Title | schemaLocation names the namespace/XSD tuple |
| Category | document |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/document.py:schema_location_tuple` |
| Reviewed | no |

## Description

The root element of a 3Docx model carries an `xsi:schemaLocation` attribute that
tells validators where to find the XSD for each namespace used in the document.
Per the XML Schema specification the attribute value is a whitespace-separated
list of `(NAMESPACE, XSD_LOCATION)` pairs. The OCX export convention goes one
step further: the OCX namespace URI *is* the resolvable schema location, so for
the OCX entry both members of the tuple must be identical strings. Specifying
`xsi:schemaLocation` correctly enables automatic schema validation in tools such
as XmlNotepad. This rule fails when the attribute is missing, when the token
list does not pair up (odd token count), when the OCX namespace does not appear
as a namespace key in any pair, or when its paired location string differs from
the namespace URI.

## Check logic (pseudo code)

```
schema_location_tuple(context):
    root ← context.xml_index.root          # lxml root element
    raw  ← root.get("{http://www.w3.org/2001/XMLSchema-instance}schemaLocation")
    if raw is None:
        return [Finding("root element has no xsi:schemaLocation attribute")]
                                           # early exit — only finding emitted

    tokens ← raw.split()                   # whitespace-separated
    findings ← []
    if len(tokens) is odd:
        findings += Finding("xsi:schemaLocation must hold (namespace, location) pairs")

    pairs  ← dict(zip(tokens[0::2], tokens[1::2]))   # even index = namespace, odd = location
    ocx_ns ← context.xml_index.nsmap["ocx"]          # namespace URI of the root element itself
    if ocx_ns not in pairs:
        findings += Finding("xsi:schemaLocation does not name the OCX namespace '<ocx_ns>'")
    elif pairs[ocx_ns] != ocx_ns:                    # exact string comparison, no normalisation
        findings += Finding("OCX schemaLocation tuple entries must be identical, got
                             location '<pairs[ocx_ns]>' for namespace '<ocx_ns>'")
    return findings                                  # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A[root element] --> B{has xsi:schemaLocation?}
    B -->|no| F1[emit finding: attribute missing]
    B -->|yes| C[split value on whitespace]
    C --> D{token count even?}
    D -->|no| F2[emit finding: unpaired tokens]
    D -->|yes| E[build namespace-to-location pairs]
    F2 --> E
    E --> G{OCX namespace among pair keys?}
    G -->|no| F3[emit finding: OCX namespace not named]
    G -->|yes| H{location string equals namespace URI?}
    H -->|no| F4[emit finding: tuple entries differ]
    H -->|yes| P[PASS]
```

## Example

> ⚠ note: the stub `tests/data/ocx_320_stubs/ocxxml.3docx` declares `xmlns:ocx`
> and `schemaVersion` but carries no `xsi:schemaLocation` attribute (so the stub
> itself would fail this rule). The compliant fragment below keeps the stub's
> original attribute values and adds the `xmlns:xsi` / `xsi:schemaLocation`
> attributes this rule requires.

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/ocxxml.3docx (trimmed; xsi declarations added for compliance) -->
<!-- inspected: the xsi:schemaLocation (namespace, location) tuple — both entries identical -->
<ocx:ocxXML
    xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xsi:schemaLocation="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
    schemaVersion="3.2.0" language="en">
    <ocx:Header time_stamp="2026-10-01T11:03:14+01:00" name="ocx-model" author="MS"
        originating_system="ITS" organization="AITAC" application_version="V01"
        documentation="OCX Export"/>
</ocx:ocxXML>
```

### Violating

```xml
<ocx:ocxXML
    xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xsi:schemaLocation="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd OCX_Schema.xsd"
    schemaVersion="3.2.0" language="en">
    <ocx:Header time_stamp="2026-10-01T11:03:14+01:00" name="ocx-model" author="MS"
        originating_system="ITS" organization="AITAC" application_version="V01"
        documentation="OCX Export"/>
</ocx:ocxXML>
<!-- VIOLATION: the location entry 'OCX_Schema.xsd' differs from the OCX namespace URI — the tuple entries must be identical for an OCX export -->
```
