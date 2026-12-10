# OCX-DOC-002 — Root declarations present

| Field | Value |
|---|---|
| Rule ID | OCX-DOC-002 |
| Title | Root declarations present |
| Category | document |
| Severity | error |
| Rule type | custom check |
| Requires | xml |
| Implementation | `checks/document.py:root_declarations` |
| Reviewed | no |

## Description

The formatting of the `ocxXML` root element when a translator exports a model is
important: the attributes `schemaVersion`, `xmlns:ocx` and `xmlns:xsi` are
mandatory (their ordering is arbitrary). `schemaVersion` tells consumers which
OCX schema family to load, `xmlns:ocx` binds the OCX namespace, and `xmlns:xsi`
is required so that `xsi:schemaLocation` can be used for automatic schema
validation. The check reads the lxml root element directly: it requires a
non-empty `schemaVersion` attribute, then verifies that the set of namespace
URIs declared on the root contains both the document's own OCX namespace (taken
from the root element's qualified name) and the XML Schema instance namespace
`http://www.w3.org/2001/XMLSchema-instance`. Each missing declaration yields
its own error finding, so a root may trigger up to three findings at once.

## Check logic (pseudo code)

```
root_declarations(context):
    root     ← context.xml_index.root
    declared ← set(root.nsmap.values())          # all namespace URIs declared on the root
    findings ← []

    if not root.get("schemaVersion"):            # missing OR empty string both fail
        findings += Finding("root element is missing the schemaVersion attribute")

    ocx_ns ← context.xml_index.nsmap["ocx"]      # namespace of the root element's own tag
    if ocx_ns not in declared:
        findings += Finding("root element does not declare the OCX namespace")

    if "http://www.w3.org/2001/XMLSchema-instance" not in declared:
        findings += Finding("root element does not declare the xsi namespace")

    return findings                              # empty list ⇒ PASS
```

Note: only namespace *URIs* are tested — the prefixes do not have to be
literally `ocx` and `xsi`.

## Flow

```mermaid
flowchart TD
    A[root element] --> B{schemaVersion attribute non-empty?}
    B -->|no| F1[emit finding: schemaVersion missing]
    B -->|yes| C[collect declared namespace URIs]
    F1 --> C
    C --> D{OCX namespace URI declared?}
    D -->|no| F2[emit finding: OCX namespace not declared]
    D -->|yes| E{xsi namespace URI declared?}
    F2 --> E
    E -->|no| F3[emit finding: xsi namespace not declared]
    E -->|yes| G{any findings?}
    F3 --> G
    G -->|yes| H[FAIL]
    G -->|no| P[PASS]
```

## Example

> ⚠ note: the stubs `ocxxml.3docx` and `header.3docx` declare `xmlns:ocx` and
> `schemaVersion` but not `xmlns:xsi`, so the raw stub would fail the third
> sub-check. The compliant fragment keeps the stub's original attribute values
> and adds the mandatory `xmlns:xsi` declaration.

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/ocxxml.3docx (trimmed; xmlns:xsi added for compliance) -->
<!-- inspected: xmlns:ocx (OCX namespace declared), xmlns:xsi (xsi namespace declared),
     and schemaVersion all present on the root element -->
<ocx:ocxXML
    xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    schemaVersion="3.2.0"
    language="en">
    <!-- Header from tests/data/ocx_320_stubs/header.3docx -->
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
    language="en">
    <ocx:Header time_stamp="2026-10-01T11:03:14+01:00" name="ocx-model" author="MS"
        originating_system="ITS" organization="AITAC" application_version="V01"
        documentation="OCX Export"/>
</ocx:ocxXML>
<!-- VIOLATION: the mandatory schemaVersion attribute is absent from the root element -->
```
