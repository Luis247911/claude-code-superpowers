---
name: quality-gate
description: Two-mode quality gate for any text the model produces in your name (LinkedIn posts, emails, cover letters, blog drafts). Mode 1 is a deterministic regex lint that flags em-dashes, AI cliches, anti-thesis patterns ("not X but Y") and bullet-point overuse. Mode 2 spawns three parallel sub-agents that evaluate the text on clarity/structure, factual claims, and tonal consistency. Triggers - "/quality-gate", "lint this text", "evaluate this draft".
---

# Quality Gate

Two modes:

## Mode 1 - lint (deterministic, fast, run always)

```
python lint.py path/to/draft.md          # JSON to stdout, exit 1 if any findings
python lint.py -                          # read from stdin
python lint.py --self-test                # built-in sample
```

Detects:

- **em-dash** (severity `error`, auto-fixable): `—` and `–` get replaced by ` - `.
- **anti-thesis patterns** (severity `warning`): "nicht X sondern Y", "weniger X mehr Y", "statt X lieber Y", "kein X eher Y" - five regex variants. Strong AI tell in German.
- **AI cliches** (severity `warning`): a list of well-worn phrases ("Es ist wichtig zu beachten", "Game-Changer", "Synergien", "ganzheitlich", "auf Augenhöhe", etc.). Tuned for German output. Easy to extend - just edit the `FLOSKELN` list at the top of `lint.py`.
- **umlaut substitution** (severity `info`): flags `fuer / ueber / koennen` etc. against a whitelist. Reasoning - German output should use real umlauts; substitution is usually a sign the model dropped to ASCII somewhere.
- **bullet-point overuse** (severity `warning`): more than 3 bullets in less than 500 words.

Output format - JSON with `findings`, `auto_fixable`, `fixed_text`. The `fixed_text` field already has the auto-fixable issues replaced; copy it back into your draft if you want the auto-fix.

## Mode 2 - evaluate (three parallel LLM sub-agents, run on demand)

See `evaluate.md` for the orchestrator instructions. Use this mode when the text contains factual claims (numbers, awards, company names, percentages, citations) or when the lint mode flags multiple things and you want a deeper look.

The three sub-agents are:

1. **Clarity & Structure** - sentence-length variation, paragraph logic, single-thesis check.
2. **Fact-check** - flags unsupported claims, numbers without source, awards/certifications without verification.
3. **Tonal Consistency** - register shifts (formal / informal mix), tense changes, perspective drift.

Each runs in parallel and returns a structured verdict. The orchestrator merges them into one revision plan.

## Why two modes

The lint catches 80% of the obvious AI tells in 50ms with no LLM call. The evaluator is heavier (3 sub-agents, ~2-4k tokens each) and is meant for the last pass before you publish.

## Pre-commit hook (optional)

`hooks/quality-gate-precommit.py` is included if you want the lint to run on every commit affecting watched directories. Configure your watched dirs via the `quality_gate_watched_dirs` array in your `.claude/settings.json` (paths relative to the project root). Without configuration the hook does nothing.

## Language

Lint is currently tuned for German output. The cliche list and anti-thesis patterns are German-specific. If you want it for English, fork and replace `FLOSKELN` with your own list - the rest of the structure works as-is.
