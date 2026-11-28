"""Synthetic IrVessel for the ocx-rdf tests (extends the integrity fixture)."""

from __future__ import annotations

from ocx_model_core.model.ir import (
    IrCoordinateSystem,
    IrRefPlane,
    IrVessel,
    Quantity,
)
from rdflib import Literal
from rdflib.namespace import XSD

from tests.integrity_fixtures import make_vessel

MODEL = "https://w3id.org/ocx/model/V1"
PLATE_UUID = "b6d18d80-2d36-4f79-8657-f682b4d33553"
PANEL_UUID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def dec(text: str) -> Literal:
    """An xsd:decimal literal with exactly this lexical form."""
    return Literal(text, datatype=XSD.decimal, normalize=False)


def make_rdf_vessel() -> IrVessel:
    """The integrity fixture with real UUIDs, a function type and a ref plane."""
    vessel = make_vessel()
    vessel.plates["PL1"].guidref = PLATE_UUID.upper()
    vessel.panels["P1"].guidref = PANEL_UUID
    vessel.panels["P1"].function_type = "DECK: Cargo deck"
    vessel.plates["PL1"].function_type = "DECK: Cargo deck"
    vessel.plates["PL1"].function_type_inherited = True
    vessel.ref_planes["FR10"] = IrRefPlane(
        id="FR10", name="Frame 10", location=Quantity(8000.0, "Umm")
    )
    vessel.coordinate_systems["CS"] = IrCoordinateSystem(id="CS", x_ref_plane_ids=["FR10"])
    return vessel
