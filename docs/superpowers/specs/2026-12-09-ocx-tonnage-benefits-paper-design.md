# Design: Paper — Benefits of a 3D OCX Model for Tonnage Measurement

Date: 2026-12-09
Status: Approved design (brainstorming)
Deliverable: `docs/OCX_Tonnage_Benefits.md` (documentation only, no code)

## Purpose

Show class and flag **tonnage surveyors** what a 3D OCX model would add when
verifying a tonnage calculation under the International Convention on Tonnage
Measurement of Ships, 1969 (ITC 69). The paper must be honest about what
OCX 3.2.0 / 3.3.0rc1 can carry today, and it must list the gaps as schema
recommendations.

## Source evidence

The source is the yard tonnage report `Tonnage report_OilChem.Tanker.pdf`
(57 pages, NAPA-style output). It is **anonymised** in the paper as "a 180 m
oil/chemical tanker". The paper must not include the vessel name, IMO number,
builder, hull number or user ID. Numerical figures may be quoted.

| Item | Value |
|---|---|
| L (Art. 2(8)) / B / D / T | 179.528 m / 32.003 m / 18.300 m / 13.242 m |
| Total volume V | 95,597.30 m³ |
| GT (K1 = 0.2996) | 28,640 |
| Cargo volume VC | 53,684.93 m³ (16 cargo oil tanks + 2 slop tanks) |
| NT (K2 = 0.2946, (4d/3D)² = 0.9309) | 14,722 (governs over 0.30 GT = 8,592) |
| SBT volume / tonnage / reduced GT | 20,540.9 m³ / 6,154 / 22,486 |
| Gross-tonnage spaces | TONHULL + 14 superstructure/deckhouse/appendage spaces |

Manual input counted in the "Tonnage DEF" appendix (pp. 44–57):
- 60 `ROOM` and 50 `LIM` space definitions.
- About 700 typed coordinate tuples, of which 200 define the corrugated
  longitudinal bulkhead (`LB`) alone.
- 16 `CYL`, 19 `FCS` (67 `FAC` sections), 5 `PLA`, 3 `CNS` and 10 `SUR`
  surface definitions.
- The hull is imported from IGES (`TEMP>BJAHULLAB.IGS`).
- Transverse corrugated bulkheads are written as `#frame±offset` polylines
  and copied per tank.
- Some evidence of manual-entry risk:
  - R0115 uses a literal `2.14` where its siblings use `DK2.14`.
  - Port/starboard pairs differ: R0115 is 3,449.27 m³ and R0116 is 3,438.75 m³.

The paper may present these as *observations that show why a cross-check is
valuable*. It must not call them errors, because the asymmetry may be real.

## Structure (approach A: evidence-led case study, about 6–8 pages)

1. **Summary.** 5–7 bullets covering the key benefits and gaps.
2. **The case.** The anonymised particulars table above, plus what the report
   contains and how much of it is hand-entered geometry (the counts above).
3. **Step-by-step walkthrough.** Each step gets one table with the columns
   *Today | What the surveyor checks | With OCX | Benefit | Gap*:
   1. Reference system and frame table (`CoordinateSystem`, `FrameTables`).
   2. Hull surface: IGES import vs. OCX `Vessel`/shell panel geometry.
   3. Internal boundaries (corrugated bulkheads, inner hull, decks): typed
      polylines vs. panel `UnboundedGeometry`, including corrugations.
   4. Space definitions: `ROOM`/`LIM` boxes vs. `Compartment` +
      `CompartmentFace` (referencing panels) or `PhysicalSpace` + `Cell`.
   5. VC, SBT, GT and NT: formulas and inputs, and which inputs OCX carries
      (principal particulars, compartment `Volume`, `compartmentPurpose`).
4. **Cross-cutting benefits.**
   - A single geometry source shared with structural class approval.
   - Traceable space boundaries.
   - Independent volume recomputation and plausibility checks: no gaps or
     overlaps, the sum of spaces within the moulded hull, port/starboard
     symmetry, and declared vs. computed `Volume`.
   - Change control: ocx-integrity aspect hashes and the Merkle manifest show
     which spaces changed between revisions, so only those need re-checking.
   - Consistent categorisation of spaces through `compartmentPurpose`.
   - An audit trail.
5. **OCX gap analysis and schema recommendations.** Each gap has the current
   state (cite the 3.3.0rc1 XSD type) and a recommendation:
   - `TonnageData_T` has only `Tonnage` and `DeadWeight`. It is missing NT,
     V, VC, SBT volume, the K-factors, the Convention/regulation basis and the
     certificate date.
   - There are no flags for included/excluded spaces, enclosed/open spaces
     (Reg. 2(4)/(5)), SBT designation or cargo-space status for NT.
   - The volume basis is not stated. Volumes are measured to the inner side
     of the shell or structural boundary plating (Reg. 6), while OCX
     geometry is typically moulded. The report's shell 0.014 m and keel
     0.016 m show that the basis matters.
   - There is no field for the SBT reduced gross tonnage under IMO Res.
     A.747(18).
   - `Compartment_T` requires a `BulkCargo|LiquidCargo|UnitCargo` choice,
     which is awkward for ballast tanks, voids and superstructure spaces.
   - `compartmentPurpose` has `forecastle`, `poop` and `wheelhouse` but no
     values for deckhouse tiers, engine casing, funnel or other appendages.
   - There is no representation for small appendages (radar mast, hose
     crane) that are included in V.
6. **Limitations.**
   - OCX supplies geometry and classification. It does not replace the
     Convention's interpretations (e.g. excluded spaces, IMO interpretations)
     or the surveyor's judgement.
   - The yard must model the spaces at sufficient fidelity.
   - Tool support for volume computation from OCX is not yet in the platform.
     It is a possible follow-up and is not claimed as existing.
7. **Recommendations.**
   - For surveyors: what to request in a submission.
   - For yards: what to model.
   - For the OCX consortium: the schema changes from section 5.

## Style and constraints

- Audience: class tonnage surveyors. Use Convention terminology (Reg./Art.
  references) and explain OCX terms briefly the first time they appear.
- Claims about OCX must be checkable against the vendored XSDs in
  `packages/ocx-model-core/src/ocx_model_core/schemas/`.
- Claims about platform capabilities must match code that exists:
  - compartment parsing → `IrCompartment`
  - the compartments report
  - ocx-integrity
- No figures beyond those in the source report and the counts above.
- Markdown with tables. No images are required.

## Out of scope

- Any code, including tonnage or volume computation features.
- Schema change proposals beyond a short recommendation per gap.
- Other tonnage regimes (Suez/Panama). These get at most one sentence.

## Success criteria

- Every walkthrough step has the five-column table filled in.
- Every gap cites the XSD type or attribute concerned.
- No identifying vessel data appears in the paper.
- A tonnage surveyor can read the paper in under 20 minutes and come away
  with concrete submission requests.
