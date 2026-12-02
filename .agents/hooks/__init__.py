"""Hooks that Claude Code and Codex run around agent tool calls and turns.

`gate.py` asks before an agent loosens a repository check, and `stop.py`
keeps an agent from finishing while Tach finds import-boundary violations.
`.claude/settings.json` and `.codex/hooks.json` register both scripts.
"""
