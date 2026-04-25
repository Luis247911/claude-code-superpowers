# File-based Memory for Claude Code

Claude Code already has an "auto memory" system - the model reads `MEMORY.md` from `~/.claude/projects/<hash>/memory/` at the start of every conversation. This directory is a **template** showing how to structure that memory so the model actually finds what it needs across sessions.

## The four memory types

Use whichever fits. Don't force everything into one shape.

| Type | What it captures | When to write |
|------|------------------|---------------|
| `user` | who you are, what you do, how you prefer to work | first time the model learns something durable about you |
| `feedback` | rules and preferences you've corrected the model on, OR validated approaches it took correctly | every correction; also every quiet "yes that was right" |
| `project` | active work, deadlines, decisions, why a path was chosen | when motivation or constraint changes |
| `reference` | pointers to external systems (Linear project, Slack channel, dashboard URL) | when a new external surface becomes load-bearing |

## How to write a memory file

Each memory is its own `.md` file with YAML frontmatter:

```markdown
---
name: short title
description: one line that explains when this memory is relevant in future conversations
type: user | feedback | project | reference
---

The body. For feedback / project entries, structure as:

The rule or fact, stated up front.

**Why:** the reason — often a past incident or constraint
**How to apply:** when and where this kicks in
```

Then add a single-line pointer in `MEMORY.md`:

```markdown
- [Title](filename.md) — one-line hook
```

`MEMORY.md` is loaded into every conversation; lines after 200 get truncated, so keep it tight. The individual memory files are loaded on demand when the description matches.

## What NOT to put in memory

Memory is for things that are not derivable from the current state of the codebase or git log. Skip:

- Code patterns / conventions / architecture - the code already shows them.
- Recent changes / who-changed-what - `git log` is authoritative.
- Bug fix recipes - the fix lives in the code; the commit message has the why.
- Anything in CLAUDE.md.
- Ephemeral session state.

## What this directory contains

- `MEMORY.template.md` - the index template; copy to your real memory folder.
- `examples/` - four small examples, one of each type, all generic / non-personal. Use them as a shape reference, not as content.

## Where the real files live

On macOS / Linux:

```
~/.claude/projects/<project-hash>/memory/
```

On Windows:

```
C:\Users\<you>\.claude\projects\<project-hash>\memory\
```

`<project-hash>` is your absolute project path with `:` removed and `\` / `/` replaced with `-`. Claude Code creates this directory automatically the first time it stores something for that project.
