"""Build target-binding values from IR values (used by the mappers)."""
from __future__ import annotations

import dataclasses
import enum
import typing
from functools import cache
from typing import Any

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import IrCog, IrMassProperties, Quantity, Ref
from ocx_model_core.upgrade.engine import _is_list, hint_members


@cache
def type_hints(cls: type) -> dict[str, Any]:
    return typing.get_type_hints(cls)


def new_binding(cls: type, **kw: Any) -> Any:
    """Instantiate *cls*, passing ``None`` for init fields without a default."""
    for f in dataclasses.fields(cls):
        if (f.init and f.name not in kw and f.default is dataclasses.MISSING
                and f.default_factory is dataclasses.MISSING):
            kw[f.name] = None
    return cls(**kw)


def _target(hint: Any) -> Any:
    members = hint_members(hint)
    if not members:
        raise ConversionError(f"no target type in {hint!r}")
    return members[0]


def to_binding(value: Any, hint: Any) -> Any:
    """Convert an IR value to the binding type of *hint*."""
    if value is None:
        return None
    cls = _target(hint)
    if isinstance(value, Quantity):
        return new_binding(cls, numericvalue=value.value, unit=value.unit)
    if isinstance(value, IrCog):
        return new_binding(cls, coordinates=[value.x, value.y, value.z], unit=value.unit)
    if isinstance(value, IrMassProperties):
        th = type_hints(cls)
        return new_binding(cls, **{
            "moulded_dry_weight": to_binding(value.moulded_dry_weight, th["moulded_dry_weight"]),
            "moulded_center_of_gravity": to_binding(
                value.moulded_cog, th["moulded_center_of_gravity"]),
            "physical_dry_weight": to_binding(value.physical_dry_weight, th["physical_dry_weight"]),
            "physical_center_of_gravity": to_binding(
                value.physical_cog, th["physical_center_of_gravity"]),
        })
    if isinstance(cls, type) and issubclass(cls, enum.Enum):
        return cls(value)
    return value


def _first(obj: Any, name: str) -> Any:
    """``obj.name``, or its first item when the field is a list."""
    current = getattr(obj, name)
    if isinstance(current, list):
        return current[0] if current else None
    return current


def _store(obj: Any, name: str, value: Any) -> None:
    """``obj.name = value``, wrapped into a one-item list for list fields."""
    if _is_list(type_hints(type(obj))[name]):
        value = [] if value is None else [value]
    setattr(obj, name, value)


def set_field(obj: Any, name: str, value: Any) -> None:
    """``obj.name = value`` converted to the field's binding type."""
    _store(obj, name, to_binding(value, type_hints(type(obj))[name]))


def set_ref(obj: Any, name: str, ref: Ref | None) -> None:
    """Set the ``localRef``/``GUIDRef`` of the ref element ``obj.name``.

    The ref element is often also a container (e.g. ``PlateMaterial`` holds the
    thickness), so a ``None`` ref only clears ``local_ref``/``guidref`` of an
    existing element and never deletes it; XSD validation at write time reports
    the then-missing required ref. List fields (OCX 3.3 ``Bracket``) use their
    first item.
    """
    current = _first(obj, name)
    if ref is None:
        if current is not None:
            current.local_ref = None
            current.guidref = None
        return
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        _store(obj, name, current)
    current.local_ref = ref.local_ref
    current.guidref = ref.guidref


def ensure(obj: Any, name: str) -> Any:
    """``obj.name`` (its first item for list fields), created empty when absent."""
    current = _first(obj, name)
    if current is None:
        current = new_binding(_target(type_hints(type(obj))[name]))
        _store(obj, name, current)
    return current
