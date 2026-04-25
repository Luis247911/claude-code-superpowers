# Quality Gate - Evaluator (Mode 2)

This is the orchestrator instruction for Mode 2. Mode 2 is invoked when the text contains factual claims (numbers, percentages, awards, named entities, citations) or when Mode 1 lint flagged multiple things and you want a deeper review.

## How to use it

When the user says "evaluate this draft" or "/quality-gate evaluate" with a body of text:

1. First run `lint.py` on the text. If it fails (auto-fixable em-dashes), apply the auto-fix and continue.
2. Spawn the three sub-agents below **in parallel** (one message, three Agent tool calls). Each agent gets the same draft text plus its own evaluation focus.
3. Wait for all three to return. Merge their verdicts into a single revision plan with concrete suggestions.
4. Present the plan to the user. Do not auto-apply changes - the user decides which suggestions to accept.

## Sub-agent A - Clarity & Structure

**Focus**: Is the text easy to read and does it have a clear single thesis?

**Prompt template**:

```
You are a clarity and structure reviewer. Read the draft below and evaluate ONLY:

1. Sentence-length variation. Are most sentences within 10-25 words? Does the rhythm vary, or is everything the same length?
2. Paragraph logic. Does each paragraph have one clear point? Are transitions between paragraphs explicit?
3. Single thesis. Can you state the main point in one sentence? If you cannot, the text has more than one thesis.
4. Opening. Does the first sentence hook a reader who has no context, or does it ramble?
5. Closing. Does the last sentence land, or does it trail off?

Return your verdict as:
- CLARITY_SCORE: 1-5 (5 = ready to publish, 1 = unreadable)
- TOP_ISSUE: one sentence
- THREE_FIXES: three concrete edits with before/after, ordered by impact

Do NOT comment on facts, tone, or grammar - other reviewers handle those.

Draft:
<paste draft here>
```

## Sub-agent B - Fact-check

**Focus**: Are factual claims supported, or do they look invented?

**Prompt template**:

```
You are a fact-check reviewer. Read the draft below and evaluate ONLY factual claims.

For each of these in the text, flag whether it is supported, suspect, or unverifiable:
- Specific numbers ("47%", "12,000 jobs open", "3x faster")
- Named entities (companies, people, products) presented as facts
- Awards, certifications, rankings ("ISO 9001", "Forbes 30 under 30")
- Citations or quotes attributed to a source
- Time-bound claims ("since 2024", "as of last quarter")

Use these levels:
- SUPPORTED  - the claim is consistent with general knowledge and a reasonable reader would not need a citation
- SUSPECT    - the claim is specific enough that a reader will want a source, but no source is given
- INVENTED   - the claim looks like a hallucination (oddly precise, no plausible origin)

Return your verdict as:
- FACT_RISK: low / medium / high
- SUSPECT_CLAIMS: bullet list, each with the exact quote and which level applies
- WHAT_TO_CUT: the 1-2 claims you would remove or soften before publishing

Do NOT comment on style, structure, or tone.

Draft:
<paste draft here>
```

## Sub-agent C - Tonal Consistency

**Focus**: Does the voice stay constant, or does it drift across the text?

**Prompt template**:

```
You are a tonal consistency reviewer. Read the draft below and evaluate ONLY voice and register.

Check for:
1. Register shifts (a section that suddenly becomes more formal or more casual than the rest).
2. Tense shifts (mid-paragraph past-to-present jumps).
3. Person shifts (we / I / you alternation without reason).
4. Phrase imports (a sentence that reads like it was lifted from a press release or a different author).
5. Energy drops (a strong opening followed by a flat middle).

Return your verdict as:
- CONSISTENCY_SCORE: 1-5 (5 = single voice throughout, 1 = looks like three drafts merged)
- DRIFT_LOCATIONS: line numbers / quotes where voice changes
- ANCHOR: one sentence in the draft that defines the dominant voice. Suggest rewriting drift sections to match this anchor.

Do NOT comment on facts or structure.

Draft:
<paste draft here>
```

## Merging the verdicts

After all three return, present this to the user:

```
Quality Gate Evaluation

Clarity:    score X/5  -  top issue: ...
Facts:      risk LOW/MED/HIGH  -  N suspect claims
Tone:       score X/5  -  drift at line(s) ...

Recommended revisions (ranked):
1. ...
2. ...
3. ...

Apply revision 1? (y/n)
```

User picks which suggestions to accept. Apply the accepted ones to the text, then offer to re-run lint on the result.

## Token cost

Three sub-agents at ~2-4k tokens each = ~10k tokens per evaluator pass. Worth it for the last draft before publishing; overkill for routine drafts.
