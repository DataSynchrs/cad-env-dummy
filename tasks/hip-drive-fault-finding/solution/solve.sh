#!/usr/bin/env bash
# Reference solution: solve.py corrects the as-built pelvis in /workspace/input and writes the fault report.
set -euo pipefail
cad-run /solution/solve.py
test -s /workspace/pelvis.FCStd
test -s /workspace/faults.json
