"""OCX 3.3.0rc1 (draft) serializer: the 3.2.0 overlay onto the 3.3.0rc1 binding."""
from __future__ import annotations

from ocx_model_core.serializers.v32_serializer import OcxV32Serializer


class OcxV33rc1Serializer(OcxV32Serializer):
    def target_version(self) -> str:
        return "3.3.0rc1"
