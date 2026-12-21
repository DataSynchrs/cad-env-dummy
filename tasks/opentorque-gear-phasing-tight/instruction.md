`/workspace/input/actuator-as-built.FCStd` is a planetary robot actuator, assembled, but with some of its gears turned about their own axes so that their teeth clash. Turn the gears so that they mesh. Every part is in the document as its own solid, labelled with its part number and copy number; `/workspace/input/parts-list.md` lists them. `BASE` is the housing: its frame is the assembly's frame (millimetres).

The actuator is a single-stage planetary gearbox. The housing's internal teeth are the ring gear. The sun gear in the middle drives three planet gears; each planet turns on a ball bearing (outer ring, inner ring, twelve balls and two shields; no cage is modelled) on a pin. The pins are held by the planet carrier: an end plate, a middle plate and an output plate, bolted together. The carrier turns in a crossed-roller bearing (outer ring, inner ring and a ring of rollers), held in the housing by a retainer. The housing's axis is the assembly's Z axis (millimetres). The sun gear sits on the motor's shaft, which is not modelled: the sun's lower face is at Z = 35 mm. Every part other than the gears is right as given, and every gear is on its right axis at its right height: only their turns about their own axes are wrong.

A gear is right when it sits where it is given except for its turn about its own axis (within 0.05 mm), and:
- its teeth do not overlap the teeth of any gear they mesh with (for a planet: the sun's and the housing's internal teeth);
- backlash: each planet can turn at least 0.4 degrees each way about its own axis, from where you leave it, with the sun and the housing held where you leave them, before any of its teeth overlaps a tooth of the sun or of the housing.

Turn gears only about their own axes; move nothing else. Keep every part of the document, each as its own closed solid, and add nothing. If `BASE` is moved or any solid is open, the score is 0.

Save the corrected assembly as `/workspace/actuator.FCStd`.

Scoring: by sub-system (the output bearing with its retainer; the carrier with its pins; each planet bearing; each planet gear; the sun gear). A planet gear's sub-system is complete when the planet is right as above. A share for each planet whose teeth clash in the given document (or miss the backlash) and are right in yours, less one share for each sub-system that was right in the given document and is not in yours (a part missing or a solid added counts as one more); never below zero.

The run has a fixed time limit; save a first version early and re-save as you go: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). There is no network access.
