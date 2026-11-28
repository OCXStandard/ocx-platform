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
