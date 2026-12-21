# Third-party material in this task

The 3D model data in this folder (the STEP parts, the FreeCAD documents made from them, and the placements in
the answer key and the reference solution) is adapted from the **OpenTorque Actuator** by G-Levine,
<https://github.com/G-Levine/OpenTorque-Actuator> (commit `412762e9a4ca424564d3ebed882db95ef4b22ed9`, file `STEP/opentorque.step`, SHA-256
`715965dc130555453d7d76d7ab51beeb8a5566a35cc37aae25cbb81151c879a3`), licensed under the Creative Commons Attribution-ShareAlike 4.0 International
licence (CC BY-SA 4.0). The full licence text is in `LICENSE-OpenTorque.txt`.

Changes: the solids were re-posed, not reshaped. Each of the three planet gears is turned 2 degrees about its own
axis (in the published file their teeth overlap the sun's and the housing's by about 0.19 mm); the backplate,
encoder cover and encoder magnet holder are left out; the parts are moved, renamed with neutral part numbers and,
depending on the task, turned, moved or placed wrongly on purpose as the instruction describes.

This adapted model data, and the task text that describes it (`instruction.md`, `environment/input/parts-list.md`),
are released under CC BY-SA 4.0 in turn. The grading and solution code in `tests/` and `solution/` and the
scripts in `cases/` are not adapted from the model and keep the repository's licence (`LICENSE` at its root).
