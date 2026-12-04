"""Composite-curve segments keep their document order through parse → IR."""
from __future__ import annotations

import pytest
from ocx_model_core.builders.v3_builder import OcxV3Builder
from ocx_model_core.model.ir import IrCircumArc3D, IrLine3D
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport
from ocx_model_core.parsers.parser import OcxParser

# 3.1.0 bindings have an instance __dict__; 3.2.0 bindings use __slots__.
NAMESPACES = {
    "3.1.0": "https://3docx.org/fileadmin//ocx_schema//V310//OCX_Schema.xsd",
    "3.2.0": "https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd",
}


LENGTH = '<ocx:CurveLength numericvalue="1.0" unit="Um"/>'


def _line(i: int, a: str, b: str) -> str:
    return (f'<ocx:Line3D id="s{i}">{LENGTH}<ocx:StartPoint coordinates="{a}" unit="Um"/>'
            f'<ocx:EndPoint coordinates="{b}" unit="Um"/></ocx:Line3D>')


def _arc(i: int, a: str, m: str, b: str) -> str:
    return (f'<ocx:CircumArc3D id="s{i}">{LENGTH}<ocx:StartPoint coordinates="{a}" unit="Um"/>'
            f'<ocx:IntermediatePoint coordinates="{m}" unit="Um"/>'
            f'<ocx:EndPoint coordinates="{b}" unit="Um"/></ocx:CircumArc3D>')


def _parse_composite(version: str, segments: str):
    xml = (f'<ocx:CompositeCurve3D xmlns:ocx="{NAMESPACES[version]}" id="cc">{LENGTH}'
           f'{segments}</ocx:CompositeCurve3D>')
    return OcxParser().parse_from_string(
        xml_str=xml, declaration=DeclarationOfOcxImport("ocx", version))


@pytest.mark.parametrize("version", sorted(NAMESPACES))
def test_mixed_segments_keep_document_order(version):
    raw = _parse_composite(
        version,
        _line(1, "0 0 0", "1 0 0")
        + _arc(2, "1 0 0", "1.5 0.5 0", "1 1 0")
        + _line(3, "1 1 0", "0 1 0"))

    ir = OcxV3Builder()._build_curve(raw)

    assert [s.id for s in ir.segments] == ["s1", "s2", "s3"]
    assert [type(s) for s in ir.segments] == [IrLine3D, IrCircumArc3D, IrLine3D]


def test_stale_document_order_falls_back_to_lists():
    raw = _parse_composite(
        "3.2.0",
        _line(1, "0 0 0", "1 0 0")
        + _arc(2, "1 0 0", "1.5 0.5 0", "1 1 0")
        + _line(3, "1 1 0", "0 1 0"))
    raw.line3_d.pop()  # edited after parsing: s3 is gone

    ir = OcxV3Builder()._build_curve(raw)

    assert [s.id for s in ir.segments] == ["s1", "s2"]

@pytest.mark.parametrize("version", sorted(NAMESPACES))
def test_contour_curves_keep_document_order(version):
    xml = (f'<ocx:OuterContour xmlns:ocx="{NAMESPACES[version]}">'
           + _line(1, "0 0 0", "1 0 0")
           + _arc(2, "1 0 0", "1.5 0.5 0", "1 1 0")
           + _line(3, "1 1 0", "0 1 0")
           + '</ocx:OuterContour>')
    raw = OcxParser().parse_from_string(
        xml_str=xml, declaration=DeclarationOfOcxImport("ocx", version))

    ir = OcxV3Builder()._build_contour(raw)

    assert [s.id for s in ir.segments] == ["s1", "s2", "s3"]