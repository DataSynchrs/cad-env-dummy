`/workspace/input/pelvis-as-built.FCStd` is the pelvis of a small biped robot, assembled, but with mistakes made in the assembly. Find them and correct them. Every part is in the document as its own solid, labelled with its part number and copy number; `/workspace/input/parts-list.md` lists them. `BASE` is the body's front panel, in its final position: its frame is the assembly's frame (millimetres). There is no drawing: judge each part's placement from the geometry (mating faces, bores, holes and threads, teeth).

The assembly: the body box (the front panel, two side panels and a back panel) carries two hip-abduction drives, one each side, bolted to the back panel. On the -X side the abduction drive turns the hip-flexion structure, which also turns in a bearing in the front panel and carries the hip-flexion drive. Each of the three drives is a motor with an encoder (a module screwed over the motor shaft's code wheel, which turns in the module's sensing slot), a first timing-belt stage, a second timing-belt stage with two tensioner rollers, and an output pulley in two bearings. The hip-flexion structure's pose about the abduction axis is right as given.

The answer is checked part by part. A part is correctly placed when:
- it sits within 0.1 mm of its assembled position. A part that turns in service or that nothing locks about its own axis may be at any angle about it; identical parts may take each other's places; where the geometry lets a part sit in more than one way (turned, end for end, or anywhere along its axis where nothing holds it), any of them is right. Each belt lies fully on the teeth of both pulleys it wraps, and meshing teeth mesh;
- every screw is seated, head on its seat, fully in a threaded hole;
- on every shaft and axle the parts bear against one another from a seated part: no part is left with a gap along its shaft;
- no two parts overlap, apart from screw threads, press fits and the small clashes the design itself has.

A part placed in another of the ways that are right (a symmetric part turned, identical parts exchanged, a part elsewhere in its free play) is not a mistake: leave it, and do not report it. Parts that are correctly placed in the given document must still be correctly placed in yours.

Deliver:
- `/workspace/pelvis.FCStd`: the corrected assembly. Move parts only rigidly (no scaling, mirroring or editing); keep every part of the document, each as its own closed solid, and add nothing. If `BASE` is moved or any solid is open, the score is 0.
- `/workspace/faults.json`: the mistakes you found, one entry per mistake, naming the part or parts placed wrongly (at most four labels per entry, each a label from the parts list): `{"faults": [{"parts": ["P-4199-01"], "description": "one line: what is wrong"}]}`. The description is not graded.

Scoring: 80 % for the assembly, by sub-system (each drive's motor, encoder, first belt stage, second belt stage, output and housing; the hip-flexion joint; the body box wall by wall): a share for each mistake whose sub-system is complete afterwards, less one share for each sub-system that was right in the given document and is not in yours (a part missing or a solid added counts as one more). A sub-system is complete when every part in it is correctly placed and, for a belt stage, its belt is on both pulleys' teeth. 20 % for the report: a share for each mistake named (an entry names a mistake when it lists at least one of the parts placed wrongly; several parts wrong in the same way in one sub-system are one mistake, counted once), less one share for each entry that names no mistake, lists a part placed in another right way, lists a label not in the parts list, or lists more than four labels. Neither part goes below zero. A missing `faults.json` loses only the report's share.

The run has a fixed time limit; save a first version early and re-save as you go: only the files present when the time limit ends are graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (numpy is available). Poppler, Gmsh and CalculiX are also installed. There is no network access.
