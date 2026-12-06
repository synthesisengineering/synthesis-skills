# Coverage map: fact-checking 2.1.1 to 3.0.0

Every part of the 2.1.1 SKILL.md and where it lives now. Nothing was removed. Section numbers 1 to 13 are unchanged, so every citation of "SKILL.md section N" (section 2, 4a to 4g, sections 6 to 8) still resolves: binding rule N in SKILL.md summarizes it, and Contents names the file holding the full text.

| 2.1.1 section | Now |
|---|---|
| Frontmatter description (long keyword list) | Shortened to under 300 characters, keeping its trigger words: fact-check, verify claims, verify sources, check accuracy, citations, validate references, audit AI-summarized content |
| Frontmatter `depends_on: ["synthesis-content-quality"]` | Kept: the modular installer (synthesis-onboarding `modular.py`) refuses a skill without an explicit dependency list |
| Frontmatter `author`, `source_repo`, `source_type` | Kept: the `source.skill-contract` check in synthesis-agent-conformance (a required release check) fails a skill without them |
| Title | SKILL.md (verbatim) |
| Purpose | references/background.md (verbatim); a one-paragraph summary opens SKILL.md |
| What v2.0 adds | references/background.md (verbatim apart from link paths, below) |
| Process Overview | SKILL.md (verbatim) |
| 1. Claim Extraction | references/verification-steps.md (verbatim); binding rule 1 |
| 2. Multi-Source Confidence Framework, including the v2.1 circular-grounding note | references/verification-steps.md (verbatim apart from link paths); binding rule 2 |
| 3. Verification Hierarchy | references/verification-steps.md (verbatim apart from link paths); binding rule 3 |
| 4. Common Error Patterns, 4a to 4g, with the canonical incidents | references/error-patterns.md (verbatim apart from link paths); binding rule 4 |
| 5. Nine New Protocol Sections (C1) | references/error-patterns.md (verbatim apart from link paths); binding rule 5 |
| 6. Per-Family Hallucination Signatures | references/error-patterns.md (verbatim apart from link paths); binding rule 6 |
| 7. Quote Verification Protocol | references/verification-steps.md (verbatim); binding rule 7 |
| 8. Study Verification Protocol | references/verification-steps.md (verbatim); binding rule 8 |
| 9. Temporal Verification | references/temporal-and-translation.md (verbatim); binding rule 9 |
| 10. Translation-Pass Re-Verification, with the worked example | references/temporal-and-translation.md (verbatim); binding rule 10 |
| 11. Documentation Template | references/review-log-and-checklist.md (verbatim); binding rule 11 |
| 12. Pre-Publish Checklist | references/review-log-and-checklist.md (verbatim); binding rule 12 |
| 13. Quick Decision Tree | references/verification-steps.md (verbatim), placed after section 8 because it routes each claim during verification; binding rule 13 |
| Related Skills | references/background.md (verbatim apart from link paths) |
| References (list of reference files) | SKILL.md Contents: each entry keeps its 2.1.1 wording and adds a "read when" clause |
| Closing line ("Part of the synthesis writing craft...") | references/background.md (verbatim) |

## Existing reference files

All six keep their content; the only edit inside one is a single punctuation fix in bibliography.md, listed below. The added text uses no em-dashes, matching the files' em-dash audits. autopilot-research-quality.md is unchanged: the autopilot domain controller loads it by path and records its digest.

- **bibliography.md, production-incident-archive.md, citation-laundering-detection.md:** a short contents list was added near the top of each, because each runs past 150 lines.
- **detailed-protocols.md (139 KB) and per-family-hallucination-signatures.md (99 KB)** were too long to read in one pass, so each was split by its own top-level sections into parts of at most 60 KB, text verbatim, each part opening with a short contents list. The original file names are now short indexes that list the parts and say when to read each, so every existing link and every "C1-... in detailed-protocols.md" mention still lands on a page that names the right part.

| 2.1.1 section | Now |
|---|---|
| detailed-protocols.md: title and metadata block, How to use this file, Em-dash audit | detailed-protocols.md, now the index (verbatim) |
| detailed-protocols.md: C1-NESTED-001, C1-PARAPH-001, C1-COMPOSITE-001, C1-POSSHIFT-001 | detailed-protocols-quotes.md (verbatim) |
| detailed-protocols.md: C1-TRANS-001, C1-URLROT-001, C1-SYNTH-001, C1-LAUNDER-001 | detailed-protocols-sources.md (verbatim) |
| detailed-protocols.md: C1-TOOLHALL-001, Production-incident archive (cross-protocol reference) | detailed-protocols-model-families.md (verbatim) |
| per-family-hallucination-signatures.md: title, two opening paragraphs, Composing the checks across families, Em-dash audit | per-family-hallucination-signatures.md, now the index (verbatim) |
| per-family-hallucination-signatures.md: Why per-family hallucination detection matters, Caveats, Empirical anchors, Anthropic Claude, OpenAI GPT, Google Gemini | per-family-signatures-claude-gpt-gemini.md (verbatim) |
| per-family-hallucination-signatures.md: Meta Llama, xAI Grok, DeepSeek, Mistral, Qwen | per-family-signatures-llama-grok-deepseek-mistral-qwen.md (verbatim) |

Each index keeps its em-dash audit, and each part says that audit covers it. The two links that name C1-URLROT-001 (section 3's "For URLs" line and the section 4f C1-URLROT-001 bullet) now point at detailed-protocols-sources.md; links that mean all nine protocols, or the whole per-family catalog, still point at the indexes. Plain-text mentions such as "C1-TOOLHALL-001 in detailed-protocols.md" inside the existing references are not links and are unchanged; the index names the part for every C1 ID.

## Lines the coverage check reports, and why

`v5-skill-coverage-check.py` reports 21 lines as not found verbatim: the 20 link-path lines from the 2.1.1 SKILL.md and the one bibliography.md line, all below. The two lines of the old References section are also listed below; the check finds them only because this map quotes them. None is lost:

- **20 lines with link paths adjusted.** Text moved from SKILL.md into references/ keeps its wording, but a relative link written for SKILL.md would break one directory down, so `references/x.md` targets became `x.md` and `../synthesis-x/SKILL.md` targets became `../../synthesis-x/SKILL.md`. The lines:
  - Purpose: "The companion skill, [synthesis-content-quality]..."
  - What v2.0 adds: the four bullets "Nine new protocol sections (C1)", "Per-family hallucination signatures", "Graph-independence revision to section 2" and "Section 4 refresh"; the fifth bullet ("Section 4f demote") has no link and is verbatim
  - Section 2: "For multi-source claims, build a citation graph..." and "A convergence case the graph must catch..."
  - Section 3: "**For URLs:** apply the C1-URLROT-001 protocol..." (its link now targets detailed-protocols-sources.md, where C1-URLROT-001 lives)
  - Section 4f: the C1-URLROT-001 bullet (link now targets detailed-protocols-sources.md), the C1-LAUNDER-001 bullet and "**Canonical 2025-2026 incidents**..."
  - Section 5: "The nine new protocol sections address structural gaps...", the C1-LAUNDER-001 and C1-TOOLHALL-001 bullets
  - Section 6: "Full per-family detail with detection workflows..."
  - Related Skills: all five bullets
- **"## References" heading:** renamed; the list is now SKILL.md's Contents.
- **`Detailed catalog content lives in the [references/](references/) subfolder:`** replaced by the Contents section, which lists every file in references/ with its 2.1.1 description.
- **bibliography.md, section 5, the line beginning "Paths below are relative to the author's workspace root":** its one em-dash became a colon. The file declares zero em-dashes in its opening notes; this line was the only exception.

## The 2.1.1 frontmatter

Kept whole, so the old description and keys stay on record.

```yaml
---
name: synthesis-fact-checking
description: >
  Systematic fact-checking for articles, blog posts, news content, and AI-synthesized
  material. v2.0 adds nine new protocol sections covering nested attribution, paraphrase
  drift, composite quotes, position-shifting, source-translation drift, URL rot vs
  hallucination, AI-generated synthetic sources, citation laundering chains, and
  tool-specific hallucination patterns by LLM family. Use when asked to: fact-check,
  verify claims, verify sources, check accuracy, citation verification, review factual
  accuracy, validate references, audit AI-summarized content.
license: "CC0-1.0"
depends_on: ["synthesis-content-quality"]
metadata:
  author: "Rajiv Pant"
  version: "2.1.1"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
---
```

## The full description

The description in SKILL.md's frontmatter was shortened to fit Claude Code's skill listing (BACKLOG C6, 2026-11-20); this is the full description it replaced, word for word.

```yaml
description: "Fact-check articles, posts, news and AI-synthesized content before publication: claims, quotes, studies, URLs and laundered citations. Use to fact-check, verify claims or sources, check accuracy, verify citations, validate references, or audit AI-summarized content."
```

## Editorial and research boundary, December 5, 2026

The prior rule 6 read as follows. It is preserved here because the examples remain research evidence while choosing an ordinary factual check now depends on the claim and record.

6. **When the producing model family is known, run its signature check first** (Claude: DOIs; GPT: URLs; Gemini: vague attribution), rather than every check on every piece.

The complete original reference is in [the family-method archive](family-method-v2-archive.md). The rule now directs explicit model-family research to the separate research skill.

The [complete 3.0.0 entry point](entrypoint-3.0.0.md) preserves the prior rule 5 description, rule 6, the former reading order and the original process headings in their exact words.

## Editorial routes, December 5, 2026

The [routing history](editorial-routing-history.md) records the previous instructions and their source revision.

## Earlier worked examples of citation tracing

The active [citation guide](citation-laundering-detection.md#4-worked-examples) asks what evidence supports each numerical claim. These records preserve the earlier wording, including its authorship classifications.

### Citation guide at lines 224–228

Source `d9fb79d46986397962d472ee808cac66645806fd`, `skills/synthesis-fact-checking/references/citation-laundering-detection.md`, lines 224–228. Passage SHA-256 `1cf17663ed332363aebe3927e285dbb81efe69a822cc13f8e72cec49c24a4e1b`.

~~~~text
**Step 3 provenance classification:** The arXiv preprint is technically locatable, so it is not SYNTHETIC-CITATION in the URL sense. But: no institutional affiliations, no peer review, no ORCIDs, no preregistration, no methods detail, no replication. The preprint is PERSONAL-BLOG-equivalent in provenance terms. Possibly AI-CONTENT-FARM if the authors are themselves synthetic.

**Step 4 independence check:** GI = 0 if the preprint is classified PERSONAL-BLOG (low-trust upstream); GI = 1 if treated charitably as a preprint with weak provenance. Either way, the draft's three level-0 citations represent at most a single upstream of weak provenance, not three independent sources.

**Step 5 scoring and remediation:** The claim is unverifiable as stated. Remediation: remove the 31 percent specific figure; do not claim "research shows" without naming a verifiable study; if the underlying intuition (LLM tools may impair certain problem-solving) is worth preserving, source it from a different study with verifiable provenance or explicitly hedge it.
~~~~

### Citation guide at lines 257–285

Source `d9fb79d46986397962d472ee808cac66645806fd`, `skills/synthesis-fact-checking/references/citation-laundering-detection.md`, lines 257–285. Passage SHA-256 `247a76b9537e7ae3cc26e90aace97acf699e215e25d24a3620a64a994ba871c6`.

~~~~text
### 4.3 The Wikipedia-news-AI-farm invented example

A worked example showing how a chain that appears to cross publication categories can still collapse to one upstream.

**The claim as it appeared in a draft article:** "An estimated 42 percent of small businesses adopted AI tools in 2025."

**Citations attached to the claim:**

- S1: A Wikipedia article on AI adoption with the 42 percent figure cited inline.
- S2: A news article from a technology publication, dated mid-2025, also citing the 42 percent figure.

The draft writer reasons: Wikipedia plus a major news outlet is two independent sources. Multi-source confidence is satisfied. Confidence is high.

**Step 1 graph traversal:**

- S1 (Wikipedia article): the inline citation for the 42 percent figure points to a footnote. The footnote cites a research report URL from a domain the writer does not recognize.
- S2 (news article): the article's text says "according to a 2025 report, 42 percent of small businesses ...". The hyperlink in the article points to the same research report URL as the Wikipedia footnote.

Following the research report URL: the domain was registered eight months ago. The site publishes "research reports" on AI adoption, supply chain efficiency, marketing trends, and other unrelated topics at a rate of three to four reports per week. No editorial team is named on the About page. Reports do not list methodology, sample size, response rate, or survey instrument. The site uses uniformly templated structure across reports.

The 42 percent figure appears in a report titled "AI in Small Business: 2025 Adoption Trends" published by this site. The report cites "industry surveys" without naming any.

**Step 2 upstream identification:** Both level-0 paths converge on this single research-report site. U = {U1: the research-report domain}.

**Step 3 provenance classification:** The research-report site presents AI-CONTENT-FARM markers (domain age, volume, no editorial team, no methodology, uniform structure across unrelated topics, no traceable bylines). Classification: AI-CONTENT-FARM.

**Step 4 independence check:** GI = 0. The Wikipedia article and the news article do not constitute two sources; they both forward the same content-farm claim.

**Step 5 scoring and remediation:** Remove the 42 percent figure. The claim is unverifiable. If the underlying point (adoption is rising among small businesses) is worth preserving, source it from a different study with traceable methodology, or rewrite as a hedged general observation that does not depend on a specific number.
~~~~

### Earlier conclusion about the three citations, December 5, 2026

Source `565c822e7b9b0d230508aa9fa742b4c2a4c18976`, `skills/synthesis-fact-checking/references/citation-laundering-detection.md`, line 230. Passage SHA-256 `d739ee364795110efdefcad3af5de30c55e5c26fe9e2a81540502fd637060a3a`.

~~~~text
**Lesson:** Three news outlets independently writing about a topic looks like multi-source corroboration. When all three cite each other or one common preprint, GI=1. The publication dates of S1, S2, S3 (Nov 2025, Dec 2025, Jan 2026) are also a tell: a true multi-source claim usually accumulates citations over a longer window from authors not in conversation with each other. A two-month cluster around a single preprint is a signature of laundering, not corroboration.
~~~~
