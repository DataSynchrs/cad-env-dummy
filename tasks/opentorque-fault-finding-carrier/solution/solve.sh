#!/usr/bin/env bash
# Reference solution: see solve.py.
set -euo pipefail
cad-run /solution/solve.py
test -s /workspace/actuator.FCStd
test -s /workspace/faults.json
