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
