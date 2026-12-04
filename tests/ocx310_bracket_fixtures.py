"""An in-code OCX 3.1.0 model with brackets, for the 3.3.0rc1 catalogue tests.

The full 3.1.0 stub (TR02_TC01) gets four parametric brackets injected into
the ``ComposedOf`` of panel ``ID46``: two of design A, one of design B and
one non-orthogonal bracket. Coordinates are in mm (unit ``u2``).
"""
from __future__ import annotations

from pathlib import Path

DATA = Path(__file__).parent / "data"
STUB_310 = DATA / "ocx_310_stubs" / "ocxxml.3docx"
MATERIAL_ID = "ID72"
MATERIAL_GUID = "{20882DD9-9BFE-4F1A-8C01-15AED90C6204}"

Vec = tuple[float, float, float]

# (id, origin, U, V, arm U, arm V) — A twice, B once, one non-orthogonal
BRACKETS: tuple[tuple[str, Vec, Vec, Vec, float, float], ...] = (
    ("BKA1", (1000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), 300.0, 300.0),
    ("BKA2", (4000.0, 2000.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), 300.0, 300.0),
    ("BKB1", (6000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), 400.0, 250.0),
    ("BKX1", (8000.0, 2000.0, 0.0), (1.0, 0.0, 0.0), (0.6, 0.0, 0.8), 300.0, 300.0),
)
CATALOGUED = ("BKA1", "BKA2", "BKB1")
NON_ORTHOGONAL = "BKX1"


def _add(a: Vec, b: Vec, s: float = 1.0) -> Vec:
    return (a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2])


def _xyz(p: Vec) -> str:
    return " ".join(repr(round(c, 9)) for c in p)


def _line(lid: str, s: Vec, e: Vec) -> str:
    length = sum((e[i] - s[i]) ** 2 for i in range(3)) ** 0.5
    return f"""
          <ocx:Line3D id="{lid}" is2D="false">
            <ocx:CurveLength numericvalue="{length!r}" unit="u2"/>
            <ocx:StartPoint coordinates="{_xyz(s)}" unit="u2"/>
            <ocx:EndPoint coordinates="{_xyz(e)}" unit="u2"/>
          </ocx:Line3D>"""


def bracket_xml(bid: str, origin: Vec, u: Vec, v: Vec, arm_u: float, arm_v: float) -> str:
    """A 3.1.0 parametric bracket with a triangular contour C1→C2→C3→C1."""
    c1, c2, c3 = origin, _add(origin, u, arm_u), _add(origin, v, arm_v)
    normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return f"""
        <ocx:Bracket id="{bid}" ocx:GUIDRef="{{00000000-0000-4000-8000-{bid.encode().hex():0>12}}}">
          <ocx:PhysicalProperties>
            <ocx:DryWeight numericvalue="3.5" unit="u8"/>
            <ocx:CenterOfGravity coordinates="{_xyz(c1)}" unit="u2"/>
          </ocx:PhysicalProperties>
          <ocx:BracketParameters ocx:hasEdgeReinforcement="false">
            <ocx:ArmLengthU numericvalue="{arm_u!r}" unit="u2"/>
            <ocx:ArmLengthV numericvalue="{arm_v!r}" unit="u2"/>
            <ocx:UDirection direction="{_xyz(u)}"/>
            <ocx:VDirection direction="{_xyz(v)}"/>
            <ocx:Origin coordinates="{_xyz(origin)}" unit="u2"/>
          </ocx:BracketParameters>
          <ocx:PlateMaterial localRef="{MATERIAL_ID}" ocx:GUIDRef="{MATERIAL_GUID}" ocx:refType="ocx:Material">
            <ocx:Thickness numericvalue="10.0" unit="u2"/>
          </ocx:PlateMaterial>
          <ocx:Offset numericvalue="0.0" unit="u2"/>
          <ocx:OuterContour>{_line(bid + "_l1", c1, c2)}{_line(bid + "_l2", c2, c3)}{_line(bid + "_l3", c3, c1)}
          </ocx:OuterContour>
          <ocx:UnboundedGeometry>
            <ocx:Plane3D id="{bid}_pl">
              <ocx:Origin coordinates="{_xyz(origin)}" unit="u2"/>
              <ocx:Normal direction="{_xyz(normal)}"/>
            </ocx:Plane3D>
          </ocx:UnboundedGeometry>
        </ocx:Bracket>"""


def model_310_with_brackets() -> str:
    """The 3.1.0 full stub with :data:`BRACKETS` in panel ``ID46``'s ``ComposedOf``."""
    text = STUB_310.read_text(encoding="utf-8")
    brackets = "".join(bracket_xml(*b) for b in BRACKETS)
    marker = "</ocx:ComposedOf>"
    assert text.count(marker) == 1
    return text.replace(marker, brackets + "\n            " + marker)


def write_model_310_with_brackets(path: Path) -> Path:
    path.write_text(model_310_with_brackets(), encoding="utf-8")
    return path
