# OCX-ID-005 — Names are not identifiers

| Field | Value |
|---|---|
| Rule ID | OCX-ID-005 |
| Title | Names are not identifiers |
| Category | identity |
| Severity | info |
| Rule type | custom check |
| Requires | xml |
| Implementation | `packs/best_practice/checks/identity.py:names_not_identifiers` |
| Reviewed | no |

## Description

Both `EntityBase` and `IDBase` provide an optional `name` attribute. A name is
a human-readable text value: it is optional, it is not required to be unique,
and it must never be interpreted as an identifier — identification is the job
of `ocx:GUIDRef` (global) and `id` (document-local). This informational rule
surfaces places where a receiving system could be tempted to treat names as
identifiers: it groups every element carrying a `name` attribute by that name
and reports each name that is shared by two or more elements having more than
one distinct `id` value among them. Repeating the same name on elements that
all share one `id` (or all lack an `id`, giving the single distinct value
`None`) is not reported. Because names are legitimately non-unique, the
severity is `info`, not `error` — the finding is a heads-up, not a defect.

## Check logic (pseudo code)

```
by_name = {}                              # name value -> [elements]

# helper _tagged_elements(context):
#   iterate every element under xml_index.root (document order);
#   yield (localname(el.tag), el), skipping comments/PIs (localname == "")
for (_tag, el) in _tagged_elements(context):      # tag itself is not filtered
    name = el.get("name")
    if name:                                      # present AND non-empty
        by_name.setdefault(name, []).append(el)

findings = []
for (name, els) in by_name.items():
    ids = { el.get("id") for el in els }          # set of ids (may contain None)
    if len(els) > 1 and len(ids) > 1:             # same name, >1 distinct id
        findings.append(Finding(
            message  = "name '{name}' is shared by {len(els)} elements with "
                       "different ids (lines {sourcelines}); names must never "
                       "be used as identifiers",
            location = els[0].sourceline))

return findings        # empty list ⇒ PASS
```

## Flow

```mermaid
flowchart TD
    A[Iterate all elements in document] --> B{name attribute present and non-empty?}
    B -->|no| A
    B -->|yes| C[group element under name value]
    C --> A
    A --> D[for each name group]
    D --> E{more than 1 element AND more than 1 distinct id?}
    E -->|yes| F["emit info finding (name, count, lines)"]
    E -->|no| G[PASS for this name]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <!-- ^ name "Sh-Extrude.1" is used by only this one element -->
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <!-- ^ name "Aluminum-5mm" also unique to one element — identity
                 is carried by id/GUIDRef, never by name -->
            <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Aluminum-5mm"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891">
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <!-- VIOLATION: name "Aluminum-5mm" is shared by 2 elements with
                 different ids (nplcid7, nplcid22) — a name must not be
                 relied on as an identifier (info finding) -->
            <ocx:NetArea numericvalue="165.599896" unit="Um2"/>
        </ocx:Plate>
    </ocx:ComposedOf>
</ocx:Panel>
```
