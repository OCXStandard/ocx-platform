"""Engineering graph produced by the mapping table."""

from __future__ import annotations

import pytest
from ocx_model_core.model.ir import (
    IrAngleSection,
    IrBulbFlatSection,
    IrLimitedByRef,
    IrLSectionOvershootFlange,
    IrMaterial,
    IrTSection,
    IrTubeSection,
    ParentKind,
    ParentRef,
    Quantity,
    Ref,
)
from ocx_rdf.engine import build_engineering_graph, iter_objects
from ocx_rdf.iris import IriPolicy
from ocx_rdf.mapping import MAPPING, all_terms
from ocx_rdf.namespaces import OCXF, OCXO
from rdflib import RDF, RDFS, BNode, Graph, Literal, URIRef

from tests.rdf_fixtures import MODEL, PANEL_UUID, PLATE_UUID, dec, make_rdf_vessel

M = URIRef(MODEL)
PANEL = URIRef(f"urn:uuid:{PANEL_UUID}")
PLATE = URIRef(f"urn:uuid:{PLATE_UUID}")
STIFFENER = URIRef(f"{MODEL}/id/ST1")
SEAM = URIRef(f"{MODEL}/id/SE1")
MATERIAL = URIRef(f"{MODEL}/id/G-MAT-1")
SECTION = URIRef(f"{MODEL}/id/S1")
COMPARTMENT = URIRef(f"{MODEL}/id/G-COMP-1")
REF_PLANE = URIRef(f"{MODEL}/id/FR10")
# Warnings name the integrity part ID: the GUID as the IR stores it, else the XML id.
PLATE_ID = PLATE_UUID.upper()
PANEL_ID = PANEL_UUID


def _build(vessel=None):
    vessel = vessel or make_rdf_vessel()
    graph, warnings = Graph(), []
    build_engineering_graph(graph, vessel, IriPolicy.for_vessel(vessel), warnings.append)
    return graph, warnings


def test_vessel_and_part_typing():
    g, _ = _build()
    assert (M, RDF.type, OCXO.Vessel) in g
    assert (M, RDFS.label, Literal("Test vessel")) in g
    assert (PANEL, RDF.type, OCXO.Panel) in g
    assert (PLATE, RDF.type, OCXO.Plate) in g
    assert (STIFFENER, RDF.type, OCXO.Stiffener) in g
    assert (SEAM, RDF.type, OCXO.Seam) in g
    assert (COMPARTMENT, RDF.type, OCXO.Compartment) in g
    assert (MATERIAL, RDF.type, OCXO.Material) in g
    assert (SECTION, RDF.type, OCXO.FlatBar) in g
    assert (PLATE, OCXO.partOfModel, M) in g


def test_panel_topology_and_concepts():
    g, _ = _build()
    assert (PANEL, OCXO.composedOf, PLATE) in g
    assert (PANEL, OCXO.composedOf, SEAM) in g
    assert (PANEL, OCXO.stiffenedBy, STIFFENER) in g
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER}
    assert (PANEL, OCXO.functionType, OCXF.DECK_Cargo_deck) in g
    assert (PANEL, OCXO.tightness, OCXO.WaterTight) in g
    assert (COMPARTMENT, OCXO.compartmentPurpose, Literal("Ballast")) in g


def test_compartment_faces_are_not_mapped():
    g, warnings = _build()  # the fixture face ref happens to match the panel
    assert (None, OCXO.boundedBy, None) not in g
    assert warnings == []

    vessel = make_rdf_vessel()
    vessel.compartments["C1"].face_refs = [Ref("CF1", "some-face-guid")]  # as the builder writes
    g, warnings = _build(vessel)
    assert (None, OCXO.boundedBy, None) not in g
    assert warnings == []
    assert OCXO.boundedBy not in all_terms()


def test_plate_and_stiffener_properties():
    g, _ = _build()
    assert (PLATE, RDFS.label, Literal("Deck plate")) in g
    assert (PLATE, OCXO.hasMaterial, MATERIAL) in g
    assert (PLATE, OCXO.thickness, dec("0.012000")) in g
    assert (PLATE, OCXO.dryWeight, dec("1500.000")) in g
    assert (PLATE, OCXO.functionTypeInherited, Literal(True)) in g
    assert (PANEL, OCXO.functionTypeInherited, None) not in g
    assert (PANEL, OCXO.dryWeight, dec("1800.000")) in g
    assert (STIFFENER, OCXO.hasMaterial, MATERIAL) in g
    assert (STIFFENER, OCXO.hasSection, SECTION) in g


def test_catalogue_and_ref_plane_properties():
    g, _ = _build()
    assert (MATERIAL, OCXO.grade, Literal("AH36")) in g
    assert (MATERIAL, OCXO.density, dec("7850.000")) in g
    assert (MATERIAL, OCXO.yieldStress, dec("355000000")) in g
    assert (SECTION, OCXO.sectionHeight, dec("0.200000")) in g
    assert (SECTION, OCXO.sectionWidth, dec("0.012000")) in g
    assert (REF_PLANE, RDF.type, OCXO.RefPlane) in g
    assert (REF_PLANE, OCXO.referenceLocation, dec("8.000000")) in g
    assert (REF_PLANE, OCXO.axis, Literal("X")) in g


def test_steel_material_class_and_unit_independence():
    vessel = make_rdf_vessel()
    vessel.materials["M1"].material_type = "steel"
    vessel.plates["PL1"].thickness = Quantity(0.012, "Um")
    g, _ = _build(vessel)
    assert (MATERIAL, RDF.type, OCXO.Steel) in g
    assert (PLATE, OCXO.thickness, dec("0.012000")) in g


def test_unresolved_reference_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.stiffeners["ST1"].section_ref = Ref("NOPE")
    g, warnings = _build(vessel)
    assert (STIFFENER, OCXO.hasSection, None) not in g
    assert warnings == ["unresolved reference 'NOPE' on stiffener ST1"]


@pytest.mark.parametrize("local_ref", ["NOPE", ""])
def test_reference_falls_back_to_the_guid(local_ref):
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].material_ref = Ref(local_ref, "G-MAT-1")
    g, warnings = _build(vessel)
    assert (PLATE, OCXO.hasMaterial, MATERIAL) in g
    assert warnings == []


def test_guid_aliased_catalogue_entry_is_visited_once():
    vessel = make_rdf_vessel()
    vessel.sections["G-ALIAS"] = vessel.sections["S1"]  # the builder also keys sections by GUID
    vessel.sections["S1"].height = Quantity(1.0, "Ubad")
    g, warnings = _build(vessel)
    assert warnings == ["unknown unit 'Ubad' on section S1"]
    assert (SECTION, OCXO.sectionWidth, dec("0.012000")) in g
    sections = next(km for km in MAPPING if km.kind == "section")
    assert list(iter_objects(vessel, sections)) == [vessel.sections["S1"]]


def test_unknown_unit_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].thickness = Quantity(12.0, "Ufurlong")
    g, warnings = _build(vessel)
    assert (PLATE, OCXO.thickness, None) not in g
    assert warnings == [f"unknown unit 'Ufurlong' on plate {PLATE_ID}"]


def test_warning_names_the_part_id_that_the_subject_iri_is_built_from():
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].material_ref = Ref("NOPE")
    vessel.materials["M1"].density = Quantity(1.0, "Ubad")
    g, warnings = _build(vessel)
    assert sorted(warnings) == [
        "unknown unit 'Ubad' on material G-MAT-1",
        f"unresolved reference 'NOPE' on plate {PLATE_ID}",
    ]
    assert not any("PL1" in w or "M1 " in w for w in warnings)
    assert PLATE == URIRef(f"urn:uuid:{PLATE_ID.lower()}")
    assert (PLATE, RDF.type, OCXO.Plate) in g


def test_unknown_concepts_warn():
    vessel = make_rdf_vessel()
    vessel.panels["P1"].function_type = "MADE UP: Thing"
    vessel.panels["P1"].tightness = "Leaky"
    g, warnings = _build(vessel)
    assert (PANEL, OCXO.functionType, OCXF.MADE_UP_Thing) in g
    assert (PANEL, OCXO.tightness, None) not in g
    assert sorted(warnings) == [
        f"function type 'MADE UP: Thing' is not in the ocxf vocabulary on panel {PANEL_ID}",
        f"unknown tightness 'Leaky' on panel {PANEL_ID}",
    ]


@pytest.mark.parametrize("ref_type", ["SurfaceRef", "EdgeCurveRef", "FreeEdgeCurve3D"])
def test_geometry_limits_are_skipped_silently(ref_type):
    vessel = make_rdf_vessel()
    vessel.panels["P1"].limited_by.append(IrLimitedByRef(ref_type, "GEOM1"))
    g, warnings = _build(vessel)
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER}
    assert warnings == []


def test_grid_limit_resolves_to_the_ref_plane():
    vessel = make_rdf_vessel()
    vessel.panels["P1"].limited_by.append(IrLimitedByRef("GridRef", "FR10"))
    g, warnings = _build(vessel)
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER, REF_PLANE}
    assert warnings == []


def test_unresolved_part_limit_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.panels["P1"].limited_by.append(IrLimitedByRef("PanelRef", "NOPE"))
    g, warnings = _build(vessel)
    assert set(g.objects(PANEL, OCXO.limitedBy)) == {SEAM, STIFFENER}
    assert warnings == [f"unresolved reference 'NOPE' on panel {PANEL_ID}"]


def test_has_part_only_for_parts_owned_by_the_vessel():
    g, _ = _build()  # the plate and the stiffener belong to the panel
    assert set(g.subject_objects(OCXO.hasPart)) == {(M, PANEL)}

    vessel = make_rdf_vessel()
    vessel.stiffeners["ST1"].parent_ref = ParentRef(ParentKind.VESSEL, "V1")
    g, _ = _build(vessel)
    assert set(g.subject_objects(OCXO.hasPart)) == {(M, PANEL), (M, STIFFENER)}


def test_only_the_panel_kind_is_a_vessel_child_by_definition():
    assert [km.kind for km in MAPPING if km.vessel_child] == ["panel"]


def test_inherited_function_type():
    vessel = make_rdf_vessel()
    vessel.stiffeners["ST1"].function_type_inherited = True  # flag without a function type
    g, warnings = _build(vessel)
    assert (PLATE, OCXO.functionType, OCXF.DECK_Cargo_deck) in g
    assert (PLATE, OCXO.functionTypeInherited, Literal(True)) in g
    assert (STIFFENER, OCXO.functionType, None) not in g
    assert (STIFFENER, OCXO.functionTypeInherited, None) not in g
    assert warnings == []


def test_aluminium_material_class():
    vessel = make_rdf_vessel()
    vessel.materials["M1"].material_type = "aluminium"
    g, _ = _build(vessel)
    assert set(g.objects(MATERIAL, RDF.type)) == {OCXO.Aluminium}


@pytest.mark.parametrize("section_type", [None, "Mystery"])
def test_section_without_known_type_is_a_plain_cross_section(section_type):
    vessel = make_rdf_vessel()
    vessel.sections["S1"].section_type = section_type
    g, warnings = _build(vessel)
    assert set(g.objects(SECTION, RDF.type)) == {OCXO.CrossSection}
    assert warnings == []


def test_non_finite_quantity_warns_and_writes_no_triple():
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].thickness = Quantity(float("nan"), "Umm")
    g, warnings = _build(vessel)
    assert (PLATE, OCXO.thickness, None) not in g
    assert warnings == [f"non-finite value NaN on plate {PLATE_ID}"]


def test_missing_and_empty_names_write_no_label():
    vessel = make_rdf_vessel()
    vessel.plates["PL1"].name = None
    vessel.stiffeners["ST1"].name = ""
    g, warnings = _build(vessel)
    assert (PLATE, RDFS.label, None) not in g
    assert (STIFFENER, RDFS.label, None) not in g
    assert warnings == []


def test_only_mapped_predicates_are_written():
    g, _ = _build()
    allowed = all_terms() | {RDF.type, RDFS.label}
    assert set(g.predicates()) <= allowed


def test_remaining_catalogue_properties():
    def mm(value):
        return Quantity(value, "Umm")

    vessel = make_rdf_vessel()
    vessel.materials["M2"] = IrMaterial(
        id="M2",
        ultimate_stress=Quantity(490.0, "UNOvermm2"),
        youngs_modulus=Quantity(206000.0, "UNOvermm2"),
        poisson_ratio=Quantity(0.3, "UDimless"),
    )
    for section in (
        IrTubeSection(id="TUBE", diameter=mm(219.1), thickness=mm(8.0)),
        IrTSection(id="TBAR", web_thickness=mm(10.0), flange_thickness=mm(15.0)),
        IrBulbFlatSection(id="BULB", flange_width=mm(43.0)),
        IrLSectionOvershootFlange(id="LOF", overshoot=mm(25.0)),
        IrAngleSection(id="ANGLE", leg_length=mm(100.0), leg_thickness=mm(10.5)),
    ):
        vessel.sections[section.id] = section
    g, warnings = _build(vessel)

    def triples(local_id):
        subject = URIRef(f"{MODEL}/id/{local_id}")
        return {(p, o) for p, o in g.predicate_objects(subject) if p != OCXO.partOfModel}

    assert triples("M2") == {
        (RDF.type, OCXO.Material),
        (OCXO.ultimateStress, dec("490000000")),
        (OCXO.youngsModulus, dec("206000000000")),
        (OCXO.poissonRatio, dec("0.300000")),
    }
    plain = (RDF.type, OCXO.CrossSection)
    assert triples("TUBE") == {
        plain,
        (OCXO.diameter, dec("0.219100")),
        (OCXO.wallThickness, dec("0.008000")),
    }
    assert triples("TBAR") == {
        plain,
        (OCXO.webThickness, dec("0.010000")),
        (OCXO.flangeThickness, dec("0.015000")),
    }
    assert triples("BULB") == {plain, (OCXO.flangeWidth, dec("0.043000"))}
    assert triples("LOF") == {plain, (OCXO.overshoot, dec("0.025000"))}
    assert triples("ANGLE") == {
        plain,
        (OCXO.legLength, dec("0.100000")),
        (OCXO.legThickness, dec("0.010500")),
    }
    assert warnings == []


def test_no_blank_nodes():
    g, _ = _build()
    assert not any(isinstance(term, BNode) for triple in g for term in triple)
