"""Exception hierarchy for ocx-rdf."""

from __future__ import annotations

from collections.abc import Iterable

_SHOWN = 20


class RdfError(Exception):
    """Base class for all ocx-rdf errors."""


class ManifestMismatchError(RdfError):
    """The model's parts differ from the manifest's: by part ID, kind or id source."""

    def __init__(self, missing: list[str], extra: list[str], altered: Iterable[str] = ()) -> None:
        self.missing = missing  # in the manifest, not in the model
        self.extra = extra  # in the model, not in the manifest
        self.altered = list(altered)  # in both, with a different kind or id source
        parts = []
        if missing:
            parts.append(f"{len(missing)} missing from the model: {', '.join(missing[:_SHOWN])}")
        if extra:
            parts.append(f"{len(extra)} not in the manifest: {', '.join(extra[:_SHOWN])}")
        if self.altered:
            parts.append(
                f"{len(self.altered)} with a different kind or id source: "
                f"{', '.join(self.altered[:_SHOWN])}"
            )
        super().__init__("model does not match the manifest; " + "; ".join(parts))