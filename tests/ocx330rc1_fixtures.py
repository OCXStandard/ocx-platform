"""Hand-written OCX 3.3.0rc1 fixture documents for the draft-schema tests.

Every document starts from the full 3.2.0 stub relabelled to 3.3.0rc1 (it is
valid against the draft XSD unchanged) and injects the 3.3.0 constructs
under test.
"""
from __future__ import annotations

import re
from pathlib import Path

DATA = Path(__file__).parent / "data"
STUB_320 = DATA / "ocx_320_stubs" / "ocxxml.3docx"
NS_320 = "https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
NS_330RC1 = "https://3docx.org/fileadmin//ocx_schema//V330rc1//OCX_Schema.xsd"
GUID = "12345678-1234-1234-1234-123456789012"
PLATE_ID = "nplcid22"  # a vessel-level Plate in the 3.2.0 stub
PLATE_GUID = "f1e1b556-0a12-4d49-a127-bb539dbc88b6"
BULB_FLAT_ID = "nplcid64"  # the BulbFlat bar section in the 3.2.0 stub

_GRIDREF_RE = re.compile(r"<ocx:GridRef\b.*?</ocx:GridRef>", re.DOTALL)

_MASS = """
<ocx:MassProperties>
  <ocx:MouldedDryWeight numericvalue="4.0" unit="UKg"/>
  <ocx:MouldedCenterOfGravity coordinates="0.75 4.97 1.61" unit="Um"/>
  <ocx:PhysicalDryWeight numericvalue="4.0" unit="UKg"/>
  <ocx:PhysicalCenterOfGravity coordinates="0.75 4.97 1.61" unit="Um"/>
</ocx:MassProperties>"""

# localRef must resolve: nplcid21 is a material in the 3.2.0 full stub.
_MATERIAL = f"""
<ocx:PlateMaterial localRef="nplcid21" ocx:GUIDRef="{GUID}" ocx:refType="ocx:Material">
  <ocx:Thickness numericvalue="0.01" unit="Um"/>
</ocx:PlateMaterial>"""


def stub_330rc1() -> str:
    """The full 3.2.0 stub relabelled to the 3.3.0rc1 namespace and version."""
    text = STUB_320.read_text(encoding="utf-8")
    return text.replace(NS_320, NS_330RC1).replace(
        'schemaVersion="3.2.0"', 'schemaVersion="3.3.0rc1"'
    )


def contour(pid: str) -> str:
    """A closed outer contour (copied from the 3.2.0 bracket stub)."""
    return f"""
<ocx:OuterContour>
  <ocx:CompositeCurve3D id="{pid}_oc" is2D="false">
    <ocx:CurveLength numericvalue="1.0260326" unit="Um"/>
    <ocx:Line3D id="{pid}_l1" is2D="false">
      <ocx:CurveLength numericvalue="0.27" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.053445 1.4999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 4.783445 1.4999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l2" is2D="false">
      <ocx:CurveLength numericvalue="0.025" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 4.783445 1.4999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 4.783445 1.5249375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l3" is2D="false">
      <ocx:CurveLength numericvalue="0.3889087" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 4.783445 1.5249375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.058445 1.7999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l4" is2D="false">
      <ocx:CurveLength numericvalue="0.025" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.058445 1.7999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.083445 1.7999375" unit="Um"/>
    </ocx:Line3D>
    <ocx:Line3D id="{pid}_l5" is2D="false">
      <ocx:CurveLength numericvalue="0.27" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.083445 1.7999375" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.083445 1.5299375" unit="Um"/>
    </ocx:Line3D>
    <ocx:CircumArc3D id="{pid}_a6" is2D="false">
      <ocx:CurveLength numericvalue="0.0471239" unit="Um"/>
      <ocx:StartPoint coordinates="0.750005 5.083445 1.5299375" unit="Um"/>
      <ocx:IntermediatePoint coordinates="0.750005 5.0622318 1.5211507" unit="Um"/>
      <ocx:EndPoint coordinates="0.750005 5.053445 1.4999375" unit="Um"/>
    </ocx:CircumArc3D>
  </ocx:CompositeCurve3D>
</ocx:OuterContour>"""


def params(
    extra_elements: str = "",
    extra_attrs: str = "",
    *,
    tag: str = "BracketParameters",
) -> str:
    """BracketParameters (or CatalogueBracketParameters when *tag* says so).

    *extra_elements* go after Origin, i.e. Unose/Vnose/FreeEdgeRadius/copes
    and (BracketParameters only) FlangeEdgeReinforcement, in schema order.
    """
    er = ' ocx:hasEdgeReinforcement="false"' if tag == "BracketParameters" else ""
    return f"""
<ocx:{tag}{er} numberOfSupports="3"{extra_attrs}>
  <ocx:ArmLengthU numericvalue="0.3" unit="Um"/>
  <ocx:ArmLengthV numericvalue="0.25" unit="Um"/>
  <ocx:UDirection direction="0.0 -1.0 0.0"/>
  <ocx:VDirection direction="0.0 0.0 1.0"/>
  <ocx:Origin coordinates="0.750005 5.083445 1.499938" unit="Um"/>
  {extra_elements}
</ocx:{tag}>"""


COPES = (
    '<ocx:Unose numericvalue="0.02" unit="Um"/>'
    '<ocx:BracketCope corner="1"><ocx:CopeRadius numericvalue="0.03" unit="Um"/>'
    "</ocx:BracketCope>"
    '<ocx:BracketCope corner="2"><ocx:CopeRadius numericvalue="0.05" unit="Um"/>'
    "</ocx:BracketCope>"
)

FLANGE = (
    '<ocx:FlangeEdgeReinforcement flangeDirection="AgainstNormal">'
    '<ocx:FlangeWidth numericvalue="0.075" unit="Um"/>'
    '<ocx:Radius numericvalue="0.025" unit="Um"/>'
    '<ocx:FlangeSnipeAngle numericvalue="0.5236" unit="URad"/>'
    "</ocx:FlangeEdgeReinforcement>"
)


def plate_ref() -> str:
    return (
        f'<ocx:PlateRef localRef="{PLATE_ID}" ocx:GUIDRef="{PLATE_GUID}"'
        ' ocx:refType="ocx:Plate"/>'
    )


def supports() -> str:
    """Support1..3Limit, each a PlateRef; Support1 carries a LapDistance."""
    return (
        f"<ocx:Support1Limit>{plate_ref()}"
        '<ocx:LapDistance numericvalue="0.05" unit="Um"/></ocx:Support1Limit>'
        f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
        f"<ocx:Support3Limit>{plate_ref()}</ocx:Support3Limit>"
    )


def first_gridref(text: str) -> str:
    """A complete, valid GridRef block from the stub."""
    match = _GRIDREF_RE.search(text)
    assert match, "no GridRef in stub model"
    return match.group(0)


def bracket(pid: str, parameters: str, topology: str = "") -> str:
    """A parametric (mode 1) Bracket; *topology* goes after OuterContour."""
    return (
        f'<ocx:Bracket id="{pid}" name="Bkt {pid}" ocx:GUIDRef="{GUID}">'
        f"{_MASS}{parameters}{_MATERIAL}{contour(pid)}{topology}</ocx:Bracket>"
    )


def catalogue_xml() -> str:
    """A BracketCatalogue with one CatalogueBracket ``cbkt1``."""
    cat_params = params(
        '<ocx:FreeEdgeRadius numericvalue="0.4" unit="Um"/>',
        ' bracketShape="Rectangular"',
        tag="CatalogueBracketParameters",
    )
    return (
        '<ocx:BracketCatalogue id="bktcat330" name="Bracket catalogue">'
        f'<ocx:CatalogueBracket id="cbkt1" name="Plate-Plate 300" ocx:GUIDRef="{GUID}"'
        ' connectionKind="PlatePlate" customerCatalogRefName="VENDOR-BKT-42">'
        + cat_params
        + contour("cbkt1g")
        + "</ocx:CatalogueBracket></ocx:BracketCatalogue>"
    )


def catalogue_bracket(pid: str, local_ref: str = "cbkt1") -> str:
    """A catalogue (mode 2) Bracket occurrence referencing *local_ref*."""
    transformation = (
        "<ocx:Transformation>"
        '<ocx:Origin coordinates="0.75 5.08 1.5" unit="Um"/>'
        '<ocx:PrimaryAxis direction="0.0 -1.0 0.0"/>'
        '<ocx:SecondaryAxis direction="0.0 0.0 1.0"/>'
        "</ocx:Transformation>"
    )
    ref = (
        f'<ocx:CatalogueBracketRef localRef="{local_ref}" ocx:GUIDRef="{GUID}"'
        ' ocx:refType="ocx:CatalogueBracket"/>'
    )
    return (
        f'<ocx:Bracket id="{pid}" name="BktOcc" ocx:GUIDRef="{GUID}">'
        f"{_MASS}{ref}{transformation}{_MATERIAL}{contour(pid)}{supports()}"
        "</ocx:Bracket>"
    )


def inject_bracket(text: str, bracket_xml: str) -> str:
    assert "</ocx:Vessel>" in text
    return text.replace("</ocx:Vessel>", bracket_xml + "</ocx:Vessel>", 1)


def inject_class_catalogue(text: str, xml: str) -> str:
    """Append *xml* at the end of ClassCatalogue (the stub has no
    HoleShapeCatalogue/BracketCatalogue, so appending keeps schema order)."""
    assert "</ocx:ClassCatalogue>" in text
    return text.replace("</ocx:ClassCatalogue>", xml + "</ocx:ClassCatalogue>", 1)


ELLIPSE_HOLES = (
    '<ocx:HoleShapeCatalogue id="hsc330">'
    '<ocx:Hole2D id="hole_e1" name="Ellipse 600x400">'
    '<ocx:Ellipse id="hole_e1_p">'
    '<ocx:Height numericvalue="0.4" unit="Um"/>'
    '<ocx:Width numericvalue="0.6" unit="Um"/>'
    "</ocx:Ellipse></ocx:Hole2D></ocx:HoleShapeCatalogue>"
)


def brackets_model(catalogue_ref: str = "cbkt1") -> str:
    """Stub + parametric brackets (supports / LimitedBy) + a catalogue bracket.

    - ``bkt_sup``: Triangular, Unose + BracketCope corners 1/2, flange with
      snipe angle + direction, Support1..3Limit (PlateRef; Support1 lapped).
    - ``bkt_lim``: plain parameters, LimitedBy topology with one GridRef.
    - ``bkt_cat``: catalogue occurrence referencing *catalogue_ref*.
    """
    text = stub_330rc1()
    with_supports = bracket(
        "bkt_sup",
        params(COPES + FLANGE, ' bracketShape="Triangular"').replace(
            'ocx:hasEdgeReinforcement="false"', 'ocx:hasEdgeReinforcement="true"'
        ),
        supports(),
    )
    with_limited_by = bracket(
        "bkt_lim", params(), f"<ocx:LimitedBy>{first_gridref(text)}</ocx:LimitedBy>"
    )
    text = inject_class_catalogue(text, catalogue_xml())
    for xml in (with_supports, with_limited_by, catalogue_bracket("bkt_cat", catalogue_ref)):
        text = inject_bracket(text, xml)
    return text


def misc_model() -> str:
    """Stub with the BulbFlat using Width and an Ellipse hole using Height/Width."""
    text = stub_330rc1()
    old = '<ocx:FlangeWidth numericvalue="0.038" unit="Um"/>'
    assert old in text
    text = text.replace(old, '<ocx:Width numericvalue="0.038" unit="Um"/>', 1)
    return inject_class_catalogue(text, ELLIPSE_HOLES)


def write_model(tmp_path: Path, text: str, name: str = "model.3docx") -> Path:
    target = tmp_path / name
    target.write_text(text, encoding="utf-8")
    return target
