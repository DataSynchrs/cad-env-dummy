# Model results

Every model run recorded on the tasks in this repository (none yet on `hip-drive-fault-finding`). Each row is one run, so a repeat could score
differently. All runs used Harbor's built-in Claude Code agent at high reasoning effort, with the time limit
(60 minutes) and cost cap (15 USD) from each task's `task.toml`. A run passes only when every check passes; no
run has passed.

## hip-drive-assembly

Both runs below were made before the nine spacer rings were added to the task (125 parts to place then, 134
now). There is no completed run on the current version yet.

| Date | Model | Score | Parts in place | Sub-systems complete | Time | Cost (USD) | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-20 | Claude Opus 5.5 | 0.80 | 118 of 125 | 18 of 22 | 38 min | 7.35 | Same two motor parts out of place in all three drives (spacer, rotor), and one output pulley. |
| 2026-12-20 | Claude Sonnet 5.5 | 0.12 | 44 of 125 | not recorded | 60 min (timed out) | 6.61 | Run made before sub-system scoring; it scored 0.37 under the grader of the time and 0.12 when the same output was graded again with the current one. |

## board-netlist

| Date | Model | Score | Blocks complete | Groups right | Pins right | Time | Cost (USD) | Notes |
|---|---|---|---|---|---|---|---|---|
| 2026-12-20 | Claude Opus 5.5 | 0.22 | 6 of 21 | 54 of 68 | 251 of 285 | 7 min | 1.77 | Stopped by itself with an incomplete netlist. |
| 2026-12-20 | Claude Sonnet 5.5 | 0.07 | not recorded | 59% | 69% | 30 min | 2.82 | Run made before block scoring; it scored 0.49 under the grader of the time and 0.07 when the same output was graded again with the current one. |

## What the score means

- `hip-drive-assembly` gives credit only for complete sub-systems (each drive's motor, encoder, two belt stages,
  output and housing, the joint, the body walls). Parts in place are reported beside the score.
- `board-netlist` gives credit only for complete functional blocks, weighted by size. Groups and pins right are
  reported beside the score.
