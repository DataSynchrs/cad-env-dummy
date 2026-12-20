"""Copy the parts of the biped's left lower leg out of the published assembly (task author only; run once).

    docker run --rm -v "$PWD":/t -v <folder with the source STEP>:/src -w /t --user root <agent image> \
        cad-run source/extract_biped.py

Reads the Open Dynamic Robot Initiative's `biped_6dof_v1.STEP` (commit and hash in THIRD_PARTY.md) and writes each
solid named below, unchanged and where the assembly puts it, to source/odri/biped/<name>.step: the left lower leg
with its passive ankle (structure, ankle pin, foot, four silicone tube pieces, the M2.5 x 20 post with its two
washers and locknut, the two M3 knee screws) and three of the robot's other screws used as stock models (an
M2.5 x 6 and an M2.5 x 10 from the leg modules, an M3 x 16 from the hip).
"""

from pathlib import Path

import FreeCAD as App
import Import

OUT = Path(__file__).resolve().parent / "odri" / "biped"
TAKE = {
    "lower_leg_structure001": "lower_leg_structure_200mm",
    "foot": "foot_structure",
    "pin_5mm_28mm001": "pin_5_28",
    "foot_silicone_tube_elements": "tube_25_a", "foot_silicone_tube_elements003": "tube_25_b",
    "foot_silicone_tube_elements001": "tube_8_a", "foot_silicone_tube_elements004": "tube_8_b",
    "fastener_shcs_m2.5_050": "shcs_m2.5x20",
    "fastener_washer_m2.014": "washer_a", "fastener_washer_m2.015": "washer_b",
    "fastener_locknut_m2.001": "locknut",
    "fastener_shcs_m3_031": "shcs_m3x12_a", "fastener_shcs_m3_032": "shcs_m3x12_b",
    "fastener_shcs_m2.5_042": "shcs_m2.5x6", "fastener_shcs_m2.5_047": "shcs_m2.5x10",
    "fastener_shcs_m3_028": "shcs_m3x16",
}

doc = App.newDocument("Biped")
Import.insert("/src/biped_6dof_v1.STEP", doc.Name)
OUT.mkdir(parents=True, exist_ok=True)
found = {}
for o in doc.Objects:
    if o.TypeId == "Part::Feature" and o.Label in TAKE and len(o.Shape.Solids) == 1:
        shape = o.Shape.copy()
        shape.Placement = o.getGlobalPlacement()
        shape.exportStep(str(OUT / (TAKE[o.Label] + ".step")))
        found[o.Label] = round(shape.Volume, 3)
missing = sorted(set(TAKE) - set(found))
assert not missing, missing
print("wrote", len(found), found)
