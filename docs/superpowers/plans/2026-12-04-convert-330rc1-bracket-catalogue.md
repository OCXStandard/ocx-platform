# Convert to OCX 3.3.0rc1 with a Bracket Catalogue — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let `validator convert` / `open_conversion` / `convert` write OCX 3.0.x–3.2.0 models as OCX **3.3.0rc1** on request. An optional catalogue pass gathers identical parametric brackets into a `ClassCatalogue/BracketCatalogue`, and the matching brackets become catalogue instances (Bracket_T branch 2).

**Architecture:** The upgrader reaches 3.3.0rc1 in two steps: source → 3.2.0 with the existing rules, then an empty additive 3.2.0 → 3.3.0rc1 hop. The engine's generic scalar→list wrapping covers the Bracket list fields. Binding modules are resolved through `DynamicLoader`, so the draft binding is found. `OcxV33rc1Serializer` extends the 3.2.0 overlay. It writes the catalogue entries and turns edited brackets into branch-2 instances. A new `postprocess` hook then moves `CatalogueBracketRef`/`Transformation` into XSD order after the choice-order restore. The catalogue pass itself (`ocx_model_core/catalogue/brackets.py`) is a pure IR → IR transformation that runs on the session IR after the baseline is captured.

**Tech Stack:** Python 3.12+, uv workspace, xsdata bindings (draft 3.3.0rc1 binding in `ocx_model_core._draft_bindings`), lxml, loguru, typer, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-04-convert-330rc1-bracket-catalogue-design.md`

---

## Conventions for every task

- Run everything from the repo root `C:\PythonDev\ocx-platform` with **uv** (`uv run pytest …`, `uv run ruff check packages tests`). The shell is PowerShell, so chain commands with `;`, not `&&`.
- Logging: `from loguru import logger`. No `print`.
- Custom exceptions come from `ocx_model_core.exeptions` (the misspelling is intentional). Everything in this feature raises `ConversionError`, which the CLI maps to exit 2.
- Tests import shared fixtures as `from tests.<module> import …`.
- Stage only the files the task names: `git add <explicit paths>`. **Never** use `git add -A` or `git add .`, because the repo has unrelated untracked files under `docs/`.
- End every commit with the trailer:
  `git commit -m "<subject>" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"`
- The pre-commit hooks run `ruff-check` and a 2048 KB large-file limit. Never commit anything from `models/`.
- The working copies use CRLF line endings. Edit them with the editor tools or Python `read_text`/`write_text`. A PowerShell `-replace` must match `\r\n`.

## Verified facts (prototyped against this codebase)

All code in this plan was run in a throwaway worktree before it was written down. The full suite passed with it: 1492 passed, 42 skipped. `ruff check packages tests` was clean.

| Fact | Consequence |
| --- | --- |
| `importlib.import_module("ocx.ocx_330rc1.ocx_330rc1")` fails because the `ocx` package has no 3.3.0rc1 module. `DynamicLoader.import_module(DeclarationOfOcxImport("ocx","3.3.0rc1"))` returns `ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1`. | `binding_module` must go through `DynamicLoader` (Task 1). |
| `DynamicLoader.import_module` **re-executes** the module on every call, which gives new class objects. | `binding_module` checks `sys.modules` under `decl.get_declaration()` first. Without that, `isinstance`/type identity between the skeleton and serializer bindings breaks. |
| A chained 3.1.0 → 3.3.0rc1 upgrade of `tests/data/convert/tr02_tc01_ae3d.3docx` produces exactly the same dropped/synthesized paths and `element_renames()` (12 renames) as the direct 3.1.0 → 3.2.0 upgrade. | The 3.2.0 → 3.3.0rc1 hop needs no rules (`RuleSet("3.2.0", {})`). |
| The engine already wraps scalar 3.2.0 fields into one-item lists when the 3.3.0rc1 field is a list: Bracket `plate_material`, `offset`, `outer_contour`, …. | No hop rules are needed for list wrapping. |
| `tests/data/convert/*.3docx` (3.0.x/3.1.0) and `models/TR02/TR02_TC08_nast.3docx` all convert to 3.3.0rc1 and pass `validate_schema` without the catalogue. TC08 gives 682 synthesized and 0 dropped. | Task 3 needs only a `target_version` override. |
| The overlay of an *edited* bracket crashes on a 3.3.0rc1 skeleton with `KeyError: 'thickness'`, because the field mappers see `PlateMaterial`/`Offset` as lists. | `serializers/fields.py` becomes list-aware: `_first` / `_store` (Task 3). |
| `latest_version()` raises `ValueError` on `int("0rc1")` once `"3.3.0rc1"` is registered. | `latest_version` skips non-numeric versions, so `--target latest` stays `3.2.0`. |
| **3.3.0rc1 Bracket_T branch 2** (`CatalogueBracketRef` + `Transformation`) **requires** `Support1Limit`, `Support2Limit` and `Support3Limit` (the `BracketSupports` group). Branch 2 has no `LimitedBy`, no `UnboundedGeometry` and no `BracketParameters`. | The catalogue pass synthesizes three `FreeEdgeCurve3D` line supports when a bracket has none, and skips brackets with `LimitedBy`. See Spec deviations. |
| In the binding, `BracketT` lists `catalogue_bracket_ref` / `transformation` **after** `plate_material`/`offset`/`outer_contour`, so xsdata writes them in an order the XSD rejects. | A `postprocess` lxml step moves them in front of `PlateMaterial`. The final order is `MassProperties, CatalogueBracketRef, Transformation, PlateMaterial, Offset, OuterContour, Support1Limit, Support2Limit, Support3Limit`. |
| The `CatalogueBracketRef` binding defaults `ref_type` to `RefTypeValue.OCX_CATALOGUE_BRACKET`. | `new_binding` already fills it. |
| Every curve id (`Line3D`, `NURBS3D`, `CompositeCurve3D`, `FreeEdgeCurve3D`) is a required, unique `xs:ID`. | Catalogue contours get ids `<entry>_contour[_k]`. Supports get `<bracket>_support<k>` / `<bracket>_s<k>`. |
| `CatalogueBracketParameters.number_of_supports` / `bracket_shape` are optional in the binding, and the output validated with both set to `None`. | They are written only when the IR has them. |
| TC08 (3.1.0) holds 63 plates, 54 stiffeners, 35 panels and 112 brackets in 4 designs. All brackets are orthogonal, and each design's NURBS contours are identical in the local frame. | The catalogue pass gives 4 entries with 27/56/28/1 instances (112 in total), 0 skipped, 112 synthesized supports and 112 dropped planes. The written file is XSD-valid and re-parses with 112 catalogue refs and unchanged plate/stiffener/panel/bracket counts. |
| After re-parsing, a catalogue instance has `origin is None`, because the builder copies only scalar parameters from the catalogue entry. | Tests check `transformation`, `catalogue_bracket_ref` and `arm_length_u`, not `origin`. |
| The full suite takes about 170 s. Baseline: 1492 passed, 42 skipped, 7 deselected (with this feature). | Use targeted test runs per task and the full suite in Task 8 only. |

## Spec deviations

1. **Placeholder supports (not in the spec).** Branch 2 requires `Support1Limit..Support3Limit`. Instances without IR supports get three `FreeEdgeCurve3D` `Line3D` supports along the nominal triangle sides:
   - C1 = Origin, C2 = C1 + armU·U, C3 = C1 + armV·V.
   - S1 runs C1→C2, S2 runs C2→C3 and S3 runs C3→C1, which is counter-clockwise about U×V as the XSD documentation describes.

   These are listed in `CatalogueReport.synthesized_supports` and printed by the CLI. Skipping such brackets instead would catalogue 0 of TC08's 112 brackets.
2. **New skip reason `limited_by`.** Branch 2 has no `LimitedBy`. The IR now parses `LimitedBy` for 3.0–3.2 too, so brackets that carry it stay parametric.
3. **What `contour_mismatch` means.** The spec puts the contour in the grouping key, so with `min_count=1` a different contour simply forms its own entry. `contour_mismatch` is therefore reported only for a group below `min_count` whose *parameters* equal those of an accepted entry. Every other group below `min_count` gets `below_min_count`.
4. **`CatalogueReport.dropped_planes`.** This field is added so that the dropped `UnboundedGeometry` is reported, as the spec asks.
5. **`IOcxSerializer.postprocess(xml) -> bytes` hook.** The spec says "an lxml step after `restore_choice_order`". It is implemented as a serializer hook, whose default is identity, and `ConversionSession.to_xml` calls it.
6. **List-aware `serializers/fields.py`.** This is needed for *any* bracket edit on a 3.3.0rc1 target. It is not mentioned in the spec.
7. **`catalogue_brackets()` may run only once per session.** A second call raises `ConversionError`.

## File map

| File | Responsibility |
| --- | --- |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py` (modify) | `binding_module` through `DynamicLoader`. `Upgrader` chains a previous hop for chained targets and merges its reports and renames. |
| `packages/ocx-model-core/src/ocx_model_core/upgrade/rules.py` (modify) | `CHAINED_TARGETS`, `HOP_RULESETS`, and `ruleset()` serving the hop. |
| `packages/ocx-model-core/src/ocx_model_core/serializers/factory.py` (modify) | Registers `"3.3.0rc1"`. `latest_version()` skips release candidates. |
| `packages/ocx-model-core/src/ocx_model_core/serializers/fields.py` (modify) | `set_field` / `set_ref` / `ensure` handle list-typed fields by using item 0. |
| `packages/ocx-model-core/src/ocx_model_core/serializers/base.py` (modify) | Non-abstract `postprocess` hook. |
| `packages/ocx-model-core/src/ocx_model_core/serializers/v33rc1_serializer.py` (create) | `OcxV33rc1Serializer`: target version, BracketCatalogue writing, branch-2 instances, and the element reorder in `postprocess`. |
| `packages/ocx-model-core/src/ocx_model_core/catalogue/__init__.py` (create) | Public re-exports. |
| `packages/ocx-model-core/src/ocx_model_core/catalogue/brackets.py` (create) | `build_bracket_catalogue` (pure IR pass), `CatalogueReport`, `CatalogueEntry`, `SkippedBracket`, `SKIP_REASONS`. |
| `packages/ocx-model-core/src/ocx_model_core/convert.py` (modify) | `postprocess` call. `ConversionSession.catalogue_brackets`, `ConversionResult.catalogue`, and `convert(bracket_catalogue=…)`. |
| `packages/ocx-model-validator/src/ocx_model_validator/cli.py` (modify) | The `--bracket-catalogue`, `--min-count` and `--catalogue-tol` flags and the summary output. |
| `tests/test_upgrade.py` (modify) | Binding lookup and chained-hop tests. |
| `tests/ocx310_bracket_fixtures.py` (create) | An in-code 3.1.0 model, built from the `ocx_310` root stub, with 4 brackets: 2 of design A, 1 of design B and 1 non-orthogonal. |
| `tests/test_convert_330rc1.py` (create) | Conversion, catalogue round trip, element order, API, CLI and the opt-in TC08 acceptance test. |
| `tests/test_bracket_catalogue.py` (create) | Unit tests of the catalogue pass on hand-built IR. |
| `packages/ocx-model-core/CHANGELOG.md`, `.github/copilot-instructions.md`, `README.md` (modify) | Docs. |

---

### Task 1: Resolve binding modules through `DynamicLoader`

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py` (imports, `binding_module`)
- Test: `tests/test_upgrade.py` (append)

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_upgrade.py`. It already imports `pytest`, `ConversionError`, `DeclarationOfOcxImport`, `OcxParser`, `Upgrader`, `binding_module`, `ruleset` and `DATA`.

```python

DRAFT_330RC1 = "ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1"


def _tc01():
    return OcxParser().parse(str(DATA / "convert" / "tr02_tc01_ae3d.3docx"))


def test_binding_module_resolves_the_draft_330rc1_binding():
    assert binding_module("3.3.0rc1").__name__ == DRAFT_330RC1


def test_binding_module_unknown_version_raises():
    with pytest.raises(ConversionError, match="no OCX 9.9.9 binding"):
        binding_module("9.9.9")
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_upgrade.py -k binding_module -v`
Expected: both FAIL with `ModuleNotFoundError: No module named 'ocx.ocx_330rc1'` and `'ocx.ocx_999'`.

- [ ] **Step 3: Implement.** In `engine.py`:
  - Replace `import importlib` with `import sys`, keeping the imports alphabetical: `dataclasses, enum, re, sys, types, typing`.
  - Add the loader import below the `exeptions` import:

```python
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader
```

Replace `binding_module` with:

```python
def binding_module(version: str) -> types.ModuleType:
    """The versioned xsdata module, e.g. ``ocx.ocx_320.ocx_320``.

    Resolved through :class:`DynamicLoader`, so a draft binding under
    ``ocx_model_core._draft_bindings`` stands in for a module the installed
    ``ocx`` package lacks; an already loaded module is reused.
    """
    decl = DeclarationOfOcxImport("ocx", version)
    module = sys.modules.get(decl.get_declaration())
    if module is None:
        try:
            module = DynamicLoader.import_module(decl)
        except ModuleNotFoundError:
            module = None
    if module is None:
        raise ConversionError(f"no OCX {version} binding available")
    return module
```

The `sys.modules` lookup matters because `DynamicLoader.import_module` re-executes the module. Without the lookup, every call would create fresh binding classes.

- [ ] **Step 4: Run the tests.**

Run: `uv run pytest tests/test_upgrade.py tests/test_convert.py tests/test_serializers.py -q`
Expected: all pass.

- [ ] **Step 5: Commit.**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py tests/test_upgrade.py
git commit -m "feat(upgrade): resolve binding modules via DynamicLoader (draft 3.3.0rc1)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: Chained 3.2.0 → 3.3.0rc1 upgrade hop

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/rules.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py` (`Upgrader.__init__`, `upgrade`, `element_renames`)
- Test: `tests/test_upgrade.py` (append)

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_upgrade.py`:

```python


def test_ruleset_330rc1_hop_starts_at_320():
    assert ruleset("3.2.0", "3.3.0rc1").source_version == "3.2.0"
    with pytest.raises(ConversionError, match="for target '3.3.0rc1'"):
        ruleset("3.1.0", "3.3.0rc1")


def test_upgrade_310_to_330rc1_chains_through_320():
    direct = Upgrader("3.1.0", "3.2.0")
    direct.upgrade(_tc01())
    chained = Upgrader("3.1.0", "3.3.0rc1")
    out = chained.upgrade(_tc01())
    assert type(out).__module__ == DRAFT_330RC1
    assert out.schema_version == "3.3.0rc1"
    assert [r.path for r in chained.dropped] == [r.path for r in direct.dropped]
    assert [r.path for r in chained.synthesized] == [r.path for r in direct.synthesized]
    assert chained.element_renames() == direct.element_renames()


def test_upgrade_320_bracket_to_330rc1_wraps_list_fields():
    decl = DeclarationOfOcxImport(name="ocx", version="3.2.0")
    src = OcxParser().parse_from_string(
        xml_str=(DATA / "ocx_320_stubs" / "bracket.3docx").read_text(encoding="utf-8"),
        declaration=decl)
    out = Upgrader("3.2.0", "3.3.0rc1").upgrade(src)
    assert type(out).__module__ == DRAFT_330RC1
    assert len(out.plate_material) == 1
    assert len(out.outer_contour) == 1
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_upgrade.py -k "330rc1" -v`
Expected: the three new tests FAIL with `ConversionError: unsupported target version '3.3.0rc1'`.

- [ ] **Step 3: Implement `rules.py`.**
  - Directly below `TARGET_VERSION = "3.2.0"`, add:

```python

# Targets reached through TARGET_VERSION: target -> the version its hop starts from.
CHAINED_TARGETS: dict[str, str] = {"3.3.0rc1": TARGET_VERSION}
```

  - Directly above `def ruleset(`, add:

```python
# 3.2.0 -> 3.3.0rc1 is additive: no renames or drops. Scalar 3.2.0 fields
# that are lists in 3.3.0rc1 (Bracket PlateMaterial/Offset/OuterContour/...,
# EndCut FeatureCope) are wrapped by the engine.
HOP_RULESETS: dict[tuple[str, str], RuleSet] = {
    ("3.2.0", "3.3.0rc1"): RuleSet("3.2.0", {}),
}


```

  - Change the start of `ruleset` as shown below. Keep the rest of the function as it is:

```python
def ruleset(source_version: str, target_version: str = TARGET_VERSION) -> RuleSet:
    """Rules of the single hop *source_version* -> *target_version*."""
    if target_version in CHAINED_TARGETS:
        try:
            return HOP_RULESETS[(source_version, target_version)]
        except KeyError:
            raise ConversionError(
                f"unsupported source version {source_version!r} "
                f"for target {target_version!r}") from None
    if target_version != TARGET_VERSION:
        raise ConversionError(f"unsupported target version {target_version!r}")
```

- [ ] **Step 4: Implement `engine.py`.**
  - Add `CHAINED_TARGETS,` as the first name in the `from ocx_model_core.upgrade.rules import (` list.
  - In `Upgrader.__init__`, replace

```python
        self.synthesized: list[SynthesizedField] = []
        if self.same:
            return
        self.rules = ruleset(source_version, target_version)
```

with

```python
        self.synthesized: list[SynthesizedField] = []
        # A chained target (3.3.0rc1) is reached via its predecessor (3.2.0).
        self._previous: Upgrader | None = None
        if self.same:
            return
        via = CHAINED_TARGETS.get(target_version)
        if via is not None and source_version != via:
            self._previous = Upgrader(source_version, via)
            source_version = via
        self.rules = ruleset(source_version, target_version)
```

Any following lines that use `source_version` (`self.src = binding_module(source_version)`, …) now refer to the hop's start version. That is intended.

  - In `upgrade`, replace

```python
        if self.same:
            return obj
        out = self._value(obj, None, type(obj).__name__, (None, False))
```

with

```python
        if self.same:
            return obj
        if self._previous is not None:
            obj = self._previous.upgrade(obj)
            self.dropped[:0] = self._previous.dropped
            self.synthesized[:0] = self._previous.synthesized
            self._previous.dropped, self._previous.synthesized = [], []
        out = self._value(obj, None, type(obj).__name__, (None, False))
```

  - At the end of `element_renames`, replace the final `        return out` with

```python
        if self._previous is None:
            return out
        # Compose: earlier-hop renames, re-mapped through this hop's renames.
        composed = {key: out.get((key[0], mid), out.get((None, mid), mid))
                    for key, mid in self._previous.element_renames().items()}
        return {**out, **composed}
```

- [ ] **Step 5: Run the tests.**

Run: `uv run pytest tests/test_upgrade.py tests/test_convert.py -q`
Expected: all pass. The existing 3.2.0 behaviour is unchanged.

- [ ] **Step 6: Commit.**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/upgrade/rules.py packages/ocx-model-core/src/ocx_model_core/upgrade/engine.py tests/test_upgrade.py
git commit -m "feat(upgrade): chain a 3.2.0 -> 3.3.0rc1 hop for the draft target" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: 3.3.0rc1 serializer target and list-aware field writers

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/serializers/v33rc1_serializer.py` (minimal version for now; Task 5 replaces it)
- Modify: `packages/ocx-model-core/src/ocx_model_core/serializers/factory.py`
- Modify: `packages/ocx-model-core/src/ocx_model_core/serializers/fields.py`
- Create: `tests/ocx310_bracket_fixtures.py`
- Create: `tests/test_convert_330rc1.py`

- [ ] **Step 1: Create the in-code 3.1.0 bracket fixture** `tests/ocx310_bracket_fixtures.py`. It inserts four `Bracket` elements into the `ocx_310` root stub. Design A appears twice (BKA1 in the XZ plane and BKA2 in the YZ plane), design B once (BKB1), and BKX1 is non-orthogonal. The source model is XSD-valid 3.1.0.

```python
"""An in-code OCX 3.1.0 model with brackets, for the 3.3.0rc1 catalogue tests.

The full 3.1.0 stub (TR02_TC01) gets four parametric brackets injected into
the ``ComposedOf`` of panel ``ID46``: two of design A, one of design B and
one non-orthogonal bracket. Coordinates are in mm (unit ``u2``).
"""
from __future__ import annotations

from pathlib import Path

DATA = Path(__file__).parent / "data"
STUB_310 = DATA / "ocx_310_stubs" / "ocxxml.3docx"
MATERIAL_ID = "ID72"
MATERIAL_GUID = "{20882DD9-9BFE-4F1A-8C01-15AED90C6204}"

Vec = tuple[float, float, float]

# (id, origin, U, V, arm U, arm V) — A twice, B once, one non-orthogonal
BRACKETS: tuple[tuple[str, Vec, Vec, Vec, float, float], ...] = (
    ("BKA1", (1000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), 300.0, 300.0),
    ("BKA2", (4000.0, 2000.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), 300.0, 300.0),
    ("BKB1", (6000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), 400.0, 250.0),
    ("BKX1", (8000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.6, 0.0, 0.8), 300.0, 300.0),
)
CATALOGUED = ("BKA1", "BKA2", "BKB1")
NON_ORTHOGONAL = "BKX1"


def _add(a: Vec, b: Vec, s: float = 1.0) -> Vec:
    return (a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2])


def _xyz(p: Vec) -> str:
    return " ".join(repr(round(c, 9)) for c in p)


def _line(lid: str, s: Vec, e: Vec) -> str:
    length = sum((e[i] - s[i]) ** 2 for i in range(3)) ** 0.5
    return f"""
          <ocx:Line3D id="{lid}" is2D="false">
            <ocx:CurveLength numericvalue="{length!r}" unit="u2"/>
            <ocx:StartPoint coordinates="{_xyz(s)}" unit="u2"/>
            <ocx:EndPoint coordinates="{_xyz(e)}" unit="u2"/>
          </ocx:Line3D>"""


def bracket_xml(bid: str, origin: Vec, u: Vec, v: Vec, arm_u: float, arm_v: float) -> str:
    """A 3.1.0 parametric bracket with a triangular contour C1→C2→C3→C1."""
    c1, c2, c3 = origin, _add(origin, u, arm_u), _add(origin, v, arm_v)
    normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return f"""
        <ocx:Bracket id="{bid}" ocx:GUIDRef="{{00000000-0000-4000-8000-{bid.encode().hex():0>12}}}">
          <ocx:PhysicalProperties>
            <ocx:DryWeight numericvalue="3.5" unit="u8"/>
            <ocx:CenterOfGravity coordinates="{_xyz(c1)}" unit="u2"/>
          </ocx:PhysicalProperties>
          <ocx:BracketParameters ocx:hasEdgeReinforcement="false">
            <ocx:ArmLengthU numericvalue="{arm_u!r}" unit="u2"/>
            <ocx:ArmLengthV numericvalue="{arm_v!r}" unit="u2"/>
            <ocx:UDirection direction="{_xyz(u)}"/>
            <ocx:VDirection direction="{_xyz(v)}"/>
            <ocx:Origin coordinates="{_xyz(origin)}" unit="u2"/>
          </ocx:BracketParameters>
          <ocx:PlateMaterial localRef="{MATERIAL_ID}" ocx:GUIDRef="{MATERIAL_GUID}" ocx:refType="ocx:Material">
            <ocx:Thickness numericvalue="10.0" unit="u2"/>
          </ocx:PlateMaterial>
          <ocx:Offset numericvalue="0.0" unit="u2"/>
          <ocx:OuterContour>{_line(bid + "_l1", c1, c2)}{_line(bid + "_l2", c2, c3)}{_line(bid + "_l3", c3, c1)}
          </ocx:OuterContour>
          <ocx:UnboundedGeometry>
            <ocx:Plane3D id="{bid}_pl">
              <ocx:Origin coordinates="{_xyz(origin)}" unit="u2"/>
              <ocx:Normal direction="{_xyz(normal)}"/>
            </ocx:Plane3D>
          </ocx:UnboundedGeometry>
        </ocx:Bracket>"""


def model_310_with_brackets() -> str:
    """The 3.1.0 full stub with :data:`BRACKETS` in panel ``ID46``'s ``ComposedOf``."""
    text = STUB_310.read_text(encoding="utf-8")
    brackets = "".join(bracket_xml(*b) for b in BRACKETS)
    marker = "</ocx:ComposedOf>"
    assert text.count(marker) == 1
    return text.replace(marker, brackets + "\n            " + marker)


def write_model_310_with_brackets(path: Path) -> Path:
    path.write_text(model_310_with_brackets(), encoding="utf-8")
    return path
```

- [ ] **Step 2: Write the failing tests.** Create `tests/test_convert_330rc1.py`:

```python
"""Convert 3.x models to OCX 3.3.0rc1, with and without a bracket catalogue."""
from __future__ import annotations

from pathlib import Path

import pytest
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.factory import latest_version

from tests.ocx310_bracket_fixtures import write_model_310_with_brackets

CONVERT_MODELS = sorted((Path(__file__).parent / "data" / "convert").glob("*.3docx"))


def _ir(path: Path):
    root = OcxParser().parse(str(path))
    return root.schema_version, get_builder(root.schema_version).build(root)


@pytest.fixture()
def model(tmp_path: Path) -> Path:
    return write_model_310_with_brackets(tmp_path / "brackets_310.3docx")


@pytest.mark.parametrize("src", CONVERT_MODELS, ids=lambda p: p.stem)
def test_convert_to_330rc1_is_valid(src, tmp_path):
    result = convert(src, tmp_path / "out.3docx", target="3.3.0rc1")
    assert result.valid is True, result.error_count
    assert result.target_version == "3.3.0rc1"
    assert _ir(tmp_path / "out.3docx")[0] == "3.3.0rc1"


def test_latest_target_is_still_320():
    assert latest_version() == "3.2.0"


def test_bracket_model_without_catalogue_keeps_parametric_brackets(model, tmp_path):
    out = tmp_path / "plain.3docx"
    assert convert(model, out, target="3.3.0rc1").valid is True
    _, ir = _ir(out)
    assert ir.bracket_catalogue is None
    assert all(b.catalogue_bracket_ref is None for b in ir.brackets.values())


def test_bracket_thickness_edit_on_330rc1_target(model, tmp_path):
    # Bracket PlateMaterial/Offset are lists in 3.3.0rc1; the mappers write item 0.
    session = open_conversion(model, target="3.3.0rc1")
    session.ir.brackets["BKA1"].thickness = Quantity(12.0, "u2")
    session.ir.brackets["BKA1"].offset = Quantity(5.0, "u2")
    result = session.write(tmp_path / "edited.3docx")
    assert result.valid is True and result.overlaid == 1
    _, ir = _ir(tmp_path / "edited.3docx")
    assert ir.brackets["BKA1"].thickness == Quantity(12.0, "u2")
    assert ir.brackets["BKA1"].offset == Quantity(5.0, "u2")
```

- [ ] **Step 3: Run them to confirm they fail.**

Run: `uv run pytest tests/test_convert_330rc1.py -v`
Expected: every test that converts FAILS with `ConversionError: unsupported target version '3.3.0rc1'; supported: 3.2.0`. `test_latest_target_is_still_320` already passes and guards the next step.

- [ ] **Step 4: Register the serializer.** Create `serializers/v33rc1_serializer.py`:

```python
"""OCX 3.3.0rc1 (draft) serializer: the 3.2.0 overlay onto the 3.3.0rc1 binding."""
from __future__ import annotations

from ocx_model_core.serializers.v32_serializer import OcxV32Serializer


class OcxV33rc1Serializer(OcxV32Serializer):
    def target_version(self) -> str:
        return "3.3.0rc1"
```

In `serializers/factory.py`, add the import and the registry entry, and replace `latest_version`:

```python
from ocx_model_core.serializers.v33rc1_serializer import OcxV33rc1Serializer

_SERIALIZER_REGISTRY: dict[str, type[IOcxSerializer]] = {
    "3.2.0": OcxV32Serializer,
    "3.3.0rc1": OcxV33rc1Serializer,
}


def latest_version() -> str:
    """Highest registered release target version (release candidates are skipped)."""
    releases = [v for v in _SERIALIZER_REGISTRY if all(p.isdigit() for p in v.split("."))]
    return max(releases, key=lambda v: tuple(int(p) for p in v.split(".")))
```

- [ ] **Step 5: Run the tests again.**

Run: `uv run pytest tests/test_convert_330rc1.py -v`
Expected: everything passes except `test_bracket_thickness_edit_on_330rc1_target`, which FAILS with `KeyError: 'thickness'`. The Bracket `PlateMaterial`/`Offset` fields are lists in 3.3.0rc1.

- [ ] **Step 6: Make `serializers/fields.py` list-aware.** Change the engine import to

```python
from ocx_model_core.upgrade.engine import _is_list, hint_members
```

Then replace `set_field`, `set_ref` and `ensure` (the end of the file) with:

```python
def _first(obj: Any, name: str) -> Any:
    """``obj.name``, or its first item when the field is a list."""
    current = getattr(obj, name)
    if isinstance(current, list):
        return current[0] if current else None
    return current


def _store(obj: Any, name: str, value: Any) -> None:
    """``obj.name = value``, wrapped into a one-item list for list fields."""
    if _is_list(type_hints(type(obj))[name]):
        value = [] if value is None else [value]
    setattr(obj, name, value)


def set_field(obj: Any, name: str, value: Any) -> None:
    """``obj.name = value`` converted to the field's binding type."""
    _store(obj, name, to_binding(value, type_hints(type(obj))[name]))


def set_ref(obj: Any, name: str, ref: Ref | None) -> None:
    """Set the ``localRef``/``GUIDRef`` of the ref element ``obj.name``.

    The ref element is often also a container (e.g. ``PlateMaterial`` holds the
    thickness), so a ``None`` ref only clears ``local_ref``/``guidref`` of an
    existing element and never deletes it; XSD validation at write time reports
    the then-missing required ref. List fields (OCX 3.3 ``Bracket``) use their
    first item.
    """
    current = _first(obj, name)
    if ref is None:
        if current is not None:
            current.local_ref = None
            current.guidref = None
        return
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        _store(obj, name, current)
    current.local_ref = ref.local_ref
    current.guidref = ref.guidref


def ensure(obj: Any, name: str) -> Any:
    """``obj.name`` (its first item for list fields), created empty when absent."""
    current = _first(obj, name)
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        _store(obj, name, current)
    return current
```

Scalar fields (every 3.2.0 field) behave exactly as before.

- [ ] **Step 7: Run the tests.**

Run: `uv run pytest tests/test_convert_330rc1.py tests/test_upgrade.py tests/test_convert.py tests/test_serializers.py -q`
Expected: all pass.

- [ ] **Step 8: Commit.**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/serializers/v33rc1_serializer.py packages/ocx-model-core/src/ocx_model_core/serializers/factory.py packages/ocx-model-core/src/ocx_model_core/serializers/fields.py tests/ocx310_bracket_fixtures.py tests/test_convert_330rc1.py
git commit -m "feat(convert): OCX 3.3.0rc1 conversion target (explicit only)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: The bracket catalogue pass (pure IR)

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/catalogue/__init__.py`
- Create: `packages/ocx-model-core/src/ocx_model_core/catalogue/brackets.py`
- Test: `tests/test_bracket_catalogue.py`

How it works:
- A bracket is a candidate when it has `origin`, `u_direction`, `v_direction` and both arm lengths, and has no `catalogue_bracket_ref` yet.
- Each candidate is checked in this order, and the first failure is its skip reason: `edge_reinforcement`, `limited_by`, `non_orthogonal`, `unsupported_contour`, `contour_not_planar`.
- The contour is mapped to the bracket's local frame (U, V, U×V), in metres for comparison and in the origin unit for output.
- Candidates are grouped greedily against each group's first member. The exact parts of the key must be equal, and the numeric parts must agree within `tol` in SI.

- [ ] **Step 1: Write the failing tests.** Create `tests/test_bracket_catalogue.py`:

```python
"""Bracket-catalogue pass: group identical parametric brackets (IR → IR)."""
from __future__ import annotations

import pytest
from ocx_model_core.catalogue import SkippedBracket, build_bracket_catalogue
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrCompositeCurve3D,
    IrLimitedByRef,
    IrLine3D,
    IrNurbs3D,
    IrPlane3D,
    IrPoint3D,
    IrUnit,
    IrVector3D,
    IrVessel,
    ParentKind,
    ParentRef,
    Quantity,
)

UNITS = {
    "Um": IrUnit("Um", "meter", "m", "D_L", 1.0, "m"),
    "Umm": IrUnit("Umm", "millimeter", "mm", "D_L", 0.001, "m"),
}


def _triangle(origin, u, v, arm_u, arm_v, unit, lift=0.0):
    """C1→C2→C3→C1 in global coordinates; *lift* moves C3 along U×V."""
    w = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])

    def pt(a, b, c=0.0):
        return IrPoint3D(*(origin[i] + a * u[i] + b * v[i] + c * w[i] for i in range(3)), unit)

    pts = [pt(0, 0), pt(arm_u, 0), pt(0, arm_v, lift)]
    return IrCompositeCurve3D(curve_length=None, segments=[
        IrLine3D(curve_length=None, start=pts[k], end=pts[(k + 1) % 3]) for k in range(3)])


def bracket(bid, origin=(0.0, 0.0, 0.0), u=(1.0, 0.0, 0.0), v=(0.0, 1.0, 0.0),
            arm_u=300.0, arm_v=300.0, unit="Umm", lift=0.0, **kw):
    fields = dict(
        id=bid, parent_ref=ParentRef(ParentKind.PANEL, "p1"),
        arm_length_u=Quantity(arm_u, unit), arm_length_v=Quantity(arm_v, unit),
        origin=IrPoint3D(*origin, unit), udirection=IrVector3D(*u), vdirection=IrVector3D(*v),
        outer_contour=_triangle(origin, u, v, arm_u, arm_v, unit, lift),
        plane=IrPlane3D(id=f"{bid}_pl", point_on_surface=IrPoint3D(*origin, unit)))
    fields.update(kw)
    return IrBracket(**fields)


def vessel(*brackets: IrBracket) -> IrVessel:
    ir = IrVessel(id="v1")
    ir.unit_registry.update(UNITS)
    ir.brackets.update({b.id: b for b in brackets})
    return ir


def _two_designs() -> IrVessel:
    return vessel(
        bracket("A1"),
        bracket("A2", origin=(5000.0, 0.0, 0.0), u=(0.0, 1.0, 0.0), v=(0.0, 0.0, 1.0)),
        bracket("B1", origin=(0.0, 5000.0, 0.0), arm_u=400.0, arm_v=250.0))


def test_identical_brackets_form_one_entry_per_design():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    assert [(e.id, e.name, e.instances) for e in report.entries] == [
        ("cbkt_1", "CB_300x300_1", ("A1", "A2")), ("cbkt_2", "CB_400x250_2", ("B1",))]
    assert report.instance_count == 3
    assert report.skipped == []
    assert list(ir.bracket_catalogue.brackets) == ["cbkt_1", "cbkt_2"]


def test_instances_reference_their_entry_and_keep_their_placement():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    a2 = ir.brackets["A2"]
    entry = report.entries[0]
    assert a2.catalogue_bracket_ref.local_ref == "cbkt_1"
    assert a2.catalogue_bracket_ref.guidref == entry.guidref
    assert a2.parameters_from_catalogue is True
    assert a2.transformation.origin == IrPoint3D(5000.0, 0.0, 0.0, "Umm")
    assert a2.transformation.primary_axis == IrVector3D(0.0, 1.0, 0.0)
    assert a2.transformation.secondary_axis == IrVector3D(0.0, 0.0, 1.0)
    assert a2.plane is None
    assert sorted(report.dropped_planes) == ["A1", "A2", "B1"]


def test_instances_get_three_placeholder_supports_along_the_nominal_sides():
    ir = _two_designs()
    report = build_bracket_catalogue(ir)
    supports = ir.brackets["A2"].supports
    assert [s.position for s in supports] == [1, 2, 3]
    assert {s.ref.ref_type for s in supports} == {"FreeEdgeCurve3D"}
    s1, s2, s3 = (s.ref.curve for s in supports)
    assert (s1.start, s1.end) == (IrPoint3D(5000.0, 0.0, 0.0, "Umm"),
                                  IrPoint3D(5000.0, 300.0, 0.0, "Umm"))
    assert (s2.start, s2.end) == (s1.end, IrPoint3D(5000.0, 0.0, 300.0, "Umm"))
    assert (s3.start, s3.end) == (s2.end, s1.start)
    assert s1.curve_length == Quantity(300.0, "Umm")
    assert s2.curve_length.value == pytest.approx(300.0 * 2 ** 0.5)
    assert sorted(report.synthesized_supports) == ["A1", "A2", "B1"]


def test_entry_parameters_and_contour_are_in_the_local_frame():
    ir = _two_designs()
    build_bracket_catalogue(ir)
    entry = ir.bracket_catalogue.brackets["cbkt_1"]
    assert entry.origin == IrPoint3D(0.0, 0.0, 0.0, "Umm")
    assert (entry.udirection, entry.vdirection) == (IrVector3D(1.0, 0.0, 0.0),
                                                    IrVector3D(0.0, 1.0, 0.0))
    assert entry.arm_length_u == Quantity(300.0, "Umm")
    first = entry.outer_contour.segments[0]
    assert (first.start, first.end) == (IrPoint3D(0.0, 0.0, 0.0, "Umm"),
                                        IrPoint3D(300.0, 0.0, 0.0, "Umm"))


def test_values_are_compared_in_si_units():
    ir = vessel(bracket("A1"),
                bracket("A2", origin=(5.0, 0.0, 0.0), arm_u=0.3, arm_v=0.3, unit="Um"))
    report = build_bracket_catalogue(ir)
    assert [e.instances for e in report.entries] == [("A1", "A2")]


@pytest.mark.parametrize(("tol", "entries"), [(1e-6, 1), (1e-7, 2)])
def test_tolerance(tol, entries):
    ir = vessel(bracket("A1"), bracket("A2", arm_u=300.0005))  # 0.5 µm apart
    assert len(build_bracket_catalogue(ir, tol=tol).entries) == entries


@pytest.mark.parametrize(("kw", "reason"), [
    ({"v": (0.6, 0.8, 0.0)}, "non_orthogonal"),
    ({"lift": 10.0}, "contour_not_planar"),
    ({"has_edge_reinforcement": True}, "edge_reinforcement"),
    ({"flange_width": Quantity(50.0, "Umm")}, "edge_reinforcement"),
    ({"outer_contour": IrLine3D(curve_length=None, start=IrPoint3D(0, 0, 0, "Umm"),
                                end=IrPoint3D(1, 0, 0, "Umm"))}, "unsupported_contour"),
    ({"outer_contour": None}, "unsupported_contour"),
    ({"limited_by": [IrLimitedByRef(ref_type="PanelRef", local_ref="p1")]}, "limited_by"),
])
def test_non_conforming_brackets_stay_parametric(kw, reason):
    ir = vessel(bracket("A1"), bracket("X1", **kw))
    report = build_bracket_catalogue(ir)
    assert report.skipped == [SkippedBracket("X1", reason)]
    assert ir.brackets["X1"].catalogue_bracket_ref is None
    assert ir.brackets["X1"].plane is not None


def test_min_count_and_contour_mismatch():
    ir = vessel(bracket("A1"), bracket("A2", origin=(1000.0, 0.0, 0.0)),
                bracket("A3", outer_contour=_triangle((0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
                                                      (0.0, 1.0, 0.0), 300.0, 280.0, "Umm")),
                bracket("B1", arm_u=400.0))
    report = build_bracket_catalogue(ir, min_count=2)
    assert [e.instances for e in report.entries] == [("A1", "A2")]
    assert report.skipped == [SkippedBracket("A3", "contour_mismatch"),
                              SkippedBracket("B1", "below_min_count")]
    assert ir.brackets["B1"].catalogue_bracket_ref is None


def test_nurbs_contours_group_by_degree_knots_and_control_points():
    def nurbs(knots):
        pts = [IrPoint3D(x, y, 0.0, "Umm") for x, y in ((0, 0), (300, 0), (0, 300), (0, 0))]
        return IrNurbs3D(curve_length=Quantity(1024.26, "Umm"), degree=1, knot_vector=knots,
                         control_points=pts, weights=[1.0] * 4, form="Closed")
    uniform = [0.0, 0.0, 1.0, 2.0, 3.0, 3.0]
    ir = vessel(bracket("N1", outer_contour=nurbs(uniform)),
                bracket("N2", outer_contour=nurbs(uniform)),
                bracket("N3", outer_contour=nurbs([0.0, 0.0, 1.0, 2.5, 3.0, 3.0])))
    report = build_bracket_catalogue(ir)
    assert [e.instances for e in report.entries] == [("N1", "N2"), ("N3",)]
    contour = ir.bracket_catalogue.brackets["cbkt_1"].outer_contour
    assert isinstance(contour, IrNurbs3D) and contour.knot_vector == uniform


def test_guids_are_deterministic_and_order_independent():
    first = build_bracket_catalogue(vessel(bracket("A1"), bracket("A2")))
    second = build_bracket_catalogue(vessel(bracket("A2"), bracket("A1")))
    assert first.entries[0].guidref == second.entries[0].guidref
    assert first.entries[0].instances == ("A1", "A2")
    assert second.entries[0].instances == ("A2", "A1")


def test_brackets_without_parameters_are_ignored():
    ir = vessel(bracket("A1"), bracket("P1", origin=(1000.0, 0.0, 0.0)))
    ir.brackets["P1"].origin = None
    report = build_bracket_catalogue(ir)
    assert report.skipped == []
    assert [e.instances for e in report.entries] == [("A1",)]


def test_no_entries_leaves_the_vessel_unchanged():
    ir = vessel(bracket("X1", v=(0.6, 0.8, 0.0)))
    report = build_bracket_catalogue(ir)
    assert report.entries == [] and ir.bracket_catalogue is None


def test_min_count_below_one_raises():
    with pytest.raises(ConversionError, match="min_count"):
        build_bracket_catalogue(vessel(), min_count=0)
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_bracket_catalogue.py -v`
Expected: collection ERROR `ModuleNotFoundError: No module named 'ocx_model_core.catalogue'`.

- [ ] **Step 3: Implement.** Create `catalogue/__init__.py`:

```python
"""IR passes that collect repeated parts into OCX catalogues."""
from ocx_model_core.catalogue.brackets import (
    SKIP_REASONS,
    CatalogueEntry,
    CatalogueReport,
    SkippedBracket,
    build_bracket_catalogue,
)

__all__ = ["SKIP_REASONS", "CatalogueEntry", "CatalogueReport", "SkippedBracket",
           "build_bracket_catalogue"]
```

Create `catalogue/brackets.py`:

```python
"""Collect identical brackets into an OCX 3.3 ``BracketCatalogue`` (IR → IR).

``build_bracket_catalogue`` groups parametric brackets whose parameters and
outer contour — expressed in the bracket's local frame ``(Origin, U, V,
U×V)`` — agree within a tolerance, adds one ``IrCatalogueBracket`` per group
to ``ir.bracket_catalogue`` and turns every member into a catalogue instance
(``catalogue_bracket_ref`` + ``transformation``). The pass mutates *ir* and
never touches a binding; the OCX 3.3.0rc1 serializer writes the result.
"""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field

from loguru import logger

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrBracketCatalogue,
    IrBracketSupport,
    IrCatalogueBracket,
    IrCircumArc3D,
    IrCompositeCurve3D,
    IrCurve3D,
    IrLimitedByRef,
    IrLine3D,
    IrNurbs3D,
    IrPoint3D,
    IrPolyLine3D,
    IrTransformation,
    IrVector3D,
    IrVessel,
    Quantity,
    Ref,
)

SKIP_REASONS: tuple[str, ...] = (
    "non_orthogonal", "contour_not_planar", "contour_mismatch",
    "edge_reinforcement", "unsupported_contour", "below_min_count", "limited_by")

CATALOGUE_ID = "bracket_catalogue"
_GUID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://3docx.org/ocx-platform/bracket-catalogue")
_SEGMENT_TYPES = (IrLine3D, IrCircumArc3D, IrNurbs3D, IrPolyLine3D)

Vec = tuple[float, float, float]


@dataclass(frozen=True)
class CatalogueEntry:
    id: str
    name: str
    guidref: str
    instances: tuple[str, ...]


@dataclass(frozen=True)
class SkippedBracket:
    id: str
    reason: str  # one of SKIP_REASONS


@dataclass
class CatalogueReport:
    entries: list[CatalogueEntry] = field(default_factory=list)
    skipped: list[SkippedBracket] = field(default_factory=list)
    # instances given three placeholder FreeEdgeCurve3D supports (OCX 3.3
    # branch 2 requires Support1Limit..Support3Limit)
    synthesized_supports: list[str] = field(default_factory=list)
    # instances whose UnboundedGeometry plane was dropped (not allowed on branch 2)
    dropped_planes: list[str] = field(default_factory=list)

    @property
    def instance_count(self) -> int:
        return sum(len(e.instances) for e in self.entries)


@dataclass(frozen=True)
class _Frame:
    origin: Vec        # SI (m)
    u: Vec
    v: Vec
    w: Vec
    unit: str          # unit id of the bracket origin; local coordinates use it
    factor: float      # SI factor of ``unit``


@dataclass
class _Candidate:
    bracket: IrBracket
    frame: _Frame
    contour: IrCurve3D            # local frame, z = 0, in ``frame.unit``
    param_exact: tuple
    param_nums: tuple[float, ...]
    contour_exact: tuple
    contour_nums: tuple[float, ...]


def _unit(v: Vec) -> Vec | None:
    n = math.sqrt(sum(c * c for c in v))
    return None if n == 0.0 else (v[0] / n, v[1] / n, v[2] / n)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class _Units:
    def __init__(self, ir: IrVessel):
        self._registry = ir.unit_registry

    def factor(self, unit: str) -> float:
        known = self._registry.get(unit)
        if known is None:
            raise ConversionError(f"unknown unit {unit!r} in the unit registry")
        return known.to_si_factor

    def si(self, q: Quantity | None) -> float | None:
        return None if q is None else q.value * self.factor(q.unit)


def _local_point(p: IrPoint3D, frame: _Frame, units: _Units) -> tuple[IrPoint3D, float]:
    """*p* in the local frame (in ``frame.unit``) and its |z| in metres."""
    f = units.factor(p.unit)
    d = (p.x * f - frame.origin[0], p.y * f - frame.origin[1], p.z * f - frame.origin[2])
    x, y, z = _dot(d, frame.u), _dot(d, frame.v), _dot(d, frame.w)
    return IrPoint3D(x / frame.factor, y / frame.factor, 0.0, frame.unit), abs(z)


def _local_curve(curve: IrCurve3D, frame: _Frame, units: _Units, nested: bool = False
                 ) -> tuple[IrCurve3D, float] | None:
    """*curve* mapped to the local frame with z = 0, plus the max |z| (m).

    ``None`` when the curve kind is not supported for a catalogue contour.
    """
    def pts(points: list[IrPoint3D]) -> tuple[list[IrPoint3D], float]:
        mapped = [_local_point(p, frame, units) for p in points]
        return [m[0] for m in mapped], max((m[1] for m in mapped), default=0.0)

    if isinstance(curve, IrNurbs3D):
        cps, dz = pts(curve.control_points)
        return IrNurbs3D(curve_length=curve.curve_length, degree=curve.degree,
                         knot_vector=list(curve.knot_vector), control_points=cps,
                         weights=list(curve.weights), is_rational=curve.is_rational,
                         form=curve.form), dz
    if isinstance(curve, IrCompositeCurve3D) and not nested:
        segments: list[IrCurve3D] = []
        dz = 0.0
        for seg in curve.segments:
            if not isinstance(seg, _SEGMENT_TYPES):
                return None
            mapped = _local_curve(seg, frame, units, nested=True)
            if mapped is None:
                return None
            segments.append(mapped[0])
            dz = max(dz, mapped[1])
        return IrCompositeCurve3D(curve_length=curve.curve_length, segments=segments), dz
    if not nested:
        return None
    if isinstance(curve, IrLine3D):
        (s, e), dz = pts([curve.start, curve.end])
        return IrLine3D(curve_length=curve.curve_length, start=s, end=e), dz
    if isinstance(curve, IrCircumArc3D):
        (s, m, e), dz = pts([curve.start, curve.intermediate, curve.end])
        return IrCircumArc3D(curve_length=curve.curve_length, start=s, intermediate=m,
                             end=e), dz
    if isinstance(curve, IrPolyLine3D):
        vs, dz = pts(curve.vertices)
        return IrPolyLine3D(curve_length=curve.curve_length, vertices=vs,
                            is_closed=curve.is_closed), dz
    return None


def _contour_key(curve: IrCurve3D, factor: float) -> tuple[tuple, tuple[float, ...]]:
    """(exact part, numeric part in metres) of a local contour."""
    exact: list = []
    nums: list[float] = []

    def add_points(points: list[IrPoint3D]) -> None:
        for p in points:
            nums.extend((p.x * factor, p.y * factor))

    def walk(c: IrCurve3D) -> None:
        exact.append(type(c).__name__)
        if isinstance(c, IrNurbs3D):
            exact.extend((c.degree, tuple(c.knot_vector), len(c.control_points),
                          c.is_rational, c.form))
            add_points(c.control_points)
            nums.extend(c.weights)
        elif isinstance(c, IrCompositeCurve3D):
            exact.append(len(c.segments))
            for seg in c.segments:
                walk(seg)
        elif isinstance(c, IrLine3D):
            add_points([c.start, c.end])
        elif isinstance(c, IrCircumArc3D):
            add_points([c.start, c.intermediate, c.end])
        elif isinstance(c, IrPolyLine3D):
            exact.extend((len(c.vertices), c.is_closed))
            add_points(c.vertices)

    walk(curve)
    return tuple(exact), tuple(nums)


def _param_key(b: IrBracket, units: _Units) -> tuple[tuple, tuple[float, ...]]:
    """(exact part, numeric part in SI) of the bracket parameters."""
    exact: list = [b.bracket_shape, b.number_of_supports]
    nums: list[float] = []

    def q(value: Quantity | None) -> None:
        exact.append(value is None)
        if value is not None:
            nums.append(units.si(value))

    for value in (b.arm_length_u, b.arm_length_v, b.unose, b.vnose, b.free_edge_radius):
        q(value)
    copes = [(0, b.feature_cope)] if b.feature_cope is not None else []
    copes += sorted(((c.corner or 0, c) for c in b.bracket_copes), key=lambda t: t[0])
    exact.append(len(copes))
    for corner, cope in copes:
        exact.append(corner)
        for value in (cope.cope_radius, cope.cope_length, cope.cope_height):
            q(value)
    return tuple(exact), tuple(nums)


def _close(a: tuple[float, ...], b: tuple[float, ...], tol: float) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _has_edge_reinforcement(b: IrBracket) -> bool:
    return b.has_edge_reinforcement or any(
        v is not None for v in (b.flange_width, b.flange_radius, b.flange_snipe_angle,
                                b.flange_direction))


def _candidate(b: IrBracket, units: _Units, tol: float) -> _Candidate | str | None:
    """A conforming candidate, a skip reason, or ``None`` (not parametric)."""
    if (b.catalogue_bracket_ref is not None or b.origin is None or b.udirection is None
            or b.vdirection is None or b.arm_length_u is None or b.arm_length_v is None):
        return None
    if _has_edge_reinforcement(b):
        return "edge_reinforcement"
    if b.limited_by:
        return "limited_by"
    u = _unit((b.udirection.x, b.udirection.y, b.udirection.z))
    v = _unit((b.vdirection.x, b.vdirection.y, b.vdirection.z))
    if u is None or v is None or abs(_dot(u, v)) > tol:
        return "non_orthogonal"
    f = units.factor(b.origin.unit)
    frame = _Frame((b.origin.x * f, b.origin.y * f, b.origin.z * f), u, v, _cross(u, v),
                   b.origin.unit, f)
    if b.outer_contour is None:
        return "unsupported_contour"
    mapped = _local_curve(b.outer_contour, frame, units)
    if mapped is None:
        return "unsupported_contour"
    contour, dz = mapped
    if dz > tol:
        return "contour_not_planar"
    p_exact, p_nums = _param_key(b, units)
    c_exact, c_nums = _contour_key(contour, f)
    return _Candidate(b, frame, contour, p_exact, p_nums, c_exact, c_nums)


def _supports(b: IrBracket, frame: _Frame, units: _Units) -> list[IrBracketSupport]:
    """Three placeholder FreeEdgeCurve3D supports along the nominal bracket sides.

    Corners: C1 = Origin, C2 = C1 + ArmLengthU·U, C3 = C1 + ArmLengthV·V;
    sides S1 = C1→C2, S2 = C2→C3, S3 = C3→C1 (counter-clockwise about U×V).
    """
    au = units.si(b.arm_length_u) / frame.factor
    av = units.si(b.arm_length_v) / frame.factor
    o = (b.origin.x, b.origin.y, b.origin.z)
    c1 = o
    c2 = tuple(o[i] + au * frame.u[i] for i in range(3))
    c3 = tuple(o[i] + av * frame.v[i] for i in range(3))
    out: list[IrBracketSupport] = []
    for k, (s, e) in enumerate(((c1, c2), (c2, c3), (c3, c1)), start=1):
        length = math.dist(s, e)
        line = IrLine3D(curve_length=Quantity(length, frame.unit), id=f"{b.id}_s{k}",
                        start=IrPoint3D(*s, frame.unit), end=IrPoint3D(*e, frame.unit))
        out.append(IrBracketSupport(position=k, ref=IrLimitedByRef(
            ref_type="FreeEdgeCurve3D", local_ref="", curve=line)))
    return out


def _mm(value: float) -> str:
    return f"{round(value * 1000.0, 3):g}"


def build_bracket_catalogue(ir: IrVessel, *, tol: float = 1e-6,
                            min_count: int = 1) -> CatalogueReport:
    """Group identical parametric brackets of *ir* into ``ir.bracket_catalogue``.

    *tol* bounds |U·V| and every coordinate / parameter difference in SI
    units (m); *min_count* is the minimum group size that becomes an entry.
    """
    if min_count < 1:
        raise ConversionError(f"min_count must be >= 1, got {min_count}")
    units = _Units(ir)
    report = CatalogueReport()
    groups: list[list[_Candidate]] = []
    for b in ir.brackets.values():
        found = _candidate(b, units, tol)
        if found is None:
            continue
        if isinstance(found, str):
            report.skipped.append(SkippedBracket(b.id, found))
            continue
        for group in groups:
            first = group[0]
            if (first.param_exact == found.param_exact
                    and first.contour_exact == found.contour_exact
                    and _close(first.param_nums, found.param_nums, tol)
                    and _close(first.contour_nums, found.contour_nums, tol)):
                group.append(found)
                break
        else:
            groups.append([found])

    accepted = [g for g in groups if len(g) >= min_count]
    for group in groups:
        if len(group) >= min_count:
            continue
        # same parameters as an accepted entry but another contour → mismatch
        same_params = any(a[0].param_exact == group[0].param_exact
                          and _close(a[0].param_nums, group[0].param_nums, tol)
                          for a in accepted)
        reason = "contour_mismatch" if same_params else "below_min_count"
        report.skipped.extend(SkippedBracket(c.bracket.id, reason) for c in group)
    if not accepted:
        logger.info("Bracket catalogue: no entries ({} skipped)", len(report.skipped))
        return report

    catalogue = ir.bracket_catalogue or IrBracketCatalogue(id=CATALOGUE_ID, name="BracketCatalogue")
    for n, group in enumerate(accepted, start=1):
        first = group[0]
        b = first.bracket
        members = sorted(c.bracket.id for c in group)
        entry_id = f"cbkt_{n}"
        name = f"CB_{_mm(units.si(b.arm_length_u))}x{_mm(units.si(b.arm_length_v))}_{n}"
        guid = str(uuid.uuid5(_GUID_NAMESPACE, "|".join(members)))
        catalogue.brackets[entry_id] = IrCatalogueBracket(
            id=entry_id, name=name, guidref=guid,
            arm_length_u=b.arm_length_u, arm_length_v=b.arm_length_v,
            unose=b.unose, vnose=b.vnose, free_edge_radius=b.free_edge_radius,
            number_of_supports=b.number_of_supports, bracket_shape=b.bracket_shape,
            feature_cope=b.feature_cope, bracket_copes=list(b.bracket_copes),
            origin=IrPoint3D(0.0, 0.0, 0.0, first.frame.unit),
            udirection=IrVector3D(1.0, 0.0, 0.0), vdirection=IrVector3D(0.0, 1.0, 0.0),
            outer_contour=first.contour)
        for c in group:
            inst = c.bracket
            inst.catalogue_bracket_ref = Ref(local_ref=entry_id, guidref=guid)
            inst.transformation = IrTransformation(
                origin=inst.origin, primary_axis=IrVector3D(*c.frame.u),
                secondary_axis=IrVector3D(*c.frame.v))
            inst.parameters_from_catalogue = True
            if inst.plane is not None:
                inst.plane = None
                report.dropped_planes.append(inst.id)
            if not inst.supports:
                inst.supports = _supports(inst, c.frame, units)
                report.synthesized_supports.append(inst.id)
        report.entries.append(CatalogueEntry(entry_id, name, guid,
                                             tuple(c.bracket.id for c in group)))
    ir.bracket_catalogue = catalogue
    logger.info("Bracket catalogue: {} entries, {} instances, {} skipped",
                len(report.entries), report.instance_count, len(report.skipped))
    return report
```

- [ ] **Step 4: Run the tests.**

Run: `uv run pytest tests/test_bracket_catalogue.py -v`
Expected: 20 passed.

- [ ] **Step 5: Lint and commit.**

```powershell
uv run ruff check packages/ocx-model-core/src/ocx_model_core/catalogue tests/test_bracket_catalogue.py
git add packages/ocx-model-core/src/ocx_model_core/catalogue/__init__.py packages/ocx-model-core/src/ocx_model_core/catalogue/brackets.py tests/test_bracket_catalogue.py
git commit -m "feat(catalogue): collect identical brackets into an IR BracketCatalogue" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Serialize the catalogue and branch-2 bracket instances

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/serializers/base.py` (add `postprocess`)
- Modify: `packages/ocx-model-core/src/ocx_model_core/serializers/v33rc1_serializer.py` (full version)
- Modify: `packages/ocx-model-core/src/ocx_model_core/convert.py` (`to_xml`)
- Test: `tests/test_convert_330rc1.py` (append)

- [ ] **Step 1: Write the failing tests.**
  - In `tests/test_convert_330rc1.py`, add these imports in sorted position:
    - `from lxml import etree` (after `import pytest`)
    - `from ocx_model_core.catalogue import build_bracket_catalogue` (after the `builders.factory` import)
    - `from ocx_model_core.validation.schema import validate_schema` (after the `serializers.factory` import)
  - Change the fixtures import to `from tests.ocx310_bracket_fixtures import CATALOGUED, NON_ORTHOGONAL, write_model_310_with_brackets`.
  - Then append:

```python


NS = "https://3docx.org/fileadmin//ocx_schema//V330rc1//OCX_Schema.xsd"


def _write_catalogued(model: Path, out: Path):
    session = open_conversion(model, target="3.3.0rc1")
    report = build_bracket_catalogue(session.ir)
    return report, session.write(out)


def test_catalogue_conversion_is_valid_and_round_trips(model, tmp_path):
    out = tmp_path / "catalogue.3docx"
    report, result = _write_catalogued(model, out)
    assert result.valid is True, result.error_count
    assert result.overlaid >= len(CATALOGUED)
    assert [e.instances for e in report.entries] == [("BKA1", "BKA2"), ("BKB1",)]
    assert [(s.id, s.reason) for s in report.skipped] == [(NON_ORTHOGONAL, "non_orthogonal")]
    assert validate_schema(out).valid
    _, ir = _ir(out)
    assert list(ir.bracket_catalogue.brackets) == ["cbkt_1", "cbkt_2"]
    for bid in CATALOGUED:
        b = ir.brackets[bid]
        assert b.parameters_from_catalogue is True
        assert b.transformation is not None
        assert [s.position for s in b.supports] == [1, 2, 3]
    assert ir.brackets["BKA2"].catalogue_bracket_ref.local_ref == "cbkt_1"
    assert ir.brackets["BKB1"].arm_length_u == Quantity(400.0, "u2")
    assert ir.brackets[NON_ORTHOGONAL].catalogue_bracket_ref is None
    assert ir.brackets[NON_ORTHOGONAL].origin is not None


def test_catalogue_instances_use_branch_two_element_order(model, tmp_path):
    out = tmp_path / "catalogue.3docx"
    _write_catalogued(model, out)
    tree = etree.parse(str(out))
    bracket = tree.find(f".//{{{NS}}}Bracket[@id='BKA1']")
    assert [etree.QName(c).localname for c in bracket] == [
        "MassProperties", "CatalogueBracketRef", "Transformation", "PlateMaterial", "Offset",
        "OuterContour", "Support1Limit", "Support2Limit", "Support3Limit"]
    plain = tree.find(f".//{{{NS}}}Bracket[@id='{NON_ORTHOGONAL}']")
    assert plain.find(f"{{{NS}}}BracketParameters") is not None
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_convert_330rc1.py -k catalogue -v`
Expected: both FAIL. The minimal serializer ignores the catalogue IR fields, so the first test fails with `AssertionError: assert 0 >= 3` on `result.overlaid`. The second fails because the element order still ends `… UnboundedGeometry`, since the brackets stay parametric.

- [ ] **Step 3: Add the `postprocess` hook.** Append to `IOcxSerializer` in `serializers/base.py`, after the abstract `serialize`:

```python

    def postprocess(self, xml: bytes) -> bytes:
        """Fix up the serialized document (after choice-order restore)."""
        return xml
```

Call it from `ConversionSession.to_xml` in `convert.py`, replacing the `return restore_choice_order(...)` statement:

```python
        ordered = restore_choice_order(self.source_xml, xml.encode("utf-8"),
                                       target_xsds(self.target_version), self._element_renames)
        return self._serializer.postprocess(ordered)
```

- [ ] **Step 4: Replace `serializers/v33rc1_serializer.py` with the full serializer:**

```python
"""OCX 3.3.0rc1 serializer: the 3.2.0 overlay plus the bracket catalogue.

Catalogue entries of ``ir.bracket_catalogue`` are written to
``ClassCatalogue/BracketCatalogue``; brackets that became catalogue
instances (``catalogue_bracket_ref`` differs from the baseline) are switched
to the second ``Bracket_T`` branch: ``CatalogueBracketRef, Transformation,
PlateMaterial, Offset?, OuterContour, Support1Limit..Support3Limit, ...``.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from loguru import logger
from lxml import etree

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrBracketCatalogue,
    IrCircumArc3D,
    IrCompositeCurve3D,
    IrCurve3D,
    IrFeatureCope,
    IrLine3D,
    IrNurbs3D,
    IrPoint3D,
    IrPolyLine3D,
    IrVector3D,
    IrVessel,
    Quantity,
)
from ocx_model_core.serializers.base import OverlayStats
from ocx_model_core.serializers.fields import ensure, new_binding, set_field, type_hints
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer, _index
from ocx_model_core.upgrade.engine import _is_list, binding_module, hint_members

_CURVE_FIELDS: dict[type, str] = {
    IrLine3D: "line3_d", IrCircumArc3D: "circum_arc3_d", IrNurbs3D: "nurbs3_d",
    IrPolyLine3D: "poly_line3_d", IrCompositeCurve3D: "composite_curve3_d",
}
_SUPPORT_FIELDS = tuple(f"support{k}_limit" for k in range(1, 6))


def _cls(holder_cls: type, name: str) -> type:
    """Binding class of field *name* of *holder_cls*."""
    return hint_members(type_hints(holder_cls)[name])[0]


def _put(holder: Any, name: str, value: Any) -> None:
    """Append *value* to a list field or set a scalar field."""
    if _is_list(type_hints(type(holder))[name]):
        getattr(holder, name).append(value)
    else:
        setattr(holder, name, value)


def _point(cls: type, p: IrPoint3D) -> Any:
    return new_binding(cls, coordinates=[p.x, p.y, p.z], unit=p.unit)


def _vector(cls: type, v: IrVector3D) -> Any:
    return new_binding(cls, direction=[v.x, v.y, v.z])


def _length(curve: IrCurve3D) -> Quantity:
    """The curve length; derived for lines and composite curves without one."""
    if curve.curve_length is not None:
        return curve.curve_length
    if isinstance(curve, IrLine3D) and curve.start is not None and curve.end is not None:
        return Quantity(math.dist((curve.start.x, curve.start.y, curve.start.z),
                                  (curve.end.x, curve.end.y, curve.end.z)), curve.start.unit)
    if isinstance(curve, IrCompositeCurve3D) and curve.segments:
        parts = [_length(s) for s in curve.segments]
        if len({p.unit for p in parts}) == 1:
            return Quantity(sum(p.value for p in parts), parts[0].unit)
    raise ConversionError(f"{type(curve).__name__} {curve.id!r} has no curve length")


def _write_curve(holder: Any, curve: IrCurve3D, cid: str) -> None:
    """Write IR *curve* (id *cid*) into the matching curve field of *holder*."""
    name = _CURVE_FIELDS.get(type(curve))
    if name is None or not hasattr(holder, name):
        raise ConversionError(f"cannot write a {type(curve).__name__} into "
                              f"{type(holder).__name__}")
    cls = _cls(type(holder), name)
    b = new_binding(cls, id=cid)
    set_field(b, "curve_length", _length(curve))
    if isinstance(curve, IrLine3D):
        b.start_point = _point(_cls(cls, "start_point"), curve.start)
        b.end_point = _point(_cls(cls, "end_point"), curve.end)
    elif isinstance(curve, IrCircumArc3D):
        b.start_point = _point(_cls(cls, "start_point"), curve.start)
        b.intermediate_point = _point(_cls(cls, "intermediate_point"), curve.intermediate)
        b.end_point = _point(_cls(cls, "end_point"), curve.end)
    elif isinstance(curve, IrPolyLine3D):
        b.point3_d = [_point(_cls(cls, "point3_d"), p) for p in curve.vertices]
        b.is_closed = curve.is_closed
    elif isinstance(curve, IrNurbs3D):
        props = new_binding(_cls(cls, "nurbsproperties"), degree=curve.degree,
                            num_ctrl_pts=len(curve.control_points),
                            num_knots=len(curve.knot_vector), is_rational=curve.is_rational)
        set_field(props, "form", curve.form)
        b.nurbsproperties = props
        b.knot_vector = new_binding(_cls(cls, "knot_vector"), value=list(curve.knot_vector))
        list_cls = _cls(cls, "control_pt_list")
        cp_cls = _cls(list_cls, "control_point")
        weights = list(curve.weights)
        b.control_pt_list = new_binding(list_cls, control_point=[
            new_binding(cp_cls, coordinates=[p.x, p.y, p.z], unit=p.unit,
                        weight=weights[i] if i < len(weights) else None)
            for i, p in enumerate(curve.control_points)])
    elif isinstance(curve, IrCompositeCurve3D):
        for k, seg in enumerate(curve.segments, start=1):
            _write_curve(b, seg, f"{cid}_{k}")
    _put(holder, name, b)


def _cope(cls: type, cope: IrFeatureCope) -> Any:
    b = new_binding(cls)
    for name in ("cope_radius", "cope_length", "cope_height"):
        set_field(b, name, getattr(cope, name))
    if hasattr(b, "corner"):
        b.corner = getattr(cope, "corner", None)
    return b


def _bracket_catalogue(holder: Any, cat: IrBracketCatalogue) -> Any:
    """A ``BracketCatalogue`` binding for field ``bracket_catalogue`` of *holder*."""
    cat_cls = _cls(type(holder), "bracket_catalogue")
    out = new_binding(cat_cls, id=cat.id, name=cat.name)
    entry_cls = _cls(cat_cls, "catalogue_bracket")
    params_cls = _cls(entry_cls, "catalogue_bracket_parameters")
    for e in cat.brackets.values():
        params = new_binding(params_cls)
        for name in ("arm_length_u", "arm_length_v", "unose", "vnose", "free_edge_radius",
                     "number_of_supports", "bracket_shape"):
            set_field(params, name, getattr(e, name))
        params.udirection = _vector(_cls(params_cls, "udirection"), e.udirection)
        params.vdirection = _vector(_cls(params_cls, "vdirection"), e.vdirection)
        params.origin = _point(_cls(params_cls, "origin"), e.origin)
        if e.feature_cope is not None:
            params.feature_cope = _cope(_cls(params_cls, "feature_cope"), e.feature_cope)
        params.bracket_cope = [_cope(_cls(params_cls, "bracket_cope"), c)
                               for c in e.bracket_copes]
        contour = new_binding(_cls(entry_cls, "outer_contour"))
        _write_curve(contour, e.outer_contour, f"{e.id}_contour")
        entry = new_binding(entry_cls, id=e.id, name=e.name, guidref=e.guidref,
                            customer_catalog_ref_name=e.customer_catalog_ref_name,
                            catalogue_bracket_parameters=params, outer_contour=contour)
        set_field(entry, "connection_kind", e.connection_kind)
        out.catalogue_bracket.append(entry)
    return out


def _make_instance(binding: Any, b: IrBracket) -> None:
    """Switch a bracket binding to the catalogue-instance branch of ``Bracket_T``."""
    cls = type(binding)
    if b.transformation is None:
        raise ConversionError(f"bracket {b.id!r}: catalogue instance without a transformation")
    binding.bracket_parameters = None
    binding.unbounded_geometry = None
    binding.catalogue_bracket_ref = new_binding(
        _cls(cls, "catalogue_bracket_ref"), local_ref=b.catalogue_bracket_ref.local_ref,
        guidref=b.catalogue_bracket_ref.guidref)
    t_cls = _cls(cls, "transformation")
    t = b.transformation
    binding.transformation = new_binding(
        t_cls, origin=_point(_cls(t_cls, "origin"), t.origin),
        primary_axis=_vector(_cls(t_cls, "primary_axis"), t.primary_axis),
        secondary_axis=_vector(_cls(t_cls, "secondary_axis"), t.secondary_axis))
    for name in _SUPPORT_FIELDS:
        setattr(binding, name, [] if _is_list(type_hints(cls)[name]) else None)
    for s in b.supports:
        if s.ref.ref_type != "FreeEdgeCurve3D" or s.ref.curve is None:
            raise ConversionError(
                f"bracket {b.id!r}: support {s.position} is a {s.ref.ref_type}; only "
                "FreeEdgeCurve3D supports can be written")
        name = f"support{s.position}_limit"
        limit_cls = _cls(cls, name)
        limit = new_binding(limit_cls)
        edge_id = f"{b.id}_support{s.position}"
        edge = new_binding(_cls(limit_cls, "free_edge_curve3_d"), id=edge_id)
        set_field(edge, "curve_length", _length(s.ref.curve))
        _write_curve(edge, s.ref.curve, s.ref.curve.id or f"{edge_id}_curve")
        limit.free_edge_curve3_d = edge
        set_field(limit, "lap_distance", s.lap_distance)
        _put(binding, name, limit)


class OcxV33rc1Serializer(OcxV32Serializer):
    def target_version(self) -> str:
        return "3.3.0rc1"

    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        stats = super().serialize(ir, baseline, skeleton)
        if ir.bracket_catalogue is None or not ir.bracket_catalogue.brackets:
            return stats
        catalogue = ensure(skeleton, "class_catalogue")
        catalogue.bracket_catalogue = _bracket_catalogue(catalogue, ir.bracket_catalogue)
        index = _index(skeleton)
        base = baseline.get("brackets", {})
        instances = 0
        for oid, b in ir.brackets.items():
            before = base.get(oid)
            if b.catalogue_bracket_ref is None or (
                    before is not None and before.catalogue_bracket_ref == b.catalogue_bracket_ref):
                continue
            slot = index.get(("brackets", oid))
            if slot is None:
                continue
            _make_instance(slot.binding, b)
            instances += 1
        logger.info("Bracket catalogue: {} entries, {} instances written",
                    len(ir.bracket_catalogue.brackets), instances)
        return OverlayStats(stats.overlaid + instances, stats.added, stats.removed)

    def postprocess(self, xml: bytes) -> bytes:
        """Move ``CatalogueBracketRef`` + ``Transformation`` to the front of branch 2.

        The binding lists them after ``PlateMaterial``/``Offset``/``OuterContour``,
        so xsdata emits them where the XSD does not allow them.
        """
        if b"CatalogueBracketRef" not in xml:
            return xml
        ns = binding_module(self.target_version()).OcxXml.Meta.namespace
        root = etree.fromstring(xml)
        for bracket in root.iter(f"{{{ns}}}Bracket"):
            ref = bracket.find(f"{{{ns}}}CatalogueBracketRef")
            if ref is None:
                continue
            anchor = bracket.find(f"{{{ns}}}PlateMaterial")
            if anchor is None:
                continue
            anchor.addprevious(ref)
            trans = bracket.find(f"{{{ns}}}Transformation")
            if trans is not None:
                anchor.addprevious(trans)
        return etree.tostring(root, xml_declaration=True, encoding="utf-8")
```

- [ ] **Step 5: Run the tests.**

Run: `uv run pytest tests/test_convert_330rc1.py tests/test_convert.py tests/test_serializers.py -q`
Expected: all pass.

- [ ] **Step 6: Commit.**

```powershell
uv run ruff check packages/ocx-model-core/src/ocx_model_core/serializers packages/ocx-model-core/src/ocx_model_core/convert.py tests/test_convert_330rc1.py
git add packages/ocx-model-core/src/ocx_model_core/serializers/base.py packages/ocx-model-core/src/ocx_model_core/serializers/v33rc1_serializer.py packages/ocx-model-core/src/ocx_model_core/convert.py tests/test_convert_330rc1.py
git commit -m "feat(convert): write BracketCatalogue and catalogue bracket instances for 3.3.0rc1" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: Session API — `catalogue_brackets`, `ConversionResult.catalogue`, `convert(bracket_catalogue=…)`

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/convert.py`
- Test: `tests/test_convert_330rc1.py` (append)

- [ ] **Step 1: Write the failing tests.** Add `from ocx_model_core.exeptions import ConversionError` after the `ocx_model_core.convert` import in `tests/test_convert_330rc1.py`, then append:

```python


def test_convert_one_shot_reports_the_catalogue(model, tmp_path):
    result = convert(model, tmp_path / "c.3docx", target="3.3.0rc1", bracket_catalogue=True)
    assert result.valid is True, result.error_count
    assert [e.instances for e in result.catalogue.entries] == [("BKA1", "BKA2"), ("BKB1",)]
    assert convert(model, tmp_path / "p.3docx", target="3.3.0rc1").catalogue is None


def test_catalogue_needs_a_33_target(model):
    session = open_conversion(model, target="3.2.0")
    with pytest.raises(ConversionError, match="3.3 target"):
        session.catalogue_brackets()


def test_catalogue_runs_once_per_session(model):
    session = open_conversion(model, target="3.3.0rc1")
    session.catalogue_brackets()
    with pytest.raises(ConversionError, match="already catalogued"):
        session.catalogue_brackets()
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_convert_330rc1.py -k "one_shot or 33_target or once" -v`
Expected: FAIL with `TypeError: convert() got an unexpected keyword argument 'bracket_catalogue'` and `AttributeError: 'ConversionSession' object has no attribute 'catalogue_brackets'`.

- [ ] **Step 3: Implement in `convert.py`.**
  - Add `import re` after `import os`.
  - Add `from ocx_model_core.catalogue.brackets import CatalogueReport, build_bracket_catalogue` after the `builders.factory` import.
  - Add the last `ConversionResult` field:

```python
    catalogue: CatalogueReport | None = None  # set when brackets were catalogued
```

  - In `ConversionSession.__init__`, after `self._element_renames = upgrader.element_renames()`:

```python
        self.catalogue: CatalogueReport | None = None
```

  - Add the method before `to_xml`:

```python
    def catalogue_brackets(self, tol: float = 1e-6, min_count: int = 1) -> CatalogueReport:
        """Collect identical brackets into a BracketCatalogue (OCX 3.3+ targets).

        See :func:`ocx_model_core.catalogue.build_bracket_catalogue`; may be
        called once per session, before :meth:`write`.
        """
        m = re.match(r"(\d+)\.(\d+)", self.target_version)
        if m is None or (int(m[1]), int(m[2])) < (3, 3):
            raise ConversionError(
                f"a bracket catalogue needs an OCX 3.3 target, not {self.target_version!r}")
        if self.catalogue is not None:
            raise ConversionError("the brackets of this session are already catalogued")
        self.catalogue = build_bracket_catalogue(self.ir, tol=tol, min_count=min_count)
        return self.catalogue
```

  - In `write`, pass the report as the last positional argument of `ConversionResult(...)`:

```python
            list(self.dropped), list(self.synthesized), self.catalogue)
```

  - Replace `convert`:

```python
def convert(src: str | Path, dst: str | Path, target: str = "latest",
            validate: bool = True, force: bool = False, bracket_catalogue: bool = False,
            catalogue_tol: float = 1e-6, min_count: int = 1) -> ConversionResult:
    """Convert *src* to *target* and write it to *dst*.

    With *bracket_catalogue* identical brackets are first collected into a
    ``BracketCatalogue`` (needs an OCX 3.3 target).
    """
    session = open_conversion(src, target)
    if bracket_catalogue:
        session.catalogue_brackets(tol=catalogue_tol, min_count=min_count)
    return session.write(dst, validate=validate, force=force)
```

- [ ] **Step 4: Run the tests.**

Run: `uv run pytest tests/test_convert_330rc1.py tests/test_convert.py -q`
Expected: all pass.

- [ ] **Step 5: Commit.**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/convert.py tests/test_convert_330rc1.py
git commit -m "feat(convert): catalogue_brackets session API and one-shot bracket_catalogue" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 7: CLI flags and catalogue summary

**Files:**
- Modify: `packages/ocx-model-validator/src/ocx_model_validator/cli.py` (module docstring, `convert_cmd`, new `_echo_catalogue`)
- Test: `tests/test_convert_330rc1.py` (append)

- [ ] **Step 1: Write the failing tests.**
  - Add these imports in sorted position:
    - `from ocx_model_validator.cli import app` and `from typer.testing import CliRunner`, after the `ocx_model_core.validation.schema` import.
  - Then append:

```python


runner = CliRunner()


def test_cli_bracket_catalogue(model, tmp_path):
    out = tmp_path / "cli.3docx"
    result = runner.invoke(app, ["convert", str(model), "-o", str(out), "--target", "3.3.0rc1",
                                 "--bracket-catalogue", "--min-count", "2"])
    assert result.exit_code == 0, result.output
    assert "Bracket catalogue: 1 entries, 2 instances, 2 skipped" in result.output
    assert "skipped (below_min_count): 1" in result.output
    assert "skipped (non_orthogonal): 1" in result.output
    assert out.exists()


def test_cli_bracket_catalogue_with_320_target_exits_2(model, tmp_path):
    result = runner.invoke(app, ["convert", str(model), "-o", str(tmp_path / "x.3docx"),
                                 "--bracket-catalogue"])
    assert result.exit_code == 2
    assert not (tmp_path / "x.3docx").exists()
```

- [ ] **Step 2: Run them to confirm they fail.**

Run: `uv run pytest tests/test_convert_330rc1.py -k cli -v`
Expected: both FAIL with exit code 2 and "No such option: --bracket-catalogue". The second test asserts exit 2 and may pass by accident; the first one fails.

- [ ] **Step 3: Implement in `cli.py`.**
  - In the module docstring, below the `validator convert MODEL.3docx …` line, add:

```text
                      [--bracket-catalogue [--min-count N] [--catalogue-tol T]]
```

  - In `convert_cmd`, add these parameters after `force`:

```python
    bracket_catalogue: bool = typer.Option(
        False, "--bracket-catalogue",
        help="Collect identical brackets into a BracketCatalogue (target 3.3.0rc1 or later)."),
    min_count: int = typer.Option(
        1, "--min-count", min=1,
        help="Minimum number of identical brackets that form a catalogue entry."),
    catalogue_tol: float = typer.Option(
        1e-6, "--catalogue-tol", min=0.0,
        help="Catalogue matching tolerance (m, and |U·V| for orthogonality)."),
```

  - Inside the existing `try:`, directly after `session = open_conversion(model, target)`:

```python
        if bracket_catalogue:
            session.catalogue_brackets(tol=catalogue_tol, min_count=min_count)
```

The existing `except (ConversionError, …)` already maps the "needs an OCX 3.3 target" error to exit 2 before anything is written.

  - Before the `typer.echo(f"Written: …` line:

```python
    if result.catalogue is not None:
        _echo_catalogue(result.catalogue)
```

  - Add after `convert_cmd`:

```python
def _echo_catalogue(report) -> None:
    """Print the bracket-catalogue summary of a conversion."""
    from collections import Counter

    typer.echo(f"Bracket catalogue: {len(report.entries)} entries, "
               f"{report.instance_count} instances, {len(report.skipped)} skipped")
    for entry in report.entries:
        typer.echo(f"  {entry.id} {entry.name}: {len(entry.instances)} instances")
    for reason, count in sorted(Counter(s.reason for s in report.skipped).items()):
        typer.echo(f"  skipped ({reason}): {count}")
    if report.synthesized_supports:
        typer.echo(f"  {len(report.synthesized_supports)} instances got placeholder "
                   "FreeEdgeCurve3D supports (Support1Limit..Support3Limit)")
    if report.dropped_planes:
        typer.echo(f"  {len(report.dropped_planes)} instances dropped their UnboundedGeometry "
                   "(implied by the Transformation)")
```

- [ ] **Step 4: Run the tests.**

Run: `uv run pytest tests/test_convert_330rc1.py tests/test_cli_convert.py -q`
Expected: all pass.

- [ ] **Step 5: Commit.**

```powershell
git add packages/ocx-model-validator/src/ocx_model_validator/cli.py tests/test_convert_330rc1.py
git commit -m "feat(cli): validator convert --bracket-catalogue/--min-count/--catalogue-tol" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 8: Opt-in TC08 acceptance test and full verification

**Files:**
- Test: `tests/test_convert_330rc1.py` (append)

`models/` is git-ignored, and `TR02_TC08_nast.3docx` (2.1 MB) is larger than the pre-commit limit. The test is skipped when the file is missing. **Never commit the model.**

- [ ] **Step 1: Append the acceptance test:**

```python


TC08 = Path(__file__).resolve().parents[1] / "models" / "TR02" / "TR02_TC08_nast.3docx"


@pytest.mark.skipif(not TC08.exists(), reason="acceptance model models/TR02/TR02_TC08_nast.3docx "
                                              "is not available (git-ignored)")
def test_tc08_acceptance(tmp_path):
    session = open_conversion(TC08, target="3.3.0rc1")
    counts = {c: len(getattr(session.ir, c)) for c in ("plates", "stiffeners", "panels",
                                                         "brackets")}
    report = session.catalogue_brackets()
    assert sorted(len(e.instances) for e in report.entries) == [1, 27, 28, 56]
    assert report.instance_count == 112 and report.skipped == []
    result = session.write(tmp_path / "tc08_330rc1.3docx")
    assert result.valid is True, result.error_count
    _, ir = _ir(tmp_path / "tc08_330rc1.3docx")
    assert {c: len(getattr(ir, c)) for c in counts} == counts
    assert len(ir.bracket_catalogue.brackets) == 4
    assert sum(b.catalogue_bracket_ref is not None for b in ir.brackets.values()) == 112
```

- [ ] **Step 2: Run it.**

Run: `uv run pytest tests/test_convert_330rc1.py::test_tc08_acceptance -v -rs`
Expected: PASS (about 5 s) when the model is present, otherwise SKIPPED with the reason above. This test is the spec's acceptance criterion and passed in the prototype.

- [ ] **Step 3: Check the CLI by hand on TC08 (only if the model is present).**

Run: `uv run validator convert models/TR02/TR02_TC08_nast.3docx -o models/TR02/TR02_TC08_nast_v330rc1.3docx --target 3.3.0rc1 --bracket-catalogue`
Expected output (exit 0):

```text
TR02_TC08_nast.3docx 3.1.0 -> 3.3.0rc1: valid; 0 dropped, 682 synthesized
Bracket catalogue: 4 entries, 112 instances, 0 skipped
  cbkt_1 CB_…: … instances      (4 lines; counts 27/56/28/1 in document order)
  112 instances got placeholder FreeEdgeCurve3D supports (Support1Limit..Support3Limit)
  112 instances dropped their UnboundedGeometry (implied by the Transformation)
Written: models\TR02\TR02_TC08_nast_v330rc1.3docx
```

Then delete the output with `Remove-Item models/TR02/TR02_TC08_nast_v330rc1.3docx`.

- [ ] **Step 4: Run the full suite and lint.**

Run: `uv run pytest -q; uv run ruff check packages tests`
Expected: no failures (about 1492 passed / 42 skipped, ~170 s) and `All checks passed!`.

- [ ] **Step 5: Commit.**

```powershell
git add tests/test_convert_330rc1.py
git commit -m "test(convert): opt-in TC08 bracket-catalogue acceptance test" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 9: Documentation

**Files:**
- Modify: `packages/ocx-model-core/CHANGELOG.md` (`## Unreleased` → `### Added`)
- Modify: `.github/copilot-instructions.md` (layout tree, CLI block)
- Modify: `README.md` (Features list, CLI block)

- [ ] **Step 1: CHANGELOG.** In `packages/ocx-model-core/CHANGELOG.md`, append these bullets at the end of the `### Added` list under `## Unreleased`, just before `### Changed`:

```markdown
- Conversion to OCX **3.3.0rc1** on request (`open_conversion(…, target="3.3.0rc1")`,
  `validator convert --target 3.3.0rc1`): a chained upgrade (source → 3.2.0 →
  3.3.0rc1) and `OcxV33rc1Serializer`. `--target latest` stays 3.2.0
  (`latest_version()` skips release candidates). `upgrade.engine.binding_module`
  resolves through `DynamicLoader`, so it finds the draft binding.
- Bracket catalogue pass `ocx_model_core.catalogue.build_bracket_catalogue`
  (`ConversionSession.catalogue_brackets`, `convert(…, bracket_catalogue=True)`,
  `validator convert --bracket-catalogue [--min-count N] [--catalogue-tol T]`).
  It collects identical orthogonal brackets with planar NURBS/composite contours
  into `ClassCatalogue/BracketCatalogue` entries, and writes those brackets as
  catalogue instances (`CatalogueBracketRef` + `Transformation`). Instances
  without supports get three placeholder `FreeEdgeCurve3D` supports, because the
  schema requires them. `ConversionResult.catalogue` holds the `CatalogueReport`
  (entries, skipped brackets with reasons, synthesized supports, dropped planes).
- `IOcxSerializer.postprocess` hook. The serializer field writers
  (`set_field`/`set_ref`/`ensure`) write item 0 of list-typed fields.
```

- [ ] **Step 2: copilot-instructions.** In `.github/copilot-instructions.md`:

Replace the layout line

```text
│   │       ├── convert.py       ← open_conversion/convert: OCX 3.x → latest schema
```

with

```text
│   │       ├── convert.py       ← open_conversion/convert: OCX 3.x → latest (or 3.3.0rc1) schema
│   │       ├── catalogue/       ← IR passes building OCX catalogues (brackets.py: BracketCatalogue)
```

Replace the CLI lines

```text
# Convert OCX 3.0.x/3.1.0/3.2.0 to the latest schema (exit 0 ok / 1 output invalid / 2 cannot convert / 3 cannot write)
validator convert model.3docx [-o out.3docx] [--target 3.2.0] [--no-validate] [--force]
```

with

```text
# Convert OCX 3.0.x/3.1.0/3.2.0 to the latest schema, or to the 3.3.0rc1 draft on request (exit 0 ok / 1 output invalid / 2 cannot convert / 3 cannot write)
validator convert model.3docx [-o out.3docx] [--target 3.2.0|3.3.0rc1] [--no-validate] [--force]
# … collecting identical brackets into a BracketCatalogue (3.3.0rc1 target only)
validator convert model.3docx --target 3.3.0rc1 --bracket-catalogue [--min-count N] [--catalogue-tol T]
```

- [ ] **Step 3: README.**
  - **Features list:** add this bullet directly before `- **MCP server**: …`:

```markdown
- **Schema conversion** (`validator convert`): upgrades OCX 3.0.x / 3.1.0 /
  3.2.0 models to 3.2.0, or to the 3.3.0rc1 draft with `--target 3.3.0rc1`.
  With `--bracket-catalogue`, identical brackets are collected into a
  `BracketCatalogue` and written as catalogue instances.
```

  - **CLI block:** add this directly before the `# integrity manifest: …` comment line:

```bash
# convert to the latest schema (3.2.0) or the 3.3.0rc1 draft
# (exit 0 ok / 1 output invalid / 2 cannot convert / 3 cannot write)
validator convert model.3docx -o model_v320.3docx
validator convert model.3docx --target 3.3.0rc1 --bracket-catalogue [--min-count N] [--catalogue-tol T]

```

(Insert only the lines between the fences. The README block is already a `bash` block.)

- [ ] **Step 4: Check and commit.**

Run: `git --no-pager diff --stat`
Expected: only the three doc files have changed.

```powershell
git add packages/ocx-model-core/CHANGELOG.md .github/copilot-instructions.md README.md
git commit -m "docs: 3.3.0rc1 conversion target and bracket catalogue" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

## Spec coverage (self-review)

| Spec item | Task |
| --- | --- |
| Part 1: chained upgrade, list wrapping, merged reports/renames, `ruleset` hop | 2 |
| Part 1: `binding_module` via `DynamicLoader` | 1 |
| Part 1: `OcxV33rc1Serializer`, registry, `latest` skips rc | 3 (target), 5 (catalogue) |
| Part 2: candidates, conformance, grouping key, entries (ids/names/GUIDs), instances, skip reasons, `CatalogueReport` | 4 |
| Part 3: catalogue serialization, branch-2 switch, reorder after `restore_choice_order` | 5 |
| Part 3: API (`catalogue_brackets`, `convert(bracket_catalogue=…)`, `ConversionResult.catalogue`), errors | 6 |
| Part 3: CLI flags, summary, exit 2 for a < 3.3 target | 7 |
| Testing: unit tests, in-code 3.1.0 fixture, `latest` stays 3.2.0, opt-in TC08 acceptance, existing tests unchanged | 3–8 |
| Docs | 9 |

## Known limitations (not prototyped beyond what is stated)

- ~~A **mixed-type** `CompositeCurve3D` loses its segment order.~~ Fixed in 9d9f9f4: `OcxV33rc1Serializer.postprocess` re-sorts the segments of catalogue contours and instance support limits into chain order in the written XML. On re-parse the builder still reads composite segments grouped by type. That builder limitation predates this feature and affects every schema version.
- `BracketCope` lists with `corner` on catalogue entries are written by `_cope`, but were exercised only through TC08's `FeatureCope` (whose `cope_length` is `None`).
- `CatalogueBracket.connection_kind` is always left empty, because the IR has no source for it.
