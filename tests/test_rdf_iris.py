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
    assert policy.warnings() == [NO_VESSEL_GUID]


def test_part_without_guid_is_model_local_and_reported():
    policy = IriPolicy("V1")
    assert policy.part("ST 1", "xml_id") == URIRef(f"{MODEL}/id/ST%201")
    assert policy.warnings() == [
        "1 object(s) have no GUID; their IRIs are not stable across exports",
        NO_VESSEL_GUID,
    ]


def test_invalid_guid_falls_back_to_model_local_and_is_reported():
    policy = IriPolicy("V1")
    assert policy.part("G-PL-1", "guid") == URIRef(f"{MODEL}/id/G-PL-1")
    assert policy.warnings() == [
        "1 GUID(s) are not valid UUIDs; model-local IRIs were used",
        NO_VESSEL_GUID,
    ]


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


VESSEL_GUID = "5A2B5C8F-83C0-4179-96AF-45E4278D954B"
GUID_MODEL = "https://w3id.org/ocx/model/5a2b5c8f-83c0-4179-96af-45e4278d954b"
NO_VESSEL_GUID = (
    "the vessel has no GUID; the model IRI is built from its document-local id "
    "and may collide with other models"
)


def test_model_iri_is_the_canonical_vessel_guid():
    assert IriPolicy("nplcid1", VESSEL_GUID).model == URIRef(GUID_MODEL)
    policy = IriPolicy("nplcid1", "{" + VESSEL_GUID + "}")
    assert policy.model == URIRef(GUID_MODEL)
    assert policy.warnings() == []


def test_without_a_vessel_guid_the_model_iri_falls_back_and_is_reported():
    policy = IriPolicy("V1")
    assert policy.model == URIRef(MODEL)
    assert policy.warnings() == [NO_VESSEL_GUID]


def test_invalid_vessel_guid_falls_back_with_the_same_single_warning():
    policy = IriPolicy("V1", "not-a-guid")
    assert policy.model == URIRef(MODEL)
    assert policy.warnings() == [NO_VESSEL_GUID]


def test_derived_iris_are_under_the_guid_model_iri():
    policy = IriPolicy("nplcid1", VESSEL_GUID)
    assert policy.part("vessel:nplcid1", "vessel") == URIRef(GUID_MODEL)
    assert policy.part("FR10", "xml_id") == URIRef(f"{GUID_MODEL}/id/FR10")
    revision = policy.revision("cd" * 32, "ef" * 32)
    assert revision == URIRef(f"{GUID_MODEL}/rev/" + "cd" * 32)
    assert policy.graph(revision, "eng") == URIRef(f"{GUID_MODEL}/rev/" + "cd" * 32 + "/eng")


def test_same_xml_id_with_different_guids_gives_disjoint_models():
    one = IriPolicy("nplcid1", VESSEL_GUID)
    other = IriPolicy("nplcid1", "0900ee1e-3a6d-4923-bb3a-0094510585a6")
    assert one.model != other.model
    assert one.part("FR10", "xml_id") != other.part("FR10", "xml_id")
    assert not str(other.part("FR10", "xml_id")).startswith(str(one.model))


def test_for_vessel_reads_id_and_guidref():
    with_guid = SimpleNamespace(id="nplcid1", guidref=VESSEL_GUID)
    assert IriPolicy.for_vessel(with_guid).model == URIRef(GUID_MODEL)
    # An IrVessel from an older ocx-model-core has no ``guidref`` attribute.
    assert IriPolicy.for_vessel(SimpleNamespace(id="V1")).model == URIRef(MODEL)


def test_nil_vessel_guid_is_not_an_identity():
    policy = IriPolicy("V1", "{00000000-0000-0000-0000-000000000000}")
    assert policy.model == URIRef(MODEL)
    assert policy.warnings() == [NO_VESSEL_GUID]
