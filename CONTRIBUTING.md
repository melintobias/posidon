# Contributing

## Project documentation

Start with the [documentation index](docs/README.md) for the pipeline and core
package architecture.

## Style guides

Posidon follows the [Google style guides](https://google.github.io/styleguide/).
Python code follows the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html).
Ruff enforces parts of it, such as Google-style docstrings and import ordering.

Treat the guides as sensible defaults rather than strict rules, and use your
own judgement when applying them. Departing from a guideline is fine when it
makes the code clearer or more consistent with the code around it.

## Environment setup

### 1. Install Python dependencies

Posidon uses [uv](https://docs.astral.sh/uv/) for Python environment and
dependency management.

```sh
uv sync --all-packages
```

The `--all-packages` option installs both the CLI and core workspace members,
including their declared dependencies.

### 2. Install Node.js dependencies

Posidon uses [pnpm](https://pnpm.io/) for Node.js-based development tools,
including Prettier.

```sh
pnpm install --frozen-lockfile
```

### 3. Install pre-commit hooks

Posidon uses [prek](https://prek.j178.dev/) alongside
[Ruff](https://github.com/astral-sh/ruff),
[Pyright](https://github.com/microsoft/pyright), and
[git-conventional-commits](https://github.com/qoomon/git-conventional-commits),
to manage Git hooks for code quality and commit message checks.

```sh
prek install --hook-type commit-msg --overwrite
```

> [!TIP]
> If the `prek` command is not found, a possible workaround is to install it
> manually from [PyPI](https://pypi.org/project/prek/) or using `uv`:
>
> ```sh
> uvx prek install --hook-type commit-msg --overwrite
> ```

The Pyright hook type-checks against the `.venv` environment from step 1, so
install the Python dependencies before running the hooks.

## Running tests

Posidon uses [pytest](https://docs.pytest.org/) to test the CLI and core
workspace members. Each member keeps its tests in its own `tests` directory.
The root `tests` directory holds tests for repository tooling, such as the
canary tests that prove Tach still enforces the import boundaries.

```sh
uv run pytest
```

## Checking import boundaries

[Tach](https://docs.gauge.sh/) checks the
[import boundaries](docs/core/README.md#import-boundaries) in `tach.toml`. The
prek hooks run both checks, and you can run them yourself:

```sh
uv run tach check
uv run tach check-external
```

When a check fails, fix the import. Tach's messages suggest running `tach sync`
or adding packages to `external.exclude`, but both loosen the rules instead of
fixing the import.

## Working with coding agents

The repository configures two hooks for Claude Code (`.claude/settings.json`)
and Codex (`.codex/hooks.json`). The scripts live in `.agents/hooks/`:

- `gate.py` runs before each file edit and shell command. It looks for calls
  that can loosen a check, such as editing `tach.toml`, adding a suppression
  comment, or skipping the prek hooks. Claude Code then asks you to approve the
  call. A Codex hook can't ask, so it denies the call and tells the agent to ask
  you. Make the change yourself if you agree with it.
- `stop.py` runs both Tach checks when the agent tries to finish. If one fails,
  the agent gets Tach's report and has to continue. The hook blocks only once
  per turn, so the agent can still stop and ask you about a violation that it
  can't fix.

The gate matches text patterns, so it can flag a harmless command and miss an
unusual one. CI and review remain the final check.

Codex runs a project's hooks only after you trust them. Run `/hooks` in Codex to
review and trust them, and do it again whenever `.codex/hooks.json` changes.

## Continuous integration

GitHub Actions runs the [CI workflow](.github/workflows/ci.yml) on every pull
request and on every push to `main`. The workflow installs the locked
dependencies, runs every prek hook on all files, and runs the tests. The local
Prettier hook formats only staged files, so the workflow also checks the
formatting of the files that the change touches, using the hook's file types.

The `main` branch accepts changes only through pull requests whose `Checks` job
passes, and the rule applies to administrators too. Merge a pull request with a
merge commit or a squash merge.
