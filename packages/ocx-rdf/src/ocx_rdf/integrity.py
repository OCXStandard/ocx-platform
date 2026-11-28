"""Integrity graph: one PartState per manifest part, plus the revision node."""

from __future__ import annotations

from ocx_integrity import DuplicatePartIdError, IntegrityError, Manifest
from ocx_integrity.manifest import ordered_ids
from ocx_integrity.profile import KINDS
from ocx_integrity.records.common import part_id, vessel_part_id
from ocx_model_core.model.ir import IrVessel
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import PROV

from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.iris import IriPolicy
from ocx_rdf.namespaces import OCXI


def model_part_ids(vessel: IrVessel) -> dict[str, tuple[str, str]]:
    """``{part_id: (kind, id_source)}`` of the model's integrity parts.

    Raises ``DuplicatePartIdError`` on a reused ID.
    """
    seen = {vessel_part_id(vessel): ("vessel", "vessel")}
    duplicates: set[str] = set()
    for kind in KINDS:
        if kind == "vessel":
            continue
        for obj in getattr(vessel, f"{kind}s").values():
            pid, id_source = part_id(obj)
            if pid in seen:
                duplicates.add(pid)
            else:
                seen[pid] = (kind, id_source)
    if duplicates:
        raise DuplicatePartIdError(ordered_ids(duplicates))
    return seen


def check_manifest(parts: dict[str, tuple[str, str]], manifest: Manifest) -> None:
    """Check an untrusted manifest against the model's ``model_part_ids``.

    Raises ``IntegrityError`` if two manifest parts share a part hash, and
    ``ManifestMismatchError`` unless both have the same parts with the same kind
    and id source.
    """
    by_hash: dict[str, list[str]] = {}
    for pid in manifest.ordered_ids():
        by_hash.setdefault(manifest.parts[pid].part_hash, []).append(pid)
    shared = [pid for pids in by_hash.values() if len(pids) > 1 for pid in pids]
    if shared:
        raise IntegrityError(f"manifest parts share a part hash: {', '.join(shared)}")
    missing = ordered_ids(manifest.parts.keys() - parts.keys())
    extra = ordered_ids(parts.keys() - manifest.parts.keys())
    altered = [
        pid
        for pid in manifest.ordered_ids()
        if pid in parts and (manifest.parts[pid].kind, manifest.parts[pid].id_source) != parts[pid]
    ]
    if missing or extra or altered:
        raise ManifestMismatchError(missing, extra, altered)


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
