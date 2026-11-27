# ocx-model-core

Parse OCX `.3docx` ship model files into a schema-neutral intermediate
representation (IR), with offline XSD schema validation against vendored
OCX schemas.

Part of the ocx-platform workspace. See the repository root README.

## Converting models to the latest schema

```python
from ocx_model_core import convert, open_conversion
from ocx_model_core.model.ir import Quantity

result = convert("model.3docx", "model_v320.3docx")   # 3.0.x / 3.1.0 / 3.2.0 → 3.2.0
print(result.valid, len(result.dropped), len(result.synthesized))

session = open_conversion("model.3docx")               # edit the IR on the way
session.ir.plates["p1"].thickness = Quantity(14.0, "Umm")
session.write("model_v320.3docx")
```

Owned IR fields (scantlings, materials, sections, names, refs) are written
back when edited; everything else is carried over from the source. Values
with no 3.2.0 home and placeholders for newly required fields are reported,
never silently lost. Steel grades without a 3.2.0 equivalent are mapped to
the nearest `GradeValue` (e.g. `D36` → `DH`) and reported as dropped.
Deleting an element whose child parts are still in the IR raises
`ConversionError`.
