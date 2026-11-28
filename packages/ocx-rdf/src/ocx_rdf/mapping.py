"""Declarative IR → RDF mapping table. Data only; the engine interprets it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from rdflib import RDFS, URIRef

from ocx_rdf.namespaces import OCXO


class V(Enum):
    """How an IR field value becomes a triple object."""

    LITERAL = "literal"  # str / bool / int / float
    QUANTITY = "quantity"  # Quantity → xsd:decimal in SI
    REF = "ref"  # Ref, IrLimitedByRef, XML id, or a list of those → part IRI
    CONCEPT = "concept"  # enumeration string → concept IRI


@dataclass(frozen=True)
class FieldMap:
    field: str  # IR attribute; dots walk into nested objects
    prop: URIRef
    kind: V
    scheme: str | None = None  # CONCEPT only: "function" | "tightness"
    ref_types: frozenset[str] | None = None  # REF only: keep these IrLimitedByRef types


@dataclass(frozen=True)
class KindMap:
    kind: str
    collection: str  # IrVessel attribute holding {xml id: object}
    cls: URIRef
    fields: tuple[FieldMap, ...]
    class_field: str | None = None  # IR attribute selecting a more specific class
    classes: Mapping[str, URIRef] = field(default_factory=dict)
    vessel_child: bool = False  # always owned by the vessel; the IR has no ParentRef

    def class_for(self, obj: Any) -> URIRef:
        if self.class_field is None:
            return self.cls
        return self.classes.get(getattr(obj, self.class_field, None) or "", self.cls)


def _lit(name: str, prop: URIRef) -> FieldMap:
    return FieldMap(name, prop, V.LITERAL)


def _qty(name: str, prop: URIRef) -> FieldMap:
    return FieldMap(name, prop, V.QUANTITY)


def _ref(name: str, prop: URIRef, ref_types: frozenset[str] | None = None) -> FieldMap:
    return FieldMap(name, prop, V.REF, ref_types=ref_types)


_LABEL = _lit("name", RDFS.label)
_FUNCTION = FieldMap("function_type", OCXO.functionType, V.CONCEPT, scheme="function")
_MATERIAL = _ref("material_ref", OCXO.hasMaterial)
_SECTION = _ref("section_ref", OCXO.hasSection)
_DRY_WEIGHT = _qty("mass_properties.moulded_dry_weight", OCXO.dryWeight)

# LimitedBy entries that point at mapped objects; geometry limits stay in the OCX file.
_PART_LIMITS = frozenset(
    {"PanelRef", "StiffenerRef", "SeamRef", "EdgeReinforcementRef", "GridRef"}
)

SECTION_TYPES: tuple[str, ...] = (
    "RectangularTube", "OctagonBar", "SquareBar", "BulbFlat", "FlatBar", "HalfRoundBar",
    "HexagonBar", "RoundBar", "UBar", "IBar", "LBarOF", "ZBar", "LBarOW", "LBar", "TBar",
    "Tube",
)  # fmt: skip

MAPPING: tuple[KindMap, ...] = (
    KindMap(
        "panel",
        "panels",
        OCXO.Panel,
        (
            _LABEL,
            _FUNCTION,
            FieldMap("tightness", OCXO.tightness, V.CONCEPT, scheme="tightness"),
            _ref("plate_ids", OCXO.composedOf),
            _ref("bracket_ids", OCXO.composedOf),
            _ref("pillar_ids", OCXO.composedOf),
            _ref("edge_reinforcement_ids", OCXO.composedOf),
            _ref("seam_ids", OCXO.composedOf),
            _ref("stiffener_ids", OCXO.stiffenedBy),
            _ref("limited_by", OCXO.limitedBy, _PART_LIMITS),
            _DRY_WEIGHT,
        ),
        vessel_child=True,
    ),
    KindMap(
        "plate",
        "plates",
        OCXO.Plate,
        (_LABEL, _FUNCTION, _MATERIAL, _qty("thickness", OCXO.thickness), _DRY_WEIGHT),
    ),
    KindMap(
        "stiffener",
        "stiffeners",
        OCXO.Stiffener,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap(
        "bracket",
        "brackets",
        OCXO.Bracket,
        (_LABEL, _FUNCTION, _MATERIAL, _qty("thickness", OCXO.thickness), _DRY_WEIGHT),
    ),
    KindMap(
        "pillar",
        "pillars",
        OCXO.Pillar,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap(
        "edge_reinforcement",
        "edge_reinforcements",
        OCXO.EdgeReinforcement,
        (_LABEL, _FUNCTION, _MATERIAL, _SECTION, _DRY_WEIGHT),
    ),
    KindMap("seam", "seams", OCXO.Seam, (_LABEL,)),
    KindMap(
        "compartment",
        "compartments",
        OCXO.Compartment,
        # Faces are not mapped: a face ref identifies the face itself, not a bounding panel.
        (_LABEL, _lit("compartment_purpose", OCXO.compartmentPurpose)),
    ),
    KindMap("physical_space", "physical_spaces", OCXO.PhysicalSpace, (_LABEL,)),
    KindMap(
        "material",
        "materials",
        OCXO.Material,
        (
            _LABEL,
            _lit("grade", OCXO.grade),
            _qty("density", OCXO.density),
            _qty("yield_stress", OCXO.yieldStress),
            _qty("ultimate_stress", OCXO.ultimateStress),
            _qty("youngs_modulus", OCXO.youngsModulus),
            _qty("poisson_ratio", OCXO.poissonRatio),
        ),
        class_field="material_type",
        classes={"steel": OCXO.Steel, "aluminium": OCXO.Aluminium},
    ),
    KindMap(
        "section",
        "sections",
        OCXO.CrossSection,
        (
            _LABEL,
            _qty("height", OCXO.sectionHeight),
            _qty("width", OCXO.sectionWidth),
            _qty("thickness", OCXO.wallThickness),
            _qty("web_thickness", OCXO.webThickness),
            _qty("flange_thickness", OCXO.flangeThickness),
            _qty("flange_width", OCXO.flangeWidth),
            _qty("diameter", OCXO.diameter),
            _qty("overshoot", OCXO.overshoot),
            _qty("leg_length", OCXO.legLength),
            _qty("leg_thickness", OCXO.legThickness),
        ),
        class_field="section_type",
        classes={name: OCXO[name] for name in SECTION_TYPES},
    ),
    KindMap(
        "ref_plane",
        "ref_planes",
        OCXO.RefPlane,
        (_LABEL, _qty("location", OCXO.referenceLocation)),
    ),
)

# Terms the engine writes outside the table.
EXTRA_TERMS: frozenset[URIRef] = frozenset(
    {
        OCXO.Vessel,
        OCXO.partOfModel,
        OCXO.hasPart,
        OCXO.functionTypeInherited,
        OCXO.axis,
        OCXO.WaterTight,
        OCXO.GasTight,
        OCXO.NonTight,
        OCXO.Undefined,
    }
)


def all_terms() -> frozenset[URIRef]:
    """Every ocxo term the engineering graph can contain."""
    terms: set[URIRef] = set(EXTRA_TERMS)
    for km in MAPPING:
        terms.add(km.cls)
        terms.update(km.classes.values())
        terms.update(fm.prop for fm in km.fields)
    return frozenset(t for t in terms if str(t).startswith(str(OCXO)))
