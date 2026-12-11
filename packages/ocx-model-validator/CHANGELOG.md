# Changelog — ocx-model-validator

## 0.9.1 — 2026-12-11

### Changed

- Requires `ocx-model-core>=0.8,<0.10` and `ocx-geometry>=0.3.3,<0.5`
  (metadata only).

## 0.9.0 — 2026-12-11

### Fixed

- Rich renderer: `Badge` cells in table footer rows keep their tone colour.
- `Badge.tone` is constrained to `"error"`, `"warning"`, `"info"`; other
  values raise `ValueError` instead of rendering uncoloured.

### Added

- `validator convert --no-fill NAME|all`: disable converter fill plugins;
  the summary lists fields filled by plugins.
- `validator convert --bracket-catalogue [--min-count N] [--catalogue-tol T]`:
  collect identical brackets into a `BracketCatalogue` (target 3.3.0rc1).

### Changed

- Requires `ocx-model-core>=0.8,<0.9` (converter fillers, bracket
  catalogue), `ocx-geometry>=0.3.3,<0.4` and `ocx-rules>=0.2,<0.3`
  (`RuleResult.unchecked`).

## 0.8.0 — 2026-11-27

### Added

- `validator convert MODEL [-o OUT] [--target VERSION] [--no-validate] [--force]`:
  convert an OCX 3.x model to the latest schema (default output
  `<stem>_v320.3docx` beside the model). Exit codes: 0 converted,
  1 output invalid (kept only with `--force`), 2 cannot convert,
  3 cannot write.

### Changed

- Requires `ocx-model-core>=0.7,<0.8` (conversion API), `ocx-geometry>=0.3.2`
  and `ocx-rules>=0.1.1` (the first releases allowing ocx-model-core 0.7).

## 0.7.0 — 2026-11-17

### Removed (breaking)

- The `ocx-mcp` MCP server (`ocx_model_validator.mcp`, the `ocx-mcp`
  script and the `mcp` dependency). It now lives in
  [OCXStandard/ocx-mcp](https://github.com/OCXStandard/ocx-mcp) with the
  same five tools.

### Changed

- Compartment data extraction is public:
  `ocx_model_validator.compartments.build_compartments_block` (was the
  private `reporting.generators._compartment_data`; no alias).
- Requires `ocx-model-core>=0.6,<0.7`.

## 0.6.0 — 2026-11-16

### Changed

- **Breaking:** the rules report is one table with an expandable row per
  rule category, holding its rules and all their findings and unchecked
  elements (no cap). Status cells are colour-coded: FAILED red, findings
  yellow; a category is red when any of its rules failed.
  `validate rules --max-findings` is removed.

### Added

- Plate/stiffener/pillar reports read the builder-resolved panel
  `functionType` (`function_type_inherited` drives the parentheses
  marker); `inherited_function_cell(function_type, inherited)` signature
  changed.
- Report cells can be coloured `Badge` labels (HTML and rich renderers).
- Rule reports show unchecked elements: the JSON sidecar gains a per-result
  `unchecked` list and `summary.unchecked_elements`; the rules report shows
  them per rule. The exit code is unchanged.

### Changed

- Requires `ocx-geometry>=0.3,<0.4`.

## 0.5.0 — 2026-10-20

Initial release as a workspace package: parsing, IR, units and schema
validation were split out into `ocx-model-core`; this package keeps the
reporting, CLI and MCP layers. For the pre-split history (0.5.0 features
and earlier) see the workspace-root `CHANGELOG.md`.

### Added

- CLI with two equivalent entrypoints (`validator` / `ocx-validate`):
  - `report frame-table | compartments | panels | plates | stiffeners |
    brackets | pillars | all` — rich to stdout, markdown or HTML via
    `--destination` / `--format`.
  - `validate schema` — offline validation against the bundled OCX XSD
    (exit 0 valid / 1 errors / 2 cannot validate).
  - `validate rules` — configurable best-practice rules via `ocx-rules`
    (exit 0 clean / 1 error findings / 2 cannot run), with `--config`,
    `--category` and `--rule` filters.
- Reporting: generators plus rich, markdown and HTML renderers.
- `frame_table`: `FrameTable`, `build_frame_table`, `frame_table_block`.
- FastMCP `ocx-mcp` server with session state.
- Back-compat: `ocx_model_validator.__init__` re-exports the
  `ocx-model-core` public API.
