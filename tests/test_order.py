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


def test_own_key_prefers_id_over_guidref_regardless_of_attribute_order():
    def wrap(s: str) -> str:
        return f'<ocx:Root {NS}><ocx:MaterialCatalogue id="mc">{s}</ocx:MaterialCatalogue></ocx:Root>'
    src = wrap('<ocx:Steel ocx:GUIDRef="g1" id="s1"/><ocx:Aluminium ocx:GUIDRef="g2" id="a1"/>'
               '<ocx:Steel ocx:GUIDRef="g3" id="s2"/>')
    out = wrap('<ocx:Steel id="s1" ocx:GUIDRef="g1"/><ocx:Steel id="s2" ocx:GUIDRef="g3"/>'
               '<ocx:Aluminium id="a1" ocx:GUIDRef="g2"/>')
    assert _order(_restore(src, out), "MaterialCatalogue") == ["s1", "a1", "s2"]


def test_large_interleaved_run_is_reordered_in_linear_time():
    import time
    n = 20000
    src_kids = "".join(f'<ocx:{"PlateRef" if i % 2 else "BracketRef"} localRef="r{i}"/>'
                       for i in range(n))
    out_kids = ("".join(f'<ocx:BracketRef localRef="r{i}"/>' for i in range(0, n, 2))
                + "".join(f'<ocx:PlateRef localRef="r{i}"/>' for i in range(1, n, 2)))
    src = f'<ocx:Root {NS}><ocx:Occurrence id="o">{src_kids}</ocx:Occurrence></ocx:Root>'
    out = f'<ocx:Root {NS}><ocx:Occurrence id="o">{out_kids}</ocx:Occurrence></ocx:Root>'
    t0 = time.perf_counter()
    result = _restore(src, out)
    elapsed = time.perf_counter() - t0
    assert _order(result, "Occurrence") == [f"r{i}" for i in range(n)]
    assert elapsed < 2.0
