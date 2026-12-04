# OCX 3.3.0rc1 parse + IR support — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Parse OCX 3.3.0 draft models (relabelled release candidate `3.3.0rc1`) into the schema-neutral IR, including the new bracket model (shapes, copes, supports, catalogue brackets) and the smaller 3.3.0 additions.

**Architecture:** Vendor the draft XSD as `schemas/ocx_330rc1/`, commit a locally generated xsdata binding under `ocx_model_core/_draft_bindings/` and let `DynamicLoader` fall back to it when the `ocx` PyPI package lacks the module. `OcxV3Builder` is extended in place (registered for `(3, 3)`); all IR additions are appended fields with empty defaults, so 3.0–3.2 output is unchanged.

**Tech Stack:** Python 3.12+, uv workspace, xsdata 26.2 bindings, lxml XSD validation, loguru, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-04-ocx-330rc1-ir-support-design.md`

---

## Conventions for every task

- Run everything from the repo root `C:\PythonDev\ocx-platform` with **uv** (`uv run pytest …`, `uv run ruff check`). Shell is PowerShell.
- Raw OCX access in the builder always uses `getattr(obj, "field", None)`; use the module helpers `_children(value)` (scalar/list → list) and `_first(value)` (list → first element).
- Logging uses `from loguru import logger`; no `print`.
- Every commit message ends with the trailer line
  `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>`.

## Binding facts (verified against a trial generation)

The generated 3.3.0rc1 binding exposes these raw shapes (the builder relies on them):

| Raw object | Fields |
| --- | --- |
| `Bracket` | `bracket_parameters` (scalar), `catalogue_bracket_ref` (scalar), `transformation` (scalar), `limited_by` (scalar), `support1_limit` … `support5_limit` (**lists**, 0–2 items), `outer_contour` (list) |
| `BracketParameters` / `CatalogueBracketParameters` | `arm_length_u/v`, `udirection`, `vdirection`, `origin`, `unose`, `vnose`, `free_edge_radius`, `feature_cope` (scalar), `bracket_cope` (list), `number_of_supports` (int), `bracket_shape` (enum) — `BracketParameters` adds `flange_edge_reinforcement`, `has_edge_reinforcement`, `reinforcement_type` |
| `BracketCope` | `cope_radius`, `cope_length`, `cope_height`, `corner` (int) |
| `SupportNLimit` | `panel_ref`, `plate_ref`, `stiffener_ref`, `edge_reinforcement_ref`, `pillar_ref`, `bracket_ref`, `free_edge_curve3_d` (all **scalars**), `lap_distance` |
| `FlangeEdgeReinforcement` | `flange_width`, `radius`, `flange_snipe_angle`, `flange_direction` (enum) |
| `ClassCatalogue` | adds `bracket_catalogue` → `id`, `name`, `catalogue_bracket` (list) |
| `CatalogueBracket` | `id`, `name`, `guidref`, `catalogue_bracket_parameters`, `outer_contour`, `connection_kind` (enum), `customer_catalog_ref_name` |
| `Compartment` / `PhysicalSpace` | `user_defined_purpose` (plain `str` attribute) |
| `BulbFlat` | `width` and `flange_width` |
| `Hole2D` | `ellipse` → `height`, `width`, `major_diameter`, `minor_diameter` |

## File map

| File | Change |
| --- | --- |
| `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1/{OCX_Schema.xsd, unitsmlSchema_lite-0.9.18.xsd, README.md}` | Create (vendored draft, relabelled) |
| `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330/` | Delete (stale) |
| `packages/ocx-model-core/src/ocx_model_core/validation/schema.py` | `SUPPORTED_VERSIONS`: `"3.3.0rc1": "ocx_330rc1"` |
| `packages/ocx-model-core/src/ocx_model_core/parsers/version.py` | Namespace regex accepts `rcN` |
| `packages/ocx-model-core/src/ocx_model_core/_draft_bindings/{__init__.py, README.md, ocx_330rc1/…}` | Create (generated binding) |
| `packages/ocx-model-core/src/ocx_model_core/parsers/dynamic_loader.py` | Draft-binding fallback |
| `packages/ocx-model-core/src/ocx_model_core/builders/factory.py` | Register `(3, 3)` |
| `packages/ocx-model-core/src/ocx_model_core/model/ir/{structural.py, arrangement.py, sections.py, __init__.py}` | New types / appended fields / exports |
| `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` | Builder extensions |
| `pyproject.toml` (root) | ruff `extend-exclude` for `_draft_bindings` |
| `tests/ocx330rc1_fixtures.py` | Create — hand-written 3.3.0rc1 fixture documents |
| `tests/test_ocx_330rc1_schema.py` | Create — XSD tests (replaces `tests/test_ocx330_bracket_schema.py`) |
| `tests/test_ocx_330rc1_ir.py` | Create — loader / factory / IR tests |
| `tests/test_ocx330_bracket_schema.py` | Delete |
| `tests/test_version_detect.py`, `tests/test_builders.py` | One test each |
| `README.md`, `.github/copilot-instructions.md`, `packages/ocx-model-core/CHANGELOG.md` | Docs |

---

### Task 1: Vendor the 3.3.0rc1 XSD and migrate the schema tests

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1/OCX_Schema.xsd`, `…/unitsmlSchema_lite-0.9.18.xsd`, `…/README.md`
- Delete: `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330/`
- Modify: `packages/ocx-model-core/src/ocx_model_core/validation/schema.py:25-32`
- Create: `tests/ocx330rc1_fixtures.py`, `tests/test_ocx_330rc1_schema.py`
- Delete: `tests/test_ocx330_bracket_schema.py`

- [ ] **Step 1: Create the shared fixture module `tests/ocx330rc1_fixtures.py`**

```python
"""Hand-written OCX 3.3.0rc1 fixture documents for the draft-schema tests.

Every document starts from the full 3.2.0 stub relabelled to 3.3.0rc1 (it is
valid against the draft XSD unchanged) and injects the 3.3.0 constructs
under test.
"""
from __future__ import annotations

import re
from pathlib import Path

DATA = Path(__file__).parent / "data"
STUB_320 = DATA / "ocx_320_stubs" / "ocxxml.3docx"
NS_320 = "https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
NS_330RC1 = "https://3docx.org/fileadmin//ocx_schema//V330rc1//OCX_Schema.xsd"
GUID = "12345678-1234-1234-1234-123456789012"
PLATE_ID = "nplcid22"  # a vessel-level Plate in the 3.2.0 stub
PLATE_GUID = "f1e1b556-0a12-4d49-a127-bb539dbc88b6"
BULB_FLAT_ID = "nplcid64"  # the BulbFlat bar section in the 3.2.0 stub

_GRIDREF_RE = re.compile(r"<ocx:GridRef\b.*?</ocx:GridRef>", re.DOTALL)

_MASS = """
<ocx:MassProperties>
  <ocx:MouldedDryWeight numericvalue="4.0" unit="UKg"/>
  <ocx:MouldedCenterOfGravity coordinates="0.75 4.97 1.61" unit="Um"/>
  <ocx:PhysicalDryWeight numericvalue="4.0" unit="UKg"/>
  <ocx:PhysicalCenterOfGravity coordinates="0.75 4.97 1.61" unit="Um"/>
</ocx:MassProperties>"""

# localRef must resolve: nplcid21 is a material in the 3.2.0 full stub.
_MATERIAL = f"""
<ocx:PlateMaterial localRef="nplcid21" ocx:GUIDRef="{GUID}" ocx:refType="ocx:Material">
  <ocx:Thickness numericvalue="0.01" unit="Um"/>
</ocx:PlateMaterial>"""


def stub_330rc1() -> str:
    """The full 3.2.0 stub relabelled to the 3.3.0rc1 namespace and version."""
    text = STUB_320.read_text(encoding="utf-8")
    return text.replace(NS_320, NS_330RC1).replace(
        'schemaVersion="3.2.0"', 'schemaVersion="3.3.0rc1"'
    )


def contour(pid: str) -> str:
    """A closed outer contour (copied from the 3.2.0 bracket stub)."""
    return f"""
<ocx:OuterContour>
  <ocx:CompositeCurve3D id="{pid}_oc" is2D="false">
    <ocx:CurveLength numericvalue="1.0260326" unit="Um"/>
    <ocx:Line3D id="{pid}_l1" is2D="false">
      <ocx:CurveLength numericvalue="0.27" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.053445 1.4999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 4.783445 1.4999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l2" is2D="false">
      <ocx:CurveLength numericvalue="0.025" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 4.783445 1.4999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 4.783445 1.5249375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l3" is2D="false">
      <ocx:CurveLength numericvalue="0.3889087" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 4.783445 1.5249375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.058445 1.7999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l4" is2D="false">
      <ocx:CurveLength numericvalue="0.025" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.058445 1.7999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.083445 1.7999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l5" is2D="false">
      <ocx:CurveLength numericvalue="0.27" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.083445 1.7999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.083445 1.5299375" unit="Um"/>
    </ocx:Line3D>
    <ocx:CircumArc3D id="{pid}_a6" is2D="false">
      <ocx:CurveLength numericvalue="0.0471239" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.083445 1.5299375" unit="Um"/>
      <ocx:IntermediatePoint coordinates="0.750005 5.0622318 1.5211507" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.053445 1.4999375" unit="Um"/>
    </ocx:CircumArc3D>
  </ocx:CompositeCurve3D>
</ocx:OuterContour>"""


def params(
    extra_elements: str = "",
    extra_attrs: str = "",
    *,
    tag: str = "BracketParameters",
) -> str:
    """BracketParameters (or CatalogueBracketParameters when *tag* says so).

    *extra_elements* go after Origin, i.e. Unose/Vnose/FreeEdgeRadius/copes
    and (BracketParameters only) FlangeEdgeReinforcement, in schema order.
    """
    er = ' ocx:hasEdgeReinforcement="false"' if tag == "BracketParameters" else ""
    return f"""
<ocx:{tag}{er} numberOfSupports="3"{extra_attrs}>
  <ocx:ArmLengthU numericvalue="0.3" unit="Um"/>
  <ocx:ArmLengthV numericvalue="0.25" unit="Um"/>
  <ocx:UDirection direction="0.0 -1.0 0.0"/>
  <ocx:VDirection direction="0.0 0.0 1.0"/>
  <ocx:Origin coordinates="0.750005 5.083445 1.499938" unit="Um"/>
  {extra_elements}
</ocx:{tag}>"""


COPES = (
    '<ocx:Unose numericvalue="0.02" unit="Um"/>'
    '<ocx:BracketCope corner="1"><ocx:CopeRadius numericvalue="0.03" unit="Um"/>'
    "</ocx:BracketCope>"
    '<ocx:BracketCope corner="2"><ocx:CopeRadius numericvalue="0.05" unit="Um"/>'
    "</ocx:BracketCope>"
)

FLANGE = (
    '<ocx:FlangeEdgeReinforcement flangeDirection="AgainstNormal">'
    '<ocx:FlangeWidth numericvalue="0.075" unit="Um"/>'
    '<ocx:Radius numericvalue="0.025" unit="Um"/>'
    '<ocx:FlangeSnipeAngle numericvalue="0.5236" unit="URad"/>'
    "</ocx:FlangeEdgeReinforcement>"
)


def plate_ref() -> str:
    return (
        f'<ocx:PlateRef localRef="{PLATE_ID}" ocx:GUIDRef="{PLATE_GUID}"'
        ' ocx:refType="ocx:Plate"/>'
    )


def supports() -> str:
    """Support1..3Limit, each a PlateRef; Support1 carries a LapDistance."""
    return (
        f"<ocx:Support1Limit>{plate_ref()}"
        '<ocx:LapDistance numericvalue="0.05" unit="Um"/></ocx:Support1Limit>'
        f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
        f"<ocx:Support3Limit>{plate_ref()}</ocx:Support3Limit>"
    )


def first_gridref(text: str) -> str:
    """A complete, valid GridRef block from the stub."""
    match = _GRIDREF_RE.search(text)
    assert match, "no GridRef in stub model"
    return match.group(0)


def bracket(pid: str, parameters: str, topology: str = "") -> str:
    """A parametric (mode 1) Bracket; *topology* goes after OuterContour."""
    return (
        f'<ocx:Bracket id="{pid}" name="Bkt {pid}" ocx:GUIDRef="{GUID}">'
        f"{_MASS}{parameters}{_MATERIAL}{contour(pid)}{topology}</ocx:Bracket>"
    )


def catalogue_xml() -> str:
    """A BracketCatalogue with one CatalogueBracket ``cbkt1``."""
    cat_params = params(
        '<ocx:FreeEdgeRadius numericvalue="0.4" unit="Um"/>',
        ' bracketShape="Rectangular"',
        tag="CatalogueBracketParameters",
    )
    return (
        '<ocx:BracketCatalogue id="bktcat330" name="Bracket catalogue">'
        f'<ocx:CatalogueBracket id="cbkt1" name="Plate-Plate 300" ocx:GUIDRef="{GUID}"'
        ' connectionKind="PlatePlate" customerCatalogRefName="VENDOR-BKT-42">'
        + cat_params
        + contour("cbkt1g")
        + "</ocx:CatalogueBracket></ocx:BracketCatalogue>"
    )


def catalogue_bracket(pid: str, local_ref: str = "cbkt1") -> str:
    """A catalogue (mode 2) Bracket occurrence referencing *local_ref*."""
    transformation = (
        "<ocx:Transformation>"
        '<ocx:Origin coordinates="0.75 5.08 1.5" unit="Um"/>'
        '<ocx:PrimaryAxis direction="0.0 -1.0 0.0"/>'
        '<ocx:SecondaryAxis direction="0.0 0.0 1.0"/>'
        "</ocx:Transformation>"
    )
    ref = (
        f'<ocx:CatalogueBracketRef localRef="{local_ref}" ocx:GUIDRef="{GUID}"'
        ' ocx:refType="ocx:CatalogueBracket"/>'
    )
    return (
        f'<ocx:Bracket id="{pid}" name="BktOcc" ocx:GUIDRef="{GUID}">'
        f"{_MASS}{ref}{transformation}{_MATERIAL}{contour(pid)}{supports()}"
        "</ocx:Bracket>"
    )


def inject_bracket(text: str, bracket_xml: str) -> str:
    assert "</ocx:Vessel>" in text
    return text.replace("</ocx:Vessel>", bracket_xml + "</ocx:Vessel>", 1)


def inject_class_catalogue(text: str, xml: str) -> str:
    """Append *xml* at the end of ClassCatalogue (the stub has no
    HoleShapeCatalogue/BracketCatalogue, so appending keeps schema order)."""
    assert "</ocx:ClassCatalogue>" in text
    return text.replace("</ocx:ClassCatalogue>", xml + "</ocx:ClassCatalogue>", 1)


ELLIPSE_HOLES = (
    '<ocx:HoleShapeCatalogue id="hsc330">'
    '<ocx:Hole2D id="hole_e1" name="Ellipse 600x400">'
    '<ocx:Ellipse id="hole_e1_p">'
    '<ocx:Height numericvalue="0.4" unit="Um"/>'
    '<ocx:Width numericvalue="0.6" unit="Um"/>'
    "</ocx:Ellipse></ocx:Hole2D></ocx:HoleShapeCatalogue>"
)


def brackets_model(catalogue_ref: str = "cbkt1") -> str:
    """Stub + parametric brackets (supports / LimitedBy) + a catalogue bracket.

    - ``bkt_sup``: Triangular, Unose + BracketCope corners 1/2, flange with
      snipe angle + direction, Support1..3Limit (PlateRef; Support1 lapped).
    - ``bkt_lim``: plain parameters, LimitedBy topology with one GridRef.
    - ``bkt_cat``: catalogue occurrence referencing *catalogue_ref*.
    """
    text = stub_330rc1()
    with_supports = bracket(
        "bkt_sup",
        params(COPES + FLANGE, ' bracketShape="Triangular"').replace(
            'ocx:hasEdgeReinforcement="false"', 'ocx:hasEdgeReinforcement="true"'
        ),
        supports(),
    )
    with_limited_by = bracket(
        "bkt_lim", params(), f"<ocx:LimitedBy>{first_gridref(text)}</ocx:LimitedBy>"
    )
    text = inject_class_catalogue(text, catalogue_xml())
    for xml in (with_supports, with_limited_by, catalogue_bracket("bkt_cat", catalogue_ref)):
        text = inject_bracket(text, xml)
    return text


def misc_model() -> str:
    """Stub with the BulbFlat using Width and an Ellipse hole using Height/Width."""
    text = stub_330rc1()
    old = '<ocx:FlangeWidth numericvalue="0.038" unit="Um"/>'
    assert old in text
    text = text.replace(old, '<ocx:Width numericvalue="0.038" unit="Um"/>', 1)
    return inject_class_catalogue(text, ELLIPSE_HOLES)


def write_model(tmp_path: Path, text: str, name: str = "model.3docx") -> Path:
    target = tmp_path / name
    target.write_text(text, encoding="utf-8")
    return target
```

- [ ] **Step 2: Write the failing schema tests `tests/test_ocx_330rc1_schema.py`**

```python
"""XSD tests for the vendored OCX 3.3.0rc1 (draft) schema."""
from __future__ import annotations

import re

from ocx_model_core.validation.schema import SUPPORTED_VERSIONS, load_schema, validate_schema
from tests.ocx330rc1_fixtures import (
    bracket,
    brackets_model,
    catalogue_bracket,
    catalogue_xml,
    first_gridref,
    inject_bracket,
    inject_class_catalogue,
    misc_model,
    params,
    plate_ref,
    stub_330rc1,
    write_model,
)


def _assert_valid(result) -> None:
    messages = "; ".join(e.message for e in result.errors[:5])
    assert result.valid, f"expected valid, got {result.error_count} error(s): {messages}"


def _validate(tmp_path, text):
    return validate_schema(write_model(tmp_path, text))


def test_rc1_schema_registered_and_stale_330_dropped():
    assert SUPPORTED_VERSIONS["3.3.0rc1"] == "ocx_330rc1"
    assert "3.3.0" not in SUPPORTED_VERSIONS
    assert load_schema("3.3.0rc1") is not None


def test_relabelled_320_stub_is_valid(tmp_path):
    result = _validate(tmp_path, stub_330rc1())
    assert result.schema_version == "3.3.0rc1"
    _assert_valid(result)


def test_brackets_fixture_is_valid(tmp_path):
    _assert_valid(_validate(tmp_path, brackets_model()))


def test_misc_fixture_is_valid(tmp_path):
    _assert_valid(_validate(tmp_path, misc_model()))


def test_support2_without_support1_is_invalid(tmp_path):
    topology = f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
    text = inject_bracket(stub_330rc1(), bracket("bad", params(), topology))
    assert _validate(tmp_path, text).valid is False


def test_gridref_is_not_a_valid_support(tmp_path):
    text = stub_330rc1()
    topology = (
        f"<ocx:Support1Limit>{first_gridref(text)}</ocx:Support1Limit>"
        f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
        f"<ocx:Support3Limit>{plate_ref()}</ocx:Support3Limit>"
    )
    text = inject_bracket(text, bracket("bad", params(), topology))
    assert _validate(tmp_path, text).valid is False


def test_non_enum_bracket_shape_is_invalid(tmp_path):
    text = inject_bracket(
        stub_330rc1(), bracket("bad", params(extra_attrs=' bracketShape="Circular"'))
    )
    assert _validate(tmp_path, text).valid is False


def test_bracket_cope_corner_above_five_is_invalid(tmp_path):
    cope = (
        '<ocx:BracketCope corner="6">'
        '<ocx:CopeRadius numericvalue="0.03" unit="Um"/></ocx:BracketCope>'
    )
    text = inject_bracket(stub_330rc1(), bracket("bad", params(cope)))
    assert _validate(tmp_path, text).valid is False


def test_catalogue_occurrence_requires_transformation(tmp_path):
    occurrence = re.sub(
        r"<ocx:Transformation>.*?</ocx:Transformation>",
        "",
        catalogue_bracket("bad"),
        flags=re.DOTALL,
    )
    text = inject_class_catalogue(stub_330rc1(), catalogue_xml())
    text = inject_bracket(text, occurrence)
    assert _validate(tmp_path, text).valid is False
```

- [ ] **Step 3: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_schema.py -q`
Expected: FAIL — `KeyError: '3.3.0rc1'` in the registry test; the others fail with "cannot validate" / unsupported version.

- [ ] **Step 4: Vendor the draft XSD (relabelled)**

```powershell
$sha = "59c8ba4c82701b5a5ba7751ad91f185862cde76f"
$dir = "packages\ocx-model-core\src\ocx_model_core\schemas\ocx_330rc1"
New-Item -ItemType Directory -Force $dir | Out-Null
curl.exe -sSL -o "$dir\OCX_Schema.xsd" "https://raw.githubusercontent.com/OCXStandard/OCX_Schema/$sha/ocx/OCX_Schema.xsd"
Copy-Item packages\ocx-model-core\src\ocx_model_core\schemas\ocx_320\unitsmlSchema_lite-0.9.18.xsd $dir
@'
from pathlib import Path
p = Path(r"packages\ocx-model-core\src\ocx_model_core\schemas\ocx_330rc1\OCX_Schema.xsd")
t = p.read_text(encoding="utf-8")
assert t.count("//V330//") == 2 and t.count('fixed="3.3.0"') == 1, "unexpected draft content"
t = t.replace("//V330//", "//V330rc1//").replace('fixed="3.3.0"', 'fixed="3.3.0rc1"')
p.write_text(t, encoding="utf-8", newline="")
'@ | uv run python -
git rm -r -q packages\ocx-model-core\src\ocx_model_core\schemas\ocx_330
```

Create `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1/README.md`:

```markdown
# OCX 3.3.0rc1 (draft)

`OCX_Schema.xsd` is the unreleased OCX 3.3.0 draft from
`OCXStandard/OCX_Schema@working_draft`, commit
`59c8ba4c82701b5a5ba7751ad91f185862cde76f` (`ocx/OCX_Schema.xsd`), relabelled
as release candidate **3.3.0rc1**:

- `targetNamespace` and `xmlns:ocx`: `//V330//` → `//V330rc1//`
- `schemaVersion`: `fixed="3.3.0"` → `fixed="3.3.0rc1"`

No other edits. `unitsmlSchema_lite-0.9.18.xsd` is the same file vendored for
3.2.0. Replace this folder with `ocx_330/` once OCX 3.3.0 is released.
```

- [ ] **Step 5: Update `SUPPORTED_VERSIONS` in `validation/schema.py`**

Replace the line `    "3.3.0": "ocx_330",` with:

```python
    "3.3.0rc1": "ocx_330rc1",
```

- [ ] **Step 6: Delete the superseded test file**

```powershell
git rm -q tests\test_ocx330_bracket_schema.py
```

- [ ] **Step 7: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_schema.py tests/test_schema_validation.py -q`
Expected: all PASS (`test_schema_validation.py` iterates `SUPPORTED_VERSIONS`, so it now compiles `ocx_330rc1`).

- [ ] **Step 8: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1 packages/ocx-model-core/src/ocx_model_core/validation/schema.py tests/ocx330rc1_fixtures.py tests/test_ocx_330rc1_schema.py
git commit -m "feat(core): vendor OCX 3.3.0rc1 draft XSD, drop stale 3.3.0 schema" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: Detect `rcN` versions from the namespace

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/parsers/version.py:7,22-23`
- Test: `tests/test_version_detect.py`

- [ ] **Step 1: Write the failing test** (append to `tests/test_version_detect.py`)

```python
def test_detects_release_candidate_from_namespace():
    xml = ('<ocx:Panel xmlns:ocx='
           '"https://3docx.org/fileadmin//ocx_schema//V330rc1//OCX_Schema.xsd"/>')
    assert detect_schema_version(xml) == "3.3.0rc1"
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_version_detect.py -q`
Expected: FAIL — `assert None == '3.3.0rc1'`.

- [ ] **Step 3: Implement**

In `version.py` replace the regex and the namespace branch:

```python
_NAMESPACE_RE = re.compile(r"//V(\d)(\d)(\d)(rc\d+)?//OCX_Schema\.xsd")
```

```python
    match = _NAMESPACE_RE.search(xml_text)
    if match:
        major, minor, patch, rc = match.groups()
        return f"{major}.{minor}.{patch}{rc or ''}"
    return None
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_version_detect.py -q`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/parsers/version.py tests/test_version_detect.py
git commit -m "feat(core): detect release-candidate OCX versions from the namespace" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Commit the generated draft binding

**Files:**
- Create: `packages/ocx-model-core/src/ocx_model_core/_draft_bindings/__init__.py`, `…/_draft_bindings/README.md`, `…/_draft_bindings/ocx_330rc1/{__init__.py, ocx_330rc1.py}`
- Modify: `pyproject.toml` (root) `[tool.ruff]`

No test in this task (generated code); Task 4 exercises it.

- [ ] **Step 1: Generate the binding** (one-off tool run; `ocx_databinding` does not declare its own dependencies, hence the `--with` list; it fetches the UnitsML XSD from the web)

```powershell
$xsd = (Resolve-Path packages\ocx-model-core\src\ocx_model_core\schemas\ocx_330rc1\OCX_Schema.xsd).Path
$work = Join-Path $env:TEMP "ocx330rc1-gen"
New-Item -ItemType Directory -Force $work | Out-Null
Push-Location $work
uvx --with packaging --with "xsdata[cli,lxml]==26.2" --with loguru --with typer --from ocx_databinding databinding generate $xsd ocx 3.3.0rc1
Pop-Location
$dst = "packages\ocx-model-core\src\ocx_model_core\_draft_bindings\ocx_330rc1"
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item "$work\ocx\ocx_330rc1\__init__.py", "$work\ocx\ocx_330rc1\ocx_330rc1.py" $dst
Remove-Item -Recurse -Force $work
```

Expected: `$dst` holds `__init__.py` (~12 KB) and `ocx_330rc1.py` (~450 KB) — copy **only** these two files (no `__pycache__` / `.ruff_cache`).

- [ ] **Step 2: Create `_draft_bindings/__init__.py`**

```python
"""Locally generated xsdata bindings for unreleased OCX schema drafts.

``DynamicLoader`` falls back to this package when the ``ocx`` distribution
does not ship the requested version. See README.md.
"""
```

- [ ] **Step 3: Create `_draft_bindings/README.md`**

```markdown
# Draft OCX data bindings

Generated xsdata bindings for OCX schema versions that are not (yet) on PyPI
in the `ocx` package. `DynamicLoader` falls back to
`ocx_model_core._draft_bindings.<pkg>.<pkg>` when `ocx.<pkg>.<pkg>` cannot be
found, and logs a warning once per module.

| Folder | Source XSD |
| --- | --- |
| `ocx_330rc1/` | `schemas/ocx_330rc1/OCX_Schema.xsd` (OCX 3.3.0 draft, relabelled) |

Do not edit the generated files. To regenerate (from an empty work dir):

    uvx --with packaging --with "xsdata[cli,lxml]==26.2" --with loguru --with typer \
        --from ocx_databinding databinding generate <path-to>/OCX_Schema.xsd ocx 3.3.0rc1

then copy `ocx/ocx_330rc1/{__init__.py, ocx_330rc1.py}` here.
Delete a folder once the `ocx` package ships that version.
```

- [ ] **Step 4: Exclude the generated code from ruff** — in the root `pyproject.toml`, under `[tool.ruff]` after `line-length = 100`, add:

```toml
extend-exclude = ["packages/ocx-model-core/src/ocx_model_core/_draft_bindings"]
```

- [ ] **Step 5: Verify ruff and import**

Run: `uv run ruff check` → `All checks passed!`
Run: `uv run python -c "import ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1 as m; print(m.OcxXml)"`
Expected: prints `<class 'ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1.OcxXml'>`.

- [ ] **Step 6: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/_draft_bindings pyproject.toml
git commit -m "feat(core): add generated OCX 3.3.0rc1 draft binding" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: `DynamicLoader` falls back to draft bindings

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/parsers/dynamic_loader.py` (`_load`, ~line 64)
- Create: `tests/test_ocx_330rc1_ir.py`

- [ ] **Step 1: Write the failing tests** — create `tests/test_ocx_330rc1_ir.py`:

```python
"""Loader, factory and IR tests for OCX 3.3.0rc1 (draft) models."""
from __future__ import annotations

import pytest

from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader

DRAFT_MODULE = "ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1"


class TestDraftBindingFallback:
    def test_rc1_resolves_to_draft_binding(self):
        module = DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "3.3.0rc1"))
        assert module.__name__ == DRAFT_MODULE
        assert module.OcxXml.Meta.namespace.endswith("//V330rc1//OCX_Schema.xsd")

    def test_unknown_version_still_raises(self):
        with pytest.raises(ModuleNotFoundError):
            DynamicLoader.import_module(DeclarationOfOcxImport("ocx", "9.9.9"))
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q`
Expected: `test_rc1_resolves_to_draft_binding` FAILS with `ModuleNotFoundError: No module named 'ocx.ocx_330rc1'`; `test_unknown_version_still_raises` passes already (it guards the existing behaviour).

- [ ] **Step 3: Implement** — in `dynamic_loader.py` add below the imports / `T = TypeVar("T")`:

```python
_DRAFT_PACKAGE = "ocx_model_core._draft_bindings"
_draft_warned: set[str] = set()
```

and replace `DynamicLoader._load` with:

```python
    @classmethod
    def _load(cls, declaration: str) -> Any:
        """Internal Method: Import the object from the declaration.

        An ``ocx.*`` declaration that the installed ``ocx`` package cannot
        provide falls back to a locally generated draft binding in
        ``ocx_model_core._draft_bindings``.

        Args:
            declaration: The module declaration string.
        Returns:
            Return the loaded object, None if failed.
        Raises:
            ModuleNotFoundError: if a parent package is missing and no draft
                binding exists either.
        """
        missing: ModuleNotFoundError | None = None
        try:
            spec = importlib.util.find_spec(declaration)
        except ModuleNotFoundError as e:
            spec, missing = None, e
        if spec is None:
            spec = cls._draft_spec(declaration)
        if spec is None:
            if missing is not None:
                raise missing
            logger.error(f"No object {declaration!r}")
            return None
        obj_type = importlib.util.module_from_spec(spec)
        sys.modules[declaration] = obj_type
        # Register under the real name too: typing.get_type_hints resolves
        # the dataclasses' string annotations via sys.modules[cls.__module__].
        sys.modules[spec.name] = obj_type
        spec.loader.exec_module(obj_type)
        return obj_type

    @staticmethod
    def _draft_spec(declaration: str):
        """Spec of the draft binding standing in for an ``ocx.*`` declaration."""
        if not declaration.startswith("ocx."):
            return None
        draft = f"{_DRAFT_PACKAGE}.{declaration.removeprefix('ocx.')}"
        try:
            spec = importlib.util.find_spec(draft)
        except ModuleNotFoundError:
            return None
        if spec is not None and declaration not in _draft_warned:
            _draft_warned.add(declaration)
            logger.warning(
                f"{declaration!r} is not in the installed ocx package; "
                f"using the draft binding {draft!r}"
            )
        return spec
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py tests/test_ocx286_support.py tests/test_upgrade.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/parsers/dynamic_loader.py tests/test_ocx_330rc1_ir.py
git commit -m "feat(core): DynamicLoader falls back to committed draft bindings" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Register the builder for `(3, 3)` and parse end to end

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/factory.py:12-17`
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py:175-176` (`supported_versions`)
- Test: `tests/test_ocx_330rc1_ir.py`, `tests/test_builders.py:55-59`

- [ ] **Step 1: Write the failing tests**

In `tests/test_builders.py`, extend `test_supported_versions`:

```python
    def test_supported_versions(self):
        b = OcxV3Builder()
        versions = b.supported_versions()
        assert (3, 0) in versions
        assert (3, 1) in versions
        assert (3, 3) in versions
```

Append to `tests/test_ocx_330rc1_ir.py` (add the imports at the top of the file):

```python
from ocx_model_core.builders.factory import _BUILDER_REGISTRY, get_builder
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.parsers.parser import OcxParser
from tests.ocx330rc1_fixtures import stub_330rc1, write_model


def build_ir(path):
    root = OcxParser().parse(str(path))
    return get_builder(root.schema_version).build(root)


class TestRegistration:
    def test_rc1_registered_explicitly(self):
        assert _BUILDER_REGISTRY[(3, 3)] is OcxV3Builder
        assert isinstance(get_builder("3.3.0rc1"), OcxV3Builder)

    def test_relabelled_stub_parses_and_builds(self, tmp_path):
        ir = build_ir(write_model(tmp_path, stub_330rc1()))
        assert ir.schema_version == "3.3.0rc1"
        assert "nplcid22" in ir.plates
        assert ir.materials and ir.sections
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py tests/test_builders.py -q -k "supported_versions or Registration"`
Expected: FAIL — `KeyError: (3, 3)` and `assert (3, 3) in versions`. (`test_relabelled_stub_parses_and_builds` may already pass via the major fallback; that's fine.)

- [ ] **Step 3: Implement**

`factory.py` registry:

```python
_BUILDER_REGISTRY: dict[tuple[int, int], type[IOcxBuilder]] = {
    (2, 8): Ocx286Builder,
    (3, 0): OcxV3Builder,
    (3, 1): OcxV3Builder,
    (3, 2): OcxV3Builder,
    (3, 3): OcxV3Builder,
}
```

`v3_builder.py`:

```python
    def supported_versions(self) -> list[tuple[int, int]]:
        return [(3, 0), (3, 1), (3, 2), (3, 3)]
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py tests/test_builders.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/factory.py packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py tests/test_builders.py
git commit -m "feat(core): register OcxV3Builder for OCX 3.3" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: IR types and fields

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/structural.py` (IrBracket ~100-127, IrFeatureCope ~243, IrLimitedByRef docstring ~258, IrVessel ~452)
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/arrangement.py` (IrCompartment, IrPhysicalSpace)
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/sections.py` (IrBulbFlatSection ~37)
- Modify: `packages/ocx-model-core/src/ocx_model_core/model/ir/__init__.py` (structural import + `__all__`)

Pure data additions with defaults; behaviour is tested in Tasks 7–11. This task's check is that the existing suite stays green.

- [ ] **Step 1: Append fields to `IrBracket`** (after `offset: Quantity | None = None`)

```python
    # --- OCX 3.3: shape, copes, flange extras, topology, catalogue mode ---
    bracket_shape: str | None = None
    bracket_copes: list["IrBracketCope"] = field(default_factory=list)
    flange_snipe_angle: Quantity | None = None
    flange_direction: str | None = None
    limited_by: list["IrLimitedByRef"] = field(default_factory=list)
    supports: list["IrBracketSupport"] = field(default_factory=list)
    catalogue_bracket_ref: Ref | None = None
    transformation: IrTransformation | None = None
    parameters_from_catalogue: bool = False
```

- [ ] **Step 2: Add the new types after `IrFeatureCope`** (before the "Panel limit reference" banner)

```python
@dataclass(frozen=True)
class IrBracketCope(IrFeatureCope):
    """OCX 3.3 bracket cope: a FeatureCope placed at bracket corner 1..5."""
    corner: int | None = None


@dataclass
class IrBracketSupport:
    """One ordered bracket support (Support1Limit .. Support5Limit)."""
    position: int
    ref: "IrLimitedByRef"
    lap_distance: Quantity | None = None


@dataclass(frozen=True)
class IrCatalogueBracket:
    """A CatalogueBracket entry of the BracketCatalogue (local frame)."""
    id: str
    name: str | None = None
    guidref: str | None = None
    connection_kind: str | None = None
    customer_catalog_ref_name: str | None = None
    arm_length_u: Quantity | None = None
    arm_length_v: Quantity | None = None
    unose: Quantity | None = None
    vnose: Quantity | None = None
    free_edge_radius: Quantity | None = None
    number_of_supports: int | None = None
    bracket_shape: str | None = None
    feature_cope: IrFeatureCope | None = None
    bracket_copes: list[IrBracketCope] = field(default_factory=list)
    origin: IrPoint3D | None = None
    udirection: IrVector3D | None = None
    vdirection: IrVector3D | None = None
    outer_contour: IrCurve3D | None = None


@dataclass
class IrBracketCatalogue:
    id: str
    name: str | None = None
    brackets: dict[str, IrCatalogueBracket] = field(default_factory=dict)
```

(`IrVector3D`, `IrPoint3D` and `IrCurve3D` are already imported at the top of `structural.py`.)

- [ ] **Step 3: Extend the `IrLimitedByRef` docstring vocabulary**

```python
        "PanelRef" | "StiffenerRef" | "SeamRef" | "SurfaceRef"
        | "EdgeCurveRef" | "GridRef" | "EdgeReinforcementRef"
        | "PlateRef" | "PillarRef" | "BracketRef"   (OCX 3.3 bracket supports)
        | "FreeEdgeCurve3D"
```

and change the class summary line to `"""A single boundary reference from a LimitedBy or bracket SupportLimit."""`.

- [ ] **Step 4: Append `bracket_catalogue` to `IrVessel`** (after `guidref: str | None = None`)

```python
    # --- OCX 3.3 ClassCatalogue/BracketCatalogue ---
    bracket_catalogue: IrBracketCatalogue | None = None
```

- [ ] **Step 5: Other appended fields**

`arrangement.py` — last field of both `IrCompartment` (after `cog`) and `IrPhysicalSpace` (after `space_type`):

```python
    user_defined_purpose: str | None = None
```

`sections.py` — last field of `IrBulbFlatSection`:

```python
    width: Quantity | None = None  # OCX 3.3 alternative to flange_width
```

- [ ] **Step 6: Export** — in `model/ir/__init__.py` add `IrBracketCatalogue, IrBracketCope, IrBracketSupport, IrCatalogueBracket` to the `ocx_model_core.model.ir.structural` import (alphabetical) and extend the structural `__all__` block:

```python
    "IrSeam", "IrMember", "IrEndCut", "IrFeatureCope", "IrInclination",
    "IrBracketCope", "IrBracketSupport", "IrCatalogueBracket", "IrBracketCatalogue",
```

- [ ] **Step 7: Verify nothing regressed**

Run: `uv run pytest -q -x` and `uv run ruff check`
Expected: all PASS / `All checks passed!`

- [ ] **Step 8: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/model/ir
git commit -m "feat(core): IR types and fields for OCX 3.3 brackets and additions" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 7: Shared `_limited_by_refs`; bracket `LimitedBy`

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_build_panel` LimitedBy block ~1531-1585, `_build_bracket` ~1325)
- Test: `tests/test_ocx_330rc1_ir.py`

- [ ] **Step 1: Write the failing test** — append to `tests/test_ocx_330rc1_ir.py` (add `brackets_model` to the fixtures import):

```python
@pytest.fixture(scope="module")
def brackets_ir(tmp_path_factory):
    return build_ir(write_model(tmp_path_factory.mktemp("rc1"), brackets_model()))


class TestBracketTopology:
    def test_limited_by_topology(self, brackets_ir):
        b = brackets_ir.brackets["bkt_lim"]
        assert [(r.ref_type, r.local_ref) for r in b.limited_by] == [("GridRef", "F.0")]
        assert b.supports == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py::TestBracketTopology -q`
Expected: FAIL — `assert [] == [('GridRef', 'F.0')]`.

- [ ] **Step 3: Implement** — in `v3_builder.py`, add above `_build_panel` (in the Panel section):

```python
    # (attribute on LimitedBy / SupportLimit, normalised ref_type label);
    # plate/pillar/bracket refs only occur in OCX 3.3 bracket supports.
    _LIMIT_REF_ATTRS: tuple[tuple[str, str], ...] = (
        ("panel_ref", "PanelRef"),
        ("stiffener_ref", "StiffenerRef"),
        ("seam_ref", "SeamRef"),
        ("surface_ref", "SurfaceRef"),
        ("edge_curve_ref", "EdgeCurveRef"),
        ("grid_ref", "GridRef"),
        ("edge_reinforcement_ref", "EdgeReinforcementRef"),
        ("plate_ref", "PlateRef"),
        ("pillar_ref", "PillarRef"),
        ("bracket_ref", "BracketRef"),
    )

    def _limited_by_refs(self, container) -> list[IrLimitedByRef]:
        """All boundary refs of a LimitedBy or SupportLimit element.

        *Ref elements carry local_ref + guidref (+ optional ContourBounds);
        FreeEdgeCurve3D is inline geometry identified by its name.
        """
        refs: list[IrLimitedByRef] = []
        if container is None:
            return refs
        for attr, ref_type in self._LIMIT_REF_ATTRS:
            for ref_raw in _children(getattr(container, attr, None)):
                bounds = getattr(ref_raw, "contour_bounds", None)
                refs.append(IrLimitedByRef(
                    ref_type=ref_type,
                    local_ref=getattr(ref_raw, "local_ref", None) or "",
                    guidref=getattr(ref_raw, "guidref", None),
                    ocx_ref_type=getattr(ref_raw, "ref_type", None),
                    offset=self._qty(getattr(ref_raw, "offset", None)),
                    offset_direction=self._vec(getattr(ref_raw, "offset_direction", None)),
                    contour_mid_point=self._pt(getattr(bounds, "contour_mid_point", None)),
                    contour_start=self._pt(getattr(bounds, "contour_start", None)),
                    contour_end=self._pt(getattr(bounds, "contour_end", None)),
                ))
        for fec in _children(getattr(container, "free_edge_curve3_d", None)):
            refs.append(IrLimitedByRef(
                ref_type="FreeEdgeCurve3D",
                local_ref=getattr(fec, "name", None) or "",
                guidref=getattr(fec, "guidref", None),
                curve=self._build_contour(fec),
            ))
        return refs
```

In `_build_panel`, replace the whole block from `# --- limited-by references — collect ALL boundary ref types ---` down to (and including) the FreeEdgeCurve3D loop's closing `)` with:

```python
        # --- limited-by references — collect ALL boundary ref types ---
        limited_by_refs = self._limited_by_refs(getattr(raw, "limited_by", None))
```

In `_build_bracket`, add to the `IrBracket(...)` call after `offset=…`:

```python
            limited_by=self._limited_by_refs(_first(getattr(raw, "limited_by", None))),
```

(The order of the existing kinds is unchanged, so panel `limited_by` output is identical.)

- [ ] **Step 4: Run to verify it passes, with panel regression**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q` then `uv run pytest -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py
git commit -m "refactor(core): share LimitedBy parsing; brackets keep their LimitedBy refs" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 8: Bracket parameters — shape, copes, flange extras

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_build_bracket`, new `_bracket_params`, `_build_bracket_cope`; IR import block lines 18-98)
- Test: `tests/test_ocx_330rc1_ir.py`

- [ ] **Step 1: Write the failing test** — append:

```python
class TestBracketParameters:
    def test_shape_copes_and_flange(self, brackets_ir):
        b = brackets_ir.brackets["bkt_sup"]
        assert b.bracket_shape == "Triangular"
        assert b.number_of_supports == 3
        assert (b.arm_length_u.value, b.arm_length_v.value) == (0.3, 0.25)
        assert b.unose.value == 0.02
        assert [(c.corner, c.cope_radius.value) for c in b.bracket_copes] == [(1, 0.03), (2, 0.05)]
        assert b.feature_cope is None
        assert b.has_edge_reinforcement is True
        assert (b.flange_width.value, b.flange_radius.value) == (0.075, 0.025)
        assert (b.flange_snipe_angle.value, b.flange_snipe_angle.unit) == (0.5236, "URad")
        assert b.flange_direction == "AgainstNormal"
        assert b.parameters_from_catalogue is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py::TestBracketParameters -q`
Expected: FAIL — `assert None == 'Triangular'`.

- [ ] **Step 3: Implement**

Add `IrBracketCope` to the `ocx_model_core.model.ir` import block at the top of `v3_builder.py` (alphabetical). Then replace `_build_bracket` with:

```python
    def _build_bracket(self, raw, parent: ParentRef) -> IrBracket | None:
        bid = getattr(raw, "id", None)
        if not bid:
            return None
        pm = getattr(raw, "plate_material", None)
        mat_ref, thickness = self._material_ref(pm)
        bp = getattr(raw, "bracket_parameters", None)
        fer = getattr(bp, "flange_edge_reinforcement", None) if bp else None
        return IrBracket(
            id=bid,
            parent_ref=parent,
            name=getattr(raw, "name", None),
            guidref=getattr(raw, "guidref", None),
            material_ref=mat_ref,
            thickness=thickness,
            renewal_thickness=self._qty(getattr(pm, "renewal_thickness", None) if pm else None),
            voluntary_thickness_addition=self._qty(
                getattr(pm, "voluntary_thickness_addition", None) if pm else None
            ),
            mass_properties=self._mass_properties(raw),
            function_type=self._enum(getattr(raw, "function_type", None)),
            **self._bracket_params(bp),
            has_edge_reinforcement=bool(getattr(bp, "has_edge_reinforcement", False) if bp else False),
            reinforcement_type=self._enum(getattr(bp, "reinforcement_type", None) if bp else None),
            flange_width=self._qty(getattr(fer, "flange_width", None) if fer else None),
            flange_radius=self._qty(getattr(fer, "radius", None) if fer else None),
            flange_snipe_angle=self._qty(getattr(fer, "flange_snipe_angle", None) if fer else None),
            flange_direction=self._enum(getattr(fer, "flange_direction", None) if fer else None),
            outer_contour=self._build_contour(getattr(raw, "outer_contour", None)),
            plane=self._bracket_plane(getattr(raw, "unbounded_geometry", None)),
            offset=self._qty(getattr(raw, "offset", None)),
            limited_by=self._limited_by_refs(_first(getattr(raw, "limited_by", None))),
        )

    def _bracket_params(self, bp) -> dict[str, Any]:
        """IR fields shared by BracketParameters and CatalogueBracketParameters."""
        if bp is None:
            return {}
        return {
            "arm_length_u": self._qty(getattr(bp, "arm_length_u", None)),
            "arm_length_v": self._qty(getattr(bp, "arm_length_v", None)),
            "unose": self._qty(getattr(bp, "unose", None)),
            "vnose": self._qty(getattr(bp, "vnose", None)),
            "free_edge_radius": self._qty(getattr(bp, "free_edge_radius", None)),
            "number_of_supports": getattr(bp, "number_of_supports", None),
            "bracket_shape": self._enum(getattr(bp, "bracket_shape", None)),
            "feature_cope": self._build_feature_cope(_first(getattr(bp, "feature_cope", None))),
            "bracket_copes": [
                self._build_bracket_cope(c) for c in _children(getattr(bp, "bracket_cope", None))
            ],
            "origin": self._pt(getattr(bp, "origin", None)),
            "udirection": self._vec(getattr(bp, "udirection", None)),
            "vdirection": self._vec(getattr(bp, "vdirection", None)),
        }

    def _build_bracket_cope(self, bc) -> IrBracketCope:
        return IrBracketCope(
            id=getattr(bc, "id", None) or "",
            name=getattr(bc, "name", None),
            guidref=getattr(bc, "guidref", None),
            cope_height=self._qty(getattr(bc, "cope_height", None)),
            cope_length=self._qty(getattr(bc, "cope_length", None)),
            cope_radius=self._qty(getattr(bc, "cope_radius", None)),
            corner=getattr(bc, "corner", None),
        )
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q` then `uv run pytest -q`
Expected: all PASS (3.0–3.2 brackets get identical values: `bracket_shape` is `None`, `bracket_copes` is `[]`).

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py
git commit -m "feat(core): bracket shape, copes and flange snipe/direction (OCX 3.3)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 9: Ordered bracket supports

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_build_bracket`, new `_build_bracket_supports`; IR import block)
- Test: `tests/test_ocx_330rc1_ir.py`

- [ ] **Step 1: Write the failing test** — append to `TestBracketTopology` (add `PLATE_GUID` to the fixtures import):

```python
    def test_ordered_supports(self, brackets_ir):
        b = brackets_ir.brackets["bkt_sup"]
        assert [s.position for s in b.supports] == [1, 2, 3]
        first = b.supports[0]
        assert (first.ref.ref_type, first.ref.local_ref, first.ref.guidref) == (
            "PlateRef", "nplcid22", PLATE_GUID)
        assert first.lap_distance.value == 0.05
        assert b.supports[1].lap_distance is None
        assert b.limited_by == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py::TestBracketTopology -q`
Expected: FAIL — `assert [] == [1, 2, 3]`.

- [ ] **Step 3: Implement** — add `IrBracketSupport` to the IR import block; add to the `IrBracket(...)` call in `_build_bracket` after `limited_by=…`:

```python
            supports=self._build_bracket_supports(raw),
```

and add below `_build_bracket_cope`:

```python
    def _build_bracket_supports(self, raw) -> list[IrBracketSupport]:
        """Ordered Support1Limit .. Support5Limit of an OCX 3.3 bracket."""
        supports: list[IrBracketSupport] = []
        for position in range(1, 6):
            for limit in _children(getattr(raw, f"support{position}_limit", None)):
                refs = self._limited_by_refs(limit)
                if not refs:
                    logger.warning(
                        f"Bracket {getattr(raw, 'id', None)!r}: "
                        f"Support{position}Limit has no reference; skipped"
                    )
                    continue
                supports.append(IrBracketSupport(
                    position=position,
                    ref=refs[0],
                    lap_distance=self._qty(getattr(limit, "lap_distance", None)),
                ))
        return supports
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py
git commit -m "feat(core): ordered bracket supports (OCX 3.3)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 10: Bracket catalogue, catalogue occurrences and parameter resolution

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`build()` ~206 and ~221, `_build_hole2d_contours` ~552, `_build_bracket`, new `_transformation`, `_build_bracket_catalogue`, `_resolve_catalogue_brackets`; IR import block)
- Test: `tests/test_ocx_330rc1_ir.py`

- [ ] **Step 1: Write the failing tests** — append:

```python
class TestBracketCatalogue:
    def test_catalogue_is_built(self, brackets_ir):
        cat = brackets_ir.bracket_catalogue
        assert (cat.id, cat.name) == ("bktcat330", "Bracket catalogue")
        entry = cat.brackets["cbkt1"]
        assert entry.connection_kind == "PlatePlate"
        assert entry.customer_catalog_ref_name == "VENDOR-BKT-42"
        assert entry.bracket_shape == "Rectangular"
        assert entry.free_edge_radius.value == 0.4
        assert entry.origin.x == pytest.approx(0.750005)
        assert entry.outer_contour is not None

    def test_occurrence_resolves_catalogue_parameters(self, brackets_ir):
        b = brackets_ir.brackets["bkt_cat"]
        assert b.catalogue_bracket_ref.local_ref == "cbkt1"
        assert (b.transformation.origin.x, b.transformation.primary_axis.y) == (0.75, -1.0)
        assert b.parameters_from_catalogue is True
        assert (b.arm_length_u.value, b.arm_length_v.value) == (0.3, 0.25)
        assert b.free_edge_radius.value == 0.4
        assert (b.bracket_shape, b.number_of_supports) == ("Rectangular", 3)
        assert b.origin is None and b.udirection is None  # catalogue frame is local
        assert len(b.supports) == 3

    def test_unresolved_catalogue_ref_is_left_unresolved(self, tmp_path):
        ir = build_ir(write_model(tmp_path, brackets_model(catalogue_ref="missing")))
        b = ir.brackets["bkt_cat"]
        assert b.catalogue_bracket_ref.local_ref == "missing"
        assert b.parameters_from_catalogue is False
        assert b.arm_length_u is None
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py::TestBracketCatalogue -q`
Expected: FAIL — `AttributeError: 'NoneType' object has no attribute 'id'` / `catalogue_bracket_ref` is `None`.

- [ ] **Step 3: Implement**

(a) Add `IrBracketCatalogue` and `IrCatalogueBracket` to the IR import block.

(b) Extract the transformation helper — add near `_build_hole2d_contours`:

```python
    def _transformation(self, tr) -> IrTransformation | None:
        if tr is None:
            return None
        return IrTransformation(
            origin=self._pt(getattr(tr, "origin", None)),
            primary_axis=self._vec(getattr(tr, "primary_axis", None)),
            secondary_axis=self._vec(getattr(tr, "secondary_axis", None)),
        )
```

and in `_build_hole2d_contours` replace the inline block

```python
            tr = getattr(hc, "transformation", None)
            transformation = None
            if tr is not None:
                transformation = IrTransformation(
                    origin=self._pt(getattr(tr, "origin", None)),
                    primary_axis=self._vec(getattr(tr, "primary_axis", None)),
                    secondary_axis=self._vec(getattr(tr, "secondary_axis", None)),
                )
```

with

```python
            transformation = self._transformation(getattr(hc, "transformation", None))
```

(c) In `_build_bracket`'s `IrBracket(...)` call add after `supports=…`:

```python
            catalogue_bracket_ref=self._ref(getattr(raw, "catalogue_bracket_ref", None)),
            transformation=self._transformation(getattr(raw, "transformation", None)),
```

(d) Add the catalogue builder and resolver after `_build_bracket_supports`:

```python
    def _build_bracket_catalogue(self, root, ir: IrVessel) -> None:
        """OCX 3.3 ClassCatalogue/BracketCatalogue → ``ir.bracket_catalogue``."""
        cat = _first(getattr(_first(getattr(root, "class_catalogue", None)),
                             "bracket_catalogue", None))
        if cat is None:
            return
        brackets: dict[str, IrCatalogueBracket] = {}
        for cb in _children(getattr(cat, "catalogue_bracket", None)):
            cid = getattr(cb, "id", None)
            if not cid:
                continue
            brackets[cid] = IrCatalogueBracket(
                id=cid,
                name=getattr(cb, "name", None),
                guidref=getattr(cb, "guidref", None),
                connection_kind=self._enum(getattr(cb, "connection_kind", None)),
                customer_catalog_ref_name=getattr(cb, "customer_catalog_ref_name", None),
                outer_contour=self._build_contour(getattr(cb, "outer_contour", None)),
                **self._bracket_params(getattr(cb, "catalogue_bracket_parameters", None)),
            )
        ir.bracket_catalogue = IrBracketCatalogue(
            id=getattr(cat, "id", None) or "BracketCatalogue",
            name=getattr(cat, "name", None),
            brackets=brackets,
        )

    # Scalar parameters copied from a CatalogueBracket onto its occurrences;
    # origin/u/v-direction stay None (the catalogue frame is local).
    _CATALOGUE_BRACKET_FIELDS = (
        "arm_length_u", "arm_length_v", "unose", "vnose", "free_edge_radius",
        "number_of_supports", "bracket_shape", "feature_cope", "bracket_copes",
    )

    @staticmethod
    def _resolve_catalogue_brackets(ir: IrVessel) -> None:
        """Copy catalogue parameters onto brackets that use a CatalogueBracketRef."""
        catalogue = ir.bracket_catalogue.brackets if ir.bracket_catalogue else {}
        for bracket in ir.brackets.values():
            ref = bracket.catalogue_bracket_ref
            if ref is None:
                continue
            entry = catalogue.get(ref.local_ref)
            if entry is None:
                logger.warning(
                    f"Bracket {bracket.id!r}: CatalogueBracketRef {ref.local_ref!r} "
                    f"not found in the BracketCatalogue"
                )
                continue
            for name in OcxV3Builder._CATALOGUE_BRACKET_FIELDS:
                value = getattr(entry, name)
                setattr(bracket, name, list(value) if isinstance(value, list) else value)
            bracket.parameters_from_catalogue = True
```

(e) Wire into `build()`: after `self._build_sections(root, ir)` add

```python
        self._build_bracket_catalogue(root, ir)
```

and after the panel loop (`for panel_raw in getattr(vessel_raw, "panel", []): …`), before `# --- arrangement ---`, add

```python
        self._resolve_catalogue_brackets(ir)
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q` then `uv run pytest -q`
Expected: all PASS (the hole-contour refactor is covered by the existing suite).

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py
git commit -m "feat(core): bracket catalogue and catalogue-bracket resolution (OCX 3.3)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 11: userDefinedPurpose, BulbFlat Width, Ellipse hole

**Files:**
- Modify: `packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py` (`_build_compartments` ~1622, `_build_physical_spaces` ~1656, BulbFlat branch ~1151)
- Test: `tests/test_ocx_330rc1_ir.py`

Compartments/physical spaces need large mandatory sub-trees in XML, so they are tested with inline stub objects (repo convention for raw OCX objects).

- [ ] **Step 1: Write the failing tests** — append (add `from types import SimpleNamespace`, `from ocx_model_core.model.ir import IrVessel`, and `BULB_FLAT_ID, misc_model` to the imports):

```python
class TestMiscAdditions:
    def test_user_defined_purpose(self):
        arrangement = SimpleNamespace(
            compartment=[SimpleNamespace(id="c1", user_defined_purpose="Bait tank")],
            physical_space=[SimpleNamespace(id="ps1", user_defined_purpose="Gym")],
        )
        ir = IrVessel(id="v")
        builder = OcxV3Builder()
        builder._build_compartments(arrangement, ir)
        builder._build_physical_spaces(arrangement, ir)
        assert ir.compartments["c1"].user_defined_purpose == "Bait tank"
        assert ir.physical_spaces["ps1"].user_defined_purpose == "Gym"

    def test_bulb_flat_width_and_ellipse_hole(self, tmp_path):
        ir = build_ir(write_model(tmp_path, misc_model()))
        bulb = ir.sections[BULB_FLAT_ID]
        assert bulb.width.value == 0.038
        assert bulb.flange_width is None
        hole = ir.hole_shape_catalogue.holes["hole_e1"].parametric
        assert hole.variant == "ellipse"
        assert (hole.height.value, hole.width.value) == (0.4, 0.6)
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py::TestMiscAdditions -q`
Expected: `test_user_defined_purpose` FAILS (`None == 'Bait tank'`); `test_bulb_flat_width_and_ellipse_hole` FAILS on `bulb.width` being `None` (the ellipse part already works through `_parametric_hole`).

- [ ] **Step 3: Implement**

In `_build_compartments`, add to the `IrCompartment(...)` call after `cog=self._cog(cp),`:

```python
                user_defined_purpose=getattr(raw, "user_defined_purpose", None),
```

In `_build_physical_spaces`, add to `IrPhysicalSpace(...)` after `space_type=…`:

```python
                user_defined_purpose=getattr(raw, "user_defined_purpose", None),
```

In the `if stype == "BulbFlat":` branch, add after `bulb_bottom_radius=…`:

```python
                width=self._qty(getattr(data, "width", None)),
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_ocx_330rc1_ir.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add packages/ocx-model-core/src/ocx_model_core/builders/v3_builder.py tests/test_ocx_330rc1_ir.py
git commit -m "feat(core): userDefinedPurpose and BulbFlat Width (OCX 3.3)" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 12: Docs and full verification

**Files:**
- Modify: `README.md:32`, `.github/copilot-instructions.md`, `packages/ocx-model-core/CHANGELOG.md`

- [ ] **Step 1: `README.md`** — replace `3.2.0 and 3.3.0 schemas` with `3.2.0 and 3.3.0rc1 (draft) schemas` on line 32 (keep the surrounding sentence).

- [ ] **Step 2: `.github/copilot-instructions.md`**

In the layout tree, under `ocx-model-core/src/ocx_model_core/`, after the `├── schemas/ …` line add:

```
│   │       ├── _draft_bindings/ ← generated bindings for unreleased OCX drafts (ocx_330rc1); DynamicLoader fallback
```

At the end of "Builder conventions" add:

```markdown
- OCX 3.3.0 is supported as the draft release candidate `3.3.0rc1`
  (namespace `//V330rc1//`, vendored in `schemas/ocx_330rc1/`). Its binding
  is not on PyPI: it is generated into `_draft_bindings/ocx_330rc1/` (see the
  README there; excluded from ruff), and `DynamicLoader` falls back to it.
  3.3 brackets are either parametric (`BracketParameters` + `LimitedBy` or
  `Support1..5Limit`) or catalogue occurrences (`CatalogueBracketRef` +
  `Transformation`); the builder copies the catalogue's scalar parameters
  onto `IrBracket` and sets `parameters_from_catalogue=True`.
```

- [ ] **Step 3: `packages/ocx-model-core/CHANGELOG.md`** — add at the top (below the title):

```markdown
## Unreleased

### Added

- OCX 3.3.0 draft support as release candidate `3.3.0rc1`: vendored XSD
  (`schemas/ocx_330rc1/`), a generated draft binding in `_draft_bindings/`
  used by `DynamicLoader` when the `ocx` package lacks the version, namespace
  detection of `rcN` versions, and `OcxV3Builder` registered for `(3, 3)`.
- IR: `IrBracket` gains `bracket_shape`, `bracket_copes` (`IrBracketCope`),
  `flange_snipe_angle`, `flange_direction`, `limited_by`, ordered `supports`
  (`IrBracketSupport`), `catalogue_bracket_ref`, `transformation` and
  `parameters_from_catalogue`; `IrVessel.bracket_catalogue`
  (`IrBracketCatalogue` / `IrCatalogueBracket`);
  `IrCompartment` / `IrPhysicalSpace.user_defined_purpose`;
  `IrBulbFlatSection.width`. All appended with empty defaults.
- `IrLimitedByRef.ref_type` adds `PlateRef`, `PillarRef`, `BracketRef`.

### Removed

- The stale vendored `schemas/ocx_330/` and its `"3.3.0"` entry in
  `SUPPORTED_VERSIONS` (replaced by `"3.3.0rc1"`).
```

- [ ] **Step 4: Full verification**

Run: `uv run pytest -q`
Expected: all PASS, no new failures vs. `main`.
Run: `uv run ruff check`
Expected: `All checks passed!`

- [ ] **Step 5: Commit**

```powershell
git add README.md .github/copilot-instructions.md packages/ocx-model-core/CHANGELOG.md
git commit -m "docs: document OCX 3.3.0rc1 draft support" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```
