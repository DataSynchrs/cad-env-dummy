Assemble the pelvis of a small biped robot from the parts in /workspace/input/parts. `base.step` is the body's front panel, already in its final position: its frame is the assembly's frame (millimetres). Every other file there is one kind of part under a neutral name, moved to an arbitrary position and orientation. `/workspace/input/parts-list.md` gives the quantity of each part number, but not which file is which part number, and the folder also holds a few parts that are not on the list. There is no drawing and no list of positions: work out what each part is and where it goes from the parts' geometry (mating faces, bores, holes and threads, teeth).

The assembly: the body box (the front panel, two side panels and a back panel) carries two hip-abduction drives, one each side, bolted to the back panel. On the -X side the abduction drive turns the hip-flexion structure, which also turns in a bearing in the front panel and carries the hip-flexion drive. Each of the three drives is a motor with an encoder, a first timing-belt stage, a second timing-belt stage with two tensioner rollers, and an output pulley in two bearings. The legs, the body's top and bottom panels and its electronics are not part of this task.

Pose: the hip-flexion structure turns about the abduction axis. Set it so that the point on the hip-flexion drive's output axis midway between that drive's two output bearings is at (-70.750, -40.090, 83.750) mm, within 0.1 mm.

Rules:
- Move parts only rigidly (no scaling, mirroring or editing). Use each part number exactly as many times as the list says, each copy as its own solid; include nothing else (the base may be included unchanged).
- Each part must sit within 0.1 mm of its assembled position. A part that turns in service or that nothing locks about its own axis may be at any angle about it; identical parts may take each other's places; where the geometry lets a part sit in more than one way (turned, end for end, or anywhere along its axis where nothing holds it), any of them is accepted. Each belt must lie fully on the teeth of both pulleys it wraps.
- Every screw is seated, head on its seat, fully in a threaded hole, and joins parts of this set. Holes whose screw would hold something not in this set stay empty.
- On every shaft and axle the parts bear against one another from a seated part: no part is left with a gap along its shaft.
- No two parts may overlap, apart from screw threads, press fits and the small clashes the design itself has.

Scoring: credit goes to complete sub-systems only (each drive's motor, encoder, first belt stage, second belt stage, output and housing; the hip-flexion joint; the body box wall by wall), so a sub-system with even one part out of place, or a belt off its teeth, earns nothing. Parts in place are reported beside the score, but do not raise it.

Save the assembly as /workspace/pelvis.FCStd. The run has a fixed time limit; save a first version early and re-save as you add parts: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). Poppler, Gmsh and CalculiX are also installed. There is no network access.
