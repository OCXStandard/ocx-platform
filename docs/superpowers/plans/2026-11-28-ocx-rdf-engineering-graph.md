# OCX → RDF Engineering Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a workspace package `ocx-rdf` that converts an OCX model to an RDF engineering graph whose parts are anchored to `ocx-integrity` part hashes and whose revision is the manifest Merkle root.

**Architecture:** A generic engine walks a declarative mapping table over the schema-neutral `IrVessel` and writes triples into a per-revision named graph (`{revision}/eng`). Part IRIs come from the integrity `part_id()`; when a manifest (or key) is available a second graph (`{revision}/integrity`) carries one `ocxi:PartState` node per manifest part, with the part hash as its IRI. A third graph (`{revision}/meta`) records provenance. Three Turtle ontology files ship as package data.

**Tech Stack:** Python ≥ 3.12, uv workspace, rdflib ≥ 7, typer, loguru, lxml (via ocx-model-core), pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-ocx-rdf-engineering-graph-design.md`

---

## Background for the implementer

- Run everything from the repo root `C:\PythonDev\ocx-platform`. Package management is **uv only**.
- The IR lives in `packages/ocx-model-core/src/ocx_model_core/model/ir/`. `IrVessel` holds flat dicts keyed by XML id: `panels`, `plates`, `stiffeners`, `brackets`, `pillars`, `edge_reinforcements`, `seams`, `compartments`, `physical_spaces`, `materials`, `sections`, `ref_planes`, `coordinate_systems`.
- `Quantity(value, unit)` carries a raw OCX unit id (`"Umm"`); `IrVessel.unit_registry` maps unit ids to `IrUnit` (with `to_si_factor`, `si_symbol`).
- `Ref(local_ref, guidref)` is a reference; `IrLimitedByRef` has `ref_type`, `local_ref`, `guidref`.
- `ocx_integrity.records.common.part_id(obj)` returns `(part_id, id_source)`: `(guidref, "guid")` or `(id, "xml_id")`. `vessel_part_id(vessel)` returns `"vessel:<id>"`.
- `ocx_integrity.quantize.Quantizer(registry, warn).quantity(q)` returns an SI decimal **string** (e.g. `"0.012000"`), or a `dict` when the unit is unknown (it calls `warn` itself).
- `ocx_integrity.Manifest` has `.root` (hex), `.parts: dict[part_id, PartEntry]`, `.ordered_ids()`, `.source`. `PartEntry` has `.kind`, `.id_source`, `.part_hash`, `.aspects: dict[aspect, hex]`.
- `tests/integrity_fixtures.py` provides `KEY` and `make_vessel()` (1 panel `P1`, plate `PL1`, stiffener `ST1`, seam `SE1`, compartment `C1`, material `M1`, section `S1`; 6 manifest parts including the vessel).
- Logging: `loguru` only. No `print()`.
- Tests live in the shared root `tests/` folder and import fixtures as `from tests.… import …`.

## File structure

| File | Responsibility |
|---|---|
| `packages/ocx-rdf/pyproject.toml` | Package metadata, deps, `ocx-rdf` script |
| `packages/ocx-rdf/README.md` | Usage, IRI policy, deviations, limitations |
| `src/ocx_rdf/__init__.py` | Public API + `__version__` |
| `src/ocx_rdf/namespaces.py` | Namespaces and base IRIs |
| `src/ocx_rdf/errors.py` | `RdfError`, `ManifestMismatchError` |
| `src/ocx_rdf/iris.py` | `IriPolicy` |
| `src/ocx_rdf/concepts.py` | Enumeration value → concept IRI |
| `src/ocx_rdf/mapping.py` | `MAPPING` table (data only) |
| `src/ocx_rdf/engine.py` | Walks `MAPPING` → engineering graph |
| `src/ocx_rdf/integrity.py` | Part-ID checks, state nodes, revision node |
| `src/ocx_rdf/meta.py` | PROV activity |
| `src/ocx_rdf/convert.py` | `convert_vessel()` orchestration |
| `src/ocx_rdf/writer.py` | TriG / N-Quads output |
| `src/ocx_rdf/cli.py` | `ocx-rdf` entrypoint |
| `src/ocx_rdf/ontology/__init__.py` | Marks the resource package |
| `src/ocx_rdf/ontology/generate_ocxf.py` | Regenerates `ocxf.ttl` from the 3.2.0 XSD |
| `src/ocx_rdf/ontology/{ocxo,ocxf,ocxi}.ttl` | Ontology artefacts |
| `tests/rdf_fixtures.py` | Synthetic vessel for the RDF tests |
| `tests/test_rdf_*.py` | Tests |

All `src/…` paths below are relative to `packages/ocx-rdf/`.

---

### Task 1: Scaffold the `ocx-rdf` workspace member

**Files:**
- Create: `packages/ocx-rdf/pyproject.toml`
- Create: `packages/ocx-rdf/README.md`
- Create: `packages/ocx-rdf/src/ocx_rdf/__init__.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/namespaces.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/errors.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/ontology/__init__.py`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "ocx-rdf"
version = "0.1.0"
description = "OCX model to RDF engineering graph, anchored to ocx-integrity part hashes"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "ocx-model-core>=0.7,<0.8",
    "ocx-integrity>=0.3.1,<0.4",
    "rdflib>=7.0",
    "typer>=0.9",
    "loguru>=0.7",
]

[project.scripts]
ocx-rdf = "ocx_rdf.cli:entrypoint"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/ocx_rdf"]

[tool.uv.sources]
ocx-model-core = { workspace = true }
ocx-integrity = { workspace = true }
```

- [ ] **Step 2: Create a one-line `README.md`** (expanded in Task 10)

```markdown
# ocx-rdf

OCX model → RDF engineering graph, anchored to `ocx-integrity` part hashes.
```

- [ ] **Step 3: Create `src/ocx_rdf/namespaces.py`**

```python
"""Namespaces and base IRIs used by the mapper and the ontology files."""

from __future__ import annotations

from rdflib import Namespace

OCXO = Namespace("https://w3id.org/ocx/onto#")
OCXF = Namespace("https://w3id.org/ocx/function#")
OCXI = Namespace("https://w3id.org/ocx/integrity#")

MODEL_BASE = "https://w3id.org/ocx/model/"
STATE_BASE = "https://w3id.org/ocx/state/sha256/"

ONTOLOGY_VERSION = "0.1.0"

PREFIXES = {"ocxo": OCXO, "ocxf": OCXF, "ocxi": OCXI}
```

- [ ] **Step 4: Create `src/ocx_rdf/errors.py`**

```python
"""Exception hierarchy for ocx-rdf."""

from __future__ import annotations

_SHOWN = 20


class RdfError(Exception):
    """Base class for all ocx-rdf errors."""


class ManifestMismatchError(RdfError):
    """The model's part IDs differ from the manifest's."""

    def __init__(self, missing: list[str], extra: list[str]) -> None:
        self.missing = missing  # in the manifest, not in the model
        self.extra = extra  # in the model, not in the manifest
        parts = []
        if missing:
            parts.append(f"{len(missing)} missing from the model: {', '.join(missing[:_SHOWN])}")
        if extra:
            parts.append(f"{len(extra)} not in the manifest: {', '.join(extra[:_SHOWN])}")
        super().__init__("model does not match the manifest; " + "; ".join(parts))
```

- [ ] **Step 5: Create `src/ocx_rdf/ontology/__init__.py`**

```python
"""Ontology artefacts (Turtle) shipped as package data."""
```

- [ ] **Step 6: Create `src/ocx_rdf/__init__.py`** (public API is added in Task 6)

```python
"""ocx-rdf — OCX model → RDF engineering graph anchored to ocx-integrity part hashes."""

__version__ = "0.1.0"
```

- [ ] **Step 7: Sync the workspace and verify the package imports**

Run: `uv sync --dev --all-packages`
Then: `uv run python -c "import ocx_rdf, rdflib; print(ocx_rdf.__version__, rdflib.__version__)"`
Expected: `0.1.0 7.x.y` (any rdflib 7 version).

- [ ] **Step 8: Commit**

```bash
git add packages/ocx-rdf uv.lock
git commit -m "feat(rdf): scaffold ocx-rdf workspace member"
```

---

### Task 2: IRI policy

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/iris.py`
- Test: `tests/test_rdf_iris.py`

- [ ] **Step 1: Write the failing tests**

```python
"""IRI policy: part, state, revision and graph IRIs."""

from __future__ import annotations

from types import SimpleNamespace

from ocx_rdf.iris import IriPolicy
from rdflib import URIRef

MODEL = "https://w3id.org/ocx/model/V1"
GUID = "B6D18D80-2D36-4F79-8657-F682B4D33553"


def test_model_iri_is_percent_encoded():
    assert IriPolicy("V 1/a").model == URIRef("https://w3id.org/ocx/model/V%201%2Fa")


def test_guid_part_is_lowercase_urn_uuid_without_braces():
    policy = IriPolicy("V1")
    expected = URIRef("urn:uuid:b6d18d80-2d36-4f79-8657-f682b4d33553")
    assert policy.part(GUID, "guid") == expected
    assert policy.part("{" + GUID + "}", "guid") == expected
    assert policy.warnings() == []


def test_part_without_guid_is_model_local_and_reported():
    policy = IriPolicy("V1")
    assert policy.part("ST 1", "xml_id") == URIRef(f"{MODEL}/id/ST%201")
    assert policy.warnings() == [
        "1 part(s) have no GUID; their IRIs are not stable across exports"
    ]


def test_invalid_guid_falls_back_to_model_local_and_is_reported():
    policy = IriPolicy("V1")
    assert policy.part("G-PL-1", "guid") == URIRef(f"{MODEL}/id/G-PL-1")
    assert policy.warnings() == ["1 GUID(s) are not valid UUIDs; model-local IRIs were used"]


def test_vessel_part_is_the_model():
    policy = IriPolicy("V1")
    assert policy.part("vessel:V1", "vessel") == URIRef(MODEL)


def test_for_obj_uses_the_integrity_part_id():
    policy = IriPolicy("V1")
    with_guid = SimpleNamespace(id="PL1", guidref=GUID)
    without = SimpleNamespace(id="PL2", guidref=None)
    assert policy.for_obj(with_guid) == policy.part(GUID, "guid")
    assert policy.for_obj(without) == URIRef(f"{MODEL}/id/PL2")


def test_state_revision_and_graph_iris():
    policy = IriPolicy("V1")
    assert policy.state("ab" * 32) == URIRef("https://w3id.org/ocx/state/sha256/" + "ab" * 32)
    with_root = policy.revision("cd" * 32, "ef" * 32)
    assert with_root == URIRef(f"{MODEL}/rev/" + "cd" * 32)
    assert policy.revision(None, "ef" * 32) == URIRef(f"{MODEL}/rev/file-" + "ef" * 32)
    assert policy.graph(with_root, "eng") == URIRef(f"{with_root}/eng")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_iris.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_rdf.iris'`

- [ ] **Step 3: Implement `src/ocx_rdf/iris.py`**

```python
"""IRI policy: every IRI the mapper mints is built here."""

from __future__ import annotations

import uuid
from typing import Any
from urllib.parse import quote

from ocx_integrity.records.common import part_id
from rdflib import URIRef

from ocx_rdf.namespaces import MODEL_BASE, STATE_BASE


def _uuid(text: str) -> str | None:
    """Canonical lowercase UUID, or ``None`` when ``text`` is not a UUID."""
    try:
        return str(uuid.UUID(text.strip().strip("{}")))
    except ValueError:
        return None


class IriPolicy:
    """Mints model, part, state, revision and graph IRIs for one vessel."""

    def __init__(self, vessel_id: str) -> None:
        self.model = URIRef(MODEL_BASE + quote(vessel_id, safe=""))
        self._without_guid: set[str] = set()
        self._invalid_guid: set[str] = set()

    def part(self, pid: str, id_source: str) -> URIRef:
        """IRI for an integrity part ID (``id_source``: guid / xml_id / vessel)."""
        if id_source == "vessel":
            return self.model
        if id_source == "guid":
            canonical = _uuid(pid)
            if canonical is not None:
                return URIRef(f"urn:uuid:{canonical}")
            self._invalid_guid.add(pid)
        else:
            self._without_guid.add(pid)
        return URIRef(f"{self.model}/id/{quote(pid, safe='')}")

    def for_obj(self, obj: Any) -> URIRef:
        """IRI for an IR object, using the same rule as the integrity manifest."""
        return self.part(*part_id(obj))

    @staticmethod
    def state(part_hash: str) -> URIRef:
        return URIRef(STATE_BASE + part_hash)

    def revision(self, root: str | None, file_sha256: str) -> URIRef:
        tail = root if root is not None else f"file-{file_sha256}"
        return URIRef(f"{self.model}/rev/{tail}")

    @staticmethod
    def graph(revision: URIRef, name: str) -> URIRef:
        return URIRef(f"{revision}/{name}")

    def warnings(self) -> list[str]:
        """Summary warnings for the IRIs minted so far."""
        out = []
        if self._without_guid:
            out.append(
                f"{len(self._without_guid)} part(s) have no GUID; "
                "their IRIs are not stable across exports"
            )
        if self._invalid_guid:
            out.append(
                f"{len(self._invalid_guid)} GUID(s) are not valid UUIDs; "
                "model-local IRIs were used"
            )
        return out
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_iris.py`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/iris.py tests/test_rdf_iris.py
git commit -m "feat(rdf): IRI policy shared with the integrity part id"
```

---

### Task 3: Concepts and the function vocabulary (`ocxf.ttl`)

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/concepts.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/ontology/generate_ocxf.py`
- Create (generated): `packages/ocx-rdf/src/ocx_rdf/ontology/ocxf.ttl`
- Test: `tests/test_rdf_concepts.py`

- [ ] **Step 1: Write the failing tests**

```python
"""functionType / tightness values → concept IRIs, and the generated ocxf vocabulary."""

from __future__ import annotations

from importlib.resources import files

from ocx_rdf.concepts import function_concept, known_function_concepts, tightness_concept
from ocx_rdf.namespaces import OCXF, OCXO
from ocx_rdf.ontology.generate_ocxf import build_graph, function_types
from rdflib import Graph
from rdflib.namespace import SKOS


def test_function_concept_local_name():
    assert function_concept("DECK: Cargo deck") == OCXF.DECK_Cargo_deck
    assert function_concept("DECK") == OCXF.DECK


def test_tightness_concept_is_case_insensitive_and_none_when_unknown():
    assert tightness_concept("WaterTight") == OCXO.WaterTight
    assert tightness_concept("watertight") == OCXO.WaterTight
    assert tightness_concept("Undefined") == OCXO.Undefined
    assert tightness_concept("Leaky") is None


def test_every_xsd_function_type_is_a_known_concept():
    values = [value for value, _ in function_types()]
    assert "DECK: Cargo deck" in values
    known = known_function_concepts()
    assert all(function_concept(v) in known for v in values)


def test_two_level_values_have_a_broader_family():
    graph = build_graph()
    assert (OCXF.DECK_Cargo_deck, SKOS.broader, OCXF.DECK) in graph
    assert (OCXF.DECK, SKOS.inScheme, OCXF.FunctionTypes) in graph


def test_committed_ocxf_matches_the_generator():
    committed = Graph().parse(
        data=(files("ocx_rdf.ontology") / "ocxf.ttl").read_text(encoding="utf-8"),
        format="turtle",
    )
    assert set(committed) == set(build_graph())
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_concepts.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_rdf.concepts'`

- [ ] **Step 3: Implement `src/ocx_rdf/concepts.py`**

```python
"""Enumeration values → concept IRIs (function vocabulary, tightness)."""

from __future__ import annotations

import re
from functools import lru_cache
from importlib.resources import files

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import SKOS

from ocx_rdf.namespaces import OCXF, OCXO

_NON_ALNUM = re.compile(r"[^0-9A-Za-z]+")

_TIGHTNESS = {
    "watertight": OCXO.WaterTight,
    "gastight": OCXO.GasTight,
    "nontight": OCXO.NonTight,
    "undefined": OCXO.Undefined,
}


def local_name(value: str) -> str:
    """``"BRACKET: End bracket"`` → ``"BRACKET_End_bracket"``."""
    return _NON_ALNUM.sub("_", value).strip("_")


def function_concept(value: str) -> URIRef:
    return OCXF[local_name(value)]


def tightness_concept(value: str) -> URIRef | None:
    return _TIGHTNESS.get(value.strip().lower())


@lru_cache(maxsize=1)
def known_function_concepts() -> frozenset[URIRef]:
    """Concepts declared in the shipped ``ocxf.ttl``."""
    text = (files("ocx_rdf.ontology") / "ocxf.ttl").read_text(encoding="utf-8")
    graph = Graph().parse(data=text, format="turtle")
    return frozenset(s for s in graph.subjects(RDF.type, SKOS.Concept) if isinstance(s, URIRef))
```

- [ ] **Step 4: Implement `src/ocx_rdf/ontology/generate_ocxf.py`**

```python
"""Regenerate ``ocxf.ttl`` from the functionType enumeration in the vendored OCX 3.2.0 XSD.

Repo-internal:  uv run python -m ocx_rdf.ontology.generate_ocxf
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from loguru import logger
from lxml import etree
from rdflib import RDF, RDFS, Graph, Literal
from rdflib.namespace import SKOS

from ocx_rdf.concepts import function_concept
from ocx_rdf.namespaces import OCXF

_XS = "{http://www.w3.org/2001/XMLSchema}"


def function_types() -> list[tuple[str, str | None]]:
    """``(value, documentation)`` for every functionType enumeration value."""
    xsd = files("ocx_model_core") / "schemas" / "ocx_320" / "OCX_Schema.xsd"
    with xsd.open("rb") as fh:
        root = etree.parse(fh).getroot()
    attribute = root.find(f".//{_XS}attribute[@name='functionType']")
    if attribute is None:
        raise RuntimeError("functionType attribute not found in the OCX 3.2.0 XSD")
    out: list[tuple[str, str | None]] = []
    for enum in attribute.iter(f"{_XS}enumeration"):
        doc = enum.find(f"{_XS}annotation/{_XS}documentation")
        text = " ".join(doc.text.split()) if doc is not None and doc.text else None
        out.append((enum.get("value"), text or None))
    return out


def build_graph() -> Graph:
    graph = Graph()
    graph.bind("ocxf", OCXF)
    graph.bind("skos", SKOS)
    scheme = OCXF.FunctionTypes
    graph.add((scheme, RDF.type, SKOS.ConceptScheme))
    graph.add((scheme, RDFS.label, Literal("OCX function types")))
    for value, doc in function_types():
        concept = function_concept(value)
        graph.add((concept, RDF.type, SKOS.Concept))
        graph.add((concept, SKOS.prefLabel, Literal(value)))
        graph.add((concept, SKOS.inScheme, scheme))
        if doc:
            graph.add((concept, SKOS.definition, Literal(doc)))
        family, sep, _ = value.partition(":")
        if sep:
            broader = function_concept(family)
            graph.add((concept, SKOS.broader, broader))
            graph.add((broader, RDF.type, SKOS.Concept))
            graph.add((broader, SKOS.prefLabel, Literal(family.strip())))
            graph.add((broader, SKOS.inScheme, scheme))
    return graph


def main() -> None:
    target = Path(__file__).with_name("ocxf.ttl")
    target.write_text(build_graph().serialize(format="turtle"), encoding="utf-8")
    logger.info("Wrote {}", target)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Generate `ocxf.ttl`**

Run: `uv run python -m ocx_rdf.ontology.generate_ocxf`
Expected: log line `Wrote …\ontology\ocxf.ttl`; the file exists and contains `ocxf:DECK_Cargo_deck`.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_concepts.py`
Expected: 5 passed

- [ ] **Step 7: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/concepts.py packages/ocx-rdf/src/ocx_rdf/ontology tests/test_rdf_concepts.py
git commit -m "feat(rdf): function vocabulary generated from the OCX 3.2.0 XSD"
```

---

### Task 4: Mapping table and engine (engineering graph)

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/mapping.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/engine.py`
- Create: `tests/rdf_fixtures.py`
- Test: `tests/test_rdf_mapping.py`

- [ ] **Step 1: Create the shared fixture `tests/rdf_fixtures.py`**

```python
"""Synthetic IrVessel for the ocx-rdf tests (extends the integrity fixture)."""

from __future__ import annotations

from ocx_model_core.model.ir import (
    IrCoordinateSystem,
    IrRefPlane,
    IrVessel,
    Quantity,
)
from rdflib import Literal
from rdflib.namespace import XSD

from tests.integrity_fixtures import make_vessel

MODEL = "https://w3id.org/ocx/model/V1"
PLATE_UUID = "b6d18d80-2d36-4f79-8657-f682b4d33553"
PANEL_UUID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def dec(text: str) -> Literal:
    """An xsd:decimal literal with exactly this lexical form."""
    return Literal(text, datatype=XSD.decimal, normalize=False)


def make_rdf_vessel() -> IrVessel:
    """The integrity fixture with real UUIDs, a function type and a ref plane."""
    vessel = make_vessel()
    vessel.plates["PL1"].guidref = PLATE_UUID.upper()
    vessel.panels["P1"].guidref = PANEL_UUID
    vessel.panels["P1"].function_type = "DECK: Cargo deck"
    vessel.plates["PL1"].function_type = "DECK: Cargo deck"
    vessel.plates["PL1"].function_type_inherited = True
    vessel.ref_planes["FR10"] = IrRefPlane(
        id="FR10", name="Frame 10", location=Quantity(8000.0, "Umm")
    )
    vessel.coordinate_systems["CS"] = IrCoordinateSystem(id="CS", x_ref_plane_ids=["FR10"])
    return vessel
```

- [ ] **Step 2: Write the failing tests**

```python
"""Engineering graph produced by the mapping table."""

from __future__ import annotations

from ocx_model_core.model.ir import IrLimitedByRef, Quantity, Ref
from ocx_rdf.engine import build_engineering_graph
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXF, OCXO
from rdflib import RDF, RDFS, BNode, Graph, Literal, URIRef

from tests.rdf_fixtures import MODEL, PANEL_UUID, PLATE_UUID, dec, make_rdf_vessel

M = URIRef(MODEL)
PANEL = URIRef(f"urn:uuid:{PANEL_UUID}")
PLATE = URIRef(f"urn:uuid:{PLATE_UUID}")
STIFFENER = URIRef(f"{MODEL}/id/ST1")
SEAM = URIRef(f"{MODEL}/id/SE1")
MATERIAL = URIRef(f"{MODEL}/id/G-MAT-1")
SECTION = URIRef(f"{MODEL}/id/S1")
COMPARTMENT = URIRef(f"{MODEL}/id/G-COMP-1")
REF_PLANE = URIRef(f"{MODEL}/id/FR10")


def _build(vessel=None):
    vessel = vessel or make_rdf_vessel()
    graph, warnings = Graph(), []
    build_engineering_graph(graph, vessel, IriPolicy(vessel.id), warnings.append)
    return graph, warnings


def test_vessel_and_part_typing():
    g, _ = _build()
    assert (M, RDF.type, OCXO.Vessel) in g
    assert (M, RDFS.label, Literal("Test vessel")) in g
    assert (PANEL, RDF.type, OCXO.Panel) in g
    assert (PLATE, RDF.type, OCXO.Plate) in g
    assert (STIFFENER, RDF.type, OCXO.Stiffener) in g
    assert (SEAM, RDF.type, OCXO.Seam) in g
    assert (COMPARTMENT, RDF.type, OCXO.Compartment) in g
    assert (MATERIAL, RDF.type, OCXO.Material) in g
    assert (SECTION, RDF.type, OCXO.FlatBar) in g
    assert (PLATE, OCXO.partOfModel, M) in g


def test_panel_topology_and_concepts():
    g, _ = _build()
    assert (PANEL, OCXO.composedOf, PLATE) in g
    assert (PANEL, OCXO.composedOf, SEAM) in g
    assert (PANEL, OCXO.stiffenedBy, STIFFENER) in g
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER}
    assert (PANEL, OCXO.functionType, OCXF.DECK_Cargo_deck) in g
    assert (PANEL, OCXO.tightness, OCXO.WaterTight) in g
    assert (COMPARTMENT, OCXO.boundedBy, PANEL) in g
    assert (COMPARTMENT, OCXO.compartmentPurpose, Literal("Ballast")) in g


def test_plate_and_stiffener_properties():
    g, _ = _build()
    assert (PLATE, RDFS.label, Literal("Deck plate")) in g
    assert (PLATE, OCXO.hasMaterial, MATERIAL) in g
    assert (PLATE, OCXO.thickness, dec("0.012000")) in g
    assert (PLATE, OCXO.dryWeight, dec("1500.000")) in g
    assert (PLATE, OCXO.functionTypeInherited, Literal(True)) in g
    assert (PANEL, OCXO.functionTypeInherited, None) not in g
    assert (PANEL, OCXO.dryWeight, dec("1800.000")) in g
    assert (STIFFENER, OCXO.hasMaterial, MATERIAL) in g
    assert (STIFFENER, OCXO.hasSection, SECTION) in g


def test_catalogue_and_ref_plane_properties():
    g, _ = _build()
    assert (MATERIAL, OCXO.grade, Literal("AH36")) in g
    assert (MATERIAL, OCXO.density, dec("7850.000")) in g
    assert (MATERIAL, OCXO.yieldStress, dec("355000000")) in g
    assert (SECTION, OCXO.sectionHeight, dec("0.200000")) in g
    assert (SECTION, OCXO.sectionWidth, dec("0.012000")) in g
    assert (REF_PLANE, RDF.type, OCXO.RefPlane) in g
    assert (REF_PLANE, OCXO.referenceLocation, dec("8.000000")) in g
    assert (REF_PLANE, OCXO.axis, Literal("X")) in g


def test_steel_material_class_and_unit_independence():
    vessel = make_rdf_vessel()
    vessel.materials["M1"].material_type = "steel"
    vessel.plates["PL1"].thickness = Quantity(0.012, "Um")
    g, _ = _build(vessel)
    assert (MATERIAL, RDF.type, OCXO.Steel) in g
    assert (PLATE, OCXO.thickness, dec("0.012000")) in g


def test_unresolved_reference_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.stiffeners["ST1"].section_ref = Ref("NOPE")
    g, warnings = _build(vessel)
    assert (STIFFENER, OCXO.hasSection, None) not in g
    assert warnings == ["unresolved reference 'NOPE' on stiffener ST1"]


def test_unknown_unit_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].thickness = Quantity(12.0, "Ufurlong")
    g, warnings = _build(vessel)
    assert (PLATE, OCXO.thickness, None) not in g
    assert warnings == ["unknown unit 'Ufurlong' on plate PL1"]


def test_unknown_concepts_warn():
    vessel = make_rdf_vessel()
    vessel.panels["P1"].function_type = "MADE UP: Thing"
    vessel.panels["P1"].tightness = "Leaky"
    g, warnings = _build(vessel)
    assert (PANEL, OCXO.functionType, OCXF.MADE_UP_Thing) in g
    assert (PANEL, OCXO.tightness, None) not in g
    assert sorted(warnings) == [
        "function type 'MADE UP: Thing' is not in the ocxf vocabulary on panel P1",
        "unknown tightness 'Leaky' on panel P1",
    ]


def test_geometry_limits_are_skipped_silently():
    vessel = make_rdf_vessel()
    vessel.panels["P1"].limited_by.append(IrLimitedByRef("SurfaceRef", "SURF1"))
    g, warnings = _build(vessel)
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER}
    assert warnings == []


def test_no_blank_nodes():
    g, _ = _build()
    assert not any(isinstance(term, BNode) for triple in g for term in triple)
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_mapping.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_rdf.engine'`

- [ ] **Step 4: Implement `src/ocx_rdf/mapping.py`**

```python
"""Declarative IR → RDF mapping table. Data only; the engine interprets it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from rdflib import RDFS, URIRef

from ocx_rdf.namespaces import OCXO


class V(Enum):
    """How an IR field value becomes a triple object."""

    LITERAL = "literal"  # str / bool / int / float
    QUANTITY = "quantity"  # Quantity → xsd:decimal in SI
    REF = "ref"  # Ref, IrLimitedByRef, XML id, or a list of those → part IRI
    CONCEPT = "concept"  # enumeration string → concept IRI


@dataclass(frozen=True)
class FieldMap:
    field: str  # IR attribute; dots walk into nested objects
    prop: URIRef
    kind: V
    scheme: str | None = None  # CONCEPT only: "function" | "tightness"
    ref_types: frozenset[str] | None = None  # REF only: keep these IrLimitedByRef types


@dataclass(frozen=True)
class KindMap:
    kind: str
    collection: str  # IrVessel attribute holding {xml id: object}
    cls: URIRef
    fields: tuple[FieldMap, ...]
    class_field: str | None = None  # IR attribute selecting a more specific class
    classes: Mapping[str, URIRef] = field(default_factory=dict)

    def class_for(self, obj: Any) -> URIRef:
        if self.class_field is None:
            return self.cls
        return self.classes.get(getattr(obj, self.class_field, None) or "", self.cls)


def _lit(name: str, prop: URIRef) -> FieldMap:
    return FieldMap(name, prop, V.LITERAL)


def _qty(name: str, prop: URIRef) -> FieldMap:
    return FieldMap(name, prop, V.QUANTITY)


def _ref(name: str, prop: URIRef, ref_types: frozenset[str] | None = None) -> FieldMap:
    return FieldMap(name, prop, V.REF, ref_types=ref_types)


_LABEL = _lit("name", RDFS.label)
_FUNCTION = FieldMap("function_type", OCXO.functionType, V.CONCEPT, scheme="function")
_MATERIAL = _ref("material_ref", OCXO.hasMaterial)
_SECTION = _ref("section_ref", OCXO.hasSection)
_DRY_WEIGHT = _qty("mass_properties.moulded_dry_weight", OCXO.dryWeight)

# LimitedBy entries that point at mapped objects; geometry limits stay in the OCX file.
_PART_LIMITS = frozenset(
    {"PanelRef", "StiffenerRef", "SeamRef", "EdgeReinforcementRef", "GridRef"}
)

SECTION_TYPES: tuple[str, ...] = (
    "RectangularTube", "OctagonBar", "SquareBar", "BulbFlat", "FlatBar", "HalfRoundBar",
    "HexagonBar", "RoundBar", "UBar", "IBar", "LBarOF", "ZBar", "LBarOW", "LBar", "TBar",
    "Tube",
)  # fmt: skip

MAPPING: tuple[KindMap, ...] = (
    KindMap(
        "panel",
        "panels",
        OCXO.Panel,
        (
            _LABEL,
            _FUNCTION,
            FieldMap("tightness", OCXO.tightness, V.CONCEPT, scheme="tightness"),
            _ref("plate_ids", OCXO.composedOf),
            _ref("bracket_ids", OCXO.composedOf),
            _ref("pillar_ids", OCXO.composedOf),
            _ref("edge_reinforcement_ids", OCXO.composedOf),
            _ref("seam_ids", OCXO.composedOf),
            _ref("stiffener_ids", OCXO.stiffenedBy),
            _ref("limited_by", OCXO.limitedBy, _PART_LIMITS),
            _DRY_WEIGHT,
        ),
    ),
    KindMap(
        "plate",
        "plates",
        OCXO.Plate,
        (_LABEL, _FUNCTION, _MATERIAL, _qty("thickness", OCXO.thickness), _DRY_WEIGHT),
    ),
    KindMap(
        "stiffener",
        "stiffeners",
        OCXO.Stiffener,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap(
        "bracket",
        "brackets",
        OCXO.Bracket,
        (_LABEL, _FUNCTION, _MATERIAL, _qty("thickness", OCXO.thickness), _DRY_WEIGHT),
    ),
    KindMap(
        "pillar",
        "pillars",
        OCXO.Pillar,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap(
        "edge_reinforcement",
        "edge_reinforcements",
        OCXO.EdgeReinforcement,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap("seam", "seams", OCXO.Seam, (_LABEL,)),
    KindMap(
        "compartment",
        "compartments",
        OCXO.Compartment,
        (
            _LABEL,
            _lit("compartment_purpose", OCXO.compartmentPurpose),
            _ref("face_refs", OCXO.boundedBy),
        ),
    ),
    KindMap("physical_space", "physical_spaces", OCXO.PhysicalSpace, (_LABEL,)),
    KindMap(
        "material",
        "materials",
        OCXO.Material,
        (
            _LABEL,
            _lit("grade", OCXO.grade),
            _qty("density", OCXO.density),
            _qty("yield_stress", OCXO.yieldStress),
            _qty("ultimate_stress", OCXO.ultimateStress),
            _qty("youngs_modulus", OCXO.youngsModulus),
            _qty("poisson_ratio", OCXO.poissonRatio),
        ),
        class_field="material_type",
        classes={"steel": OCXO.Steel, "aluminium": OCXO.Aluminium},
    ),
    KindMap(
        "section",
        "sections",
        OCXO.CrossSection,
        (
            _LABEL,
            _qty("height", OCXO.sectionHeight),
            _qty("width", OCXO.sectionWidth),
            _qty("thickness", OCXO.wallThickness),
            _qty("web_thickness", OCXO.webThickness),
            _qty("flange_thickness", OCXO.flangeThickness),
            _qty("flange_width", OCXO.flangeWidth),
            _qty("diameter", OCXO.diameter),
            _qty("overshoot", OCXO.overshoot),
            _qty("leg_length", OCXO.legLength),
            _qty("leg_thickness", OCXO.legThickness),
        ),
        class_field="section_type",
        classes={name: OCXO[name] for name in SECTION_TYPES},
    ),
    KindMap(
        "ref_plane",
        "ref_planes",
        OCXO.RefPlane,
        (_LABEL, _qty("location", OCXO.referenceLocation)),
    ),
)

# Terms the engine writes outside the table.
EXTRA_TERMS: frozenset[URIRef] = frozenset(
    {
        OCXO.Vessel,
        OCXO.partOfModel,
        OCXO.hasPart,
        OCXO.functionTypeInherited,
        OCXO.axis,
        OCXO.WaterTight,
        OCXO.GasTight,
        OCXO.NonTight,
        OCXO.Undefined,
    }
)


def all_terms() -> frozenset[URIRef]:
    """Every ocxo term the engineering graph can contain."""
    terms: set[URIRef] = set(EXTRA_TERMS)
    for km in MAPPING:
        terms.add(km.cls)
        terms.update(km.classes.values())
        terms.update(fm.prop for fm in km.fields)
    return frozenset(t for t in terms if str(t).startswith(str(OCXO)))
```

- [ ] **Step 5: Implement `src/ocx_rdf/engine.py`**

```python
"""Walk the mapping table over an IrVessel and write the engineering graph."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ocx_integrity.quantize import Quantizer
from ocx_model_core.model.ir import IrVessel, ParentKind, Quantity
from rdflib import RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import XSD

from ocx_rdf.concepts import function_concept, known_function_concepts, tightness_concept
from ocx_rdf.iris import IriPolicy
from ocx_rdf.mapping import MAPPING, FieldMap, V
from ocx_rdf.namespaces import OCXO

_NOT_DECIMAL = frozenset({"NaN", "Infinity", "-Infinity"})
_AXES = (("X", "x_ref_plane_ids"), ("Y", "y_ref_plane_ids"), ("Z", "z_ref_plane_ids"))


def _get(obj: Any, path: str) -> Any:
    for name in path.split("."):
        obj = getattr(obj, name, None)
        if obj is None:
            return None
    return obj


class _Engine:
    def __init__(self, vessel: IrVessel, policy: IriPolicy, warn: Callable[[str], None]) -> None:
        self.vessel = vessel
        self.policy = policy
        self._warn = warn
        self._current = f"vessel {vessel.id}"
        self._quant = Quantizer(vessel.unit_registry, self.warn)
        self._by_id: dict[str, URIRef] = {}
        self._by_guid: dict[str, URIRef] = {}
        for km in MAPPING:
            for obj in getattr(vessel, km.collection).values():
                iri = policy.for_obj(obj)
                self._by_id.setdefault(obj.id, iri)
                guid = getattr(obj, "guidref", None)
                if guid:
                    self._by_guid.setdefault(guid, iri)

    def warn(self, message: str) -> None:
        self._warn(f"{message} on {self._current}")

    def run(self, graph: Graph) -> None:
        model = self.policy.model
        graph.add((model, RDF.type, OCXO.Vessel))
        if self.vessel.name:
            graph.add((model, RDFS.label, Literal(self.vessel.name)))
        for km in MAPPING:
            for obj in getattr(self.vessel, km.collection).values():
                self._current = f"{km.kind} {obj.id}"
                subject = self.policy.for_obj(obj)
                graph.add((subject, RDF.type, km.class_for(obj)))
                graph.add((subject, OCXO.partOfModel, model))
                parent = getattr(obj, "parent_ref", None)
                if parent is not None and parent.kind == ParentKind.VESSEL:
                    graph.add((model, OCXO.hasPart, subject))
                for fm in km.fields:
                    for value in self._objects(obj, fm):
                        graph.add((subject, fm.prop, value))
                if getattr(obj, "function_type", None) and getattr(
                    obj, "function_type_inherited", False
                ):
                    graph.add((subject, OCXO.functionTypeInherited, Literal(True)))
        self._ref_plane_axes(graph)

    def _objects(self, obj: Any, fm: FieldMap) -> Iterator[URIRef | Literal]:
        value = _get(obj, fm.field)
        if value is None or value == "" or value == []:
            return
        if fm.kind is V.LITERAL:
            yield Literal(value)
        elif fm.kind is V.QUANTITY:
            literal = self._quantity(value)
            if literal is not None:
                yield literal
        elif fm.kind is V.CONCEPT:
            concept = self._concept(fm.scheme, value)
            if concept is not None:
                yield concept
        else:
            for item in value if isinstance(value, list) else [value]:
                if fm.ref_types is not None and getattr(item, "ref_type", None) not in fm.ref_types:
                    continue
                target = self._resolve(item)
                if target is not None:
                    yield target

    def _quantity(self, value: Quantity) -> Literal | None:
        text = self._quant.quantity(value)  # warns and returns a dict on an unknown unit
        if not isinstance(text, str):
            return None
        if text in _NOT_DECIMAL:
            self.warn(f"non-finite value {text}")
            return None
        return Literal(text, datatype=XSD.decimal, normalize=False)

    def _concept(self, scheme: str | None, value: str) -> URIRef | None:
        if scheme == "tightness":
            concept = tightness_concept(value)
            if concept is None:
                self.warn(f"unknown tightness {value!r}")
            return concept
        concept = function_concept(value)
        if concept not in known_function_concepts():
            self.warn(f"function type {value!r} is not in the ocxf vocabulary")
        return concept

    def _resolve(self, item: Any) -> URIRef | None:
        if isinstance(item, str):
            local, guid = item, None
        else:
            local, guid = item.local_ref, item.guidref
        target = self._by_id.get(local) if local else None
        if target is None and guid:
            target = self._by_guid.get(guid)
        if target is None:
            self.warn(f"unresolved reference {guid or local!r}")
        return target

    def _ref_plane_axes(self, graph: Graph) -> None:
        for system in self.vessel.coordinate_systems.values():
            for axis, attr in _AXES:
                for plane_id in getattr(system, attr):
                    plane = self.vessel.ref_planes.get(plane_id)
                    if plane is not None:
                        graph.add((self.policy.for_obj(plane), OCXO.axis, Literal(axis)))


def build_engineering_graph(
    graph: Graph, vessel: IrVessel, policy: IriPolicy, warn: Callable[[str], None]
) -> None:
    """Write the engineering triples for ``vessel`` into ``graph``."""
    _Engine(vessel, policy, warn).run(graph)
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_mapping.py`
Expected: 10 passed

If `test_unknown_unit_warns_and_writes_no_triple` reports a different message, read `Quantizer.quantity` in `packages/ocx-integrity/src/ocx_integrity/quantize.py`: it calls `warn(f"unknown unit {q.unit!r}")`, and `_Engine.warn` appends ` on plate PL1`.

- [ ] **Step 7: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/mapping.py packages/ocx-rdf/src/ocx_rdf/engine.py tests/rdf_fixtures.py tests/test_rdf_mapping.py
git commit -m "feat(rdf): table-driven engineering graph from the IR"
```

---

### Task 5: Integrity graph (part states and revision)

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/integrity.py`
- Test: `tests/test_rdf_integrity.py`

- [ ] **Step 1: Write the failing tests**

```python
"""Part-state nodes and the revision node built from an integrity manifest."""

from __future__ import annotations

import copy

import pytest
from ocx_integrity import DuplicatePartIdError, build_manifest
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.integrity import add_integrity, check_manifest, model_part_ids
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import MODEL, PLATE_UUID, make_rdf_vessel


def _graph():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    policy = IriPolicy(vessel.id)
    revision = policy.revision(manifest.root, "00" * 32)
    graph = Graph()
    add_integrity(graph, policy, manifest, revision)
    return graph, manifest, revision


def test_one_state_per_manifest_part():
    graph, manifest, _ = _graph()
    states = set(graph.subjects(RDF.type, OCXI.PartState))
    expected = {
        URIRef(f"https://w3id.org/ocx/state/sha256/{entry.part_hash}")
        for entry in manifest.parts.values()
    }
    assert manifest.part_count == 6
    assert states == expected


def test_plate_state_carries_the_manifest_hashes():
    graph, manifest, revision = _graph()
    entry = manifest.parts[PLATE_UUID.upper()]
    state = URIRef(f"https://w3id.org/ocx/state/sha256/{entry.part_hash}")
    plate = URIRef(f"urn:uuid:{PLATE_UUID}")
    assert (state, OCXI.stateOf, plate) in graph
    assert (state, PROV.specializationOf, plate) in graph
    assert (state, OCXI.inRevision, revision) in graph
    assert (state, OCXI.partHash, Literal(entry.part_hash)) in graph
    assert (state, OCXI.kind, Literal("plate")) in graph
    assert (state, OCXI.idSource, Literal("guid")) in graph
    for aspect, digest in entry.aspects.items():
        assert (state, OCXI[f"{aspect}Hash"], Literal(digest)) in graph
    assert "scantlings" in entry.aspects


def test_vessel_state_points_at_the_model():
    graph, manifest, _ = _graph()
    entry = manifest.parts["vessel:V1"]
    state = URIRef(f"https://w3id.org/ocx/state/sha256/{entry.part_hash}")
    assert (state, OCXI.stateOf, URIRef(MODEL)) in graph


def test_revision_node():
    graph, manifest, revision = _graph()
    assert (revision, RDF.type, OCXI.Revision) in graph
    assert (revision, OCXI.revisionOf, URIRef(MODEL)) in graph
    assert (revision, OCXI.merkleRoot, Literal(manifest.root)) in graph
    assert (revision, OCXI.profile, Literal("ocx-hash/1")) in graph
    assert (revision, OCXI.partCount, Literal(6)) in graph


def test_model_part_ids_match_the_manifest():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    ids = model_part_ids(vessel)
    assert ids == set(manifest.parts)
    check_manifest(ids, manifest)  # does not raise


def test_mismatch_lists_missing_and_extra_ids():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    extra = copy.copy(vessel.plates["PL1"])
    extra.id, extra.guidref = "PL2", None
    vessel.plates["PL2"] = extra
    del vessel.seams["SE1"]
    with pytest.raises(ManifestMismatchError) as info:
        check_manifest(model_part_ids(vessel), manifest)
    assert info.value.missing == ["SE1"]
    assert info.value.extra == ["PL2"]


def test_duplicate_part_ids_are_rejected():
    vessel = make_rdf_vessel()
    twin = copy.copy(vessel.plates["PL1"])
    twin.id = "PL2"  # same GUID as PL1
    vessel.plates["PL2"] = twin
    with pytest.raises(DuplicatePartIdError):
        model_part_ids(vessel)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_integrity.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_rdf.integrity'`

- [ ] **Step 3: Implement `src/ocx_rdf/integrity.py`**

```python
"""Integrity graph: one PartState per manifest part, plus the revision node."""

from __future__ import annotations

from ocx_integrity import DuplicatePartIdError, Manifest
from ocx_integrity.manifest import ordered_ids
from ocx_integrity.profile import KINDS
from ocx_integrity.records.common import part_id, vessel_part_id
from ocx_model_core.model.ir import IrVessel
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV

from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI


def model_part_ids(vessel: IrVessel) -> set[str]:
    """Integrity part IDs of the model; raises ``DuplicatePartIdError`` on a reused ID."""
    seen = {vessel_part_id(vessel)}
    duplicates: set[str] = set()
    for kind in KINDS:
        if kind == "vessel":
            continue
        for obj in getattr(vessel, f"{kind}s").values():
            pid, _ = part_id(obj)
            (duplicates if pid in seen else seen).add(pid)
    if duplicates:
        raise DuplicatePartIdError(ordered_ids(duplicates))
    return seen


def check_manifest(part_ids: set[str], manifest: Manifest) -> None:
    """Raise ``ManifestMismatchError`` unless the model and manifest have the same parts."""
    in_manifest = set(manifest.parts)
    if part_ids != in_manifest:
        raise ManifestMismatchError(
            missing=ordered_ids(in_manifest - part_ids), extra=ordered_ids(part_ids - in_manifest)
        )


def add_integrity(graph: Graph, policy: IriPolicy, manifest: Manifest, revision: URIRef) -> None:
    """Write the revision node and one state node per manifest part."""
    graph.add((revision, RDF.type, OCXI.Revision))
    graph.add((revision, OCXI.revisionOf, policy.model))
    graph.add((revision, OCXI.merkleRoot, Literal(manifest.root)))
    graph.add((revision, OCXI.profile, Literal(manifest.profile)))
    graph.add((revision, OCXI.partCount, Literal(manifest.part_count)))
    for pid in manifest.ordered_ids():
        entry = manifest.parts[pid]
        state = policy.state(entry.part_hash)
        part = policy.part(pid, entry.id_source)
        graph.add((state, RDF.type, OCXI.PartState))
        graph.add((state, OCXI.stateOf, part))
        graph.add((state, PROV.specializationOf, part))
        graph.add((state, OCXI.inRevision, revision))
        graph.add((state, OCXI.partHash, Literal(entry.part_hash)))
        graph.add((state, OCXI.kind, Literal(entry.kind)))
        graph.add((state, OCXI.idSource, Literal(entry.id_source)))
        for aspect, digest in entry.aspects.items():
            graph.add((state, OCXI[f"{aspect}Hash"], Literal(digest)))
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_integrity.py`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/integrity.py tests/test_rdf_integrity.py
git commit -m "feat(rdf): part-state nodes and revision from the integrity manifest"
```

---

### Task 6: Meta graph, `convert_vessel` and the writer

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/meta.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/convert.py`
- Create: `packages/ocx-rdf/src/ocx_rdf/writer.py`
- Modify: `packages/ocx-rdf/src/ocx_rdf/__init__.py`
- Test: `tests/test_rdf_convert.py`

- [ ] **Step 1: Write the failing tests**

```python
"""convert_vessel orchestration, the meta graph and the TriG / N-Quads writer."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from ocx_integrity import build_manifest
from ocx_rdf import convert_vessel, format_for, write_dataset
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.namespaces import OCXI, OCXO
from rdflib import RDF, BNode, Dataset, Literal, URIRef
from rdflib.namespace import PROV, XSD

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import MODEL, make_rdf_vessel

SOURCE = {"file": "m.3docx", "sha256": "ab" * 32, "schema_version": "3.1.0"}
NOW = datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC)


def _graphs(result):
    rev = result.revision
    ds = result.dataset
    return (
        ds.graph(URIRef(f"{rev}/eng")),
        ds.graph(URIRef(f"{rev}/integrity")),
        ds.graph(URIRef(f"{rev}/meta")),
    )


def test_without_manifest_there_is_no_integrity_graph():
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    eng, integrity, meta = _graphs(result)
    assert result.revision == URIRef(f"{MODEL}/rev/file-" + "ab" * 32)
    assert len(eng) > 0
    assert len(integrity) == 0
    activity = URIRef(f"{result.revision}/conversion")
    assert (activity, OCXI.verification, Literal("none")) in meta
    assert set(meta.objects(activity, PROV.generated)) == {eng.identifier}


def test_with_verified_manifest():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    result = convert_vessel(vessel, source=SOURCE, manifest=manifest, verified=True, now=NOW)
    eng, integrity, meta = _graphs(result)
    assert result.revision == URIRef(f"{MODEL}/rev/{manifest.root}")
    assert len(set(integrity.subjects(RDF.type, OCXI.PartState))) == 6
    activity = URIRef(f"{result.revision}/conversion")
    source = URIRef(f"{result.revision}/source")
    assert (activity, RDF.type, PROV.Activity) in meta
    assert (activity, PROV.used, source) in meta
    assert set(meta.objects(activity, PROV.generated)) == {eng.identifier, integrity.identifier}
    assert (activity, OCXI.verification, Literal("key")) in meta
    assert (activity, OCXO.mapperVersion, Literal("0.1.0")) in meta
    assert (activity, OCXO.ontologyVersion, Literal("0.1.0")) in meta
    ended = Literal("2026-11-28T12:00:00Z", datatype=XSD.dateTime)
    assert (activity, PROV.endedAtTime, ended) in meta
    assert (source, OCXO.fileName, Literal("m.3docx")) in meta
    assert (source, OCXO.fileSha256, Literal("ab" * 32)) in meta
    assert (source, OCXO.schemaVersion, Literal("3.1.0")) in meta


def test_unverified_manifest_is_marked_and_source_drift_warns():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY, source={**SOURCE, "sha256": "cd" * 32})
    result = convert_vessel(vessel, source=SOURCE, manifest=manifest, now=NOW)
    _, _, meta = _graphs(result)
    activity = URIRef(f"{result.revision}/conversion")
    assert (activity, OCXI.verification, Literal("unverified")) in meta
    drift = "source file SHA-256 differs from the manifest's; hashes were not re-verified"
    assert drift in result.warnings
    assert (activity, OCXO.warning, Literal(drift)) in meta


def test_warnings_are_sorted_unique_and_include_iri_summary():
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    assert result.warnings == sorted(set(result.warnings))
    assert any("have no GUID" in w for w in result.warnings)
    assert any("not valid UUIDs" in w for w in result.warnings)


def test_manifest_mismatch_raises():
    manifest = build_manifest(make_rdf_vessel(), KEY)
    vessel = make_rdf_vessel()
    del vessel.seams["SE1"]
    vessel.panels["P1"].seam_ids.clear()
    vessel.panels["P1"].limited_by.clear()
    with pytest.raises(ManifestMismatchError):
        convert_vessel(vessel, source=SOURCE, manifest=manifest, now=NOW)


def test_dataset_has_no_blank_nodes():
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True, now=NOW
    )
    quads = result.dataset.quads((None, None, None, None))
    assert not any(isinstance(term, BNode) for quad in quads for term in quad[:3])


def test_format_for():
    assert format_for("out.trig") == "trig"
    assert format_for("out.nq") == "nquads"
    assert format_for("out.txt") == "trig"
    assert format_for("out.trig", "nquads") == "nquads"
    with pytest.raises(ValueError, match="expected 'trig' or 'nquads'"):
        format_for("out.trig", "xml")


@pytest.mark.parametrize("fmt, name", [("trig", "out.trig"), ("nquads", "out.nq")])
def test_write_dataset_round_trips(tmp_path, fmt, name):
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True, now=NOW
    )
    path = tmp_path / name
    write_dataset(result.dataset, path, fmt)
    loaded = Dataset()
    loaded.parse(data=path.read_text(encoding="utf-8"), format=fmt)
    for original in _graphs(result):
        assert len(loaded.graph(original.identifier)) == len(original)
    assert not (tmp_path / (name + ".tmp")).exists()


def test_write_dataset_leaves_no_partial_file(tmp_path):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    target = tmp_path / "missing" / "out.trig"
    with pytest.raises(OSError):
        write_dataset(result.dataset, target, "trig")
    assert not target.exists()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_convert.py`
Expected: FAIL with `ImportError: cannot import name 'convert_vessel' from 'ocx_rdf'`

- [ ] **Step 3: Implement `src/ocx_rdf/meta.py`**

```python
"""Meta graph: a PROV activity describing one conversion."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV, XSD

import ocx_rdf
from ocx_rdf.namespaces import OCXI, OCXO, ONTOLOGY_VERSION


def add_meta(
    graph: Graph,
    revision: URIRef,
    *,
    source: Mapping[str, Any],
    generated: Iterable[URIRef],
    verification: str,
    warnings: Iterable[str],
    now: datetime | None = None,
) -> None:
    """Describe the conversion. ``verification`` is "key", "unverified" or "none"."""
    activity = URIRef(f"{revision}/conversion")
    entity = URIRef(f"{revision}/source")
    ended = (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
    graph.add((activity, RDF.type, PROV.Activity))
    graph.add((activity, PROV.used, entity))
    for graph_iri in generated:
        graph.add((activity, PROV.generated, graph_iri))
    graph.add((activity, PROV.endedAtTime, Literal(ended, datatype=XSD.dateTime)))
    graph.add((activity, OCXO.mapperVersion, Literal(ocx_rdf.__version__)))
    graph.add((activity, OCXO.ontologyVersion, Literal(ONTOLOGY_VERSION)))
    graph.add((activity, OCXI.verification, Literal(verification)))
    for warning in warnings:
        graph.add((activity, OCXO.warning, Literal(warning)))
    graph.add((entity, RDF.type, PROV.Entity))
    graph.add((entity, OCXO.fileName, Literal(source["file"])))
    graph.add((entity, OCXO.fileSha256, Literal(source["sha256"])))
    graph.add((entity, OCXO.schemaVersion, Literal(source["schema_version"])))
```

- [ ] **Step 4: Implement `src/ocx_rdf/convert.py`**

```python
"""convert_vessel: IrVessel (+ optional manifest) → RDF dataset with named graphs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ocx_integrity import Manifest
from ocx_model_core.model.ir import IrVessel
from rdflib import Dataset, URIRef
from rdflib.namespace import PROV, SKOS

from ocx_rdf.engine import build_engineering_graph
from ocx_rdf.integrity import add_integrity, check_manifest, model_part_ids
from ocx_rdf.iris import IriPolicy
from ocx_rdf.meta import add_meta
from ocx_rdf.namespaces import PREFIXES

_DRIFT = "source file SHA-256 differs from the manifest's; hashes were not re-verified"


@dataclass(frozen=True)
class ConversionResult:
    dataset: Dataset
    revision: URIRef
    warnings: list[str]


def convert_vessel(
    vessel: IrVessel,
    *,
    source: Mapping[str, Any],
    manifest: Manifest | None = None,
    verified: bool = False,
    now: datetime | None = None,
) -> ConversionResult:
    """Convert ``vessel`` to an RDF dataset.

    ``source`` is ``ocx_integrity.manifest.source_info(path, schema_version)``.
    ``verified`` is true only when ``manifest`` was built from the key for this
    very vessel; it is ignored when ``manifest`` is ``None``.

    Raises ``DuplicatePartIdError`` or ``ManifestMismatchError``.
    """
    warnings: list[str] = []
    part_ids = model_part_ids(vessel)
    verification = "none"
    if manifest is not None:
        check_manifest(part_ids, manifest)
        verification = "key" if verified else "unverified"
        stored = (manifest.source or {}).get("sha256")
        if not verified and stored is not None and stored != source["sha256"]:
            warnings.append(_DRIFT)

    policy = IriPolicy(vessel.id)
    revision = policy.revision(manifest.root if manifest is not None else None, source["sha256"])
    dataset = Dataset()
    for prefix, namespace in {**PREFIXES, "prov": PROV, "skos": SKOS}.items():
        dataset.bind(prefix, namespace)

    eng = dataset.graph(policy.graph(revision, "eng"))
    build_engineering_graph(eng, vessel, policy, warnings.append)
    generated = [eng.identifier]
    if manifest is not None:
        integrity = dataset.graph(policy.graph(revision, "integrity"))
        add_integrity(integrity, policy, manifest, revision)
        generated.append(integrity.identifier)

    warnings = sorted({*warnings, *policy.warnings()})
    add_meta(
        dataset.graph(policy.graph(revision, "meta")),
        revision,
        source=source,
        generated=generated,
        verification=verification,
        warnings=warnings,
        now=now,
    )
    return ConversionResult(dataset, revision, warnings)
```

- [ ] **Step 5: Implement `src/ocx_rdf/writer.py`**

```python
"""Serialize a dataset to TriG or N-Quads without leaving partial files behind."""

from __future__ import annotations

import os
from pathlib import Path

from rdflib import Dataset

FORMATS = ("trig", "nquads")
_SUFFIXES = {".trig": "trig", ".nq": "nquads"}


def format_for(path: str | Path, fmt: str | None = None) -> str:
    """Explicit ``fmt`` if given, else from the suffix, else TriG."""
    if fmt is not None:
        if fmt not in FORMATS:
            raise ValueError(f"expected 'trig' or 'nquads', got {fmt!r}")
        return fmt
    return _SUFFIXES.get(Path(path).suffix.lower(), "trig")


def write_dataset(dataset: Dataset, path: str | Path, fmt: str) -> None:
    """Write ``dataset`` to ``path``; raises ``OSError`` and removes the temp file on failure."""
    target = Path(path)
    text = dataset.serialize(format=fmt)
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(text, encoding="utf-8")
        os.replace(temp, target)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
```

- [ ] **Step 6: Replace `src/ocx_rdf/__init__.py` with the public API**

```python
"""ocx-rdf — OCX model → RDF engineering graph anchored to ocx-integrity part hashes.

Typical use::

    from ocx_integrity import build_manifest
    from ocx_integrity.manifest import source_info
    from ocx_rdf import convert_vessel, write_dataset

    source = source_info(path, vessel.schema_version)
    manifest = build_manifest(vessel, key, source=source)
    result = convert_vessel(vessel, source=source, manifest=manifest, verified=True)
    write_dataset(result.dataset, "model.trig", "trig")
"""

__version__ = "0.1.0"

from ocx_rdf.convert import ConversionResult, convert_vessel  # noqa: E402
from ocx_rdf.errors import ManifestMismatchError, RdfError  # noqa: E402
from ocx_rdf.writer import format_for, write_dataset  # noqa: E402

__all__ = [
    "ConversionResult",
    "ManifestMismatchError",
    "RdfError",
    "__version__",
    "convert_vessel",
    "format_for",
    "write_dataset",
]
```

`__version__` is assigned before the imports because `meta.py` reads `ocx_rdf.__version__`.

- [ ] **Step 7: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_convert.py`
Expected: 10 passed

- [ ] **Step 8: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf tests/test_rdf_convert.py
git commit -m "feat(rdf): convert_vessel with meta graph and TriG/N-Quads writer"
```

---

### Task 7: Ontology files `ocxo.ttl` and `ocxi.ttl`

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/ontology/ocxo.ttl`
- Create: `packages/ocx-rdf/src/ocx_rdf/ontology/ocxi.ttl`
- Test: `tests/test_rdf_ontology.py`

- [ ] **Step 1: Write the failing tests**

```python
"""The shipped ontology files parse and declare every term the mapper can write."""

from __future__ import annotations

from importlib.resources import files

import pytest
from ocx_integrity import ASPECTS, build_manifest
from ocx_rdf import convert_vessel
from ocx_rdf.mapping import all_terms
from ocx_rdf.namespaces import OCXI, OCXO, ONTOLOGY_VERSION
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import OWL

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import make_rdf_vessel

SOURCE = {"file": "m.3docx", "sha256": "ab" * 32, "schema_version": "3.1.0"}


def _load(name: str) -> Graph:
    text = (files("ocx_rdf.ontology") / name).read_text(encoding="utf-8")
    return Graph().parse(data=text, format="turtle")


@pytest.fixture(scope="module")
def ontology() -> Graph:
    return _load("ocxo.ttl") + _load("ocxi.ttl")


def _used_terms() -> set[URIRef]:
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True
    )
    terms = set(all_terms()) | {OCXI[f"{aspect}Hash"] for aspect in ASPECTS}
    for quad in result.dataset.quads((None, None, None, None)):
        for term in quad[:3]:
            if isinstance(term, URIRef) and str(term).startswith((str(OCXO), str(OCXI))):
                terms.add(term)
    return terms


def test_every_written_term_is_declared(ontology):
    undeclared = sorted(t for t in _used_terms() if (t, RDF.type, None) not in ontology)
    assert undeclared == []


def test_ontology_headers_carry_the_version(ontology):
    for iri in ("https://w3id.org/ocx/onto", "https://w3id.org/ocx/integrity"):
        subject = URIRef(iri)
        assert (subject, RDF.type, OWL.Ontology) in ontology
        assert (subject, OWL.versionInfo, Literal(ONTOLOGY_VERSION)) in ontology
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_ontology.py`
Expected: FAIL with `FileNotFoundError` for `ocxo.ttl`

- [ ] **Step 3: Create `src/ocx_rdf/ontology/ocxo.ttl`**

```turtle
@prefix ocxo: <https://w3id.org/ocx/onto#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix qudt: <http://qudt.org/schema/qudt/> .
@prefix unit: <http://qudt.org/vocab/unit/> .

<https://w3id.org/ocx/onto> a owl:Ontology ;
    rdfs:label "OCX engineering ontology" ;
    rdfs:comment "Descriptive classes and properties for OCX hull structure models. Quantities are SI decimals." ;
    owl:versionInfo "0.1.0" .

qudt:unit a owl:AnnotationProperty .

# --- classes -----------------------------------------------------------------

ocxo:StructuralConcept a owl:Class ; rdfs:label "Structural concept" .
ocxo:Vessel            a owl:Class ; rdfs:subClassOf ocxo:StructuralConcept ; rdfs:label "Vessel" .
ocxo:Panel             a owl:Class ; rdfs:subClassOf ocxo:StructuralConcept ; rdfs:label "Panel" .
ocxo:StructuralPart    a owl:Class ; rdfs:subClassOf ocxo:StructuralConcept ; rdfs:label "Structural part" .
ocxo:Plate             a owl:Class ; rdfs:subClassOf ocxo:StructuralPart ; rdfs:label "Plate" .
ocxo:Stiffener         a owl:Class ; rdfs:subClassOf ocxo:StructuralPart ; rdfs:label "Stiffener" .
ocxo:Bracket           a owl:Class ; rdfs:subClassOf ocxo:StructuralPart ; rdfs:label "Bracket" .
ocxo:Pillar            a owl:Class ; rdfs:subClassOf ocxo:StructuralPart ; rdfs:label "Pillar" .
ocxo:EdgeReinforcement a owl:Class ; rdfs:subClassOf ocxo:StructuralPart ; rdfs:label "Edge reinforcement" .
ocxo:Seam              a owl:Class ; rdfs:subClassOf ocxo:StructuralConcept ; rdfs:label "Seam" .

ocxo:Space         a owl:Class ; rdfs:label "Space" .
ocxo:Compartment   a owl:Class ; rdfs:subClassOf ocxo:Space ; rdfs:label "Compartment" .
ocxo:PhysicalSpace a owl:Class ; rdfs:subClassOf ocxo:Space ; rdfs:label "Physical space" .

ocxo:Material  a owl:Class ; rdfs:label "Material" .
ocxo:Steel     a owl:Class ; rdfs:subClassOf ocxo:Material ; rdfs:label "Steel" .
ocxo:Aluminium a owl:Class ; rdfs:subClassOf ocxo:Material ; rdfs:label "Aluminium" .

ocxo:CrossSection    a owl:Class ; rdfs:label "Cross section" .
ocxo:RectangularTube a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Rectangular tube" .
ocxo:OctagonBar      a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Octagon bar" .
ocxo:SquareBar       a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Square bar" .
ocxo:BulbFlat        a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Bulb flat" .
ocxo:FlatBar         a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Flat bar" .
ocxo:HalfRoundBar    a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Half round bar" .
ocxo:HexagonBar      a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Hexagon bar" .
ocxo:RoundBar        a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Round bar" .
ocxo:UBar            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "U bar" .
ocxo:IBar            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "I bar" .
ocxo:LBarOF          a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "L bar, overshoot flange" .
ocxo:ZBar            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Z bar" .
ocxo:LBarOW          a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "L bar, overshoot web" .
ocxo:LBar            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "L bar" .
ocxo:TBar            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "T bar" .
ocxo:Tube            a owl:Class ; rdfs:subClassOf ocxo:CrossSection ; rdfs:label "Tube" .

ocxo:RefPlane a owl:Class ; rdfs:label "Reference plane" .

ocxo:Tightness  a owl:Class ; rdfs:label "Tightness" .
ocxo:WaterTight a owl:NamedIndividual , ocxo:Tightness ; rdfs:label "WaterTight" .
ocxo:GasTight   a owl:NamedIndividual , ocxo:Tightness ; rdfs:label "GasTight" .
ocxo:NonTight   a owl:NamedIndividual , ocxo:Tightness ; rdfs:label "NonTight" .
ocxo:Undefined  a owl:NamedIndividual , ocxo:Tightness ; rdfs:label "Undefined" .

ocxo:WatertightPanel a owl:Class ;
    rdfs:subClassOf ocxo:Panel ;
    rdfs:label "Watertight panel" ;
    owl:equivalentClass [ a owl:Restriction ;
        owl:onProperty ocxo:tightness ; owl:hasValue ocxo:WaterTight ] .

# --- object properties -------------------------------------------------------

ocxo:partOfModel a owl:ObjectProperty ; rdfs:range ocxo:Vessel ;
    rdfs:label "part of model" .
ocxo:hasPart a owl:ObjectProperty ; rdfs:label "has part" .
ocxo:composedOf a owl:ObjectProperty ; rdfs:subPropertyOf ocxo:hasPart ;
    rdfs:domain ocxo:Panel ; rdfs:label "composed of" .
ocxo:stiffenedBy a owl:ObjectProperty ; rdfs:subPropertyOf ocxo:hasPart ;
    rdfs:domain ocxo:Panel ; rdfs:label "stiffened by" .
ocxo:limitedBy a owl:ObjectProperty ; rdfs:domain ocxo:Panel ; rdfs:label "limited by" ;
    rdfs:comment "Unordered. Limits given as surfaces or free curves stay in the OCX file." .
ocxo:hasMaterial a owl:ObjectProperty ; rdfs:range ocxo:Material ; rdfs:label "has material" .
ocxo:hasSection a owl:ObjectProperty ; rdfs:range ocxo:CrossSection ; rdfs:label "has section" .
ocxo:boundedBy a owl:ObjectProperty ; rdfs:domain ocxo:Compartment ; rdfs:label "bounded by" .
ocxo:functionType a owl:ObjectProperty ; rdfs:range skos:Concept ; rdfs:label "function type" ;
    rdfs:comment "Effective function type; a concept of the ocxf: scheme." .
ocxo:tightness a owl:ObjectProperty ; rdfs:range ocxo:Tightness ; rdfs:label "tightness" .

# --- datatype properties -----------------------------------------------------

ocxo:functionTypeInherited a owl:DatatypeProperty ; rdfs:range xsd:boolean ;
    rdfs:label "function type inherited" ;
    rdfs:comment "True when the function type was inherited from the parent panel." .
ocxo:compartmentPurpose a owl:DatatypeProperty ; rdfs:domain ocxo:Compartment ;
    rdfs:range xsd:string ; rdfs:label "compartment purpose" .
ocxo:grade a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:string ;
    rdfs:label "grade" .
ocxo:axis a owl:DatatypeProperty ; rdfs:domain ocxo:RefPlane ; rdfs:range xsd:string ;
    rdfs:label "axis" ; rdfs:comment "X, Y or Z: the axis the reference plane is normal to." .

ocxo:thickness a owl:DatatypeProperty ; rdfs:range xsd:decimal ; qudt:unit unit:M ;
    rdfs:label "thickness" .
ocxo:dryWeight a owl:DatatypeProperty ; rdfs:range xsd:decimal ; qudt:unit unit:KiloGM ;
    rdfs:label "dry weight" ; rdfs:comment "Exporter-declared moulded dry weight." .
ocxo:referenceLocation a owl:DatatypeProperty ; rdfs:domain ocxo:RefPlane ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "reference location" .

ocxo:density a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:decimal ;
    qudt:unit unit:KiloGM-PER-M3 ; rdfs:label "density" .
ocxo:yieldStress a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:decimal ;
    qudt:unit unit:PA ; rdfs:label "yield stress" .
ocxo:ultimateStress a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:decimal ;
    qudt:unit unit:PA ; rdfs:label "ultimate stress" .
ocxo:youngsModulus a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:decimal ;
    qudt:unit unit:PA ; rdfs:label "Young's modulus" .
ocxo:poissonRatio a owl:DatatypeProperty ; rdfs:domain ocxo:Material ; rdfs:range xsd:decimal ;
    qudt:unit unit:UNITLESS ; rdfs:label "Poisson ratio" .

ocxo:sectionHeight a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "section height" .
ocxo:sectionWidth a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "section width" .
ocxo:wallThickness a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "wall thickness" .
ocxo:webThickness a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "web thickness" .
ocxo:flangeThickness a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "flange thickness" .
ocxo:flangeWidth a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "flange width" .
ocxo:diameter a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "diameter" .
ocxo:overshoot a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "overshoot" .
ocxo:legLength a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "leg length" .
ocxo:legThickness a owl:DatatypeProperty ; rdfs:domain ocxo:CrossSection ;
    rdfs:range xsd:decimal ; qudt:unit unit:M ; rdfs:label "leg thickness" .

# --- conversion provenance (meta graph) --------------------------------------

ocxo:mapperVersion a owl:DatatypeProperty ; rdfs:range xsd:string ; rdfs:label "mapper version" .
ocxo:ontologyVersion a owl:DatatypeProperty ; rdfs:range xsd:string ;
    rdfs:label "ontology version" .
ocxo:warning a owl:DatatypeProperty ; rdfs:range xsd:string ; rdfs:label "warning" .
ocxo:fileName a owl:DatatypeProperty ; rdfs:range xsd:string ; rdfs:label "file name" .
ocxo:fileSha256 a owl:DatatypeProperty ; rdfs:range xsd:string ; rdfs:label "file SHA-256" .
ocxo:schemaVersion a owl:DatatypeProperty ; rdfs:range xsd:string ;
    rdfs:label "OCX schema version" .
```

- [ ] **Step 4: Create `src/ocx_rdf/ontology/ocxi.ttl`**

```turtle
@prefix ocxi: <https://w3id.org/ocx/integrity#> .
@prefix ocxo: <https://w3id.org/ocx/onto#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

<https://w3id.org/ocx/integrity> a owl:Ontology ;
    rdfs:label "OCX integrity terms" ;
    rdfs:comment "Anchors RDF parts to ocx-integrity (profile ocx-hash/1) part hashes and Merkle roots." ;
    owl:versionInfo "0.1.0" .

ocxi:PartState a owl:Class ; rdfs:label "Part state" ;
    rdfs:comment "One exact content of a part. Its IRI ends in the salted part hash, so it can be proven against the revision's Merkle root with a disclosure bundle." .
ocxi:Revision a owl:Class ; rdfs:label "Revision" ;
    rdfs:comment "One hashed state of a whole model, identified by its Merkle root." .

ocxi:stateOf a owl:ObjectProperty ; rdfs:subPropertyOf prov:specializationOf ;
    rdfs:domain ocxi:PartState ; rdfs:label "state of" .
ocxi:inRevision a owl:ObjectProperty ; rdfs:domain ocxi:PartState ; rdfs:range ocxi:Revision ;
    rdfs:label "in revision" .
ocxi:revisionOf a owl:ObjectProperty ; rdfs:domain ocxi:Revision ; rdfs:range ocxo:Vessel ;
    rdfs:label "revision of" .

ocxi:partHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "part hash" ; rdfs:comment "RFC 9162 Merkle tree hash over the aspect hashes, hex." .
ocxi:kind a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "part kind" .
ocxi:idSource a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "id source" ; rdfs:comment "guid, xml_id or vessel." .
ocxi:identityHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "identity aspect hash" .
ocxi:materialHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "material aspect hash" .
ocxi:scantlingsHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "scantlings aspect hash" .
ocxi:geometryHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "geometry aspect hash" .
ocxi:physicalHash a owl:DatatypeProperty ; rdfs:domain ocxi:PartState ; rdfs:range xsd:string ;
    rdfs:label "physical aspect hash" .

ocxi:merkleRoot a owl:DatatypeProperty ; rdfs:domain ocxi:Revision ; rdfs:range xsd:string ;
    rdfs:label "Merkle root" .
ocxi:profile a owl:DatatypeProperty ; rdfs:domain ocxi:Revision ; rdfs:range xsd:string ;
    rdfs:label "hash profile" .
ocxi:partCount a owl:DatatypeProperty ; rdfs:domain ocxi:Revision ; rdfs:range xsd:integer ;
    rdfs:label "part count" .
ocxi:verification a owl:DatatypeProperty ; rdfs:range xsd:string ; rdfs:label "verification" ;
    rdfs:comment "key: hashes recomputed from the model; unverified: taken from a manifest; none: no hashes." .
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_ontology.py`
Expected: 2 passed. If `test_every_written_term_is_declared` lists terms, declare each one in the matching `.ttl` file.

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/ontology/ocxo.ttl packages/ocx-rdf/src/ocx_rdf/ontology/ocxi.ttl tests/test_rdf_ontology.py
git commit -m "feat(rdf): ocxo and ocxi ontology files"
```

---

### Task 8: CLI

**Files:**
- Create: `packages/ocx-rdf/src/ocx_rdf/cli.py`
- Test: `tests/test_rdf_cli.py`

- [ ] **Step 1: Write the failing tests**

```python
"""CLI tests for `ocx-rdf` (synthetic vessel via a patched _load_vessel)."""

from __future__ import annotations

from types import SimpleNamespace

import ocx_rdf.cli as cli_mod
import pytest
from ocx_integrity import build_manifest, save_manifest
from ocx_integrity.salts import KEY_ENV
from ocx_rdf.cli import app
from rdflib import Dataset
from typer.testing import CliRunner

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import make_rdf_vessel

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, [str(a) for a in args])


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.setattr(cli_mod, "_load_vessel", lambda model: make_rdf_vessel())
    model = tmp_path / "m.3docx"
    model.write_text("<x/>", encoding="utf-8")
    key = tmp_path / "yard.key"
    key.write_text(KEY.hex() + "\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    save_manifest(build_manifest(make_rdf_vessel(), KEY), manifest)
    return SimpleNamespace(tmp=tmp_path, model=model, key=key, manifest=manifest)


def _graph_sets(path, suffix):
    ds = Dataset()
    ds.parse(data=path.read_text(encoding="utf-8"), format="trig")
    return {
        str(g.identifier): set(g) for g in ds.contexts() if str(g.identifier).endswith(suffix)
    }


def test_convert_without_hashes(env):
    out = env.tmp / "plain.trig"
    result = _invoke("convert", env.model, "-o", out)
    assert result.exit_code == 0, result.output
    assert _graph_sets(out, "/eng")
    assert not _graph_sets(out, "/integrity")


def test_key_and_manifest_paths_give_the_same_graphs(env):
    by_key, by_manifest = env.tmp / "key.trig", env.tmp / "manifest.trig"
    assert _invoke("convert", env.model, "-o", by_key, "--key", env.key).exit_code == 0
    result = _invoke("convert", env.model, "-o", by_manifest, "--manifest", env.manifest)
    assert result.exit_code == 0, result.output
    for suffix in ("/eng", "/integrity"):
        assert _graph_sets(by_key, suffix) == _graph_sets(by_manifest, suffix)
        assert _graph_sets(by_key, suffix)


def test_key_from_environment(env, monkeypatch):
    monkeypatch.setenv(KEY_ENV, KEY.hex())
    out = env.tmp / "env.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 0
    assert _graph_sets(out, "/integrity")


def test_nquads_by_suffix(env):
    out = env.tmp / "out.nq"
    assert _invoke("convert", env.model, "-o", out).exit_code == 0
    ds = Dataset()
    ds.parse(data=out.read_text(encoding="utf-8"), format="nquads")
    assert any(True for _ in ds.quads((None, None, None, None)))


def test_manifest_mismatch_exits_1_and_writes_nothing(env, monkeypatch):
    def edited(model):
        vessel = make_rdf_vessel()
        del vessel.seams["SE1"]
        vessel.panels["P1"].seam_ids.clear()
        vessel.panels["P1"].limited_by.clear()
        return vessel

    monkeypatch.setattr(cli_mod, "_load_vessel", edited)
    out = env.tmp / "out.trig"
    assert _invoke("convert", env.model, "-o", out, "--manifest", env.manifest).exit_code == 1
    assert not out.exists()


def test_cannot_run_exits_2(env, monkeypatch):
    out = env.tmp / "out.trig"
    both = _invoke("convert", env.model, "-o", out, "--key", env.key, "--manifest", env.manifest)
    assert both.exit_code == 2
    bad_key = env.tmp / "bad.key"
    bad_key.write_text("abcd\n", encoding="utf-8")
    assert _invoke("convert", env.model, "-o", out, "--key", bad_key).exit_code == 2
    bad_manifest = env.tmp / "bad.json"
    bad_manifest.write_text("{}", encoding="utf-8")
    assert _invoke("convert", env.model, "-o", out, "--manifest", bad_manifest).exit_code == 2
    assert _invoke("convert", env.model, "-o", out, "--format", "xml").exit_code == 2

    def broken(model):
        raise ValueError("not an OCX file")

    monkeypatch.setattr(cli_mod, "_load_vessel", broken)
    assert _invoke("convert", env.model, "-o", out).exit_code == 2
    assert not out.exists()


def test_cannot_write_exits_3(env):
    out = env.tmp / "missing" / "out.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 3


def test_ontology_command_writes_the_three_files(tmp_path):
    target = tmp_path / "onto"
    result = _invoke("ontology", "-o", target)
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in target.iterdir()) == ["ocxf.ttl", "ocxi.ttl", "ocxo.ttl"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/test_rdf_cli.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'ocx_rdf.cli'`

- [ ] **Step 3: Implement `src/ocx_rdf/cli.py`**

```python
"""ocx-rdf — convert OCX models to an RDF engineering graph anchored to integrity hashes."""

from __future__ import annotations

import os
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

import typer
from loguru import logger
from ocx_integrity import IntegrityError, Manifest, build_manifest, load_key, load_manifest
from ocx_integrity.manifest import source_info
from ocx_integrity.salts import KEY_ENV

from ocx_rdf.convert import convert_vessel
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.writer import format_for, write_dataset

app = typer.Typer(add_completion=False, help=__doc__)

ONTOLOGY_FILES = ("ocxo.ttl", "ocxf.ttl", "ocxi.ttl")


def configure_logging(level: str = "INFO") -> None:
    logger.remove()
    logger.add(sys.stderr, level=level)


def _load_vessel(model: Path):
    """Parse the model and build the IR (raises on failure)."""
    from ocx_model_core.builders.factory import get_builder
    from ocx_model_core.parsers.parser import OcxParser

    root = OcxParser().parse(str(model))
    return get_builder(root.schema_version).build(root)


def _fail(code: int, message: str, *args: Any) -> typer.Exit:
    logger.error(message, *args)
    return typer.Exit(code=code)


@app.command()
def convert(
    model: Path = typer.Argument(
        ..., exists=True, dir_okay=False, readable=True, help="Path to the .3docx model."
    ),
    output: Path = typer.Option(
        ..., "--output", "-o", dir_okay=False, help="Output file (.trig or .nq)."
    ),
    manifest_file: Path | None = typer.Option(
        None, "--manifest", "-m", dir_okay=False, help="Integrity manifest.json (no key needed)."
    ),
    key: Path | None = typer.Option(
        None,
        "--key",
        "-k",
        dir_okay=False,
        help=f"Hex key file (default: ${KEY_ENV}); hashes are recomputed from the model.",
    ),
    fmt: str | None = typer.Option(
        None, "--format", "-f", help="trig or nquads (default: from the output suffix)."
    ),
) -> None:
    """Convert MODEL to RDF. Exit 1 if MODEL does not match the manifest."""
    if manifest_file is not None and key is not None:
        raise _fail(2, "Give either --manifest or --key, not both")
    try:
        out_format = format_for(output, fmt)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--format") from exc

    manifest: Manifest | None = None
    verified = False
    if manifest_file is not None:
        try:
            manifest = load_manifest(manifest_file)
        except (OSError, IntegrityError) as exc:
            raise _fail(2, "Cannot load {}: {}", manifest_file, exc) from exc

    try:
        vessel = _load_vessel(model)
    except Exception as exc:  # noqa: BLE001 — any parse/build failure is exit 2
        raise _fail(2, "Cannot parse/build {}: {}", model, exc) from exc
    source = source_info(model, vessel.schema_version)

    if manifest is None and (key is not None or os.environ.get(KEY_ENV)):
        try:
            manifest = build_manifest(vessel, load_key(key), source=source)
        except IntegrityError as exc:
            raise _fail(2, "Cannot hash {}: {}", model, exc) from exc
        verified = True

    try:
        result = convert_vessel(vessel, source=source, manifest=manifest, verified=verified)
    except ManifestMismatchError as exc:
        raise _fail(1, "{}", exc) from exc
    except IntegrityError as exc:
        raise _fail(2, "Cannot convert {}: {}", model, exc) from exc

    for warning in result.warnings:
        logger.warning(warning)
    try:
        write_dataset(result.dataset, output, out_format)
    except OSError as exc:
        raise _fail(3, "Cannot write {}: {}", output, exc) from exc
    triples = sum(len(graph) for graph in result.dataset.contexts())
    typer.echo(
        f"RDF written to {output}: revision {result.revision}, "
        f"{triples} triples, {len(result.warnings)} warnings"
    )


@app.command()
def ontology(
    output: Path = typer.Option(
        ..., "--output", "-o", file_okay=False, help="Directory to write the Turtle files to."
    ),
) -> None:
    """Write the ocxo, ocxf and ocxi ontology files."""
    try:
        output.mkdir(parents=True, exist_ok=True)
        for name in ONTOLOGY_FILES:
            text = (files("ocx_rdf.ontology") / name).read_text(encoding="utf-8")
            (output / name).write_text(text, encoding="utf-8")
    except OSError as exc:
        raise _fail(3, "Cannot write to {}: {}", output, exc) from exc
    typer.echo(f"Ontology written to {output}: {', '.join(ONTOLOGY_FILES)}")


def entrypoint() -> None:
    configure_logging()
    app()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_rdf_cli.py`
Expected: 8 passed

- [ ] **Step 5: Verify the installed script**

Run: `uv run ocx-rdf --help`
Expected: usage text listing the `convert` and `ontology` commands.

- [ ] **Step 6: Commit**

```bash
git add packages/ocx-rdf/src/ocx_rdf/cli.py tests/test_rdf_cli.py
git commit -m "feat(rdf): ocx-rdf convert and ontology commands"
```

---

### Task 9: Real-model test

**Files:**
- Test: `tests/test_rdf_model.py`

The models are tracked fixtures in `tests/data/integrity/` (also used by `tests/test_integrity_model.py`).

- [ ] **Step 1: Write the test**

```python
"""ocx-rdf on real TR02 models: parse → build → convert → TriG round trip."""

from __future__ import annotations

from pathlib import Path

import pytest
from ocx_integrity import build_manifest
from ocx_integrity.manifest import source_info
from ocx_rdf import convert_vessel, write_dataset
from ocx_rdf.mapping import MAPPING
from ocx_rdf.namespaces import OCXI, OCXO
from rdflib import RDF, BNode, Dataset, URIRef

from tests.conftest import _build_session
from tests.integrity_fixtures import KEY

MODELS = Path(__file__).resolve().parent / "data" / "integrity"


@pytest.mark.parametrize("name", ["TR02_TC01_ai3dx.3docx", "TR02_TC04_ai3dx.3docx"])
def test_real_model_round_trips(tmp_path, name):
    path = MODELS / name
    _, vessel = _build_session(str(path))
    source = source_info(path, vessel.schema_version)
    manifest = build_manifest(vessel, KEY, source=source)
    result = convert_vessel(vessel, source=source, manifest=manifest, verified=True)

    out = tmp_path / "model.trig"
    write_dataset(result.dataset, out, "trig")
    loaded = Dataset()
    loaded.parse(data=out.read_text(encoding="utf-8"), format="trig")

    eng = loaded.graph(URIRef(f"{result.revision}/eng"))
    integrity = loaded.graph(URIRef(f"{result.revision}/integrity"))
    model = next(eng.subjects(RDF.type, OCXO.Vessel))
    mapped = sum(1 for km in MAPPING for _ in iter_objects(vessel, km))
    assert len(set(eng.subjects(OCXO.partOfModel, model))) == mapped
    assert len(set(eng.subjects(RDF.type, OCXO.Panel))) == len(vessel.panels)
    assert len(set(eng.subjects(RDF.type, OCXO.Plate))) == len(vessel.plates)
    assert len(set(integrity.subjects(RDF.type, OCXI.PartState))) == manifest.part_count
    quads = loaded.quads((None, None, None, None))
    assert not any(isinstance(term, BNode) for quad in quads for term in quad[:3])
```

- [ ] **Step 2: Run the test**

Run: `uv run pytest tests/test_rdf_model.py`
Expected: 2 passed.

If the `partOfModel` count is lower than `mapped`, two IR objects produced the same IRI (for example a GUID shared between a part and a catalogue entry). Print the colliding IRIs, then report the finding instead of weakening the assertion.

- [ ] **Step 3: Inspect the warnings on the real models**

Run:

```powershell
uv run ocx-rdf convert tests\data\integrity\TR02_TC04_ai3dx.3docx -o $env:TEMP\tc04.trig
```

Expected: exit 0. Read the logged warnings. `unresolved reference` warnings for `GridRef` limits or compartment faces mean those references point at objects the table does not map (surfaces); record what you see in the commit message. Do not silence them.

Then remove the temp file: `Remove-Item $env:TEMP\tc04.trig`

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest`
Expected: all tests pass, including the pre-existing ones.

- [ ] **Step 5: Commit**

```bash
git add tests/test_rdf_model.py
git commit -m "test(rdf): real-model conversion round trip"
```

---

### Task 10: Documentation

**Files:**
- Modify: `packages/ocx-rdf/README.md`
- Modify: `.github/copilot-instructions.md`

- [ ] **Step 1: Replace `packages/ocx-rdf/README.md`**

````markdown
# ocx-rdf

Converts an OCX model to an RDF **engineering graph** and anchors every part
to its [`ocx-integrity`](../ocx-integrity) part hash.

```
ocx-rdf convert model.3docx -o model.trig [--manifest FILE | --key FILE] [--format trig|nquads]
ocx-rdf ontology -o DIR
```

Exit codes: `0` ok · `1` model does not match the manifest · `2` cannot run ·
`3` cannot write.

## What is written

Three named graphs per revision:

| Graph | Content |
|---|---|
| `{revision}/eng` | Parts, topology, SI quantities, function and tightness concepts |
| `{revision}/integrity` | One `ocxi:PartState` per manifest part, and the `ocxi:Revision` with the Merkle root |
| `{revision}/meta` | PROV activity: source file, versions, verification mode, warnings |

## Identity

| Thing | IRI |
|---|---|
| Model | `https://w3id.org/ocx/model/{vessel id}` |
| Part with GUID | `urn:uuid:{guid}` |
| Part without GUID | `{model}/id/{xml id}` |
| Part state | `https://w3id.org/ocx/state/sha256/{part_hash}` |
| Revision | `{model}/rev/{merkle root}`, or `{model}/rev/file-{file sha256}` without hashes |

Part IRIs use the same GUID-else-XML-id rule as the integrity manifest, so a
part's IRI and its manifest key always agree. Facts hang on the stable part
IRI inside a per-revision graph. A **part state** identifies one exact
content of a part; cite it from findings and approvals, and prove it against
the root with `ocx-integrity prove` / `check`.

## Where the hashes come from

- `--key FILE` (or `$OCX_INTEGRITY_KEY`): hashes are recomputed from the
  model. `ocxi:verification "key"`.
- `--manifest FILE`: hashes are taken from the manifest; no key needed. The
  model's part IDs must equal the manifest's. `ocxi:verification "unverified"`.
- Neither: no integrity graph. `ocxi:verification "none"`.

## Quantities

SI values are `xsd:decimal` at the `ocx-hash/1` precision, produced by the
same quantizer as the hashed canonical records. A literal in the graph equals
the value in a disclosure bundle digit for digit.

## Relation to the Semantic Bridge proposal

This package implements the engineering layer of
`docs/OCX Semantic Bridge Ontology, Mapping, Reference Implementation and Plan.md`,
with these deviations: a table-driven mapper over the IR instead of RML over
XPath; `xsd:decimal` instead of `xsd:double`; part-state nodes and
Merkle-root revisions; all schema versions the builders support. The mirror
layer, derived quantities, SHACL QA and the conformance suite are not
implemented. For a changed-part list between revisions use
`ocx-integrity diff`.

## Known limitations

- The model IRI is built from the vessel XML `id`; the IR carries no vessel GUID.
- `ocxo:limitedBy` is unordered, and limits given as surfaces or free curves are not mapped.
- Geometry is not mapped; it stays in the OCX file.
- Compartment boundaries are not mapped: the IR's face references identify the
  face itself, not a bounding panel.
- Materials, sections, reference planes and physical spaces have no part state.

## Regenerating the function vocabulary

```
uv run python -m ocx_rdf.ontology.generate_ocxf
```
````

- [ ] **Step 2: Update `.github/copilot-instructions.md`**

Make these four edits.

(a) In the first paragraph of *Project layout*, replace

```
geometry lazily when installed), and `ocx-integrity` → `ocx-model-core`.
```

with

```
geometry lazily when installed), `ocx-integrity` → `ocx-model-core`, and
`ocx-rdf` → `ocx-integrity` → `ocx-model-core`.
```

(b) In the layout tree, insert this block directly before the line `│   └── ocx-model-validator/    ← reports, CLI`:

```
│   ├── ocx-rdf/                ← IR → RDF engineering graph anchored to integrity hashes
│   │   └── src/ocx_rdf/
│   │       ├── iris.py          ← IriPolicy: part IRIs from the integrity part_id
│   │       ├── mapping.py       ← declarative MAPPING table (data only)
│   │       ├── engine.py        ← walks MAPPING → {rev}/eng graph
│   │       ├── integrity.py     ← PartState nodes + Revision → {rev}/integrity graph
│   │       ├── meta.py / convert.py / writer.py ← PROV meta, orchestration, TriG/N-Quads
│   │       ├── ontology/        ← ocxo.ttl, ocxf.ttl (generated), ocxi.ttl
│   │       └── cli.py           ← ocx-rdf entrypoint
```

(c) In the *Import rule* paragraph, after the sentence ending `imports geometry).`, add:

```
RDF mapping/ontology code lives under `ocx_rdf.*` (integrity + core only —
never imports geometry); new mapped fields go in the `MAPPING` table, not in
engine code.
```

(d) In the *CLI* code block, after the `ocx-integrity diff …` line, add:

```bash

# RDF engineering graph (exit 0 ok / 1 model does not match manifest / 2 cannot run / 3 cannot write)
ocx-rdf convert model.3docx -o model.trig [--manifest manifest.json | --key yard.key] [--format trig|nquads]
ocx-rdf ontology -o DIR
```

- [ ] **Step 3: Lint and run the whole suite**

Run: `uvx ruff check packages/ocx-rdf tests/rdf_fixtures.py tests/test_rdf_iris.py tests/test_rdf_concepts.py tests/test_rdf_mapping.py tests/test_rdf_integrity.py tests/test_rdf_convert.py tests/test_rdf_ontology.py tests/test_rdf_cli.py tests/test_rdf_model.py`
Expected: `All checks passed!` Fix anything reported (line length is 100).

Run: `uv run pytest`
Expected: all tests pass.

- [ ] **Step 4: Commit**

```bash
git add packages/ocx-rdf/README.md .github/copilot-instructions.md
git commit -m "docs(rdf): ocx-rdf README and repository instructions"
```

---

## Spec coverage

| Spec section | Task |
|---|---|
| Package layout, dependency direction | 1 |
| Namespaces and IRI policy | 1, 2 |
| Concept values, `ocxf.ttl` | 3 |
| Mapping table, coverage, additional rules | 4 |
| Integrity graph, manifest checks, duplicate IDs | 5, 6 |
| Meta graph, data flow, `convert_vessel` | 6 |
| Writer, no partial file | 6 |
| `ocxo.ttl`, `ocxi.ttl`, term-declaration test | 7 |
| CLI and exit codes | 8 |
| Real-model test | 9 |
| Documentation | 10 |
