"""Filler plugin API: the contract between the upgrade engine and fillers."""
from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from ocx_model_core.upgrade.fillers.units import UnitHelper


def _member(hint: Any) -> type:
    args = [a for a in typing.get_args(hint) if a is not type(None)]
    return args[0] if args else hint


@dataclass(frozen=True)
class FillContext:
    """What a filler sees for one target object.

    ``values`` holds the target field values already built (target binding
    objects, renamed to target field names); ``missing`` the required
    target fields still without a value.
    """
    source: Any
    values: Mapping[str, Any]
    missing: tuple[str, ...]
    target_cls: type
    path: str
    owner_id: str | None
    source_version: str
    target_version: str
    units: UnitHelper

    def quantity(self, field_name: str, value: float, unit: str) -> Any:
        """A target binding for *field_name* with ``numericvalue``/``unit`` set."""
        cls = _member(typing.get_type_hints(self.target_cls)[field_name])
        return cls(numericvalue=value, unit=unit)


@dataclass
class FillResult:
    """Values (target field → target binding value), notes and warnings."""
    values: dict[str, Any] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FilledField:
    """A target-required value supplied by a filler."""
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str
    value: str
    filler: str
    note: str
    warnings: tuple[str, ...] = ()


@runtime_checkable
class Filler(Protocol):
    """A plugin that supplies missing required target values."""
    name: str
    targets: tuple[str, ...]

    def fill(self, ctx: FillContext) -> FillResult: ...
