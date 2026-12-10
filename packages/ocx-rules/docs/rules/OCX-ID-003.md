# OCX-ID-003 — Local ids are unique

| Field | Value |
|---|---|
| Rule ID | OCX-ID-003 |
| Title | Local ids are unique |
| Category | identity |
| Severity | error |
| Rule type | primitive: `unique` |
| Requires | xml |
| Implementation | `primitives/content.py:unique` |
| Reviewed | no |

## Description

The local identifier (`id`) is a locally unique identifier within the scope of
one OCX exchange document. Unlike the GUID it does not need to be globally
unique across exchanges, but within a single `.3docx` file each `id` value may
appear only once — `localRef` attributes on reference elements resolve by
`id`, so a duplicated id makes references ambiguous. This rule collects every
element in the document that carries an `id` attribute and reports an error
finding for every `id` value shared by more than one element. Unlike
OCX-ID-002, no normalization is applied (ids are compared as exact strings)
and no elements are excluded from the scan.

## Check logic (pseudo code)

```
# primitive "unique" with this rule's concrete params inlined
xpath = "//*[@id]"

seen = {}                                 # id value -> [elements]
for el in xpath_results(xpath) where el.tag is a string:   # skip comments/PIs
    # no exclude_tag_suffix for this rule — every element with @id counts
    value = el.get("id")                  # key = "@id" (un-namespaced)
    if value is None:
        continue
    # no normalize param — ids compared as exact strings
    seen.setdefault(value, []).append(el)

findings = []
for (value, els) in seen.items():
    if len(els) > 1:
        findings.append(Finding(
            message  = "@id value '{value}' is used by {len(els)} "
                       "elements (lines {sourcelines}); values must be unique",
            location = els[0].sourceline))

return findings        # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A["xpath //*[@id] over whole document"] --> B["read @id value"]
    B --> C[group element under exact id string]
    C --> A
    A --> D{any id used by more than 1 element?}
    D -->|yes| E["emit one error finding per duplicated id (with source lines)"]
    D -->|no| F[PASS]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <!-- ^ id="nplcid7" appears only once in the document -->
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <ocx:OuterContour>
                <ocx:Line3D id="nplcid23" is2D="false">
                    <!-- ^ geometry ids nplcid23/nplcid24 are also document-unique -->
                    <ocx:CurveLength numericvalue="2.8" unit="Um"/>
                </ocx:Line3D>
                <ocx:Line3D id="nplcid24" is2D="false">
                    <ocx:CurveLength numericvalue="2.8" unit="Um"/>
                </ocx:Line3D>
            </ocx:OuterContour>
        </ocx:Plate>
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
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <ocx:OuterContour>
                <ocx:Line3D id="nplcid23" is2D="false">
                    <ocx:CurveLength numericvalue="2.8" unit="Um"/>
                </ocx:Line3D>
                <ocx:Line3D id="nplcid23" is2D="false">
                    <!-- VIOLATION: id "nplcid23" is used by two different elements —
                         localRef references to it are now ambiguous -->
                    <ocx:CurveLength numericvalue="2.8" unit="Um"/>
                </ocx:Line3D>
            </ocx:OuterContour>
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```
