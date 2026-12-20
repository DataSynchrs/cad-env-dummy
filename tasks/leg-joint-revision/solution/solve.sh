#!/usr/bin/env bash
# Reference solution: solve.py builds the answer from the task inputs in /workspace/input.
set -euo pipefail
cad-run /solution/solve.py
test -s /workspace/knee_joint_rev_b.FCStd
