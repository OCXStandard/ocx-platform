"""Upgrader: OCX 3.0.x/3.1.0 binding trees → 3.2.0 binding trees."""
from __future__ import annotations

import dataclasses
import enum
import typing
from pathlib import Path

import pytest
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.upgrade.engine import Upgrader, binding_module, hint_members
from ocx_model_core.upgrade.rules import ENUM_MAPS, ruleset

DATA = Path(__file__).parent / "data"
GUID = "a3d938c1-ec8d-4de6-9309-8bba79589d96"


def make(version: str, cls_name: str, **kw):
    """A *version* binding object; Quantity/str values become binding values."""
    cls = getattr(binding_module(version), cls_name)
    hints = typing.get_type_hints(cls)
    args = {f.name: None for f in dataclasses.fields(cls)
            if f.init and f.default is dataclasses.MISSING
            and f.default_factory is dataclasses.MISSING}
    for name, value in kw.items():
        member = hint_members(hints[name])[0]
        if isinstance(value, Quantity):
            value = member(numericvalue=value.value, unit=value.unit)
        elif isinstance(member, type) and issubclass(member, enum.Enum):
            value = member(value)
        args[name] = value
    return cls(**args)


def _stubs(version: str) -> list[Path]:
    folder = DATA / f"ocx_{version.replace('.', '')}_stubs"
    return [p for p in sorted(folder.glob("*.3docx")) if p.stat().st_size < 1_000_000]


@pytest.mark.parametrize("version", ["3.0.0", "3.1.0"])
def test_every_stub_upgrades(version):
    decl = DeclarationOfOcxImport(name="ocx", version=version)
    upgraded = 0
    for stub in _stubs(version):
        try:
            obj = OcxParser().parse_from_string(
                xml_str=stub.read_text(encoding="utf-8"), declaration=decl)
        except Exception:  # a few stubs are not parseable in isolation
            continue
        out = Upgrader(version).upgrade(obj)
        assert type(out).__module__ == "ocx.ocx_320.ocx_320", stub.name
        upgraded += 1
    assert upgraded > 100


def test_empty_reference_surfaces_is_omitted():
    # 3.1.0 allows an empty <ReferenceSurfaces/>; 3.2.0 requires a surface.
    decl = DeclarationOfOcxImport(name="ocx", version="3.1.0")
    src = OcxParser().parse_from_string(
        xml_str=(DATA / "ocx_310_stubs" / "vessel.3docx").read_text(encoding="utf-8"),
        declaration=decl)
    src.reference_surfaces = make("3.1.0", "ReferenceSurfaces")
    up = Upgrader("3.1.0")
    out = up.upgrade(src)
    assert out.reference_surfaces is None
    assert not [r for r in up.dropped + up.synthesized if "reference_surfaces" in r.path]


def test_round_bar_height_renamed_to_diameter():
    out = Upgrader("3.1.0").upgrade(make("3.1.0", "RoundBar", height=Quantity(40.0, "Umm")))
    assert type(out).__name__ == "RoundBar"
    assert (out.diameter.numericvalue, out.diameter.unit) == (40.0, "Umm")


def test_plane_origin_renamed_to_point_on_surface():
    plane = make("3.1.0", "Plane3D", id="pl1")
    plane.origin = make("3.1.0", "Origin", coordinates=[1.0, 2.0, 3.0], unit="Um")
    out = Upgrader("3.1.0").upgrade(plane)
    assert out.point_on_surface.coordinates == [1.0, 2.0, 3.0]


def test_half_round_bar_width_becomes_diameter_and_half_height_is_silent():
    up = Upgrader("3.0.0")
    out = up.upgrade(make("3.0.0", "HalfRoundBar",
                          width=Quantity(50.0, "Umm"), height=Quantity(25.0, "Umm")))
    assert out.diameter.numericvalue == 50.0
    assert up.dropped == []


def test_half_round_bar_inconsistent_height_is_reported():
    up = Upgrader("3.0.0")
    up.upgrade(make("3.0.0", "HalfRoundBar",
                    width=Quantity(50.0, "Umm"), height=Quantity(30.0, "Umm")))
    assert [(d.cls, d.field) for d in up.dropped] == [("HalfRoundBar", "height")]


@pytest.mark.parametrize(("grade", "expected", "reported"), [
    ("A", "A", False), ("A36", "AH", True), ("D40", "DH", True), ("E32", "EH", True),
    ("F36", "EH", True), ("C", "B", True)])
def test_grade_map(grade, expected, reported):
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Material", id="m1", grade=grade))
    assert type(out).__name__ == "Steel"
    assert out.grade.value == expected
    assert [d.field for d in up.dropped] == (["grade"] if reported else [])


def test_unmapped_enum_on_required_field_raises(monkeypatch):
    monkeypatch.setitem(ENUM_MAPS["GradeValue"], "A", (None, False))
    with pytest.raises(ConversionError):
        Upgrader("3.1.0").upgrade(make("3.1.0", "Material", id="m1", grade="A"))


@pytest.mark.parametrize(("purpose", "expected", "reported"), [
    ("Ballast", "ballast_tank", False), ("Fuel", "tank", True)])
def test_compartment_purpose_map(purpose, expected, reported):
    up = Upgrader("3.0.0")  # 3.1.0 already uses the 3.2.0 purpose values
    out = up.upgrade(make("3.0.0", "Compartment", id="c1", compartment_purpose=purpose))
    assert out.compartment_purpose.value == expected
    assert [d.owner_id for d in up.dropped] == (["c1"] if reported else [])


def test_non_guid_guidref_is_dropped_and_reported():
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Plate", id="p1", guidref="not-a-guid"))
    (drop,) = up.dropped
    assert (drop.owner_id, drop.owner_is_self, drop.field) == ("p1", True, "guidref")
    assert drop.reason == "GUIDRef is not a GUID"
    # Plate GUIDRef is required in 3.2.0: a reported placeholder replaces it.
    assert out.guidref == ""
    assert ("Plate", "guidref") in {(s.cls, s.field) for s in up.synthesized}


@pytest.mark.parametrize("source", [
    "{A3D938C1-EC8D-4DE6-9309-8BBA79589D96}",  # AVEVA E3D (braced)
    "A3D938C1EC8D4DE693098BBA79589D96",        # bare 32 hex digits
])
def test_legacy_guid_format_is_canonicalised(source):
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Plate", id="p1", guidref=source))
    assert out.guidref == "A3D938C1-EC8D-4DE6-9309-8BBA79589D96"
    assert "guidref" not in {d.field for d in up.dropped} | {s.field for s in up.synthesized}


def test_guid_guidref_is_kept():
    up = Upgrader("3.1.0")
    assert up.upgrade(make("3.1.0", "Plate", id="p1", guidref=GUID)).guidref == GUID
    assert up.dropped == []


def test_required_field_is_synthesized_and_reported():
    up = Upgrader("3.1.0")
    out = up.upgrade(make("3.1.0", "Plane3D", id="pl1"))
    assert out.point_on_surface.coordinates == [0.0, 0.0, 0.0]
    assert out.point_on_surface.unit == "Um"
    assert ("Plane3D", "point_on_surface", "pl1") in {
        (s.cls, s.field, s.owner_id) for s in up.synthesized}


def test_web_stiffener_contour_bounds_is_dropped():
    ref = make("3.1.0", "WebStiffenerRef", local_ref="s1")
    ref.contour_bounds = make("3.1.0", "ContourBounds")
    up = Upgrader("3.1.0")
    up.upgrade(ref)
    assert [(d.cls, d.field) for d in up.dropped] == [("WebStiffenerRef", "contour_bounds")]


def test_unmapped_field_raises():
    ref = make("3.1.0", "WebStiffenerRef", local_ref="s1")
    ref.contour_bounds = make("3.1.0", "ContourBounds")
    up = Upgrader("3.1.0")
    up.rules = dataclasses.replace(up.rules, drops={})
    with pytest.raises(ConversionError, match="unmapped WebStiffenerRef.contour_bounds"):
        up.upgrade(ref)


def test_same_version_is_passthrough():
    obj = object()
    assert Upgrader("3.2.0").upgrade(obj) is obj


@pytest.mark.parametrize("version", ["2.8.6", "3.3.0"])
def test_unsupported_source_version_raises(version):
    with pytest.raises(ConversionError, match="unsupported source version"):
        ruleset(version)


def test_element_renames_per_family():
    r31 = Upgrader("3.1.0").element_renames()
    r30 = Upgrader("3.0.0").element_renames()
    assert r31[("RoundBar", "Height")] == "Diameter"
    assert r31[(None, "PhysicalProperties")] == "MassProperties"
    assert ("Occurrence", "HoleRef") not in r31
    assert r30[("Occurrence", "HoleRef")] == "HoleContourRef"

DRAFT_330RC1 = "ocx_model_core._draft_bindings.ocx_330rc1.ocx_330rc1"


def _tc01():
    return OcxParser().parse(str(DATA / "convert" / "tr02_tc01_ae3d.3docx"))


def test_binding_module_resolves_the_draft_330rc1_binding():
    assert binding_module("3.3.0rc1").__name__ == DRAFT_330RC1


def test_binding_module_unknown_version_raises():
    with pytest.raises(ConversionError, match="no OCX 9.9.9 binding"):
        binding_module("9.9.9")


def test_ruleset_330rc1_hop_starts_at_320():
    assert ruleset("3.2.0", "3.3.0rc1").source_version == "3.2.0"
    with pytest.raises(ConversionError, match="for target '3.3.0rc1'"):
        ruleset("3.1.0", "3.3.0rc1")


def test_upgrade_310_to_330rc1_chains_through_320():
    direct = Upgrader("3.1.0", "3.2.0")
    direct.upgrade(_tc01())
    chained = Upgrader("3.1.0", "3.3.0rc1")
    out = chained.upgrade(_tc01())
    assert type(out).__module__ == DRAFT_330RC1
    assert out.schema_version == "3.3.0rc1"
    assert [r.path for r in chained.dropped] == [r.path for r in direct.dropped]
    assert [r.path for r in chained.synthesized] == [r.path for r in direct.synthesized]
    assert chained.element_renames() == {
        **direct.element_renames(), ("BracketParameters", "FeatureCope"): "BracketCope"}


def test_upgrade_320_bracket_to_330rc1_wraps_list_fields():
    decl = DeclarationOfOcxImport(name="ocx", version="3.2.0")
    src = OcxParser().parse_from_string(
        xml_str=(DATA / "ocx_320_stubs" / "bracket.3docx").read_text(encoding="utf-8"),
        declaration=decl)
    out = Upgrader("3.2.0", "3.3.0rc1").upgrade(src)
    assert type(out).__module__ == DRAFT_330RC1
    assert len(out.plate_material) == 1
    assert len(out.outer_contour) == 1
