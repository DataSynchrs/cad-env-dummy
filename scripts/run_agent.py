#!/usr/bin/env python3
"""Run one task through Harbor with an agent, using the run budget in the task's task.toml.

    python3 scripts/run_agent.py <task> [--agent claude-code] [--model anthropic/claude-opus-5-5] [--effort high]
                                        [--out DIR] [--print] [--yes-spend]

Agents:
  claude-code   Harbor's installed Claude Code agent with an Anthropic model. Spends money: it runs only with
                --yes-spend and ANTHROPIC_API_KEY set. Its budget comes from task.toml [metadata]
                (max_budget_usd, max_turns) and its time limit from [agent] timeout_sec. The model's
                reasoning effort is --effort (default high).
  oracle        the task's reference solution (no model, no cost)
  nop           an agent that does nothing (no model, no cost); the task must score 0

Networking: every task is offline (network_mode = "no-network"). For claude-code the command opens exactly two
hosts: downloads.claude.ai while Harbor installs Claude Code in the container, and api.anthropic.com for the
model calls. Nothing else is reachable, during the agent's run or the verifier's.

--print shows the command without running it.
"""

import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
# Reachable only while Harbor installs the agent: the installer, and the Ubuntu archives for a task image that
# does not already hold curl and Node.js.
INSTALL_HOSTS = ["downloads.claude.ai", "archive.ubuntu.com", "security.ubuntu.com", "ports.ubuntu.com"]
MODEL_HOSTS = ["api.anthropic.com"]


def task_folder(task):
    """tasks/<id>, or a folder given relative to the repository (e.g. tasks/board-netlist)."""
    return ROOT / task if "/" in task else ROOT / "tasks" / task


def command(task, agent, model, out, effort="high"):
    folder = task_folder(task)
    config = tomllib.loads((folder / "task.toml").read_text())
    harbor = os.environ.get("HARBOR_BIN") or shutil.which("harbor") or "harbor"
    cmd = [harbor, "run", "-p", str(folder), "-a", agent, "-o", str(out), "-y"]
    if agent == "claude-code":
        meta = config.get("metadata") or {}
        cmd += ["-m", model, "--ak", f"max_budget_usd={meta.get('max_budget_usd', 15)}",
                "--ak", f"max_turns={meta.get('max_turns', 400)}",
                "--ak", f"reasoning_effort={effort}"]
        for host in INSTALL_HOSTS:
            cmd += ["--allow-environment-host", host]
        for host in MODEL_HOSTS:
            cmd += ["--allow-agent-host", host]
    return cmd


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task")
    parser.add_argument("--agent", default="claude-code", choices=["claude-code", "oracle", "nop"])
    parser.add_argument("--model", default="anthropic/claude-opus-5-5")
    parser.add_argument("--effort", default="high", choices=["low", "medium", "high"],
                        help="reasoning effort for claude-code (default high)")
    parser.add_argument("--out", type=Path, default=ROOT / "runs")
    parser.add_argument("--print", action="store_true", help="print the command only")
    parser.add_argument("--yes-spend", action="store_true", help="allow a run that calls a paid model")
    args = parser.parse_args()
    if not (task_folder(args.task) / "task.toml").is_file():
        parser.error(f"no task {args.task!r} under tasks/")
    cmd = command(args.task, args.agent, args.model, args.out / Path(args.task).name / args.agent, args.effort)
    print(" ".join(shlex.quote(c) for c in cmd))
    if args.print:
        return 0
    if args.agent == "claude-code":
        if not args.yes_spend:
            parser.error("claude-code calls a paid model: pass --yes-spend once the spend is approved")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            parser.error("set ANTHROPIC_API_KEY for the model calls")
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
