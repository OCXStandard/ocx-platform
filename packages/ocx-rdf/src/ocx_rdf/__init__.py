"""ocx-rdf — OCX model → RDF engineering graph anchored to ocx-integrity part hashes.

Typical use::

    from ocx_integrity import build_manifest
    from ocx_integrity.manifest import source_info
    from ocx_rdf import convert_vessel, write_dataset

    source = source_info(path, vessel.schema_version)
    manifest = build_manifest(vessel, key, source=source)
    result = convert_vessel(vessel, source=source, manifest=manifest, verified=True)
    write_dataset(result.dataset, "model.trig", "trig")
"""

__version__ = "0.1.1"

from ocx_rdf.convert import ConversionResult, convert_vessel  # noqa: E402
from ocx_rdf.errors import ManifestMismatchError, RdfError  # noqa: E402
from ocx_rdf.writer import format_for, write_dataset  # noqa: E402

__all__ = [
    "ConversionResult",
    "ManifestMismatchError",
    "RdfError",
    "__version__",
    "convert_vessel",
    "format_for",
    "write_dataset",
]
