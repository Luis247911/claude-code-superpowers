#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quality-gate lint.py

Deterministic regex lint for German text. Stdlib-only.
Reads input from a file (argv[1]) or stdin ("-"). Emits JSON to stdout.

Exit 0 = no findings, exit 1 = findings (shell-pipeable).

Checks:
- em-dash / en-dash       (severity: error, auto-fixable)
- anti-thesis patterns    (severity: warning)
- AI cliches              (severity: warning)
- umlaut substitution     (severity: info)
- bullet-point overuse    (severity: warning)
"""
from __future__ import annotations

import json
import re
import sys


EM_DASH_RE = re.compile(r"[—–]")

ANTITHESE_PATTERNS = [
    (re.compile(r"\bnicht\s+\S+\s*,?\s+sondern\s+\S+", re.IGNORECASE), "nicht-x-sondern-y"),
    (re.compile(r"\bnicht\s+nur\s+\S+\s*,?\s+sondern\s+auch\s+\S+", re.IGNORECASE), "nicht-x-sondern-y"),
    (re.compile(r"\bweniger\s+\S+\s*,?\s+mehr\s+\S+", re.IGNORECASE), "nicht-x-sondern-y"),
    (re.compile(r"\bstatt\s+\S+\s+lieber\s+\S+", re.IGNORECASE), "nicht-x-sondern-y"),
    (re.compile(r"\bkein\s+\S+\s*,?\s+eher\s+\S+", re.IGNORECASE), "nicht-x-sondern-y"),
]

FLOSKELN = [
    "Es ist wichtig zu beachten",
    "Es sei erwaehnt",
    "Es sei erwähnt",
    "Zusammenfassend",
    "Abschliessend",
    "Abschließend",
    "Letztendlich",
    "Game-Changer",
    "Game Changer",
    "nahtlos",
    "revolutionaer",
    "revolutionär",
    "revolutioniert",
    "auf Augenhoehe",
    "auf Augenhöhe",
    "auf hoechstem Niveau",
    "auf höchstem Niveau",
    "state of the art",
    "state-of-the-art",
    "Mehrwert schaffen",
    "Synergien",
    "ganzheitlich",
    "in diesem Kontext",
    "in der heutigen Zeit",
    "es ist wichtig",
    "es geht darum",
    "letzten Endes",
    "im Endeffekt",
    "am Ende des Tages",
]

UMLAUT_WHITELIST = {
    "fuer", "ueber", "koennen", "muessen", "hoeren", "waehlen",
    "moeglichkeit", "moeglich", "groesse", "grosse", "strasse",
    "naechst", "naechste", "waere", "haette", "koennte",
    "muessten", "duerfen", "moechten", "haeufig",
}

BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+\.)\s+", re.MULTILINE)


def _line_col(text: str, idx: int) -> tuple[int, int]:
    prefix = text[:idx]
    line = prefix.count("\n") + 1
    last_nl = prefix.rfind("\n")
    col = idx - last_nl if last_nl >= 0 else idx + 1
    return line, col


def find_em_dashes(text: str) -> list[dict]:
    out = []
    for m in EM_DASH_RE.finditer(text):
        line, col = _line_col(text, m.start())
        out.append({
            "line": line, "col": col,
            "type": "em-dash", "severity": "error",
            "match": m.group(0), "suggested_fix": " - ",
        })
    return out


def find_antithese(text: str) -> list[dict]:
    out = []
    for pattern, typ in ANTITHESE_PATTERNS:
        for m in pattern.finditer(text):
            line, col = _line_col(text, m.start())
            out.append({
                "line": line, "col": col,
                "type": typ, "severity": "warning",
                "match": m.group(0), "suggested_fix": "",
            })
    return out


def find_floskeln(text: str) -> list[dict]:
    out = []
    low = text.lower()
    for phrase in FLOSKELN:
        p_low = phrase.lower()
        start = 0
        while True:
            idx = low.find(p_low, start)
            if idx < 0:
                break
            line, col = _line_col(text, idx)
            out.append({
                "line": line, "col": col,
                "type": "floskel", "severity": "warning",
                "match": text[idx:idx + len(phrase)],
                "suggested_fix": "",
            })
            start = idx + len(p_low)
    return out


def find_umlaut_ersatz(text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"\b[A-Za-zÄÖÜäöüß]+\b", text):
        word = m.group(0)
        if word.lower() in UMLAUT_WHITELIST:
            line, col = _line_col(text, m.start())
            out.append({
                "line": line, "col": col,
                "type": "umlaut-ersatz", "severity": "info",
                "match": word, "suggested_fix": "",
            })
    return out


def find_listen_verlieb(text: str) -> list[dict]:
    bullets = BULLET_RE.findall(text)
    words = re.findall(r"\b\w+\b", text)
    if len(bullets) > 3 and len(words) < 500:
        return [{
            "line": 1, "col": 1,
            "type": "listen-verlieb", "severity": "warning",
            "match": f"{len(bullets)} bullets in {len(words)} words",
            "suggested_fix": "",
        }]
    return []


def lint(text: str) -> dict:
    findings = []
    findings.extend(find_em_dashes(text))
    findings.extend(find_antithese(text))
    findings.extend(find_floskeln(text))
    findings.extend(find_umlaut_ersatz(text))
    findings.extend(find_listen_verlieb(text))
    findings.sort(key=lambda f: (f["line"], f["col"]))
    non_em = [f for f in findings if f["type"] != "em-dash"]
    auto_fixable = len(findings) > 0 and len(non_em) == 0
    fixed_text = EM_DASH_RE.sub(" - ", text)
    return {"findings": findings, "auto_fixable": auto_fixable, "fixed_text": fixed_text}


def _self_test() -> int:
    sample = (
        "Das ist ein Test — mit Em-Dash.\n"
        "Es ist wichtig zu beachten, dass wir Synergien brauchen.\n"
        "Ich bin nicht muede, sondern wach.\n"
        "Fuer mich ist das klar.\n"
        "- Punkt eins\n- Punkt zwei\n- Punkt drei\n- Punkt vier\n"
    )
    result = lint(sample)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["findings"] else 0


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
        sys.exit(_self_test())
    if len(sys.argv) < 2:
        print("usage: lint.py <file|-> | --self-test", file=sys.stderr)
        sys.exit(2)
    path = sys.argv[1]
    text = sys.stdin.read() if path == "-" else open(path, "r", encoding="utf-8").read()
    result = lint(text)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(1 if result["findings"] else 0)


if __name__ == "__main__":
    main()
