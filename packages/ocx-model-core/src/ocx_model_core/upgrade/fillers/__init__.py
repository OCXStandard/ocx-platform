"""Converter fill plugins: supply new required target values.

When the target schema requires a field the source cannot carry, the
upgrade engine offers it to every *filler* whose ``targets`` name a class
in the target class's MRO (e.g. ``"BulbFlatT"``); only fields still
missing are filled, and anything a filler leaves out (or raises on) gets
the neutral placeholder, reported as ``synthesized``.

Writing a filler::

    from ocx_model_core.upgrade import FillContext, FillResult

    class MyFiller:
        name = "my-filler"                 # unique; used by --no-fill
        targets = ("BulbFlatT",)           # target binding class names

        def fill(self, ctx: FillContext) -> FillResult:
            res = FillResult()
            if "bulb_angle" in ctx.missing:
                unit = ctx.units.angle_unit()
                res.values["bulb_angle"] = ctx.quantity("bulb_angle", 0.5, unit)
                res.notes["bulb_angle"] = "why this value"
            return res

Register it in your package's ``pyproject.toml``::

    [project.entry-points."ocx_model_core.fillers"]
    my-filler = "my_pkg.fillers:MyFiller"

The entry point may name an instance or a zero-argument factory/class.
Read inputs from ``ctx.values`` (target bindings already converted), and
convert their units with ``ctx.units.to_si``/``from_si``. Built-in
fillers load first, and a duplicate name is ignored. Disable fillers with
``open_conversion(..., disable_fillers={"name"})`` or
``validator convert --no-fill name`` (``all`` disables every filler).
"""
from ocx_model_core.upgrade.fillers.api import FillContext, FilledField, Filler, FillResult
from ocx_model_core.upgrade.fillers.registry import (
    ENTRY_POINT_GROUP,
    available_fillers,
    load_fillers,
)
from ocx_model_core.upgrade.fillers.units import UnitHelper

__all__ = ["ENTRY_POINT_GROUP", "FillContext", "FillResult", "FilledField", "Filler",
           "UnitHelper", "available_fillers", "load_fillers"]
