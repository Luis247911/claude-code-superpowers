---
name: skills-supply-chain-audit
description: Read-only security scanner for your Claude Code skills. Lists external URLs, shell-pipe execution patterns (curl | sh), package-runner invocations (npx, uvx, pipx), code-exec primitives (eval/exec/subprocess shell=True), obfuscation signals (long base64 / hex blobs), credential leaks, and hash-drift against a per-project lockfile. Useful when you import third-party skills, install plugins, or use a learning system that auto-generates skills. Triggers - "supply chain audit", "audit my skills", "what changed in my skills", "/skills-supply-chain-audit".
---

# Skills Supply-Chain Audit

A read-only scanner for your Claude Code skill directories. Designed to catch things like:

- A learned-skill mechanism that quietly added a new file with `eval()` on remote content.
- A plugin that pipes shell commands from a server into `bash`.
- A credential left in a SKILL.md by mistake (`sk-...`, `ghp_...`, `AKIA...`).
- Files that changed since your last lockfile snapshot (hash drift).

## Run

```
python scripts/audit.py                    # all 7 patterns
python scripts/audit.py --pattern 1        # just one
python scripts/audit.py --update-lockfile  # refresh the hash baseline
```

Patterns: 1 URLs / 2 shell-pipe-exec / 3 package runners / 4 exec primitives / 5 obfuscation / 6 hash drift / 7 credentials.

## Configuration

| Variable | Default | What it controls |
|----------|---------|------------------|
| `CLAUDE_AUDIT_PROJECT_ROOT` | current working directory | Where your project lives |

The lockfile is stored at `<project>/.claude/skills-audit-lockfile.json` (per-project, not global).

The URL allow-list is loaded from `~/.claude/supply-chain-allow-list.json` if it exists. Use `allow-list.example.json` in this directory as a starting point. Hosts in your file are merged with a small built-in default set (github.com, anthropic.com, pypi.org, etc.).

## Exit codes

- `0` — no credential leaks
- `2` — at least one credential leak (CRITICAL)

Other findings (URLs outside the allow-list, drift, exec primitives) are reported but do not change the exit code; review them by hand.

## What "drift" means

The first time you run with `--update-lockfile`, the script SHA-256-hashes every scanned file and stores the result. On subsequent runs it reports added / changed / removed files. Use this to spot any file that mutated outside your conscious editing.

## Read-only guarantee

No writes (except the lockfile when you pass `--update-lockfile`), no network calls, no shell-out except a controlled `subprocess.run` inside doctor.py - this script does none of that.
