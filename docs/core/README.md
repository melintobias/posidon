# Posidon Core

The core package contains the media pipeline, its shared models and policies,
and the integration boundaries used by services. Start with the
[pipeline overview](../pipeline/README.md).

Provider and tool integrations belong in `adapters`; workflow decisions belong
in `pipeline`; shared integration contracts belong in `ports`.

`Track` carries the metadata and artifact paths between stages.

## Import boundaries

[Tach](https://docs.gauge.sh/) enforces the package boundaries, and
[`tach.toml`](../../tach.toml) is their source of truth. Each layer of the core
package may import the layers below it, but not the layers above it. Siblings in
the same layer never import each other.

```text
adapters | pipeline
ports
metadata | observability
models
```

Imports inside `if TYPE_CHECKING:` blocks count as dependencies. The core package
never imports the CLI, and each package imports only the third-party packages
that its own `pyproject.toml` declares. Within the core package, `tach.toml`
lists which third-party packages each subpackage may import. For example, only
`adapters` may import Mutagen.

A known violation stays only as a `# tach-ignore(#<issue>: <reason>)` comment on
the import or on the line above it. Tach fails on an ignore without a reason and
on an ignore whose import is gone, so fixing the issue also removes its ignore.
