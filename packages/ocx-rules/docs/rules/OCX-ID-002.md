# OCX-ID-002 — GUIDs are unique

| Field | Value |
|---|---|
| Rule ID | OCX-ID-002 |
| Title | GUIDs are unique |
| Category | identity |
| Severity | error |
| Rule type | primitive: `unique` |
| Requires | xml |
| Implementation | `primitives/content.py:unique` |
| Reviewed | no |

## Description

A GUID is a universally (globally) unique identifier: two objects carrying the
same GUID can safely be assumed to be the same object within the scope of OCX
data exchanges. Receiving systems rely on this to implement version management
— comparing imported GUIDs against the model to classify objects as added,
modified, or deleted — so the exporting system must ensure GUIDs are truly
unique. This rule checks that no two different objects in one document declare
the same `ocx:GUIDRef` value. Reference occurrences are deliberately excluded:
in OCX, reference elements (whose tag ends in `Ref`, e.g. `GridRef`, or which
carry `ocx:refType`/`localRef`) legitimately repeat the GUID of their target
object as a pointer, not as an identity. GUID comparison is
normalized — surrounding braces and whitespace are stripped and the value is
lowercased — so `{ABC...}` and `abc...` count as the same GUID.

## Check logic (pseudo code)

```
# primitive "unique" with this rule's concrete params inlined
xpath = "//*[@ocx:GUIDRef and not(@ocx:refType) and not(@localRef)]"
        # namespace prefix "ocx" resolved via the nsmap detected from the root

seen = {}                                 # normalized GUID -> [elements]
for el in xpath_results(xpath) where el.tag is a string:   # skip comments/PIs
    if localname(el.tag).endswith("Ref"):                  # exclude_tag_suffix = "Ref"
        continue                          # reference element — GUID is a pointer
    value = el.get("{<ocx ns>}GUIDRef")   # key = "@ocx:GUIDRef"
    if value is None:
        continue
    # normalize = "guid": strip whitespace and optional braces, lowercase
    value = value.strip().lstrip("{").rstrip("}").lower()
    seen.setdefault(value, []).append(el)

findings = []
for (value, els) in seen.items():
    if len(els) > 1:
        findings.append(Finding(
            message  = "@ocx:GUIDRef value '{value}' is used by {len(els)} "
                       "elements (lines {sourcelines}); values must be unique",
            location = els[0].sourceline))

return findings        # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A["xpath //*[@ocx:GUIDRef and not(@ocx:refType) and not(@localRef)]"] --> B{tag ends with Ref?}
    B -->|yes| A
    B -->|no| C["read @ocx:GUIDRef"]
    C --> D{value present?}
    D -->|no| A
    D -->|yes| E["normalize guid: strip braces, lowercase"]
    E --> F[group element under normalized value]
    F --> A
    A --> G{any group with more than 1 element?}
    G -->|yes| H[emit one error finding per duplicated GUID]
    G -->|no| I[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <!-- ^ identity GUID, distinct from every other object's GUID -->
    <ocx:LimitedBy>
        <ocx:GridRef localRef="F.0"
                     ocx:GUIDRef="c9f8942d-5681-48e5-898b-fe09a4daa03a"
                     ocx:refType="ocx:ReferencePlane"/>
        <!-- ^ GridRef is a reference (tag ends in Ref, has refType/localRef):
             excluded by the xpath and exclude_tag_suffix — may repeat a target GUID -->
    </ocx:LimitedBy>
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6"/>
        <!-- ^ different object, different GUID -->
    </ocx:ComposedOf>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="B734C371-6239-4EFE-A757-69A01EB1E891"/>
        <!-- VIOLATION: after guid normalization (lowercase) this Plate's GUIDRef
             equals the Panel's GUID — two different objects share one GUID -->
    </ocx:ComposedOf>
</ocx:Panel>
```
