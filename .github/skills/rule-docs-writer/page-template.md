# {RULE_ID} — {TITLE}

| Field | Value |
|---|---|
| Rule ID | {RULE_ID} |
| Title | {TITLE} |
| Category | {CATEGORY} |
| Severity | {SEVERITY} |
| Rule type | {custom check \| primitive `NAME`} |
| Requires | {comma-separated requires, e.g. ir, geometry} |
| Implementation | `{checks/<module>.py:<function>` or `primitives/<module>.py:<primitive>`} |
| Reviewed | no |

## Description

{What the rule protects and why, in OCX terms. Then one paragraph that
summarizes what the check actually does. Name the TOML parameters and their
default values (e.g. `tolerance_mm = 1.0`).}

## Check logic (pseudo code)

```
{function_name}(context):
    {pseudo code mirroring the real implementation, step by step;
     finding messages quoted from the code}
```

<!-- Deferred rules (callable in checks/geometry_stubs.py) add here:
### Intended logic (not yet implemented)
-->

## Flow

```mermaid
flowchart TD
    A["{selection}"] --> B[{loop}]
    B --> C{{condition}}
    C -->|violation| F["Emit finding: {message}"]
    C -->|ok| P[PASS - next element]
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/{stub}.3docx (trimmed) -->
{minimal compliant XML with a comment explaining why it passes}
```

### Violating

```xml
{the compliant example, minimally changed;
 <!-- VIOLATION: {why it fails} --> at the offending element}
```
