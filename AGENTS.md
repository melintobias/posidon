# Repository instructions

## Begin with the project documentation

- Before planning or changing code, read the root `README.md`,
  `CONTRIBUTING.md`, and the relevant documents listed in the
  [documentation index](docs/README.md). Follow relevant links from those
  documents before making architectural or workflow decisions.
- Use the repository documentation and configuration as the source of truth for
  tool selection. In particular, consult `pyproject.toml` and `uv.lock` for
  Python work, `package.json` and `pnpm-lock.yaml` for Node.js work, and
  `prek.toml` for repository checks. Do not substitute a different package
  manager, formatter, linter, type checker, or test runner without an explicit
  request.
- Read the documentation for the relevant package or subsystem before adding a
  file or choosing its location. Preserve the documented boundaries between
  packages, pipeline stages, adapters, observability, models, ports, and tests.
  `tach.toml` enforces the import boundaries; see
  [the core package documentation](docs/core/README.md#import-boundaries).
- Keep project documentation under `docs/`, except for the existing files at
  the repository root.
- If documentation, configuration, and implementation disagree, call out the
  mismatch. Reconcile it as part of the change when that is clearly in scope;
  otherwise, ask before making a decision that changes project behavior.
- Update the affected documentation in the same change whenever commands,
  behavior, public interfaces, or architectural boundaries change.

## Document every code element

- Give every module, package, class, protocol, enum, exception, function,
  method, property, callback, fixture, and nested definition a meaningful
  docstring. This requirement applies to public and private code, tests, and
  short helpers; visibility and brevity are not exemptions.
- Document every constant, type alias, enum member, dataclass or model field,
  protocol attribute, and structured mapping key. Do not rely on the name or
  type annotation alone to explain its meaning.
- In Python, give each element a Google-style docstring, consistent with the
  Ruff configuration. Describe purpose and semantics, then include `Args:`,
  `Returns:`, `Yields:`, and `Raises:` sections whenever they convey useful
  contract information.
- For module and class constants, place an explanatory string immediately
  after the assignment so documentation tools can treat it as an attribute
  docstring.
- For dataclasses and similar models, document every field in the class
  docstring's `Attributes:` section. For `TypedDict` and other dictionary
  schemas, document every permitted key in an `Attributes:` section. For a
  significant untyped mapping literal, add an adjacent comment for every key.
- For type aliases, place an explanatory string immediately after the alias.
  State the concept represented by the type and any constraints that are not
  expressible in its annotation.
- Keep each docstring accurate when code changes. Explain intent, units,
  invariants, side effects, ownership, and edge cases where applicable.
- Do not edit the root `README.md` unless explicitly told to.

## Verify changes

- Use the checks and commands documented by the repository and the relevant
  pages in `docs/`.
- Run the narrowest relevant checks while iterating, then the broader
  repository-configured checks appropriate to the files changed.
- Report checks that were run and any checks that could not be run.
- Refuse to merge changes that fail checks or introduce new warnings, unless the
  change is explicitly intended to do so.

## Keep checks strict

- When a check fails, fix the code. Never loosen a check without the user's
  explicit approval, even when a tool's message suggests it. Loosening a check
  includes:
  - adding a `# tach-ignore`, `# noqa`, or `# pyright: ignore` comment;
  - skipping hooks with `SKIP=` or `--no-verify`;
  - editing `tach.toml`, `prek.toml`, the CI workflow, or a package's declared
    dependencies;
  - editing the agent hooks in `.agents/hooks/` or the harness settings that
    run them;
  - running `tach sync` or adding packages to Tach's `external.exclude`.
- Adding real words to the cspell dictionary is fine.
- When a fix needs a boundary or check change, stop and ask the user. An
  approved exception names its tracking issue, for example
  `# tach-ignore(#11: <reason>)`.
- Hooks in `.agents/hooks/` back these rules up in Claude Code and Codex. A call
  that passes the hooks can still need approval. Don't rephrase a call to get
  past them. See
  [the contributing guide](CONTRIBUTING.md#working-with-coding-agents).

## Agent skills

### Issue tracker

Issues live in GitHub Issues for `melintobias/posidon`, managed with the `gh`
CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels: `needs-triage`, `needs-info`,
`ready-for-agent`, `ready-for-human`, and `wontfix`. See
`docs/agents/triage-labels.md`.

### Domain docs

Single-context: one glossary at `docs/GLOSSARY.md`, not at the repository root,
and decision records in `docs/adr/`. See `docs/agents/domain.md`.
