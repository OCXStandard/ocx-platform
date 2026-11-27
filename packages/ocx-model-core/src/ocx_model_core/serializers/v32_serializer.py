"""OCX 3.2.0 serializer: overlay IR edits onto an upgraded 3.2.0 binding tree."""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any

from loguru import logger
from xsdata.formats.dataclass.models.generics import DerivedElement

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import IrVessel
from ocx_model_core.serializers.base import OWNED_COLLECTIONS, IOcxSerializer, OverlayStats
from ocx_model_core.serializers.fields import ensure, new_binding, type_hints
from ocx_model_core.serializers.mappers import apply_mapper, section_choice_attr
from ocx_model_core.upgrade.engine import binding_module, hint_members

# binding class name -> owned IR collection
_KINDS: dict[str, str] = {
    "Plate": "plates", "Bracket": "brackets", "Stiffener": "stiffeners",
    "Pillar": "pillars", "EdgeReinforcement": "edge_reinforcements", "Panel": "panels",
    "Steel": "materials", "Aluminium": "materials", "BarSection": "sections",
}


@dataclasses.dataclass
class _Slot:
    binding: Any
    holder: Any   # binding object whose field holds it
    field: str
    item: Any     # the list item (the binding or its DerivedElement wrapper)


def _index(root: Any) -> dict[tuple[str, str], _Slot]:
    """``(collection, id) → slot`` for every owned element of the binding tree."""
    out: dict[tuple[str, str], _Slot] = {}
    stack = [root]
    while stack:
        obj = stack.pop()
        for f in dataclasses.fields(obj):
            value = getattr(obj, f.name)
            for item in value if isinstance(value, list) else [value]:
                inner = item.value if isinstance(item, DerivedElement) else item
                if not dataclasses.is_dataclass(inner) or isinstance(inner, type):
                    continue
                kind = _KINDS.get(type(inner).__name__)
                oid = getattr(inner, "id", None)
                if kind and oid:
                    out.setdefault((kind, oid), _Slot(inner, obj, f.name, item))
                stack.append(inner)
    return out


def _keyed(objs: Mapping[str, Any]) -> dict[str, Any]:
    """Objects whose dict key is their own id (sections are also keyed by GUID)."""
    return {k: o for k, o in objs.items() if getattr(o, "id", None) == k}


class OcxV32Serializer(IOcxSerializer):
    def target_version(self) -> str:
        return "3.2.0"

    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        skeleton.schema_version = self.target_version()
        index = _index(skeleton)
        duplicates = set(ir.duplicate_ids)
        currents = {c: _keyed(getattr(ir, c)) for c in OWNED_COLLECTIONS}
        removals: list[_Slot] = []
        for coll in OWNED_COLLECTIONS:
            base = _keyed(baseline.get(coll, {}))
            for oid in sorted(base.keys() - currents[coll].keys()):
                slot = index.get((coll, oid))
                if slot is None or oid in duplicates:
                    continue
                # removing an element detaches its whole subtree
                for kind, child_id in _index(slot.binding):
                    if (kind, child_id) != (coll, oid) and child_id in currents[kind]:
                        raise ConversionError(
                            f"cannot remove {coll} {oid!r}: it still contains "
                            f"{kind} {child_id!r}")
                removals.append(slot)
        for slot in removals:
            held = getattr(slot.holder, slot.field)
            if isinstance(held, list):
                held.remove(slot.item)
            else:
                setattr(slot.holder, slot.field, None)
        overlaid = added = 0
        removed = len(removals)
        for coll in OWNED_COLLECTIONS:
            current = currents[coll]
            base = _keyed(baseline.get(coll, {}))
            for oid, obj in current.items():
                if oid in duplicates:
                    continue
                if oid in base:
                    slot = index.get((coll, oid))
                    if slot is not None and apply_mapper(coll, slot.binding, obj, base[oid]):
                        overlaid += 1
                    continue
                self._add(coll, obj, skeleton)
                added += 1
        logger.info("Overlay: {} overlaid, {} added, {} removed", overlaid, added, removed)
        return OverlayStats(overlaid, added, removed)

    def _add(self, coll: str, obj: Any, skeleton: Any) -> None:
        mod = binding_module(self.target_version())
        catalogue = ensure(skeleton, "class_catalogue")
        if coll == "materials":
            cls = mod.Aluminium if obj.material_type == "aluminium" else mod.Steel
            binding = new_binding(cls, id=obj.id)
            apply_mapper(coll, binding, obj, None)
            mats = ensure(catalogue, "material_catalogue")
            getattr(mats, "aluminium" if cls is mod.Aluminium else "steel").append(binding)
            return
        if coll == "sections":
            attr = section_choice_attr(obj.section_type)
            if attr is None:
                raise ConversionError(
                    f"section {obj.id!r}: cannot create a BarSection of type {obj.section_type!r}")
            binding = new_binding(mod.BarSection, id=obj.id)
            shape_cls = hint_members(type_hints(mod.BarSection)[attr])[0]
            setattr(binding, attr, new_binding(shape_cls))
            apply_mapper(coll, binding, obj, None)
            xsections = catalogue.xsection_catalogue
            if xsections is None:
                xsections = new_binding(mod.XsectionCatalogue, id="xsection_catalogue",
                                        name="XsectionCatalogue")
                catalogue.xsection_catalogue = xsections
            xsections.bar_section.append(binding)
            return
        raise ConversionError(
            f"{coll} {obj.id!r} exists only in the IR; structural parts cannot be created "
            "(their geometry is not owned by the serializer)")
