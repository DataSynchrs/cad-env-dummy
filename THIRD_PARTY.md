# Third-party material

The code, task text and graders in this repository are ours (see `LICENSE`). The
following third-party material is included or installed. Each item is used as data; no third-party code
from these sources is included or run.

## Open Dynamic Robot Initiative: open_robot_actuator_hardware (BSD 3-Clause)

Source: <https://github.com/open-dynamic-robot-initiative/open_robot_actuator_hardware>, commit
`66af1522b4fba0ec4a1d7790e66f5e4652208d30`.

> Copyright (c) 2019, New York University and Max Planck Gesellschaft. All rights reserved.

The full licence text is in `LICENSE-ODRI.txt` in each task folder that uses this material.

| Task | Files taken | Changes |
|---|---|---|
| `hip-drive-assembly` | `mechanics/biped_6dof_v1/cad_files/STEP/biped_6dof_v1.STEP` (SHA-256 `b5018637f72dce223c2b4dccebe5d01c362c455ec6c7bd1ff14ffcce854643fa`): the pelvis's solids (front, side and back panels, both hip-abduction drives, the left hip-flexion structure and its drive, and the fasteners that join only them), read as data | each kind of part is written once as its own STEP file, turned and moved away from its place, under a neutral file name; two spare parts are ours, made from a roller and a small bearing of the set (a larger running surface, a wider bearing); nine spacer rings are ours (plain, or with a short skirt on the rim; three per drive: on the motor shaft between its end bearing and the code-wheel hub, behind the stator's bearing in its pocket, and on the first-stage shaft beside the toothed-bore pulley), with a tenth as a spare; to make room for them, in each drive the code-wheel hub, code wheel, motor pulley, brass spacer and the stator's bearing are moved along the motor shaft, and the toothed-bore pulley along its shaft, by a fraction of a millimetre (amounts in the task's `source/report.json`); no third-party solid is reshaped; the source assembly itself is not included |
| `hip-drive-fault-finding` | the same file and solids, through `hip-drive-assembly`'s supplied parts | the supplied parts of `hip-drive-assembly` (with its rings and moves) placed in one FreeCAD document as assembled, except a few parts placed wrongly on purpose (turned end for end, turned about an axis) and a few placed in another right way, each labelled with a neutral part number; the same STEP files go to the verifier; no third-party solid is reshaped; the source assembly itself is not included |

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

## OpenTorque Actuator, by G-Levine (CC BY-SA 4.0)

Source: <https://github.com/G-Levine/OpenTorque-Actuator>, commit `412762e9a4ca424564d3ebed882db95ef4b22ed9`, file
`STEP/opentorque.step` (SHA-256 `715965dc130555453d7d76d7ab51beeb8a5566a35cc37aae25cbb81151c879a3`).

Licensed under the Creative Commons Attribution-ShareAlike 4.0 International licence; the full licence text is in
`LICENSE-OpenTorque.txt` in each task folder that uses this material (and in `sources/opentorque/`), and each such
folder's `NOTICE.md` gives the credit, the link and the changes. The adapted model data in those folders (STEP parts,
FreeCAD documents, placements) and their task text are released under CC BY-SA 4.0 in turn; their grading and
solution code keeps this repository's licence.

| Task | Files taken | Changes |
|---|---|---|
| `opentorque-assembly`, `opentorque-gear-stage-assembly`, `opentorque-bearing-assembly`, `opentorque-fault-finding-gears`, `opentorque-fault-finding-carrier`, `opentorque-fault-finding-mixed`, `opentorque-gear-phasing-planets`, `opentorque-gear-phasing-sun`, `opentorque-gear-phasing-tight` | `STEP/opentorque.step`: 62 of its 66 solids, read as data by `sources/opentorque/make_tasks.py` | re-posed, not reshaped: each planet gear turned 2 degrees about its own axis (as published their teeth overlap the sun's and the housing's by about 0.19 mm); the backplate, encoder cover and encoder magnet holder left out; parts moved, renamed with neutral part numbers and, per task, placed wrongly or turned on purpose as its instruction says; the source file itself is not included |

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
