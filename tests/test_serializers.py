"""OCX 3.2.0 serializer: minimal-write overlay, additions and deletions."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
from ocx_model_core.builders.factory import get_builder
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import Quantity
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.base import OWNED_COLLECTIONS, OverlayStats
from ocx_model_core.serializers.mappers import section_choice_attr
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer, _index
from ocx_model_core.upgrade.engine import Upgrader
from xsdata.formats.dataclass.serializers import XmlSerializer

# 3.1.0 model: 1 plate (inherited functionType), 6 stiffeners, 12 sections, 1 material
MODEL = Path(__file__).parent / "data" / "integrity" / "TR02_TC04_ai3dx.3docx"


@pytest.fixture()
def model():
    root = OcxParser().parse(str(MODEL))
    ir = get_builder(root.schema_version).build(root)
    baseline = {c: copy.deepcopy(getattr(ir, c)) for c in OWNED_COLLECTIONS}
    return ir, baseline, Upgrader(root.schema_version).upgrade(root)


def _xml(obj) -> str:
    return XmlSerializer().render(obj)


def test_unchanged_ir_leaves_skeleton_untouched(model):
    ir, baseline, skeleton = model
    before = _xml(skeleton)
    assert OcxV32Serializer().serialize(ir, baseline, skeleton) == OverlayStats(0, 0, 0)
    assert _xml(skeleton) == before


def test_thickness_edit_keeps_its_unit(model):
    ir, baseline, skeleton = model
    pid = next(iter(ir.plates))
    unit = ir.plates[pid].thickness.unit
    ir.plates[pid].thickness = Quantity(99.0, unit)
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).overlaid == 1
    thickness = _index(skeleton)[("plates", pid)].binding.plate_material.thickness
    assert (thickness.numericvalue, thickness.unit) == (99.0, unit)


def test_inherited_function_type_is_not_written(model):
    ir, baseline, skeleton = model
    plate = next(iter(ir.plates.values()))
    assert plate.function_type_inherited
    binding = _index(skeleton)[("plates", plate.id)].binding
    before = binding.function_type
    plate.function_type = "changed on the panel"
    OcxV32Serializer().serialize(ir, baseline, skeleton)
    assert binding.function_type == before


def test_material_is_added_to_the_catalogue(model):
    ir, baseline, skeleton = model
    new = copy.deepcopy(next(iter(ir.materials.values())))
    new.id, new.guidref, new.grade = "m_new", None, "AH"
    ir.materials["m_new"] = new
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).added == 1
    steel = _index(skeleton)[("materials", "m_new")].binding
    assert type(steel).__name__ == "Steel"
    assert steel.grade.value == "AH"
    assert steel.density.numericvalue == new.density.value


def test_section_is_added_to_the_catalogue(model):
    ir, baseline, skeleton = model
    src = next(s for k, s in ir.sections.items() if s.id == k)
    new = copy.deepcopy(src)
    new.id, new.guidref = "s_new", None
    ir.sections["s_new"] = new
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).added == 1
    bar = _index(skeleton)[("sections", "s_new")].binding
    shape = getattr(bar, section_choice_attr(src.section_type))
    assert shape.height.numericvalue == src.height.value


def test_structural_part_cannot_be_added(model):
    ir, baseline, skeleton = model
    new = copy.deepcopy(next(iter(ir.plates.values())))
    new.id = "p_new"
    ir.plates["p_new"] = new
    with pytest.raises(ConversionError, match="structural parts cannot be created"):
        OcxV32Serializer().serialize(ir, baseline, skeleton)


def test_deleted_stiffener_is_removed(model):
    ir, baseline, skeleton = model
    sid = next(iter(ir.stiffeners))
    del ir.stiffeners[sid]
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).removed == 1
    assert ("stiffeners", sid) not in _index(skeleton)


def test_cleared_material_ref_keeps_plate_material(model):
    ir, baseline, skeleton = model
    pid = next(iter(ir.plates))
    ir.plates[pid].material_ref = None
    OcxV32Serializer().serialize(ir, baseline, skeleton)
    pm = _index(skeleton)[("plates", pid)].binding.plate_material
    assert pm is not None
    assert pm.local_ref is None
    assert pm.thickness is not None


def _panel_with_children(ir, skeleton):
    index = _index(skeleton)
    for pid in ir.panels:
        children = [k for k in _index(index[("panels", pid)].binding) if k != ("panels", pid)]
        if children:
            return pid, children
    pytest.skip("model has no panel with children")


def test_removing_panel_with_live_children_is_refused(model):
    ir, baseline, skeleton = model
    pid, _ = _panel_with_children(ir, skeleton)
    del ir.panels[pid]
    before = _xml(skeleton)
    with pytest.raises(ConversionError, match="still contains"):
        OcxV32Serializer().serialize(ir, baseline, skeleton)
    assert _xml(skeleton) == before


def test_removing_panel_with_its_children(model):
    ir, baseline, skeleton = model
    pid, children = _panel_with_children(ir, skeleton)
    del ir.panels[pid]
    for kind, cid in children:
        getattr(ir, kind).pop(cid, None)
    assert OcxV32Serializer().serialize(ir, baseline, skeleton).removed >= 1
    assert ("panels", pid) not in _index(skeleton)


@pytest.mark.parametrize(("section_type", "attr"), [
    ("FlatBar", "flat_bar"), ("LBarOF", "lbar_of"), ("UBar", "ubar"), ("Unknown", None)])
def test_section_choice_attr(section_type, attr):
    assert section_choice_attr(section_type) == attr
