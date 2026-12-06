# Earlier editorial routing instructions

These excerpts preserve the previous wording for historical comparison. Apply the current skill and its active references when reviewing a draft.

Source revision: `1fb510d333c7a6cdf22e5820103c255babf1fbe1` in `synthesisengineering/synthesis-skills`.

## skills/synthesis-writing-pitfalls/SKILL.md · lines 3–3

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
description: "Catch human bad-writing habits: humble-bragging, throat-clearing, hedging, clichés, register slips. Use when reviewing or editing prose."
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 8–8

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
  version: 2.1.0
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 17–17

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
Universal bad-writing patterns that human authors and editors fall into, independent of AI. This skill is the human-source counterpart to `synthesis-content-quality` (which catches AI-generation patterns) and the negative complement to `synthesis-writing-craft` (which carries positive principles).
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 25–27

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
5. **Keep the two root causes apart.** Human-source patterns are fixed here; AI-generation patterns go to `synthesis-content-quality`. Merging them obscures both fixes.
6. **One high-confidence indicator means a craft failure** whoever wrote it; three or more medium ones warrant revision, five or more substantial revision.
7. **Read the families, not just the hits**: a cluster names the underlying problem more clearly than any single indicator.
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 34–35

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
- [references/background.md](references/background.md): why this is a separate skill, the core philosophy, how it differs from AI-pattern detection, related skills. Read it when choosing between this skill and its siblings.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 1.1.0 text now lives, and what 2.1.0 added.
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 44–44

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
- Performing editorial review when AI involvement is unlikely or irrelevant
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 105–105

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
If any are present, the prose almost certainly has a craft failure regardless of who wrote it.
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 109–112

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
### Step 2: Count Medium-Confidence Indicators

- 3 or more present: revision warranted
- 5 or more present: substantial revision warranted
~~~~

## skills/synthesis-writing-pitfalls/SKILL.md · lines 116–121

Source file SHA-256: `aff0c33bf2dbb28af123e51072a98825616c7a58fae770867078497454a98029`.

~~~~text
- Multiple cringe-family patterns: the writer is performing credibility instead of demonstrating it
- Multiple throat-clearing patterns: the writer has not yet figured out what they are saying
- Multiple caveat-overload patterns: the writer does not believe their own claims
- Multiple reader-relationship missteps: the writer has not figured out who the reader is

The family pattern often points to the underlying problem more clearly than any single indicator.
~~~~

## skills/synthesis-writing-pitfalls/references/background.md · lines 3–12

Source file SHA-256: `34ff8a9853069a614ce7da56b5cccf2332e28ec36f06d283b417553be2630782`.

~~~~text
Why this skill stands apart from AI-pattern detection, the philosophy under every fix, and the sibling skills.

## Why This Is a Separate Skill

Bad writing has two distinct root-cause classes that need different detection and different fixes:

- **AI-generation patterns** (covered by `synthesis-content-quality`): statistical regression to the mean, training-data bias, optimization for blandness. Fix is to inject specificity, voice, and expertise.
- **Human-source patterns** (covered HERE): social and psychological insecurity, defensive posturing, performance of credibility, laziness, lack of confident voice. Fix is to remove defensiveness, trust the reader, and state the substance plainly.

These overlap in surface symptoms (a humble-brag from a human reads similar to a sycophantic phrase from an AI), but the root cause and the fix differ. Treating them as one category obscures both.
~~~~

## skills/synthesis-writing-pitfalls/references/background.md · lines 20–22

Source file SHA-256: `34ff8a9853069a614ce7da56b5cccf2332e28ec36f06d283b417553be2630782`.

~~~~text
## Distinct from AI-Pattern Detection

This skill catches HUMAN-SOURCE failures. For AI-generation patterns (saturated vocabulary clustering, exhausted metaphors as structural filler, the concierge tone, hyperbolic subheadings, the rule of three, mechanical transitions, etc.), use [`synthesis-content-quality`](../../synthesis-content-quality/SKILL.md). The two skills together cover the bad-writing landscape from both root-cause directions.
~~~~

## skills/synthesis-writing-pitfalls/references/background.md · lines 30–30

Source file SHA-256: `34ff8a9853069a614ce7da56b5cccf2332e28ec36f06d283b417553be2630782`.

~~~~text
- [`synthesis-content-quality`](../../synthesis-content-quality/SKILL.md) — AI-generation patterns and AI-slop detection
~~~~

## skills/synthesis-writing-pitfalls/references/catalog.md · lines 67–67

Source file SHA-256: `2312a41a9c2c1f6ec6cbfc3a0b4e1d37da7259a471b0ce61bbe8ee9472a3c02c`.

~~~~text
This is distinct from the AI-typical "exhausted metaphor" pattern (covered in `synthesis-content-quality` v4.0 as A3-BT-002) — that pattern catches mechanical recombination of training-set phrases like "navigating the complex landscape of." Human cliché reliance is laziness; AI exhausted metaphor is statistical artifact. Different root causes; both pollute prose.
~~~~

## skills/synthesis-writing-pitfalls/references/catalog.md · lines 73–75

Source file SHA-256: `2312a41a9c2c1f6ec6cbfc3a0b4e1d37da7259a471b0ce61bbe8ee9472a3c02c`.

~~~~text
**Article register in a social media post** is the dominant modern variant of this pitfall, and its symptoms are now common enough to be cataloged separately. They include: third-person narration of first-person experience ("the site" / "the audit" / "the fix" where it should be "my site" / "my audit" / "my fix"); formal severity labels imported from source material (CRITICAL / HIGH / MEDIUM in a conversational post); essay structure markers ("first", "second", "the principle", "the takeaway", "in summary"); no first-person pronouns in posts about the author's own work; no closing engagement; sentences over 25 words without compression; over-smoothed prose with no rhythmic variation. The same writer's voice should sound different in articles vs social posts — same person, different mode. See [`synthesis-content-quality`](../../synthesis-content-quality/SKILL.md) criteria 38-41 for the AI-detectable variants and [`synthesis-content-distribution`](../../synthesis-content-distribution/SKILL.md) "Social register vs article register" for the rationale and the expectation gap that drives the failure.

The current canonical social-register locators are A3-SR-001 through A3-SR-005. The older criteria 38-41 wording above remains as a historical locator for readers of earlier versions.
~~~~

## skills/synthesis-writing-pitfalls/references/detailed-pitfalls.md · lines 320–320

Source file SHA-256: `5fe62e29c16070be61be2f999f6c9007e99eb29653260da857be7ac5aa7e921c`.

~~~~text
- "Game-changer" (also flagged in `synthesis-content-quality` for AI use)
~~~~

## skills/synthesis-writing-pitfalls/references/detailed-pitfalls.md · lines 331–331

Source file SHA-256: `5fe62e29c16070be61be2f999f6c9007e99eb29653260da857be7ac5aa7e921c`.

~~~~text
**Distinct from A3-BT-002 in `synthesis-content-quality` v4.0:** AI-typical exhausted metaphors ("navigating the complex landscape of," "viewed through the lens of") are statistical artifacts of training data — the model recombined common phrasings. Human cliché reliance is laziness — the writer reached for the familiar phrase. Both produce dead prose; the root cause and detection signature differ. A human writer using "circle back" is being lazy; an AI producing "navigating the complex landscape of regulatory change" is producing a training-set artifact.
~~~~
