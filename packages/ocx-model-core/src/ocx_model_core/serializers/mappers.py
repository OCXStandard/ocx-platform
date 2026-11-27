"""Per-IR-type field tables: which binding field each owned IR field writes.

A mapper writes an owned field only when the IR value differs from the
baseline (the IR as built); for additions the baseline is ``None`` and every
non-``None`` owned field is written.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ocx_model_core.serializers.fields import ensure, set_field, set_ref

Writer = Callable[[Any, Any, Any], None]  # (binding, ir_obj, value)


def _attr(name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_field(b, name, v)
    return write


def _function_type(b: Any, o: Any, v: Any) -> None:
    # An inherited functionType is the panel's; the part element carries none.
    if not o.function_type_inherited:
        set_field(b, "function_type", v)


def _on(child: str, name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_field(ensure(b, child), name, v)
    return write


def _ref(name: str) -> Writer:
    def write(b: Any, _o: Any, v: Any) -> None:
        set_ref(b, name, v)
    return write


def _if_field(name: str, writer: Writer) -> Writer:
    """Write only when the binding class has *name* (Steel vs Aluminium)."""
    def write(b: Any, o: Any, v: Any) -> None:
        if hasattr(b, name):
            writer(b, o, v)
    return write


_PART_COMMON: tuple[tuple[str, Writer], ...] = (
    ("name", _attr("name")),
    ("guidref", _attr("guidref")),
    ("function_type", _function_type),
    ("mass_properties", _attr("mass_properties")),
)
_PLATE_LIKE = _PART_COMMON + (
    ("material_ref", _ref("plate_material")),
    ("thickness", _on("plate_material", "thickness")),
    ("renewal_thickness", _on("plate_material", "renewal_thickness")),
    ("voluntary_thickness_addition", _on("plate_material", "voluntary_thickness_addition")),
    ("offset", _attr("offset")),
)
_SECTION_SCANTLINGS = tuple(
    (n, _on("section_ref", n)) for n in (
        "web_renewal_thickness", "flange_renewal_thickness",
        "voluntary_web_thickness_addition", "voluntary_flange_thickness_addition"))
_LINEAR = _PART_COMMON + (
    ("material_ref", _ref("material_ref")),
    ("section_ref", _ref("section_ref")),
) + _SECTION_SCANTLINGS

_MATERIAL_FIELDS = (
    "name", "guidref", "density", "youngs_modulus", "poisson_ratio", "grade",
    "yield_stress", "ultimate_stress", "unwelded_yield_strength", "welded_yield_strength",
    "unwelded_tensile_strength", "welded_tensile_strength", "alloy_designation")

FIELD_MAPS: dict[str, tuple[tuple[str, Writer], ...]] = {
    "plates": _PLATE_LIKE + (("net_area", _attr("net_area")),),
    "brackets": _PLATE_LIKE,
    "stiffeners": _LINEAR + (("orientation_rule", _attr("orientation_rule")),),
    "pillars": _LINEAR,
    "edge_reinforcements": _LINEAR + (("orientation_rule", _attr("orientation_rule")),),
    "panels": (("name", _attr("name")), ("guidref", _attr("guidref")),
               ("function_type", _attr("function_type"))),
    "materials": tuple((n, _if_field(n, _attr(n))) for n in _MATERIAL_FIELDS) + (
        ("thermal_expansion", _attr("thermal_expansion_coefficient")),),
    "sections": (("name", _attr("name")), ("guidref", _attr("guidref")),
                 ("catalogue_reference", _attr("catalogue_reference"))),
}

# IrSection base fields; every other IrSection field is a bar dimension.
_SECTION_BASE = frozenset({"id", "name", "guidref", "section_type", "catalogue_reference"})


def section_choice_attr(section_type: str | None) -> str | None:
    """IR ``section_type`` ("LBarOF") → BarSection choice field ("lbar_of")."""
    from ocx_model_core.builders.v3_builder import _BAR_SECTION_CHOICE_ATTRS
    if not section_type:
        return None
    key = section_type.lower()
    return next((a for a in _BAR_SECTION_CHOICE_ATTRS if a.replace("_", "") == key), None)


def _section_dimensions(b: Any, ir: Any, base: Any) -> int:
    attr = section_choice_attr(ir.section_type)
    shape = getattr(b, attr, None) if attr else None
    if shape is None:
        return 0
    n = 0
    for name, value in vars(ir).items():
        if name in _SECTION_BASE or not hasattr(shape, name):
            continue
        if base is not None and getattr(base, name, None) == value:
            continue
        if base is None and value is None:
            continue
        set_field(shape, name, value)
        n += 1
    return n


def apply_mapper(collection: str, binding: Any, ir: Any, base: Any) -> int:
    """Write the owned fields of *ir* that differ from *base*; return the count."""
    n = 0
    for attr, write in FIELD_MAPS[collection]:
        value = getattr(ir, attr, None)
        if base is not None and getattr(base, attr, None) == value:
            continue
        if base is None and value is None:
            continue
        write(binding, ir, value)
        n += 1
    if collection == "sections":
        n += _section_dimensions(binding, ir, base)
    return n
