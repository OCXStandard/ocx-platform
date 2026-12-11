# Section contours, area and centre of gravity — design

Date: 2026-12-11
Packages: `ocx-model-core` (minor bump), `ocx-geometry` (patch/minor bump)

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
| IR storage | Frozen `IrSectionProperties(area, centroid_u, centroid_v)` in SI (m², m) on `IrSection.properties` |
| Hollow sections | Contour = `outer` ring + `holes` rings; properties subtract holes; `section_polygon()` still returns the outer ring only |
| Missing bulb params | Defaults with a warning: angle 30°, outer radius from the catalogue r-estimator (fallback r = c/3) |
| Code structure | Per-type builder registry + shared contour primitives + one polygon-based `section_properties()` |

## Architecture

### ocx-model-core

- `model/units.py` — **move** `LengthResolver` and `_FALLBACK_TO_M` here from
  `ocx_geometry.measure`. `ocx_geometry.measure` re-exports both names, so its
  public API is unchanged.
- `model/ir/sections.py`
  - New `@dataclass(frozen=True) IrSectionProperties`: `area: float` (m²),
    `centroid_u: float` (m), `centroid_v: float` (m). The centroid uses the
    same u-v frame and root as the contour (see *Frame*).
  - `IrSection` gains `properties: IrSectionProperties | None = None`.
  - `IrSectionProperties` is exported from `ocx_model_core.model.ir`.
- New package `ocx_model_core/sections/`:
  - `contour.py` — `SectionContour(outer, holes)` (frozen; `outer` and each
    hole are tuples of `(u, v)` float pairs; outer CCW, holes CW, no repeated
    last point) and primitives: `rect`, `circle(cu, cv, r, n=64)`,
    `arc(center, r, a0, a1, max_seg_deg=5)`, `fillet(corner, dir_in, dir_out, r)`,
    `normalise(contour)` (translate so the outer bounding-box lower-left is
    at (0, 0)).
  - `profiles.py` — one small builder function per IR section class,
    registered in `_BUILDERS: dict[type[IrSection], Callable]`;
    public `section_contour(section, length) -> SectionContour | None`.
  - `bulb.py` — Holland bulb-flat construction and `estimate_bulb_radius()`.
  - `properties.py` — `section_properties(contour) -> IrSectionProperties`
    (shoelace / Green's theorem, holes subtracted) and
    `compute_section_properties(section, length) -> IrSectionProperties | None`.
- `builders/v3_builder.py` — after `_build_section` creates each section,
  set `section.properties = compute_section_properties(section,
  LengthResolver(ir.unit_registry))`. The unit registry is already built
  at the start of `build()`. Wrap the call so any exception is logged and
  leaves `properties=None`.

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
| `IrLSectionOvershootFlange` | as L; flange also extends `overshoot` past the web toward −u |
| `IrLSectionOvershootWeb` | as L; web extends `overshoot` above the flange |
| `IrUSection` | web plus bottom and top flanges toward +u |
| `IrZSection` | web; bottom flange toward −u, top flange toward +u |
| `IrRoundSection` | circle of `diameter` |
| `IrHalfRoundSection` | half disc of `diameter`, flat side at v = 0 |
| `IrHexagonSection` / `IrOctagonSection` | regular polygon, `height` across flats, one flat at v = 0 |
| `IrTubeSection` | outer circle `D`; hole circle `D − 2t` |
| `IrRectangularTubeSection` | outer rect `w × h`; hole rect `(w − 2t) × (h − 2t)` |
| `IrBulbFlatSection` | Holland bulb, see below |
| `IrGenericSection` | `None` |

The overshoot semantics (LBarOF / LBarOW) are confirmed against the vendored
XSD documentation during implementation. If they differ, the XSD wins.

### Bulb flat (Holland profile)

Inputs (metres): `h = height`, `t = web_thickness`,
`w = flange_width` (or `width` for OCX 3.3; overall bulb width),
`α = bulb_angle`, `r = bulb_outer_radius`, `r1 = bulb_inner_radius`
(default `r`), `r_top = bulb_top_radius` (default 0). `bulb_bottom_radius`
is ignored.

Construction:

1. Nose centre `C = (w − r, h − r)`.
2. Lower flank tangent to the nose at `T = C + r·(sin α, −cos α)`, rising
   toward +u at angle `α` to the horizontal.
3. Flank meets the web face `u = t` at `v_f = T_v − (T_u − t)·tan α`;
   round that corner with fillet `r1`.
4. Path (CCW): `(0,0) → (t,0) → (t, v_f)` [fillet r1] `→ T →` nose arc to
   `(w − r, h) → (0, h)` [optional fillet r_top] `→` close.

Invalid geometry (`w ≤ t`, `r ≥ w − t`, `v_f ≤ 0`, fillet does not fit)
returns `None` with a warning.

Fallbacks (each logs a warning once per section id):

- `bulb_angle` missing → 30°.
- `bulb_outer_radius` missing → quadratic r-estimator fitted to 54 EN 10067
  catalogue profiles (`docs/superpowers/Holland_profiles_with_r_estimator.xlsx`),
  inputs in mm `b = h`, `c = w`, `t`:

  ```
  r = -0.15272999280553445
      - 0.011774794892696843·b + 0.3910630391856966·c - 0.009493608918706665·t
      - 0.0020790543534541977·b² - 0.0791210926710602·c² - 0.007021158539162279·t²
      + 0.025749480435316455·b·c + 0.0050090281828079316·b·t - 0.030695450266620287·c·t
  ```

  Valid for 80 ≤ b ≤ 430, 14 ≤ c ≤ 62.5, 5 ≤ t ≤ 20 mm. Outside that range
  → `r = c / 3`.

Assumption: the catalogue's `c` equals OCX `FlangeWidth` (overall bulb
width). The catalogue test below confirms this. If it fails, the mapping
`c = w − t` is checked before changing the construction.

### Missing dimensions

- Tube / rectangular tube without `thickness` → solid outline, warning.
- Any other missing required dimension → contour `None`, `properties None`.

## Properties

For a ring `(u_i, v_i)`:
`A = ½ Σ (u_i v_{i+1} − u_{i+1} v_i)`,
`C_u = (1/6A) Σ (u_i + u_{i+1})(u_i v_{i+1} − u_{i+1} v_i)`, and likewise for
`C_v`. The section's area is outer area minus hole areas (absolute values),
and its centroid is the area-weighted combination. A non-positive net area
gives `None`.

## Error handling

- Builders and property computation never raise into the IR build. The
  builder catches exceptions, logs one `loguru` warning with the section id,
  and leaves `properties=None`.
- Unknown length units follow the existing `LengthResolver` fallback
  (assume metres, warn once).

## Testing

- `tests/test_section_properties.py` (new):
  - Analytic area/CoG within 0.5 %: flat bar, T, I, L, overshoot L
    variants, U, Z, round, tube, rectangular tube, half-round, hexagon,
    octagon.
  - Bulb flat vs. catalogue: `tests/data/hp_profiles.csv` (54 rows copied
    from the spreadsheet: designation, b, t, c, r, A, d). Each row is a
    parametrised test with α = 30°. Area within 3 %, centroid `d` (from the
    plate side) within 3 % of `h`.
  - Estimator: estimated r within 0.4 mm of catalogue r for all 54 rows.
  - Missing bulb angle/radius → fallback values used and warning logged;
    missing `height` → `None`.
  - Builder: stub-model sections have `properties` populated.
- `tests/test_render_sections_2d.py` (existing): keep passing. Add checks
  that outer rings are CCW and simple, and that `section_contour_np` returns
  holes for tubes.
- Existing `ocx-rules` PROP-003 tests keep passing.

## Documentation

- `CHANGELOG.md` entries for `ocx-model-core` (new `IrSectionProperties`,
  `sections/` package, `LengthResolver` moved) and `ocx-geometry`
  (`sections_2d` delegates to core; new `section_contour_np`; realistic
  bulb and hollow sections).
- Update the layout trees in `.github/copilot-instructions.md` and
  `README.md`.

## Out of scope

- Second moments of area, section modulus, shear areas.
- Rolling radii for non-bulb sections.
- Changing `IrMassProperties` or part-level weight calculations.
