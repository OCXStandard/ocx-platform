# ocx-rules

Configurable best-practice rule engine for OCX `.3docx` models.

Rules are defined declaratively in TOML files and bind either a named check
primitive from the built-in library or a custom Python callable. A rule may
declare the schema families it applies to (`schemas = ["3.2", "3.3"]`); the
manager skips it as not applicable on models of other versions. Rule packs are
discovered through the `ocx_rules.packs` entry-point group. See
`docs/superpowers/specs/2026-10-18-ocx-rule-validation-design.md` in the repo
root for the full design.

## Rule documentation

Every rule of the built-in `best_practice` pack is documented in
[docs/rules/](docs/rules/README.md): description, check logic as pseudo code,
a flow diagram and compliant/violating XML examples. Pages are written with
the `rule-docs-writer` skill (`.github/skills/rule-docs-writer/`) and carry a
`Reviewed` marker for human sign-off.
