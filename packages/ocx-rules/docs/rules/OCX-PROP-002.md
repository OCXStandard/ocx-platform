# OCX-PROP-002 — Panel weight/CoG consistent

| Field | Value |
|---|---|
| Rule ID | OCX-PROP-002 |
| Title | Panel weight/CoG consistent |
| Category | properties |
| Severity | warning |
| Rule type | custom check |
| Requires | ir, geometry |
| Implementation | `checks/properties.py:panel_weight_cog_consistent` |
| Reviewed | no |

## Description

Panel declared weight and centre of gravity cover the complete panel and must
reconcile with the sum of all children parented to it: plates, stiffeners,
edge reinforcements, brackets and pillars. The OCX-IF validation approach
treats weight and centre of gravity as the explicit top-level statistics: "to
get the correct weight and center of gravity, **all** the plates, stiffeners,
pillars, brackets in the model related to the panel must have the correct
physical properties". This check aggregates the declared dry weights of every
part whose `ParentRef` points at the panel, compares the sum against the
panel's own declared dry weight (relative tolerance
`relative_tolerance = 0.02`, i.e. 2 %), and separately compares the panel's
declared centre of gravity against the mass-weighted mean of the children's
centres of gravity (distance tolerance `cog_tolerance_mm = 50.0` mm). Panels
with no declared mass properties, or with no children carrying a declared
mass, are skipped (lean-pass). Children without a declared mass simply do not
contribute; children without a CoG contribute to the weight sum but not to the
CoG mean.

## Check logic (pseudo code)

```
panel_weight_cog_consistent(context, params):
    tol       = params.relative_tolerance          # TOML: 0.02
    cog_tol_m = params.cog_tolerance_mm / 1000.0   # TOML: 50.0 mm -> 0.05 m
    geo = context.geometry                         # GeometryContext
    for (pid, panel) in context.vessel.panels:
        # helper _declared_weight_kg: moulded first, physical fallback, SI kg
        panel_mass = _declared_weight_kg(geo, panel.mass_properties)
        # helper _declared_cog: moulded_cog or physical_cog
        panel_cog  = _declared_cog(panel.mass_properties)
        if panel_mass is None and panel_cog is None:   skip panel

        children = []
        for part in plates + stiffeners + edge_reinforcements
                    + brackets + pillars:              # all vessel dicts
            if part.parent_ref is not a PANEL ref to pid:  continue
            mass = _declared_weight_kg(geo, part.mass_properties)
            if mass is None:                           continue
            children.append((mass, _declared_cog(part.mass_properties)))
        if children is empty:                          skip panel

        total = sum of child masses
        if panel_mass is not None and panel_mass > 0.0:
            if abs(total - panel_mass) / panel_mass > tol:   # 0.02
                emit Finding("Panel declared dry weight ... deviates from
                              the sum of its child part weights ... by more
                              than 2%", element_id=pid, guid=panel.guidref)

        if panel_cog is not None:
            # helper _cog_m: IrCog -> (x, y, z) in metres via
            # geo.length.to_m(value, unit) per coordinate
            weighted = [(m, _cog_m(geo.length, c)) for (m, c) in children
                        if c is not None]
            w_total = sum of weighted masses
            if weighted non-empty and w_total > 0.0:
                child_cog = sum(m * p) / w_total       # mass-weighted mean
                dist = |child_cog - _cog_m(geo.length, panel_cog)|  # euclidean, m
                if dist > cog_tol_m:                   # 0.05 m
                    emit Finding("Panel centre of gravity deviates from the
                                  mass-weighted child centre of gravity by
                                  X mm, exceeding 50.0 mm",
                                  element_id=pid, guid=panel.guidref)
```

GeometryContext services called: `to_si` (quantity → SI kg, inside
`_declared_weight_kg`) and `length` (a `LengthResolver` whose `to_m` converts
each CoG coordinate to metres inside `_cog_m`). No surface/curve geometry is
evaluated — this check reconciles declared quantities only.

## Flow

```mermaid
flowchart TD
    A[for each panel in vessel] --> B{panel declares mass or CoG?}
    B -->|no| S[skip panel]
    B -->|yes| C["collect children parented to panel: plates, stiffeners, edge reinforcements, brackets, pillars"]
    C --> D{any child with declared mass?}
    D -->|no| S
    D -->|yes| E{"panel mass > 0 and |sum - panel mass| / panel mass > 0.02?"}
    E -->|yes| F[emit weight finding]
    E -->|no| G{panel CoG declared?}
    F --> G
    G -->|no| P[PASS]
    G -->|yes| H["mass-weighted child CoG distance > 50 mm?"]
    H -->|yes| I[emit CoG finding]
    H -->|no| P
```

## Example

### Compliant

```xml
<!-- Source: tests/data/ocx_320_stubs/panel.3docx (trimmed) -->
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <ocx:MassProperties>
                <!-- child mass + CoG contributing to the reconciliation -->
                <ocx:MouldedDryWeight numericvalue="2235.5985955" unit="UKg"/>
                <ocx:MouldedCenterOfGravity coordinates="4.5 6.9391348 4.148657" unit="Um"/>
            </ocx:MassProperties>
        </ocx:Plate>
    </ocx:ComposedOf>
    <ocx:MassProperties>
        <!-- panel declared mass: 5193.27 kg = plate 2235.60 kg + seven
             stiffeners (288.88 + 462.21 + 777.09 + 450.07 + 370.61
             + 319.93 + 288.88) kg  ✓ within 2 %;
             declared CoG matches the mass-weighted child CoG within 50 mm -->
        <ocx:MouldedDryWeight numericvalue="5193.2686141" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="3.9338158 6.9236893 4.1646682" unit="Um"/>
    </ocx:MassProperties>
    <ocx:StiffenedBy>
        <ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000"
                       ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015"
                       ocx:orientationRule="X-plane">
            <ocx:MassProperties>
                <!-- child mass + CoG contributing to the reconciliation -->
                <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
                <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
            </ocx:MassProperties>
        </ocx:Stiffener>
        <!-- ... six more stiffeners with MassProperties trimmed ... -->
    </ocx:StiffenedBy>
</ocx:Panel>
```

### Violating

```xml
<ocx:Panel xmlns:ocx="https://3docx.org/fileadmin//ocx_schema//V320//OCX_Schema.xsd"
           id="nplcid7" name="Sh-Extrude.1"
           ocx:GUIDRef="b734c371-6239-4efe-a757-69a01eb1e891"
           ocx:functionType="SHELL" ocx:tightness="Undefined">
    <ocx:ComposedOf>
        <ocx:Plate id="nplcid22" name="Aluminum-5mm"
                   ocx:GUIDRef="f1e1b556-0a12-4d49-a127-bb539dbc88b6">
            <ocx:MassProperties>
                <ocx:MouldedDryWeight numericvalue="2235.5985955" unit="UKg"/>
                <ocx:MouldedCenterOfGravity coordinates="4.5 6.9391348 4.148657" unit="Um"/>
            </ocx:MassProperties>
        </ocx:Plate>
    </ocx:ComposedOf>
    <ocx:MassProperties>
        <ocx:MouldedDryWeight numericvalue="4500.0" unit="UKg"/>
        <ocx:MouldedCenterOfGravity coordinates="3.9338158 6.9236893 4.1646682" unit="Um"/>
    </ocx:MassProperties>
    <ocx:StiffenedBy>
        <ocx:Stiffener id="nplcid9" name="ShVStf-Y=1000"
                       ocx:GUIDRef="cffd5921-2cdc-45f7-a623-b610fd794015"
                       ocx:orientationRule="X-plane">
            <ocx:MassProperties>
                <ocx:MouldedDryWeight numericvalue="288.8798185" unit="UKg"/>
                <ocx:MouldedCenterOfGravity coordinates="0.9995455 6.8748786 4.2129789" unit="Um"/>
            </ocx:MassProperties>
        </ocx:Stiffener>
        <!-- ... six more stiffeners with MassProperties trimmed ... -->
    </ocx:StiffenedBy>
</ocx:Panel>
<!-- VIOLATION: panel declared dry weight 4500 kg deviates from the sum of its
     child part weights 5193.27 kg by ~15.4 %, exceeding the 2 % tolerance -->
```
