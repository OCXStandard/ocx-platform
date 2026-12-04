"""OCX 3.3.0rc1 serializer: the 3.2.0 overlay plus the bracket catalogue.

Catalogue entries of ``ir.bracket_catalogue`` are written to
``ClassCatalogue/BracketCatalogue``; brackets that became catalogue
instances (``catalogue_bracket_ref`` differs from the baseline) are switched
to the second ``Bracket_T`` branch: ``CatalogueBracketRef, Transformation,
PlateMaterial, Offset?, OuterContour, Support1Limit..Support3Limit, ...``.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from loguru import logger
from lxml import etree

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrBracketCatalogue,
    IrCircumArc3D,
    IrCompositeCurve3D,
    IrCurve3D,
    IrFeatureCope,
    IrLine3D,
    IrNurbs3D,
    IrPoint3D,
    IrPolyLine3D,
    IrVector3D,
    IrVessel,
    Quantity,
)
from ocx_model_core.serializers.base import OverlayStats
from ocx_model_core.serializers.fields import ensure, new_binding, set_field, type_hints
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer, _index
from ocx_model_core.upgrade.engine import _is_list, binding_module, hint_members

_CURVE_FIELDS: dict[type, str] = {
    IrLine3D: "line3_d", IrCircumArc3D: "circum_arc3_d", IrNurbs3D: "nurbs3_d",
    IrPolyLine3D: "poly_line3_d", IrCompositeCurve3D: "composite_curve3_d",
}
_SUPPORT_FIELDS = tuple(f"support{k}_limit" for k in range(1, 6))


def _cls(holder_cls: type, name: str) -> type:
    """Binding class of field *name* of *holder_cls*."""
    return hint_members(type_hints(holder_cls)[name])[0]


def _put(holder: Any, name: str, value: Any) -> None:
    """Append *value* to a list field or set a scalar field."""
    if _is_list(type_hints(type(holder))[name]):
        getattr(holder, name).append(value)
    else:
        setattr(holder, name, value)


def _point(cls: type, p: IrPoint3D) -> Any:
    return new_binding(cls, coordinates=[p.x, p.y, p.z], unit=p.unit)


def _vector(cls: type, v: IrVector3D) -> Any:
    return new_binding(cls, direction=[v.x, v.y, v.z])


def _length(curve: IrCurve3D) -> Quantity:
    """The curve length; derived for lines and composite curves without one."""
    if curve.curve_length is not None:
        return curve.curve_length
    if isinstance(curve, IrLine3D) and curve.start is not None and curve.end is not None:
        return Quantity(math.dist((curve.start.x, curve.start.y, curve.start.z),
                                  (curve.end.x, curve.end.y, curve.end.z)), curve.start.unit)
    if isinstance(curve, IrCompositeCurve3D) and curve.segments:
        parts = [_length(s) for s in curve.segments]
        if len({p.unit for p in parts}) == 1:
            return Quantity(sum(p.value for p in parts), parts[0].unit)
    raise ConversionError(f"{type(curve).__name__} {curve.id!r} has no curve length")


def _write_curve(holder: Any, curve: IrCurve3D, cid: str) -> None:
    """Write IR *curve* (id *cid*) into the matching curve field of *holder*."""
    name = _CURVE_FIELDS.get(type(curve))
    if name is None or not hasattr(holder, name):
        raise ConversionError(f"cannot write a {type(curve).__name__} into "
                              f"{type(holder).__name__}")
    cls = _cls(type(holder), name)
    b = new_binding(cls, id=cid)
    set_field(b, "curve_length", _length(curve))
    if isinstance(curve, IrLine3D):
        b.start_point = _point(_cls(cls, "start_point"), curve.start)
        b.end_point = _point(_cls(cls, "end_point"), curve.end)
    elif isinstance(curve, IrCircumArc3D):
        b.start_point = _point(_cls(cls, "start_point"), curve.start)
        b.intermediate_point = _point(_cls(cls, "intermediate_point"), curve.intermediate)
        b.end_point = _point(_cls(cls, "end_point"), curve.end)
    elif isinstance(curve, IrPolyLine3D):
        b.point3_d = [_point(_cls(cls, "point3_d"), p) for p in curve.vertices]
        b.is_closed = curve.is_closed
    elif isinstance(curve, IrNurbs3D):
        props = new_binding(_cls(cls, "nurbsproperties"), degree=curve.degree,
                            num_ctrl_pts=len(curve.control_points),
                            num_knots=len(curve.knot_vector), is_rational=curve.is_rational)
        set_field(props, "form", curve.form)
        b.nurbsproperties = props
        b.knot_vector = new_binding(_cls(cls, "knot_vector"), value=list(curve.knot_vector))
        list_cls = _cls(cls, "control_pt_list")
        cp_cls = _cls(list_cls, "control_point")
        weights = list(curve.weights)
        b.control_pt_list = new_binding(list_cls, control_point=[
            new_binding(cp_cls, coordinates=[p.x, p.y, p.z], unit=p.unit,
                        weight=weights[i] if i < len(weights) else None)
            for i, p in enumerate(curve.control_points)])
    elif isinstance(curve, IrCompositeCurve3D):
        for k, seg in enumerate(curve.segments, start=1):
            _write_curve(b, seg, f"{cid}_{k}")
    _put(holder, name, b)


def _cope(cls: type, cope: IrFeatureCope) -> Any:
    b = new_binding(cls)
    for name in ("cope_radius", "cope_length", "cope_height"):
        set_field(b, name, getattr(cope, name))
    if hasattr(b, "corner"):
        b.corner = getattr(cope, "corner", None)
    return b


def _bracket_catalogue(holder: Any, cat: IrBracketCatalogue) -> Any:
    """A ``BracketCatalogue`` binding for field ``bracket_catalogue`` of *holder*."""
    cat_cls = _cls(type(holder), "bracket_catalogue")
    out = new_binding(cat_cls, id=cat.id, name=cat.name)
    entry_cls = _cls(cat_cls, "catalogue_bracket")
    params_cls = _cls(entry_cls, "catalogue_bracket_parameters")
    for e in cat.brackets.values():
        params = new_binding(params_cls)
        for name in ("arm_length_u", "arm_length_v", "unose", "vnose", "free_edge_radius",
                     "number_of_supports", "bracket_shape"):
            set_field(params, name, getattr(e, name))
        params.udirection = _vector(_cls(params_cls, "udirection"), e.udirection)
        params.vdirection = _vector(_cls(params_cls, "vdirection"), e.vdirection)
        params.origin = _point(_cls(params_cls, "origin"), e.origin)
        cope_cls = _cls(params_cls, "bracket_cope")
        params.bracket_cope = [_cope(cope_cls, c) for c in e.bracket_copes]
        if e.feature_cope is not None:
            # FeatureCope is deprecated on 3.3 brackets: the unplaced cope sits at C1.
            first = _cope(cope_cls, e.feature_cope)
            first.corner = 1
            params.bracket_cope.insert(0, first)
        contour = new_binding(_cls(entry_cls, "outer_contour"))
        _write_curve(contour, e.outer_contour, f"{e.id}_contour")
        entry = new_binding(entry_cls, id=e.id, name=e.name, guidref=e.guidref,
                            customer_catalog_ref_name=e.customer_catalog_ref_name,
                            catalogue_bracket_parameters=params, outer_contour=contour)
        set_field(entry, "connection_kind", e.connection_kind)
        out.catalogue_bracket.append(entry)
    return out


def _make_instance(binding: Any, b: IrBracket) -> None:
    """Switch a bracket binding to the catalogue-instance branch of ``Bracket_T``."""
    cls = type(binding)
    if b.transformation is None:
        raise ConversionError(f"bracket {b.id!r}: catalogue instance without a transformation")
    binding.bracket_parameters = None
    binding.unbounded_geometry = None
    binding.catalogue_bracket_ref = new_binding(
        _cls(cls, "catalogue_bracket_ref"), local_ref=b.catalogue_bracket_ref.local_ref,
        guidref=b.catalogue_bracket_ref.guidref)
    t_cls = _cls(cls, "transformation")
    t = b.transformation
    binding.transformation = new_binding(
        t_cls, origin=_point(_cls(t_cls, "origin"), t.origin),
        primary_axis=_vector(_cls(t_cls, "primary_axis"), t.primary_axis),
        secondary_axis=_vector(_cls(t_cls, "secondary_axis"), t.secondary_axis))
    for name in _SUPPORT_FIELDS:
        setattr(binding, name, [] if _is_list(type_hints(cls)[name]) else None)
    for s in b.supports:
        if s.ref.ref_type != "FreeEdgeCurve3D" or s.ref.curve is None:
            raise ConversionError(
                f"bracket {b.id!r}: support {s.position} is a {s.ref.ref_type}; only "
                "FreeEdgeCurve3D supports can be written")
        name = f"support{s.position}_limit"
        limit_cls = _cls(cls, name)
        limit = new_binding(limit_cls)
        edge_id = f"{b.id}_support{s.position}"
        edge = new_binding(_cls(limit_cls, "free_edge_curve3_d"), id=edge_id)
        set_field(edge, "curve_length", _length(s.ref.curve))
        _write_curve(edge, s.ref.curve, s.ref.curve.id or f"{edge_id}_curve")
        limit.free_edge_curve3_d = edge
        set_field(limit, "lap_distance", s.lap_distance)
        _put(binding, name, limit)


_SEGMENT_TAGS = frozenset({"Line3D", "CircumArc3D", "NURBS3D", "PolyLine3D"})
_SUPPORT_TAGS = tuple(f"Support{k}Limit" for k in range(1, 6))


def _chain_order(scope: etree._Element, ns: str) -> None:
    """Sort the segments of every ``CompositeCurve3D`` under *scope* by the
    numeric ``<cid>_<k>`` id suffix given by :func:`_write_curve`.

    Segments keep the slots they occupy, so other children stay in place. A
    composite whose segments do not all carry such ids is left untouched.
    """
    for comp in scope.iter(f"{{{ns}}}CompositeCurve3D"):
        prefix = f"{comp.get('id')}_"
        segs = [c for c in comp if isinstance(c.tag, str)
                and etree.QName(c).localname in _SEGMENT_TAGS]
        keys = [(c.get("id") or "").removeprefix(prefix) for c in segs]
        if len(segs) < 2 or not all((c.get("id") or "").startswith(prefix) and k.isdigit()
                                    for c, k in zip(segs, keys, strict=True)):
            continue
        ordered = [s for _, s in sorted(zip(map(int, keys), segs, strict=True),
                                        key=lambda pair: pair[0])]
        if ordered == segs:
            continue
        slots = [comp.index(s) for s in segs]
        for s in segs:
            comp.remove(s)
        for slot, s in zip(slots, ordered, strict=True):
            comp.insert(slot, s)


class OcxV33rc1Serializer(OcxV32Serializer):
    def target_version(self) -> str:
        return "3.3.0rc1"

    def serialize(self, ir: IrVessel, baseline: Mapping[str, Mapping[str, Any]],
                  skeleton: Any) -> OverlayStats:
        stats = super().serialize(ir, baseline, skeleton)
        if ir.bracket_catalogue is None or not ir.bracket_catalogue.brackets:
            return stats
        catalogue = ensure(skeleton, "class_catalogue")
        catalogue.bracket_catalogue = _bracket_catalogue(catalogue, ir.bracket_catalogue)
        index = _index(skeleton)
        base = baseline.get("brackets", {})
        instances = 0
        for oid, b in ir.brackets.items():
            before = base.get(oid)
            if b.catalogue_bracket_ref is None or (
                    before is not None and before.catalogue_bracket_ref == b.catalogue_bracket_ref):
                continue
            slot = index.get(("brackets", oid))
            if slot is None:
                continue
            _make_instance(slot.binding, b)
            instances += 1
        logger.info("Bracket catalogue: {} entries, {} instances written",
                    len(ir.bracket_catalogue.brackets), instances)
        return OverlayStats(stats.overlaid + instances, stats.added, stats.removed)

    def postprocess(self, xml: bytes) -> bytes:
        """Fix the element order of the catalogue content written by :meth:`serialize`.

        * ``CatalogueBracketRef`` + ``Transformation`` move to the front of
          branch 2: the binding lists them after ``PlateMaterial``/``Offset``/
          ``OuterContour``, so xsdata emits them where the XSD does not allow them.
        * Segments of the composite curves written here (catalogue contours and
          instance support limits) are put back in chain order: the binding keeps
          one list per segment type, so xsdata groups them by type.
        """
        if b"CatalogueBracketRef" not in xml and b"BracketCatalogue" not in xml:
            return xml
        ns = binding_module(self.target_version()).OcxXml.Meta.namespace
        root = etree.fromstring(xml)
        for cat in root.iter(f"{{{ns}}}BracketCatalogue"):
            _chain_order(cat, ns)
        for bracket in root.iter(f"{{{ns}}}Bracket"):
            ref = bracket.find(f"{{{ns}}}CatalogueBracketRef")
            if ref is None:
                continue
            for name in _SUPPORT_TAGS:
                for limit in bracket.findall(f"{{{ns}}}{name}"):
                    _chain_order(limit, ns)
            anchor = bracket.find(f"{{{ns}}}PlateMaterial")
            if anchor is None:
                continue
            anchor.addprevious(ref)
            trans = bracket.find(f"{{{ns}}}Transformation")
            if trans is not None:
                anchor.addprevious(trans)
        return etree.tostring(root, xml_declaration=True, encoding="utf-8")
