"""Filler discovery: built-ins, then the ``ocx_model_core.fillers`` entry points."""
from __future__ import annotations

from collections.abc import Collection, Iterator
from importlib.metadata import entry_points
from typing import Any

from loguru import logger

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.upgrade.fillers.api import Filler

ENTRY_POINT_GROUP = "ocx_model_core.fillers"


def _builtin() -> list[Filler]:
    from ocx_model_core.upgrade.fillers.hp_bulb_flat import HpBulbFlatFiller
    from ocx_model_core.upgrade.fillers.point_on_surface import PointOnSurfaceFiller
    return [HpBulbFlatFiller(), PointOnSurfaceFiller()]


def _is_filler(obj: Any) -> bool:
    return (isinstance(getattr(obj, "name", None), str)
            and isinstance(getattr(obj, "targets", None), tuple)
            and callable(getattr(obj, "fill", None)))


def _plugins() -> Iterator[Filler]:
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        try:
            obj = ep.load()
            if isinstance(obj, type) or (callable(obj) and not _is_filler(obj)):
                obj = obj()
        except Exception as exc:  # a broken plugin never breaks conversion
            logger.warning("Cannot load filler entry point {!r}: {}", ep.name, exc)
            continue
        if not _is_filler(obj):
            logger.warning("Entry point {!r} is not a filler (needs name, targets, fill)",
                           ep.name)
            continue
        yield obj


def available_fillers() -> list[Filler]:
    """All discovered fillers, built-ins first; a duplicate name keeps the first."""
    out: dict[str, Filler] = {}
    for filler in [*_builtin(), *_plugins()]:
        if filler.name in out:
            logger.warning("Duplicate filler name {!r} ignored", filler.name)
            continue
        out[filler.name] = filler
    return list(out.values())


def load_fillers(disabled: Collection[str] = ()) -> list[Filler]:
    """Discovered fillers minus *disabled* names (``"all"`` disables every filler).

    An unknown name in *disabled* raises :class:`ConversionError`.
    """
    fillers = available_fillers()
    names = [f.name for f in fillers]
    unknown = sorted(set(disabled) - set(names) - {"all"})
    if unknown:
        raise ConversionError(
            f"unknown filler {', '.join(map(repr, unknown))}; "
            f"available: {', '.join(names) or 'none'}")
    if "all" in disabled:
        return []
    return [f for f in fillers if f.name not in disabled]
