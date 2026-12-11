"""Tests for RuleManager: discovery, filtering, execution semantics."""
from __future__ import annotations

from pathlib import Path

import pytest
from ocx_rules.config import ConfigError, RuleConfig
from ocx_rules.context import ValidationContext
from ocx_rules.manager import RuleManager
from ocx_rules.model import (
    CheckNotImplemented,
    CheckOutcome,
    CheckRef,
    Finding,
    RulePack,
    RuleSpec,
    RuleStatus,
    Severity,
    Unchecked,
)

# --- helper checks used via CheckRef(custom=...) -----------------------------

def check_passes(context, params):
    return []


def check_fails(context, params):
    return [Finding(message="violation", element_id="e1")]


def check_crashes(context, params):
    raise RuntimeError("kaboom")


def check_stub(context, params):
    raise CheckNotImplemented("later")


def check_outcome_pass_with_unchecked(context, params):
    return CheckOutcome(unchecked=(Unchecked("no surface", "e9", "g9"),))


def check_outcome_fail_with_unchecked(context, params):
    return CheckOutcome(findings=(Finding(message="violation", element_id="e1"),),
                        unchecked=(Unchecked("no surface", "e9"),))


def check_generator(context, params):
    yield Finding(message="from generator")


_HERE = "tests.test_rules_manager"


def _spec(rule_id, custom, requires=frozenset({"xml"}), category="identity",
          severity=Severity.ERROR, schemas=None):
    return RuleSpec(
        rule_id=rule_id, title=rule_id, description="d", category=category,
        severity=severity, source="unittest", requires=requires,
        check=CheckRef(custom=f"{_HERE}:{custom}"), params={}, schemas=schemas)


def _pack(*specs):
    return RulePack(name="test", version="0", rules=tuple(specs))


@pytest.fixture()
def context(stub_dir_310: Path) -> ValidationContext:
    return ValidationContext(stub_dir_310 / "ocxxml.3docx")


class TestExecution:
    def test_statuses(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-PASS", "check_passes"),
            _spec("R-FAIL", "check_fails"),
            _spec("R-CRASH", "check_crashes"),
            _spec("R-STUB", "check_stub"),
        )])
        by_id = {r.spec.rule_id: r for r in manager.run(context)}
        assert by_id["R-PASS"].status is RuleStatus.PASSED
        assert by_id["R-FAIL"].status is RuleStatus.FAILED
        assert by_id["R-FAIL"].findings[0].message == "violation"
        assert by_id["R-CRASH"].status is RuleStatus.CRASHED
        assert "kaboom" in by_id["R-CRASH"].reason
        assert by_id["R-STUB"].status is RuleStatus.NOT_IMPLEMENTED

    def test_crash_does_not_abort_run(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-CRASH", "check_crashes"), _spec("R-PASS", "check_passes"))])
        results = manager.run(context)
        assert [r.status for r in results] == [RuleStatus.CRASHED, RuleStatus.PASSED]

    def test_unsatisfied_xml_requirement_skips(self, tmp_path):
        manager = RuleManager(packs=[_pack(_spec("R-PASS", "check_passes"))])
        results = manager.run(ValidationContext(tmp_path / "nope.3docx"))
        assert results[0].status is RuleStatus.SKIPPED
        assert results[0].reason

    def test_unsatisfied_ir_requirement_skips(self, context, monkeypatch):
        import ocx_rules.context as context_mod
        monkeypatch.setattr(
            context_mod, "_build_vessel",
            lambda p: (_ for _ in ()).throw(ValueError("no IR")))
        manager = RuleManager(packs=[_pack(
            _spec("R-IR", "check_passes", requires=frozenset({"ir"})))])
        results = manager.run(context)
        assert results[0].status is RuleStatus.SKIPPED

    def test_filter_by_category_and_rule_id(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-A", "check_passes", category="identity"),
            _spec("R-B", "check_passes", category="topology"),
        )])
        assert [r.spec.rule_id for r in manager.run(context, category="topology")] == ["R-B"]
        assert [r.spec.rule_id for r in manager.run(context, rule_id="R-A")] == ["R-A"]

    def test_unknown_rule_id_raises(self, context):
        cfg = RuleConfig(disabled=frozenset({"R-B"}))
        manager = RuleManager(config=cfg, packs=[_pack(
            _spec("R-A", "check_passes"), _spec("R-B", "check_passes"))])
        with pytest.raises(ConfigError, match="OCX-GONE"):
            manager.run(context, rule_id=["R-A", "OCX-GONE"])
        # a known but disabled rule is not "unknown": it just runs nothing
        assert manager.run(context, rule_id="R-B") == []

    def test_config_disable_and_override(self, context):
        cfg = RuleConfig(disabled=frozenset({"R-B"}),
                         overrides={"R-A": {"severity": "info"}})
        manager = RuleManager(config=cfg, packs=[_pack(
            _spec("R-A", "check_passes"), _spec("R-B", "check_passes"))])
        results = manager.run(context)
        assert [r.spec.rule_id for r in results] == ["R-A"]
        assert results[0].spec.severity is Severity.INFO

    def test_check_outcome_unchecked_does_not_change_status(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-OK", "check_outcome_pass_with_unchecked"),
            _spec("R-BAD", "check_outcome_fail_with_unchecked"),
        )])
        by_id = {r.spec.rule_id: r for r in manager.run(context)}
        ok, bad = by_id["R-OK"], by_id["R-BAD"]
        assert ok.status is RuleStatus.PASSED
        assert ok.findings == ()
        assert ok.unchecked == (Unchecked("no surface", "e9", "g9"),)
        assert bad.status is RuleStatus.FAILED
        assert bad.findings[0].message == "violation"
        assert bad.unchecked == (Unchecked("no surface", "e9"),)

    def test_plain_iterable_wrapped(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-GEN", "check_generator"), _spec("R-PASS", "check_passes"))])
        by_id = {r.spec.rule_id: r for r in manager.run(context)}
        assert by_id["R-GEN"].status is RuleStatus.FAILED
        assert by_id["R-GEN"].findings[0].message == "from generator"
        assert by_id["R-GEN"].unchecked == ()
        assert by_id["R-PASS"].status is RuleStatus.PASSED

    def test_non_run_statuses_carry_no_unchecked(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-CRASH", "check_crashes"), _spec("R-STUB", "check_stub"))])
        assert all(r.unchecked == () for r in manager.run(context))


class TestSchemaApplicability:
    def test_matching_schema_runs(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-NEW", "check_passes", schemas=frozenset({"3.1", "3.2"})))])
        (result,) = manager.run(context)
        assert result.status is RuleStatus.PASSED

    def test_non_matching_schema_skips(self, context):
        manager = RuleManager(packs=[_pack(
            _spec("R-NEW", "check_passes", schemas=frozenset({"3.2", "3.3"})))])
        (result,) = manager.run(context)
        assert result.status is RuleStatus.SKIPPED
        assert result.reason == "not applicable to schema 3.1.0"

    def test_unknown_version_skips_restricted_rule(self, tmp_path):
        doc = tmp_path / "nov.3docx"
        doc.write_text("<root><a/></root>")
        ctx = ValidationContext(doc)
        manager = RuleManager(packs=[_pack(
            _spec("R-NEW", "check_passes", requires=frozenset(),
                  schemas=frozenset({"3.2"})))])
        (result,) = manager.run(ctx)
        assert result.status is RuleStatus.SKIPPED
        assert result.reason == "schema version unknown"

    def test_unrestricted_rule_ignores_unknown_version(self, tmp_path):
        doc = tmp_path / "nov.3docx"
        doc.write_text("<root><a/></root>")
        ctx = ValidationContext(doc)
        manager = RuleManager(packs=[_pack(
            _spec("R-ANY", "check_passes", requires=frozenset()))])
        (result,) = manager.run(ctx)
        assert result.status is RuleStatus.PASSED


class TestDiscovery:
    def test_entry_point_discovery_finds_best_practice_pack(self):
        packs = RuleManager().discover()
        assert "best_practice" in [p.name for p in packs]

    def test_duplicate_rule_ids_across_packs_rejected(self):
        from ocx_rules.catalogue import CatalogueError
        manager = RuleManager(packs=[
            _pack(_spec("R-DUP", "check_passes")),
            _pack(_spec("R-DUP", "check_passes")),
        ])
        with pytest.raises(CatalogueError, match="R-DUP"):
            manager.rules()
