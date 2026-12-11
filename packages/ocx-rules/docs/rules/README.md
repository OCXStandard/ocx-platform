# OCX best-practice rule catalogue

This catalogue documents the configurable best-practice rule pack of the
`ocx-rules` package, located at
[`packages/ocx-rules/src/ocx_rules/packs/best_practice/`](../../src/ocx_rules/packs/best_practice/).
Each rule is declared in a TOML catalogue and implemented either by a
parameterized check primitive or a custom Python check function. The rules
encode the best-practice recommendations of the OCX wiki. Every rule links
to a detail page describing the rule, its implemented check logic as pseudo
code, a flow diagram, and annotated compliant/violating 3Docx XML examples.

Pages are written by the `rule-docs-writer` skill
(`.github/skills/rule-docs-writer/`) and verified by a human; the
`Reviewed` row on each page records that sign-off.

## Identity

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-ID-001](OCX-ID-001.md) | Structural objects carry GUIDRef and id | error | custom | implemented |
| [OCX-ID-002](OCX-ID-002.md) | GUIDs are unique | error | primitive | implemented |
| [OCX-ID-003](OCX-ID-003.md) | Local ids are unique | error | primitive | implemented |
| [OCX-ID-004](OCX-ID-004.md) | Geometry objects carry a local id | error | custom | implemented |
| [OCX-ID-005](OCX-ID-005.md) | Names are not identifiers | info | custom | implemented |

## Document

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-DOC-001](OCX-DOC-001.md) | schemaLocation names the namespace/XSD tuple | error | custom | implemented |
| [OCX-DOC-002](OCX-DOC-002.md) | Root declarations present | error | custom | implemented |
| [OCX-DOC-003](OCX-DOC-003.md) | Units fully declared | error | custom | implemented |
| [OCX-DOC-004](OCX-DOC-004.md) | Unit and dimension references resolve | error | custom | implemented |
| [OCX-DOC-005](OCX-DOC-005.md) | Enumerated root units preferred | warning | custom | implemented |

## References

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-REF-001](OCX-REF-001.md) | All references resolve | error | primitive | implemented |
| [OCX-REF-002](OCX-REF-002.md) | Panel contains at least one plate | error | primitive | implemented |
| [OCX-REF-003](OCX-REF-003.md) | Stiffener has one end configuration per end | error | custom | implemented |
| [OCX-REF-004](OCX-REF-004.md) | Slot carries at most two LugPlateRef | error | custom | implemented |
| [OCX-REF-005](OCX-REF-005.md) | Connectivity is explicit | error | custom | implemented |
| [OCX-REF-006](OCX-REF-006.md) | Exactly one root coordinate system | error | primitive | implemented |
| [OCX-REF-007](OCX-REF-007.md) | Panel represented as OccurrenceGroup | error | custom | implemented |
| [OCX-REF-008](OCX-REF-008.md) | Single hole representation | warning | custom | implemented |

## Properties

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-PROP-001](OCX-PROP-001.md) | Plate weight consistent | warning | custom | implemented |
| [OCX-PROP-002](OCX-PROP-002.md) | Panel weight/CoG consistent | warning | custom | implemented |
| [OCX-PROP-003](OCX-PROP-003.md) | Profile parameters close | error | custom | implemented |
| [OCX-PROP-004](OCX-PROP-004.md) | Renewal thickness on instance | error | custom | implemented |
| [OCX-PROP-006](OCX-PROP-006.md) | Position/COG not shared across parts | warning | custom | implemented |

## Topology

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-TOP-001](OCX-TOP-001.md) | Panel LimitedBy closes | error | custom | implemented |
| [OCX-TOP-002](OCX-TOP-002.md) | Composite curves continuous | error | custom | implemented |
| [OCX-TOP-003](OCX-TOP-003.md) | Hole contours closed | error | custom | implemented |
| [OCX-TOP-004](OCX-TOP-004.md) | Holes do not split plates | error | custom | implemented |
| [OCX-TOP-005](OCX-TOP-005.md) | Seam topology valid | error | custom | implemented |
| [OCX-TOP-006](OCX-TOP-006.md) | Compartment boundaries closed | error | custom | deferred |
| [OCX-TOP-007](OCX-TOP-007.md) | Compartments disjoint | warning | custom | deferred |
| [OCX-TOP-008](OCX-TOP-008.md) | Surface normals and boundaries consistent | error | custom | implemented |
| [OCX-TOP-009](OCX-TOP-009.md) | Stiffener inclinations consistent | error | custom | implemented |
| [OCX-TOP-010](OCX-TOP-010.md) | Inclination position on trace | error | custom | implemented |
| [OCX-TOP-011](OCX-TOP-011.md) | Web direction not in plate plane | error | custom | implemented |
| [OCX-TOP-012](OCX-TOP-012.md) | Web direction close to surface normal | warning | custom | implemented |

## Curves & surfaces

| Rule ID | Title | Severity | Rule type | Status |
|---|---|---|---|---|
| [OCX-GEO-001](OCX-GEO-001.md) | NURBS control-point count | error | custom | implemented |
| [OCX-GEO-002](OCX-GEO-002.md) | NURBS knots non-decreasing | error | custom | implemented |
| [OCX-GEO-003](OCX-GEO-003.md) | NURBS knot multiplicity | error | custom | implemented |
| [OCX-GEO-004](OCX-GEO-004.md) | Closed polylines well-formed | error | custom | implemented |
| [OCX-GEO-005](OCX-GEO-005.md) | Catalogue hole contours planar and centered | warning | custom | implemented |
| [OCX-GEO-006](OCX-GEO-006.md) | Surface PointOnSurface on trimmed surface | error | custom | implemented |
