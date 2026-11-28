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
        "1 object(s) have no GUID; their IRIs are not stable across exports"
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
