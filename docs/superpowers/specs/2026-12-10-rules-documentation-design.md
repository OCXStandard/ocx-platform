# Rules documentation in ocx-platform — design

## Goal

Move the best-practice rule documentation from the ocx-wiki repository
(`C:\PythonDev\ocx-wiki\out\wiki-writer\rules`) into ocx-platform, maintain it
here next to the rule pack, and link it from the repository README.

## Current state

- Source: 36 per-rule pages `OCX-<CAT>-NNN.md`, an index `README.md`, plus
  generated `combined.md`, `rules.docx`, `rules.pdf` and an `.obsidian/` folder.
- The rule catalogue (`packages/ocx-rules/src/ocx_rules/packs/best_practice/rules/*.toml`)
  declares 41 rules. Five have no page: OCX-GEO-006, OCX-PROP-006,
  OCX-TOP-010, OCX-TOP-011, OCX-TOP-012.
- Each page has a "Source wiki page" row with a wiki-relative link
  (`../slots/original.md`) that does not resolve outside ocx-wiki.
- The root README says "40 rules … 38 of the 40 implemented"; the catalogue
  has 41 rules, 39 implemented.

## Decisions

| Topic | Decision |
|---|---|
| Location | `packages/ocx-rules/docs/rules/` |
| Maintenance | A repo skill generates pages from source; a human verifies them |
| Skill location | `.github/skills/rule-docs-writer/` (versioned, shared) |
| Human sign-off | `Reviewed` row in each page's metadata table |
| Wiki links | Drop the "Source wiki page" row |
| Artefacts | Markdown only — no `combined.md`, docx, pdf, `.obsidian/` |
| Approach | Migrate existing pages + skill + coverage test |

## Layout

```
packages/ocx-rules/docs/rules/
├── README.md            index: one table per category
└── OCX-<CAT>-NNN.md     one page per rule (41 after the skill's first run)
.github/skills/rule-docs-writer/
├── SKILL.md             workflow
└── page-template.md     canonical page skeleton
tests/test_rules_docs.py coverage test
```

Links:

- Root `README.md`: the "Rule-based validation" bullet and the `ocx-rules/`
  tree entry link to `packages/ocx-rules/docs/rules/README.md`. The rule counts
  in that bullet are corrected to 41 rules / 39 implemented.
- `packages/ocx-rules/README.md`: add a "Rule documentation" link to the index.

## Page format

Unchanged from the ocx-wiki pages except for the metadata table:

| Field | Value |
|---|---|
| Rule ID | OCX-REF-004 |
| Title | … |
| Category | references |
| Severity | error |
| Rule type | primitive \| custom check |
| Requires | xml \| ir \| geometry … |
| Implementation | `checks/references.py:slot_lug_plate_refs` or primitive name |
| Reviewed | `no` \| `yes (YYYY-MM-DD, initials)` |

- The "Source wiki page" row is removed.
- Sections: `## Description`, `## Check logic (pseudo code)`, `## Flow`
  (mermaid), `## Example` with `### Compliant` / `### Violating` XML. Examples
  are taken from the test stubs, with the stub path in a comment.

Index `README.md`: an intro paragraph, then one table per category with the
columns Rule ID (link), Title, Severity, Rule type, Status
(`implemented` \| `deferred`). The intro text is adapted so it no longer refers
to "the OCX wiki" as the location.

## Migration (one-off)

1. Copy the 36 pages and `README.md` into `packages/ocx-rules/docs/rules/`.
2. Remove the "Source wiki page" row from each page.
3. Add `| Reviewed | no |` to each page. Migrated pages have not been checked
   against the current code.
4. Reconcile the index rows with the TOML: title, severity, category, and
   status (deferred = OCX-TOP-006/007).
5. Do not copy `combined.md`, `rules.docx`, `rules.pdf` or `.obsidian/`.

## Skill: `rule-docs-writer`

**Triggers:** "document rule X", "write the missing rule docs", "refresh stale
rule docs", "update the rules documentation".

**Inputs:** one or more rule ids, `missing` (catalogue rules without a page),
or `stale` (pages whose metadata disagrees with the TOML).

**Workflow per rule:**

1. Read the rule's TOML entry: id, title, description, category, severity,
   requires, check.
2. Read the implementation: the primitive in `ocx_rules/primitives/` or the
   custom function in `packs/best_practice/checks/`.
3. Read the rule's unit tests (`tests/test_rules_checks_*.py`) and pick a
   compliant example from `tests/data/ocx_*_stubs/`. The violating example is
   derived from the compliant one, with a `VIOLATION:` comment.
4. Write the page from `page-template.md` with `Reviewed: no`.
5. Add or update the rule's row in the index.
6. Run `uv run pytest tests/test_rules_docs.py`.

**Guard:** never overwrite a page whose `Reviewed` value starts with `yes`
unless the user named that rule explicitly. When a reviewed page is
regenerated, its `Reviewed` value resets to `no`.

**Content rules:** the pseudo code must reflect the actual implementation, not
the TOML description. Do not invent parameters or messages. Finding messages
are quoted from the code.

**First run:** `missing`, which writes OCX-GEO-006, OCX-PROP-006, OCX-TOP-010,
OCX-TOP-011 and OCX-TOP-012.

## Coverage test: `tests/test_rules_docs.py`

Loads the catalogue with the existing `ocx_rules.catalogue` loader and checks:

- every catalogue rule id has `OCX-…md` in the docs folder;
- there is no page for an id that is not in the catalogue;
- the index has exactly one row per catalogue rule, and the row's title and
  severity equal the TOML values;
- every page's metadata table has a `Reviewed` row with a value that starts
  with `no` or `yes`.

The test does not check prose or pseudo-code correctness. That is the human
reviewer's job.

## Out of scope

- Publishing (MkDocs, GitHub Pages), PDF/docx export.
- Changing the ocx-wiki repository; removing its copy is the owner's call.
- Rule or check code changes.

## Success criteria

- `packages/ocx-rules/docs/rules/` holds the index plus 41 pages.
- `uv run pytest tests/test_rules_docs.py` passes.
- The root README and the `ocx-rules` README link to the index, and the
  GitHub links render.
- The skill produces a page for a named rule following the template, and
  refuses to overwrite a reviewed page.
