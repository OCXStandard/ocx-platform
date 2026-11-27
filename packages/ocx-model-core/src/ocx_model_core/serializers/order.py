"""Restore source document order inside unbounded xs:choice groups."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from lxml import etree

from ocx_model_core.validation.schema import _SCHEMAS_DIR, _UNITSML_FILE, SUPPORTED_VERSIONS

XS = "{http://www.w3.org/2001/XMLSchema}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@lru_cache(maxsize=None)
def choice_groups(xsd_paths: tuple[Path, ...]) -> tuple[frozenset[str], ...]:
    """Element local names of every ``xs:choice maxOccurs="unbounded"``.

    Abstract head elements are expanded to their (transitive)
    substitution-group members.
    """
    trees = [etree.parse(str(p)) for p in xsd_paths]
    members: dict[str, set[str]] = defaultdict(set)
    abstract: set[str] = set()
    for el in (e for t in trees for e in t.iter(f"{XS}element")):
        name = el.get("name")
        if name is None or el.getparent().tag != f"{XS}schema":
            continue
        if el.get("abstract") == "true":
            abstract.add(name)
        head = el.get("substitutionGroup")
        if head:
            members[_local(head.split(":")[-1])].add(name)

    def expand(name: str) -> set[str]:
        out = set() if name in abstract else {name}
        for m in members.get(name, ()):
            out |= expand(m)
        return out

    groups = []
    for ch in (c for t in trees for c in t.iter(f"{XS}choice", f"{XS}sequence")):
        if ch.get("maxOccurs") != "unbounded":
            continue
        names: set[str] = set()
        for el in ch.iter(f"{XS}element"):
            ref = el.get("ref")
            if ref:
                names |= expand(ref.split(":")[-1])
        if names:
            groups.append(frozenset(names))
    # A repeated reference to an abstract head (e.g. MetallicMaterial →
    # Steel | Aluminium) interleaves its substitution members the same way.
    for el in (e for t in trees for e in t.iter(f"{XS}element")):
        ref = el.get("ref")
        if ref and el.get("maxOccurs") == "unbounded":
            names = expand(ref.split(":")[-1])
            if len(names) > 1:
                groups.append(frozenset(names))
    return tuple(groups)


def target_xsds(version: str) -> tuple[Path, ...]:
    """The bundled OCX and UnitsML XSDs of *version*."""
    folder = _SCHEMAS_DIR / SUPPORTED_VERSIONS[version]
    return (folder / "OCX_Schema.xsd", folder / _UNITSML_FILE)


def _own_key(el) -> str | None:
    # Fixed priority, independent of document attribute order (exporters differ).
    found = {_local(attr): value for attr, value in el.attrib.items()}
    for name in ("id", "localRef", "GUIDRef"):
        if name in found:
            return found[name]
    return None


def _ancestor_id(el) -> str | None:
    p = el.getparent()
    while p is not None:
        if p.get("id") is not None:
            return p.get("id")
        p = p.getparent()
    return None


def _index(root, renames: dict[tuple[str | None, str], str]) -> dict[tuple, int]:
    """(ancestor id, translated name, own key, occurrence) -> document index."""
    seen: dict[tuple, int] = defaultdict(int)
    out: dict[tuple, int] = {}
    for i, el in enumerate(root.iter(etree.Element)):
        name = _local(el.tag)
        parent = el.getparent()
        pname = _local(parent.tag) if parent is not None else None
        name = renames.get((pname, name), renames.get((None, name), name))
        base = (_ancestor_id(el), name, _own_key(el))
        k = base + (seen[base],)
        seen[base] += 1
        out[k] = i
    return out


def _keys(root) -> dict:
    seen: dict[tuple, int] = defaultdict(int)
    out: dict = {}  # element -> key; holding the proxies keeps them stable
    for el in root.iter(etree.Element):
        base = (_ancestor_id(el), _local(el.tag), _own_key(el))
        out[el] = base + (seen[base],)
        seen[base] += 1
    return out


def restore_choice_order(source_xml: bytes, output_xml: bytes, xsd_paths: tuple[Path, ...],
                         renames: dict[tuple[str | None, str], str] | None = None) -> bytes:
    """Reorder runs of choice-group siblings in *output_xml* to source order."""
    groups = choice_groups(tuple(xsd_paths))
    src_index = _index(etree.fromstring(source_xml), renames or {})
    out_root = etree.fromstring(output_xml)
    out_keys = _keys(out_root)

    for parent in list(out_root.iter(etree.Element)):
        nodes = list(parent)
        slot = {c: n for n, c in enumerate(nodes)}
        children = [c for c in nodes if isinstance(c.tag, str)]
        changed = False
        i = 0
        while i < len(children):
            name = _local(children[i].tag)
            cands = [g for g in groups if name in g]
            j = i + 1
            while cands and j < len(children):
                nxt = [g for g in cands if _local(children[j].tag) in g]
                if not nxt:
                    break
                cands, j = nxt, j + 1
            if j - i > 1 and cands:
                run = children[i:j]
                tails = [c.tail for c in run]
                order = sorted(
                    range(len(run)),
                    key=lambda k: (0, src_index[out_keys[run[k]]], k)
                    if out_keys[run[k]] in src_index else (1, k, k))
                if order != list(range(len(run))):
                    # Permute within the run's slots; tails stay with the slots.
                    for n, k in enumerate(order):
                        nodes[slot[run[n]]] = run[k]
                        run[k].tail = tails[n]
                    changed = True
            i = j
        if changed:
            parent[:] = nodes
    return etree.tostring(out_root, xml_declaration=True, encoding="utf-8")
