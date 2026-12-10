---
name: rule-docs-writer
description: Use when writing, refreshing or filling in the per-rule documentation pages of the ocx-rules best-practice pack (packages/ocx-rules/docs/rules/) — triggers "document rule OCX-…", "write the missing rule docs", "refresh stale rule docs", "update the rules documentation".
---

# rule-docs-writer

Writes `packages/ocx-rules/docs/rules/<RULE_ID>.md` pages and keeps the index
`packages/ocx-rules/docs/rules/README.md` in step with the TOML catalogue.
Pages are drafts until a human verifies them: every page you write carries
`| Reviewed | no |`.

## Inputs

- One or more rule ids (e.g. `OCX-TOP-010`), or
- `missing`: catalogue rules without a page, or
- `stale`: pages whose Title/Category/Severity/Requires/Implementation rows
  disagree with the TOML or code.

List the catalogue with:

```powershell
uv run python -c "from ocx_rules.packs.best_practice import load_pack; [print(s.rule_id, s.category, s.severity.value, s.title) for s in sorted(load_pack().rules, key=lambda s: s.rule_id)]"
```

## Guard (mandatory)

Before writing a page, read its existing `Reviewed` row. If the value starts
with `yes`, **do not overwrite it** unless the user named that exact rule id in
this request. If you do regenerate it, set `Reviewed` back to `no` and say so.

## Workflow (per rule)

1. **Catalogue entry.** Read the rule's `[[rule]]` block in
   `packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/<category>.toml`:
   id, title, description, category, severity, requires, `[rule.check]`
   (primitive or custom plus its parameters).
2. **Implementation.** For a custom check, open the callable named after the
   `:` in `checks/<module>.py` (the callable is re-exported from
   `checks/__init__.py`; find the module with grep). For a primitive, open
   `packages/ocx-rules/src/ocx_rules/primitives/`. If the callable lives in
   `checks/geometry_stubs.py`, the rule is **deferred**: write the intended
   logic under `### Intended logic (not yet implemented)`.
3. **Tests and stubs.** Read the rule's tests in
   `tests/test_rules_checks_<category>.py` (grep for the function name or rule
   id). Choose a compliant XML example from `tests/data/ocx_*_stubs/`, trimmed
   to the relevant element; derive the violating example by the smallest
   change that makes the check fail, marked `<!-- VIOLATION: … -->`.
4. **Write the page** from `.github/skills/rule-docs-writer/page-template.md`.
   - Pseudo code mirrors the real code, not the TOML description.
   - Quote finding messages from the code; do not invent parameters, messages
     or behaviour.
   - Use `ocx:` prefixes in XML and XPath, as the existing pages do.
   - `Reviewed` is `no`.
5. **Index row.** In `packages/ocx-rules/docs/rules/README.md`, the rule's
   category table must contain exactly one row:
   `| [ID](ID.md) | Title | severity | primitive\|custom | implemented\|deferred |`,
   sorted by id. Add or correct it.
6. **Verify.** Run `uv run pytest tests/test_rules_docs.py -q` and fix any
   failure before reporting.

## Report

List the pages written, any reviewed pages skipped by the guard, and remind
the user to review each page and set `| Reviewed | yes (YYYY-MM-DD, initials) |`.
