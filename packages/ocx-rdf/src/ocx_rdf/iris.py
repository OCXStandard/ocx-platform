"""IRI policy: every IRI the mapper mints is built here."""

from __future__ import annotations

import uuid
from typing import Any
from urllib.parse import quote

from ocx_integrity.records.common import part_id
from rdflib import URIRef

from ocx_rdf.namespaces import MODEL_BASE, STATE_BASE


def _uuid(text: str) -> str | None:
    """Canonical lowercase UUID, or ``None`` when ``text`` is not a UUID."""
    try:
        return str(uuid.UUID(text.strip().strip("{}")))
    except ValueError:
        return None


class IriPolicy:
    """Mints model, part, state, revision and graph IRIs for one vessel.

    The model IRI is built from the vessel GUID; without a valid one it falls
    back to the document-local vessel id, which other models may share.
    """

    def __init__(self, vessel_id: str, vessel_guid: str | None = None) -> None:
        canonical = _uuid(vessel_guid) if vessel_guid else None
        if canonical == str(uuid.UUID(int=0)):
            canonical = None  # a placeholder, shared by every model that carries it
        self._model_from_guid = canonical is not None
        self.model = URIRef(MODEL_BASE + (canonical or quote(vessel_id, safe="")))
        self._without_guid: set[str] = set()
        self._invalid_guid: set[str] = set()

    @classmethod
    def for_vessel(cls, vessel: Any) -> IriPolicy:
        """Policy for an ``IrVessel`` (an older ocx-model-core has no ``guidref``)."""
        return cls(vessel.id, getattr(vessel, "guidref", None))

    def part(self, pid: str, id_source: str) -> URIRef:
        """IRI for an integrity part ID (``id_source``: guid / xml_id / vessel)."""
        if id_source == "vessel":
            return self.model
        if id_source == "guid":
            canonical = _uuid(pid)
            if canonical is not None:
                return URIRef(f"urn:uuid:{canonical}")
            self._invalid_guid.add(pid)
        else:
            self._without_guid.add(pid)
        return URIRef(f"{self.model}/id/{quote(pid, safe='')}")

    def for_obj(self, obj: Any) -> URIRef:
        """IRI for an IR object, using the same rule as the integrity manifest."""
        return self.part(*part_id(obj))

    @staticmethod
    def state(part_hash: str) -> URIRef:
        return URIRef(STATE_BASE + part_hash)

    def revision(self, root: str | None, file_sha256: str) -> URIRef:
        tail = root if root is not None else f"file-{file_sha256}"
        return URIRef(f"{self.model}/rev/{tail}")

    @staticmethod
    def graph(revision: URIRef, name: str) -> URIRef:
        return URIRef(f"{revision}/{name}")

    def warnings(self) -> list[str]:
        """Summary warnings for the IRIs minted so far."""
        out = []
        if self._without_guid:
            out.append(
                f"{len(self._without_guid)} object(s) have no GUID; "
                "their IRIs are not stable across exports"
            )
        if self._invalid_guid:
            out.append(
                f"{len(self._invalid_guid)} GUID(s) are not valid UUIDs; "
                "model-local IRIs were used"
            )
        if not self._model_from_guid:
            out.append(
                "the vessel has no GUID; the model IRI is built from its document-local id "
                "and may collide with other models"
            )
        return out
