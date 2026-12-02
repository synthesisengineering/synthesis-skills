# Preserved text: writing craft, retired in 2.2.0

Read this only to review what a rewrite replaced. The passages below are no longer instructions; they are kept
word for word so the reasoning stays readable (ruling D8).

Contents:
- Retired in 2.2.0, the rewrite to the D8 standard: why each part of SKILL.md changed, then the 2.1.0 SKILL.md
  word for word

## Retired in 2.2.0: the rewrite to the D8 standard

2.2.0 rewrote the skill's instruction text to the repository's rewrite standard, `docs/skill-writing.md` (writing
rules W1 to W19). Every rule's new place is in [coverage-map.md](coverage-map.md). A passage moved word for word to
another file is recorded there; the whole 2.1.0 SKILL.md is below all the same, so every word of it stays readable in
one place.

### SKILL.md

Why each part changed:

- **Opening paragraph.** Its first sentence is kept word for word. Its second, "The skill is the operational
  shorthand; the books on the recommended-reading list are where the depth lives.", is background a model does not
  act on (format rule 21), and references/background.md's "About this skill" already says it: "The reading list is
  the actual source of depth; this skill is the operational TLDR." It is said there once.
- **The line above rule 1.** The 2.1.0 line said where each rule came from ("Rules 1 to 7 and 9 are principles from
  references/principles.md, named as there; rule 8 condenses its section on voice across registers, rule 10 the
  writing outcome review, rule 11 the source check in references/revision-fidelity.md, and rule 12 points to
  synthesis-reader-briefing's first-use read"). That is a record, not an instruction, so it moved to coverage-map.md,
  "Where each binding rule comes from". Its first sentence, "For any agent working on someone's prose.", is the scope
  the opening paragraph already states. In its place is the line W8 asks for: the writer's own instructions and later
  edits govern where they apply, since revision-fidelity.md counts them as part of the source ("every later
  instruction or correction from the author"; "cuts the author made on purpose, are part of the source"), and the
  rules hold against a request for a fact the source lacks, since rule 11 never fills a gap by guessing and
  revision-fidelity.md asks the author for a missing fact.
- **Binding rules 1 to 10.** Rewritten to W5 (the action as the bold head, then the scope and the reason) and made
  complete on their own (W2), each from the skill's own text; every 2.1.0 clause is kept, and the four heads
  `skills/synthesis-content-quality/tests/test_additive_upgrade_contract.py` reads (rules 1, 2, 4 and 7) stand word
  for word. The scopes come from principles.md: "Before revising sound prose" (rule 1), "When editing or summarizing"
  (rule 2), "When shortening or reshaping source material" (rule 3). The reasons come from principles.md (rules 3, 5,
  7 and 9), revision-fidelity.md (rules 1 and 6) and autopilot-writing-quality.md (rule 4's "The strongest version
  can be less uniform than the editor's preferred style"). Rule 5's "The oldest rule in the craft" is background,
  said in principles.md ("This is the oldest rule in writing craft"). Rule 8 now names what each register needs, from
  principles.md's "Voice across registers", in place of the bare list "(article, social post, email, speech)". Rule
  10 takes its scope and what to accept from autopilot-writing-quality.md, word for word where it could:
  "Unconventional syntax, dialect, accessible plain language and unfamiliar voice are not defects by themselves."
- **What the evaluation found, and the fixes.** In B1's runs of 2026-11-18, the sound-paragraph case (wc-01, rule 1)
  passed in 2 of 8 answers with the skill: four dropped "the" before "median" with no problem named for it ("saves a
  word"), and two replaced the stated fact that the account-creation step was removed with a guess that account
  creation became optional. Rule 1 now says when it applies, before changing someone's prose, and what to do when
  nothing needs changing: say so and leave it as written (W10: the trigger made concrete, no capitals added). Rule 5
  now says where it stops: a word that carries meaning or rhythm has earned its place (rule 1), since the two rules
  met on that "the" (format rule 11). Rule 6 now says where specifics come from, the source or the writer, never a
  plausible guess (W15), as revision-fidelity.md and rule 11 already said: the guessed fact on wc-01, and an invented
  figure on the no-numbers case (wc-07, one Opus answer of 2.0.0's text). Rule 7 now says a short piece may need no
  headings (principles.md's "A short argument may need no headings"), for the staging notice (wc-08), where three of
  eight answers with the skill added structure the judge failed.
- **Binding rule 11.** Gains one sentence from revision-fidelity.md, "a revision that changes only spelling,
  punctuation or formatting says so instead", so the rule's own text says when the survival map is owed and when it
  is not (W2, W7); its other words are unchanged.
- **Binding rule 12.** Unchanged.
- **Contents.** The principles.md line names the quick-reference list it now holds; the background.md line names the
  three sections it now holds; the coverage-map.md line and a new preserved.md line are one line; the line pointing to
  sections below is gone with those sections. The revision-fidelity.md, autopilot-writing-quality.md and
  recommended-reading.md lines are unchanged.
- **When to Use This Skill, What This Skill Is NOT, Working with the Sibling Skills.** Moved word for word to
  references/background.md, in their 1.1.1 order, with the three links in Working with the Sibling Skills one folder
  deeper. They are background a model reads once (format rule 21); binding rule 10 and the
  autopilot-writing-quality.md line in Contents carry the pointer to the writing outcome review.
- **Quick-Reference Principles.** Moved word for word to the end of references/principles.md, after the principles it
  lists. Every item restates a principle there, seven of them a binding rule (format rule 11).

The 2.1.0 SKILL.md, verbatim:

````markdown
---
name: synthesis-writing-craft
description: "Writing-craft principles for drafting, editing or reviewing prose on a writer's behalf: sentences, pacing, voice, register, structure."
license: CC0-1.0
depends_on: []
metadata:
  author: Rajiv Pant
  version: "2.1.0"
  format: v5
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  category: writing
---

# Writing Craft

Positive principles from the centuries-old writing-craft tradition, as an operating guide for an AI agent drafting, editing or reviewing prose on a writer's behalf. The skill is the operational shorthand; the books on the recommended-reading list are where the depth lives.

## Binding rules

For any agent working on someone's prose. Rules 1 to 7 and 9 are principles from references/principles.md, named as there; rule 8 condenses its section on voice across registers, rule 10 the writing outcome review, rule 11 the source check in references/revision-fidelity.md, and rule 12 points to synthesis-reader-briefing's first-use read.

1. **Make every edit earn its place.** Name the problem a change solves; if it does not improve truth, clarity, structure, register or rhythm, keep the original.
2. **Preserve the source's causal mechanism.** Keep who acted, what changed and why; a smoother generalization is less accurate even when it sounds polished.
3. **Preserve decisive detail.** Keep the names, quantities, constraints, sequence and exceptions that make a claim true; compression removes repetition, not evidence.
4. **Protect meaningful voice variation during editing.** Keep deliberate fragments, changes of pace and characteristic diction unless a specific defect requires intervention.
5. **Cut every word that does not earn its place.** The oldest rule in the craft; adverbs and adjectives propping up weak words go first.
6. **Specificity beats abstraction.** A specific example beats a general claim; it is the closest thing to a craft principle that always works.
7. **Keep structure in proportion to the material.** Never force a fixed number of sections, bullets, examples or takeaways onto material shaped otherwise.
8. **Write in the register of where the piece will appear** (article, social post, email, speech) and test it by reading aloud. Article voice in a social post reads as AI-generated even when a human wrote it.
9. **Trust the reader.** Most writing problems improve when the writer trusts the reader more.
10. **In autonomous review, reject only for a stated requirement violation or concrete reader harm,** with exact evidence, and label taste separately. A reviewer who polishes away sound prose has failed.
11. **Check a revision against its source, not only against the version before it.** For any edit, condensation, adaptation or review of someone's prose, and for a first draft against the author's brief, dictation or notes before it becomes the baseline: compare with the original or last approved text, the cumulative changes and every later instruction; show where each consequential noun, claim, example, causal link, attribution, qualification and distinctive turn of voice survives, and restore what is missing from the source. A loss in one revision is invisible in the next one's diff. Never fill a gap by guessing: where the source leaves a fact open, keep it open.
12. **Introduce what this reader has not seen, where it first matters.** Before handing over any draft for a reader (an article, an internal email, a Slack message, approved prose adapted for a new audience), read it as that recipient and give each unfamiliar person, event, acronym, framework or proposal the smallest introduction the next sentence needs: [synthesis-reader-briefing](../synthesis-reader-briefing/SKILL.md) rule 6. The writer has seen the notes; the reader has only the page.

## Contents

- [references/principles.md](references/principles.md): the craft tradition and the full principles by craft level (sentences, paragraphs and pacing, voice and honesty, voice across registers, structure, process, revision), each with its reasoning and examples. Read it when drafting or revising, or when a binding rule needs its full reasoning.
- [references/revision-fidelity.md](references/revision-fidelity.md): binding rule 11 in full: what the source is, what to keep, the survival map, restoring without guessing, first-draft fidelity, and five worked cases. Read it before revising, condensing, adapting or reviewing someone's prose, and before a first draft becomes the baseline.
- [references/autopilot-writing-quality.md](references/autopilot-writing-quality.md): writing outcome review: how to judge, reject, calibrate and repair in an autonomous review. Read it before reviewing prose without the writer present.
- [references/recommended-reading.md](references/recommended-reading.md): the ten recommended books and where to start with each. Read it when someone asks where to learn the craft.
- [references/background.md](references/background.md): what this skill is, the recommended-reading list, related skills. Read it once, or when choosing between this skill and a sibling.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 1.1.1 text now lives, and what 2.1.0 added.
- When to Use, What This Skill Is NOT, Quick-Reference Principles, Working with the Sibling Skills: below.

## When to Use This Skill

This skill is primarily for AI agents at runtime, not for human writers studying the craft.

- AI agent reviewing or editing prose on a writer's behalf
- AI agent drafting prose where craft principles need to be applied actively
- Pre-publication revision pass on AI-assisted work
- Reference during the synthesis-writing-pitfalls scan (the positive complement to the negative catalog)

## What This Skill Is NOT

- Not a substitute for reading the canonical writing-craft books
- Not teaching material for human writers learning the craft
- Not a comprehensive theory of writing
- Not a summary or distillation of any specific book on the recommended-reading list

If you are a human writer who wants to learn writing craft, buy and read the books on the recommended list. This skill is what an AI agent loads when it needs to apply craft principles to a specific piece of prose.

## Quick-Reference Principles

When pressed for time, these are the principles that produce the largest improvement per minute of editing:

1. Cut every word that does not earn its place
2. Move the lede to the first paragraph
3. Replace abstract claims with specific examples
4. Cut adverbs and adjectives that prop up weak words
5. Vary sentence length deliberately
6. Read aloud
7. Trust the reader
8. Preserve the source's mechanism and decisive details
9. Make every edit earn its place

## Working with the Sibling Skills

For autonomous review, apply [writing outcome review](references/autopilot-writing-quality.md). Preserve distinctive sound prose in positive controls, distinguish reader harm from optional taste, and retain false-rejection findings alongside missed substantive defects.

This skill is the positive half of a pair:

- For pattern detection (what to AVOID), use [`synthesis-writing-pitfalls`](../synthesis-writing-pitfalls/SKILL.md)
- For AI-generation pattern detection, use [`synthesis-content-quality`](../synthesis-content-quality/SKILL.md)

A typical workflow combines all three: use this skill to apply positive principles during drafting and revision; use pitfalls to detect human-source weaknesses; use content-quality to detect AI-source weaknesses.
````
