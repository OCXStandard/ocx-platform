# OCX Tonnage Benefits Paper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Write `docs/OCX_Tonnage_Benefits.md`, a paper for class tonnage
surveyors on the benefits and gaps of using a 3D OCX model for ITC 69 tonnage
verification. It is grounded in an anonymised yard tonnage report.

**Architecture:** One Markdown document built section by section. Each task
adds one or two sections and commits. Verification is scripted:
- an anonymisation grep;
- a check that every XSD claim matches the vendored 3.3.0rc1 schema;
- a check that every quoted figure appears in the source report.

**Tech Stack:** Markdown, `uv run --no-project python` (stdlib `re`) for the
checks, git.

**Spec:** `docs/superpowers/specs/2026-12-09-ocx-tonnage-benefits-paper-design.md`

---

## Background for the writer (read once)

- **Source report:** `Tonnage report_OilChem.Tanker.pdf` (repo root,
  untracked). Do **not** commit it. Do **not** write the vessel name, IMO
  number, builder, builder's hull number or user ID into the paper. Call the
  ship "a 180 m oil/chemical tanker" or "the case vessel".
  Extract the report text with:
  `uv run --no-project --with pypdf python -c "from pypdf import PdfReader; print('\n'.join(p.extract_text() or '' for p in PdfReader('Tonnage report_OilChem.Tanker.pdf').pages))" > %TEMP%\tonnage.txt`
- **ITC 69 references used in the paper** (Annex I regulations):
  - Reg. 2(4): enclosed spaces.
  - Reg. 2(5): excluded spaces.
  - Reg. 3: GT = K1·V.
  - Reg. 4: NT = K2·Vc·(4d/3D)² + K3·(N1 + N2/10), where the first term is
    ≥ 0.25 GT and NT ≥ 0.30 GT.
  - Reg. 6: volumes are measured to the inner side of the shell or structural
    boundary plating.
  - Art. 2(8): length.
  - IMO Res. A.747(18): SBT tonnage entry.
- **OCX facts (3.3.0rc1 XSD,
  `packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1/OCX_Schema.xsd`):**
  - `TonnageData_T` = `xs:all{Tonnage, DeadWeight}`.
  - `Compartment_T` = `CompartmentProperties`, then `CompartmentFace`
    (1..n), optional `ExternalGeometryRef`, then a required
    `choice{BulkCargo|LiquidCargo|UnitCargo}`. Attribute `compartmentPurpose`
    is required.
  - `CompartmentProperties_T` = `CenterOfGravity`, `Volume`, then optional
    `AirPipeHeight`, `FillingHeight` and `ReliefValvePressure`.
  - `CompartmentFace_T` = `UnboundedGeometry` + `FaceBoundaryCurve`.
  - `PhysicalSpace_T` = `CompartmentProperties` + `Cell` (1..n) +
    `CrossFlow`, with the same cargo choice.
  - The `compartmentPurpose` enum has 63 values. It includes `ballast_tank`,
    `cargo_compartment`, `forecastle`, `poop`, `wheelhouse`, `void` and
    `user_defined`. It has no deckhouse, engine-casing, funnel or mast values.
- **Platform facts (must stay true):**
  - `IrCompartment` (`packages/ocx-model-core/src/ocx_model_core/model/ir/arrangement.py:10`)
    carries purpose, volume, face refs, face boundary curves and CoG.
  - `validator report compartments` lists compartments with volume and
    extents.
  - ocx-integrity hashes each compartment in three aspects
    (`packages/ocx-integrity/src/ocx_integrity/records/compartment.py:14-37`):
    - `identity`: purpose, heights, pressure;
    - `geometry`: face refs, boundary curves;
    - `physical`: volume, CoG.
  - The compartment hash changes when a **face reference** or **boundary
    curve** changes. A moved bulkhead panel changes the *panel's* hash, so the
    surveyor follows face refs to the panels. The paper must state this.
  - The platform does **not** compute volumes or tonnage. The paper must not
    claim it does.

---

### Task 1: Skeleton, summary placeholder heading, and Section 2 (The case)

**Files:**
- Create: `docs/OCX_Tonnage_Benefits.md`

- [ ] **Step 1: Create the file with this exact content**

```markdown
# Benefits of a 3D OCX Model for Tonnage Measurement

*A case study for class and flag tonnage surveyors (ITC 69)*

## 1. Summary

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

GT is built from the hull below the upper deck (87,670.35 m³) plus 14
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

## 4. Cross-cutting benefits

## 5. What OCX can carry today: gaps and recommendations

## 6. Limitations

## 7. Recommendations
```

- [ ] **Step 2: Verify the figures against the source**

Run:
```powershell
@'
import re,os
src=open(os.path.expandvars(r"%TEMP%\tonnage.txt"),encoding="utf-8",errors="ignore").read().replace("−","-")
for f in ["179.528","32.003","18.300","13.242","95597.30","0.2996","28640","53684.93","0.2946","0.9309","14722","8592","20540.9","6154","22486","87670.35"]:
    print(f, f in src)
'@ | uv run --no-project python -
```
Expected: every line ends with `True`.

- [ ] **Step 3: Commit**

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): paper skeleton and case description" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 2: Section 3 — step-by-step walkthrough

**Files:**
- Modify: `docs/OCX_Tonnage_Benefits.md` (fill the body under `## 3.`)

- [ ] **Step 1: Insert the following under the `## 3.` heading**

```markdown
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
| **Today** | 60 `ROOM` definitions, each bounded by six `LIM` values: numbers, frame references or surface names. Some limits mix literal values with named surfaces. For example, cargo tank R0115 uses the literal `2.14` where its neighbours use the deck surface `DK2.14`. |
| **Surveyor checks** | That each space is bounded correctly, that spaces do not overlap or leave gaps, and that each is included or excluded correctly (Reg. 2(4)/(5)). |
| **With OCX** | A `Compartment` is bounded by `CompartmentFace`s whose geometry follows the structural panels. Alternatively, a `PhysicalSpace` is defined by `Cell`s. Each compartment carries a `compartmentPurpose`, a `Volume` and a centre of gravity. |
| **Benefit** | Space boundaries trace to real structure. Mixed literal/named limits cannot occur. Declared volumes can be compared across port/starboard pairs and against a recomputation. For example, cargo tanks 8P/8S are reported as 3,449.27 / 3,438.75 m³. The difference may be genuine, but it is worth one question. |
| **Gap** | No flag for enclosed, excluded or SBT status (G2). A cargo element is required even for non-cargo spaces (G4). Superstructure and appendage purposes are missing (G5, G6). |

### 3.5 Tonnage formulas: V, Vc, SBT, GT, NT

| | |
|---|---|
| **Today** | The report states V, Vc, the K-factors, GT, NT and the SBT figures (p. 2). The inputs are the sums of the space volumes in the capacity tables (pp. 3–4). |
| **Surveyor checks** | Recomputes the formulas from the tabulated volumes and checks the categorisation of each space (cargo, SBT, other). |
| **With OCX** | Principal particulars (depth, draught) and each compartment's `Volume` and `compartmentPurpose` are in the model. The formulas can be recomputed directly from the submission. |
| **Benefit** | Inputs and results are consistent by construction. Space categorisation is explicit and machine-checkable. |
| **Gap** | `TonnageData` holds only `Tonnage` and `DeadWeight`. NT, V, Vc, SBT and the regulatory basis cannot be exchanged (G1). |
```

- [ ] **Step 2: Verify the quoted figures and anonymisation**

Run:
```powershell
@'
import re,os
src=open(os.path.expandvars(r"%TEMP%\tonnage.txt"),encoding="utf-8",errors="ignore").read().replace("−","-")
for f in ["3449.27","3438.75","0.014","0.016","2.14"]:
    print(f, f in src)
doc=open("docs/OCX_Tonnage_Benefits.md",encoding="utf-8").read()
for bad in ["TAURUS","1034008","Guangzhou","23110025","KHMO","46452","BJAHULLAB"]:
    print(bad, bad.lower() in doc.lower())
'@ | uv run --no-project python -
```
Expected: the five figures print `True`, and all seven identifiers print
`False`. `BJAHULLAB` is a yard file name, so it must stay out of the paper.

- [ ] **Step 3: Commit**

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): step-by-step walkthrough" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 3: Section 4 — cross-cutting benefits

**Files:**
- Modify: `docs/OCX_Tonnage_Benefits.md` (fill under `## 4.`)

- [ ] **Step 1: Insert under `## 4.`**

```markdown
1. **One geometry, approved once.** Tonnage spaces are bounded by the same
   panels class reviews for structural approval. Disagreements between the
   tonnage model and the approved structure are no longer possible.
2. **Traceable space boundaries.** Every `CompartmentFace` can be followed to
   the structure that bounds it. A surveyor can ask "which bulkhead limits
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
   tool produces a signed manifest of salted hashes per part and aspect
   (identity, geometry, physical properties). Comparing the manifests of two
   submissions lists exactly which compartments and panels changed.
   - A compartment's hash changes when its purpose, volume, centre of
     gravity, face references or boundary curves change.
   - A moved bulkhead changes the *panel's* hash. The surveyor therefore
     reviews changed panels together with the compartments that reference
     them.
   - Only changed spaces need re-verification.
5. **Consistent categorisation.** `compartmentPurpose` uses a fixed
   vocabulary based on ISO 10303-215. The same tank is not called "C.O.T.",
   "cargo oil tank" and "R0101" in different documents.
6. **Audit trail.** The submission, the manifest and the surveyor's
   comments refer to stable part identifiers (GUIDs). Questions and answers
   remain linked to the exact model state they concern.
```

- [ ] **Step 2: Verify the integrity claims against code**

Run:
```powershell
uv run --no-project python -c "s=open(r'packages\ocx-integrity\src\ocx_integrity\records\compartment.py').read(); print(all(k in s for k in ['compartment_purpose','face_refs','face_boundary_curves','volume','cog']))"
```
Expected: `True`

- [ ] **Step 3: Commit**

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): cross-cutting benefits" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 4: Section 5 — gap analysis

**Files:**
- Modify: `docs/OCX_Tonnage_Benefits.md` (fill under `## 5.`)

- [ ] **Step 1: Insert under `## 5.`**

```markdown
The table below reflects OCX 3.3.0 release candidate 1 (`3.3.0rc1`). OCX
3.2.0 has the same structure for each item listed.

| # | Gap | Current OCX | Recommendation |
|---|---|---|---|
| G1 | Tonnage results cannot be exchanged | `TonnageData_T` contains only `Tonnage` and `DeadWeight` | Extend `TonnageData` with GT, NT, V, Vc, K1, K2, K3, N1, N2, SBT volume, reduced GT (Res. A.747(18)), regulatory basis (e.g. "ITC 69") and certificate date |
| G2 | Spaces cannot be flagged for tonnage | `Compartment_T` has `compartmentPurpose` only | Add an optional tonnage classification per compartment or physical space: `enclosed`, `excluded` (Reg. 2(5)), `cargoSpace` (for Vc), `segregatedBallast` |
| G3 | The volume basis is not stated | `CompartmentProperties_T/Volume` has no basis attribute | Add a basis attribute, e.g. `moulded` / `innerPlating` (Reg. 6) / `net` |
| G4 | Non-cargo spaces must declare a cargo | `Compartment_T` and `PhysicalSpace_T` end in a required `choice{BulkCargo, LiquidCargo, UnitCargo}` | Make the cargo choice optional (`minOccurs="0"`) so ballast tanks, voids and superstructure spaces need no dummy cargo |
| G5 | Superstructure spaces lack purposes | `compartmentPurpose` has `forecastle`, `poop` and `wheelhouse`, but no deckhouse, engine casing or funnel | Add `deckhouse`, `engine_casing`, `funnel`; otherwise use `user_defined` with an agreed `userDefinedPurpose` convention |
| G6 | Small appendages included in V | No compartment-like concept for masts, crane pedestals and similar enclosed volumes | Allow these as `PhysicalSpace` with a purpose such as `appendage`; until then, tabulate them separately |
```

- [ ] **Step 2: Verify every XSD claim**

Run:
```powershell
@'
import re
s=open("packages/ocx-model-core/src/ocx_model_core/schemas/ocx_330rc1/OCX_Schema.xsd",encoding="utf-8").read()
def ct(n): return re.search(r'<xs:complexType name="'+n+r'".*?</xs:complexType>',s,re.S).group(0)
t=ct("TonnageData_T"); print("G1", set(re.findall(r'ref="ocx:(\w+)"',t))=={"Tonnage","DeadWeight"})
p=ct("CompartmentProperties_T"); print("G3", "basis" not in p.lower())
for n in ["Compartment_T","PhysicalSpace_T"]:
    c=ct(n); ch=re.search(r'<xs:choice>(.*?)</xs:choice>',c,re.S); print("G4",n, ch is not None and "BulkCargo" in ch.group(1))
e=re.search(r'<xs:attribute name="compartmentPurpose".*?</xs:attribute>',s,re.S).group(0); vals=set(re.findall(r'value="([^"]+)"',e))
print("G5", {"forecastle","poop","wheelhouse"}<=vals, not ({"deckhouse","engine_casing","funnel"} & vals), len(vals))
'@ | uv run --no-project python -
```
Expected: every check prints `True`, and the enum count is `63`.

- [ ] **Step 3: Commit**

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): OCX gap analysis" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 5: Sections 6, 7 and 1 (limitations, recommendations, summary)

**Files:**
- Modify: `docs/OCX_Tonnage_Benefits.md` (fill under `## 6.`, `## 7.`, `## 1.`)

- [ ] **Step 1: Insert under `## 6.`**

```markdown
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
```

- [ ] **Step 2: Insert under `## 7.`**

```markdown
**Surveyors: ask for the following in a tonnage submission**
1. The OCX model at the same revision as the tonnage report, with its
   ocx-integrity manifest.
2. Every space in the tonnage tables represented as an OCX `Compartment`
   (or `PhysicalSpace`) with the same name, and its `Volume` stated.
3. A cross-reference listing each tonnage space with its compartment GUID and
   tonnage category (enclosed / excluded / cargo / SBT), until OCX carries the
   category itself (G2).
4. For resubmissions: the manifest diff, used to limit re-verification to the
   changed spaces and panels.

**Yards: model the following**
- Compartments bounded by the actual structural panels, including the
  superstructure and deckhouse tiers.
- `compartmentPurpose` set to the most specific value. Use `user_defined`
  with a clear `userDefinedPurpose` only where no value fits.

**OCX consortium: consider the schema changes G1–G6 in Section 5**
- G1 (tonnage results) and G2 (tonnage classification) are the most
  valuable.
- G4 (optional cargo element) is the smallest change and removes a modelling
  obstacle.
```

- [ ] **Step 3: Insert under `## 1.`**

```markdown
- In the case report, about **700 coordinates and 60 space definitions** are
  typed by hand. None of them is linked to the structure class has approved.
- An OCX model lets tonnage spaces be bounded by the **same approved
  structure**, so the geometry is checked once.
- Space volumes, purposes and boundaries become **structured data**. This
  enables independent recomputation and plausibility checks: overlaps, gaps,
  port/starboard symmetry, declared vs. computed volume.
- **Integrity manifests** show exactly which spaces and panels changed
  between submissions, so re-verification can be limited to them.
- OCX 3.3.0rc1 **cannot yet exchange tonnage results** or flag spaces as
  enclosed, excluded, cargo or SBT. Six schema gaps are listed with
  recommendations.
- OCX does not replace the Convention or the surveyor's judgement. It removes
  transcription and makes the evidence traceable.
```

- [ ] **Step 4: Commit**

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): summary, limitations, recommendations" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```

---

### Task 6: Final verification

**Files:**
- Read: `docs/OCX_Tonnage_Benefits.md`

- [ ] **Step 1: Anonymisation and empty-section check**

Run:
```powershell
@'
import re
doc=open("docs/OCX_Tonnage_Benefits.md",encoding="utf-8").read()
print("leaks", [b for b in ["TAURUS","1034008","Guangzhou","23110025","KHMO","46452","BJAHULLAB","MARSHALL"] if b.lower() in doc.lower()])
secs=re.split(r'^## ',doc,flags=re.M)[1:]
print("empty", [s.splitlines()[0] for s in secs if len(s.strip().splitlines())<3])
print("tables in s3", doc.split("## 3.")[1].split("## 4.")[0].count("**Gap**"))
print("todo", re.findall(r'TBD|TODO|XXX',doc))
'@ | uv run --no-project python -
```
Expected: `leaks []`, `empty []`, `tables in s3 5`, `todo []`.

- [ ] **Step 2: Confirm the source PDF is not staged**

Run: `git --no-pager status --short "Tonnage report_OilChem.Tanker.pdf"`
Expected: `?? Tonnage report_OilChem.Tanker.pdf` (untracked, not added).

- [ ] **Step 3: Read the whole paper once, top to bottom**

Check that it reads in under 20 minutes, that every OCX term is explained on
first use, and that no claim says the platform computes volumes or tonnage.
Fix anything you find, then commit:

```powershell
git add docs/OCX_Tonnage_Benefits.md
git commit -m "docs(tonnage): final review fixes" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
```
(Skip the commit if there were no changes.)
