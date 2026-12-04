"""Serializer interface: overlay an IrVessel onto a target-version binding tree."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ocx_model_core.model.ir import IrVessel

# IR collections a serializer owns (overlay, add, delete).
OWNED_COLLECTIONS: tuple[str, ...] = (
    "plates", "brackets", "stiffeners", "pillars", "edge_reinforcements",
    "panels", "materials", "sections")


@dataclass(frozen=True)
class OverlayStats:
    overlaid: int = 0
    added: int = 0
    removed: int = 0


class IOcxSerializer(ABC):
    """Writes IR edits into a binding tree of one target schema version."""

    @abstractmethod
    def target_version(self) -> str:
        """The schema version this serializer produces, e.g. ``"3.2.0"``."""

    @abstractmethod
    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        """Overlay *ir* onto *skeleton* in place.

        *baseline* maps each owned collection name to its IR objects as
        built; only fields whose value differs from the baseline are
        written, ids missing from *ir* are deleted and new ids are added.
        """

    def postprocess(self, xml: bytes) -> bytes:
        """Fix up the serialized document (after choice-order restore)."""
        return xml
