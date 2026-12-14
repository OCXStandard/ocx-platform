"""Turn IrSection catalogue entries into closed 2D profile polygons (numpy).

Thin wrapper over :mod:`ocx_model_core.sections`. Polygons are in the OCX
bar-section u-v frame: u along the flange direction, v along the web
direction (v = 0 on the plate side). The root point (0, 0) is the lower-left
corner of the section's bounding box, so the shape lies in the first
quadrant; flanges and bulbs extend toward +u. Callers place it on the trace
with SectionRef OffsetU/OffsetV. Rings have no repeated last point; outer
rings are CCW, hole rings CW. Degenerate dimensions (e.g. zero height) are
kept, so callers such as OCX-PROP-003 can detect invalid polygons; the
exception is bulb flats whose Holland outline cannot be constructed, which
return None (logged as a warning). Returns
None when required dimensions are missing or negative; callers fall back to
``fallback_polygon()``.
"""
from __future__ import annotations

import numpy as np
from ocx_model_core.model.ir.sections import IrSection
from ocx_model_core.model.units import LengthResolver
from ocx_model_core.sections import section_contour


def fallback_polygon(height: float = 0.1, thickness: float = 0.01) -> np.ndarray:
    """Flat-bar proxy used when a section is unknown or missing dimensions."""
    return np.array([[0.0, 0.0], [thickness, 0.0], [thickness, height], [0.0, height]])


def section_contour_np(section: IrSection | None, length: LengthResolver
                       ) -> tuple[np.ndarray, list[np.ndarray]] | None:
    """``(outer, holes)`` of ``section`` as (N, 2) arrays in the u-v frame, or None."""
    contour = section_contour(section, length)
    if contour is None:
        return None
    return (np.asarray(contour.outer, dtype=float),
            [np.asarray(h, dtype=float) for h in contour.holes])


def section_polygon(section: IrSection | None,
                    length: LengthResolver) -> np.ndarray | None:
    """Outer profile polygon of ``section`` in OCX u-v (root at bounding-box lower-left)."""
    contour = section_contour(section, length)
    return None if contour is None else np.asarray(contour.outer, dtype=float)
