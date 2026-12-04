# Draft OCX data bindings

Generated xsdata bindings for OCX schema versions that are not (yet) on PyPI
in the `ocx` package. `DynamicLoader` falls back to
`ocx_model_core._draft_bindings.<pkg>.<pkg>` when `ocx.<pkg>.<pkg>` cannot be
found, and logs a warning once per module.

| Folder | Source XSD |
| --- | --- |
| `ocx_330rc1/` | `schemas/ocx_330rc1/OCX_Schema.xsd` (OCX 3.3.0 draft, relabelled) |

Do not edit the generated files. To regenerate (from an empty work dir):

    uvx --with packaging --with "xsdata[cli,lxml]==26.2" --with loguru --with typer \
        --from ocx_databinding databinding generate <path-to>/OCX_Schema.xsd ocx 3.3.0rc1

then copy `ocx/ocx_330rc1/{__init__.py, ocx_330rc1.py}` here.

If xsdata cannot fetch the remote UnitsML import (`warning: Resource not found
…unitsmlSchema_lite-0.9.18.xsd` / `Reset absent type: UnitsML`), generate from a
copy of `OCX_Schema.xsd` placed next to the vendored
`unitsmlSchema_lite-0.9.18.xsd`, with the `xs:import` `schemaLocation` rewritten
to `unitsmlSchema_lite-0.9.18.xsd`. A correct run emits no warnings.

Delete a folder once the `ocx` package ships that version.
