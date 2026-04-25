# Multi-Agent Batch Orchestration

A small pattern that delivers an outsized speedup for the right kind of task.

## When to use it

When you have **N independent jobs** that the model needs to run inside a single skill or workflow, and:

- Each job can complete without knowing about the others.
- Aggregating the results is trivial (concatenate, dedupe, rank).
- Running them sequentially would take more than ~10 seconds.

Examples:

- Researching three companies for a sales email batch.
- Drafting five different opener variants for a single post.
- Auditing four directories for a security check.
- Generating a content idea per topic across ten topics.

## When NOT to use it

- The jobs depend on each other (job 2 needs job 1's output).
- The aggregation is non-trivial (you need to negotiate conflicts between sub-agents).
- Sequential is fast enough.
- You have only one or two jobs (the orchestration overhead exceeds the saving).

## The pattern

In Claude Code, send **one message** that contains multiple `Agent` tool calls. The harness fires them in parallel. You then read all their results in your next turn.

Pseudocode for the orchestrator:

```
# WRONG (sequential, slow):
result1 = Agent(prompt="research company A")
result2 = Agent(prompt="research company B")
result3 = Agent(prompt="research company C")
# Each waits for the previous to finish.

# RIGHT (parallel, fast):
[result1, result2, result3] = parallel(
    Agent(prompt="research company A"),
    Agent(prompt="research company B"),
    Agent(prompt="research company C"),
)
```

In Claude Code this is the difference between three separate assistant turns each containing one Agent call, versus one assistant turn containing three Agent tool-use blocks. The harness handles the parallelism for you.

## Sub-agent prompt template

Each parallel sub-agent should:

1. Get a self-contained prompt - it does not see the conversation context.
2. Have a single, narrow focus.
3. Return a structured output (a small JSON object or a markdown section with predictable headers) so the orchestrator can merge results without re-reading prose.

Example sub-agent prompt skeleton:

```
You are researching <one specific thing>.

Goal: <one sentence>
Sources to check: <explicit list>
Return format:
- finding_1: ...
- finding_2: ...
- confidence: low / medium / high

Constraint: do not return anything outside this format.
```

## Aggregation

The orchestrator's job after all sub-agents return:

1. Validate each result (did it return the expected shape? if not, retry that one alone).
2. Dedupe (two sub-agents may have surfaced the same fact).
3. Rank or merge (concatenate with section headers, or pick the top N).
4. Surface to the user.

## Failure handling

If one of the parallel sub-agents fails:

- The other results are still valid - do not throw them away.
- Re-spawn the failed sub-agent with the same prompt; if it fails twice, surface the gap to the user with `[REDACTED - sub-agent failed for <X>, fall back to manual]`.

## Limits

- Don't exceed 4-5 parallel sub-agents per orchestrator turn. Beyond that the harness throughput levels off and aggregation gets harder.
- Watch token cost: 5 parallel sub-agents at 3k tokens each is 15k tokens per orchestrator step. Reasonable for a one-off research task; expensive if it runs hourly.

## Demo prompt

Try this in any Claude Code session to see the pattern at work:

```
Spawn three Explore sub-agents in parallel. Each one searches the project for one specific thing:
- Sub-agent 1: every TODO comment in the codebase.
- Sub-agent 2: every file modified in the last 7 days.
- Sub-agent 3: every test file that imports a deprecated module.

When all three return, merge the results into one prioritised punch list under 200 words.
```

A model that follows the pattern will send one message with three Agent tool-use blocks. A model that doesn't will run them sequentially and take 3x longer. Use this as your sanity check.
