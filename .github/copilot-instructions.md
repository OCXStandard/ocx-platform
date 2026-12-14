# Copilot Instructions — ocx-platform

## Project layout

A **uv workspace** (virtual root — the root `pyproject.toml` holds only
`[tool.uv.workspace]`, shared dev deps, ruff and pytest config). Dependency
direction: `ocx-model-validator` → `ocx-geometry` → `ocx-model-core`,
`ocx-model-validator` → `ocx-rules` → `ocx-model-core` (rule checks use
geometry lazily when installed), `ocx-integrity` → `ocx-model-core`, and
`ocx-rdf` → `ocx-integrity` → `ocx-model-core`.
Rendering/tessellation (`ocx-render`, `ocx-diagnose`) lives in a separate
private repository and must not be added back here. The ocx-mcp MCP server
likewise lives in OCXStandard/ocx-mcp.

```
ocx-platform/                  ← repo / workspace root
├── pyproject.toml              ← workspace config (not a package)
├── uv.lock                     ← single lockfile for all members
├── ocx_model_validator.md
├── packages/
│   ├── ocx-model-core/         ← parse .3docx → IR; no CLI
│   │   └── src/ocx_model_core/
│   │       ├── __init__.py      ← core public API surface
│   │       ├── exeptions.py     ← exception hierarchy (note: intentional spelling)
│   │       ├── utils.py         ← MetaData helpers for xsdata dataclasses
│   │       ├── writeback.py     ← apply scantling reports to .3docx files
│   │       ├── convert.py       ← open_conversion/convert: OCX 3.x → latest (or 3.3.0rc1) schema
│   │       ├── catalogue/       ← IR passes building OCX catalogues (brackets.py: BracketCatalogue)
│   │       ├── sections/        ← bar-section contours + area/centroid (pure Python;
│   │       │                      profiles.py registry, bulb.py, holland.py shared with hp-bulb-flat)
│   │       ├── upgrade/         ← rule-driven binding → binding upgrader (rules.py, engine.py,
│   │       │                      fillers/ = plugins for new required values, entry points
│   │       │                      "ocx_model_core.fillers"; built-ins hp-bulb-flat,
│   │       │                      point-on-surface)
│   │       ├── serializers/     ← IR overlay onto the upgraded tree + choice-order restore
│   │       ├── generate_stubs.py← xsdata stub generator (repo-internal)
│   │       ├── model/
│   │       │   ├── ir/          ← IR dataclasses (IrVessel, IrPanel, …)
│   │       │   └── units.py     ← UnitConverter, build_unit_registry
│   │       ├── parsers/
│   │       │   ├── base_parser.py    ← IParser, IModuleDeclaration interfaces
│   │       │   ├── dynamic_loader.py ← DynamicLoader, DeclarationOfOcxImport
│   │       │   └── parser.py         ← OcxParser (detects version, delegates to DynamicLoader)
│   │       ├── validation/
│   │       │   └── schema.py    ← offline XSD validation (lxml + vendored schemas/)
│   │       ├── schemas/         ← vendored OCX + UnitsML XSDs (package data)
│   │       ├── _draft_bindings/ ← generated bindings for unreleased OCX drafts (ocx_330rc1); DynamicLoader fallback
│   │       └── builders/
│   │           ├── base.py      ← IOcxBuilder ABC, UnsupportedSchemaVersionError
│   │           ├── factory.py   ← get_builder(version) — _BUILDER_REGISTRY dispatch
│   │           └── v3_builder.py← OcxV3Builder (handles all v3.x)
│   ├── ocx-geometry/           ← geometry evaluation kernel (numpy, no display stack)
│   │   └── src/ocx_geometry/
│   │       ├── measure.py       ← length/area/closure measurements on the IR
│   │       ├── surfaces.py      ← IR surface → parametric surface evaluation
│   │       ├── curves.py        ← IR curve sampling / evaluation
│   │       ├── sections_2d.py   ← 2-D section profile outlines (numpy wrapper over ocx_model_core.sections)
│   │       ├── topology2d.py    ← 2-D polygon validity and splitting helpers
│   │       └── holes.py         ← hole contour resolution + placement on surfaces
│   ├── ocx-rules/              ← configurable best-practice rule engine
│   │   └── src/ocx_rules/
│   │       ├── model.py         ← RuleSpec/RuleResult/Finding/Severity/RuleStatus
│   │       ├── context.py       ← ValidationContext (lazy lxml tree + lazy IrVessel)
│   │       ├── xml_index.py     ← XmlIndex: shared identity/reference document scan
│   │       ├── catalogue.py     ← TOML rule-catalogue loader (load-time validation)
│   │       ├── primitives/      ← parameterized check primitives (PRIMITIVE_REGISTRY)
│   │       ├── manager.py       ← RuleManager: entry-point discovery + execution
│   │       ├── config.py        ← user TOML config (disable/severity/params)
│   │       ├── geometry_context.py ← GeometryContext: geometry services for checks
│   │       └── packs/best_practice/ ← built-in pack: rules/*.toml + checks/ package
│   │                              (39 of 41 rules implemented — 24 content +
│   │                              15 geometry; OCX-TOP-006/007 compartment
│   │                              rules are deferred stubs in geometry_stubs.py)
│   ├── ocx-integrity/          ← salted aspect hashes + Merkle manifest (core only)
│   │   └── src/ocx_integrity/
│   │       ├── profile.py       ← PROFILE "ocx-hash/1", ASPECTS, precision table
│   │       ├── quantize.py / canon_geom.py / jsonutil.py ← canonical values + contours
│   │       ├── records/         ← per-kind extractors → per-aspect canonical records
│   │       ├── salts.py / hashing.py ← HMAC salts, SHA-256(salt ‖ JCS payload)
│   │       ├── merkle.py        ← RFC 9162 MTH + inclusion proofs
│   │       ├── manifest.py      ← hash_vessel, Manifest build/save/load
│   │       ├── diff.py / verify.py / proof.py ← ChangeReport, disclosure bundles
│   │       └── cli.py           ← ocx-integrity entrypoint
│   ├── ocx-rdf/                ← IR → RDF engineering graph anchored to integrity hashes
│   │   └── src/ocx_rdf/
│   │       ├── iris.py          ← IriPolicy: model IRI from the vessel GUID, part IRIs from the integrity part_id
│   │       ├── mapping.py       ← declarative MAPPING table: tuple of KindMap (data only)
│   │       ├── engine.py        ← walks MAPPING → {rev}/eng graph (+ vessel node, ref-plane axis)
│   │       ├── concepts.py      ← functionType / tightness value → concept IRI
│   │       ├── integrity.py     ← manifest checks, PartState nodes + Revision → {rev}/integrity graph
│   │       ├── meta.py / convert.py / writer.py ← PROV meta, orchestration, TriG/N-Quads
│   │       ├── ontology/        ← ocxo.ttl, ocxf.ttl (generated by generate_ocxf.py), ocxi.ttl
│   │       └── cli.py           ← ocx-rdf entrypoint
│   └── ocx-model-validator/    ← reports, CLI
│       └── src/ocx_model_validator/
│           ├── __init__.py      ← re-exports the core public API (back-compat)
│           ├── cli.py           ← validator / ocx-validate entrypoint
│           ├── frame_table.py
│           ├── compartments.py  ← compartment rows (public; used by ocx-mcp)
│           └── reporting/       ← generators/ + renderers/ (rich, md, html)
└── tests/                      ← single shared test suite, run from the root
    ├── conftest.py             ← fixtures; discovers stub dirs matching ocx_\d+_stubs
    ├── stubs.py / object_stubs.py
    └── test_*.py
```

Import rule: parser/builder/IR/units/schema-validation code lives under
`ocx_model_core.*`; reporting/CLI code under `ocx_model_validator.*`;
geometry evaluation/measurement under `ocx_geometry.*`; integrity
hashing/manifest/proof code under `ocx_integrity.*` (core only — never
imports geometry). RDF mapping/ontology code lives under `ocx_rdf.*`
(integrity + core only — never imports geometry); new mapped fields go in
the `MAPPING` table, not in engine code. No tessellation or rendering code
belongs in this repo.
The MCP server lives in OCXStandard/ocx-mcp and must not be added back here.

## Build, test, and lint

All commands are run from the repo root (where `pyproject.toml` lives).

```bash
# Install (including dev dependencies)
uv sync --dev

# Run all tests
uv run pytest

# Run a single test file
uv run pytest tests/test_builders.py

# Run a single test by name
uv run pytest tests/test_builders.py::TestBuilderFactory::test_get_builder_310_returns_v3
```

## CLI

Two equivalent entrypoints are registered (`validator` and `ocx-validate`):

```bash
# Model reports (rich to stdout; markdown or html via --destination / --format)
validator report frame-table  model.3docx
validator report compartments model.3docx
validator report panels       model.3docx
validator report plates       model.3docx
validator report stiffeners   model.3docx
validator report brackets     model.3docx
validator report pillars      model.3docx
validator report all          model.3docx --destination report.md
validator report all          model.3docx --destination report.html

# Validate against the bundled OCX XSD (exit 0 valid / 1 errors / 2 cannot validate)
validator validate schema model.3docx [--max-errors N]

# Run configurable best-practice rules (exit 0 clean / 1 error findings / 2 cannot run)
validator validate rules model.3docx [--config FILE] [--category CAT] [--rule ID]

# Convert OCX 3.0.x/3.1.0/3.2.0 to the latest schema, or to the 3.3.0rc1 draft on request (exit 0 ok / 1 output invalid / 2 cannot convert / 3 cannot write)
validator convert model.3docx [-o out.3docx] [--target 3.2.0|3.3.0rc1] [--no-validate] [--force] [--no-fill NAME|all]
# … collecting identical brackets into a BracketCatalogue (3.3.0rc1 target only)
validator convert model.3docx --target 3.3.0rc1 --bracket-catalogue [--min-count N] [--catalogue-tol T]

# Integrity manifest (profile ocx-hash/1; exit 0 ok / 1 changed or invalid / 2 cannot run / 3 cannot write)
ocx-integrity keygen -o yard.key
ocx-integrity manifest model.3docx --key yard.key -o manifest.json
ocx-integrity verify model.3docx manifest.json --key yard.key
ocx-integrity prove model.3docx manifest.json --key yard.key --part ID [--aspect A]... -o bundle.json
ocx-integrity check bundle.json [--root HEX]
ocx-integrity diff old.json new.json [--format text|json]

# RDF engineering graph (exit 0 ok / 1 model does not match manifest / 2 cannot run, incl. unexpected errors / 3 cannot write)
ocx-rdf convert model.3docx -o model.trig [--manifest manifest.json | --key yard.key] [--format trig|nquads]
ocx-rdf ontology -o DIR

# Regenerate ocxf.ttl from the vendored OCX 3.2.0 XSD (repo-internal script)
uv run python -m ocx_rdf.ontology.generate_ocxf

# Generate XML test stubs from .3docx models in ./models/ (repo-internal script)
uv run python -m ocx_model_core.generate_stubs

# Wipe and regenerate all stubs
uv run python -m ocx_model_core.generate_stubs --force
```

The `models/` directory at the repo root is the source for stub generation. Place `.3docx` files there before running the stub-generation script. Generated stubs land in `tests/data/ocx_{version}_stubs/` and `tests/data/unitsml_stubs/`.

## Architecture — the parse → build pipeline

```
.3docx file
    │
    ▼
OcxParser.parse(xml_file)
    │  1. Reads schemaVersion from XML text
    │  2. Builds DeclarationOfOcxImport("ocx", version)
    │  3. DynamicLoader.import_module() → loads versioned xsdata module
    │     e.g. version "3.1.0" → module path "ocx.ocx_310.ocx_310"
    │  4. xsdata XmlParser.parse(root, OcxXml) → raw OCX root dataclass
    │
    ▼
get_builder(root.schema_version)   ← looks up _BUILDER_REGISTRY[(major, minor)]
    │
    ▼
IOcxBuilder.build(root) → IrVessel   ← schema-neutral IR
```

**Key insight**: the versioned OCX Python data-bindings (`ocx` package) are loaded at runtime, not imported statically. `DeclarationOfOcxImport` encodes the naming convention: version `"3.1.0"` → package `ocx_310` → full path `ocx.ocx_310.ocx_310`.

## IR design conventions

- `IrVessel` is the single root (`IrVessel.guidref` holds the Vessel `GUIDRef`). All structural parts (plates, stiffeners, brackets, materials, sections, compartments, pillars) are stored in **flat dicts keyed by `id`** for O(1) lookup.
- `IrPanel` holds *id references* to its children, not the child objects themselves.
- Every child carries a `ParentRef(kind=ParentKind.PANEL|VESSEL, ref=id)`.
- All IR dataclasses are **frozen** (`@dataclass(frozen=True)`).
- Every optional field defaults to `None` or `[]` — no field access ever raises `AttributeError`.
- Unit values on IR objects are raw **OCX unit id strings** (e.g. `"Umm"`, `"UNOvermm2"`). Use `UnitConverter` / `build_unit_registry` to resolve or convert to SI.

## Builder conventions

- All raw OCX attribute access in builders uses `getattr(obj, "field", None)` — never direct attribute access — so minor schema renames degrade gracefully.
- To support a new schema version family, add a new `IOcxBuilder` subclass and register it in `_BUILDER_REGISTRY` in `factory.py`.
- The `_MAJOR_FALLBACK` dict in `factory.py` handles unknown minor versions within a known major family.
- Section type detection in `OcxV3Builder` uses `_SECTION_TYPE_MAP` (substring matching on lowercased class names). More-specific keys must precede any key that is a substring of them.
- Geometry extraction uses `_pt`/`_vec` (unpack OCX `Point3D.coordinates`/`Vector3D.direction` lists into `IrPoint3D`/`IrVector3D`) and `_build_curve`/`_build_surface`, which dispatch on the lowercased OCX class name. The IR mirrors OCX field *semantics* but stays shallow — OCX wrapper elements (`SplitBy`, `TraceLine`, `MassProperties`, `XRefPlanes`, …) are flattened onto the parent IR object; deep sub-trees collapse to scalars/`Ref`s/id-lists/flat dicts.
- OCX 3.2.0 renamed/restructured several elements (`PhysicalProperties`→`MassProperties`, `Material`→`Steel`/`Aluminium`, `Origin`→`PointOnSurface` on `Plane3D`, `Occurrence` `str_*Ref` names, `UnboundedGridRef`/`UnboundedSurfaceRef`). The builder always reads the 3.2.0 name first and falls back to the 3.1.0 name; the IR follows 3.2.0 shapes (`IrMassProperties`, `IrMaterial.material_type`, `IrPlane3D.point_on_surface`).
- OCX 2.8.6 (legacy `http://data.dnvgl.com/Schemas/ocxXMLSchema` namespace) is
  handled by `Ocx286Builder` in `builders/v286_builder.py`, registered as
  `(2, 8)` with major-fallback `2`. Its element names are close enough to
  3.1.0 that the inherited v3 logic reads them, but the 2.8.6 bindings declare
  many fields as `List[...]` where 3.x has scalars; `Ocx286Builder.build`
  first runs a generic in-place normalisation pass (unwrap any field that is
  a list in 2.8.6 but a scalar in the 3.1.0 bindings), then delegates to the
  v3 build. The 2.8.6 `FrameTables` wrapper on `CoordinateSystem` is
  flattened by a small adapter. The vendored 2.8.6 XSD
  (`schemas/ocx_286/`) has its single XSD-1.1 `xs:assert` stripped so it
  compiles under lxml — see the README in that folder.
- OCX 3.3.0 is supported as the draft release candidate `3.3.0rc1`
  (namespace `//V330rc1//`, vendored in `schemas/ocx_330rc1/`). Its binding
  is not on PyPI: it is generated into `_draft_bindings/ocx_330rc1/` (see the
  README there; excluded from ruff), and `DynamicLoader` falls back to it.
  3.3 brackets are either parametric (`BracketParameters` + `LimitedBy` or
  `Support1..5Limit`) or catalogue occurrences (`CatalogueBracketRef` +
  `Transformation`); the builder copies the catalogue's scalar parameters
  onto `IrBracket` and sets `parameters_from_catalogue=True`.

## Test fixtures and stubs

- Test fixtures auto-discover stub directories matching `ocx_\d+_stubs` (digits only) under `tests/data/`. Directories with letters in the version portion (e.g. `ocx_320rc8_stubs`) are intentionally skipped by `conftest.py`.
- Stub directory naming: `ocx_{major}{minor}{patch}_stubs` — e.g. version `3.1.0` → `ocx_310_stubs`.
- Stub files: `<entity_lowercase>.3docx` for OCX entities; `<entity_lowercase>.xml` for UnitsML. No `xmlns` declarations needed — the loader injects the correct namespace.
- `conftest.py` provides `ocx_stub_version` (parametrized over all discovered versions), `stub_dir_310`, and `declaration_310`. The `_build_session(model_file)` helper in conftest parses and builds an IR in one call.
- When writing tests against raw OCX objects, use inline stub classes (see `test_builders.py`) rather than importing from the OCX package directly.

## Compatibility shim

`parsers/load_tools.py` is a legacy re-export shim. **Do not import from it in new code** — import directly from `parsers.parser`, `parsers.dynamic_loader`, or `utils` instead.

## Logging

All modules use `loguru` (`from loguru import logger`). No `print()` or stdlib `logging`.

## Exceptions

All custom exceptions are in `exeptions.py` (note: module name has a typo — do not rename):
- `XmlParserError(ValueError)` — xsdata/lxml parse failures
- `SourceError(ValueError)` — file/path issues
- `DynamicLoaderError(AttributeError)` — dynamic import failures
- `ConverterError(ValueError)` / `ConverterWarning(Warning)` — unit conversion
