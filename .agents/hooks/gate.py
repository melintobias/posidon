"""Ask before an agent loosens a repository check.

Claude Code and Codex run this script before each file edit and shell command
(see `.claude/settings.json` and `.codex/hooks.json`). The harness name is the
only argument, and the tool call arrives as JSON on standard input. AGENTS.md
says that loosening a check needs the user's explicit approval, and this
script catches the common ways to do it:

- editing check or hook configuration: `tach.toml`, `prek.toml`, any
  `pyproject.toml`, the CI workflows, the harness settings, or these hooks;
- adding a suppression comment such as `# noqa` or `# tach-ignore`;
- skipping hooks, running `tach sync`, or changing dependencies with uv.

Claude Code turns a match into a permission prompt. Codex can't prompt from a
hook, so it denies the call and tells the agent to ask the user. The checks
match text patterns: they can miss a determined workaround and can flag a
harmless command, so CI and review stay the backstop. The script uses only
the standard library, so it runs before the project environment exists.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Literal

type Harness = Literal["claude", "codex"]
"""Agent harness that ran the hook. It decides the kind of response."""

type HookOutput = dict[str, dict[str, str]]
"""JSON response that tells the harness to ask the user or deny the call."""

REPO_ROOT = Path(__file__).resolve().parents[2]
"""Repository root, used to tell repository files from outside files."""

REPO_PROTECTED = re.compile(
    r"(?:^|/)(?:tach|prek|pyproject)\.toml$"
    r"|^\.github/workflows/"
    r"|^\.agents/hooks/"
)
"""Repository paths, relative to the root, whose edits can loosen a check."""

HARNESS_CONFIG = re.compile(r"/\.claude/settings(?:\.local)?\.json$|/\.codex/")
"""Harness settings, inside or outside the repository, that can turn hooks off.
"""

PROTECTED_MENTION = re.compile(
    r"(?:tach|prek|pyproject)\.toml|\.github/workflows|\.agents/hooks"
    r"|\.claude/settings|\.codex\b"
)
"""Any mention of a protected path inside a shell command."""

SUPPRESSION = re.compile(
    r"#\s*(?:noqa\b|ruff:\s*noqa\b|type:\s*ignore\b|pyright:\s*ignore\b"
    r"|tach-ignore\b)"
)
"""Comments that silence a linter, type checker, or boundary check."""

LOOSENING_COMMAND = re.compile(
    r"(?:^|[\s;&|(])(?:PREK_)?SKIP="
    r"|--no-verify\b"
    # `git commit -n`, skipping over quoted arguments such as the message.
    r"|\bgit(?:\s+-[cC]\s+\S+)*\s+commit\b"
    r"(?:[^;&|\"'\n]|\\\n|\"[^\"]*\"|'[^']*')*\s-[a-zA-Z]*n[a-zA-Z]*\b"
    r"|\btach\s+sync\b"
    r"|\buv\s+(?:add|remove)\b"
)
"""Shell commands that skip hooks, rewrite Tach's rules, or change
dependencies."""

WRITING_COMMAND = re.compile(
    r"\b(?:sed\s+(?:-[a-zA-Z]*i|--in-place)|perl\s+-[a-zA-Z]*i|tee\b)"
    r"|\b(?:mv|cp|rm|truncate|ln|install|patch)\b"
    r"|\bgit\s+(?:checkout|restore|apply|mv|rm|am|cherry-pick)\b"
    r"|\bpython3?\b|\bnode\b"
)
"""Shell commands that can change a file named elsewhere in the command."""

REDIRECT_TARGET = re.compile(r">>?\s*[\"']?([^\s\"'|;&<>]+)")
"""Output redirection, capturing the file that receives the output."""

PATCH_PATH = re.compile(
    r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE
)
"""File header in a Codex `apply_patch` patch, capturing the path."""

CODEX_ADVICE = (
    " Codex can't ask for approval from a hook, so stop and ask the user to"
    " make or approve this change."
)
"""Extra instruction for Codex, whose hooks can only allow or deny a call."""


def protected(path: str) -> bool:
    """Return whether editing `path` could loosen a check or turn hooks off.

    Args:
        path: Edited file, absolute or relative to the repository root.

    Returns:
        True for protected repository files and for harness settings
        anywhere.
    """
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = REPO_ROOT / candidate
    candidate = candidate.resolve()
    try:
        relative = candidate.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        relative = None
    if relative is not None and REPO_PROTECTED.search(relative):
        return True
    return bool(HARNESS_CONFIG.search(candidate.as_posix()))


def adds_suppression(old: str, new: str) -> bool:
    """Return whether `new` holds more suppression comments than `old`.

    Args:
        old: Text before the change.
        new: Text after the change.

    Returns:
        True when the change adds at least one suppression comment.
    """
    return len(SUPPRESSION.findall(new)) > len(SUPPRESSION.findall(old))


def review_edit(tool_name: str, tool_input: dict[str, object]) -> str | None:
    """Review a Claude Code file edit.

    Args:
        tool_name: `Edit`, `MultiEdit`, `Write`, or `NotebookEdit`.
        tool_input: The tool's arguments.

    Returns:
        Why the edit needs approval, or `None` when it doesn't.
    """
    path = str(tool_input.get("file_path") or tool_input.get("notebook_path"))
    if protected(path):
        return f"It edits `{path}`, which configures a check or these hooks."
    if tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        edits = edits if isinstance(edits, list) else []
        old = "\n".join(str(edit.get("old_string", "")) for edit in edits)
        new = "\n".join(str(edit.get("new_string", "")) for edit in edits)
    elif tool_name == "Write":
        existing = Path(path)
        old = (
            existing.read_text(encoding="utf-8", errors="replace")
            if existing.is_file()
            else ""
        )
        new = str(tool_input.get("content", ""))
    elif tool_name == "NotebookEdit":
        old, new = "", str(tool_input.get("new_source", ""))
    else:
        old = str(tool_input.get("old_string", ""))
        new = str(tool_input.get("new_string", ""))
    if adds_suppression(old, new):
        return f"It adds a suppression comment to `{path}`."
    return None


def review_patch(patch: str) -> str | None:
    """Review a Codex `apply_patch` patch.

    Args:
        patch: Patch text, with `*** Update File:` style headers.

    Returns:
        Why the patch needs approval, or `None` when it doesn't.
    """
    for path in PATCH_PATH.findall(patch):
        if protected(path.strip()):
            return (
                f"It edits `{path.strip()}`, which configures a check or"
                " these hooks."
            )
    lines = patch.splitlines()
    added = "\n".join(line for line in lines if line.startswith("+"))
    removed = "\n".join(line for line in lines if line.startswith("-"))
    if adds_suppression(removed, added):
        return "It adds a suppression comment."
    return None


def review_command(command: str) -> str | None:
    """Review a shell command.

    Args:
        command: The command line that the agent wants to run.

    Returns:
        Why the command needs approval, or `None` when it doesn't.
    """
    if "*** Begin Patch" in command:
        return review_patch(command)
    if match := LOOSENING_COMMAND.search(command):
        return (
            f"`{match.group().strip()}` skips hooks, rewrites Tach's rules, or"
            " changes dependencies."
        )
    for target in REDIRECT_TARGET.findall(command):
        if PROTECTED_MENTION.search(target):
            return f"It writes to `{target}`, which configures a check."
    if WRITING_COMMAND.search(command):
        if PROTECTED_MENTION.search(command):
            return "It may change a file that configures a check or a hook."
        if SUPPRESSION.search(command):
            return "It may add a suppression comment."
    return None


def review(payload: dict[str, object]) -> str | None:
    """Review one tool call from either harness.

    Args:
        payload: The hook input, with `tool_name` and `tool_input`.

    Returns:
        Why the call needs the user's approval, or `None` when it doesn't.
    """
    tool_name = str(payload.get("tool_name", ""))
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_name in {"Edit", "MultiEdit", "Write", "NotebookEdit"} and (
        "file_path" in tool_input or "notebook_path" in tool_input
    ):
        return review_edit(tool_name, tool_input)
    command = tool_input.get("command")
    if not isinstance(command, str):
        return None
    if tool_name == "apply_patch":
        return review_patch(command)
    return review_command(command)


def respond(harness: Harness, reason: str) -> HookOutput:
    """Build the harness response for a call that needs approval.

    Args:
        harness: Harness that ran the hook.
        reason: Why the call needs approval.

    Returns:
        An "ask" decision for Claude Code, or a "deny" decision for Codex.
    """
    explanation = (
        f"{reason} AGENTS.md requires the user's explicit approval before"
        " loosening a check."
    )
    if harness == "codex":
        explanation += CODEX_ADVICE
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask" if harness == "claude" else "deny",
            "permissionDecisionReason": explanation,
        }
    }


def main() -> None:
    """Read one hook call from standard input and answer when needed.

    Unreadable input lets the call through, so a hook bug can't stall every
    agent; CI and review still catch what slips past.
    """
    harness: Harness = "codex" if sys.argv[1:] == ["codex"] else "claude"
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    if isinstance(payload, dict) and (reason := review(payload)):
        sys.stdout.write(json.dumps(respond(harness, reason)))


if __name__ == "__main__":
    main()
