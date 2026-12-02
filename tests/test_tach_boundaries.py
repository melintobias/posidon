"""Canary tests proving that Tach still enforces Posidon's import boundaries.

Tach's docs don't cover the per-module third-party allowlists or the
ignore-directive rules that `tach.toml` relies on, so a Tach upgrade could
drop them and the boundary checks would still pass. Each test copies
`tach.toml` and the package sources into a temporary project, seeds one
violation, and asserts that Tach reports it. A failure here means a rule in
`tach.toml` stopped working or was loosened.
"""

from pathlib import Path
import shutil
from typing import Literal, NamedTuple

import pytest
from tach.cli import main as tach_main

REPO_ROOT = Path(__file__).resolve().parents[1]
"""Repository root that holds `tach.toml` and the workspace members."""

WORKSPACE_MEMBERS = ("cli", "core")
"""Workspace member directories that each canary project copies."""

type TachCommand = Literal["check", "check-external"]
"""Tach subcommand that a canary runs: internal or third-party boundaries."""

TRACK_MODULE = "core/src/posidon_core/models/track.py"
"""Module whose #11 `tach-ignore` directive the ignore tests change."""

TRACK_IGNORE = "# tach-ignore(#11: core must stop using the CLI artifact type)"
"""The #11 directive exactly as it appears in `TRACK_MODULE`."""

TRACK_IGNORED_IMPORT = (
    "    from posidon_cli.models.yt_dlp import DownloadArtifact\n"
)
"""The import line that the #11 directive covers in `TRACK_MODULE`."""


class SeededImport(NamedTuple):
    """A forbidden import to add to one module, and how Tach must report it.

    Attributes:
        command: Tach subcommand that owns the rule.
        module: Module that receives the import, relative to the project root.
        seed: Source appended to the module.
        expected: Text that Tach's report must contain.
    """

    command: TachCommand
    module: str
    seed: str
    expected: str


SEEDED_IMPORTS = [
    pytest.param(
        SeededImport(
            "check",
            "core/src/posidon_core/models/base.py",
            "from posidon_core.ports import TagWriter\n",
            "is lower than layer 'ports'",
        ),
        id="lower-layer-imports-higher-layer",
    ),
    pytest.param(
        SeededImport(
            "check",
            "core/src/posidon_core/models/base.py",
            # Tach recognizes the guard only by its exact name.
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n"
            "    from posidon_core.ports import TagWriter\n",
            "is lower than layer 'ports'",
        ),
        id="type-checking-import-counts",
    ),
    pytest.param(
        SeededImport(
            "check",
            "core/src/posidon_core/pipeline/intake.py",
            "from posidon_core.adapters.tagging.mp3 import Mp3TagWriter\n",
            "cannot depend on 'posidon_core.adapters'",
        ),
        id="pipeline-imports-adapters",
    ),
    pytest.param(
        SeededImport(
            "check-external",
            "core/src/posidon_core/pipeline/intake.py",
            "import mutagen\n",
            "does not declare a dependency on external package 'mutagen'",
        ),
        id="vendor-outside-adapters",
    ),
    pytest.param(
        SeededImport(
            "check-external",
            "core/src/posidon_core/observability/__init__.py",
            "import typer\n",
            "Dependency 'typer' is not declared in package 'posidon-core'",
        ),
        id="undeclared-dependency",
    ),
    pytest.param(
        SeededImport(
            "check-external",
            "cli/src/posidon_cli/directories.py",
            "import click\n",
            "Dependency 'click' is not declared in package 'posidon-cli'",
        ),
        id="transitive-dependency",
    ),
    pytest.param(
        SeededImport(
            "check-external",
            "core/src/posidon_core/models/base.py",
            "import posidon_cli\n",
            "Dependency 'posidon_cli' is not declared",
        ),
        id="core-imports-cli",
    ),
]
"""One forbidden import per boundary rule, each with its expected report."""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy the boundary config and package sources into a temporary project.

    Args:
        tmp_path: Empty directory that becomes the project root.
        monkeypatch: Changes the working directory, where Tach looks for
            `tach.toml`.

    Returns:
        The temporary project root, also the current working directory.
    """
    shutil.copy2(REPO_ROOT / "tach.toml", tmp_path / "tach.toml")
    for member in WORKSPACE_MEMBERS:
        (tmp_path / member).mkdir()
        shutil.copy2(
            REPO_ROOT / member / "pyproject.toml",
            tmp_path / member / "pyproject.toml",
        )
        shutil.copytree(
            REPO_ROOT / member / "src",
            tmp_path / member / "src",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run_tach(
    command: TachCommand, capfd: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    """Run a Tach subcommand in the current directory and capture its report.

    Args:
        command: Tach subcommand to run.
        capfd: Captures what Tach writes to standard output and error.

    Returns:
        Tach's exit status and its combined output.
    """
    try:
        tach_main([command])
    except SystemExit as exit_:
        status = exit_.code if isinstance(exit_.code, int) else 1
    else:
        status = 0
    captured = capfd.readouterr()
    return status, captured.out + captured.err


def edit(project: Path, relative_path: str, old: str, new: str) -> None:
    """Replace the single occurrence of `old` in a project file with `new`.

    Args:
        project: Root of the canary project.
        relative_path: File to change, relative to `project`.
        old: Text that must occur exactly once in the file.
        new: Replacement text.
    """
    path = project / relative_path
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"expected one {old!r} in {relative_path}"
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.mark.usefixtures("project")
@pytest.mark.parametrize("command", ["check", "check-external"])
def test_unchanged_project_passes(
    command: TachCommand, capfd: pytest.CaptureFixture[str]
) -> None:
    """Pass on the real sources, so each failure below comes from its seed.

    Args:
        command: Tach subcommand under test.
        capfd: Captures Tach's report.
    """
    status, output = run_tach(command, capfd)

    assert status == 0, output


@pytest.mark.parametrize("seeded", SEEDED_IMPORTS)
def test_seeded_import_fails(
    project: Path, seeded: SeededImport, capfd: pytest.CaptureFixture[str]
) -> None:
    """Fail when a module gains an import that a boundary rule forbids.

    Args:
        project: Canary project to seed.
        seeded: The forbidden import and its expected report.
        capfd: Captures Tach's report.
    """
    path = project / seeded.module
    path.write_text(
        path.read_text(encoding="utf-8") + "\n" + seeded.seed, encoding="utf-8"
    )

    status, output = run_tach(seeded.command, capfd)

    assert status != 0
    assert seeded.expected in output


def test_ignore_without_reason_fails(
    project: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """Fail when a `tach-ignore` directive gives no reason.

    Args:
        project: Canary project to change.
        capfd: Captures Tach's report.
    """
    edit(project, TRACK_MODULE, TRACK_IGNORE, "# tach-ignore")

    status, output = run_tach("check-external", capfd)

    assert status != 0
    assert "Ignore directive is missing a reason" in output


def test_unused_ignore_fails(
    project: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """Fail when the import that a `tach-ignore` directive covers is gone.

    Args:
        project: Canary project to change.
        capfd: Captures Tach's report.
    """
    edit(project, TRACK_MODULE, TRACK_IGNORED_IMPORT, "")

    status, output = run_tach("check-external", capfd)

    assert status != 0
    assert "Ignore directive is unused" in output


def test_cycle_fails(project: Path, capfd: pytest.CaptureFixture[str]) -> None:
    """Fail when two modules declare dependencies on each other.

    Args:
        project: Canary project whose config gains the cycle.
        capfd: Captures Tach's report.
    """
    for module, other in [
        ("posidon_core.metadata", "posidon_core.observability"),
        ("posidon_core.observability", "posidon_core.metadata"),
    ]:
        edit(
            project,
            "tach.toml",
            f'path = "{module}"\n'
            'layer = "metadata-and-observability"\n'
            "depends_on = []",
            f'path = "{module}"\n'
            'layer = "metadata-and-observability"\n'
            f'depends_on = ["{other}"]',
        )

    status, output = run_tach("check", capfd)

    assert status != 0
    assert "Circular dependency detected" in output
