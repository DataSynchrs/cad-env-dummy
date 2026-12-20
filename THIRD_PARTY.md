# Third-party material

The code, task text, graders and the synthetic parts in this repository are ours (see `LICENSE`); the
parts, drawings, scans and standards of `actuator-housing`, `housing-from-scan` and `leg-joint-revision` are synthetic and use no third-party data. The
following third-party material is included or installed. Each item is used as data; no third-party code
from these sources is included or run.

## Open Dynamic Robot Initiative: open_robot_actuator_hardware (BSD 3-Clause)

Source: <https://github.com/open-dynamic-robot-initiative/open_robot_actuator_hardware>, commit
`66af1522b4fba0ec4a1d7790e66f5e4652208d30`.

> Copyright (c) 2019, New York University and Max Planck Gesellschaft. All rights reserved.

The full licence text is in `LICENSE-ODRI.txt` in each task folder that uses this material.

| Task | Files taken | Changes |
|---|---|---|
| `hip-drive-assembly` | `mechanics/biped_6dof_v1/cad_files/STEP/biped_6dof_v1.STEP` (SHA-256 `b5018637f72dce223c2b4dccebe5d01c362c455ec6c7bd1ff14ffcce854643fa`): the pelvis's solids (front, side and back panels, both hip-abduction drives, the left hip-flexion structure and its drive, and the fasteners that join only them), read as data | each kind of part is written once as its own STEP file, turned and moved away from its place, under a neutral file name; two spare parts are ours, made from a roller and a small bearing of the set (a larger running surface, a wider bearing); the source assembly itself is not included |
| `lower-legs-assembly` | `mechanics/foot_contact_switch_v1/step_files/lower_leg_structure_base.STEP`, `lower_leg_structure_fork.STEP`, `foot_structure.STEP`; from `mechanics/biped_6dof_v1/cad_files/STEP/biped_6dof_v1.STEP` (SHA-256 `b5018637f72dce223c2b4dccebe5d01c362c455ec6c7bd1ff14ffcce854643fa`) the left lower leg with its passive ankle (structure, foot, ankle pin, four silicone tube pieces, the M2.5 x 20 post with washers and locknut, two M3 x 12 knee screws) and three of the robot's stock screws (M2.5 x 6, M2.5 x 10, M3 x 16), each solid copied unchanged in `source/odri/` | the parts the agent receives are these solids turned and moved away from their places, written again by FreeCAD under neutral file names; the 200 mm leg is moved rigidly into the task's frame; the two dowel pin models (1.5 x 12 and a 1.5 x 8 stock pin) are ours |

## Open Dynamic Robot Initiative / LAAS-CNRS: open-motor-driver-initiative, EtherCAT extension board (BSD 3-Clause)

Source: <https://github.com/open-dynamic-robot-initiative/open-motor-driver-initiative>, commit
`7c935402ec492b8c63faf8e48f80b26c8638fe5e`, file `hardware/EcatExBrd/EcatExBrd.kicad_pcb` (SHA-256
`8a34b56fa7bc10ee6cb580c72b4fbb6e543b9d73df1b91042beaca63267a4926`).

> Copyright (c) 2020, loco-3d. All rights reserved.

Licensed under the BSD 3-Clause License; the full licence text is in `tasks/board-netlist/LICENSE-ecat-extension.txt`.
Task `board-netlist` keeps the layout file unchanged, compressed with xz, in `tasks/board-netlist/source/ecat-extension/`
(used only by the task author's `prepare.py`, never given to the agent). Changes: none to the layout; the views
(rendered images of its six copper layers with part bodies, marks and designators of our own), the board notes (a
parts list in plain words, without part numbers or makers), the answer key and the reference answer are made from it
with KiCad 10.0.6's own Python module.

## FreeCAD and other tools (installed, not redistributed)

Each task's Dockerfiles install these from the Ubuntu archive when the image is built; none of them is
included in this repository.

| Package | Licence |
|---|---|
| FreeCAD 1.1.3 | LGPL-2.0-or-later |
| Gmsh 4.15.2 | GPL-2.0-or-later |
| CalculiX ccx 2.21 | GPL-2.0-or-later |
| ezdxf 1.4.3 | MIT |
| poppler-utils | GPL-2.0-or-later |
| Node.js, npm, curl | MIT, Artistic-2.0, curl licence |
| KiCad 10.0.6 (task author's tool image for `board-netlist` only) | GPL-3.0-or-later |
| NumPy, Pillow, SciPy, OpenCV, scikit-image, Shapely | BSD-style, HPND, BSD, Apache-2.0, BSD, BSD |

The base image is `ubuntu:26.10`, pinned by digest in every Dockerfile.
