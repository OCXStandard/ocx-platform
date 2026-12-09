# Benefits of a 3D OCX Model for Tonnage Measurement

*A case study for class and flag tonnage surveyors (ITC 69)*

## 1. Summary

- In the case report, about **700 coordinates and 60 space definitions** are
  typed by hand. None of them is linked to the structure class has approved.
- An OCX model lets tonnage spaces share geometry with, or reference, the
  **same approved structure**, so most of the geometry is checked once.
- Space volumes, purposes and boundaries become **structured data**. This
  enables independent recomputation and plausibility checks: overlaps, gaps,
  port/starboard symmetry, declared vs. computed volume.
- **Integrity manifests** show which hashed spaces and panels changed
  between submissions. This focuses re-verification, but it does not by
  itself define its complete scope.
- OCX 3.3.0rc1 can exchange one generic `Tonnage` value. It **cannot exchange
  a complete ITC 69 tonnage dataset** or flag spaces as enclosed, excluded,
  cargo or SBT. Six schema gaps are listed with
  recommendations.
- OCX does not replace the Convention or the surveyor's judgement. It removes
  transcription and makes the evidence traceable.

## 2. The case: a 180 m oil/chemical tanker

The case vessel is a recent 180 m oil/chemical tanker measured under the
International Convention on Tonnage Measurement of Ships, 1969 (ITC 69). Its
57-page tonnage report was produced with a commercial naval-architecture
system. The vessel is anonymised; the figures are as reported.

| Particular | Value |
|---|---|
| Length (Art. 2(8)) | 179.528 m |
| Moulded breadth / depth / draught | 32.003 m / 18.300 m / 13.242 m |
| Total volume of enclosed spaces, V | 95,597.30 m³ |
| K1 = 0.2 + 0.02·log10(V) | 0.2996 |
| **Gross tonnage, GT** | **28,640** |
| Volume of cargo spaces, Vc (16 cargo oil tanks + 2 slop tanks) | 53,684.93 m³ |
| K2 / (4d/3D)² | 0.2946 / 0.9309 |
| **Net tonnage, NT** (governs over 0.30·GT = 8,592) | **14,722** |
| Segregated ballast volume / tonnage (Res. A.747(18)) | 20,540.9 m³ / 6,154 |
| Reduced gross tonnage for SBT | 22,486 |

GT is built from the hull below the upper deck (87,670.35 m³) plus 15
superstructure, deckhouse and appendage spaces:
- forecastle and fore companion;
- deck store;
- four deckhouse tiers and the wheelhouse;
- four engine-casing tiers and the funnel;
- radar mast and hose crane.

### How much of the report is hand-entered geometry

About two thirds of the report (pp. 9–43) are plots of each space. The
remaining "tonnage definition" appendix (pp. 44–57) is the actual input, and
almost all of it is geometry typed by hand:

| Input | Count |
|---|---|
| Space definitions (`ROOM`) / bounding-box limits (`LIM`) | 60 / 50 |
| Typed coordinate tuples | ≈ 700 |
| — of which, the corrugated longitudinal bulkhead alone | 200 |
| Extruded surfaces (`CYL`) / sectioned surfaces (`FCS`, 67 sections) | 16 / 19 |
| Planes (`PLA`) / free surfaces (`CNS`) / mirrored copies (`SUR`) | 5 / 3 / 10 |
| Hull surface | imported from an IGES file |

The transverse corrugated bulkheads are written as polylines in the form
`#frame ± offset` and repeated for each of the eight tank bulkheads. The
inner hull is entered as 14 hand-typed frame sections.

None of this geometry is linked to the structural model that class has already
approved. The surveyor can only check it by inspecting the plots or by
re-entering it.

## 3. Step-by-step: what the surveyor checks, and what OCX changes

Each step below compares today's practice with an OCX-based submission. An
OCX file (`.3docx`) is the open XML exchange format for the 3D structural
model of a ship. Yards already export it from their design systems for class
structural approval.

### 3.1 Reference system and frame table

| | |
|---|---|
| **Today** | Lpp, AP, FP, midship, shell (0.014 m) and keel (0.016 m) thickness, and a four-segment frame-spacing table are typed into the report (p. 5). All later geometry is given as `#frame ± offset`. |
| **Surveyor checks** | Frame positions against the approved plans; that the stated thicknesses agree with the shell expansion. |
| **With OCX** | `PrincipalParticulars` and the `CoordinateSystem` frame tables come from the same model used for structural approval. Plate thicknesses are attributes of the actual shell and keel plates. |
| **Benefit** | One frame system for structure and tonnage. No transcription of frame spacings. Shell thickness is read per plate instead of as one assumed value. |
| **Gap** | None for the reference system itself. |

### 3.2 Hull surface

| | |
|---|---|
| **Today** | The hull is imported from a separate IGES file (`FROM, IGES, …HULL…`). Sea chests are cut out manually with box limits. |
| **Surveyor checks** | That the IGES hull is the current lines, and that it is moulded or plating-inner as Reg. 6 requires. |
| **With OCX** | Shell panels carry their surfaces and limits, plates and thicknesses, in the same file as the rest of the structure. |
| **Benefit** | The hull used for tonnage is demonstrably the hull approved by class. A revision of the lines shows up as changed panel hashes (Section 4). |
| **Gap** | OCX does not state whether a surface is moulded or offset to the inner plating. See Gap G3. |

### 3.3 Internal boundaries: bulkheads, inner hull, decks

| | |
|---|---|
| **Today** | About 700 coordinate tuples are typed in. They cover 200 points for the corrugated longitudinal bulkhead, eight copies of a 20-point transverse-corrugation polyline and 14 inner-hull sections. |
| **Surveyor checks** | Spot checks against drawings. The amount of input makes a complete check impractical. |
| **With OCX** | Bulkhead, inner-hull and deck panels are in the model with their surfaces and boundaries, including corrugations. |
| **Benefit** | Eliminates hand entry, which is the largest source of transcription error. The surveyor checks the model once instead of checking 700 numbers. |
| **Gap** | None for geometry. Fidelity depends on what the yard exports. |

### 3.4 Space definitions

| | |
|---|---|
| **Today** | 60 `ROOM` definitions, 50 of them bounded by six `LIM` values (numbers, frame references or surface names); the others are defined by references or combinations. Some limits mix literal values with named surfaces. For example, cargo tank R0115 uses the literal `2.14` where its neighbours use the deck surface `DK2.14`. |
| **Surveyor checks** | That each space is bounded correctly, that spaces do not overlap or leave gaps, and that each is included or excluded correctly (Reg. 2(4)/(5)). |
| **With OCX** | A `Compartment` is bounded by `CompartmentFace`s. Each face carries its own surface (`UnboundedGeometry`) and boundary curve; it can share surfaces with the structure but need not reference a panel. A `PhysicalSpace` is defined by `Cell`s whose `CellBoundary` elements reference panels, plates or other structural parts. Each compartment carries a `compartmentPurpose`, a `Volume` and a centre of gravity. |
| **Benefit** | Where the yard links spaces to structure (`CellBoundary`, or shared surfaces), space boundaries trace to real structure instead of hand-typed limits. Declared volumes can be compared across port/starboard pairs and against a recomputation. For example, cargo tanks 8P/8S are reported as 3,449.27 / 3,438.75 m³. The difference may be genuine, but it is worth one question. |
| **Gap** | No flag for enclosed, excluded or SBT status (G2). A cargo element is required even for non-cargo spaces (G4). Superstructure and appendage purposes are missing (G5, G6). |

### 3.5 Tonnage formulas: V, Vc, SBT, GT, NT

| | |
|---|---|
| **Today** | The report states V, Vc, the K-factors, GT, NT and the SBT figures (pp. 1–2). The inputs are the sums of the space volumes in the capacity tables (pp. 3–4); the calculation uses V = 95,597.30 m³ and Vc = 53,684.93 m³, while the printed table totals are 95,597.29 and 53,684.92 m³ (rounding). |
| **Surveyor checks** | Recomputes the formulas from the tabulated volumes and checks the categorisation of each space (cargo, SBT, other). |
| **With OCX** | Principal particulars (depth, draught) and each compartment's `Volume` and `compartmentPurpose` are in the model. The formulas can be recomputed directly from the submission. |
| **Benefit** | Given externally verified tonnage categories and volume basis (G2, G3), a separate calculation tool can recompute Reg. 3 (GT = K1·V) and Reg. 4 directly from the submission: (4d/3D)² capped at 1, the cargo term at least 0.25·GT, NT at least 0.30·GT. Here N1 = N2 = 0 and the cargo term 14,722 exceeds both minima (7,160 and 8,592). OCX does not enforce the categories, and the OCX platform does not perform this calculation. |
| **Gap** | `TonnageData` holds only `Tonnage` and `DeadWeight`. NT, V, Vc, SBT and the regulatory basis cannot be exchanged (G1). |

## 4. Cross-cutting benefits

1. **One geometry, approved once.** Tonnage spaces can share geometry with,
   or reference, the panels class reviews for structural approval. OCX does
   not require this link, so agreement with the approved structure must still
   be verified, but against one model instead of two.
2. **Traceable space boundaries.** Where spaces are modelled as
   `PhysicalSpace` cells, each `CellBoundary` references the bounding panel
   or structural part; `CompartmentFace` surfaces can be compared with the
   panels geometrically. A surveyor can ask "which bulkhead limits
   tank 3P?" and get an answer from the data rather than from a plot.
3. **Independent recomputation and plausibility checks.** Given the model, a
   verifier can check that:
   - declared `Volume` matches a recomputed volume;
   - spaces do not overlap and leave no unintended gaps;
   - the sum of the spaces inside the hull does not exceed the hull volume;
   - port/starboard pairs agree;
   - every space has a purpose consistent with its tonnage category.
   These checks are not implemented in today's tools. OCX makes them possible
   because the data is structured.
4. **Change control between revisions.** The OCX platform's `ocx-integrity`
   tool produces a Merkle manifest of salted (HMAC-derived) hashes per part
   and aspect (identity, geometry, physical properties). It is not a digital
   signature. With the same key and profile, comparing the manifests of two
   submissions lists which hashed compartments and panels changed.
   - A compartment's hash changes when its purpose, volume, centre of
     gravity, face references or boundary curves change. The face surface
     geometry and `userDefinedPurpose` are not part of the compartment
     record.
   - A moved bulkhead changes the *panel's* hash. The surveyor therefore
     reviews changed panels together with the compartments that reference
     them.
   - The diff focuses the review but does not define its full scope.
     Re-verification must also cover spaces affected by changed shared
     geometry, changed classification evidence and global inputs (depth,
     draught). Unchanged compartment hashes alone do not justify exempting a
     space.
5. **Consistent categorisation.** `compartmentPurpose` uses a fixed
   vocabulary based on ISO 10303-215. The same tank is not called "C.O.T.",
   "cargo oil tank" and "R0101" in different documents.
6. **Audit trail.** The submission, the manifest and the surveyor's
   comments refer to stable part identifiers (GUIDs). Questions and answers
   remain linked to the exact model state they concern.

## 5. What OCX can carry today: gaps and recommendations

The table below reflects OCX 3.3.0 release candidate 1 (`3.3.0rc1`). The
gaps also apply to OCX 3.2.0, but `userDefinedPurpose` exists only in
3.3.0rc1; for 3.2.0, record user-defined meanings in the accompanying
cross-reference.

| # | Gap | Current OCX | Recommendation |
|---|---|---|---|
| G1 | Only one generic tonnage value can be exchanged | `TonnageData_T` contains only `Tonnage` and `DeadWeight` | Extend `TonnageData` with GT, NT, V, Vc, K1, K2, K3, N1, N2, SBT volume, reduced GT (Res. A.747(18)), regulatory basis (e.g. "ITC 69") and certificate date |
| G2 | Spaces cannot be flagged for tonnage | `Compartment_T` has `compartmentPurpose` only | Add an optional tonnage classification per compartment or physical space: `enclosed`, `excluded` (Reg. 2(5)), `cargoSpace` (for Vc), `segregatedBallast` |
| G3 | The volume basis is not stated | `CompartmentProperties_T/Volume` has no basis attribute | Add a basis attribute, e.g. `moulded` / `innerPlating` (Reg. 6) / `net` |
| G4 | Non-cargo spaces must declare a cargo | `Compartment_T` and `PhysicalSpace_T` end in a required `choice{BulkCargo, LiquidCargo, UnitCargo}` | Make the cargo choice optional (`minOccurs="0"`) so ballast tanks, voids and superstructure spaces need no dummy cargo |
| G5 | Superstructure spaces lack purposes | `compartmentPurpose` has `forecastle`, `poop` and `wheelhouse`, but no deckhouse, engine casing or funnel | Add `deckhouse`, `engine_casing`, `funnel`; otherwise use `user_defined` with an agreed `userDefinedPurpose` convention |
| G6 | No dedicated purpose for small appendages included in V | `Compartment_T` and `PhysicalSpace_T` can represent closed appendage volumes (masts, crane pedestals), but `compartmentPurpose` has no appendage value | Add `appendage`; meanwhile use `user_defined` with `userDefinedPurpose` (3.3.0rc1), subject to G4 |

## 6. Limitations

- OCX supplies geometry and classification. It does not apply the
  Convention. Decisions on excluded spaces, openings and IMO unified
  interpretations remain with the surveyor.
- The benefit depends on modelling fidelity. If the yard does not model
  compartments, or models them coarsely, the surveyor gains traceable
  structure but not traceable spaces.
- Tool support is partial. Today the OCX platform reads compartments, reports
  them (`validator report compartments`) and hashes them (`ocx-integrity`).
  It does **not** yet recompute volumes or tonnage. That is a natural
  follow-up, not an existing capability.
- Other tonnage regimes (Suez Canal, Panama Canal) use different space
  rules. They would benefit from the same data but are not assessed here.

## 7. Recommendations

**Surveyors: ask for the following in a tonnage submission**
1. The OCX model at the same revision as the tonnage report, with its
   ocx-integrity manifest.
2. Every space in the tonnage tables represented as an OCX `Compartment`
   (or `PhysicalSpace`) with the same name, and its `Volume` stated.
3. A cross-reference listing each tonnage space with its compartment GUID and
   tonnage category (enclosed / excluded / cargo / SBT), until OCX carries the
   category itself (G2).
4. For resubmissions: the manifest diff, used to focus re-verification on
   the changed spaces and panels, plus any spaces affected by changed shared
   geometry or global inputs.

**Yards: model the following**
- Compartments linked to the actual structural panels (as `PhysicalSpace`
  cells with `CellBoundary` references, or faces sharing the panel
  surfaces), including the superstructure and deckhouse tiers.
- `compartmentPurpose` set to the most specific value. Use `user_defined`
  with a clear `userDefinedPurpose` (3.3.0rc1) only where no value fits.

**OCX consortium: consider the schema changes G1–G6 in Section 5**
- G1 (tonnage results) and G2 (tonnage classification) are the most
  valuable.
- G4 (optional cargo element) is the smallest change and removes a modelling
  obstacle.
