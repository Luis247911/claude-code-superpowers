"""
Claude Code SessionStart Hook - generic project context bootstrap.

On every new Claude Code session, this hook reads a small set of project files
and injects their contents as additional context for the model. The goal is
that you don't need to re-explain "where this project is right now" at the
start of every conversation.

By default it loads:
- STATUS.md  (overall project dashboard)
- The most recently touched PROJECT.md inside `projects/*/PROJECT.md`
  (active projects only - archived ones are skipped via frontmatter)
- The newest file inside `wiki/briefings/`  (e.g. daily/weekly briefings)
- The tail of `wiki/_log.md`  (most recent decisions / changes)

Configuration is via environment variables (see CONFIG below). All paths are
optional; missing files are silently skipped. Hard total budget is ~12000
characters (~3000 tokens) so the hook never blows up the prompt.

Errors are logged to stderr; the session always starts (exit 0).

Hook registration in `~/.claude/settings.json`:

  {
    "hooks": {
      "SessionStart": [
        {
          "matcher": "*",
          "hooks": [
            { "type": "command", "command": "python /path/to/session-bootstrap.py" }
          ]
        }
      ]
    }
  }
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

CLAUDE_ROOT = Path(os.environ.get("CLAUDE_BOOTSTRAP_ROOT", str(Path.cwd())))
STATUS_FILE = os.environ.get("CLAUDE_BOOTSTRAP_STATUS_FILE", "STATUS.md")
PROJECTS_GLOB = os.environ.get("CLAUDE_BOOTSTRAP_PROJECTS_GLOB", "projects/*/PROJECT.md")
BRIEFING_DIR = os.environ.get("CLAUDE_BOOTSTRAP_BRIEFING_DIR", "wiki/briefings")
LOG_FILE = os.environ.get("CLAUDE_BOOTSTRAP_LOG_FILE", "wiki/_log.md")

MAX_CHARS_TOTAL = int(os.environ.get("CLAUDE_BOOTSTRAP_MAX_TOTAL", "12000"))
MAX_CHARS_STATUS = int(os.environ.get("CLAUDE_BOOTSTRAP_MAX_STATUS", "2000"))
MAX_CHARS_PROJECT = int(os.environ.get("CLAUDE_BOOTSTRAP_MAX_PROJECT", "3500"))
MAX_CHARS_BRIEFING = int(os.environ.get("CLAUDE_BOOTSTRAP_MAX_BRIEFING", "3500"))
MAX_CHARS_LOG = int(os.environ.get("CLAUDE_BOOTSTRAP_MAX_LOG", "2000"))


def read_safe(path: Path, max_chars: int | None = None) -> str | None:
    """Read file content, return None on error. Optionally truncate at word boundary."""
    try:
        content = path.read_text(encoding="utf-8")
        if max_chars and len(content) > max_chars:
            cut_at = content.rfind("\n", 0, max_chars)
            if cut_at < max_chars * 0.5:
                cut_at = content.rfind(" ", 0, max_chars)
            if cut_at < max_chars * 0.5:
                cut_at = max_chars
            return content[:cut_at] + f"\n\n[...truncated, {len(content) - cut_at} more chars]"
        return content
    except Exception as e:
        sys.stderr.write(f"session-bootstrap: read_safe({path}) failed: {e}\n")
        return None


ARCHIVED_RE = re.compile(
    r"status\s*:\s*(archiviert|abgeschlossen|closed|archived|done|inactive)",
    re.IGNORECASE,
)


def is_active_project(path: Path) -> bool:
    """Check if a PROJECT.md frontmatter marks the project as archived."""
    try:
        head = path.read_text(encoding="utf-8")[:600]
        return not ARCHIVED_RE.search(head)
    except Exception:
        return False


def section_status() -> str:
    content = read_safe(CLAUDE_ROOT / STATUS_FILE, MAX_CHARS_STATUS)
    if not content:
        return ""
    return f"### {STATUS_FILE} (project dashboard)\n\n{content}"


def section_active_project() -> str:
    """Most recently touched active PROJECT.md (via mtime)."""
    projects = list(CLAUDE_ROOT.glob(PROJECTS_GLOB))
    if not projects:
        return ""
    active = [p for p in projects if is_active_project(p)]
    if not active:
        return ""
    latest = max(active, key=lambda p: p.stat().st_mtime)
    content = read_safe(latest, MAX_CHARS_PROJECT)
    if not content:
        return ""
    try:
        rel = latest.relative_to(CLAUDE_ROOT)
    except ValueError:
        rel = latest
    return f"### Most recent active project (mtime): {rel}\n\n{content}"


def section_latest_briefing() -> str:
    briefings_dir = CLAUDE_ROOT / BRIEFING_DIR
    if not briefings_dir.is_dir():
        return ""
    briefings = sorted(briefings_dir.glob("*.md"), reverse=True)
    if not briefings:
        return ""
    latest = briefings[0]
    content = read_safe(latest, MAX_CHARS_BRIEFING)
    if not content:
        return ""
    return f"### Latest briefing: {latest.name}\n\n{content}"


def section_recent_log() -> str:
    """Last ~40 lines of the log file (newest entries are convention-dependent)."""
    log_path = CLAUDE_ROOT / LOG_FILE
    if not log_path.is_file():
        return ""
    try:
        content = log_path.read_text(encoding="utf-8")
    except Exception as e:
        sys.stderr.write(f"session-bootstrap: section_recent_log read failed: {e}\n")
        return ""
    lines = content.splitlines()
    tail = "\n".join(lines[-40:]) if len(lines) > 40 else content
    if len(tail) > MAX_CHARS_LOG:
        tail = tail[-MAX_CHARS_LOG:]
    return f"### Log tail ({LOG_FILE})\n\n{tail}"


def main() -> None:
    try:
        sections: list[str] = []
        for fn in (section_status, section_active_project, section_latest_briefing, section_recent_log):
            try:
                s = fn()
                if s:
                    sections.append(s)
            except Exception as e:
                sys.stderr.write(f"session-bootstrap: section {fn.__name__} failed: {e}\n")

        if not sections:
            sys.exit(0)

        body = "\n\n---\n\n".join(sections)

        if len(body) > MAX_CHARS_TOTAL:
            body = body[:MAX_CHARS_TOTAL] + "\n\n[...total budget reached, rest truncated]"

        intro = (
            "# Project context loaded automatically at session start\n\n"
            "The following project context was injected via the session-bootstrap hook. "
            "Use it to understand the current project state without asking. "
            f"Sources: {STATUS_FILE}, most recent active PROJECT.md, latest briefing, {LOG_FILE}.\n\n"
        )

        result = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": intro + body,
            }
        }
        json.dump(result, sys.stdout)
        sys.exit(0)
    except Exception as e:
        sys.stderr.write(f"session-bootstrap.py fatal: {e}\n")
        sys.exit(0)


if __name__ == "__main__":
    main()
