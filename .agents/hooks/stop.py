"""Keep an agent from finishing its turn while Tach finds violations.

Claude Code and Codex run this script when an agent tries to end its turn
(see `.claude/settings.json` and `.codex/hooks.json`), through `uv run` so
that Tach is importable. It runs `tach check` and `tach check-external`. When
either fails, it blocks the stop once and hands Tach's report back to the
agent. If the agent tries to stop again in the same continuation, the hook
lets it finish, so the agent can report a violation that it can't fix without
loosening a rule and ask the user.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys

from tach.cli import main as tach_main

REPO_ROOT = Path(__file__).resolve().parents[2]
"""Repository root, where Tach finds `tach.toml`."""

COMMANDS = ("check", "check-external")
"""Tach subcommands that together cover every import-boundary rule."""

INSTRUCTIONS = (
    "Tach found import-boundary violations. Fix the imports before finishing."
    " Don't run `tach sync`, edit `tach.toml`, or add a `# tach-ignore` comment"
    " without the user's approval. If a fix needs a boundary change, stop and"
    " ask the user."
)
"""What the agent reads before Tach's report when the stop is blocked."""


def run_tach(command: str) -> tuple[int, str]:
    """Run a Tach subcommand in the current directory and capture its report.

    Args:
        command: Tach subcommand to run.

    Returns:
        Tach's exit status and its combined output.
    """
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        try:
            tach_main([command])
        except SystemExit as exit_:
            status = exit_.code if isinstance(exit_.code, int) else 1
        else:
            status = 0
    return status, output.getvalue()


def review() -> str | None:
    """Run every Tach check from the repository root.

    Returns:
        The instructions and Tach's reports when a check fails, or `None`
        when all checks pass.
    """
    reports = []
    with contextlib.chdir(REPO_ROOT):
        for command in COMMANDS:
            status, output = run_tach(command)
            if status != 0:
                reports.append(f"$ tach {command}\n{output.strip()}")
    if not reports:
        return None
    return "\n\n".join([INSTRUCTIONS, *reports])


def main() -> None:
    """Read the stop event from standard input and block once on violations.

    Unreadable input lets the agent stop, so a hook bug can't trap it.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(payload, dict) or payload.get("stop_hook_active"):
        return
    if reason := review():
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
