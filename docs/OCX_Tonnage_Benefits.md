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
