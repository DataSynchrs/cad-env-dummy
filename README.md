# cad-env-dummy

A small sample of a larger CAD environment for evaluating AI agents on mechanical and robotics CAD work.
Each task gives an agent a drawing, a change note or a set of parts, a Linux container with FreeCAD and the
usual command-line tools, and asks for a CAD file. A separate grader measures the result feature by feature.

The six tasks here are native [Harbor](https://github.com/laude-institute/harbor) tasks (Harbor 0.27). Each
folder under `tasks/` stands on its own: its Dockerfiles build from a public base image with pinned
packages, with no locally built image needed.

No model results have been recorded for these tasks yet.

## The tasks

| Task | Family | The agent gets | It must produce | Graded on |
|---|---|---|---|---|
| `actuator-housing` | drawing to part | a three-sheet drawing set (PDF, and a PNG per sheet) of a left-hand machined robot actuator housing with about fifty features: front, top, side and back views, a section, two enlarged details, an auxiliary view of an inclined face, a hole table, tables of limits and tap drills, default-radius notes, and a revision that supersedes part of one view | the right-hand housing as one FreeCAD solid | each feature or feature group on its own: outline, corners, boss, bearing bore (size at the middle of its fit, depth), ring groove, entry chamfer, through bore, motor pilot, each hole pattern and its sizes and depths, counterbores, dowels, pockets, island, side port, the inclined face and the holes normal to it, the rib, the keyway, and handedness |
| `housing-from-scan` | rebuild a part | a triangle-mesh scan (STL) of the same left-hand housing with tessellation error and measurement noise, in an arbitrary pose, and a reverse-engineering spec: the datum scheme, design rules (0.5 mm and 2.5 degree grids, tap drills, fits, a groove table) and the hand to deliver; no drawing | the right-hand housing as one exact FreeCAD solid in the spec's datum frame | the same 37 features as `actuator-housing`, at tolerances tight enough that values taken straight from a fit of the scan, without rounding by the rules, fail |
| `lower-legs-assembly` | assembly (mid-size) | STEP files of two robot lower legs' parts (a leg with an optical foot contact switch and a 200 mm leg with a passive ankle: forks, feet, pins, bumper tubes, a post with washers and locknut, joint and knee screws) at arbitrary poses under neutral names, among stock parts not on the parts list, plus the parts list and assembly notes; no drawing | the two assembled legs in one FreeCAD file, with the switch unloaded and the ankle's foot set flat | each part in place (any placement the geometry allows: spun, swapped, turned, tubes anywhere on the arms, the post from either side); six sub-systems (switch joint, unloaded switch, knee screws, ankle joint, ankle post, bumpers) each complete; only listed parts; no overlaps beyond the design's own |
| `hip-drive-assembly` | assembly (long) | STEP files of a small biped robot's pelvis (body panels, two hip-abduction drives, the hip-flexion structure with its drive: three belt-driven actuators: 125 parts of 32 kinds to place) under neutral file names, each moved and turned away from its place, plus two spare parts; a parts list with quantities only; the pose of the hip-flexion joint | the assembled pelvis in one FreeCAD file, in that pose | each sub-system complete, credited only when every part in it is in its place (any placement the geometry allows) and, for a belt stage, its belt rides on both pulleys' teeth and its toothed bore meshes: each stage of each drive (motor, encoder, two belt stages, output, housing), the hip joint, and each wall of the body; the share of parts in place reported beside the score, unweighted; only listed parts; no overlaps beyond those the design itself has among the parts present, weighted by the share of parts in place |
| `board-netlist` | board netlist (long) | six views of an assembled six-layer, two-sided open-hardware EtherCAT and encoder-interface board (about 170 parts, 100 of them on the bottom, 567 vias on 50 x 50 mm): top and bottom like photographs (solder mask over copper, bodies, silkscreen; the bottom seen from below, mirrored), and the four inner copper layers, at 50 pixels per mm; notes with a parts list (value and package), the schematic sheets, a legend of the views and the pin-numbering rules (bottom parts numbered as seen from below) | the board's pin-level netlist (JSON) | each group of pins joined by copper the views show, between pins identifiable from the marks and notes, checked a few pins at a time (a wrongly joined pin charged once per net); the score is the share of functional blocks (each schematic sheet's signals, each ground or supply net per sheet) completely right, weighted by the square root of their size, with the share of groups and of pins right reported beside it |
| `leg-joint-revision` | change | the Rev A parts of a robot knee joint as twelve STEP files under neutral names, each at its own arbitrary pose (housing, shaft, two bearings, two spacers, cover, circlip, screws), a bearing catalogue with mounting rules, fits by role, a library model of the new bearing and a change note that swaps the bearing; no drawing and no parts list | the whole revised assembly in one FreeCAD file, in the housing file's frame | each part the bearing tables require to change, size by size (fits, abutment diameters), each spacer's length and place in its stack (one keeps the Rev A play), each bearing's model and place, every part that must not change and every untouched feature, and no overlaps |

### The families

- **Drawing to part.** Read a multi-sheet engineering drawing (views, sections, details, auxiliary views,
  tables, tolerances, notes) and build the part in the drawing's frame. The work is long because the part is:
  dozens of features on several faces, each located from a datum on another view or in a hole table, chained
  and baseline dimensions to combine, a view seen from the back, holes normal to an inclined face, sizes at the
  middle of their fit, tap drills from a table, default radii from a note, a revision note that leaves one view
  out of date, and mirror-image handedness.
- **Rebuild a part.** Recover an exact part from a scan: find the datum frame on the mesh, fit every feature,
  and snap each fitted value to the design rules and tables of a reverse-engineering spec. Nothing is handed
  over as a number; one value left as fitted fails its check.
- **Assembly.** Place supplied parts, each turned and moved away from its place, into a correct assembly.
  Positions follow from mating geometry (holes on holes, faces on faces, a fit that depends on the other
  part), so the agent has to measure the parts rather than guess. Near-symmetric parts invite a placement
  that looks right and is not. In the long assembly the parts come under neutral names among spares, so
  the agent must also work out what each part is, and the drives' belts, bearings and pulleys have to go
  on the right shafts, the right way round, on the teeth they share.
- **Change.** Carry a change note through an assembly given as unlabelled parts: identify each part and its
  place from geometry, measure the existing interfaces, work out from the standards which parts it affects,
  revise each consistently with its fit class (by size range) and the mounting rules, keep the axial stacks
  closed, and keep every other part and feature exactly as it was. The inputs are plain STEP solids without
  feature history, so the edit is real geometry work; changing a part that must not change is an error.

- **Board netlist.** Read a circuit board's connectivity from images of the assembled board and its inner
  layers: trace copper under solder mask by its tone, follow vias from layer to layer (and not onto a plane they
  only pass through), keep apart copper areas separated by thin gaps, work round part bodies, and name each pin from
  its package and pin-1 mark, numbering parts on the bottom as seen from below.

`hip-drive-assembly` and `board-netlist` are long tasks and `lower-legs-assembly` a mid-size one at a larger scale than the others; each task's time limit is in its `task.toml`.

Each task has several such traps. Everything the grader checks follows from what the agent is given. For `board-netlist` this is proved by
code: `source/prepare.py` draws the views and decides what is graded from the same geometry, grades only pins
joined by copper the views show, and checks every graded pin and group again in the final, noisy images with a
fixed pixel reader (no patch of read copper may join two nets). For
`actuator-housing`, `housing-from-scan` and `leg-joint-revision`, `source/make_task.py` makes the inputs and the
grader's expected values from one definition of the part or assembly, and stops unless every graded check has an
entry in `source/answer-trace.json` naming where in the inputs its value comes from. For `housing-from-scan` it
also runs `source/recover.py`, which recovers every graded value from the scan alone (frame, fits, rounding by
the spec's rules, with a margin) and stops if any is not determined; for `leg-joint-revision` the reference
solution derives every value from the unlabelled parts and the standards.

## The environment

- **Agent container:** Ubuntu 26.10 (pinned by digest) with FreeCAD 1.1.3 used headless, Gmsh, CalculiX,
  Python `ezdxf`, poppler (`pdftoppm`, `pdftotext`), Node.js and curl. `cad-run script.py` runs a FreeCAD
  Python script with its output and a real exit code. The agent runs as an unprivileged user; the task's
  inputs are in `/workspace/input`.
- **Networking off:** every task sets `network_mode = "no-network"` for the agent's container and for the
  verifier's.
- **Separate verifier:** Harbor copies only the declared output files (`artifacts` in `task.toml`) into a
  fresh, offline verifier container built from the task's `tests/` folder. The grader, its reference files
  and the reference solution never enter the agent's container.
- **Reference solution:** for the part and change tasks, `solution/solve.py` builds the answer from the task
  inputs with FreeCAD. For the assemblies it applies the motions measured when the inputs were made, and for
  `board-netlist` it copies the netlist read from the board's layout; each says so in a note at its top.

## Scoring

Each grader records a set of named checks, each with a weight, the measured value, the expected value and a
message (`/logs/verifier/grade.json`). The score is the passed weight over the total weight, from 0 to 1, and
is Harbor's reward (`/logs/verifier/reward.txt`). A run **passes** only when every check passes. Checks are
designed so that no single check carries more than about a fifth of the weight, so a partly right answer
gets partial credit for the parts it got right. A missing or unreadable output scores 0; a grader failure is
reported as an error, never as a score.

## Running

Requirements: Docker, Python 3.11 or later, and Harbor 0.27 for the Harbor commands.

**Check every task (no model, no cost):**

```sh
python3 scripts/check.py              # all tasks; or name some: python3 scripts/check.py actuator-housing
```

For each task this builds both images, checks that the agent's image holds no grader or solution file, and
runs, each in its own offline containers as Harbor would: the reference solution (must score 1), an agent
that does nothing (must score 0), each wrong answer in `cases/fail-*.py` (must not pass) and each other
correct answer in `cases/pass-*.py` (must score 1). It prints one line per case and a sha256 checksum of each
task's files. Cases run in parallel, about one container per CPU as `docker info` allows; `--jobs N` overrides.

**Run a task through Harbor with the reference solution:**

```sh
harbor run -p tasks/actuator-housing -a oracle
```

**Run a task with a coding agent (calibration).** This calls a paid model, so it runs only when asked to:

```sh
export ANTHROPIC_API_KEY=...          # never commit it
python3 scripts/run_agent.py actuator-housing --print          # show the exact command
python3 scripts/run_agent.py actuator-housing --yes-spend      # run it
python3 scripts/run_agent.py actuator-housing --yes-spend --effort medium   # lower reasoning effort
```

The script runs Harbor's built-in Claude Code agent (`-a claude-code -m anthropic/claude-opus-5-5`, reasoning
effort `--effort`, default `high`) with the
per-run limits from the task's `task.toml`: the time limit (`[agent] timeout_sec`) and the cost and turn caps (`[metadata] max_budget_usd`, `max_turns`, passed as agent options). It opens only two hosts:
the Claude Code download host while Harbor installs the agent, and the model API during the run. The same
script with `--agent oracle` or `--agent nop` (an agent that does nothing) runs the same path without a model.
Results go to `runs/<task>/<agent>/`.

## Layout of a task

```
tasks/<id>/
  task.toml             Harbor config: outputs, time limit, run budget, networking, separate verifier
  instruction.md        what the agent is told
  environment/          the agent's image: Dockerfile, cad-run, input/ (drawings, notes, parts)
  tests/                the verifier's image: Dockerfile, test.sh, grader (verifier/), shared grading code (lib/)
  solution/             the reference solution (solve.sh, solve.py)
  cases/                wrong answers (fail-*.py) and other correct answers (pass-*.py) for scripts/check.py
  source/               (some tasks) how the inputs were made, for the task author; not used at run time
```

## What is not here

This is a sample. The task-creation pipeline that produces and reviews tasks, the full task set, our own
agent harness and all model results are private and not part of this repository.

## Licences

Our code, tasks and graders: all rights reserved (`LICENSE`). Third-party data (open-source robot hardware
drawings, 3D models and a board layout) and the installed tools are listed with their licences and
attributions in `THIRD_PARTY.md`.
