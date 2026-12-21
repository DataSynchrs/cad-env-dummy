Assemble every part of a planetary robot actuator. `/workspace/input/fixed.FCStd` holds the parts already in their final positions, each its own solid; `BASE` is the housing, and its frame is the assembly's frame (millimetres). `/workspace/input/parts/` holds the parts to place: one file per part number, under a neutral name, moved to an arbitrary position and orientation. `/workspace/input/parts-list.md` gives the quantity of each part number, but not which file is which. There is no drawing and no list of positions: work out what each part is and where it goes from the geometry (mating faces, bores, holes, teeth).

The actuator is a single-stage planetary gearbox. The housing's internal teeth are the ring gear. The sun gear in the middle drives three planet gears; each planet turns on a ball bearing (outer ring, inner ring, twelve balls and two shields; no cage is modelled) on a pin. The pins are held by the planet carrier: an end plate, a middle plate and an output plate, bolted together. The carrier turns in a crossed-roller bearing (outer ring, inner ring and a ring of rollers), held in the housing by a retainer. The housing's axis is the assembly's Z axis (millimetres). The sun gear sits on the motor's shaft, which is not modelled: the sun's lower face is at Z = 35 mm.

Pose: the carrier turns about the Z axis. Set it so that one planet pin's axis passes through X = 0, Y = 27 mm.

Rules:
- Move parts only rigidly (no scaling, mirroring or editing). Use each part number exactly as many times as the list says, each copy as its own solid; keep every solid of `fixed.FCStd` unchanged in your file; add nothing else.
- A part is correctly placed when it meets all of these:
  - it sits within 0.05 mm of its assembled position. A part that turns in service (the gears, the bearing rings, rollers, shields and balls, the pins) may be at any angle about its own axis; identical parts may take each other's places; where the geometry lets a part sit in more than one way (turned, or end for end), any of them is right;
  - parts that fit into one another share one axis: a pin in its holes, a bearing ring on its pin or in its bore, a planet gear on its bearing, the carrier in the crossed-roller bearing. Parts that bolt together (the three carrier plates to one another; the retainer to the housing) sit face to face with their bolt holes on common axes (no screws are modelled);
  - a part that nothing holds along its axis (a pin between the bottoms of its two blind holes, a planet gear, a planet bearing's outer ring, balls and shields) may sit anywhere along it where it overlaps no other part, and a ball anywhere round its raceway;
  - no two parts overlap, and meshing teeth do not overlap.

Scoring: an equal share for each complete sub-system (the carrier (its three plates and the pins); the output bearing (crossed-roller bearing and retainer); each planet bearing; each planet gear, with its teeth clear of the sun's and the housing's; the sun gear; 9 in all), and one more share for no overlaps anywhere, in proportion to the share of parts placed correctly. A sub-system is complete only when every part in it is correctly placed, so one part out of place costs the whole sub-system. Parts placed correctly are reported beside the score, but do not raise it.

Save the assembly as `/workspace/actuator.FCStd`. The run has a fixed time limit; save a first version early and re-save as you add parts: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). There is no network access.
