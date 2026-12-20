Reverse-engineer the robot actuator housing scanned in /workspace/input/AH-30-L_scan.stl, following the reverse-engineering spec /workspace/input/spec.txt (its datum frame, design rules and tables), and model the part it asks for as one exact solid in the spec's datum frame. Save it as /workspace/housing_rh.FCStd.

Save a first version of the file early and update it as you go: only the file present when the time limit ends is graded.

FreeCAD 1.1 is installed without a GUI: run a FreeCAD Python script with `cad-run script.py` (FreeCAD's Mesh, MeshPart and Points workbenches and NumPy are available). Poppler, Gmsh, CalculiX and Python `ezdxf` are also available. There is no network access.
