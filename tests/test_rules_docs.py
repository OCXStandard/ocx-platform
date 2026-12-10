"""Coverage test: rule documentation pages and index match the catalogue."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from ocx_rules.packs.best_practice import load_pack

DOCS = Path(__file__).resolve().parents[1] / "packages" / "ocx-rules" / "docs" / "rules"
INDEX_ROW = re.compile(
    r"^\| \[(OCX-[A-Z]+-\d{3})\]\((OCX-[A-Z]+-\d{3})\.md\) \| (.+?) \| (\w+) \| \w+ \| \w+ \|$"
)
REVIEWED_ROW = re.compile(r"^\| Reviewed \| (.+?) \|$", re.M)

RULES = {spec.rule_id: spec for spec in load_pack().rules}


def _index_rows() -> list[tuple[str, str, str, str]]:
    rows = []
    for line in (DOCS / "README.md").read_text(encoding="utf-8").splitlines():
        if m := INDEX_ROW.match(line):
            rows.append(m.groups())
    return rows


def test_every_rule_has_a_page():
    missing = sorted(rid for rid in RULES if not (DOCS / f"{rid}.md").is_file())
    assert not missing, f"rules without a documentation page: {missing}"


def test_no_page_for_unknown_rule():
    orphans = sorted(p.stem for p in DOCS.glob("OCX-*.md") if p.stem not in RULES)
    assert not orphans, f"pages for rules not in the catalogue: {orphans}"


def test_index_has_one_matching_row_per_rule():
    rows = _index_rows()
    ids = [r[0] for r in rows]
    assert sorted(ids) == sorted(RULES), "index rows do not match the catalogue"
    for rid, link, title, severity in rows:
        assert link == rid, f"{rid}: link target {link}.md"
        spec = RULES[rid]
        assert title == spec.title, f"{rid}: index title {title!r} != TOML {spec.title!r}"
        assert severity == spec.severity.value, f"{rid}: index severity {severity} != TOML"


@pytest.mark.parametrize("rule_id", sorted(RULES))
def test_page_has_reviewed_row(rule_id):
    page = DOCS / f"{rule_id}.md"
    if not page.is_file():
        pytest.skip("missing page reported by test_every_rule_has_a_page")
    m = REVIEWED_ROW.search(page.read_text(encoding="utf-8"))
    assert m, f"{rule_id}: no '| Reviewed | … |' row"
    assert m.group(1).startswith(("no", "yes")), f"{rule_id}: Reviewed = {m.group(1)!r}"
