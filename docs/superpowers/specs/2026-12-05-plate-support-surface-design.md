# Plate support surface for plates without an owning panel — design

## Problem

OCX-PROP-001 (plate weight ≈ area × thickness × density) and OCX-TOP-004
(a hole must not split a plate) take the plate's support surface from its
owning panel. Plates parented directly to the Vessel — allowed by the
schema — are reported *unchecked* with "no owning panel". Affected models:

| Model | Vessel-level plates | with `Plate/UnboundedGeometry` |
|---|---|---|
| TR02/TR04 TC08 nast, ai3dx | 28 | 28 |
| TR05 tc09 nast | 303 | 303 |
| TR05 tc09 mbrh | 232 | 0 |

`Plate` has an optional `UnboundedGeometry` in the 3.1.0 and 3.2.0
schemas, but the IR builder does not read it.

## Design

### 1. IR (`ocx-model-core`)

- `IrPlate` gets `unbounded_geometry: IrUnboundedGeometry | None = None`
  (placed after `point_on_surface`; defaults keep every existing
  construction valid).
- `OcxV3Builder._build_plate` fills it with the existing
  `_build_unbounded(getattr(raw, "unbounded_geometry", None))` (already
  documented as handling Panel/Plate). `Ocx286Builder` inherits this.
- `_resolve_surface_guid_refs` rewrites GUIDRef-only `surface_ref`s on
  plates the same way it does for panels.
- Not changed: `ocx-integrity` records and `ocx-rdf` mapping (both map
  fields explicitly, so manifests/hashes stay identical), and the
  converter serializer overlay.

### 2. `GeometryContext.plate_surface(plate, planarity_tol_m=0.001)`

Returns the first available support surface (`IrSurface3D | None`):

1. the plate's own `unbounded_geometry`;
2. the owning panel's surface (`parent_ref.kind == PANEL`);
3. a least-squares plane through the sampled outer contour (SVD of the
   centred points; normal = smallest singular vector), only when every
   sample lies within `planarity_tol_m` of the plane and the contour has
   ≥ 3 non-collinear points. Returned as `IrPlane3D(point_on_surface =
   centroid, normal = fitted normal)` in metres (unit id `"Um"`, which
   `LengthResolver` always resolves);
4. `None`.

Steps 1 and 2 share one private resolver `_unbounded_surface(ug)`
(own surface → `surface_ref` in surfaces / single-member collections →
`grid_ref` ref-plane). `panel_surface(panel)` becomes a thin wrapper
around it with unchanged behaviour.

A candidate counts as "available" when it resolves to a non-`None`
surface; buildability is still checked by the caller via
`surface_param`, as today.

### 3. Rules (`ocx-rules`)

- OCX-PROP-001 `plate_weight_consistent` and OCX-TOP-004
  `hole_not_splitting_plate` replace the panel lookup with
  `geo.plate_surface(plate, planarity_tol_m)`.
- New rule param `planarity_tolerance_mm` (default `1.0`) on both rules in
  their TOML (`properties.toml`, `topology.toml`), read as
  `float(params.get("planarity_tolerance_mm", 1.0)) / 1000`.
- Unchecked reasons: "no owning panel" → "no support surface";
  "no buildable panel surface" → "no buildable support surface".
- Everything after the surface lookup (periodic skip, UV inverse,
  area, hole placement, split test) is unchanged.

### 4. Tests

- IR: a vessel-level plate stub with `UnboundedGeometry` builds an
  `IrPlate` whose `unbounded_geometry.surface` is set; a plate without it
  keeps `None`.
- `plate_surface`: plate's own surface wins over the panel's; panel
  surface used as fallback; planar contour without either → fitted
  `IrPlane3D`; contour off-plane by more than the tolerance → `None`.
- OCX-PROP-001 and OCX-TOP-004: a vessel-level plate is checked (finding
  for an inconsistent weight / splitting hole; none for a consistent one).
- Update existing tests asserting the old unchecked reasons. Their 1 m
  square contours are planar, so the former "no owning panel" / "no
  buildable panel surface" cases now get a fitted plane and are checked;
  the unchecked cases use a non-planar contour instead.
- Real-model smoke: `validator validate rules` with `--rule OCX-PROP-001`
  and `--rule OCX-TOP-004` on TR02 TC08 nast and TR05 tc09 mbrh/nast —
  report counts before/after; new findings are expected and reported, not
  suppressed.

### 5. Docs

Rule descriptions/wiki notes stating panel-only behaviour, CHANGELOG
entry, and the `IrPlate` field in `.github/copilot-instructions.md` if it
lists plate fields.

## Out of scope

Other rules that look up a plate's panel for reasons other than its
surface; hashing the new IR field in `ocx-integrity`; writing it back in
the converter overlay.
