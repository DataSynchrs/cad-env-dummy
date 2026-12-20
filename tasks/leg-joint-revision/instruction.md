Apply change note /workspace/input/CN-047.txt to the robot knee joint KJ-100. Its Rev A parts are the STEP files in /workspace/input/parts (no feature history, neutral names, each part at its own arbitrary position); the standards and the library model the note refers to are in /workspace/input. Keep everything the change does not require exactly as it is.

Save Rev B assembled as one FreeCAD document, /workspace/knee_joint_rev_b.FCStd: one visible object per part instance, each one solid, labelled with the file name of the Rev A part it replaces without the extension (for example `part_07`). Assemble it in the frame of the housing's STEP file: the housing stays where that file puts it, and every other part goes to its place in the assembly around it. Every Rev A instance must be there, revised or not, and nothing else.

Save a first version of the file early and update it as you go: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py`. Poppler (`pdftoppm`, `pdftotext`), Gmsh, CalculiX and Python `ezdxf` are also available. There is no network access.
