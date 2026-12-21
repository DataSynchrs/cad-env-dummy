#!/usr/bin/env python3
"""Run one task through Harbor with an agent, using the run budget in the task's task.toml.

    python3 scripts/run_agent.py <task> [--agent claude-code] [--model anthropic/claude-opus-5-5] [--effort high]
                                        [--timeout-minutes N] [--out DIR] [--print] [--yes-spend]

Agents:
  claude-code   Harbor's installed Claude Code agent with an Anthropic model. Spends money: it runs only with
                --yes-spend and ANTHROPIC_API_KEY set. Its budget comes from task.toml [metadata]
                (max_budget_usd, max_turns) and its time limit from [agent] timeout_sec. The model's
                reasoning effort is --effort (default high).
  codex         Harbor's installed Codex CLI agent, used for --model azure:<deployment>: an OpenAI model
                deployed in an Azure AI Services (Azure OpenAI) resource, called through its v1 Responses API.
                The endpoint and key are read from AZURE_ENV_FILE (default ~/.config/datasynchrs-azure.env,
                variables AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY). Spends money: runs only with
                --yes-spend. Codex has no dollar or turn cap: the run is bounded by its time limit only
                (task.toml [agent] timeout_sec, or --timeout-minutes) and by the deployment's rate limit.
                --effort is passed only when given, for reasoning models.
  oracle        the task's reference solution (no model, no cost)
  nop           an agent that does nothing (no model, no cost); the task must score 0

Networking: every task is offline (network_mode = "no-network"). For claude-code the command opens exactly two
hosts: downloads.claude.ai while Harbor installs Claude Code in the container, and api.anthropic.com for the
model calls. For codex it opens the Node.js, npm and nvm download hosts while Harbor installs Codex, and the
Azure resource's host for the model calls. Nothing else is reachable, during the agent's run or the verifier's.

--print shows the command without running it (the Azure host is shown as <azure-openai-host>).
"""

import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tomllib
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
# Reachable only while Harbor installs the agent: the installer, and the Ubuntu archives for a task image that
# does not already hold curl and Node.js.
INSTALL_HOSTS = ["downloads.claude.ai", "archive.ubuntu.com", "security.ubuntu.com", "ports.ubuntu.com"]
MODEL_HOSTS = ["api.anthropic.com"]
# Codex: nvm's installer, the Node.js 22 download and the npm registry, plus the Ubuntu archives (ripgrep).
CODEX_INSTALL_HOSTS = ["raw.githubusercontent.com", "nodejs.org", "registry.npmjs.org",
                       "archive.ubuntu.com", "security.ubuntu.com", "ports.ubuntu.com"]
AZURE_PREFIX = "azure:"
AZURE_ENV_FILE = Path(os.environ.get("AZURE_ENV_FILE", Path.home() / ".config" / "datasynchrs-azure.env"))
AZURE_KEY_NAME = "AZURE_OPENAI_API_KEY"
AZURE_HOST_PLACEHOLDER = "<azure-openai-host>"


def task_folder(task):
    """tasks/<id>, or a folder given relative to the repository (e.g. tasks/board-netlist)."""
    return ROOT / task if "/" in task else ROOT / "tasks" / task


def is_azure(model):
    return model.startswith(AZURE_PREFIX)


def load_azure_env(path=AZURE_ENV_FILE):
    """AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY from a KEY=VALUE file kept outside the repository."""
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name.strip().removeprefix("export ").strip()] = value.strip().strip("'\"")
    missing = [n for n in ("AZURE_OPENAI_ENDPOINT", AZURE_KEY_NAME) if not values.get(n)]
    if missing:
        raise SystemExit(f"{path} does not set {', '.join(missing)}")
    return values


def azure_base_url(endpoint):
    """The resource's OpenAI v1 API: https://<resource>.openai.azure.com/openai/v1."""
    endpoint = endpoint.rstrip("/")
    return endpoint if endpoint.endswith("/openai/v1") else endpoint + "/openai/v1"


def command(task, agent, model, out, effort=None, timeout_minutes=None, azure_host=AZURE_HOST_PLACEHOLDER):
    folder = task_folder(task)
    config = tomllib.loads((folder / "task.toml").read_text())
    harbor = os.environ.get("HARBOR_BIN") or shutil.which("harbor") or "harbor"
    cmd = [harbor, "run", "-p", str(folder), "-a", agent, "-o", str(out), "-y"]
    if agent == "claude-code":
        meta = config.get("metadata") or {}
        cmd += ["-m", model, "--ak", f"max_budget_usd={meta.get('max_budget_usd', 15)}",
                "--ak", f"max_turns={meta.get('max_turns', 400)}",
                "--ak", f"reasoning_effort={effort or 'high'}"]
        for host in INSTALL_HOSTS:
            cmd += ["--allow-environment-host", host]
        for host in MODEL_HOSTS:
            cmd += ["--allow-agent-host", host]
    elif agent == "codex":
        # The deployment name is the model name on Azure's v1 API; "openai/" keeps Harbor on the OpenAI
        # Responses connection, whose base URL and key come from the environment (see main).
        cmd += ["-m", "openai/" + model.removeprefix(AZURE_PREFIX), "--api-key-name", AZURE_KEY_NAME,
                "--ak", "disable_web_search=true"]
        if effort:
            cmd += ["--ak", f"reasoning_effort={effort}"]
        for host in CODEX_INSTALL_HOSTS:
            cmd += ["--allow-environment-host", host]
        cmd += ["--allow-agent-host", azure_host]
    if timeout_minutes:
        task_timeout = float((config.get("agent") or {}).get("timeout_sec", 3600))
        cmd += ["--agent-timeout-multiplier", f"{timeout_minutes * 60 / task_timeout:.6g}"]
    return cmd


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task")
    parser.add_argument("--agent", default="claude-code", choices=["claude-code", "codex", "oracle", "nop"],
                        help="claude-code by default; codex is chosen for an azure:<deployment> model")
    parser.add_argument("--model", default="anthropic/claude-opus-5-5",
                        help="an Anthropic model for claude-code, or azure:<deployment> for codex on Azure")
    parser.add_argument("--effort", default=None, choices=["low", "medium", "high"],
                        help="reasoning effort (claude-code: default high; codex: only when given)")
    parser.add_argument("--timeout-minutes", type=float, default=None,
                        help="agent time limit in minutes instead of task.toml's [agent] timeout_sec")
    parser.add_argument("--out", type=Path, default=ROOT / "runs")
    parser.add_argument("--print", action="store_true", help="print the command only")
    parser.add_argument("--yes-spend", action="store_true", help="allow a run that calls a paid model")
    args = parser.parse_args()
    if not (task_folder(args.task) / "task.toml").is_file():
        parser.error(f"no task {args.task!r} under tasks/")
    agent = args.agent
    if is_azure(args.model) and agent in ("claude-code", "codex"):
        agent = "codex"
    elif agent == "codex":
        parser.error("codex runs only an Azure deployment: --model azure:<deployment>")
    if agent == "codex" and not args.model.removeprefix(AZURE_PREFIX):
        parser.error("name the Azure deployment: --model azure:<deployment>")
    out = args.out / Path(args.task).name / agent
    cmd = command(args.task, agent, args.model, out, args.effort, args.timeout_minutes)
    print(" ".join(shlex.quote(c) for c in cmd))
    if args.print:
        return 0
    env = None
    if agent == "claude-code":
        if not args.yes_spend:
            parser.error("claude-code calls a paid model: pass --yes-spend once the spend is approved")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            parser.error("set ANTHROPIC_API_KEY for the model calls")
    elif agent == "codex":
        if not args.yes_spend:
            parser.error("codex calls a paid model: pass --yes-spend once the spend is approved")
        if not AZURE_ENV_FILE.is_file():
            parser.error(f"no {AZURE_ENV_FILE}: it must set AZURE_OPENAI_ENDPOINT and {AZURE_KEY_NAME}")
        azure = load_azure_env()
        base_url = azure_base_url(azure["AZURE_OPENAI_ENDPOINT"])
        cmd = command(args.task, agent, args.model, out, args.effort, args.timeout_minutes,
                      azure_host=urlparse(base_url).hostname)
        # The key and endpoint reach Harbor only through its environment, never on the command line.
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}
        env.update({"OPENAI_BASE_URL": base_url, AZURE_KEY_NAME: azure[AZURE_KEY_NAME]})
    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    sys.exit(main())
