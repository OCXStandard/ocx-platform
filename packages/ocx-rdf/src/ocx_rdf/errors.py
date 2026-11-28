"""Exception hierarchy for ocx-rdf."""

from __future__ import annotations

_SHOWN = 20


class RdfError(Exception):
    """Base class for all ocx-rdf errors."""


class ManifestMismatchError(RdfError):
    """The model's part IDs differ from the manifest's."""

    def __init__(self, missing: list[str], extra: list[str]) -> None:
        self.missing = missing  # in the manifest, not in the model
        self.extra = extra  # in the model, not in the manifest
        parts = []
        if missing:
            parts.append(f"{len(missing)} missing from the model: {', '.join(missing[:_SHOWN])}")
        if extra:
            parts.append(f"{len(extra)} not in the manifest: {', '.join(extra[:_SHOWN])}")
        super().__init__("model does not match the manifest; " + "; ".join(parts))