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
    names = {graph.identifier for graph in result.dataset.graphs()}
    assert URIRef(f"{result.revision}/integrity") not in names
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
    assert b"\r" not in path.read_bytes()


def test_nquads_lines_are_sorted(tmp_path):
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True, now=NOW
    )
    path = tmp_path / "out.nq"
    write_dataset(result.dataset, path, "nquads")
    lines = path.read_bytes().decode("utf-8").split("\n")
    assert lines[-1] == ""
    assert len(lines) == 131
    assert lines[:-1] == sorted(lines[:-1])


def test_write_dataset_leaves_no_partial_file(tmp_path):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    target = tmp_path / "missing" / "out.trig"
    with pytest.raises(OSError):
        write_dataset(result.dataset, target, "trig")
    assert not target.exists()
