---
name: synthesis-content-quality
description: "Review an article, FAQ or draft for the reader. Apply five passage-backed writing criteria, preserve the author's meaning, and keep source questions separate."
license: CC0-1.0
depends_on: []
metadata:
  author: Rajiv Pant
  version: 6.0.1
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
  category: writing
---

# Content Quality

Help a writer decide which words to change, what is worth keeping and what still needs reporting. Begin with the article, its intended reader and its assignment. A useful review can point to a strong closing scene and question an unsupported headline in the same story.

## Binding rules

1. **Use the [editorial rubric](assets/editorial-rubric-v1.json) for a writing review.** It owns five stable dimensions, their questions, the word and point bands, the evidence rules and the equal-weight calculation. Explain a mark with a passage and its effect. A reader can keep the original. Historical word-only readings retain the evidence they actually contain.
2. **Judge what this reader can see.** Follow the article in reading order. Read a standalone FAQ answer, caption, alert or forwarded email under its own heading. State the answer its words support, or quote the gap, its consequence and the smallest repair. Credit field knowledge, useful links, introduced terms and deliberate narrative reveals. A private notebook the reviewer can read cannot introduce a fact to a recipient.
3. **Test the substance of sample paragraphs.** Ask what would disappear with a cut, where a different subject would fit equally well, and which claims support the rest. Use A2-SUB-001, A2-SUB-002 and A2-SUB-003. When asked for a rewrite, supply the actual words and ground new facts in reporting. Preserve the author's named things, examples, decisions and voice through the source comparison in [writing craft](../synthesis-writing-craft/SKILL.md).
4. **Verify observable defects and factual claims on their own evidence.** Confirm a literal placeholder, leaked formatting or a broken citation before proposing a repair. For factual questions, compare the claim with the original reporting and preserve its scope and uncertainty. Give the writer the exact conflicting or missing detail. Use [fact checking](../synthesis-fact-checking/SKILL.md) for source verification.
5. **A model name, detector result, punctuation count or language background cannot supply an editorial finding.** Give an identical passage the same editorial treatment under human, assisted or unknown authorship. Ordinary repetition may help a reader follow directions. When authorship is the question, state the limit: `Authorship not established from prose cues.` A separate request for dated group evidence belongs to [model writing patterns](../synthesis-model-writing-patterns/SKILL.md).
6. **Read a publishing batch across its articles.** Five or more texts sharing an author, site or window, or a claim-level defect found in one, call for a cross-document check. From this skill run `python3 scripts/corpus_repetition.py PATH [PATH ...]` or use `--titles-file FILE`. It prints repeated passages and title shapes for editorial judgment. Search for an unsupported claim in different words too. Credit a deliberate refrain, quotation or recurring service instruction.

For correspondence destined for another person, the first approval preview is already a presentation of the draft. Apply the [short-message recipient read](../synthesis-reader-briefing/references/first-use.md#short-messages) to the exact wording. A support engineer may know their own product well and have no reason to recognize an integration or a term from the sender's workplace.

## Contents

- [Portable rubric](assets/editorial-rubric-v1.json) and [file digest](assets/editorial-rubric-v1.sha256). Load the rubric for editorial scoring. The digest identifies its exact bytes.
- [How to read and report a passage](references/editorial-method.md). Use for scoring or preparing a standalone review. From this skill, `python3 scripts/editorial_prompt.py < article.json` prints an editorial prompt with the pinned rubric and submitted article.
- [Substance and depth](references/substance-and-depth.md). Consult individual A2 criteria when a passage feels interchangeable or contributes too little.
- [Detailed editorial criteria](references/detailed-criteria.md) and its [language](references/detailed-criteria-1-lt.md), [structure and format](references/detailed-criteria-2-ss-tf.md), [sourcing and tone](references/detailed-criteria-3-cs-cx-hd-ce.md), [behavior and tone](references/detailed-criteria-4-bt.md) and [audience](references/detailed-criteria-5-fa-sr.md) sections. Look up a specific defect and apply it only when the passage demonstrates a consequence for this reader. The historical catalog also describes stylistic associations.
- [Prior checklist](references/checklists.md), [review method](references/review-method.md), [catalog overview](references/catalog-overview.md), [background](references/background.md), [philosophy](references/philosophy-and-application.md) and [bibliography](references/bibliography.md). Consult for the history of the mixed editorial and stylistic method. Current editorial reviews use the rubric and binding rules above.
- Historical entry points for [family observations](references/model-family-fingerprints.md), [combinations](references/combined-signal-fingerprints.md), [calibration](references/calibration-tables.md), [historical observations](references/historical-patterns.md) and the [August candidate ledger](references/current-model-candidates.md). These resolve old research citations; read the optional research skill for a model-style study.
- [Coverage map](references/coverage-map.md), [archived 5.3.0 entry point](references/entrypoint-5.3.0.md) and [earlier preserved passages](references/preserved.md). Use when checking an old rule's wording, date or present owner.
