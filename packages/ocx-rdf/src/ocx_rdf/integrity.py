"""Integrity graph: one PartState per manifest part, plus the revision node."""

from __future__ import annotations

from ocx_integrity import DuplicatePartIdError, Manifest
from ocx_integrity.manifest import ordered_ids
from ocx_integrity.profile import KINDS
from ocx_integrity.records.common import part_id, vessel_part_id
from ocx_model_core.model.ir import IrVessel
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV

from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI


def model_part_ids(vessel: IrVessel) -> set[str]:
    """Integrity part IDs of the model; raises ``DuplicatePartIdError`` on a reused ID."""
    seen = {vessel_part_id(vessel)}
    duplicates: set[str] = set()
    for kind in KINDS:
        if kind == "vessel":
            continue
        for obj in getattr(vessel, f"{kind}s").values():
            pid, _ = part_id(obj)
            (duplicates if pid in seen else seen).add(pid)
    if duplicates:
        raise DuplicatePartIdError(ordered_ids(duplicates))
    return seen


def check_manifest(part_ids: set[str], manifest: Manifest) -> None:
    """Raise ``ManifestMismatchError`` unless the model and manifest have the same parts."""
    in_manifest = set(manifest.parts)
    if part_ids != in_manifest:
        raise ManifestMismatchError(
            missing=ordered_ids(in_manifest - part_ids), extra=ordered_ids(part_ids - in_manifest)
        )


def add_integrity(graph: Graph, policy: IriPolicy, manifest: Manifest, revision: URIRef) -> None:
    """Write the revision node and one state node per manifest part."""
    graph.add((revision, RDF.type, OCXI.Revision))
    graph.add((revision, OCXI.revisionOf, policy.model))
    graph.add((revision, OCXI.merkleRoot, Literal(manifest.root)))
    graph.add((revision, OCXI.profile, Literal(manifest.profile)))
    graph.add((revision, OCXI.partCount, Literal(manifest.part_count)))
    for pid in manifest.ordered_ids():
        entry = manifest.parts[pid]
        state = policy.state(entry.part_hash)
        part = policy.part(pid, entry.id_source)
        graph.add((state, RDF.type, OCXI.PartState))
        graph.add((state, OCXI.stateOf, part))
        graph.add((state, PROV.specializationOf, part))
        graph.add((state, OCXI.inRevision, revision))
        graph.add((state, OCXI.partHash, Literal(entry.part_hash)))
        graph.add((state, OCXI.kind, Literal(entry.kind)))
        graph.add((state, OCXI.idSource, Literal(entry.id_source)))
        for aspect, digest in entry.aspects.items():
            graph.add((state, OCXI[f"{aspect}Hash"], Literal(digest)))
