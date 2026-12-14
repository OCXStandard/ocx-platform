"""Acceptance: the spec's success criteria 1–4 and idempotence on full models.

1. the output is XSD-valid 3.2.0;
2. the IR built from the output equals the IR built from the source, after
   resetting the reported (dropped / synthesized / filled) fields on both sides;
3. integrity manifests of the two normalised IRs show no change;
4. a native 3.2.0 model round-trips XML-equivalent.
"""
from __future__ import annotations

import copy
import dataclasses
import enum
import math
from collections import defaultdict
from pathlib import Path
from xml.etree.ElementTree import QName

import pytest
from lxml import etree
from ocx_integrity.diff import diff_manifests
from ocx_integrity.manifest import build_manifest
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.convert import convert, open_conversion
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.order import target_xsds
from ocx_model_core.upgrade.rules import ENUM_MAPS, canonical_guid
from ocx_model_core.validation.schema import validate_schema

DATA = Path(__file__).parent / "data"
FIXTURES: dict[str, list[Path]] = {
    "3.0.x": [DATA / "ocx_300_stubs" / "ocxxml.3docx"],
    "3.1.0": [DATA / "integrity" / "TR02_TC01_ai3dx.3docx",
              DATA / "integrity" / "TR02_TC04_ai3dx.3docx",
              DATA / "convert" / "tr02_tc01_ae3d.3docx"],  # braced {GUID}s
    "3.2.0": [DATA / "convert" / "tr04_tc13_ai3dx.3docx",
              DATA / "convert" / "tr05_tc04a_mbrh.3docx"],
}
# The 26 MB 3.0.0 model takes minutes: run it with `-m integration`.
CASES = [pytest.param(p, marks=pytest.mark.integration, id=p.stem) for p in FIXTURES["3.0.x"]]
CASES += [pytest.param(p, id=p.stem) for p in FIXTURES["3.1.0"] + FIXTURES["3.2.0"]]


# -- criterion 2: IR normalisation ----------------------------------------

# A reported binding field → the IR fields it populates (default: same name).
IR_FIELDS = {"contour_bounds": ("contour_start", "contour_end", "contour_mid_point")}
# Exact renames are not reported, so the source side is translated instead.
_PURPOSE = {k: v for k, (v, _exact) in ENUM_MAPS["CompartmentPurposeValue"].items()}
_GRADE = {k: v for k, (v, _exact) in ENUM_MAPS["GradeValue"].items()}


def _norm_value(v, nested, resets_self, resets_nested):
    if isinstance(v, enum.Enum):
        v = v.value
    if isinstance(v, QName):  # e.g. ocx_ref_type: compare the local name
        return v.text.rsplit("}", 1)[-1]
    if isinstance(v, list):
        return [_norm_value(x, nested, resets_self, resets_nested) for x in v]
    if isinstance(v, dict):  # sections may be keyed by GUID as well as id
        return {(canonical_guid(k) or k) if isinstance(k, str) else k:
                _norm_value(x, nested, resets_self, resets_nested) for k, x in v.items()}
    if isinstance(v, tuple):
        return tuple(_norm_value(x, nested, resets_self, resets_nested) for x in v)
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        _norm(v, nested, resets_self, resets_nested)
    return v


def _norm(obj, inherited, resets_self, resets_nested):
    oid = getattr(obj, "id", None)
    has_id = isinstance(oid, str) and bool(oid)
    drop = (resets_self.get(oid, set()) | resets_nested.get(oid, set())) if has_id else inherited
    nested = (inherited | resets_nested.get(oid, set())) if has_id else inherited
    for f in dataclasses.fields(obj):
        new = None if f.name in drop else _norm_value(
            getattr(obj, f.name), nested, resets_self, resets_nested)
        if f.name == "guidref" and isinstance(new, str):  # {GUID} → 8-4-4-4-12
            new = canonical_guid(new) or new
        object.__setattr__(obj, f.name, new)
    purpose = getattr(obj, "compartment_purpose", None)
    if isinstance(purpose, str) and purpose in _PURPOSE:
        object.__setattr__(obj, "compartment_purpose", _PURPOSE[purpose])
    if type(obj).__name__ == "IrMaterial":
        object.__setattr__(obj, "material_type", None)
        if obj.grade in _GRADE:
            object.__setattr__(obj, "grade", _GRADE[obj.grade])


def normalise(ir, reports):
    """Deep copy of *ir* with every reported field reset to ``None``."""
    ir = copy.deepcopy(ir)
    resets_self, resets_nested = defaultdict(set), defaultdict(set)
    for r in reports:
        target = resets_self if r.owner_is_self else resets_nested
        target[r.owner_id].update(IR_FIELDS.get(r.field, (r.field,)))
    _norm(ir, frozenset(), resets_self, resets_nested)
    object.__setattr__(ir, "schema_version", None)
    return ir


def plain(v):
    if isinstance(v, float) and math.isnan(v):
        return "nan"
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        # section_properties is derived from the compared dimensions; it only adds float noise.
        return (type(v).__name__, {f.name: plain(getattr(v, f.name))
                                   for f in dataclasses.fields(v)
                                   if f.name != "section_properties"})
    return v


def first_diff(a, b, path=""):
    """Path of the first difference between two :func:`plain` trees, or None."""
    if type(a) is not type(b):
        return f"{path}: {str(a)[:150]} != {str(b)[:150]}"
    if isinstance(a, tuple) and len(a) == 2 and isinstance(a[1], dict):
        return first_diff(a[1], b[1], f"{path}<{a[0]}>")
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k) != b.get(k):
                return first_diff(a.get(k), b.get(k), f"{path}.{k}")
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_diff(x, y, f"{path}[{i}]")
        return None
    return None if a == b else f"{path}: {str(a)[:150]} != {str(b)[:150]}"


def build(path: Path):
    root = OcxParser().parse(str(path))
    return get_builder(root.schema_version).build(root)


# -- criterion 4: XML canonical form ---------------------------------------

XSI_LOC = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"


def _defaults() -> dict[str, set[str]]:
    """XSD attribute defaults by local name (an omitted default == written default)."""
    out: dict[str, set[str]] = defaultdict(set)
    for xsd in target_xsds("3.2.0"):
        for a in etree.parse(str(xsd)).iter("{http://www.w3.org/2001/XMLSchema}attribute"):
            if a.get("default") is not None:
                out[(a.get("name") or a.get("ref", "")).split(":")[-1]].add(a.get("default"))
    return out


def _num(v):
    if v in ("true", "false"):
        return (1.0,) if v == "true" else (0.0,)
    try:
        return tuple("nan" if x.lower() == "nan" else round(float(x), 9) for x in v.split())
    except ValueError:
        return v


def canon(el, defaults):
    attrs = {}
    for k, v in el.attrib.items():
        if k == XSI_LOC:
            continue
        nv = _num(v)
        lk = etree.QName(k).localname
        if any(_num(d) == nv for d in defaults.get(lk, ())):
            continue
        if ":" in v and not v.startswith("http"):
            nv = v.split(":", 1)[1]  # QName values: prefixes may differ
        attrs[lk] = nv
    text = (el.text or "").strip()
    return (etree.QName(el).localname, tuple(sorted(attrs.items())),
            _num(text) if text else None,
            tuple(canon(c, defaults) for c in el if isinstance(c.tag, str)))


def first_xml_diff(a, b, path=""):
    if a[:3] != b[:3]:
        return f"{path}/{a[0]}: {a[:3]} != {b[:3]}"
    if len(a[3]) != len(b[3]):
        return f"{path}/{a[0]}: {len(a[3])} children != {len(b[3])}"
    for x, y in zip(a[3], b[3]):
        d = first_xml_diff(x, y, f"{path}/{a[0]}")
        if d:
            return d
    return None


# -- tests -----------------------------------------------------------------

@pytest.mark.parametrize("family", sorted(FIXTURES))
def test_fixture_present_per_source_family(family):
    assert any(p.exists() for p in FIXTURES[family]), family


@pytest.fixture(scope="module", params=CASES)
def converted(request, tmp_path_factory):
    src = request.param
    dst = tmp_path_factory.mktemp("convert") / f"{src.stem}_v320.3docx"
    return src, dst, convert(src, dst)


def test_criterion_1_output_is_schema_valid(converted):
    _src, dst, result = converted
    assert result.output == dst
    check = validate_schema(dst)
    assert check.valid, [e.message for e in check.errors[:5]]


def test_criterion_2_ir_is_preserved(converted):
    src, dst, result = converted
    reports = result.dropped + result.synthesized + result.filled
    a, b = normalise(build(src), reports), normalise(build(dst), reports)
    assert first_diff(plain(a), plain(b)) is None


def test_criterion_3_integrity_manifest_is_clean(converted):
    src, dst, result = converted
    reports = result.dropped + result.synthesized + result.filled
    key = b"k" * 32
    report = diff_manifests(
        build_manifest(normalise(build(src), reports), key, created="x"),
        build_manifest(normalise(build(dst), reports), key, created="x"))
    assert report.clean, (report.added[:3], report.removed[:3], list(report.changed.items())[:3])


def test_conversion_is_idempotent(converted, tmp_path):
    _src, dst, _result = converted
    again = tmp_path / "again.3docx"
    assert convert(dst, again).valid
    assert again.read_bytes() == dst.read_bytes()


@pytest.mark.parametrize("src", FIXTURES["3.2.0"], ids=lambda p: p.stem)
def test_criterion_4_native_320_round_trip_is_xml_equivalent(src, tmp_path):
    dst = tmp_path / "out.3docx"
    assert convert(src, dst).valid
    defaults = _defaults()
    a = canon(etree.parse(str(src)).getroot(), defaults)
    b = canon(etree.parse(str(dst)).getroot(), defaults)
    assert first_xml_diff(a, b) is None


def test_ir_edits_survive_conversion(tmp_path):
    session = open_conversion(FIXTURES["3.1.0"][1])
    ir = session.ir
    pid = next(iter(ir.plates))
    ir.plates[pid].thickness = Quantity(99.0, ir.plates[pid].thickness.unit)
    material = copy.deepcopy(next(iter(ir.materials.values())))
    material.id, material.guidref, material.grade = "m_new", None, "AH"
    ir.materials["m_new"] = material
    section = copy.deepcopy(next(s for k, s in ir.sections.items() if s.id == k))
    section.id, section.guidref = "s_new", None
    ir.sections["s_new"] = section
    removed = next(iter(ir.stiffeners))
    del ir.stiffeners[removed]

    result = session.write(tmp_path / "edited.3docx")

    assert result.valid
    assert (result.overlaid, result.added, result.removed) == (1, 2, 1)
    edited = build(result.output)
    assert edited.plates[pid].thickness.value == 99.0
    assert edited.materials["m_new"].grade == "AH"
    assert "s_new" in edited.sections
    assert removed not in edited.stiffeners
