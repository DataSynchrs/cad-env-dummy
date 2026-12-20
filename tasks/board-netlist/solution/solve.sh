#!/usr/bin/env bash
# Reference solution. Task note: the board's netlist cannot be derived here from the images by a short script, so
# this copies the answer read from the KiCad layout (source/prepare.py). What makes the task solvable from the
# images is the visibility proof in source/prepare.py: only pins joined by copper the views show are graded.
set -euo pipefail
cp /solution/answer.json /workspace/netlist.json
test -s /workspace/netlist.json
