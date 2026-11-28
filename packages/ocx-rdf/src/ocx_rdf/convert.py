"""convert_vessel: IrVessel (+ optional manifest) → RDF dataset with named graphs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ocx_integrity import Manifest
from ocx_model_core.model.ir import IrVessel
from rdflib import Dataset, URIRef
from rdflib.namespace import PROV, SKOS

from ocx_rdf.engine import build_engineering_graph
from ocx_rdf.integrity import add_integrity, check_manifest, model_part_ids
from ocx_rdf.iris import IriPolicy
from ocx_rdf.meta import add_meta
from ocx_rdf.namespaces import PREFIXES

_DRIFT = "source file SHA-256 differs from the manifest's; hashes were not re-verified"


@dataclass(frozen=True)
class ConversionResult:
    dataset: Dataset
    revision: URIRef
    warnings: list[str]


def convert_vessel(
    vessel: IrVessel,
    *,
    source: Mapping[str, Any],
    manifest: Manifest | None = None,
    verified: bool = False,
    now: datetime | None = None,
) -> ConversionResult:
    """Convert ``vessel`` to an RDF dataset.

    ``source`` is ``ocx_integrity.manifest.source_info(path, schema_version)``.
    ``verified`` is true only when ``manifest`` was built from the key for this
    very vessel; it is ignored when ``manifest`` is ``None``.

    Raises:
        ocx_integrity.DuplicatePartIdError: two objects of the model share an
            integrity part ID (with or without ``manifest``).
        ocx_integrity.IntegrityError: two parts of ``manifest`` share a part hash.
        ManifestMismatchError: ``manifest`` and the model differ in their part
            IDs, or in a part's kind or id source.

    ``manifest`` is checked whether or not ``verified`` is set. Only
    ``ManifestMismatchError`` is an ``RdfError``; ``DuplicatePartIdError`` is a
    subclass of ``IntegrityError``, so ``except (RdfError, IntegrityError)``
    catches all three.
    """
    warnings: list[str] = []
    part_ids = model_part_ids(vessel)
    verification = "none"
    if manifest is not None:
        check_manifest(part_ids, manifest)
        verification = "key" if verified else "unverified"
        stored = (manifest.source or {}).get("sha256")
        if not verified and stored is not None and stored != source["sha256"]:
            warnings.append(_DRIFT)

    policy = IriPolicy.for_vessel(vessel)
    revision = policy.revision(manifest.root if manifest is not None else None, source["sha256"])
    dataset = Dataset()
    for prefix, namespace in {**PREFIXES, "prov": PROV, "skos": SKOS}.items():
        dataset.bind(prefix, namespace)

    eng = dataset.graph(policy.graph(revision, "eng"))
    build_engineering_graph(eng, vessel, policy, warnings.append)
    generated = [eng.identifier]
    if manifest is not None:
        integrity = dataset.graph(policy.graph(revision, "integrity"))
        add_integrity(integrity, policy, manifest, revision)
        generated.append(integrity.identifier)

    warnings = sorted({*warnings, *policy.warnings()})
    add_meta(
        dataset.graph(policy.graph(revision, "meta")),
        revision,
        source=source,
        generated=generated,
        verification=verification,
        warnings=warnings,
        now=now,
    )
    return ConversionResult(dataset, revision, warnings)
