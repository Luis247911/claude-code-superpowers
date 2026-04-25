"""
Skills Supply-Chain Audit - scans Claude Code skill directories for:
  1. External URLs
  2. Shell-pipe execution (curl | bash)
  3. Dynamic package execution (npx / uvx / pip install)
  4. Code-exec primitives (eval / exec / subprocess shell=True)
  5. Obfuscation (long base64 / hex blobs)
  6. Hash drift vs. a per-project lockfile
  7. Credential leaks

Read-only. No network calls. No uploads.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

LOCKFILE_VERSION = 1
HOME = Path.home()
PROJECT_ROOT = Path(os.environ.get("CLAUDE_AUDIT_PROJECT_ROOT", str(Path.cwd())))
SCAN_ROOTS = [
    HOME / ".claude" / "skills",
    PROJECT_ROOT / ".claude" / "skills",
]
LOCKFILE = PROJECT_ROOT / ".claude" / "skills-audit-lockfile.json"
ALLOW_LIST_FILE = HOME / ".claude" / "supply-chain-allow-list.json"

URL_RE = re.compile(r"https?://[^\s\"')`<>]+")


def strip_code_blocks(text: str) -> str:
    out = re.sub(r"```[\s\S]*?```", "", text)
    out = re.sub(r"`[^`\n]+`", "", out)
    return out


PIPE_RE = re.compile(r"(?:curl|wget|Invoke-WebRequest|iwr)[^\n|]*\|\s*(?:sh|bash|iex|zsh|pwsh|python)", re.IGNORECASE)
PKG_RE = re.compile(r"\b(?:npx|uvx|pipx\s+run|pip\s+install|npm\s+install\s+-g|yarn\s+global\s+add)\s+([^\s;&|]+)")
EXEC_RE = re.compile(r"(?<![.\w])(?:eval|exec|__import__)\s*\(")
SHELL_TRUE_RE = re.compile(r"subprocess\.(?:run|Popen|call|check_output)[^\n]*shell\s*=\s*True", re.IGNORECASE)
BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{200,}={0,2}")
HEX_RE = re.compile(r"(?<![A-Fa-f0-9])[A-Fa-f0-9]{100,}")
CRED_RES = [
    re.compile(r"sk-[A-Za-z0-9]{32,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),
    re.compile(r"xox[abprs]-[A-Za-z0-9-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
]

_DEFAULT_ALLOW_HOSTS = {
    "github.com", "raw.githubusercontent.com", "api.github.com",
    "docs.anthropic.com", "anthropic.com", "claude.ai",
    "python.org", "pypi.org", "npmjs.org", "registry.npmjs.org",
    "developer.mozilla.org", "stackoverflow.com",
    "osv.dev",
}


def _load_allow_hosts() -> set[str]:
    if ALLOW_LIST_FILE.exists():
        try:
            data = json.loads(ALLOW_LIST_FILE.read_text(encoding="utf-8"))
            hosts = data.get("hosts")
            if isinstance(hosts, list):
                return set(hosts) | _DEFAULT_ALLOW_HOSTS
        except Exception as exc:
            sys.stderr.write(f"audit: allow-list file unreadable, using defaults: {exc}\n")
    return set(_DEFAULT_ALLOW_HOSTS)


ALLOW_URL_HOSTS = _load_allow_hosts()


def iter_scan_files() -> list[Path]:
    out: list[Path] = []
    for root in SCAN_ROOTS:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() in {".md", ".py", ".sh", ".ps1", ".yaml", ".yml", ".json", ".toml"}:
                out.append(p)
    return out


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def pattern_urls(files: list[Path]) -> dict:
    all_urls: list[tuple[str, str]] = []
    flagged: list[tuple[str, str]] = []
    for f in files:
        try:
            raw = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        text = strip_code_blocks(raw) if f.suffix.lower() == ".md" else raw
        for match in URL_RE.finditer(text):
            url = match.group(0).rstrip(".,);]>")
            if "/" not in url[8:] and "." not in url[8:]:
                continue
            host = url.split("/")[2].split("?")[0] if "//" in url else url
            if not host or "." not in host:
                continue
            all_urls.append((rel(f), url))
            if not any(host == h or host.endswith("." + h) for h in ALLOW_URL_HOSTS):
                flagged.append((rel(f), url))
    return {"total": len(all_urls), "flagged": flagged}


def pattern_pipe_execution(files: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for match in PIPE_RE.finditer(text):
            hits.append((rel(f), match.group(0)[:120]))
    return hits


def pattern_packages(files: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for f in files:
        try:
            raw = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        text = strip_code_blocks(raw) if f.suffix.lower() == ".md" else raw
        for match in PKG_RE.finditer(text):
            hits.append((rel(f), match.group(0)[:120]))
    return hits


def pattern_exec_primitives(files: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for f in files:
        try:
            raw = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        text = strip_code_blocks(raw) if f.suffix.lower() == ".md" else raw
        for match in EXEC_RE.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            snippet = text[line_start:line_end][:120].strip()
            if snippet.startswith(("#", "//", "*")):
                continue
            hits.append((rel(f), snippet))
        for match in SHELL_TRUE_RE.finditer(text):
            hits.append((rel(f), match.group(0)[:120]))
    return hits


def _is_likely_base64_payload(blob: str) -> bool:
    try:
        decoded = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False)
    except binascii.Error:
        return False
    if len(decoded) < 50:
        return False
    printable_ratio = sum(1 for b in decoded if 32 <= b < 127 or b in (9, 10, 13)) / len(decoded)
    return printable_ratio < 0.8


def pattern_obfuscation(files: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for match in BASE64_RE.finditer(text):
            blob = match.group(0)
            if _is_likely_base64_payload(blob):
                hits.append((rel(f), f"base64 payload ({len(blob)} chars)"))
        for match in HEX_RE.finditer(text):
            hits.append((rel(f), f"hex blob ({len(match.group(0))} chars)"))
    return hits


def pattern_credentials(files: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for regex in CRED_RES:
            for match in regex.finditer(text):
                raw = match.group(0)
                masked = raw[:8] + "..." + raw[-4:]
                hits.append((rel(f), masked))
    return hits


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def load_lockfile() -> dict:
    if not LOCKFILE.exists():
        return {"version": LOCKFILE_VERSION, "generated": None, "hashes": {}}
    try:
        data = json.loads(LOCKFILE.read_text(encoding="utf-8"))
    except Exception as exc:
        sys.stderr.write(f"audit: lockfile unreadable, treating as empty: {exc}\n")
        return {"version": LOCKFILE_VERSION, "generated": None, "hashes": {}}
    if not isinstance(data, dict) or not isinstance(data.get("hashes"), dict):
        sys.stderr.write("audit: lockfile schema invalid, treating as empty.\n")
        return {"version": LOCKFILE_VERSION, "generated": None, "hashes": {}}
    if data.get("version") != LOCKFILE_VERSION:
        sys.stderr.write(
            f"audit: lockfile version mismatch (got {data.get('version')}, expected {LOCKFILE_VERSION}); treating as empty.\n"
        )
        return {"version": LOCKFILE_VERSION, "generated": None, "hashes": {}}
    return data


def write_lockfile(hashes: dict[str, str]) -> None:
    payload = {
        "version": LOCKFILE_VERSION,
        "generated": datetime.now(timezone.utc).isoformat(),
        "hashes": hashes,
    }
    LOCKFILE.parent.mkdir(parents=True, exist_ok=True)
    LOCKFILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def pattern_hash_drift(files: list[Path], update: bool) -> dict:
    current: dict[str, str] = {rel(f): file_hash(f) for f in files}
    lock = load_lockfile()
    baseline: dict[str, str] = lock.get("hashes", {})
    added = [p for p in current if p not in baseline]
    changed = [p for p in current if p in baseline and baseline[p] != current[p]]
    removed = [p for p in baseline if p not in current]
    if update:
        write_lockfile(current)
    return {
        "baseline_at": lock.get("generated"),
        "added": added,
        "changed": changed,
        "removed": removed,
        "baseline_empty": not baseline,
        "just_written": update,
        "file_count": len(current),
    }


def render(findings: dict) -> None:
    print("=" * 60)
    print(f"  SKILLS SUPPLY-CHAIN AUDIT  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)
    urls = findings["urls"]
    status = "CLEAN" if not urls["flagged"] else "FLAG"
    print(f"[{status}] Pattern 1 - external URLs ({urls['total']} total, {len(urls['flagged'])} outside allow-list)")
    for path, url in urls["flagged"][:20]:
        print(f"         {path}  ->  {url}")
    if len(urls["flagged"]) > 20:
        print(f"         ... +{len(urls['flagged']) - 20} more")
    print()

    pipe = findings["pipe"]
    status = "CLEAN" if not pipe else "FLAG"
    print(f"[{status}] Pattern 2 - shell-pipe execution ({len(pipe)} hits)")
    for path, snippet in pipe:
        print(f"         {path}: {snippet}")
    print()

    pkgs = findings["packages"]
    status = "CLEAN" if not pkgs else "FLAG"
    print(f"[{status}] Pattern 3 - package execution ({len(pkgs)} calls)")
    for path, snippet in pkgs[:20]:
        print(f"         {path}: {snippet}")
    print()

    execs = findings["exec"]
    status = "CLEAN" if not execs else "FLAG"
    print(f"[{status}] Pattern 4 - code-exec primitives ({len(execs)} hits)")
    for path, snippet in execs[:20]:
        print(f"         {path}: {snippet}")
    print()

    obf = findings["obfuscation"]
    status = "CLEAN" if not obf else "FLAG"
    print(f"[{status}] Pattern 5 - obfuscation signals ({len(obf)} hits)")
    for path, snippet in obf[:10]:
        print(f"         {path}: {snippet}")
    print()

    drift = findings["drift"]
    if drift["baseline_empty"] and not drift.get("just_written"):
        print("[NEW]   Pattern 6 - hash drift: no lockfile yet. Run with --update-lockfile to set the baseline.")
    elif drift.get("just_written") and drift["baseline_empty"]:
        print(f"[WRITE] Pattern 6 - hash drift: baseline written for {drift['file_count']} files.")
    else:
        total_drift = len(drift["added"]) + len(drift["changed"]) + len(drift["removed"])
        status = "CLEAN" if total_drift == 0 else "DRIFT"
        print(f"[{status}] Pattern 6 - hash drift since {drift['baseline_at']}")
        for p in drift["added"]:
            print(f"         + {p}  (new)")
        for p in drift["changed"]:
            print(f"         ~ {p}  (changed)")
        for p in drift["removed"]:
            print(f"         - {p}  (removed)")
    print()

    creds = findings["creds"]
    status = "CLEAN" if not creds else "CRITICAL"
    print(f"[{status}] Pattern 7 - credential leaks ({len(creds)} hits)")
    for path, masked in creds:
        print(f"         {path}: {masked}")
    print()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--update-lockfile", action="store_true")
    parser.add_argument("--pattern", type=int, choices=range(1, 8))
    args = parser.parse_args()

    files = iter_scan_files()
    findings = {
        "urls": pattern_urls(files),
        "pipe": pattern_pipe_execution(files),
        "packages": pattern_packages(files),
        "exec": pattern_exec_primitives(files),
        "obfuscation": pattern_obfuscation(files),
        "drift": pattern_hash_drift(files, update=args.update_lockfile),
        "creds": pattern_credentials(files),
    }
    render(findings)
    return 0 if not findings["creds"] else 2


if __name__ == "__main__":
    sys.exit(main())
