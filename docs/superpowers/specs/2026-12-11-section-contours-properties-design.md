# Section contours, area and centre of gravity — design

Date: 2026-12-11
Packages: `ocx-model-core` (minor bump), `ocx-geometry` (patch/minor bump),
`ocx-integrity` (patch)

## Goal

Refactor the 2-D bar-section contour builder (`ocx_geometry/sections_2d.py`)
so that contours are realistic enough to compute the cross-section **area**
and **centre of gravity (area centroid)**, and store these values on every
bar section in the IR.

Rolling radii are ignored for all section types **except the bulb flat**,
whose bulb shape (nose radius, flank angle, inner fillet) must be modelled.

## Decisions

| Topic | Decision |
|---|---|
| Where computed | Pure Python in `ocx-model-core` (no numpy); the builder fills the IR at build time |
| IR storage | Frozen `IrSectionProperties(area, centroid_u, centroid_v)` in SI (m², m) on `IrSection.section_properties` |
| Hollow sections | Contour = `outer` ring + `holes` rings; properties subtract holes; `section_polygon()` still returns the outer ring only |
| Missing bulb params | Same fallbacks as the `hp-bulb-flat` upgrade filler (shared `sections/holland.py`): angle 30°, width from the catalogue `c`, outer radius from the HP r-estimator; each logs a warning. Estimated `r ≤ 0` → no contour |
| Code structure | Per-type builder registry + shared contour primitives + one polygon-based `contour_properties()` |
| Integrity hashing | `section_properties` is derived data and is not hashed (`ocx_integrity.jsonutil.SKIP_FIELDS`) |

## Architecture

### ocx-model-core

- `model/units.py` — new pure-Python `LengthResolver(registry)` with
  `to_m(unit)`, `qty(quantity)` (metres or `None`) and `angle_rad(quantity)`
  (radians or `None`), plus `_FALLBACK_TO_M`. Unknown length units are
  assumed to be metres; unknown angle units are assumed to be degrees. Both
  cases warn once per unit. `angle_rad` resolves registry angle units first
  (registry factors are SI, i.e. radians), then the fallback ids
  `urad/uradian/rad/radian` and `udeg/udegree/deg/degree`.
  `ocx_geometry.measure.LengthResolver` subclasses it and only adds
  `point()`. `measure` still re-exports `_FALLBACK_TO_M`, so its public API
  is unchanged.
- `model/ir/sections.py`
  - New `@dataclass(frozen=True) IrSectionProperties`: `area: float` (m²),
    `centroid_u: float` (m), `centroid_v: float` (m). The centroid uses the
    same u-v frame and root as the contour (see *Frame*).
  - `IrSection` gains `section_properties: IrSectionProperties | None = None`.
    The name is specific (not `properties`) so the integrity skip entry
    cannot hit an unrelated field.
  - `IrSectionProperties` is exported from `ocx_model_core.model.ir`.
- New package `ocx_model_core/sections/` (exports `SectionContour`,
  `section_contour`, `contour_properties`, `compute_section_properties`):
  - `contour.py` — `SectionContour(outer, holes)` (frozen; `outer` and each
    hole are tuples of `(u, v)` float pairs; outer CCW, holes CW, no repeated
    last point) and primitives: `rect(u0, u1, v0, v1)`,
    `circle(cu, cv, r, n=64)`, `arc(cu, cv, r, a0, a1, max_seg_deg=5)`
    (always samples multiples of 90° inside the sweep),
    `regular_polygon(n, across_flats)`, `fillet(prev, corner, nxt, r)`
    (raises `ValueError` if it does not fit), `signed_area(ring)`,
    `is_simple(ring)` (≥ 3 points, non-zero area, no touching non-adjacent
    edges) and `normalise(outer, holes)` (translate so the outer bounding-box
    lower-left is at (0, 0), remove duplicate points, orient rings).
  - `profiles.py` — one small builder function per IR section class,
    registered in `_BUILDERS: dict[type[IrSection], Callable]`; public
    `section_contour(section, length) -> SectionContour | None` and
    `compute_section_properties(section, length) -> IrSectionProperties | None`
    (never raises; logs a warning and returns `None`).
  - `holland.py` — HP (EN 10067) catalogue knowledge shared with the
    `hp-bulb-flat` filler: `ANGLE_DEG`, the r-estimator coefficients,
    `CATALOGUE_C`, `RANGE`, `RANGE_TEXT`, `estimate_radius_mm(b, c, t)`,
    `catalogue_c(b)`, `outside_range(b, c, t)`.
  - `bulb.py` — `bulb_outline(h, t, w, alpha, r, r1=None, r_top=0)` (pure
    construction, raises `ValueError`) and `bulb_contour(section, length)`
    (applies the fallbacks).
  - `properties.py` — `contour_properties(contour) -> IrSectionProperties | None`
    (shoelace / Green's theorem, holes subtracted).
- `upgrade/fillers/hp_bulb_flat.py` — imports its HP constants and helpers
  from `sections/holland.py` instead of defining them. A new `__all__`
  keeps `CATALOGUE_C`, `RANGE`, `catalogue_c` and `estimate_radius_mm`
  importable from the filler module; behaviour and messages are unchanged.
- `builders/v3_builder.py` — `_build_sections` creates one
  `LengthResolver(ir.unit_registry)` (the registry is built before the
  sections) and sets `section_properties=compute_section_properties(...)`
  on each section.

### ocx-integrity

`jsonutil.SKIP_FIELDS` gains `"section_properties"`. The values are derived
from dimensions that are already hashed, and float noise must not change
part hashes.

### ocx-geometry

`sections_2d.py` becomes a thin numpy wrapper over the core module:

- `section_polygon(section, length)` — `np.asarray(contour.outer)` or `None`
  (same signature, frame and orientation as today).
- `section_contour_np(section, length)` — new; returns
  `(outer: ndarray, holes: list[ndarray])` or `None`.
- `fallback_polygon()` — unchanged.

Existing callers (`ocx_rules` PROP-003, rendering) need no changes.

## Frame

OCX bar-section u-v frame, unchanged: web along +v, plate side at v = 0,
flanges and bulbs toward +u, root (0, 0) = lower-left corner of the outer
bounding box. All lengths in metres via `LengthResolver`.

## Shape definitions

Arcs are discretised with at most 5° per segment; full circles use 64
segments (area error ≤ 0.2 %). No rolling radii except for the bulb flat.

| IR type | Contour |
|---|---|
| `IrFlatBarSection` | rectangle `width × height` |
| `IrSquareSection` | square `height × height` |
| `IrTSection` | web `tw` centred under flange `width × tf` at the top |
| `IrISection` | web centred between top and bottom flanges `width × tf` |
| `IrLSection` | web `tw × h`; flange `width × tf` at top toward +u |
| `IrAngleSection` | as L with `leg_length`/`leg_thickness` for both legs |
| `IrLSectionOvershootFlange` | XSD LBarOF: web `tw` at `u ∈ [ov, ov + tw]`; flange `width × tf` at the top spans `[0, width]` (`width` includes the overshoot `ov`) |
| `IrLSectionOvershootWeb` | XSD LBarOW: as L, but the web extends `overshoot` above the flange (total height `h + ov`) |
| `IrUSection` | web plus bottom and top flanges toward +u |
| `IrZSection` | bottom flange `[0, w]`, web `[w − tw, w]`, top flange `[w − tw, 2w − tw]` |
| `IrRoundSection` | circle of `diameter` |
| `IrHalfRoundSection` | half disc of `diameter`, flat side at v = 0 |
| `IrHexagonSection` / `IrOctagonSection` | regular polygon, `height` across flats, one flat at v = 0 |
| `IrTubeSection` | outer circle `D`; hole circle `D − 2t` |
| `IrRectangularTubeSection` | outer rect `w × h`; hole rect `(w − 2t) × (h − 2t)` |
| `IrBulbFlatSection` | Holland bulb, see below |
| `IrGenericSection` | `None` |

The overshoot semantics follow the vendored XSD documentation for LBarOF
and LBarOW.

### Bulb flat (Holland profile)

Inputs (metres): `h = height`, `t = web_thickness`,
`w = flange_width` (or `width`; overall bulb width),
`α = bulb_angle` (via `LengthResolver.angle_rad`), `r = bulb_outer_radius`,
`r1 = bulb_inner_radius` (default `r`), `r_top = bulb_top_radius`
(default 0). `bulb_bottom_radius` is ignored.

Construction (`bulb_outline`):

1. Nose centre `C = (w − r, h − r)`.
2. Lower flank tangent to the nose at `T = C + r·(sin α, −cos α)`, rising
   toward +u at angle `α` to the horizontal.
3. Flank meets the web face `u = t` at `v_f = T_v − (T_u − t)·tan α`;
   round that corner with fillet `r1`.
4. Path (CCW): `(0,0) → (t,0) → (t, v_f)` [fillet r1] `→ T →` nose arc
   from `α − 90°` to `90°` `→ (w − r, h) → (0, h)` [optional fillet r_top]
   `→` close.

Valid only if `0 < t < w`, `0 < r < w − t`, `0 < α < 90°`, `r < h` and
`v_f > 0`, and every fillet fits; otherwise `ValueError`, which
`bulb_contour` turns into a warning and `None`.

Catalogue mapping: the EN 10067 overhang `c = w − t` (bulb width minus web
thickness), the same convention as the `hp-bulb-flat` filler. Prototyping
against the 54 catalogue profiles confirmed it (`c = w` gives far too much
area).

Fallbacks in `bulb_contour`, mirroring the filler (each logs a loguru
warning naming the section id):

- no `flange_width` / `width` → `w = t + catalogue_c(h)` (HP size with the
  nearest height), warning "no bulb width; using catalogue c=… mm".
- no `bulb_angle` → 30°, warning "no BulbAngle; assuming 30 deg".
- no `bulb_outer_radius` → `r = estimate_radius_mm(b=h, c=w−t, t)` in mm
  (quadratic r-estimator fitted to the 54 catalogue profiles,
  `docs/superpowers/Holland_profiles_with_r_estimator.xlsx`), warning
  "no BulbOuterRadius; estimated r=… mm". If any input lies outside
  b 80–430, c 14–62.5, t 5–20 mm the warning adds "… outside the HP
  estimator range (…)". An estimate `r ≤ 0` gives no contour (warning, no
  `c/3` rule).

### Missing, zero and negative dimensions

- Tube / rectangular tube without `thickness`, or with `2t ≥` the outer
  dimension → solid outline, warning containing "solid".
- Any missing or negative required dimension → contour `None`,
  `section_properties None`.
- Zero or out-of-proportion dimensions (e.g. a flat bar with `h = w = 0`,
  a T whose flange is thicker than its height) are **not** rejected by the
  builders. The contour is built as given, so OCX-PROP-003
  (`profile_closed_section`) still reports "not a closed valid polygon".
  `contour_properties` then refuses it (see *Properties*).

## Properties

For a ring `(u_i, v_i)`:
`A = ½ Σ (u_i v_{i+1} − u_{i+1} v_i)`,
`C_u = (1/6A) Σ (u_i + u_{i+1})(u_i v_{i+1} − u_{i+1} v_i)`, and likewise for
`C_v`. The section's area is outer area minus hole areas (absolute values),
and its centroid is the area-weighted combination.
`contour_properties` returns `None` unless every ring passes `is_simple`
and the net area is positive.

## Error handling

- `compute_section_properties` never raises into the IR build. It catches
  exceptions, logs one `loguru` warning with the section id, and returns
  `None`.
- Unknown length units are assumed to be metres and unknown angle units
  degrees (`LengthResolver`, warn once per unit id).

## Testing

- `tests/test_section_properties.py` (new):
  - Primitives: arc endpoints and axis extremes, left/right fillets, zero
    and too-large fillets, hole subtraction, self-intersecting ring → `None`.
  - Analytic area/centroid (rel 1e-9; 5e-3 for round shapes): flat bar,
    square, T, I, L, angle, both overshoot L variants, U, Z, round, tube,
    rectangular tube, half-round, hexagon, octagon.
  - Contours: outer CCW and rooted at (0, 0), holes CW; tube without
    thickness → solid with warning; missing dimension, generic section and
    negative dimension → `None`; zero-size flat bar → contour but no
    properties.
  - Bulb flat vs. catalogue: `tests/data/hp_profiles.csv` (54 rows from the
    spreadsheet: designation, b_mm, t_mm, c_mm, r_mm, area_cm2,
    centroid_cm), with `w = t + c`, α = 30° and catalogue r. Area within
    1 %, centroid `v` within 0.5 % of `h`. HP 300x11 skips the area check
    (its catalogue area is inconsistent with its neighbours).
  - Bulb fallbacks: missing angle/radius → estimator used with warnings;
    angle in radians; missing width → catalogue c; out-of-range warning;
    impossible radius → `None`; missing height → `None`.
  - Builder: `tests/data/fill/tr02_tc03_nast.3docx` sections HP200X10,
    CH200X10 and RH200X100X10 have `section_properties` populated.
- `tests/test_render_sections_2d.py` (existing): the HP fixture's
  `flange_width` changes from 0.035 to 0.045 m. With `c = w − t = 24 mm`
  the estimator gives `r ≤ 0`, so no contour is built. New checks:
  `section_contour_np` returns a hole for tubes and `None` for missing
  dimensions.
- `tests/test_integrity_canon.py`: `section_properties` does not change
  part hashes.
- `tests/test_convert_acceptance.py`: the IR-preserved comparison ignores
  `section_properties`. A converted bulb's radius makes a unit round trip,
  which adds only float noise to the derived area.
- Existing `ocx-rules` PROP-003 tests keep passing.

## Documentation

- `CHANGELOG.md` "Unreleased" entries for `ocx-model-core` (new
  `IrSectionProperties` / `IrSection.section_properties`, `sections/`
  package, `LengthResolver` in `model/units.py`, filler uses
  `sections/holland.py`), `ocx-geometry` (`sections_2d` delegates to core;
  new `section_contour_np`; realistic bulb and hollow sections;
  `LengthResolver` now subclasses the core one) and `ocx-integrity`
  (`section_properties` not hashed).
- Add `sections/` to the layout trees in `.github/copilot-instructions.md`
  and `README.md`.

## Out of scope

- Second moments of area, section modulus, shear areas.
- Rolling radii for non-bulb sections.
- Changing `IrMassProperties` or part-level weight calculations.
