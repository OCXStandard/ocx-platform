"""Per-source-version rule tables for upgrading OCX 3.x bindings to 3.2.0."""
from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ocx_model_core.exeptions import ConversionError

TARGET_VERSION = "3.2.0"

# Targets reached through TARGET_VERSION: target -> the version its hop starts from.
CHAINED_TARGETS: dict[str, str] = {"3.3.0rc1": TARGET_VERSION}

GUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_GUID_SEPARATORS = re.compile(r"[\s{}()\-]")


def canonical_guid(value: str) -> str | None:
    """*value* as an 8-4-4-4-12 GUID, or ``None`` when it is not a GUID.

    Up to 3.1.0 a GUIDRef is 32 hex digits with arbitrary spacing
    characters (e.g. ``{BA3A77C2-...}``); 3.2.0 only accepts the bare
    8-4-4-4-12 form. The hex digits (and their case) are kept unchanged.
    """
    digits = _GUID_SEPARATORS.sub("", value)
    if len(digits) != 32 or not re.fullmatch(r"[0-9a-fA-F]{32}", digits):
        return None
    return f"{digits[:8]}-{digits[8:12]}-{digits[12:16]}-{digits[16:20]}-{digits[20:]}"


@dataclass(frozen=True)
class Drop:
    """A source field with no 3.2.0 home; dropped silently when *silent_if* holds."""
    reason: str
    silent_if: Callable[[Any], bool] | None = None


@dataclass(frozen=True)
class RuleSet:
    """Rename, drop and fill rules, keyed ``(binding class name | None, field)``.

    Keys are matched along the source class MRO, so a key on a base type
    (``ReferenceBaseT``) covers every subclass. *fills* are keyed on the
    target class and give the exact value of a required target field the
    source cannot carry.
    """
    source_version: str
    field_renames: Mapping[tuple[str | None, str], str]
    drops: Mapping[tuple[str, str], Drop] = field(default_factory=dict)
    fills: Mapping[tuple[str, str], Any] = field(default_factory=dict)


def _half_of_width(obj: Any) -> bool:
    h, w = getattr(obj, "height", None), getattr(obj, "width", None)
    return (h is not None and w is not None and h.unit == w.unit
            and abs(h.numericvalue - w.numericvalue / 2) < 1e-9)


_COMMON_RENAMES = {
    (None, "physical_properties"): "mass_properties",
    ("PhysicalPropertiesT", "dry_weight"): "moulded_dry_weight",
    ("PhysicalPropertiesT", "center_of_gravity"): "moulded_center_of_gravity",
    ("MaterialCatalogueT", "material"): "steel",
    ("Plane3DT", "origin"): "point_on_surface",
    ("UnboundedGeometryT", "grid_ref"): "unbounded_grid_ref",
    ("UnboundedGeometryT", "surface_ref"): "unbounded_surface_ref",
    ("OccurrenceT", "stiffener_ref"): "str_stiffener_ref",
    ("OccurrenceT", "seam_ref"): "str_seam_ref",
    ("OccurrenceT", "edge_reinforcement_ref"): "str_edge_reinforcement_ref",
    ("RoundBarT", "height"): "diameter",
    ("SuperEllipticalT", "width"): "major_diameter",
    ("SuperEllipticalT", "height"): "minor_diameter",
}
_V30X_RENAMES = {
    ("OccurrenceT", "hole_ref"): "hole_contour_ref",
    ("HalfRoundBarT", "width"): "diameter",
}
_GONE = "attribute removed in 3.2.0"
_HALF_ROUND = Drop("HalfRoundBar Height removed in 3.2.0 (Diameter = Width)", _half_of_width)

RULESETS: dict[str, RuleSet] = {
    "3.0.0": RuleSet("3.0.0", {**_COMMON_RENAMES, **_V30X_RENAMES}, {
        ("ReferenceBaseT", "name"): Drop("ref name " + _GONE),
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "position"): Drop("element removed in 3.2.0"),
        ("HalfRoundBarT", "height"): _HALF_ROUND,
    }),
    "3.0.1": RuleSet("3.0.1", {**_COMMON_RENAMES, **_V30X_RENAMES}, {
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "position"): Drop("element removed in 3.2.0"),
        ("HalfRoundBarT", "height"): _HALF_ROUND,
    }),
    "3.1.0": RuleSet("3.1.0", {
        **_COMMON_RENAMES, ("PlateCutByT", "outer_contour"): "inner_contour",
    }, {
        ("ReferenceBaseT", "guidref"): Drop("ref GUIDRef " + _GONE),
        ("WebStiffenerRef", "contour_bounds"): Drop("element removed in 3.2.0"),
    }),
}

# Values without a target type hint (root elements) are retyped by name.
CLASS_RENAMES = {
    "Material": "Steel",
    "PhysicalProperties": "MassProperties",
    "DryWeight": "MouldedDryWeight",
    "CenterOfGravity": "MouldedCenterOfGravity",
}

# enum class name -> source value -> (target value | None, exact)
ENUM_MAPS: dict[str, dict[str, tuple[str | None, bool]]] = {
    "CompartmentPurposeValue": {
        "Cargo": ("cargo_compartment", True),
        "Ballast": ("ballast_tank", True),
        "Machinery": ("machinery_compartment", True),
        "Void": ("void", True),
        "Passageway": ("passageway", True),
        "Access": ("access_trunk", True),
        "Freshwater": ("tank", False),
        "Fuel": ("tank", False),
        "Lube": ("tank", False),
        "Other": ("user_defined", False),
        "Miscellaneous": ("user_defined", False),
    },
    "GradeValue": {
        "A": ("A", True), "B": ("B", True), "D": ("D", True),
        # 3.2.0 has no strength/toughness levels: approximated and reported.
        "A32": ("AH", False), "A36": ("AH", False), "A40": ("AH", False),
        "D32": ("DH", False), "D36": ("DH", False), "D40": ("DH", False),
        "E32": ("EH", False), "E36": ("EH", False), "E40": ("EH", False),
        "F32": ("EH", False), "F36": ("EH", False), "F40": ("EH", False),
        "C": ("B", False),
    },
}

# Fields the 3.2.0 XSD requires but xsdata declares optional.
REQUIRED_FILL = frozenset({
    ("BoundedRefT", "contour_bounds"),
    ("BoundedRefT", "offset"),
    ("BoundedRefT", "offset_direction"),
    ("SurfaceT", "point_on_surface"),
    ("SurfaceT", "normal"),
})

# Containers the source schema allows empty but 3.2.0 requires content in;
# an empty one carries no data and is omitted (its parent slot is optional).
OMIT_IF_EMPTY = frozenset({"ReferenceSurfacesT"})


# 3.2.0 -> 3.3.0rc1 is additive except for the bracket cope: the single,
# unplaced 3.2.0 FeatureCope sits at the bracket origin, i.e. corner C1, and
# becomes a BracketCope there (FeatureCope is deprecated on brackets in 3.3).
# Scalar 3.2.0 fields that are lists in 3.3.0rc1 (Bracket PlateMaterial/
# Offset/OuterContour/..., EndCut FeatureCope) are wrapped by the engine.
HOP_RULESETS: dict[tuple[str, str], RuleSet] = {
    ("3.2.0", "3.3.0rc1"): RuleSet(
        "3.2.0", {("BracketParametersT", "feature_cope"): "bracket_cope"},
        fills={("BracketCopeT", "corner"): 1}),
}


def ruleset(source_version: str, target_version: str = TARGET_VERSION) -> RuleSet:
    """Rules of the single hop *source_version* -> *target_version*."""
    if target_version in CHAINED_TARGETS:
        try:
            return HOP_RULESETS[(source_version, target_version)]
        except KeyError:
            raise ConversionError(
                f"unsupported source version {source_version!r} "
                f"for target {target_version!r}") from None
    if target_version != TARGET_VERSION:
        raise ConversionError(f"unsupported target version {target_version!r}")
    try:
        return RULESETS[source_version]
    except KeyError:
        raise ConversionError(f"unsupported source version {source_version!r}") from None
