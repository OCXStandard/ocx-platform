"""Walk the mapping table over an IrVessel and write the engineering graph."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ocx_integrity.quantize import Quantizer
from ocx_integrity.records.common import part_id
from ocx_model_core.model.ir import IrVessel, ParentKind, Quantity
from rdflib import RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import XSD

from ocx_rdf.concepts import function_concept, known_function_concepts, tightness_concept
from ocx_rdf.iris import IriPolicy
from ocx_rdf.mapping import MAPPING, FieldMap, KindMap, V
from ocx_rdf.namespaces import OCXO

_NOT_DECIMAL = frozenset({"NaN", "Infinity", "-Infinity"})
_AXES = (("X", "x_ref_plane_ids"), ("Y", "y_ref_plane_ids"), ("Z", "z_ref_plane_ids"))


def _get(obj: Any, path: str) -> Any:
    for name in path.split("."):
        obj = getattr(obj, name, None)
        if obj is None:
            return None
    return obj


def iter_objects(vessel: IrVessel, kind_map: KindMap) -> Iterator[Any]:
    """Yield each distinct object of a mapped collection once, skipping GUID-alias keys."""
    for key, obj in getattr(vessel, kind_map.collection).items():
        if key == obj.id:
            yield obj


class _Engine:
    def __init__(self, vessel: IrVessel, policy: IriPolicy, warn: Callable[[str], None]) -> None:
        self.vessel = vessel
        self.policy = policy
        self._warn = warn
        self._current = f"vessel {vessel.id}"
        self._quant = Quantizer(vessel.unit_registry, self.warn)
        self._by_id: dict[str, URIRef] = {}
        self._by_guid: dict[str, URIRef] = {}
        for km in MAPPING:
            for obj in iter_objects(vessel, km):
                iri = policy.for_obj(obj)
                self._by_id.setdefault(obj.id, iri)
                guid = getattr(obj, "guidref", None)
                if guid:
                    self._by_guid.setdefault(guid, iri)

    def warn(self, message: str) -> None:
        self._warn(f"{message} on {self._current}")

    def run(self, graph: Graph) -> None:
        model = self.policy.model
        graph.add((model, RDF.type, OCXO.Vessel))
        if self.vessel.name:
            graph.add((model, RDFS.label, Literal(self.vessel.name)))
        for km in MAPPING:
            for obj in iter_objects(self.vessel, km):
                # The part ID, as in ocx-integrity warnings and the subject IRI.
                self._current = f"{km.kind} {part_id(obj)[0]}"
                subject = self.policy.for_obj(obj)
                graph.add((subject, RDF.type, km.class_for(obj)))
                graph.add((subject, OCXO.partOfModel, model))
                parent = getattr(obj, "parent_ref", None)
                if km.vessel_child or (parent is not None and parent.kind == ParentKind.VESSEL):
                    graph.add((model, OCXO.hasPart, subject))
                for fm in km.fields:
                    for value in self._objects(obj, fm):
                        graph.add((subject, fm.prop, value))
                if getattr(obj, "function_type", None) and getattr(
                    obj, "function_type_inherited", False
                ):
                    graph.add((subject, OCXO.functionTypeInherited, Literal(True)))
        self._ref_plane_axes(graph)

    def _objects(self, obj: Any, fm: FieldMap) -> Iterator[URIRef | Literal]:
        value = _get(obj, fm.field)
        if value is None or value == "" or value == []:
            return
        if fm.kind is V.LITERAL:
            yield Literal(value)
        elif fm.kind is V.QUANTITY:
            literal = self._quantity(value)
            if literal is not None:
                yield literal
        elif fm.kind is V.CONCEPT:
            concept = self._concept(fm.scheme, value)
            if concept is not None:
                yield concept
        else:
            for item in value if isinstance(value, list) else [value]:
                if fm.ref_types is not None and getattr(item, "ref_type", None) not in fm.ref_types:
                    continue
                target = self._resolve(item)
                if target is not None:
                    yield target

    def _quantity(self, value: Quantity) -> Literal | None:
        text = self._quant.quantity(value)  # warns and returns a dict on an unknown unit
        if not isinstance(text, str):
            return None
        if text in _NOT_DECIMAL:
            self.warn(f"non-finite value {text}")
            return None
        return Literal(text, datatype=XSD.decimal, normalize=False)

    def _concept(self, scheme: str | None, value: str) -> URIRef | None:
        if scheme == "tightness":
            concept = tightness_concept(value)
            if concept is None:
                self.warn(f"unknown tightness {value!r}")
            return concept
        concept = function_concept(value)
        if concept not in known_function_concepts():
            self.warn(f"function type {value!r} is not in the ocxf vocabulary")
        return concept

    def _resolve(self, item: Any) -> URIRef | None:
        if isinstance(item, str):
            local, guid = item, None
        else:
            local, guid = item.local_ref, item.guidref
        target = self._by_id.get(local) if local else None
        if target is None and guid:
            target = self._by_guid.get(guid)
        if target is None:
            self.warn(f"unresolved reference {guid or local!r}")
        return target

    def _ref_plane_axes(self, graph: Graph) -> None:
        for system in self.vessel.coordinate_systems.values():
            for axis, attr in _AXES:
                for plane_id in getattr(system, attr):
                    plane = self.vessel.ref_planes.get(plane_id)
                    if plane is not None:
                        graph.add((self.policy.for_obj(plane), OCXO.axis, Literal(axis)))


def build_engineering_graph(
    graph: Graph, vessel: IrVessel, policy: IriPolicy, warn: Callable[[str], None]
) -> None:
    """Write the engineering triples for ``vessel`` into ``graph``."""
    _Engine(vessel, policy, warn).run(graph)
