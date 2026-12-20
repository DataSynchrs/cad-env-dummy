# cad-env-dummy

A small sample of a larger CAD environment for evaluating AI agents on mechanical and robotics CAD work.
Each task gives an agent a set of parts or views of a circuit board, a Linux container with FreeCAD and the
usual command-line tools, and asks for a CAD file or a netlist. A separate grader measures the result feature by feature.

The two tasks here are native [Harbor](https://github.com/laude-institute/harbor) tasks (Harbor 0.27). Each
folder under `tasks/` stands on its own: its Dockerfiles build from a public base image with pinned
packages, with no locally built image needed.

Model results so far are in `RESULTS.md`.

## The tasks

| Task | Family | The agent gets | It must produce | Graded on |
|---|---|---|---|---|
| `hip-drive-assembly` | assembly (long) | STEP files of a small biped robot's pelvis (body panels, two hip-abduction drives, the hip-flexion structure with its drive: three belt-driven actuators: 125 parts of 32 kinds to place) under neutral file names, each moved and turned away from its place, plus two spare parts; a parts list with quantities only; the pose of the hip-flexion joint | the assembled pelvis in one FreeCAD file, in that pose | each sub-system complete, credited only when every part in it is in its place (any placement the geometry allows) and, for a belt stage, its belt rides on both pulleys' teeth and its toothed bore meshes: each stage of each drive (motor, encoder, two belt stages, output, housing), the hip joint, and each wall of the body; the share of parts in place reported beside the score, unweighted; only listed parts; no overlaps beyond those the design itself has among the parts present, weighted by the share of parts in place |
| `board-netlist` | board netlist (long) | six views of an assembled six-layer, two-sided open-hardware EtherCAT and encoder-interface board (about 170 parts, 100 of them on the bottom, 567 vias on 50 x 50 mm): top and bottom like photographs (solder mask over copper, bodies, silkscreen; the bottom seen from below, mirrored), and the four inner copper layers, at 50 pixels per mm; notes with a parts list (value and package), the schematic sheets, a legend of the views and the pin-numbering rules (bottom parts numbered as seen from below) | the board's pin-level netlist (JSON) | each group of pins joined by copper the views show, between pins identifiable from the marks and notes, checked a few pins at a time (a wrongly joined pin charged once per net); the score is the share of functional blocks (each schematic sheet's signals, each ground or supply net per sheet) completely right, weighted by the square root of their size, with the share of groups and of pins right reported beside it |

### The families

- **Assembly.** Place supplied parts, each turned and moved away from its place, into a correct assembly.
  Positions follow from mating geometry (holes on holes, faces on faces, a fit that depends on the other
  part), so the agent has to measure the parts rather than guess. Near-symmetric parts invite a placement
  that looks right and is not. The parts come under neutral names among spares, so
  the agent must also work out what each part is, and the drives' belts, bearings and pulleys have to go
  on the right shafts, the right way round, on the teeth they share.
- **Board netlist.** Read a circuit board's connectivity from images of the assembled board and its inner
  layers: trace copper under solder mask by its tone, follow vias from layer to layer (and not onto a plane they
  only pass through), keep apart copper areas separated by thin gaps, work round part bodies, and name each pin from
  its package and pin-1 mark, numbering parts on the bottom as seen from below.

Both are long tasks; each task's time limit is in its `task.toml`.

Everything the grader checks follows from what the agent is given. For `board-netlist` this is proved by
code: `source/prepare.py` draws the views and decides what is graded from the same geometry, grades only pins
joined by copper the views show, and checks every graded pin and group again in the final, noisy images with a
fixed pixel reader (no patch of read copper may join two nets).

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
- **Reference solution:** for `hip-drive-assembly` it applies the motions measured when the inputs were made, and for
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
python3 scripts/check.py              # all tasks; or name some: python3 scripts/check.py board-netlist
```

For each task this builds both images, checks that the agent's image holds no grader or solution file, and
runs, each in its own offline containers as Harbor would: the reference solution (must score 1), an agent
that does nothing (must score 0), each wrong answer in `cases/fail-*.py` (must not pass) and each other
correct answer in `cases/pass-*.py` (must score 1). It prints one line per case and a sha256 checksum of each
task's files. Cases run in parallel, about one container per CPU as `docker info` allows; `--jobs N` overrides.

**Run a task through Harbor with the reference solution:**

```sh
harbor run -p tasks/board-netlist -a oracle
```

**Run a task with a coding agent (calibration).** This calls a paid model, so it runs only when asked to:

```sh
export ANTHROPIC_API_KEY=...          # never commit it
python3 scripts/run_agent.py board-netlist --print          # show the exact command
python3 scripts/run_agent.py board-netlist --yes-spend      # run it
python3 scripts/run_agent.py board-netlist --yes-spend --effort medium   # lower reasoning effort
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

This is a sample. The task-creation pipeline that produces and reviews tasks, the full task set and our own
agent harness are private and not part of this repository.

## Licences

Our code, tasks and graders: all rights reserved (`LICENSE`). Third-party data (open-source robot hardware
3D models and a board layout) and the installed tools are listed with their licences and
attributions in `THIRD_PARTY.md`.
