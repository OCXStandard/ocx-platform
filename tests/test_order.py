"""Choice-group order restoration after xsdata serialization."""
from __future__ import annotations

from lxml import etree
from ocx_model_core.serializers.order import restore_choice_order, target_xsds

NS = 'xmlns:ocx="urn:test"'


def _order(xml: bytes, parent: str) -> list[str]:
    root = etree.fromstring(xml)
    (el,) = root.iter(f"{{urn:test}}{parent}")
    return [c.get("id") or c.get("localRef") for c in el]


def _restore(src: str, out: str, renames=None) -> bytes:
    return restore_choice_order(src.encode(), out.encode(), target_xsds("3.2.0"), renames)


def test_interleaved_composite_curve_segments_are_restored():
    src = (f'<ocx:Root {NS}><ocx:CompositeCurve3D id="cc">'
           '<ocx:Line3D id="l1"/><ocx:CircumArc3D id="a1"/><ocx:Line3D id="l2"/>'
           '</ocx:CompositeCurve3D></ocx:Root>')
    out = (f'<ocx:Root {NS}><ocx:CompositeCurve3D id="cc">'
           '<ocx:Line3D id="l1"/><ocx:Line3D id="l2"/><ocx:CircumArc3D id="a1"/>'
           '</ocx:CompositeCurve3D></ocx:Root>')
    assert _order(_restore(src, out), "CompositeCurve3D") == ["l1", "a1", "l2"]


SRC_OCC = (f'<ocx:Root {NS}><ocx:Occurrence id="o">'
           '<ocx:StiffenerRef localRef="s1"/><ocx:PlateRef localRef="p1"/>'
           '<ocx:StiffenerRef localRef="s2"/></ocx:Occurrence></ocx:Root>')
OUT_OCC = (f'<ocx:Root {NS}><ocx:Occurrence id="o">'
           '<ocx:PlateRef localRef="p1"/><ocx:StrStiffenerRef localRef="s1"/>'
           '<ocx:StrStiffenerRef localRef="s2"/><ocx:PlateRef localRef="p_new"/>'
           '</ocx:Occurrence></ocx:Root>')


def test_renamed_elements_are_matched_through_renames():
    renames = {("Occurrence", "StiffenerRef"): "StrStiffenerRef"}
    assert _order(_restore(SRC_OCC, OUT_OCC, renames), "Occurrence") == [
        "s1", "p1", "s2", "p_new"]


def test_unmatched_elements_keep_their_order_at_the_end():
    assert _order(_restore(SRC_OCC, OUT_OCC), "Occurrence") == ["p1", "s1", "s2", "p_new"]
