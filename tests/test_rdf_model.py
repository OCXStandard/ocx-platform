"""ocx-rdf on real TR02 models: parse → build → convert → TriG round trip."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from ocx_integrity import build_manifest
from ocx_integrity.manifest import source_info
from ocx_model_core.model.ir import ParentKind
from ocx_rdf import convert_vessel, write_dataset
from ocx_rdf.engine import iter_objects
from ocx_rdf.iris import IriPolicy
from ocx_rdf.mapping import MAPPING
from ocx_rdf.namespaces import OCXI, OCXO
from rdflib import RDF, BNode, Dataset, URIRef

from tests.conftest import _build_session
from tests.integrity_fixtures import KEY

MODELS = Path(__file__).resolve().parent / "data" / "integrity"
LINKS = frozenset(
    {OCXO.hasMaterial, OCXO.hasSection, OCXO.composedOf, OCXO.stiffenedBy, OCXO.limitedBy}
)
CASES = [
    ("TR02_TC01_ai3dx.3docx", {OCXO.hasMaterial, OCXO.composedOf, OCXO.limitedBy}),
    ("TR02_TC04_ai3dx.3docx", LINKS),
]


def _quads(dataset: Dataset) -> set[tuple]:
    """Quads as ``(s, p, o, graph identifier)``, whether rdflib yields a graph or its name."""
    return {
        (s, p, o, getattr(graph, "identifier", graph))
        for s, p, o, graph in dataset.quads((None, None, None, None))
    }


@pytest.mark.parametrize("name, links", CASES)
def test_real_model_round_trips(tmp_path, name, links):
    path = MODELS / name
    _, vessel = _build_session(str(path))
    source = source_info(path, vessel.schema_version)
    manifest = build_manifest(vessel, KEY, source=source)
    result = convert_vessel(vessel, source=source, manifest=manifest, verified=True)
    assert not [w for w in result.warnings if "unresolved reference" in w]

    out = tmp_path / "model.trig"
    write_dataset(result.dataset, out, "trig")
    loaded = Dataset()
    loaded.parse(data=out.read_text(encoding="utf-8"), format="trig")
    quads = _quads(loaded)
    assert quads == _quads(result.dataset)
    assert not any(isinstance(term, BNode) for quad in quads for term in quad)

    eng = loaded.graph(URIRef(f"{result.revision}/eng"))
    integrity = loaded.graph(URIRef(f"{result.revision}/integrity"))
    model = next(eng.subjects(RDF.type, OCXO.Vessel))
    policy = IriPolicy.for_vessel(vessel)
    assert model == URIRef(f"https://w3id.org/ocx/model/{vessel.guidref}")
    assert str(result.revision).startswith(f"{model}/rev/")
    objects = [(km, obj) for km in MAPPING for obj in iter_objects(vessel, km)]
    assert len(set(eng.subjects(OCXO.partOfModel, model))) == len(objects)
    # A graph is a set of triples, so each subject counts once per class.
    actual = Counter(cls for _, _, cls in eng.triples((None, RDF.type, None)))
    assert actual.pop(OCXO.Vessel) == 1
    assert actual == Counter(km.class_for(obj) for km, obj in objects)

    # The vessel owns every panel, and whatever else names the vessel as its parent.
    owned = {
        policy.for_obj(obj)
        for km, obj in objects
        if km.kind == "panel"
        or getattr(getattr(obj, "parent_ref", None), "kind", None) == ParentKind.VESSEL
    }
    assert len(owned) >= len(vessel.panels) > 0
    assert set(eng.subject_objects(OCXO.hasPart)) == {(model, part) for part in owned}

    # Every link target is itself described, and the links are really there.
    typed = set(eng.subjects(RDF.type, None))
    assert {link for link in LINKS if (None, link, None) in eng} == links
    assert sorted({obj for link in LINKS for obj in eng.objects(None, link)} - typed) == []

    # The integrity and engineering graphs join on the same part IRIs.
    states = set(integrity.subjects(RDF.type, OCXI.PartState))
    assert len(states) == manifest.part_count
    hashes = {
        (part, str(part_hash))
        for state in states
        for part in integrity.objects(state, OCXI.stateOf)
        for part_hash in integrity.objects(state, OCXI.partHash)
    }
    expected = {
        policy.part(pid, entry.id_source): entry.part_hash for pid, entry in manifest.parts.items()
    }
    assert len(expected) == manifest.part_count
    assert hashes == set(expected.items())
    assert expected.keys() <= typed
    roots = [str(value) for value in integrity.objects(result.revision, OCXI.merkleRoot)]
    assert roots == [manifest.root]
