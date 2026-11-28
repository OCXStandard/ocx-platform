"""Serialize a dataset to TriG or N-Quads without leaving partial files behind."""

from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path

from rdflib import Dataset, Literal
from rdflib.plugins.serializers.trig import TrigSerializer

FORMATS = ("trig", "nquads")
_SUFFIXES = {".trig": "trig", ".nq": "nquads"}


class _ExactTrigSerializer(TrigSerializer):
    """TriG with every typed literal written as ``"lexical"^^datatype``.

    rdflib's Turtle shorthand rewrites lexical forms (``"355000000"^^xsd:decimal``
    becomes ``355000000.0``), but a literal must equal the hashed canonical value
    digit for digit and TriG must carry the same quads as N-Quads.
    """

    def label(self, node, position):
        if isinstance(node, Literal):
            return node._literal_n3(
                use_plain=False, qname_callback=lambda dt: self.get_pname(dt, False)
            )
        return super().label(node, position)


def _trig(dataset: Dataset) -> str:
    stream = BytesIO()
    _ExactTrigSerializer(dataset).serialize(stream, encoding="utf-8")
    return stream.getvalue().decode("utf-8")


def format_for(path: str | Path, fmt: str | None = None) -> str:
    """Explicit ``fmt`` if given, else from the suffix, else TriG."""
    if fmt is not None:
        if fmt not in FORMATS:
            raise ValueError(f"expected 'trig' or 'nquads', got {fmt!r}")
        return fmt
    return _SUFFIXES.get(Path(path).suffix.lower(), "trig")


def write_dataset(dataset: Dataset, path: str | Path, fmt: str) -> None:
    """Write ``dataset`` to ``path``; raises ``OSError`` and removes the temp file on failure."""
    target = Path(path)
    text = _trig(dataset) if fmt == "trig" else dataset.serialize(format=fmt)
    if fmt == "nquads":
        # rdflib emits quads in hash order; one quad per "\n"-terminated line, so sort them.
        text = "".join(f"{line}\n" for line in sorted(filter(None, text.split("\n"))))
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temp, target)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
