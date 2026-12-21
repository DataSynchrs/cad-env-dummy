# cad-env-dummy

A small sample of a larger CAD environment for evaluating AI agents on mechanical and robotics CAD work.
Each task gives an agent a set of parts or views of a circuit board, a Linux container with FreeCAD and the
usual command-line tools, and asks for a CAD file or a netlist. A separate grader measures the result feature by feature.

The three tasks here are native [Harbor](https://github.com/laude-institute/harbor) tasks (Harbor 0.27). Each
folder under `tasks/` stands on its own: its Dockerfiles build from a public base image with pinned
packages, with no locally built image needed.

Model results so far are in `RESULTS.md`.

## The tasks

| Task | Family | The agent gets | It must produce | Graded on |
|---|---|---|---|---|
| `hip-drive-assembly` | assembly (long) | STEP files of a small biped robot's pelvis (body panels, two hip-abduction drives, the hip-flexion structure with its drive: three belt-driven actuators, each with three thin spacer rings of its own on its shafts: 134 parts of 41 kinds to place) under neutral file names, each moved and turned away from its place, plus three spare parts; a parts list with quantities only; the pose of the hip-flexion joint | the assembled pelvis in one FreeCAD file, in that pose | each sub-system complete, credited only when every part in it is in its place (any placement the geometry allows) and, for a belt stage, its belt rides on both pulleys' teeth and its toothed bore meshes: each stage of each drive (motor, encoder, two belt stages, output, housing), the hip joint, and each wall of the body; the share of parts in place reported beside the score, unweighted; only listed parts; no overlaps beyond those the design itself has among the parts present, weighted by the share of parts in place |
| `hip-drive-fault-finding` | assembly fault-finding (long) | the same pelvis already assembled, as one FreeCAD document (135 solids labelled by part number and copy), with a few assembly mistakes put in, each in a different sub-system, and a few parts placed differently but rightly; a parts list with the labels | the corrected assembly in one FreeCAD file, and a report naming each mistake's parts (JSON) | 80 %: the assembly task's own checks, an equal share for each mistake whose sub-system is complete again, less one share for each sub-system that was right in the given document and is wrong in the answer; 20 %: an equal share for each mistake named, less one share for each entry that names no mistake (a right part, or one placed differently but rightly); neither below zero |
| `board-netlist` | board netlist (long) | six views of an assembled six-layer, two-sided open-hardware EtherCAT and encoder-interface board (about 170 parts, 100 of them on the bottom, 567 vias on 50 x 50 mm): top and bottom like photographs (solder mask over copper, bodies, silkscreen; the bottom seen from below, mirrored), and the four inner copper layers, at 50 pixels per mm; notes with a parts list (value and package), the schematic sheets, a legend of the views and the pin-numbering rules (bottom parts numbered as seen from below) | the board's pin-level netlist (JSON) | each group of pins joined by copper the views show, between pins identifiable from the marks and notes, checked a few pins at a time (a wrongly joined pin charged once per net); the score is the share of functional blocks (each schematic sheet's signals, each ground or supply net per sheet) completely right, weighted by the square root of their size, with the share of groups and of pins right reported beside it |

### The families

- **Assembly.** Place supplied parts, each turned and moved away from its place, into a correct assembly.
  Positions follow from mating geometry (holes on holes, faces on faces, a fit that depends on the other
  part), so the agent has to measure the parts rather than guess. Near-symmetric parts invite a placement
  that looks right and is not. The parts come under neutral names among spares, so
  the agent must also work out what each part is, and the drives' belts, bearings and pulleys have to go
  on the right shafts, the right way round, on the teeth they share.
- **Assembly fault-finding.** Find and correct the mistakes in an assembly given already assembled, and report
  them. The mistakes are of the kinds the assembly family's wrong answers model (a part end for end, a module the
  other way its holes fit, a pulley clocked off its mate's teeth), and some parts are placed in another way the
  geometry equally allows, so an agent that puts everything back to one pose of its own, or reports every
  difference it sees, loses credit. Which mistakes and which harmless differences are put in is a short declarative
  list in the task's `source/make_inputs.py`, so further variants are cheap.
- **Board netlist.** Read a circuit board's connectivity from images of the assembled board and its inner
  layers: trace copper under solder mask by its tone, follow vias from layer to layer (and not onto a plane they
  only pass through), keep apart copper areas separated by thin gaps, work round part bodies, and name each pin from
  its package and pin-1 mark, numbering parts on the bottom as seen from below.

All are long tasks; each task's time limit is in its `task.toml`.

Everything the grader checks follows from what the agent is given. For `board-netlist` this is proved by
code: `source/prepare.py` draws the views and decides what is graded from the same geometry, grades only pins
joined by copper the views show, and checks every graded pin and group again in the final, noisy images with a
fixed pixel reader (no patch of read copper may join two nets).

### What `hip-drive-fault-finding` grades, and where its instruction says so

| Graded | Instruction sentence |
|---|---|
| each part within 0.1 mm of its place, with the allowed freedoms (spin, exchange, turns, free play), belts on teeth, teeth meshed, screws seated, stacks closed, no overlaps beyond the design | "The answer is checked part by part. A part is correctly placed when: ..." (four bullets) |
| a sub-system counts only when complete | "A sub-system is complete when every part in it is correctly placed and, for a belt stage, its belt is on both pulleys' teeth." |
| a share per fault whose sub-system is complete again (80 % in all) | "a share for each mistake whose sub-system is complete afterwards" |
| a share lost per sub-system right in the input and wrong in the output; a missing or added solid counts as one | "less one share for each sub-system that was right in the given document and is not in yours (a part missing or a solid added counts as one more)"; "Parts that are correctly placed in the given document must still be correctly placed in yours." |
| harmless differences (back panel turned over, a plain ring end for end, another stack order) are not faults | "A part placed in another of the ways that are right ... is not a mistake: leave it, and do not report it." |
| `BASE` moved or an open solid: score 0 | "If `BASE` is moved or any solid is open, the score is 0." |
| report: a share per fault named (an entry lists one of its parts; a fault counted once) (20 % in all) | "a share for each mistake named (an entry names a mistake when it lists at least one of the parts placed wrongly; ... counted once)" |
| report: a share lost per entry naming no fault, a harmless part, an unknown label or more than four labels | "less one share for each entry that names no mistake, lists a part placed in another right way, lists a label not in the parts list, or lists more than four labels" |
| file names and report format; description not graded; missing report loses only its share | the "Deliver:" bullets and "A missing `faults.json` loses only the report's share." |

The encoder fault (module the other way its holes fit) causes no overlap; the instruction states the mechanism that
decides it ("a module screwed over the motor shaft's code wheel, which turns in the module's sensing slot"). The
other faults show in the geometry: a rotor bell and roller lips reaching into their neighbours, bore teeth into the
shaft pulley's teeth.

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
- **Reference solution:** for `hip-drive-assembly` it applies the motions measured when the inputs were made, for
  `hip-drive-fault-finding` it puts each faulty part back at its reference placement and writes the report from the
  answer key, and for `board-netlist` it copies the netlist read from the board's layout; each says so in a note at
  its top.

## Scoring

Each grader records a set of named checks, each with a weight, the measured value, the expected value and a
message (`/logs/verifier/grade.json`). The score is the passed weight over the total weight, from 0 to 1, and
is Harbor's reward (`/logs/verifier/reward.txt`). A run **passes** only when every check passes. Checks are
designed so that no single check carries more than about a fifth of the weight, so a partly right answer
gets partial credit for the parts it got right. `hip-drive-fault-finding` records the assembly checks with weight 0
and carries its score in one check per fault for the net repairs and one per fault for the net report
(`tests/lib/faultfind.py`, unit-tested by `source/test_faultfind.py`); a missing report loses only the report's share.
A missing or unreadable output scores 0; a grader failure is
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
correct answer in `cases/pass-*.py` (must score 1); a case that sets `EXPECT_SCORE = x` must score exactly x. It prints one line per case and a sha256 checksum of each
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

**Run a task with an OpenAI model on Azure.** `--model azure:<deployment>` runs Harbor's built-in Codex CLI
agent (`-a codex`) against a model deployed in an Azure AI Services (Azure OpenAI) resource, through the
resource's v1 Responses API (`https://<resource>.openai.azure.com/openai/v1`). The endpoint and key are read
from a file outside the repository, `~/.config/datasynchrs-azure.env` (mode 600; another path via
`AZURE_ENV_FILE`):

```sh
AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com/
AZURE_OPENAI_API_KEY=<key>            # never commit it
```

```sh
python3 scripts/run_agent.py board-netlist --model azure:<deployment> --print        # show the command
python3 scripts/run_agent.py board-netlist --model azure:<deployment> --yes-spend --timeout-minutes 30
```

The key and endpoint reach Harbor through its environment only, never on the command line; the printed
command shows the host as `<azure-openai-host>`. The run opens the Node.js, npm and nvm download hosts while
Harbor installs Codex, and only the resource's host during the run. Codex has **no dollar or turn cap**: a run
is bounded by its time limit (`[agent] timeout_sec`, or `--timeout-minutes`) and by the deployment's
tokens-per-minute rate limit, so the most a run can spend is about that rate times the minutes at the model's
price. `--effort` is passed only when given (for reasoning models). Harbor records the token counts in the
trial's `result.json`; it records no cost for a deployment name it has no price for. Give the deployment a
rate limit well above one request's context (tens of thousands of tokens with the task's images): Codex gives
up after five rate-limited retries, and the trial ends with `ApiRateLimitError`. Harbor writes the resource's
host into the run's `config.json` and logs, so do not share or upload Azure run folders as they are.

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
