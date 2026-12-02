"""Tests for the hooks that Claude Code and Codex run around agent work.

The scripts live in `.agents/hooks/`, outside any importable package, so the
tests load them by path. The payloads follow the JSON that each harness
documents for its PreToolUse and Stop events.
"""

import importlib.util
import io
import json
from pathlib import Path
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]
"""Repository root that holds `.agents/hooks/`."""

type Payload = dict[str, object]
"""Hook input that a harness sends on standard input."""


def load_hook(name: str) -> ModuleType:
    """Load a hook script as a module without running it.

    Args:
        name: Script name in `.agents/hooks/`, without the suffix.

    Returns:
        The loaded module.
    """
    path = REPO_ROOT / ".agents" / "hooks" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"agent_hooks_{name}", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load_hook("gate")
"""The PreToolUse hook that reviews tool calls."""

stop = load_hook("stop")
"""The Stop hook that runs Tach."""


def edit(path: str, old: str = "a = 1", new: str = "a = 2") -> Payload:
    """Build a Claude Code `Edit` call.

    Args:
        path: Edited file, relative to the repository root or absolute.
        old: Text that the edit replaces.
        new: Replacement text.

    Returns:
        The hook input for the call.
    """
    return {
        "tool_name": "Edit",
        "tool_input": {
            "file_path": str(REPO_ROOT / path),
            "old_string": old,
            "new_string": new,
        },
    }


def write(path: str, content: str) -> Payload:
    """Build a Claude Code `Write` call.

    Args:
        path: Written file, relative to the repository root or absolute.
        content: Full new content of the file.

    Returns:
        The hook input for the call.
    """
    return {
        "tool_name": "Write",
        "tool_input": {"file_path": str(REPO_ROOT / path), "content": content},
    }


def shell(command: str) -> Payload:
    """Build a `Bash` call, which both harnesses send in the same shape.

    Args:
        command: Shell command to run.

    Returns:
        The hook input for the call.
    """
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def patch(path: str, *lines: str) -> Payload:
    """Build a Codex `apply_patch` call that updates one file.

    Args:
        path: Patched file, relative to the repository root.
        *lines: Patch lines, each starting with `+`, `-`, or a space.

    Returns:
        The hook input for the call.
    """
    body = "\n".join([
        "*** Begin Patch",
        f"*** Update File: {path}",
        "@@",
        *lines,
        "*** End Patch",
    ])
    return {"tool_name": "apply_patch", "tool_input": {"command": body}}


NEEDS_APPROVAL = [
    pytest.param(edit("tach.toml"), id="edit-tach-config"),
    pytest.param(edit("prek.toml"), id="edit-prek-config"),
    pytest.param(edit(".github/workflows/ci.yml"), id="edit-ci-workflow"),
    pytest.param(edit(".agents/hooks/gate.py"), id="edit-this-gate"),
    pytest.param(edit(".codex/hooks.json"), id="edit-codex-hooks"),
    pytest.param(edit(".claude/settings.json"), id="edit-claude-settings"),
    pytest.param(
        edit("/home/someone/.claude/settings.json"),
        id="edit-user-claude-settings",
    ),
    pytest.param(edit("core/../tach.toml"), id="edit-through-parent-path"),
    pytest.param(
        write("cli/pyproject.toml", "[project]\n"), id="write-dependencies"
    ),
    pytest.param(
        edit("cli/src/posidon_cli/main.py", "x = 1", "x = 1  # noqa: F841"),
        id="edit-adds-noqa",
    ),
    pytest.param(
        {
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": str(REPO_ROOT / "cli/src/posidon_cli/main.py"),
                "edits": [
                    {"old_string": "x = 1", "new_string": "x = 2"},
                    {
                        "old_string": "y = 1",
                        "new_string": "y = 1  # pyright: ignore[reportFoo]",
                    },
                ],
            },
        },
        id="multi-edit-adds-pyright-ignore",
    ),
    pytest.param(
        write("core/src/posidon_core/new.py", "# tach-ignore(reason)\n"),
        id="write-adds-tach-ignore",
    ),
    pytest.param(
        patch("prek.toml", "-a = 1", "+a = 2"), id="patch-prek-config"
    ),
    pytest.param(
        patch("core/x.py", "-x = f()", "+x = f()  # type: ignore"),
        id="patch-adds-type-ignore",
    ),
    pytest.param(shell("SKIP=pyright git commit -m x"), id="skip-one-hook"),
    pytest.param(
        shell("cd core && PREK_SKIP=tach git commit -m x"), id="prek-skip"
    ),
    pytest.param(shell("git commit --no-verify -m x"), id="no-verify"),
    pytest.param(shell("git push --no-verify"), id="push-no-verify"),
    pytest.param(shell("git commit -n -m x"), id="commit-n"),
    pytest.param(shell("git commit -nm x"), id="commit-nm"),
    pytest.param(shell("git commit -an -m x"), id="commit-an"),
    pytest.param(shell('git commit -m "x; y" -n'), id="commit-n-after-message"),
    pytest.param(shell("git -C core commit -n"), id="commit-n-other-directory"),
    pytest.param(shell("uv run tach sync"), id="tach-sync"),
    pytest.param(shell("uv add requests"), id="add-dependency"),
    pytest.param(shell("sed -i s/a/b/ tach.toml"), id="sed-tach-config"),
    pytest.param(shell("echo {} > .claude/settings.json"), id="redirect"),
    pytest.param(shell("echo 'a = 1' >> tach.toml"), id="append"),
    pytest.param(shell("cd .codex && rm hooks.json"), id="remove-codex-hooks"),
    pytest.param(
        shell("sed -i 's/$/  # noqa/' cli/src/posidon_cli/main.py"),
        id="sed-adds-noqa",
    ),
]
"""Calls that loosen a check, or could, and need the user's approval."""

ALLOWED = [
    pytest.param(edit("cli/src/posidon_cli/main.py"), id="ordinary-edit"),
    pytest.param(
        edit("core/x.py", "a = 1  # noqa: F841", "b = 1  # noqa: F841"),
        id="edit-keeps-noqa",
    ),
    pytest.param(edit("/elsewhere/pyproject.toml"), id="edit-outside-repo"),
    pytest.param(
        edit(".cspell/project-dictionary.txt", "a", "a\nb"),
        id="add-dictionary-word",
    ),
    pytest.param(patch("core/x.py", "-a = 1", "+a = 2"), id="ordinary-patch"),
    pytest.param(shell("cat tach.toml"), id="read-config"),
    pytest.param(shell("git diff prek.toml"), id="diff-config"),
    pytest.param(shell("uv run tach check"), id="run-tach"),
    pytest.param(
        shell("grep -n noqa pyproject.toml 2>/dev/null"), id="search-config"
    ),
    pytest.param(shell("uv run pytest"), id="run-tests"),
    pytest.param(shell("git commit -am 'feat: x'"), id="ordinary-commit"),
    pytest.param(
        shell("git commit -m 'docs: explain the -n flag'"),
        id="commit-message-mentions-n",
    ),
    pytest.param(shell("git commit --amend --no-edit"), id="long-flags"),
    pytest.param(
        {"tool_name": "Read", "tool_input": {"file_path": "tach.toml"}},
        id="read-tool",
    ),
]
"""Calls that the gate must let through without a response."""


def run_hook(
    hook: ModuleType,
    stdin: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *args: str,
) -> str:
    """Run a hook's `main` the way a harness does.

    Args:
        hook: Loaded hook module.
        stdin: Text that the hook reads from standard input.
        monkeypatch: Fixture that replaces standard input and the arguments.
        capsys: Fixture that captures the hook's response.
        *args: Command-line arguments after the script path.

    Returns:
        What the hook wrote to standard output.
    """
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    monkeypatch.setattr(sys, "argv", ["hook", *args])
    hook.main()
    return capsys.readouterr().out


@pytest.mark.parametrize("payload", NEEDS_APPROVAL)
def test_gate_flags_loosening(payload: Payload) -> None:
    """Give a reason for every call that can loosen a check.

    Args:
        payload: Hook input for the call.
    """
    assert gate.review(payload)


@pytest.mark.parametrize("payload", ALLOWED)
def test_gate_allows_ordinary_work(payload: Payload) -> None:
    """Stay silent for calls that don't loosen a check.

    Args:
        payload: Hook input for the call.
    """
    assert gate.review(payload) is None


@pytest.mark.parametrize(
    ("harness", "decision"), [("claude", "ask"), ("codex", "deny")]
)
def test_gate_answers_each_harness(
    harness: str,
    decision: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Prompt the user in Claude Code, and deny with advice in Codex.

    Args:
        harness: Harness name passed on the command line.
        decision: Permission decision that the harness must receive.
        monkeypatch: Fixture that replaces standard input and the arguments.
        capsys: Fixture that captures the hook's response.
    """
    stdin = json.dumps(shell("uv run tach sync"))

    output = json.loads(run_hook(gate, stdin, monkeypatch, capsys, harness))

    response = output["hookSpecificOutput"]
    assert response["hookEventName"] == "PreToolUse"
    assert response["permissionDecision"] == decision
    reason = response["permissionDecisionReason"]
    assert "tach sync" in reason
    assert (gate.CODEX_ADVICE in reason) is (harness == "codex")


@pytest.mark.parametrize(
    "stdin",
    ["", "not json", "[]", json.dumps(shell("ls"))],
    ids=["empty", "invalid-json", "not-an-object", "harmless-call"],
)
def test_gate_stays_silent(
    stdin: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Let harmless calls and unreadable input through without a response.

    Args:
        stdin: Text that the hook reads from standard input.
        monkeypatch: Fixture that replaces standard input and the arguments.
        capsys: Fixture that captures the hook's response.
    """
    assert not run_hook(gate, stdin, monkeypatch, capsys, "claude")


def test_stop_allows_clean_repository(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Let the agent finish when both Tach checks pass on this repository.

    Args:
        monkeypatch: Fixture that replaces standard input and the arguments.
        capsys: Fixture that captures the hook's response.
    """
    assert not run_hook(stop, "{}", monkeypatch, capsys)


def test_stop_blocks_with_the_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Block the stop and pass on the report of the check that failed.

    Args:
        monkeypatch: Fixture that replaces Tach, standard input, and the
            arguments.
        capsys: Fixture that captures the hook's response.
    """
    results = {"check": (1, "a breaks b\n"), "check-external": (0, "fine")}
    monkeypatch.setattr(stop, "run_tach", results.__getitem__)

    output = json.loads(run_hook(stop, "{}", monkeypatch, capsys))

    assert output["decision"] == "block"
    assert (
        output["reason"] == f"{stop.INSTRUCTIONS}\n\n$ tach check\na breaks b"
    )


def test_stop_blocks_only_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Let a second stop through without running Tach again.

    Args:
        monkeypatch: Fixture that replaces Tach, standard input, and the
            arguments.
        capsys: Fixture that captures the hook's response.
    """

    def fail(command: str) -> tuple[int, str]:
        """Fail the test because Tach must not run.

        Args:
            command: Tach subcommand that the hook tried to run.
        """
        pytest.fail(f"ran tach {command}")

    monkeypatch.setattr(stop, "run_tach", fail)
    stdin = json.dumps({"stop_hook_active": True})

    assert not run_hook(stop, stdin, monkeypatch, capsys)
