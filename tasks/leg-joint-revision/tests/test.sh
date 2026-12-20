#!/usr/bin/env bash
# Verifier entry point. Harbor runs it in the separate, offline verifier container after copying
# the declared outputs into /workspace. Writes /logs/verifier/reward.txt (the 0-1 score) and
# /logs/verifier/grade.json (every check with its weight, measured and expected values).
set -uo pipefail

mkdir -p /logs/verifier
find /logs/verifier -mindepth 1 -delete
export CAD_TESTS=/tests CAD_GRADE_PATH=/tmp/cad-grade.json CAD_PYTHONPATH=/tests/lib PYTHONPATH=/tests/lib
export CAD_OUTPUTS='["knee_joint_rev_b.FCStd"]'
rm -f "$CAD_GRADE_PATH"

# Each declared output must be a regular, non-empty file of its type; otherwise the score is 0.
python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --check-outputs knee_joint_rev_b.FCStd
case $? in
  0) ;;
  2) exit 0 ;;
  *) echo "output check failed to run" >&2; exit 1 ;;
esac

HOME=$(mktemp -d) timeout --kill-after=10 600 env CAD_SCRIPT=/tests/verifier/grade.py \
  freecadcmd /tests/lib/cad_run.py > /logs/verifier/verifier.log 2>&1
status=$?
exec python3 /tests/lib/finish_grade.py --result "$CAD_GRADE_PATH" --reward score --exit-code "$status"
