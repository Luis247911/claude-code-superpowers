---
name: claude-doctor
description: Read-only health check for your Claude Code setup. Verifies that registered MCP servers exist, all SKILL.md files have valid YAML frontmatter, the project memory index is parseable with no dead links, paths referenced from CLAUDE.md actually exist, and (on Windows) scheduled tasks are registered. Returns a green/yellow/red report with concrete fix suggestions. Triggers - "doctor", "claude doctor", "setup check", "health check", "/claude-doctor".
---

# Claude Doctor

A read-only diagnostic. Run it any time you suspect your setup is drifting (skills not loading, hooks not firing, MCP servers offline, memory index out of sync).

## Run

```
python scripts/doctor.py            # full scan
python scripts/doctor.py --quick    # MCP + skills + memory only
python scripts/doctor.py --section mcp
```

Sections available: `mcp`, `skills`, `memory`, `claude_md`, `tasks`, `wiki`.

## Configuration

Set environment variables to override defaults:

| Variable | Default | What it controls |
|----------|---------|------------------|
| `CLAUDE_DOCTOR_PROJECT_ROOT` | current working directory | Where your project lives |
| `CLAUDE_DOCTOR_TASK_PREFIXES` | empty (skip task check) | Comma-separated substrings to match against scheduled-task names |

## What it checks

1. **MCP servers** — `.mcp.json` is valid JSON, every server has a `command`, no plaintext API keys in `env`.
2. **Skills** — Every `SKILL.md` under `~/.claude/skills/` and `<project>/.claude/skills/` parses, has a `name` matching the directory, has a description longer than 20 characters, no duplicate names.
3. **Memory** — The MEMORY.md index parses; every relative link resolves to an existing file.
4. **CLAUDE.md** — Every backtick-quoted file path referenced from `CLAUDE.md` exists.
5. **Scheduled Tasks** (Windows only) — `schtasks` is queried and tasks matching configured prefixes are listed.
6. **Wiki heartbeat** — `wiki/_log.md` was touched in the last 14 days (warning if older).

## Exit codes

- `0` — no red findings
- `1` — at least one red finding (broken MCP server, dead skill, etc.)

## Read-only guarantee

The script never writes, deletes, or makes network calls. Safe to run as often as you want, including from a cron / scheduled task.
