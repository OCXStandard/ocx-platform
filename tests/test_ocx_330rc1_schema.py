"""XSD tests for the vendored OCX 3.3.0rc1 (draft) schema."""
from __future__ import annotations

import re

from ocx_model_core.validation.schema import SUPPORTED_VERSIONS, load_schema, validate_schema

from tests.ocx330rc1_fixtures import (
    bracket,
    brackets_model,
    catalogue_bracket,
    catalogue_xml,
    first_gridref,
    inject_bracket,
    inject_class_catalogue,
    misc_model,
    params,
    plate_ref,
    stub_330rc1,
    write_model,
)


def _assert_valid(result) -> None:
    messages = "; ".join(e.message for e in result.errors[:5])
    assert result.valid, f"expected valid, got {result.error_count} error(s): {messages}"


def _validate(tmp_path, text):
    return validate_schema(write_model(tmp_path, text))


def test_rc1_schema_registered_and_stale_330_dropped():
    assert SUPPORTED_VERSIONS["3.3.0rc1"] == "ocx_330rc1"
    assert "3.3.0" not in SUPPORTED_VERSIONS
    assert load_schema("3.3.0rc1") is not None


def test_relabelled_320_stub_is_valid(tmp_path):
    result = _validate(tmp_path, stub_330rc1())
    assert result.schema_version == "3.3.0rc1"
    _assert_valid(result)


def test_brackets_fixture_is_valid(tmp_path):
    _assert_valid(_validate(tmp_path, brackets_model()))


def test_misc_fixture_is_valid(tmp_path):
    _assert_valid(_validate(tmp_path, misc_model()))


def test_support2_without_support1_is_invalid(tmp_path):
    topology = f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
    text = inject_bracket(stub_330rc1(), bracket("bad", params(), topology))
    assert _validate(tmp_path, text).valid is False


def test_gridref_is_not_a_valid_support(tmp_path):
    text = stub_330rc1()
    topology = (
        f"<ocx:Support1Limit>{first_gridref(text)}</ocx:Support1Limit>"
        f"<ocx:Support2Limit>{plate_ref()}</ocx:Support2Limit>"
        f"<ocx:Support3Limit>{plate_ref()}</ocx:Support3Limit>"
    )
    text = inject_bracket(text, bracket("bad", params(), topology))
    assert _validate(tmp_path, text).valid is False


def test_non_enum_bracket_shape_is_invalid(tmp_path):
    text = inject_bracket(
        stub_330rc1(), bracket("bad", params(extra_attrs=' bracketShape="Circular"'))
    )
    assert _validate(tmp_path, text).valid is False


def test_bracket_cope_corner_above_five_is_invalid(tmp_path):
    cope = (
        '<ocx:BracketCope corner="6">'
        '<ocx:CopeRadius numericvalue="0.03" unit="Um"/></ocx:BracketCope>'
    )
    text = inject_bracket(stub_330rc1(), bracket("bad", params(cope)))
    assert _validate(tmp_path, text).valid is False


def test_catalogue_occurrence_requires_transformation(tmp_path):
    occurrence = re.sub(
        r"<ocx:Transformation>.*?</ocx:Transformation>",
        "",
        catalogue_bracket("bad"),
        flags=re.DOTALL,
    )
    text = inject_class_catalogue(stub_330rc1(), catalogue_xml())
    text = inject_bracket(text, occurrence)
    assert _validate(tmp_path, text).valid is False
