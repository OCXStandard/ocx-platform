"""Convert OCX 3.x models to the latest (or a given) schema version.

::

    session = open_conversion("model.3docx")   # parse, build IR, upgrade
    session.ir.plates["p1"].thickness = Quantity(14.0, "Umm")
    result = session.write("model_v320.3docx")

    convert("model.3docx", "model_v320.3docx")  # one-shot
"""
from __future__ import annotations

import copy
import os
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger
from xsdata.formats.dataclass.serializers import XmlSerializer
from xsdata.formats.dataclass.serializers.config import SerializerConfig

from ocx_model_core.builders.factory import get_builder
from ocx_model_core.catalogue.brackets import CatalogueReport, build_bracket_catalogue
from ocx_model_core.exeptions import ConversionError
from ocx_model_core.model.ir import IrVessel
from ocx_model_core.parsers.parser import OcxParser
from ocx_model_core.serializers.base import OWNED_COLLECTIONS
from ocx_model_core.serializers.factory import get_serializer, latest_version
from ocx_model_core.serializers.order import restore_choice_order, target_xsds
from ocx_model_core.upgrade.engine import (
    DroppedField,
    SynthesizedField,
    Upgrader,
    binding_module,
)
from ocx_model_core.upgrade.fillers import FilledField, Filler, load_fillers
from ocx_model_core.upgrade.fillers.units import declare_radian
from ocx_model_core.validation.schema import validate_schema

SOURCE_VERSIONS: tuple[str, ...] = ("3.0.0", "3.0.1", "3.1.0", "3.2.0")
_UNITSML_NS = "urn:oasis:names:tc:unitsml:schema:xsd:UnitsMLSchema_lite-0.9.18"


@dataclass
class ConversionResult:
    source_version: str
    target_version: str
    output: Path | None
    valid: bool | None  # None when validation was skipped
    error_count: int = 0
    overlaid: int = 0
    added: int = 0
    removed: int = 0
    dropped: list[DroppedField] = field(default_factory=list)
    synthesized: list[SynthesizedField] = field(default_factory=list)
    catalogue: CatalogueReport | None = None  # set when brackets were catalogued
    filled: list[FilledField] = field(default_factory=list)


class ConversionSession:
    """A parsed source model, its editable IR and the upgraded skeleton."""

    def __init__(self, src: str | Path, target: str = "latest",
                 fillers: Sequence[Filler] | None = None,
                 disable_fillers: Collection[str] = ()):
        if fillers is None:
            fillers = load_fillers(disable_fillers)
        self.source = Path(src)
        self.target_version = latest_version() if target == "latest" else target
        self._serializer = get_serializer(self.target_version)
        self.source_xml = self.source.read_bytes()
        root = OcxParser().parse(str(self.source))
        self.source_version = root.schema_version
        if self.source_version not in SOURCE_VERSIONS:
            raise ConversionError(
                f"unsupported source version {self.source_version!r}; "
                f"supported: {', '.join(SOURCE_VERSIONS)}")
        self.ir: IrVessel = get_builder(self.source_version).build(root)
        self.baseline = {c: copy.deepcopy(getattr(self.ir, c)) for c in OWNED_COLLECTIONS}
        upgrader = Upgrader(self.source_version, self.target_version, fillers=fillers)
        self.skeleton = upgrader.upgrade(root)
        self.dropped = list(upgrader.dropped)
        self.synthesized = list(upgrader.synthesized)
        self.filled = list(upgrader.filled)
        if upgrader.units is not None and upgrader.units.needs_radian:
            declare_radian(self.skeleton, binding_module(self.target_version))
        self._element_renames = upgrader.element_renames()
        self.catalogue: CatalogueReport | None = None
        logger.info("Opened {} ({} → {}): {} dropped, {} synthesized, {} filled", self.source,
                    self.source_version, self.target_version, len(self.dropped),
                    len(self.synthesized), len(self.filled))

    def catalogue_brackets(self, tol: float = 1e-6, min_count: int = 1) -> CatalogueReport:
        """Collect identical brackets into a BracketCatalogue (OCX 3.3+ targets).

        See :func:`ocx_model_core.catalogue.build_bracket_catalogue`; may be
        called once per session, before :meth:`write`.
        """
        m = re.match(r"(\d+)\.(\d+)", self.target_version)
        if m is None or (int(m[1]), int(m[2])) < (3, 3):
            raise ConversionError(
                f"a bracket catalogue needs an OCX 3.3 target, not {self.target_version!r}")
        if self.catalogue is not None:
            raise ConversionError("the brackets of this session are already catalogued")
        self.catalogue = build_bracket_catalogue(self.ir, tol=tol, min_count=min_count)
        return self.catalogue

    def to_xml(self) -> bytes:
        """Overlay the IR onto a copy of the skeleton and serialize it."""
        skeleton = copy.deepcopy(self.skeleton)
        self._stats = self._serializer.serialize(self.ir, self.baseline, skeleton)
        ns = type(skeleton).Meta.namespace
        # OCX namespaces double as the schema URL.
        config = SerializerConfig(indent="  ", schema_location=f"{ns} {ns}")
        xml = XmlSerializer(config=config).render(
            skeleton, ns_map={"ocx": ns, "unitsml": _UNITSML_NS})
        ordered = restore_choice_order(self.source_xml, xml.encode("utf-8"),
                                       target_xsds(self.target_version), self._element_renames)
        return self._serializer.postprocess(ordered)

    def write(self, dst: str | Path, validate: bool = True,
              force: bool = False) -> ConversionResult:
        """Write the converted model to *dst*.

        The output goes to a temporary file next to *dst*, is validated
        against the target XSD (unless *validate* is False) and is moved
        into place when valid or *force* is set; otherwise it is deleted
        and ``ConversionResult.output`` is ``None``.
        """
        dst = Path(dst)
        if dst.resolve() == self.source.resolve():
            raise ConversionError(f"output {dst} must differ from the source")
        data = self.to_xml()
        tmp = dst.with_name(f".{dst.stem}.tmp{dst.suffix}")
        tmp.write_bytes(data)
        valid: bool | None = None
        error_count = 0
        output: Path | None = None
        try:
            if validate:
                check = validate_schema(tmp)
                valid, error_count = check.valid, check.error_count
                for err in check.errors[:20]:
                    logger.error("{}:{}: {}", dst.name, err.line, err.message)
            if valid is not False or force:
                os.replace(tmp, dst)
                output = dst
        finally:
            tmp.unlink(missing_ok=True)
        return ConversionResult(
            self.source_version, self.target_version, output, valid, error_count,
            self._stats.overlaid, self._stats.added, self._stats.removed,
            list(self.dropped), list(self.synthesized), self.catalogue,
            filled=list(self.filled))


def open_conversion(src: str | Path, target: str = "latest",
                    fillers: Sequence[Filler] | None = None,
                    disable_fillers: Collection[str] = ()) -> ConversionSession:
    """Parse *src*, build its IR and upgrade its binding tree to *target*.

    *fillers* None loads all discovered fillers minus *disable_fillers*
    (``"all"`` disables every filler); an explicit sequence is used as given.
    """
    return ConversionSession(src, target, fillers=fillers, disable_fillers=disable_fillers)


def convert(src: str | Path, dst: str | Path, target: str = "latest",
            validate: bool = True, force: bool = False, bracket_catalogue: bool = False,
            catalogue_tol: float = 1e-6, min_count: int = 1,
            fillers: Sequence[Filler] | None = None,
            disable_fillers: Collection[str] = ()) -> ConversionResult:
    """Convert *src* to *target* and write it to *dst*.

    With *bracket_catalogue* identical brackets are first collected into a
    ``BracketCatalogue`` (needs an OCX 3.3 target). *fillers* /
    *disable_fillers* as in :func:`open_conversion`.
    """
    session = open_conversion(src, target, fillers=fillers, disable_fillers=disable_fillers)
    if bracket_catalogue:
        session.catalogue_brackets(tol=catalogue_tol, min_count=min_count)
    return session.write(dst, validate=validate, force=force)
