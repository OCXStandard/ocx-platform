"""The shipped ontology files parse and declare every term the mapper can write."""

from __future__ import annotations

from importlib.resources import files

import pytest
from ocx_integrity import ASPECTS, build_manifest
from ocx_rdf import convert_vessel
from ocx_rdf.mapping import MAPPING, V, all_terms
from ocx_rdf.namespaces import OCXI, OCXO, ONTOLOGY_VERSION
from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, XSD

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import make_rdf_vessel

SOURCE = {"file": "m.3docx", "sha256": "ab" * 32, "schema_version": "3.1.0"}
QUDT_UNIT = URIRef("http://qudt.org/schema/qudt/hasUnit")
UNIT = Namespace("http://qudt.org/vocab/unit/")


def _load(name: str) -> Graph:
    text = (files("ocx_rdf.ontology") / name).read_text(encoding="utf-8")
    return Graph().parse(data=text, format="turtle")


@pytest.fixture(scope="module")
def ontology() -> Graph:
    return _load("ocxo.ttl") + _load("ocxi.ttl")


def _ours(terms: set) -> set[URIRef]:
    return {t for t in terms if str(t).startswith((str(OCXO), str(OCXI)))}


def _quantity_props() -> set[URIRef]:
    return {fm.prop for km in MAPPING for fm in km.fields if fm.kind is V.QUANTITY}


def _written_terms() -> dict[str, set[URIRef]]:
    """Every term the converter can write, by the kind of declaration it needs."""
    classes: set = set()
    iri_props: set = {OCXO.hasPart}  # vessel → top-level part; not in the table or the fixture
    literal_props: set = {OCXI[f"{aspect}Hash"] for aspect in ASPECTS}
    for km in MAPPING:
        classes |= {km.cls, *km.classes.values()}
        for fm in km.fields:
            (iri_props if fm.kind in (V.REF, V.CONCEPT) else literal_props).add(fm.prop)
    vessel = make_rdf_vessel()
    result = convert_vessel(
        vessel, source=SOURCE, manifest=build_manifest(vessel, KEY), verified=True
    )
    for _, predicate, obj, _ in result.dataset.quads((None, None, None, None)):
        if predicate == RDF.type:
            classes.add(obj)
        else:
            (literal_props if isinstance(obj, Literal) else iri_props).add(predicate)
    kinds = {
        "class": _ours(classes),
        "object property": _ours(iri_props),
        "datatype property": _ours(literal_props),
    }
    kinds["tightness"] = set(all_terms()).difference(*kinds.values())
    return kinds


def test_every_written_term_is_declared(ontology):
    kinds = _written_terms()
    expected = {
        "class": OWL.Class,
        "object property": OWL.ObjectProperty,
        "datatype property": OWL.DatatypeProperty,
        "tightness": OCXO.Tightness,
    }
    undeclared = sorted(
        (kind, term)
        for kind, terms in kinds.items()
        for term in terms
        if (term, RDF.type, expected[kind]) not in ontology
    )
    assert undeclared == []
    assert kinds["object property"].isdisjoint(kinds["datatype property"])
    assert {str(t).removeprefix(str(OCXO)) for t in kinds["tightness"]} == {
        "WaterTight", "GasTight", "NonTight", "Undefined",
    }  # fmt: skip


def test_quantity_properties_are_si_decimals(ontology):
    units = {UNIT[name] for name in ("M", "PA", "KiloGM", "KiloGM-PER-M3", "UNITLESS")}
    bad = sorted(
        prop
        for prop in _quantity_props()
        if set(ontology.objects(prop, RDFS.range)) != {XSD.decimal}
        or len(set(ontology.objects(prop, QUDT_UNIT))) != 1
        or not set(ontology.objects(prop, QUDT_UNIT)) <= units
    )
    assert bad == []


def test_ontology_headers_carry_the_version(ontology):
    for iri in ("https://w3id.org/ocx/onto", "https://w3id.org/ocx/integrity"):
        subject = URIRef(iri)
        assert (subject, RDF.type, OWL.Ontology) in ontology
        assert (subject, OWL.versionInfo, Literal(ONTOLOGY_VERSION)) in ontology
