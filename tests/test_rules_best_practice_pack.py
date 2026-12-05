"""Catalogue-integrity tests for the built-in best_practice rule pack."""
from __future__ import annotations

from ocx_rules.catalogue import resolve_custom
from ocx_rules.model import Severity
from ocx_rules.packs.best_practice import load_pack

EXPECTED_CATEGORIES = {
    "identity": 5,
    "document": 5,
    "references": 8,
    "curves_surfaces": 6,
    "topology": 12,
    "properties": 5,
}


class TestBestPracticePack:
    def test_loads_41_rules(self):
        pack = load_pack()
        assert pack.name == "best_practice"
        assert len(pack.rules) == 41

    def test_category_counts(self):
        pack = load_pack()
        counts: dict[str, int] = {}
        for spec in pack.rules:
            counts[spec.category] = counts.get(spec.category, 0) + 1
        assert counts == EXPECTED_CATEGORIES

    def test_ids_unique_and_well_formed(self):
        pack = load_pack()
        ids = [s.rule_id for s in pack.rules]
        assert len(ids) == len(set(ids))
        assert all(i.startswith("OCX-") for i in ids)

    def test_every_rule_has_source_and_description(self):
        for spec in load_pack().rules:
            assert spec.source, spec.rule_id
            assert spec.description, spec.rule_id

    def test_severities_valid(self):
        for spec in load_pack().rules:
            assert isinstance(spec.severity, Severity)

    def test_custom_checks_importable(self):
        for spec in load_pack().rules:
            if spec.check.custom is not None:
                assert callable(resolve_custom(spec.check.custom)), spec.rule_id

    def test_geometry_rules_declare_geometry_requirement(self):
        for spec in load_pack().rules:
            if spec.category in ("topology", "properties"):
                assert "geometry" in spec.requires or "ir" in spec.requires, spec.rule_id

    def test_schema_markers(self):
        pack = load_pack()
        by_id = {r.rule_id: r for r in pack.rules}
        assert by_id["OCX-PROP-004"].schemas == frozenset({"3.2", "3.3"})
        restricted = [r.rule_id for r in pack.rules
                      if r.rule_id != "OCX-PROP-004" and r.schemas is not None]
        assert restricted == []

    def test_ref_002_counts_plates_inside_composed_of(self):
        pack = load_pack()
        by_id = {r.rule_id: r for r in pack.rules}
        assert by_id["OCX-REF-002"].params["child"] == "ocx:ComposedOf/ocx:Plate"

    def test_geo_005_declares_center_tolerance(self):
        pack = load_pack()
        by_id = {r.rule_id: r for r in pack.rules}
        assert by_id["OCX-GEO-005"].params["center_tolerance_mm"] == 1.0

    def test_geo_006_declares_on_surface_tolerance(self):
        by_id = {r.rule_id: r for r in load_pack().rules}
        spec = by_id["OCX-GEO-006"]
        assert spec.params["on_surface_tolerance_mm"] == 1.0
        assert spec.severity is Severity.ERROR
        assert "geometry" in spec.requires

    def test_plausibility_rule_defaults(self):
        by_id = {r.rule_id: r for r in load_pack().rules}
        assert by_id["OCX-TOP-010"].params["position_tolerance_mm"] == 50.0
        assert by_id["OCX-TOP-011"].severity is Severity.ERROR
        assert by_id["OCX-TOP-012"].severity is Severity.WARNING
        assert by_id["OCX-TOP-012"].params["warn_angle_deg"] == 30.0
        assert by_id["OCX-PROP-006"].params["min_parts"] == 3

    def test_prop_005_removed_for_false_positives(self):
        assert "OCX-PROP-005" not in {r.rule_id for r in load_pack().rules}
