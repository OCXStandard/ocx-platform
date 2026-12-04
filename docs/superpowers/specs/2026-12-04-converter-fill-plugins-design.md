# Converter fill plugins (+ HP bulb-flat filler) — design

Date: 2026-12-04 · Package: `ocx-model-core` (+ CLI in `ocx-model-validator`)

## Problem

When the target schema requires a field the source cannot carry, the
upgrade engine synthesizes a neutral placeholder (`Upgrader._synthesize`).
Example: converting `models/TR02/TR02_TC03_nast.3docx` (3.1.0) to 3.2.0
writes the HP200x10 profile as

```xml
<ocx:BulbFlat>
  <ocx:Height numericvalue="0.2" unit="Um"/>
  <ocx:WebThickness numericvalue="0.01" unit="Um"/>
  <ocx:FlangeWidth numericvalue="0.03785" unit="Um"/>
  <ocx:BulbAngle numericvalue="0.0" unit="Um"/>        <!-- placeholder, length unit -->
  <ocx:BulbOuterRadius numericvalue="0.0" unit="Um"/>  <!-- placeholder -->
</ocx:BulbFlat>
```

`BulbAngle` and `BulbOuterRadius` are optional in 3.0.x/3.1.0 and required
from 3.2.0 on. Engineering knowledge can supply real values. Here that
knowledge is the HP profile radius estimator in
`docs/superpowers/Holland_profiles_with_r_estimator.xlsx`.

## Goal

A plugin mechanism that lets the converter fill required target values
with domain-specific functions ("fillers"), plus a built-in filler for
HP bulb flats. Placeholders remain the fallback.

## Decisions

| Topic | Decision |
|---|---|
| Hook point | Upgrade engine, required-field pass (`Upgrader._dataclass`) |
| Fields | Only missing **required** target fields; optional fields are never filled |
| Registration | Built-ins + entry-point group `ocx_model_core.fillers`; `fillers=` / `disable_fillers=` API arguments |
| Default | All discovered fillers enabled |
| CLI | `--no-fill NAME` (repeatable), `--no-fill all`; fills listed in the summary |
| Estimator c | `c = FlangeWidth (or Width) − WebThickness` |
| Fallback | Out of range: estimate and warn. No width: catalogue c by nearest b. Estimate ≤ 0: keep the placeholder and warn |

## 1. Plugin API (`ocx_model_core/upgrade/fillers/__init__.py`)

```python
@dataclass(frozen=True)
class FillContext:
    source: Any              # source binding object (e.g. 3.1.0 BulbFlat)
    values: Mapping[str, Any]  # target field -> value already built (read-only)
    missing: tuple[str, ...]   # required target fields still missing
    target_cls: type
    path: str
    owner_id: str | None
    source_version: str
    target_version: str
    units: UnitHelper

    def quantity(self, field: str, value: float, unit: str) -> Any:
        """A target binding for *field* with numericvalue/unit set."""

@dataclass
class FillResult:
    values: dict[str, Any] = field(default_factory=dict)   # field -> target value
    notes: dict[str, str] = field(default_factory=dict)    # field -> provenance note
    warnings: list[str] = field(default_factory=list)

class Filler(Protocol):
    name: str                    # unique, e.g. "hp-bulb-flat"
    targets: tuple[str, ...]     # target binding class names, matched along the MRO
    def fill(self, ctx: FillContext) -> FillResult: ...

@dataclass(frozen=True)
class FilledField:
    path: str
    owner_id: str | None
    owner_is_self: bool
    cls: str
    field: str
    value: str
    filler: str
    note: str
    warnings: tuple[str, ...] = ()

def load_fillers(disabled: Collection[str] = ()) -> list[Filler]: ...
```

`UnitHelper` is built once per conversion from the **source** document's
UnitsML via `build_unit_registry`. It provides:

- `to_si(value, unit_id) -> float` and `from_si(value, unit_id) -> float`;
- `angle_unit() -> str`: the id of a declared unit whose root unit is
  `radian` (preferred) or `arc_degree`. If none is declared, it returns
  `"URad"` and records that the unit must be added (see §3).

**Discovery.** `load_fillers` returns the built-ins first, then each
entry point of group `ocx_model_core.fillers`. An entry point resolves to
a `Filler` instance or a zero-argument factory. Error handling:

- An entry point that fails to load is logged (`logger.warning`) and
  skipped.
- A duplicate `name` is skipped with a warning, so the first registration
  wins.
- Names in `disabled` are excluded; `"all"` excludes everything.

## 2. Engine hook

`Upgrader(source_version, target_version, fillers=())` keeps the fillers
and passes them to the chained predecessor hop. In the required-field
pass of `_dataclass`, after the copy and the rule-set `fills`, it does
the following:

1. Collect the `missing` required fields (not in `kw`, required by
   `_required`).
2. Call `fill(ctx)` once on each filler whose `targets` match a class in
   `cls.__mro__`, in order, while fields remain missing. Then:
   - Accept only returned values for fields still in `missing`. Others
     are ignored and logged at debug level.
   - Record each accepted value as a `FilledField` in `self.filled`.
3. A filler that raises is logged as a warning, and its fields stay
   missing. **A plugin never fails a conversion.**
4. Fields that are still missing are synthesized and reported in
   `synthesized` exactly as today.

`upgrade()` concatenates `filled` across chained hops, as it already does
for `dropped`/`synthesized`. For 3.1.0 → 3.3.0rc1, BulbFlat is filled on
the 3.1.0 → 3.2.0 hop, and the next hop copies the values.

## 3. Missing angle unit

If `UnitHelper.angle_unit()` had to invent `URad`, then after the upgrade
`ConversionSession` appends this declaration to the converted root's
UnitsML unit set. `dimensionURL` is optional; the `D_L` some exporters
use for radians is wrong, so it is omitted.

```xml
<unitsml:Unit xml:id="URad">
  <unitsml:UnitName xml:lang="en-us">radian</unitsml:UnitName>
  <unitsml:UnitSymbol type="rad"/>
  <unitsml:RootUnits><unitsml:EnumeratedRootUnit unit="radian" powerNumerator="1"/></unitsml:RootUnits>
</unitsml:Unit>
```

This step is done on the binding tree, before serialization. The UnitsML
binding classes come from the target binding module.

## 4. Built-in filler `hp-bulb-flat` (`upgrade/fillers/hp_bulb_flat.py`)

- **targets:** `("BulbFlatT",)`. It fills `bulb_angle` and
  `bulb_outer_radius` when they are missing.
- **Inputs** (converted to mm with `UnitHelper`):
  - b = `Height`
  - t = `WebThickness`
  - w = `FlangeWidth`, or `Width` when present
  - c = w − t
- **No width:** c is the catalogue c of the HP size with the nearest b
  (17 vendored (b, c) pairs, from b = 80/c = 14 to b = 430/c = 62.5;
  ties go to the smaller b). Note: `"c from catalogue (no width)"`.
- **BulbAngle:** 30°, written in `units.angle_unit()`: 0.5235988 in a
  radian unit, or 30 in a degree unit.
- **BulbOuterRadius:** the quadratic response surface from the workbook's
  "r Estimator" sheet (R² 0.99963, max |residual| 0.306 mm), with these
  vendored coefficients:

  ```
  r = -0.15272999280553445
      - 0.011774794892696843 b + 0.3910630391856966 c - 0.009493608918706665 t
      - 0.0020790543534541977 b² - 0.0791210926710602 c² - 0.007021158539162279 t²
      + 0.025749480435316455 bc + 0.0050090281828079316 bt - 0.030695450266620287 ct
  ```

  The result is in mm and is written in `Height`'s unit.
- **Applicability** is 80 ≤ b ≤ 430, 14 ≤ c ≤ 62.5, 5 ≤ t ≤ 20. Outside
  that range the filler still estimates, and adds a warning that names
  the offending inputs.
- **r ≤ 0:** the filler omits `bulb_outer_radius` (the placeholder
  remains) and adds a warning.
- **Notes**, e.g. `"r=7.950 mm from b=200, c=27.85, t=10 mm (HP estimator)"`
  and `"30 deg (HP standard bulb angle)"`.
- **Missing inputs:** if `Height` or `WebThickness` is missing (they are
  required in every version), it returns an empty result.
- The module docstring cites the workbook and its source (SUALSA
  technical sheet, UNE-EN 10067:1997) and the engineering caution.

## 5. API and CLI

- `open_conversion(src, target="latest", fillers=None, disable_fillers=())`
  and `convert(..., fillers=None, disable_fillers=())`. `fillers=None`
  means `load_fillers(disable_fillers)`, and an explicit sequence is used
  as given.
- `ConversionSession.filled` and `ConversionResult.filled: list[FilledField]`.
- `ocx_model_core.upgrade` exports `Filler`, `FillContext`, `FillResult`,
  `FilledField`, `UnitHelper`, `load_fillers`.
- `validator convert ... [--no-fill NAME]...`:
  - `--no-fill all` disables all fillers.
  - An unknown name exits 2 and lists the available filler names.
  - The summary prints a "Filled" block: counts per filler/field, the
    first note per group, and every distinct warning.

## 6. Testing

- **Estimator:**
  - HP200x10 catalogue inputs (b = 200, c = 28, t = 10) give 8.072334 mm.
  - All 54 workbook profiles stay within |r − catalogue r| ≤ 0.31 mm.
  - Out-of-range inputs produce a warning.
  - With no width, c comes from the catalogue.
  - r ≤ 0 means no radius, plus a warning.
- **Engine:**
  - Fills only missing required fields.
  - Ignores values for other fields.
  - A filler that raises falls back to the placeholder.
  - A filled field is not listed in `synthesized`.
  - Fills are concatenated across the chained hop.
- **Discovery:**
  - An entry point (faked via `importlib.metadata.entry_points`) is loaded.
  - The first registration of a duplicate name wins.
  - `disabled` and `"all"` work.
  - A broken entry point is skipped.
- **Units:**
  - The radian id declared in the document is used.
  - A degree-only document gets 30.
  - A document with no angle unit gets `URad` declared and the output
    validates.
- **End to end:**
  - TR02_TC03_nast (3.1.0) → 3.2.0 and → 3.3.0rc1 are schema-valid.
  - HP200x10 gets `BulbAngle` 0.5235988 `URad` and `BulbOuterRadius`
    ≈ 0.0079501 `Um` (b = 200, c = 27.85, t = 10 → r = 7.9501 mm).
  - `disable_fillers={"all"}` reproduces today's placeholders.
  - CLI `--no-fill`, including an unknown name.

## Out of scope

- Filling optional fields (e.g. `BulbInnerRadius`).
- `FlangeWidth` → `Width` for 3.3 targets. That would be a rename rule,
  not a fill.
- Fillers acting on the IR or the serializer overlay.
- Using exact catalogue r for catalogue sizes. The estimator is used
  throughout.
