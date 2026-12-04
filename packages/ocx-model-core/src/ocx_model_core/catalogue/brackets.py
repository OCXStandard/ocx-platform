"""Collect identical brackets into an OCX 3.3 ``BracketCatalogue`` (IR → IR).

``build_bracket_catalogue`` groups parametric brackets whose parameters and
outer contour — expressed in the bracket's local frame ``(Origin, U, V,
U×V)`` — agree within a tolerance, adds one ``IrCatalogueBracket`` per group
to ``ir.bracket_catalogue`` and turns every member into a catalogue instance
(``catalogue_bracket_ref`` + ``transformation``). The pass mutates *ir* and
never touches a binding; the OCX 3.3.0rc1 serializer writes the result.
"""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field

from loguru import logger

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import (
    IrBracket,
    IrBracketCatalogue,
    IrBracketSupport,
    IrCatalogueBracket,
    IrCircumArc3D,
    IrCompositeCurve3D,
    IrCurve3D,
    IrLimitedByRef,
    IrLine3D,
    IrNurbs3D,
    IrPoint3D,
    IrPolyLine3D,
    IrTransformation,
    IrVector3D,
    IrVessel,
    Quantity,
    Ref,
)

SKIP_REASONS: tuple[str, ...] = (
    "non_orthogonal", "contour_not_planar", "contour_mismatch",
    "edge_reinforcement", "unsupported_contour", "below_min_count", "limited_by")

CATALOGUE_ID = "bracket_catalogue"
_GUID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://3docx.org/ocx-platform/bracket-catalogue")
_SEGMENT_TYPES = (IrLine3D, IrCircumArc3D, IrNurbs3D, IrPolyLine3D)

Vec = tuple[float, float, float]


@dataclass(frozen=True)
class CatalogueEntry:
    id: str
    name: str
    guidref: str
    instances: tuple[str, ...]


@dataclass(frozen=True)
class SkippedBracket:
    id: str
    reason: str  # one of SKIP_REASONS


@dataclass
class CatalogueReport:
    entries: list[CatalogueEntry] = field(default_factory=list)
    skipped: list[SkippedBracket] = field(default_factory=list)
    # instances given three placeholder FreeEdgeCurve3D supports (OCX 3.3
    # branch 2 requires Support1Limit..Support3Limit)
    synthesized_supports: list[str] = field(default_factory=list)
    # instances whose UnboundedGeometry plane was dropped (not allowed on branch 2)
    dropped_planes: list[str] = field(default_factory=list)

    @property
    def instance_count(self) -> int:
        return sum(len(e.instances) for e in self.entries)


@dataclass(frozen=True)
class _Frame:
    origin: Vec        # SI (m)
    u: Vec
    v: Vec
    w: Vec
    unit: str          # unit id of the bracket origin; local coordinates use it
    factor: float      # SI factor of ``unit``


@dataclass
class _Candidate:
    bracket: IrBracket
    frame: _Frame
    contour: IrCurve3D            # local frame, z = 0, in ``frame.unit``
    param_exact: tuple
    param_nums: tuple[float, ...]
    contour_exact: tuple
    contour_nums: tuple[float, ...]


def _unit(v: Vec) -> Vec | None:
    n = math.sqrt(sum(c * c for c in v))
    return None if n == 0.0 else (v[0] / n, v[1] / n, v[2] / n)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class _Units:
    def __init__(self, ir: IrVessel):
        self._registry = ir.unit_registry

    def factor(self, unit: str) -> float:
        known = self._registry.get(unit)
        if known is None:
            raise ConversionError(f"unknown unit {unit!r} in the unit registry")
        return known.to_si_factor

    def si(self, q: Quantity | None) -> float | None:
        return None if q is None else q.value * self.factor(q.unit)


def _local_point(p: IrPoint3D, frame: _Frame, units: _Units) -> tuple[IrPoint3D, float]:
    """*p* in the local frame (in ``frame.unit``) and its |z| in metres."""
    f = units.factor(p.unit)
    d = (p.x * f - frame.origin[0], p.y * f - frame.origin[1], p.z * f - frame.origin[2])
    x, y, z = _dot(d, frame.u), _dot(d, frame.v), _dot(d, frame.w)
    return IrPoint3D(x / frame.factor, y / frame.factor, 0.0, frame.unit), abs(z)


def _local_curve(curve: IrCurve3D, frame: _Frame, units: _Units, nested: bool = False
                 ) -> tuple[IrCurve3D, float] | None:
    """*curve* mapped to the local frame with z = 0, plus the max |z| (m).

    ``None`` when the curve kind is not supported for a catalogue contour.
    """
    def pts(points: list[IrPoint3D]) -> tuple[list[IrPoint3D], float]:
        mapped = [_local_point(p, frame, units) for p in points]
        return [m[0] for m in mapped], max((m[1] for m in mapped), default=0.0)

    if isinstance(curve, IrNurbs3D):
        cps, dz = pts(curve.control_points)
        return IrNurbs3D(curve_length=curve.curve_length, degree=curve.degree,
                         knot_vector=list(curve.knot_vector), control_points=cps,
                         weights=list(curve.weights), is_rational=curve.is_rational,
                         form=curve.form), dz
    if isinstance(curve, IrCompositeCurve3D) and not nested:
        segments: list[IrCurve3D] = []
        dz = 0.0
        for seg in curve.segments:
            if not isinstance(seg, _SEGMENT_TYPES):
                return None
            mapped = _local_curve(seg, frame, units, nested=True)
            if mapped is None:
                return None
            segments.append(mapped[0])
            dz = max(dz, mapped[1])
        return IrCompositeCurve3D(curve_length=curve.curve_length, segments=segments), dz
    if not nested:
        return None
    if isinstance(curve, IrLine3D):
        (s, e), dz = pts([curve.start, curve.end])
        return IrLine3D(curve_length=curve.curve_length, start=s, end=e), dz
    if isinstance(curve, IrCircumArc3D):
        (s, m, e), dz = pts([curve.start, curve.intermediate, curve.end])
        return IrCircumArc3D(curve_length=curve.curve_length, start=s, intermediate=m,
                             end=e), dz
    if isinstance(curve, IrPolyLine3D):
        vs, dz = pts(curve.vertices)
        return IrPolyLine3D(curve_length=curve.curve_length, vertices=vs,
                            is_closed=curve.is_closed), dz
    return None


def _contour_key(curve: IrCurve3D, factor: float) -> tuple[tuple, tuple[float, ...]]:
    """(exact part, numeric part in metres) of a local contour."""
    exact: list = []
    nums: list[float] = []

    def add_points(points: list[IrPoint3D]) -> None:
        for p in points:
            nums.extend((p.x * factor, p.y * factor))

    def walk(c: IrCurve3D) -> None:
        exact.append(type(c).__name__)
        if isinstance(c, IrNurbs3D):
            exact.extend((c.degree, tuple(c.knot_vector), len(c.control_points),
                          c.is_rational, c.form))
            add_points(c.control_points)
            nums.extend(c.weights)
        elif isinstance(c, IrCompositeCurve3D):
            exact.append(len(c.segments))
            for seg in c.segments:
                walk(seg)
        elif isinstance(c, IrLine3D):
            add_points([c.start, c.end])
        elif isinstance(c, IrCircumArc3D):
            add_points([c.start, c.intermediate, c.end])
        elif isinstance(c, IrPolyLine3D):
            exact.extend((len(c.vertices), c.is_closed))
            add_points(c.vertices)

    walk(curve)
    return tuple(exact), tuple(nums)


def _param_key(b: IrBracket, units: _Units) -> tuple[tuple, tuple[float, ...]]:
    """(exact part, numeric part in SI) of the bracket parameters."""
    exact: list = [b.bracket_shape, b.number_of_supports]
    nums: list[float] = []

    def q(value: Quantity | None) -> None:
        exact.append(value is None)
        if value is not None:
            nums.append(units.si(value))

    for value in (b.arm_length_u, b.arm_length_v, b.unose, b.vnose, b.free_edge_radius):
        q(value)
    copes = [(0, b.feature_cope)] if b.feature_cope is not None else []
    copes += sorted(((c.corner or 0, c) for c in b.bracket_copes), key=lambda t: t[0])
    exact.append(len(copes))
    for corner, cope in copes:
        exact.append(corner)
        for value in (cope.cope_radius, cope.cope_length, cope.cope_height):
            q(value)
    return tuple(exact), tuple(nums)


def _close(a: tuple[float, ...], b: tuple[float, ...], tol: float) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _has_edge_reinforcement(b: IrBracket) -> bool:
    return b.has_edge_reinforcement or any(
        v is not None for v in (b.flange_width, b.flange_radius, b.flange_snipe_angle,
                                b.flange_direction))


def _candidate(b: IrBracket, units: _Units, tol: float) -> _Candidate | str | None:
    """A conforming candidate, a skip reason, or ``None`` (not parametric)."""
    if (b.catalogue_bracket_ref is not None or b.origin is None or b.udirection is None
            or b.vdirection is None or b.arm_length_u is None or b.arm_length_v is None):
        return None
    if _has_edge_reinforcement(b):
        return "edge_reinforcement"
    if b.limited_by:
        return "limited_by"
    u = _unit((b.udirection.x, b.udirection.y, b.udirection.z))
    v = _unit((b.vdirection.x, b.vdirection.y, b.vdirection.z))
    if u is None or v is None or abs(_dot(u, v)) > tol:
        return "non_orthogonal"
    f = units.factor(b.origin.unit)
    frame = _Frame((b.origin.x * f, b.origin.y * f, b.origin.z * f), u, v, _cross(u, v),
                   b.origin.unit, f)
    if b.outer_contour is None:
        return "unsupported_contour"
    mapped = _local_curve(b.outer_contour, frame, units)
    if mapped is None:
        return "unsupported_contour"
    contour, dz = mapped
    if dz > tol:
        return "contour_not_planar"
    p_exact, p_nums = _param_key(b, units)
    c_exact, c_nums = _contour_key(contour, f)
    return _Candidate(b, frame, contour, p_exact, p_nums, c_exact, c_nums)


def _supports(b: IrBracket, frame: _Frame, units: _Units) -> list[IrBracketSupport]:
    """Three placeholder FreeEdgeCurve3D supports along the nominal bracket sides.

    Corners: C1 = Origin, C2 = C1 + ArmLengthU·U, C3 = C1 + ArmLengthV·V;
    sides S1 = C1→C2, S2 = C2→C3, S3 = C3→C1 (counter-clockwise about U×V).
    """
    au = units.si(b.arm_length_u) / frame.factor
    av = units.si(b.arm_length_v) / frame.factor
    o = (b.origin.x, b.origin.y, b.origin.z)
    c1 = o
    c2 = tuple(o[i] + au * frame.u[i] for i in range(3))
    c3 = tuple(o[i] + av * frame.v[i] for i in range(3))
    out: list[IrBracketSupport] = []
    for k, (s, e) in enumerate(((c1, c2), (c2, c3), (c3, c1)), start=1):
        length = math.dist(s, e)
        line = IrLine3D(curve_length=Quantity(length, frame.unit), id=f"{b.id}_s{k}",
                        start=IrPoint3D(*s, frame.unit), end=IrPoint3D(*e, frame.unit))
        out.append(IrBracketSupport(position=k, ref=IrLimitedByRef(
            ref_type="FreeEdgeCurve3D", local_ref="", curve=line)))
    return out


def _mm(value: float) -> str:
    return f"{round(value * 1000.0, 3):g}"


def build_bracket_catalogue(ir: IrVessel, *, tol: float = 1e-6,
                            min_count: int = 1) -> CatalogueReport:
    """Group identical parametric brackets of *ir* into ``ir.bracket_catalogue``.

    *tol* bounds |U·V| and every coordinate / parameter difference in SI
    units (m); *min_count* is the minimum group size that becomes an entry.
    """
    if min_count < 1:
        raise ConversionError(f"min_count must be >= 1, got {min_count}")
    units = _Units(ir)
    report = CatalogueReport()
    groups: list[list[_Candidate]] = []
    for b in ir.brackets.values():
        found = _candidate(b, units, tol)
        if found is None:
            continue
        if isinstance(found, str):
            report.skipped.append(SkippedBracket(b.id, found))
            continue
        for group in groups:
            first = group[0]
            if (first.param_exact == found.param_exact
                    and first.contour_exact == found.contour_exact
                    and _close(first.param_nums, found.param_nums, tol)
                    and _close(first.contour_nums, found.contour_nums, tol)):
                group.append(found)
                break
        else:
            groups.append([found])

    accepted = [g for g in groups if len(g) >= min_count]
    for group in groups:
        if len(group) >= min_count:
            continue
        # same parameters as an accepted entry but another contour → mismatch
        same_params = any(a[0].param_exact == group[0].param_exact
                          and _close(a[0].param_nums, group[0].param_nums, tol)
                          for a in accepted)
        reason = "contour_mismatch" if same_params else "below_min_count"
        report.skipped.extend(SkippedBracket(c.bracket.id, reason) for c in group)
    if not accepted:
        logger.info("Bracket catalogue: no entries ({} skipped)", len(report.skipped))
        return report

    catalogue = ir.bracket_catalogue or IrBracketCatalogue(id=CATALOGUE_ID, name="BracketCatalogue")
    for n, group in enumerate(accepted, start=1):
        first = group[0]
        b = first.bracket
        members = sorted(c.bracket.id for c in group)
        entry_id = f"cbkt_{n}"
        name = f"CB_{_mm(units.si(b.arm_length_u))}x{_mm(units.si(b.arm_length_v))}_{n}"
        guid = str(uuid.uuid5(_GUID_NAMESPACE, "|".join(members)))
        catalogue.brackets[entry_id] = IrCatalogueBracket(
            id=entry_id, name=name, guidref=guid,
            arm_length_u=b.arm_length_u, arm_length_v=b.arm_length_v,
            unose=b.unose, vnose=b.vnose, free_edge_radius=b.free_edge_radius,
            number_of_supports=b.number_of_supports, bracket_shape=b.bracket_shape,
            feature_cope=b.feature_cope, bracket_copes=list(b.bracket_copes),
            origin=IrPoint3D(0.0, 0.0, 0.0, first.frame.unit),
            udirection=IrVector3D(1.0, 0.0, 0.0), vdirection=IrVector3D(0.0, 1.0, 0.0),
            outer_contour=first.contour)
        for c in group:
            inst = c.bracket
            inst.catalogue_bracket_ref = Ref(local_ref=entry_id, guidref=guid)
            inst.transformation = IrTransformation(
                origin=inst.origin, primary_axis=IrVector3D(*c.frame.u),
                secondary_axis=IrVector3D(*c.frame.v))
            inst.parameters_from_catalogue = True
            if inst.plane is not None:
                inst.plane = None
                report.dropped_planes.append(inst.id)
            if not inst.supports:
                inst.supports = _supports(inst, c.frame, units)
                report.synthesized_supports.append(inst.id)
        report.entries.append(CatalogueEntry(entry_id, name, guid,
                                             tuple(c.bracket.id for c in group)))
    ir.bracket_catalogue = catalogue
    logger.info("Bracket catalogue: {} entries, {} instances, {} skipped",
                len(report.entries), report.instance_count, len(report.skipped))
    return report
