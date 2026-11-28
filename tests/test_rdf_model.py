"""ocx-rdf on real TR02 models: parse → build → convert → TriG round trip."""

from __future__ import annotations

from pathlib import Path

import pytest
from ocx_integrity import build_manifest
from ocx_integrity.manifest import source_info
from ocx_rdf import convert_vessel, write_dataset
from ocx_rdf.engine import iter_objects
from ocx_rdf.mapping import MAPPING
from ocx_rdf.namespaces import OCXI, OCXO
from rdflib import RDF, BNode, Dataset, URIRef

from tests.conftest import _build_session
from tests.integrity_fixtures import KEY

MODELS = Path(__file__).resolve().parent / "data" / "integrity"
LINKS = (OCXO.hasMaterial, OCXO.hasSection, OCXO.composedOf, OCXO.stiffenedBy, OCXO.limitedBy)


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
    quads = loaded.quads((None, None, None, None))
    assert not any(isinstance(term, BNode) for quad in quads for term in quad[:3])

    typed = set(eng.subjects(RDF.type, None))
    states = set(integrity.subjects(RDF.type, OCXI.PartState))
    assert len(states) == manifest.part_count
    # The integrity and engineering graphs join on the same part IRIs.
    targets = [part for state in states for part in integrity.objects(state, OCXI.stateOf)]
    assert len(targets) == len(set(targets)) == manifest.part_count
    assert model in targets
    assert sorted(set(targets) - typed) == []

    hashes = {str(value) for value in integrity.objects(None, OCXI.partHash)}
    assert hashes == {entry.part_hash for entry in manifest.parts.values()}
    roots = [str(value) for value in integrity.objects(result.revision, OCXI.merkleRoot)]
    assert roots == [manifest.root]

    dangling = {obj for link in LINKS for obj in eng.objects(None, link)} - typed
    assert sorted(dangling) == []
