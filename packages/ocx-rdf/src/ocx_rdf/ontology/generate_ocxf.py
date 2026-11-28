"""Regenerate ``ocxf.ttl`` from the functionType enumeration in the vendored OCX 3.2.0 XSD.

Repo-internal:  uv run python -m ocx_rdf.ontology.generate_ocxf
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from loguru import logger
from lxml import etree
from rdflib import RDF, RDFS, Graph, Literal
from rdflib.namespace import SKOS

from ocx_rdf.concepts import function_concept
from ocx_rdf.namespaces import OCXF

_XS = "{http://www.w3.org/2001/XMLSchema}"


def function_types() -> list[tuple[str, str | None]]:
    """``(value, documentation)`` for every functionType enumeration value."""
    xsd = files("ocx_model_core") / "schemas" / "ocx_320" / "OCX_Schema.xsd"
    with xsd.open("rb") as fh:
        root = etree.parse(fh).getroot()
    attribute = root.find(f".//{_XS}attribute[@name='functionType']")
    if attribute is None:
        raise RuntimeError("functionType attribute not found in the OCX 3.2.0 XSD")
    out: list[tuple[str, str | None]] = []
    for enum in attribute.iter(f"{_XS}enumeration"):
        doc = enum.find(f"{_XS}annotation/{_XS}documentation")
        text = " ".join(doc.text.split()) if doc is not None and doc.text else None
        out.append((enum.get("value"), text or None))
    return out


def build_graph() -> Graph:
    graph = Graph()
    graph.bind("ocxf", OCXF)
    graph.bind("skos", SKOS)
    scheme = OCXF.FunctionTypes
    graph.add((scheme, RDF.type, SKOS.ConceptScheme))
    graph.add((scheme, RDFS.label, Literal("OCX function types")))
    for value, doc in function_types():
        concept = function_concept(value)
        graph.add((concept, RDF.type, SKOS.Concept))
        graph.add((concept, SKOS.prefLabel, Literal(value)))
        graph.add((concept, SKOS.inScheme, scheme))
        if doc:
            graph.add((concept, SKOS.definition, Literal(doc)))
        family, sep, _ = value.partition(":")
        if sep:
            broader = function_concept(family)
            graph.add((concept, SKOS.broader, broader))
            graph.add((broader, RDF.type, SKOS.Concept))
            graph.add((broader, SKOS.prefLabel, Literal(family.strip())))
            graph.add((broader, SKOS.inScheme, scheme))
    return graph


def main() -> None:
    target = Path(__file__).with_name("ocxf.ttl")
    target.write_text(build_graph().serialize(format="turtle"), encoding="utf-8")
    logger.info("Wrote {}", target)


if __name__ == "__main__":
    main()
