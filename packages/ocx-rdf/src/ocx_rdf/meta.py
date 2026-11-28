"""Meta graph: a PROV activity describing one conversion."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV, XSD

import ocx_rdf
from ocx_rdf.namespaces import OCXI, OCXO, ONTOLOGY_VERSION


def add_meta(
    graph: Graph,
    revision: URIRef,
    *,
    source: Mapping[str, Any],
    generated: Iterable[URIRef],
    verification: str,
    warnings: Iterable[str],
    now: datetime | None = None,
) -> None:
    """Describe the conversion. ``verification`` is "key", "unverified" or "none"."""
    activity = URIRef(f"{revision}/conversion")
    entity = URIRef(f"{revision}/source")
    moment = now or datetime.now(UTC)
    if moment.tzinfo is not None:  # a naive ``now`` is taken as UTC
        moment = moment.astimezone(UTC)
    ended = moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    graph.add((activity, RDF.type, PROV.Activity))
    graph.add((activity, PROV.used, entity))
    for graph_iri in generated:
        graph.add((activity, PROV.generated, graph_iri))
    graph.add((activity, PROV.endedAtTime, Literal(ended, datatype=XSD.dateTime)))
    graph.add((activity, OCXO.mapperVersion, Literal(ocx_rdf.__version__)))
    graph.add((activity, OCXO.ontologyVersion, Literal(ONTOLOGY_VERSION)))
    graph.add((activity, OCXI.verification, Literal(verification)))
    for warning in warnings:
        graph.add((activity, OCXO.warning, Literal(warning)))
    graph.add((entity, RDF.type, PROV.Entity))
    graph.add((entity, OCXO.fileName, Literal(source["file"])))
    graph.add((entity, OCXO.fileSha256, Literal(source["sha256"])))
    graph.add((entity, OCXO.schemaVersion, Literal(source["schema_version"])))
