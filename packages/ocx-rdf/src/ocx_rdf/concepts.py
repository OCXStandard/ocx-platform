"""Enumeration values → concept IRIs (function vocabulary, tightness)."""

from __future__ import annotations

import re
from functools import lru_cache
from importlib.resources import files

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import SKOS

from ocx_rdf.namespaces import OCXF, OCXO

_NON_ALNUM = re.compile(r"[^0-9A-Za-z]+")

_TIGHTNESS = {
    "watertight": OCXO.WaterTight,
    "gastight": OCXO.GasTight,
    "nontight": OCXO.NonTight,
    "undefined": OCXO.Undefined,
}


def local_name(value: str) -> str:
    """``"BRACKET: End bracket"`` → ``"BRACKET_End_bracket"``."""
    return _NON_ALNUM.sub("_", value).strip("_")


def function_concept(value: str) -> URIRef:
    return OCXF[local_name(value)]


def tightness_concept(value: str) -> URIRef | None:
    return _TIGHTNESS.get(value.strip().lower())


@lru_cache(maxsize=1)
def known_function_concepts() -> frozenset[URIRef]:
    """Concepts declared in the shipped ``ocxf.ttl``."""
    text = (files("ocx_rdf.ontology") / "ocxf.ttl").read_text(encoding="utf-8")
    graph = Graph().parse(data=text, format="turtle")
    return frozenset(s for s in graph.subjects(RDF.type, SKOS.Concept) if isinstance(s, URIRef))
