"""
Claude Doctor - read-only health check for a Claude Code setup.

Read-only. No writes. No network calls.

Usage:
    python doctor.py                   # full scan
    python doctor.py --quick           # mcp + skills + memory
    python doctor.py --section mcp     # just one section

Configure via env vars:
    CLAUDE_DOCTOR_PROJECT_ROOT     - your project root (default: cwd)
    CLAUDE_DOCTOR_TASK_PREFIXES    - comma-separated task name substrings (default: empty)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
PROJECT_ROOT = Path(os.environ.get("CLAUDE_DOCTOR_PROJECT_ROOT", str(Path.cwd())))


def _project_hash(p: Path) -> str:
    return str(p).replace(":", "-").replace("\\", "-").replace("/", "-")


MEMORY_DIR = HOME / ".claude" / "projects" / _project_hash(PROJECT_ROOT) / "memory"
USER_SKILLS = HOME / ".claude" / "skills"
PROJECT_SKILLS = PROJECT_ROOT / ".claude" / "skills"
TASK_PREFIXES = [s.strip() for s in os.environ.get("CLAUDE_DOCTOR_TASK_PREFIXES", "").split(",") if s.strip()]

GREEN = "[GREEN]"
YELLOW = "[YELLOW]"
RED = "[RED]"

findings: list[tuple[str, str, str]] = []


def emit(level: str, section: str, msg: str) -> None:
    findings.append((level, section, msg))


def check_mcp() -> None:
    section = "MCP servers"
    mcp_path = PROJECT_ROOT / ".mcp.json"
    if not mcp_path.exists():
        emit(YELLOW, section, ".mcp.json missing in project root.")
        return
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        emit(RED, section, f".mcp.json is not valid JSON: {exc}")
        return
    servers = data.get("mcpServers", {})
    if not servers:
        emit(YELLOW, section, ".mcp.json contains no servers.")
        return
    ok = 0
    for name, spec in servers.items():
        cmd = spec.get("command")
        if not cmd:
            emit(RED, section, f"server '{name}' has no 'command'.")
            continue
        if cmd not in {"uvx", "npx"} and not Path(cmd).exists():
            emit(RED, section, f"server '{name}' command binary missing: {cmd}")
            continue
        env = spec.get("env", {})
        for key in env:
            if key.lower() in {"api_key", "token", "password", "secret"}:
                emit(RED, section, f"server '{name}' has plaintext secret '{key}' in .mcp.json.")
        ok += 1
    emit(GREEN, section, f"{ok}/{len(servers)} server definitions structurally OK.")


def iter_skill_dirs() -> list[Path]:
    dirs = []
    for base in (USER_SKILLS, PROJECT_SKILLS):
        if not base.exists():
            continue
        for child in base.iterdir():
            if not child.is_dir():
                continue
            if child.name in {"learned", "__pycache__"}:
                continue
            if (child / "SKILL.md").exists():
                dirs.append(child)
    return dirs


def parse_frontmatter(text: str) -> dict[str, str] | None:
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    block = text[3:end].strip()
    out: dict[str, str] = {}
    lines = block.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if ":" not in line or line.startswith((" ", "\t")):
            i += 1
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if val in {">", "|", ">-", "|-", ">+", "|+"}:
            collected: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or lines[i] == ""):
                collected.append(lines[i].strip())
                i += 1
            out[key] = " ".join(s for s in collected if s)
            continue
        out[key] = val.strip('"').strip("'")
        i += 1
    return out


def check_skills() -> None:
    section = "Skills"
    skill_dirs = iter_skill_dirs()
    seen_names: dict[str, Path] = {}
    broken = 0
    for d in skill_dirs:
        skill_md = d / "SKILL.md"
        try:
            text = skill_md.read_text(encoding="utf-8")
        except Exception as exc:
            emit(RED, section, f"{skill_md} unreadable: {exc}")
            broken += 1
            continue
        fm = parse_frontmatter(text)
        if fm is None:
            emit(RED, section, f"{skill_md} missing YAML frontmatter.")
            broken += 1
            continue
        name = fm.get("name", "")
        desc = fm.get("description", "")
        if not name:
            emit(RED, section, f"{skill_md} frontmatter missing 'name'.")
            broken += 1
            continue
        if name != d.name:
            emit(YELLOW, section, f"{skill_md} name='{name}' does not match directory '{d.name}'.")
        if len(desc) < 20:
            emit(YELLOW, section, f"{skill_md} description too short ({len(desc)} chars).")
        if name in seen_names:
            emit(RED, section, f"duplicate name '{name}': {d} vs. {seen_names[name]}")
            broken += 1
        else:
            seen_names[name] = d
    emit(GREEN, section, f"{len(skill_dirs)} skills scanned, {broken} broken.")


def check_memory() -> None:
    section = "Memory"
    if not MEMORY_DIR.exists():
        emit(YELLOW, section, f"memory directory not found at {MEMORY_DIR} (no memory in this project yet).")
        return
    index = MEMORY_DIR / "MEMORY.md"
    if not index.exists():
        emit(YELLOW, section, f"MEMORY.md missing under {MEMORY_DIR}.")
        return
    lines = index.read_text(encoding="utf-8").splitlines()
    if len(lines) > 200:
        emit(YELLOW, section, f"MEMORY.md has {len(lines)} lines (>200 will be truncated).")
    link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    dead = 0
    for i, line in enumerate(lines, 1):
        for match in link_pattern.finditer(line):
            target = match.group(1)
            if target.startswith(("http://", "https://", "#")):
                continue
            candidate = (MEMORY_DIR / target).resolve()
            if not candidate.exists():
                emit(YELLOW, section, f"MEMORY.md line {i} dead link: {target}")
                dead += 1
    if dead == 0:
        emit(GREEN, section, "all references valid.")


def check_claude_md() -> None:
    section = "CLAUDE.md paths"
    claude_md = PROJECT_ROOT / "CLAUDE.md"
    if not claude_md.exists():
        emit(YELLOW, section, "CLAUDE.md missing in project root.")
        return
    text = claude_md.read_text(encoding="utf-8")
    pattern = re.compile(r"`([a-zA-Z0-9_\-./]+\.(md|py|json|yaml|yml))`")
    missing = 0
    checked = 0
    for match in pattern.finditer(text):
        ref = match.group(1)
        if ref.startswith(("http", "/")):
            continue
        candidate = (PROJECT_ROOT / ref).resolve()
        checked += 1
        if not candidate.exists():
            emit(YELLOW, section, f"CLAUDE.md references missing file: {ref}")
            missing += 1
    emit(GREEN, section, f"{checked - missing}/{checked} referenced paths exist.")


def check_scheduled_tasks() -> None:
    section = "Scheduled tasks"
    if os.name != "nt":
        emit(YELLOW, section, "Not on Windows - skipped (cron / launchd checks not implemented).")
        return
    if not TASK_PREFIXES:
        emit(YELLOW, section, "CLAUDE_DOCTOR_TASK_PREFIXES not set - skipped.")
        return
    try:
        out = subprocess.run(
            ["schtasks", "/Query", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except Exception as exc:
        emit(YELLOW, section, f"schtasks query failed: {exc}")
        return

    def matches(row: str) -> bool:
        row_l = row.lower()
        return any(p.lower() in row_l for p in TASK_PREFIXES)

    rows = [r for r in out.stdout.splitlines() if matches(r)]
    if not rows:
        emit(YELLOW, section, f"No tasks matching prefixes {TASK_PREFIXES} found.")
        return
    failed = [r for r in rows if "Could not start" in r or "Failed" in r]
    emit(GREEN if not failed else YELLOW, section, f"{len(rows)} tasks registered, {len(failed)} with errors.")


def check_wiki_heartbeat() -> None:
    section = "Wiki heartbeat"
    log = PROJECT_ROOT / "wiki" / "_log.md"
    if not log.exists():
        emit(YELLOW, section, "wiki/_log.md not found (no wiki in this project - skipped).")
        return
    mtime = datetime.fromtimestamp(log.stat().st_mtime, tz=timezone.utc)
    age_days = (datetime.now(timezone.utc) - mtime).days
    if age_days > 14:
        emit(YELLOW, section, f"wiki/_log.md is {age_days} days old - wiki updates may have stopped.")
    else:
        emit(GREEN, section, f"wiki/_log.md last touched {age_days} days ago.")


SECTIONS = {
    "mcp": check_mcp,
    "skills": check_skills,
    "memory": check_memory,
    "claude_md": check_claude_md,
    "tasks": check_scheduled_tasks,
    "wiki": check_wiki_heartbeat,
}
QUICK = ["mcp", "skills", "memory"]


def render_report() -> None:
    print("=" * 60)
    print(f"  CLAUDE DOCTOR - report {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)
    by_section: dict[str, list[tuple[str, str]]] = {}
    for level, section, msg in findings:
        by_section.setdefault(section, []).append((level, msg))
    for section, entries in by_section.items():
        worst = RED if any(l == RED for l, _ in entries) else YELLOW if any(l == YELLOW for l, _ in entries) else GREEN
        print(f"{worst:8} {section}")
        for level, msg in entries:
            if level != GREEN:
                print(f"         - {msg}")
    print()
    fixes = [(l, s, m) for l, s, m in findings if l != GREEN]
    if fixes:
        print("-" * 60)
        print(" FIX SUGGESTIONS")
        print("-" * 60)
        for level, section, msg in fixes:
            print(f"{level} {section}: {msg}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--section", choices=list(SECTIONS))
    args = parser.parse_args()
    if args.section:
        SECTIONS[args.section]()
    elif args.quick:
        for key in QUICK:
            SECTIONS[key]()
    else:
        for fn in SECTIONS.values():
            fn()
    render_report()
    has_red = any(level == RED for level, _, _ in findings)
    return 1 if has_red else 0


if __name__ == "__main__":
    sys.exit(main())
