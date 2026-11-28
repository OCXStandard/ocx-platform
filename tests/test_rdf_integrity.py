"""Part-state nodes and the revision node built from an integrity manifest."""

from __future__ import annotations

import copy

import pytest
from ocx_integrity import DuplicatePartIdError, IntegrityError, Manifest, build_manifest
from ocx_integrity.manifest import ordered_ids
from ocx_integrity.merkle import mth
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.integrity import add_integrity, check_manifest, model_part_ids
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import MODEL, PANEL_UUID, PLATE_UUID, make_rdf_vessel


def _graph():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    policy = IriPolicy.for_vessel(vessel)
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
    parts = model_part_ids(vessel)
    assert set(parts) == set(manifest.parts)
    assert parts == {pid: (e.kind, e.id_source) for pid, e in manifest.parts.items()}
    assert parts["vessel:V1"] == ("vessel", "vessel")
    check_manifest(parts, manifest)  # does not raise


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
    assert info.value.altered == []


def _tampered(manifest, edit):
    """The manifest as an untrusted file would give it: edited, then reloaded."""
    data = manifest.to_dict()
    edit(data["parts"])
    data["part_count"] = len(data["parts"])
    return Manifest.from_dict(data)


@pytest.mark.parametrize("id_source", ["vessel", "xml_id"])
def test_altered_id_source_is_a_mismatch(id_source):
    vessel = make_rdf_vessel()
    plate = PLATE_UUID.upper()
    manifest = _tampered(
        build_manifest(vessel, KEY), lambda parts: parts[plate].update(id_source=id_source)
    )
    with pytest.raises(ManifestMismatchError) as info:
        check_manifest(model_part_ids(vessel), manifest)
    assert info.value.altered == [plate]
    assert info.value.missing == []
    assert info.value.extra == []


def test_altered_kind_is_a_mismatch():
    vessel = make_rdf_vessel()
    manifest = _tampered(
        build_manifest(vessel, KEY), lambda parts: parts["SE1"].update(kind="plate")
    )
    with pytest.raises(ManifestMismatchError) as info:
        check_manifest(model_part_ids(vessel), manifest)
    assert info.value.altered == ["SE1"]
    assert info.value.missing == []
    assert info.value.extra == []


def test_mismatch_reports_all_three_categories_at_once():
    vessel = make_rdf_vessel()
    manifest = _tampered(
        build_manifest(vessel, KEY), lambda parts: parts[PANEL_UUID].update(kind="bogus")
    )
    extra = copy.copy(vessel.plates["PL1"])
    extra.id, extra.guidref = "PL2", None
    vessel.plates["PL2"] = extra
    del vessel.seams["SE1"]
    with pytest.raises(ManifestMismatchError) as info:
        check_manifest(model_part_ids(vessel), manifest)
    assert info.value.missing == ["SE1"]
    assert info.value.extra == ["PL2"]
    assert info.value.altered == [PANEL_UUID]
    message = str(info.value)
    assert "1 missing from the model: SE1" in message
    assert "1 not in the manifest: PL2" in message
    assert f"1 with a different kind or id source: {PANEL_UUID}" in message


def test_mismatch_message_caps_the_altered_ids():
    ids = [f"part-{n:02d}" for n in range(25)]
    err = ManifestMismatchError([], [], altered=ids)
    assert len(err.altered) == 25
    assert "25 with a different kind or id source: " in str(err)
    assert [pid for pid in ids if pid in str(err)] == ids[:20]


def test_parts_sharing_a_part_hash_are_rejected():
    vessel = make_rdf_vessel()
    plate = PLATE_UUID.upper()
    data = build_manifest(vessel, KEY).to_dict()
    parts = data["parts"]
    parts["SE1"]["aspects"] = dict(parts[plate]["aspects"])
    parts["SE1"]["part_hash"] = parts[plate]["part_hash"]
    leaves = [bytes.fromhex(parts[pid]["part_hash"]) for pid in ordered_ids(parts)]
    data["root"] = mth(leaves).hex()
    manifest = Manifest.from_dict(data)  # self-consistent, so ocx-integrity accepts it
    with pytest.raises(IntegrityError, match="share a part hash") as info:
        check_manifest(model_part_ids(vessel), manifest)
    assert plate in str(info.value)
    assert "SE1" in str(info.value)


def test_duplicate_part_ids_are_rejected():
    vessel = make_rdf_vessel()
    twin = copy.copy(vessel.plates["PL1"])
    twin.id = "PL2"  # same GUID as PL1
    vessel.plates["PL2"] = twin
    with pytest.raises(DuplicatePartIdError):
        model_part_ids(vessel)
