"""Generic binding → binding up-converter (OCX 3.x → 3.2.0)."""
from __future__ import annotations

import dataclasses
import enum
import re
import sys
import types
import typing
from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any
from xml.etree.ElementTree import QName

from loguru import logger
from xsdata.formats.dataclass.models.generics import AnyElement, DerivedElement

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.parsers.dynamic_loader import DeclarationOfOcxImport, DynamicLoader
from ocx_model_core.upgrade.fillers.api import FillContext, FilledField, Filler, FillResult
from ocx_model_core.upgrade.fillers.units import UnitHelper
from ocx_model_core.upgrade.rules import (
    CHAINED_TARGETS,
    CLASS_RENAMES,
    ENUM_MAPS,
    OMIT_IF_EMPTY,
    REQUIRED_FILL,
    TARGET_VERSION,
    Drop,
    canonical_guid,
    ruleset,
)


@dataclass(frozen=True)
class DroppedField:
    """A source value with no (exact) home in the target schema.

    ``owner_id`` is the id of the nearest id-bearing binding object holding
    the field; ``owner_is_self`` is True when that object holds it directly.
    """
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str
    value: str
    reason: str


@dataclass(frozen=True)
class SynthesizedField:
    """A target-required value filled with a neutral placeholder."""
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str


def binding_module(version: str) -> types.ModuleType:
    """The versioned xsdata module, e.g. ``ocx.ocx_320.ocx_320``.

    Resolved through :class:`DynamicLoader`, so a draft binding under
    ``ocx_model_core._draft_bindings`` stands in for a module the installed
    ``ocx`` package lacks; an already loaded module is reused.
    """
    decl = DeclarationOfOcxImport("ocx", version)
    module = sys.modules.get(decl.get_declaration())
    if module is None:
        try:
            module = DynamicLoader.import_module(decl)
        except ModuleNotFoundError:
            module = None
    if module is None:
        raise ConversionError(f"no OCX {version} binding available")
    return module


def hint_members(hint: Any) -> list[Any]:
    """All non-None member types of *hint*, with ``list[...]`` unwrapped."""
    if hint is None or hint is type(None):
        return []
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        return [m for a in typing.get_args(hint) for m in hint_members(a)]
    if origin is list:
        return hint_members(typing.get_args(hint)[0])
    return [hint]


def _is_list(hint: Any) -> bool:
    origin = typing.get_origin(hint)
    if origin is list:
        return True
    if origin in (typing.Union, types.UnionType):
        return any(_is_list(a) for a in typing.get_args(hint))
    return False


def _no_default(f: dataclasses.Field) -> bool:
    return f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING


def _omit_if_empty(v: Any) -> bool:
    """*v* is an :data:`OMIT_IF_EMPTY` container with no content."""
    return (dataclasses.is_dataclass(v) and not isinstance(v, type)
            and any(c.__name__ in OMIT_IF_EMPTY for c in type(v).__mro__)
            and all(getattr(v, f.name) in (None, []) for f in dataclasses.fields(v)))


Owner = tuple[str | None, bool]


class Upgrader:
    """Copy a source binding tree into the target binding classes.

    Fields are copied by name; :mod:`rules` supplies renames, drops, enum
    value maps and required-field fills. Required target fields still
    missing are offered to the matching *fillers*
    (:mod:`ocx_model_core.upgrade.fillers`), then synthesized as
    placeholders. Any non-empty source field that is neither copied,
    renamed nor dropped raises :class:`ConversionError`.
    """

    def __init__(self, source_version: str, target_version: str = TARGET_VERSION,
                 fillers: Sequence[Filler] = (), units: UnitHelper | None = None):
        self.source_version = source_version
        self.target_version = target_version
        self.same = source_version == target_version
        self.fillers: tuple[Filler, ...] = tuple(fillers)
        self.units = units
        self.dropped: list[DroppedField] = []
        self.synthesized: list[SynthesizedField] = []
        self.filled: list[FilledField] = []
        # A chained target (3.3.0rc1) is reached via its predecessor (3.2.0).
        self._previous: Upgrader | None = None
        if self.same:
            return
        via = CHAINED_TARGETS.get(target_version)
        if via is not None and source_version != via:
            self._previous = Upgrader(source_version, via, fillers=self.fillers)
            source_version = via
        self.hop_source = source_version
        self.rules = ruleset(source_version, target_version)
        self.src = binding_module(source_version)
        self.dst = binding_module(target_version)
        self._sns = self.src.OcxXml.Meta.namespace
        self._dns = self.dst.OcxXml.Meta.namespace
        self._hints: dict[type, dict[str, Any]] = {}

    # -- public -----------------------------------------------------------

    def upgrade(self, obj: Any) -> Any:
        """Upgrade a binding object (root or any element); same version → unchanged."""
        if self.same:
            return obj
        if self.units is None:
            self.units = UnitHelper.from_units_ml(getattr(obj, "units_ml", None))
        if self._previous is not None:
            self._previous.units = self.units
            obj = self._previous.upgrade(obj)
            self.dropped[:0] = self._previous.dropped
            self.synthesized[:0] = self._previous.synthesized
            self.filled[:0] = self._previous.filled
            self._previous.dropped, self._previous.synthesized = [], []
            self._previous.filled = []
        out = self._value(obj, None, type(obj).__name__, (None, False))
        if hasattr(out, "schema_version"):
            out.schema_version = self.target_version
        return out

    def element_renames(self) -> dict[tuple[str | None, str], str]:
        """``(parent XML name | None, source XML name) → target XML name``."""
        if self.same:
            return {}
        out: dict[tuple[str | None, str], str] = {}
        for (cname, fname), new in self.rules.field_renames.items():
            src = self._xml_name(self.src, cname, fname)
            dst = self._xml_name(self.dst, cname, new)
            if src and dst and src != dst:
                parent = cname.removesuffix("T") if cname else None
                out[(parent, src)] = dst
        if self._previous is None:
            return out
        # Compose: earlier-hop renames, re-mapped through this hop's renames.
        composed = {key: out.get((key[0], mid), out.get((None, mid), mid))
                    for key, mid in self._previous.element_renames().items()}
        return {**out, **composed}

    # -- helpers ----------------------------------------------------------

    @staticmethod
    def _xml_name(module: types.ModuleType, cname: str | None, fname: str) -> str | None:
        classes = ([getattr(module, cname, None)] if cname else
                   [c for c in vars(module).values()
                    if isinstance(c, type) and dataclasses.is_dataclass(c)])
        for c in classes:
            if c is None:
                continue
            for f in dataclasses.fields(c):
                if f.name == fname:
                    return f.metadata.get("name")
        return None

    def _type_hints(self, cls: type) -> dict[str, Any]:
        if cls not in self._hints:
            self._hints[cls] = typing.get_type_hints(cls)
        return self._hints[cls]

    def _rename(self, cls: type, fname: str) -> str:
        renames = self.rules.field_renames
        for c in cls.__mro__:
            if (c.__name__, fname) in renames:
                return renames[(c.__name__, fname)]
        return renames.get((None, fname), fname)

    def _drop(self, cls: type, fname: str) -> Drop | None:
        for c in cls.__mro__:
            if (c.__name__, fname) in self.rules.drops:
                return self.rules.drops[(c.__name__, fname)]
        return None

    def _requalify(self, q: Any) -> Any:
        text = q.text if isinstance(q, QName) else q
        prefix = "{" + self._sns + "}"
        if isinstance(text, str) and text.startswith(prefix):
            return QName("{" + self._dns + "}" + text[len(prefix):])
        return q

    def _report_drop(self, path: str, owner: Owner, cls: str, fname: str,
                     value: Any, reason: str) -> None:
        rec = DroppedField(path, owner[0], owner[1], cls, fname, str(value)[:200], reason)
        logger.warning("Dropped {}.{} at {}: {} ({})", cls, fname, path, rec.value, reason)
        self.dropped.append(rec)

    # -- recursion --------------------------------------------------------

    def _value(self, v: Any, hint: Any, path: str, owner: Owner) -> Any:
        if v is None:
            return None
        if isinstance(v, list):
            return [self._value(x, hint, f"{path}[{i}]", owner) for i, x in enumerate(v)]
        if isinstance(v, enum.Enum):
            return self._enum(v, hint, path, owner)
        if isinstance(v, DerivedElement):
            qname = self._requalify(QName(v.qname)).text if v.qname else v.qname
            return DerivedElement(qname=qname, value=self._value(v.value, None, path, owner),
                                  type=v.type)
        if isinstance(v, AnyElement):
            return v
        if isinstance(v, QName):
            return self._requalify(v)
        if dataclasses.is_dataclass(v):
            return self._dataclass(v, hint, path, owner)
        return v

    def _enum(self, v: enum.Enum, hint: Any, path: str, owner: Owner) -> Any:
        name = type(v).__name__
        cands = [c for c in hint_members(hint) if isinstance(c, type) and issubclass(c, enum.Enum)]
        cls = cands[0] if len(cands) == 1 else getattr(self.dst, name, None)
        if cls is None:
            raise ConversionError(f"{path}: no target enum for {name}")
        fname = re.sub(r"\[\d+\]$", "", path.rsplit("/", 1)[-1])
        mapping = ENUM_MAPS.get(name, {})
        if v.value in mapping:
            new, exact = mapping[v.value]
            if new is None:
                self._report_drop(path, owner, name, fname, v.value,
                                  f"no {self.target_version} {name} member")
                return None
            if not exact:
                self._report_drop(path, owner, name, fname, v.value,
                                  f"approximated as {new}")
            return cls(new)
        try:
            return cls(self._requalify(v.value))
        except ValueError:
            if v.name in cls.__members__:
                return cls[v.name]
            raise ConversionError(f"{path}: {name}.{v.name} has no target value") from None

    def _target_class(self, v: Any, hint: Any, path: str) -> type:
        cands = [c for c in hint_members(hint) if dataclasses.is_dataclass(c)]
        if len(cands) == 1:
            return cands[0]
        name = type(v).__name__
        for c in cands:
            if c.__name__ == name:
                return c
        c = getattr(self.dst, CLASS_RENAMES.get(name, name), None)
        if c is not None and dataclasses.is_dataclass(c) and (not cands or c in cands):
            return c
        raise ConversionError(f"{path}: no target class for {name}")

    def _required(self, cls: type, f: dataclasses.Field) -> bool:
        if f.metadata.get("required") or _no_default(f):
            return True
        return any((c.__name__, f.name) in REQUIRED_FILL for c in cls.__mro__)

    def _synthesize(self, hint: Any, fname: str, path: str) -> Any:
        if _is_list(hint):
            return [0.0, 0.0, 0.0]
        c = hint_members(hint)[0]
        if dataclasses.is_dataclass(c):
            th = self._type_hints(c)
            return c(**{
                f.name: self._synthesize(th[f.name], f.name, f"{path}/{f.name}")
                for f in dataclasses.fields(c)
                if f.init and (f.metadata.get("required") or f.metadata.get("tokens")
                               or f.name == "unit" or _no_default(f))})
        if c is bool:
            return False
        if c in (float, int):
            return c(0)
        if c is str:
            return "Um" if fname == "unit" else ""
        raise ConversionError(f"{path}: cannot synthesize a {c!r} value")

    def _run_fillers(self, obj: Any, cls: type, kw: dict[str, Any], missing: list[str],
                     path: str, here: Owner) -> None:
        """Let matching fillers supply *missing* required fields into *kw*."""
        names = {c.__name__ for c in cls.__mro__}
        th = self._type_hints(cls)
        for filler in self.fillers:
            left = tuple(n for n in missing if n not in kw)
            if not left:
                return
            if names.isdisjoint(filler.targets):
                continue
            ctx = FillContext(obj, MappingProxyType(dict(kw)), left, cls, path, here[0],
                              self.hop_source, self.target_version, self.units)
            try:
                result = filler.fill(ctx)
            except Exception as exc:  # a plugin never fails a conversion
                logger.warning("Filler {} failed at {}: {}", filler.name, path, exc)
                continue
            if not (isinstance(result, FillResult) and isinstance(result.values, dict)
                    and isinstance(result.notes, dict)
                    and isinstance(result.warnings, (list, tuple))):
                logger.warning("Filler {} ({}) at {}: malformed result {!r}; ignored",
                               filler.name, type(filler).__name__, path, result)
                continue
            for warning in result.warnings:
                logger.warning("Filler {} at {}: {}", filler.name, path, warning)
            for name, value in result.values.items():
                if name not in left or value is None:
                    logger.debug("Filler {}: {}.{} is not missing; value ignored",
                                 filler.name, cls.__name__, name)
                    continue
                allowed = tuple(c for c in hint_members(th[name]) if isinstance(c, type))
                if not isinstance(value, allowed):
                    logger.warning("Filler {} ({}): {}.{} value of type {} is not a {}; ignored",
                                   filler.name, type(filler).__name__, cls.__name__, name,
                                   type(value).__name__, [c.__name__ for c in allowed])
                    continue
                kw[name] = value
                shown = (f"{value.numericvalue} {value.unit}"
                         if hasattr(value, "numericvalue") else str(value)[:200])
                self.filled.append(FilledField(
                    path, here[0], here[1], cls.__name__, name, shown, filler.name,
                    result.notes.get(name, ""), tuple(result.warnings)))

    def _dataclass(self, obj: Any, hint: Any, path: str, owner: Owner) -> Any:
        cls = self._target_class(obj, hint, path)
        own_id = getattr(obj, "id", None)
        here: Owner = (own_id, True) if own_id else (owner[0], False)
        th = self._type_hints(cls)
        target_fields = {f.name for f in dataclasses.fields(cls) if f.init}
        kw: dict[str, Any] = {}
        for f in dataclasses.fields(obj):
            val = getattr(obj, f.name)
            if val is None or (isinstance(val, list) and not val):
                continue
            if _omit_if_empty(val):
                continue
            name = self._rename(type(obj), f.name)
            if name == "guidref" and isinstance(val, str):
                guid = canonical_guid(val)
                if guid is None:
                    self._report_drop(path, here, type(obj).__name__, f.name, val,
                                      "GUIDRef is not a GUID")
                    continue
                if name in target_fields:
                    val = guid
            if name in target_fields:
                nv = self._value(val, th[name], f"{path}/{f.name}", here)
                if isinstance(nv, list):
                    nv = [x for x in nv if x is not None]
                # A value lost in conversion (already reported) must not be
                # written as None: leave it to the required-field pass.
                if nv is None or nv == []:
                    continue
                if _is_list(th[name]) and not isinstance(nv, list):
                    nv = [nv]
                elif not _is_list(th[name]) and isinstance(nv, list):
                    if len(nv) > 1:
                        raise ConversionError(f"{path}/{f.name}: {len(nv)} values for a scalar")
                    nv = nv[0]
                kw[name] = nv
                continue
            drop = self._drop(type(obj), f.name)
            if drop is None:
                if f.default is not dataclasses.MISSING and val == f.default:
                    continue
                raise ConversionError(
                    f"{path}: unmapped {type(obj).__name__}.{f.name}={val!r}"[:300])
            if drop.silent_if is not None and drop.silent_if(obj):
                continue
            self._report_drop(path, here, type(obj).__name__, f.name, val, drop.reason)
        missing: list[str] = []
        for f in dataclasses.fields(cls):
            if f.init and f.name not in kw and self._required(cls, f):
                fill = next((self.rules.fills[(c.__name__, f.name)] for c in cls.__mro__
                             if (c.__name__, f.name) in self.rules.fills), None)
                if fill is not None:
                    kw[f.name] = fill
                    continue
                missing.append(f.name)
        if missing and self.fillers:
            self._run_fillers(obj, cls, kw, missing, path, here)
        for name in missing:
            if name in kw:
                continue
            kw[name] = self._synthesize(th[name], name, f"{path}/{name}")
            self.synthesized.append(SynthesizedField(path, here[0], here[1], cls.__name__, name))
        try:
            return cls(**kw)
        except TypeError as exc:
            raise ConversionError(f"{path}: cannot build {cls.__name__}: {exc}") from exc
