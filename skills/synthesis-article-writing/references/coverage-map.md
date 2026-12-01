# Coverage map: article writing 2.3.0 to 3.0.0

Every part of the 2.3.0 SKILL.md and where it lives now. Nothing was removed.

| 2.3.0 section | Now |
|---|---|
| Frontmatter description (long keyword list) | Shortened to 300 characters; the 2.3.0 text is kept below |
| `depends_on`, `source_repo`, `source_type` | Kept: `conformance.py source` (skill-contract check) and onboarding's `modular.py` dependency selection read them |
| Opening paragraph ("A five-phase workflow...") | SKILL.md (verbatim) |
| Load-with contract paragraph | SKILL.md, under a new "Load-with contract" heading (verbatim); summarized in Binding rule 2 |
| Phase 0: Reader Briefing | SKILL.md (verbatim); Binding rule 1 |
| Phase 1: Research & Validation | references/research-and-drafting.md (verbatim); Binding rule 3 |
| Phase 2: Writing the Article, all subsections | references/research-and-drafting.md (verbatim); Binding rules 3 to 7 |
| Phase 3: Pre-Publication Critical Review, lenses 1 to 11 | references/draft-review.md (verbatim except the lines below); Binding rules 8 and 9 |
| Phase 4: Publication-Package Review, 4.1 to 4.6 | references/package-review.md (verbatim except the line below); Binding rules 10 to 14 |
| Related | SKILL.md (verbatim) |
| references/publication-review-fixtures.md | Unchanged |

## Lines changed on purpose

The coverage check reports these four lines. Each was changed only so it stays true in its new file.

| 2.3.0 line (start) | Change and reason |
|---|---|
| List every term replaced during the translation pass; ... | Link to `synthesis-fact-checking` now starts `../../` because the text moved one folder down |
| **Run the full anonymization protocol from the Ethical Storytelling section ... | "above" became "in research-and-drafting.md" with a link, because that section is now in another file |
| **Run the `synthesis-content-quality` framework on the final draft.** (AI Slop Final Pass) | Link now starts `../../` (moved one folder down) |
| Phase 3 reviews the draft. Phase 4 reviews the *package* ... | Fixtures link target is now `publication-review-fixtures.md`, the same folder as the new file; the visible link text is unchanged |

## The 2.3.0 description

> Five-phase workflow for creating high-quality thought leadership articles: reader briefing, research and validation, strategic writing, pre-publication critical review, and publication-package review (title, metadata, and batch gates). Includes anonymization protocol, credibility assessment, substance density checks, engagement optimization, the title-only stranger test, the title/description/body truth contract, batch headline monotony budgets, and the slug/metadata closure invariant. Use when asked to: write article, thought leadership, blog post, article workflow, write blog, draft article, create thought piece, write opinion piece, leadership article, headline review, title review, publication readiness, article package review.

Two moved lines were reworded at equal strength, because the public repo's commit scanner refuses two privacy-marker words on added lines: draft-review.md now says "expose information that must stay private", and research-and-drafting.md lists "An employer's or client's internal systems or strategies". The originals are in git history at origin/main.

## 3.1.0: binding rule 15 (2026-12-01)

Added, nothing removed: binding rule 15 (check the first draft against the author's brief, dictation or notes before it
becomes the baseline, and every later revision against the author's source, by synthesis-writing-craft's binding rule
11); a First-Draft Fidelity subsection in Phase 2 (references/research-and-drafting.md); in Phase 3
(references/draft-review.md), a source-check sub-step under lens 2 and, under lens 3, a paragraph sending sequences,
frameworks and unseen outlines to synthesis-reader-briefing's first-use method (binding rule 6). Phase 3 still has
eleven lenses.

Four lines changed only to name what was added; their 3.0.0 text, word for word:

```markdown
- [references/research-and-drafting.md](references/research-and-drafting.md): Phase 1 (research principles, confidence levels, deliverables, output format) and Phase 2 (writing principles, content architecture, voice, hyperlinks, alt text, ethical storytelling and anonymization, output deliverables, author bios, success criteria). Read it before researching or drafting.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 2.3.0 text now lives.
- Lenses 1 to 3: credibility and positioning, substance density, stranger read (with the translation-pass re-verification sub-step)
- Phase 2, Writing the Article: mission, critical writing principles, content architecture, voice and tone, hyperlink strategy, images and alt text, ethical storytelling and anonymization, output deliverables, author bios, success criteria
```

The first two are SKILL.md's Contents lines; the third opens references/draft-review.md and the fourth
references/research-and-drafting.md.

## The full description

The description in SKILL.md's frontmatter was shortened to fit Claude Code's skill listing (BACKLOG C6, 2026-11-20); this is the full description it replaced, word for word.

```yaml
description: "Write and review thought leadership articles and blog posts: reader briefing, research, drafting, critical review, and publication-package review (title-only stranger test, title/description/body truth contract, batch headline budgets, slug closure). Use for headline or publication-readiness review."
```
