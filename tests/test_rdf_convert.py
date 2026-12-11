"""convert_vessel orchestration, the meta graph and the TriG / N-Quads writer."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from ocx_integrity import (
    DuplicatePartIdError,
    Manifest,
    build_manifest,
    check_bundle,
    hash_vessel,
    prove,
)
from ocx_integrity.manifest import source_info
from ocx_rdf import __version__, convert_vessel, format_for, write_dataset
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI, OCXO
from rdflib import RDF, BNode, Dataset, Literal, URIRef
from rdflib.namespace import PROV, XSD

from tests.conftest import _build_session
from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import MODEL, PLATE_UUID, make_rdf_vessel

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


def _filled(dataset):
    """Identifiers of the graphs that hold triples (the default graph included)."""
    return {graph.identifier for graph in dataset.graphs() if len(graph)}


def _quads(dataset):
    return set(dataset.quads((None, None, None, None)))


@pytest.mark.parametrize("verified", [False, True])
def test_without_manifest_there_is_no_integrity_graph(verified):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, verified=verified, now=NOW)
    rev = result.revision
    assert _filled(result.dataset) == {URIRef(f"{rev}/eng"), URIRef(f"{rev}/meta")}
    assert len(result.dataset.default_graph) == 0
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
    rev = result.revision
    assert _filled(result.dataset) == {
        URIRef(f"{rev}/eng"),
        URIRef(f"{rev}/integrity"),
        URIRef(f"{rev}/meta"),
    }
    assert len(result.dataset.default_graph) == 0
    eng, integrity, meta = _graphs(result)
    assert result.revision == URIRef(f"{MODEL}/rev/{manifest.root}")
    assert len(set(integrity.subjects(RDF.type, OCXI.PartState))) == 6
    activity = URIRef(f"{result.revision}/conversion")
    source = URIRef(f"{result.revision}/source")
    assert (activity, RDF.type, PROV.Activity) in meta
    assert (activity, PROV.used, source) in meta
    assert set(meta.objects(activity, PROV.generated)) == {eng.identifier, integrity.identifier}
    assert (activity, OCXI.verification, Literal("key")) in meta
    assert (activity, OCXO.mapperVersion, Literal(__version__)) in meta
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
    assert len(result.warnings) >= 3
    assert set(meta.objects(activity, OCXO.warning)) == {Literal(w) for w in result.warnings}


def test_unverified_manifest_with_the_same_source_does_not_warn_of_drift():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY, source=SOURCE)
    result = convert_vessel(vessel, source=SOURCE, manifest=manifest, now=NOW)
    assert not any("SHA-256" in w for w in result.warnings)


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 11, 28, 13, 0, 0, tzinfo=timezone(timedelta(hours=1))),
        datetime(2026, 11, 28, 12, 0, 0),
    ],
    ids=["plus-one-hour", "naive"],
)
def test_end_time_is_the_utc_instant(now):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=now)
    meta = result.dataset.graph(URIRef(f"{result.revision}/meta"))
    ended = Literal("2026-11-28T12:00:00Z", datatype=XSD.dateTime)
    assert set(meta.objects(None, PROV.endedAtTime)) == {ended}


def test_warnings_are_sorted_unique_and_include_iri_summary():
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    assert result.warnings == sorted(set(result.warnings))
    assert any("have no GUID" in w for w in result.warnings)
    assert any("not valid UUIDs" in w for w in result.warnings)
    assert any(w.startswith("the vessel has no GUID") for w in result.warnings)


VESSEL_UUID = "5a2b5c8f-83c0-4179-96af-45e4278d954b"
GUID_MODEL = f"https://w3id.org/ocx/model/{VESSEL_UUID}"


def _guid_vessel(guid: str = "{" + VESSEL_UUID.upper() + "}"):
    vessel = make_rdf_vessel()
    vessel.guidref = guid
    return vessel


def test_vessel_guid_names_the_model_and_everything_derived_from_it():
    vessel = _guid_vessel()
    manifest = build_manifest(vessel, KEY)
    result = convert_vessel(vessel, source=SOURCE, manifest=manifest, verified=True, now=NOW)
    model = URIRef(GUID_MODEL)
    assert result.revision == URIRef(f"{GUID_MODEL}/rev/{manifest.root}")
    assert not any("the vessel has no GUID" in w for w in result.warnings)
    eng, integrity, _ = _graphs(result)
    assert eng.identifier == URIRef(f"{GUID_MODEL}/rev/{manifest.root}/eng")
    assert set(eng.subjects(RDF.type, OCXO.Vessel)) == {model}
    assert (URIRef(f"{GUID_MODEL}/id/FR10"), OCXO.partOfModel, model) in eng
    assert not any(str(s).startswith(MODEL) for s in eng.subjects())

    # The integrity part ID is still vessel:<xml id>; only its IRI is the GUID-based model.
    entry = manifest.parts["vessel:V1"]
    state = URIRef(f"https://w3id.org/ocx/state/sha256/{entry.part_hash}")
    assert (state, OCXI.stateOf, model) in integrity
    assert (result.revision, OCXI.revisionOf, model) in integrity


def test_vessel_guid_does_not_change_the_manifest():
    assert build_manifest(_guid_vessel(), KEY).root == build_manifest(make_rdf_vessel(), KEY).root


def test_same_vessel_id_with_different_guids_does_not_share_model_local_iris():
    one = convert_vessel(_guid_vessel(), source=SOURCE, now=NOW)
    other = convert_vessel(
        _guid_vessel("0900ee1e-3a6d-4923-bb3a-0094510585a6"), source=SOURCE, now=NOW
    )
    assert one.revision != other.revision

    def local(result):
        return {
            term
            for quad in _quads(result.dataset)
            for term in quad
            if isinstance(term, URIRef) and str(term).startswith("https://w3id.org/ocx/model/")
        }

    assert local(one) and local(other)
    assert local(one).isdisjoint(local(other))


def test_manifest_mismatch_raises():
    manifest = build_manifest(make_rdf_vessel(), KEY)
    vessel = make_rdf_vessel()
    del vessel.seams["SE1"]
    vessel.panels["P1"].seam_ids.clear()
    vessel.panels["P1"].limited_by.clear()
    with pytest.raises(ManifestMismatchError):
        convert_vessel(vessel, source=SOURCE, manifest=manifest, now=NOW)


def test_altered_manifest_kind_raises():
    vessel = make_rdf_vessel()
    data = build_manifest(vessel, KEY).to_dict()
    data["parts"]["SE1"]["kind"] = "plate"
    with pytest.raises(ManifestMismatchError) as info:
        convert_vessel(vessel, source=SOURCE, manifest=Manifest.from_dict(data), now=NOW)
    assert info.value.altered == ["SE1"]


def test_duplicate_part_ids_raise_without_a_manifest():
    vessel = make_rdf_vessel()
    twin = copy.copy(vessel.plates["PL1"])
    twin.id = "PL2"  # same GUID as PL1
    vessel.plates["PL2"] = twin
    with pytest.raises(DuplicatePartIdError):
        convert_vessel(vessel, source=SOURCE, now=NOW)


REAL_MODEL = Path(__file__).resolve().parent / "data" / "integrity" / "TR02_TC04_ai3dx.3docx"
MATERIAL_QUANTITIES = {
    "density": OCXO.density,
    "yield_stress": OCXO.yieldStress,
    "ultimate_stress": OCXO.ultimateStress,
    "youngs_modulus": OCXO.youngsModulus,
    "poisson_ratio": OCXO.poissonRatio,
}


def _fixture_model():
    return make_rdf_vessel(), SOURCE


def _real_model():
    _, vessel = _build_session(str(REAL_MODEL))
    return vessel, source_info(REAL_MODEL, vessel.schema_version)


def _decimals(graph, subject, prop) -> list[str]:
    """Lexical forms of the ``xsd:decimal`` values of ``prop`` on ``subject``."""
    values = list(graph.objects(subject, prop))
    assert all(value.datatype == XSD.decimal for value in values)
    return [str(value) for value in values]


@pytest.mark.parametrize("load", [_fixture_model, _real_model], ids=["fixture", "TR02_TC04"])
def test_si_literals_equal_the_hashed_canonical_records(load):
    vessel, source = load()
    hashed = hash_vessel(vessel, KEY)
    result = convert_vessel(vessel, source=source, now=NOW)
    eng, _, _ = _graphs(result)
    policy = IriPolicy.for_vessel(vessel)
    plates = {pid: part for pid, part in hashed.parts.items() if part.kind == "plate"}
    assert plates
    compared = 0
    for pid, part in plates.items():
        plate = policy.part(pid, part.id_source)
        assert _decimals(eng, plate, OCXO.thickness) == [part.records["scantlings"]["thickness"]]
        weight = part.records["physical"]["mass_properties"]["moulded_dry_weight"]
        assert _decimals(eng, plate, OCXO.dryWeight) == [weight]
        # The material record is inlined in the part; the graph holds it on the material node.
        record = part.records["material"]["material"]
        (material,) = eng.objects(plate, OCXO.hasMaterial)
        for key, prop in MATERIAL_QUANTITIES.items():
            expected = [record[key]] if key in record else []
            assert _decimals(eng, material, prop) == expected
            compared += len(expected)
    assert compared >= 2 * len(plates)


def test_disclosed_record_equals_the_graph_and_proves_the_part_state():
    vessel = make_rdf_vessel()
    manifest = build_manifest(vessel, KEY)
    result = convert_vessel(vessel, source=SOURCE, manifest=manifest, verified=True, now=NOW)
    eng, integrity, _ = _graphs(result)
    part_id = PLATE_UUID.upper()
    plate = URIRef(f"urn:uuid:{PLATE_UUID}")

    bundle = prove(vessel, manifest, KEY, part_id, ["scantlings"])
    assert check_bundle(bundle, root=manifest.root).valid
    disclosed = bundle.disclosed["scantlings"]["record"]["thickness"]
    assert disclosed == "0.012000"
    assert _decimals(eng, plate, OCXO.thickness) == [disclosed]

    (state,) = integrity.subjects(OCXI.stateOf, plate)
    assert (state, RDF.type, OCXI.PartState) in integrity
    assert str(state).endswith(f"/{manifest.parts[part_id].part_hash}")
    assert set(integrity.objects(result.revision, OCXI.merkleRoot)) == {Literal(bundle.root)}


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
    assert len(_quads(result.dataset)) == 132
    assert _quads(loaded) == _quads(result.dataset)
    assert not (tmp_path / (name + ".tmp")).exists()
    assert b"\r" not in path.read_bytes()


def test_trig_keeps_the_exact_lexical_form_of_typed_literals(tmp_path):
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True, now=NOW
    )
    path = tmp_path / "out.trig"
    write_dataset(result.dataset, path, "trig")
    text = path.read_text(encoding="utf-8")
    assert 'ocxo:yieldStress "355000000"^^xsd:decimal' in text
    assert "355000000.0" not in text
    assert 'ocxo:thickness "0.012000"^^xsd:decimal' in text
    assert 'ocxi:partCount "6"^^xsd:integer' in text
    assert 'ocxo:functionTypeInherited "true"^^xsd:boolean' in text
    assert "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> ." in text


def test_nquads_lines_are_sorted(tmp_path):
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True, now=NOW
    )
    path = tmp_path / "out.nq"
    write_dataset(result.dataset, path, "nquads")
    lines = path.read_bytes().decode("utf-8").split("\n")
    assert lines[-1] == ""
    assert len(lines) == 133
    assert lines[:-1] == sorted(lines[:-1])


def test_write_dataset_leaves_no_partial_file(tmp_path):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    target = tmp_path / "missing" / "out.trig"
    with pytest.raises(OSError):
        write_dataset(result.dataset, target, "trig")
    assert not target.exists()


def test_write_dataset_removes_the_temp_file_when_the_replace_fails(tmp_path):
    result = convert_vessel(make_rdf_vessel(), source=SOURCE, now=NOW)
    target = tmp_path / "out.trig"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(OSError):
        write_dataset(result.dataset, target, "trig")
    assert list(tmp_path.glob("*.tmp")) == []
    assert [child.name for child in target.iterdir()] == ["keep.txt"]
