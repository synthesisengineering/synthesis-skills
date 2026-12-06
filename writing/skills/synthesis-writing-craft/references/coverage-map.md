# Coverage maps: writing craft

Read when checking where a rule of an earlier text lives now (ruling D8). Newest first: 2.1.0 to 2.2.0, the rewrite
to the repository's standard (`docs/skill-writing.md`), then the 1.1.1 to 2.0.0 map with its 2.1.0 addition, kept word
for word one heading level down.

Contents:
- 2.1.0 to 2.2.0: SKILL.md; where each binding rule comes from; where the binding rules state the moved sections;
  references/background.md and references/principles.md; files unchanged
- 1.1.1 to 2.0.0: existing reference files, the lines the coverage check reports, the 1.1.1 frontmatter, the 1.1.1
  lines with old link paths; 2.1.0: binding rules 11 and 12; the full description

## 2.1.0 to 2.2.0: the rewrite to the D8 standard

Every rule and requirement of the 2.1.0 SKILL.md, in its order, and where it lives in 2.2.0. **Kept**: the same
words in the same file. **Moved**: the same words in another file. **Reworded**: the same rule in new words, with the
old words in [preserved.md](preserved.md). **Merged**: two passages that said the same thing, now said once.
**Added**: a new sentence, with its source. Nothing was dropped. Binding rules keep their numbers, which the skill's
evaluation cases and six other skills cite: content quality (rule 12), writing pitfalls (rule 8), article writing
(rule 15), article refresh (rule 9), concise messaging (rule 8) and reader briefing (its first-use read) all send a
revision to rule 11.

### SKILL.md

| 2.1.0 | 2.2.0 | How |
|---|---|---|
| Frontmatter: name, description, license, `depends_on`, author, format, source, category | Frontmatter | Kept. The description is unchanged: it already leads with the key use case, and the evaluation harness cannot test a new one (W1) |
| Frontmatter `version: "2.1.0"` | `version: "2.2.0"` | Bumped: a minor version, since every binding rule keeps its number and meaning and the skill has no scripts. No script prints the skill's version and the skill keeps no release notes, so this map and preserved.md are the record of the change |
| Title | Title | Kept |
| Opening paragraph, first sentence | Opening paragraph | Kept word for word |
| Opening paragraph, second sentence: "The skill is the operational shorthand; the books on the recommended-reading list are where the depth lives." | references/background.md, About this skill | Merged: "The reading list is the actual source of depth; this skill is the operational TLDR" says it, and background stays out of SKILL.md (W19) |
| The line above rule 1, first sentence: "For any agent working on someone's prose." | Opening paragraph | Merged: the opening paragraph names the same scope, an AI agent drafting, editing or reviewing prose on a writer's behalf |
| The line above rule 1, the rest: where each rule comes from | This map, "Where each binding rule comes from" | Reworded as a table: a record, not an instruction (format rule 21) |
| (none) | The line above rule 1: the writer's own instructions and later edits govern where they apply, as part of the source (rule 11); the rules settle the rest and hold against a request for a fact the source lacks; say which rule applies and why, then do what it allows | Added (W8, format rule 11), from revision-fidelity.md's "What the source is" ("every later instruction or correction from the author"; "cuts the author made on purpose, are part of the source"), its "When a passage needs a fact the source lacks, ask the author for it", and rule 11's "Never fill a gap by guessing" |
| Rule 1: name the problem a change solves; if it does not improve truth, clarity, structure, register or rhythm, keep the original | Rule 1 | Reworded, with a fix for an evaluation finding (W5, W10): the head kept; the scope, before changing someone's prose (principles.md: "Before revising sound prose"); "each change"; every 2.1.0 clause kept; the stop, when nothing in a passage needs changing, say so and leave it as written; the reason, from revision-fidelity.md (a change can lose what the author meant). See preserved.md, "What the evaluation found, and the fixes" |
| Rule 2: keep who acted, what changed and why; a smoother generalization is less accurate even when it sounds polished | Rule 2 | Reworded (W5): the head kept; the scope, when editing, summarizing or condensing (principles.md's "When editing or summarizing", with rule 11's condensation); "why the change produced the result" from principles.md; the reason kept |
| Rule 3: keep the names, quantities, constraints, sequence and exceptions that make a claim true; compression removes repetition, not evidence | Rule 3 | Reworded (W5): the head and both clauses kept; the scope, when shortening or reshaping source material, and the reason, that without the detail the account reads like a generic version of itself, from principles.md's "Preserve decisive detail" |
| Rule 4: keep deliberate fragments, changes of pace and characteristic diction unless a specific defect requires intervention | Rule 4 | Reworded (W2, W5): the head and every clause kept; "unevenness that carries emphasis" and "rather than normalizing every sentence toward the editor's cadence" from principles.md; the reason from autopilot-writing-quality.md, word for word |
| Rule 5: the oldest rule in the craft; adverbs and adjectives propping up weak words go first | Rule 5 | Reworded, with a fix for an evaluation finding (W5, W12): the head kept; the scope, when drafting or revising; the adverbs and adjectives first, strengthening the word beneath, then filler and restatement (principles.md: "Cut adjectives and adverbs first", "Cut sentences that say what was already said"); where it stops, a word that carries meaning or rhythm has earned its place (rule 1); the reason from principles.md ("crutches for weak nouns and verbs"). "The oldest rule in the craft" merged into principles.md's "This is the oldest rule in writing craft" |
| Rule 6: a specific example beats a general claim; it is the closest thing to a craft principle that always works | Rule 6 | Reworded, with a fix for an evaluation finding (W5, W15): the head kept; the action, replace a general claim with a specific example, name or figure; "the closest thing to a craft principle that always works" kept; the near-miss, specifics from the source or the writer, never a plausible guess, with its reason, from revision-fidelity.md's "Restore from the source, never from a guess" |
| Rule 7: never force a fixed number of sections, bullets, examples or takeaways onto material shaped otherwise | Rule 7 | Reworded, with a fix for an evaluation finding (W5, W10): the head and the 2.1.0 sentence kept; the scope, when formatting or organizing a piece; a short piece may need no headings, a long analysis several (principles.md); the reason from principles.md ("The writer needs an outline; the reader should not feel the outline") |
| Rule 8: write in the register of where the piece will appear (article, social post, email, speech) and test it by reading aloud; article voice in a social post reads as AI-generated even when a human wrote it | Rule 8 | Reworded (W2): the head, the reading-aloud test and the last sentence kept; the four registers named with what each needs, from principles.md's "Voice across registers" |
| Rule 9: most writing problems improve when the writer trusts the reader more | Rule 9 | Reworded (W5): the head and the sentence kept; the action, say a thing once and let the reader follow without being walked through every step or having nuance underlined, and the reason, from principles.md ("Trust the reader"; "Cut sentences that say what was already said") |
| Rule 10: in autonomous review, reject only for a stated requirement violation or concrete reader harm, with exact evidence, and label taste separately; a reviewer who polishes away sound prose has failed | Rule 10 | Reworded (W2, W5): the head kept, now the whole bold sentence; the scope, reviewing prose without the writer present; exact evidence, quoted, and taste labeled separately as optional, kept; what to accept, from autopilot-writing-quality.md word for word; the last sentence kept |
| Rule 11: check a revision against its source | Rule 11 | Kept word for word, with one sentence added (W2, W7): "A revision that changes only spelling, punctuation or formatting says so instead", from revision-fidelity.md's "The survival map, and the reader test", so the rule says itself when the survival map is owed |
| Rule 12: introduce what this reader has not seen, where it first matters | Rule 12 | Kept word for word |
| Contents: the principles.md line | Contents | Reworded: ", then the quick-reference list" added for the section the file now holds; its "Read it" sentence kept |
| Contents: the revision-fidelity.md, autopilot-writing-quality.md and recommended-reading.md lines | Contents | Kept word for word |
| Contents: the background.md line, "what this skill is, the recommended-reading list, related skills" | Contents | Reworded for the sections the file now holds; its "Read it" sentence kept |
| Contents: the coverage-map.md line | Contents: the records line | Reworded and merged with a new preserved.md line: where each part of 2.1.0 and of 1.1.1 lives now, and the 2.1.0 SKILL.md word for word, read only to review a rewrite |
| Contents: "When to Use, What This Skill Is NOT, Quick-Reference Principles, Working with the Sibling Skills: below." | (none) | Merged: the sections it pointed to moved, and the background.md and principles.md lines name them |
| When to Use This Skill, whole | references/background.md, after About this skill | Moved word for word |
| What This Skill Is NOT, whole | references/background.md, after When to Use This Skill | Moved word for word |
| Quick-Reference Principles, whole | references/principles.md, its last section | Moved word for word |
| Working with the Sibling Skills, whole | references/background.md, before Related Skills | Moved word for word, its three links one folder deeper (`references/autopilot-writing-quality.md` to `autopilot-writing-quality.md`, `../synthesis-x/SKILL.md` to `../../synthesis-x/SKILL.md`). With every binding rule complete on its own, SKILL.md would have run past the room W19 leaves under 8,000 bytes, and format rule 3 moves whole passages rather than condensing them |

### Where each binding rule comes from

The 2.1.0 line above rule 1 said this; it is a record, so it lives here.

| Rule | Source |
|---|---|
| 1 to 7, 9 | The principles of references/principles.md, named as there |
| 8 | principles.md's section on voice across registers |
| 10 | The writing outcome review, references/autopilot-writing-quality.md |
| 11 | The source check, references/revision-fidelity.md |
| 12 | synthesis-reader-briefing's first-use read (its binding rule 6) |

### Where the binding rules state the moved sections

| Moved passage | Stated in SKILL.md by |
|---|---|
| Working with the Sibling Skills, its first paragraph (apply the writing outcome review; positive controls, reader harm against taste, false rejections) | Rule 10; Contents' autopilot-writing-quality.md line |
| Working with the Sibling Skills, the rest (the pair with writing pitfalls and content quality) | Contents' background.md line |
| Quick-Reference Principles, items 1, 3, 4, 7, 8 and 9 | Rules 5, 6, 5, 9, 2 and 3, and 1 |
| Quick-Reference Principles, item 6 (read aloud) | Rule 8's test |
| Quick-Reference Principles, items 2 and 5 (the lede, sentence length) | principles.md, "The lede earns the rest" and "Vary sentence length deliberately"; Contents' principles.md line |
| When to Use This Skill, What This Skill Is NOT | The opening paragraph (an AI agent working on a writer's behalf); Contents' background.md line |

### references/background.md and references/principles.md

| 2.1.0 | 2.2.0 | How |
|---|---|---|
| (none) | background.md: When to Use This Skill, What This Skill Is NOT, Working with the Sibling Skills | Moved word for word from SKILL.md (above); every other line of the file kept |
| (none) | principles.md: Quick-Reference Principles, and its line in the file's contents list | Moved word for word from SKILL.md (above); the contents line added (format rule 3); every other line of the file kept |

### Files unchanged

references/revision-fidelity.md, references/autopilot-writing-quality.md, references/recommended-reading.md
(synthesis-content-quality's `tests/test_no_removals.py` holds its lines in their order) and `agents/openai.yaml`. In
this file, the earlier maps below are kept word for word one heading level down.

## Coverage map: writing craft 1.1.1 to 2.0.0

Every part of the 1.1.1 SKILL.md and where it lives now. Nothing was removed. All 35 bold principles keep their exact wording, now in references/principles.md.

| 1.1.1 section | Now |
|---|---|
| Frontmatter description | Reworded to under 300 characters; keeps the skill's scope (AI agents working on a writer's behalf, positive principles, sentence to revision) and its pairing with synthesis-content-quality and synthesis-writing-pitfalls |
| Frontmatter `depends_on: []`, `author`, `source_repo`, `source_type` | Kept: the modular installer (synthesis-onboarding `modular.py`) needs the explicit dependency list, its test edits the literal `depends_on: []` in this file, and the `source.skill-contract` check in synthesis-agent-conformance needs all four |
| Title | SKILL.md (verbatim) |
| About this skill | references/background.md (verbatim); a two-sentence summary opens SKILL.md |
| When to Use This Skill | SKILL.md (verbatim) |
| What This Skill Is NOT | SKILL.md (verbatim) |
| Recommended Reading (where the depth lives) | references/background.md (verbatim apart from one link path) |
| The Craft Tradition | references/principles.md (verbatim) |
| Principles by Craft Level: sentence-level craft, paragraph and pacing, voice and honesty, voice across registers, structure, process and discipline, revision and self-editing | references/principles.md (verbatim apart from two link paths); binding rules 1 to 9 distill the principles that apply every time |
| Quick-Reference Principles | SKILL.md (verbatim) |
| Working with the Sibling Skills | SKILL.md (verbatim); binding rule 10 distills the writing outcome review it points to |
| Related Skills | references/background.md (verbatim apart from link paths) |
| Closing lines ("Part of the synthesis writing craft..." and the bibliography pointer) | references/background.md (verbatim apart from one link path) |

### Existing reference files

autopilot-writing-quality.md and recommended-reading.md are unchanged. Both are under 150 lines, so neither needs a contents list. The autopilot domain controller loads autopilot-writing-quality.md by path.

### Lines the coverage check reports, and why

Nine lines of the 1.1.1 SKILL.md are not carried over verbatim in the live text; `v5-skill-coverage-check.py` reported them until the record block at the end of this map quoted them. Each is text moved from SKILL.md into references/ with its wording unchanged and only a relative link adjusted, because a link written for SKILL.md breaks one directory down (`references/x.md` became `x.md`, `../synthesis-x/SKILL.md` became `../../synthesis-x/SKILL.md`):

- Recommended Reading: "For more on each book and how to choose where to start, see [`references/recommended-reading.md`]..."
- Voice across registers: "For pattern-detection of register failures, see [`synthesis-writing-pitfalls`]..."
- Related Skills: all six bullets (writing-pitfalls, content-quality, article-writing, article-refresh, reader-briefing, concise-messaging)
- Closing: "This skill draws on the writing-craft tradition. For the working bibliography and recommended reading, see..."

### The 1.1.1 frontmatter

Kept whole, so the old description and keys stay on record.

```yaml
---
name: synthesis-writing-craft
description: >
  Positive writing principles synthesized from the centuries-old writing-craft tradition.
  Covers sentence-level craft, paragraph and pacing, voice and honesty, structure (openings
  and closings), process and discipline, and revision. Intended as an operating guide for AI
  agents working on a writer's behalf — not teaching material for human writers, not a substitute
  for the canonical books on the recommended-reading list. Use alongside synthesis-content-quality
  (AI-pattern detection) and synthesis-writing-pitfalls (human-source pattern detection).
license: CC0-1.0
depends_on: []
metadata:
  author: Rajiv Pant
  version: "1.1.1"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
---
```

### The 1.1.1 lines with old link paths

The nine lines listed above exactly as 1.1.1 had them, so synthesis-content-quality's no-removals test can match each one. The links here are written for SKILL.md's folder and are kept only as a record.

```markdown
For more on each book and how to choose where to start, see [`references/recommended-reading.md`](references/recommended-reading.md).
For pattern-detection of register failures, see [`synthesis-writing-pitfalls`](../synthesis-writing-pitfalls/SKILL.md) criterion 22 and [`synthesis-content-quality`](../synthesis-content-quality/SKILL.md) v4.0 social-register criteria A3-SR-001 through A3-SR-005.
- [`synthesis-writing-pitfalls`](../synthesis-writing-pitfalls/SKILL.md) — Human-source bad-writing patterns
- [`synthesis-content-quality`](../synthesis-content-quality/SKILL.md) — AI-generation patterns
- [`synthesis-article-writing`](../synthesis-article-writing/SKILL.md) — End-to-end article workflow
- [`synthesis-article-refresh`](../synthesis-article-refresh/SKILL.md) — Revising older articles
- [`synthesis-reader-briefing`](../synthesis-reader-briefing/SKILL.md) — Pre-writing audience analysis
- [`synthesis-concise-messaging`](../synthesis-concise-messaging/SKILL.md) — Brevity-focused messaging methodology
This skill draws on the writing-craft tradition. For the working bibliography and recommended reading, see [`references/recommended-reading.md`](references/recommended-reading.md). The skill is intended for AI agents assisting writers; humans should read the original works.
```

### 2.1.0: binding rules 11 and 12 (2026-12-01)

Added, nothing removed: binding rule 11 (check a revision against its source, the original or last approved text, the
cumulative changes and later instructions, with a first draft checked against the author's brief before it becomes the
baseline) and its method and five worked cases in the new references/revision-fidelity.md; and binding rule 12
(introduce what this reader has not seen, where it first matters), which points to synthesis-reader-briefing's binding
rule 6 for the method. Contents lists the new file. No script prints the skill's version and the skill keeps no
release notes, so this section is the record of the change.

Two lines changed so they stay true; their 2.0.0 text, word for word:

```markdown
For any agent working on someone's prose. Rules 1 to 7 and 9 are principles from references/principles.md, named as there; rule 8 condenses its section on voice across registers, and rule 10 the writing outcome review.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 1.1.1 text now lives.
```

### The full description

The description in SKILL.md's frontmatter was shortened to fit Claude Code's skill listing (BACKLOG C6, 2026-11-20); this is the full description it replaced, word for word.

```yaml
description: "Positive writing principles from the writing-craft tradition for AI agents drafting, editing or reviewing prose on a writer's behalf: sentences, pacing, voice, register, structure, revision. Use with synthesis-content-quality and synthesis-writing-pitfalls."
```

## Editorial routes, December 5, 2026

The [routing history](editorial-routing-history.md) records the previous instructions and their source revision.
