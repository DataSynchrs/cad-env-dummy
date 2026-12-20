#!/usr/bin/env bash
# Verifier entry point. Harbor runs it in the separate, offline verifier container after copying
# /workspace/netlist.json into it. Writes /logs/verifier/reward.txt (the 0-1 score) and grade.json.
set -uo pipefail

mkdir -p /logs/verifier
find /logs/verifier -mindepth 1 -delete
export CAD_TESTS=/tests CAD_GRADE_PATH=/tmp/cad-grade.json
rm -f "$CAD_GRADE_PATH"

python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --check-outputs netlist.json
case $? in
  0) ;;
  2) exit 0 ;;
  *) echo "output check failed to run" >&2; exit 1 ;;
esac

timeout --kill-after=10 240 python3 /tests/verifier/grade.py > /logs/verifier/verifier.log 2>&1
status=$?
exec python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --exit-code "$status"
