"""Serializer registry, mirroring ``builders/factory.py``."""
from __future__ import annotations

from ocx_model_core.exeptions import ConversionError
from ocx_model_core.serializers.base import IOcxSerializer
from ocx_model_core.serializers.v32_serializer import OcxV32Serializer

_SERIALIZER_REGISTRY: dict[str, type[IOcxSerializer]] = {
    "3.2.0": OcxV32Serializer,
}


def latest_version() -> str:
    """Highest registered target schema version."""
    return max(_SERIALIZER_REGISTRY, key=lambda v: tuple(int(p) for p in v.split(".")))


def get_serializer(version: str) -> IOcxSerializer:
    """Serializer for *version* (``"latest"`` → :func:`latest_version`)."""
    if version == "latest":
        version = latest_version()
    try:
        return _SERIALIZER_REGISTRY[version]()
    except KeyError:
        raise ConversionError(
            f"unsupported target version {version!r}; "
            f"supported: {', '.join(sorted(_SERIALIZER_REGISTRY))}") from None
