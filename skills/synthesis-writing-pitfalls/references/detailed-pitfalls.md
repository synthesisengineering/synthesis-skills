# Detailed Pitfalls Reference

Expanded examples and fix guidance for each pattern in `synthesis-writing-pitfalls`. The main `SKILL.md` carries the catalog; this file carries the detail.

Since 2.0.0 the catalog's own text is in [catalog.md](catalog.md); SKILL.md keeps a numbered index.

Contents:
- Cringe Family: 1 to 6
- Throat-clearing: 7 to 10
- Caveat overload: 11 to 13
- Reader-relationship missteps: 14 to 16
- Sentence-level weakness: 17 to 20
- Cliché reliance and dead metaphors: 21
- Stilted formality: 22 and 23
- Editing that loses the source: 24

## Cringe Family

### 1. Humble-bragging

**What it is:** Self-praise wrapped in a modesty frame so the writer can deliver the brag while appearing humble. The frame fools no one and signals exactly the insecurity it tries to hide.

**Examples:**

- "I'm not a great public speaker, but somehow keep getting invited to keynote major conferences."
- "I'm probably not qualified to write about this, given that I've only spent thirty years building these systems."
- "I was just lucky my first novel hit the bestseller list."

**Why it fails:** The reader sees both halves. They see the brag (keynotes, thirty years, bestseller) and they see the false modesty surrounding it. The combination reads as both bragging AND dishonest, which is worse than bragging alone.

**Fix:**

- State the substance plainly: "I've built these systems for thirty years."
- Or omit the frame and the brag both: lead with the analysis itself, let credentials emerge in the byline or bio.

**Edge case:** Genuine self-deprecation about something the writer is genuinely bad at, in service of a substantive point ("I'm a terrible cook, which is exactly why this five-ingredient recipe matters") — this is fine. The test: is the modesty load-bearing for the argument, or is it cover for a brag?

### 2. Credential-stuffing

**What it is:** Listing roles, titles, awards, or affiliations inside the body text of personal writing where they do not serve the argument. The writer is performing authority instead of demonstrating it.

**Examples:**

- "As someone who has worked at Programmer, Manager, Regional Director, Vice President, and External Consultant levels..."
- "Drawing on my experience as CTO at three Fortune 500 companies..."
- "From my position on the boards of [list of companies]..."

**Why it fails:** Authority in personal writing comes from the quality of the analysis. The byline carries the writer's name; a bio block carries the credentials. Repeating credentials inside the body is redundant at best, defensive at worst — it implies the writer does not trust the analysis to stand on its own.

**Fix:**

- Trust the byline. The reader knows who is writing.
- If a specific credential is load-bearing for a specific claim ("I saw this happen during my time at the Times"), include only the load-bearing detail.
- Move general credential listings to the bio.

**Edge case:** When an article is BY a stranger and the venue does not include a bio, ONE sentence of context for first-time readers is acceptable. More than one sentence becomes performance.

### 3. Pre-emptive originality defense

**What it is:** A disclaimer at the top or bottom defending against a plagiarism accusation no reader was about to make. "I do not claim these ideas as original." "These thoughts are not entirely my own." "Drawing on the work of many others..."

**Examples (all real patterns):**

- "(Note: The author does not claim these ideas as original.)"
- "These ideas have been thought of by many before me."
- "I owe much of this to thinkers smarter than me."

**Why it fails:** Confident writers do not preempt charges nobody filed. The disclaimer signals the writer's own anxiety about borrowing, not their intellectual humility. To a reader, it reads as a tell — "this person is worried about being caught," which immediately raises the question they were trying to suppress.

**Fix:**

- Omit. Just remove it.
- If specific ideas need attribution, attribute them inline at the relevant moment ("Strunk's 'omit needless words' applies here") — that is intellectual honesty, not pre-emptive defense.

**Important distinction:** Citing sources where appropriate is good writing. Pre-emptive blanket disclaimers are not citation — they are anxiety.

### 4. Third-person self-reference in personal writing

**What it is:** Switching to third person within a piece otherwise written in first person. The writer refers to themselves as "the author" or by name in a context where "I" is the natural choice.

**Examples:**

- A personal blog post that says "the author has been..." in a parenthetical aside
- A first-person essay that closes with "About Smith: he is currently..."
- A LinkedIn post written in first person but with a third-person bio paragraph appended

**Why it fails:** The voice break is jarring. Personal writing depends on the reader feeling they are hearing from a person, not from a marketing department. Third-person self-reference signals corporate ghostwriting or bio-block insertion, even when the writer wrote it themselves.

**Fix:**

- Stay in first person throughout the piece.
- Bio blocks at the end of articles can be in third person — that is conventional and signals the bio is institutional rather than personal. But bio blocks should be visually separated, not embedded in body text.

**Edge case:** Some publications enforce third-person voice for institutional reasons (academic journals, legal briefs). In those venues, third-person is the convention and not a pitfall.

### 5. Apologizing-while-bragging

**What it is:** A combined move that apologizes for some aspect of the writer's output while embedding a brag about its quantity or quality. "Sorry for the long post, but I had to cover all twelve speaking engagements last year."

**Examples:**

- "Apologies for the length — there's just so much I learned from advising those eight companies."
- "I know this is more detail than you wanted, but the implementation across our six divisions required it."

**Why it fails:** Both halves weaken. The apology is insincere (the writer is not actually going to shorten anything). The brag is undermined by the apology framing. Together they read as performative.

**Fix:**

- Cut both halves. State the content directly.
- If the length genuinely needs justification, justify it on substance ("This is a longer post because the topic requires the buildup") — not on apology.

### 6. Reverse humble-brag

**What it is:** Publicly downplaying an achievement in a way that highlights it more than a direct mention would have. "I was just lucky to be invited to speak at Davos." The "just lucky" frame guarantees the reader will register Davos.

**Examples:**

- "I was somehow lucky enough to be on the cover of TIME."
- "Funny story — I accidentally ended up being the keynote at SXSW."
- "Don't ask me how, but I keep getting offered board seats."

**Why it fails:** The writer wants the credit but does not want to look like they want the credit. The reader sees both, and the overall effect is more performative than a direct mention.

**Fix:**

- State plainly ("I keynoted SXSW this year") or omit entirely.
- If genuinely surprised by an opportunity, the surprise belongs in the substance, not in the credential framing.

## Throat-clearing

### 7. Meta-narration

**What it is:** Telling the reader what the article is going to do instead of doing it. "In this article I will discuss," "First I will examine X, then Y, then Z." This wastes the opening on structure-narration when structure should be self-evident from the actual structure.

**Examples:**

- "In this post, I will share three lessons from my recent project."
- "Below, I will first explain the problem, then propose a solution, and finally consider implications."
- "This essay has three sections."

**Why it fails:** The reader does not need a roadmap of an article they are already reading. The structure should be apparent from headings and paragraph flow. Meta-narration delays the actual content while contributing nothing.

**Fix:**

- Just start. Open with the first substantive sentence.
- Use headings and clear topic sentences to provide structure as the reader encounters it.

**Edge case:** Long-form pieces (10,000+ words) sometimes benefit from a brief orientation paragraph. But even then, "Here are the three claims this essay will defend" is stronger than "First I will, then I will, finally I will."

### 8. Long preambles before the actual point

**What it is:** Multiple paragraphs of context, definition, or scene-setting before the lede. The article's actual point arrives only after the reader has slogged through buildup that did not need to be buildup.

**Why it fails:** Reader attention is highest at the start. Spending it on preamble means the reader gets bored before the argument lands — and the writer has wasted the only moment when the reader was most engaged.

**Fix:**

- Move the lede to the first paragraph.
- Move context into inline asides or follow-up paragraphs after the lede has landed.
- If you cannot identify the lede, the article is not ready to be written.

**Edge case:** Narrative essays and long-form journalism deliberately use scene-setting to build tension before the central claim. This is a craft choice, not a pitfall — but it requires the scene to genuinely build tension, not just delay.

### 9. "Before I begin..." openings

**What it is:** Any opening that explicitly delays the start. "Before I begin, let me say a word about..." "First, a quick note about..." "Just a brief preamble before we get into it."

**Fix:** Cut. Always. The article begins when the reader starts reading; announcing that you are about to begin is throat-clearing.

### 10. Setup-without-payoff

**What it is:** Building elaborate framing for an insight that does not justify the buildup. The setup makes the reader expect a major revelation; the payoff is small.

**Why it fails:** Disappointed expectation is worse than no expectation. A reader who was promised something profound and got something ordinary feels cheated.

**Fix:**

- Match setup intensity to insight weight. Small insight, small setup.
- Or: develop the insight further until it earns the buildup.
- Or: cut the buildup and let the insight stand on its own scale.

## Caveat overload

### 11. More hedges than claims

**What it is:** Every assertion qualified to the point of dissolution. The writer is so worried about being wrong that they wrap every claim in qualifiers until the claim disappears.

**Examples:**

- "It might be the case that, in some situations, perhaps, X could possibly Y under certain conditions."
- "Some would argue, though others might disagree, that it could be useful to consider whether maybe X."

**Why it fails:** The reader cannot extract a claim. The writer has communicated only that they are unsure of everything. If the writer does not believe their own claims, why should the reader?

**Fix:**

- State the claim. Add ONE qualifier if it improves precision.
- More than one qualifier usually means the claim is not ready. Either sharpen the thinking or omit the claim.

### 12. Defensive parenthetical clusters

**What it is:** Multiple parenthetical insertions in a single sentence, each defending against a possible objection. "(Of course, this varies by industry.) (Some readers may disagree.) (Reasonable people can interpret this differently.)"

**Fix:**

- If an objection matters, address it in its own sentence.
- If an objection is hypothetical, trust the reader to raise it themselves.
- Parentheticals should add precision or asides, not preempt criticism.

### 13. "Of course there are exceptions" without naming any

**What it is:** Generic acknowledgment of complexity that does no actual work. "Of course there are exceptions" or "Naturally, this doesn't apply in every case" — without ever specifying what the exceptions or non-applying cases are.

**Why it fails:** The writer wants credit for nuance without doing the work of nuance. The reader gets no useful information.

**Fix:**

- Either name the exceptions specifically.
- Or accept that minor edge cases exist (they always do) and let the simple claim stand.

## Reader-relationship missteps

### 14. Reader-flattering postures

**What it is:** Pre-emptive flattery of the reader, often as a way of buying their goodwill. "As intelligent readers like you no doubt know..." "Anyone smart enough to be reading this..." "You, my discerning audience..."

**Why it fails:** Flattery weakens both parties. The writer looks needy; the reader feels manipulated. A reader who does NOT consider themselves "intelligent" or "discerning" feels excluded; one who does feels patronized.

**Fix:**

- Treat the reader as an adult equal. No flattery, no acknowledgment of their intelligence, just substantive content.

### 15. Reader-condescending postures

**What it is:** Pre-emptive talking-down. "Allow me to explain to those unfamiliar..." "For those who don't know what X is..." "Some of you may be wondering what Y means..."

**Why it fails:** It positions the writer above the reader and signals that the writer does not respect the audience. Even readers who DO need the explanation feel insulted by the framing.

**Fix:**

- Just explain the concept directly. Or assume the reader can look up an unfamiliar term. Match the assumed knowledge to the venue.
- If a definition is needed, give it without prefixing it with apology or condescension. ("X is Y." Not "For those unfamiliar, X is Y.")

### 16. "As we all know" and variants

**What it is:** Phrases that assert universal knowledge while immediately contradicting that assertion by stating the supposedly-known thing. "As we all know," "needless to say," "it goes without saying," "obviously," "clearly."

**Why it fails:** If everyone knows, you do not need to say it. If not everyone knows, the framing insults the people who do not. Either way, the phrase performs no useful function.

**Fix:**

- Cut the phrase entirely. The remaining sentence is usually fine on its own.
- If the point genuinely needs to be made, make it without the throat-clearing prefix.

## Sentence-level weakness

### 17. Empty intensifiers

**What it is:** Adverbs and modifiers that add no information. Very, really, actually, literally (when not literal), basically, essentially, honestly, frankly, truly, simply.

**Why it fails:** The intensifier signals that the writer does not trust the underlying word to do its job. "Very important" is weaker than "important" because the modifier suggests the noun needed help. Strong writing uses precise nouns and verbs that do not need adverbial reinforcement.

**Fix:**

- Cut intensifiers. Almost always an improvement.
- If the underlying claim needs reinforcement, reinforce with specifics ("the fastest of the four implementations" beats "really fast").

**Edge case:** Some intensifiers are precise. "Literally" used literally is fine. "Actually" used to correct a misimpression is fine. The pattern catches casual intensifiers used as filler.

### 18. Passive-voice misuse

**What it is:** Passive voice deployed where active voice is clearer and the actor matters. "Mistakes were made" (when we know who made them). "The decision was reached" (when the decider is identifiable).

**Why it fails:** Passive voice in the wrong context obscures responsibility, which obscures meaning. The reader has to mentally reconstruct the actor.

**Fix:**

- Use active voice when the actor matters. "The team made mistakes." "The committee reached the decision."
- Passive is appropriate when the actor is genuinely unknown ("The window was broken sometime overnight"), unimportant ("English is spoken here"), or when the patient is what matters ("Three people were injured").

### 19. Buried lede

**What it is:** The most important point arrives after several paragraphs of buildup. Reader attention is highest at the start; spending that attention on context means the lede lands when interest has already faded.

**Fix:**

- Identify the single most important sentence in the article.
- Move it to (or near) the top.
- Restructure the rest to support it.

### 20. Weak openings

**What it is:** Opening sentences that fail to land. "I have been thinking about X." "There are many reasons to consider Y." "It is widely believed that Z."

**Fix:**

- Open with a concrete image, claim, or scene. Specificity beats generality at the start.
- "Three things broke last week" beats "There are several issues worth discussing."

## Cliché reliance and dead metaphors

### 21. Cliché as substitute for thought

**What it is:** Familiar phrases that have stopped meaning anything specific. They flow off the keyboard because they are over-rehearsed, but they convey nothing the reader did not already know.

**Common offenders:**

- "At the end of the day"
- "Moving the needle"
- "Low-hanging fruit"
- "Thinking outside the box"
- "A perfect storm"
- "Moving forward" / "Going forward"
- "Circle back"
- "Boil the ocean"
- "Drink from the firehose"
- "Eating our own dog food"
- "Picking up steam"
- "Making waves"
- "Game-changer" (also flagged in `synthesis-content-quality` for AI use)

**Why it fails:** The reader's eyes glaze. Cliché signals that the writer was on autopilot — they reached for the familiar phrase instead of finding the specific one. The result is prose that takes up space without conveying anything.

**Fix:**

- For each cliché, ask: what is the underlying claim? State that claim in original language.
- "Low-hanging fruit" becomes "the changes we can make in a day."
- "Moving the needle" becomes "improving the metric we actually care about."
- "At the end of the day" becomes nothing — the sentence is usually fine without it.

**Distinct from A3-BT-002 in `synthesis-content-quality` v4.0:** AI-typical exhausted metaphors ("navigating the complex landscape of," "viewed through the lens of") are statistical artifacts of training data — the model recombined common phrasings. Human cliché reliance is laziness — the writer reached for the familiar phrase. Both produce dead prose; the root cause and detection signature differ. A human writer using "circle back" is being lazy; an AI producing "navigating the complex landscape of regulatory change" is producing a training-set artifact.

## Stilted formality

### 22. Register mismatch

**What it is:** Writing in a register that does not fit the venue. Corporate-formal in a personal essay. Academic in a popular piece. Breezy in a serious analysis.

**Examples:**

- A personal blog post that sounds like a board memo
- A LinkedIn post that sounds like a press release
- A casual newsletter that sounds like an academic paper

**Why it fails:** Register mismatch makes the writer sound either pompous (formal in a casual venue) or unserious (casual in a serious venue). The reader unconsciously registers the mismatch and trusts the writer less.

**Fix:**

- Identify the venue's natural register. Read three or four exemplars in the target venue if unsure.
- Personal essays: first person, contractions, conversational sentence rhythm.
- Popular technical writing: active voice, concrete examples, accessible vocabulary, occasional humor.
- Serious analysis: precise vocabulary, longer sentences, fewer contractions, careful qualifiers.
- Match the rhythm of the venue, not just the words.

**Edge case:** Deliberate register mismatch is a craft choice. A formal essay opening with a deliberately casual line can be effective. The pattern catches accidental mismatch, not intentional disruption.

### 23. Unnecessary editorial intervention

**What it is:** An edit that changes accurate, purposeful prose without repairing a named defect. Common forms include expanding a direct sentence into an explanation, normalizing an individual's rhythm, adding headings to a short continuous argument, forcing parallel structure, or replacing a precise detail with a smoother abstraction.

**Why it fails:** Editing is an intervention, not an automatic improvement. Needless intervention can erase information, flatten voice, and introduce exactly the generic structure that later reads as machine-shaped prose.

**Fix:**

- Name the defect before changing the sentence: factual error, ambiguity, unsupported claim, structural misplacement, register mismatch, or a cataloged pattern.
- Compare the revision against the original for meaning, detail, rhythm, and voice.
- Keep the original when the revision offers no demonstrable gain.

**Edge case:** A copy desk may impose a documented house style. Apply the required style change narrowly and preserve everything the rule does not require changing.

## Editing that loses the source

### 24. Specificity lost in revision

**What it is:** A revision, often a condensation, that cuts filler and takes the author's specifics with it: the term they named for the whole undertaking, who decides, what was compared, the example that carries the evidence, the condition a choice turned on. The revised text still mentions the topic and reads more smoothly than the original.

**Why it fails:** The reader can no longer tell what the author meant. Someone could follow the revised sentence to the letter and deliver a fraction of the work, or make the opposite of the choice the author made. The loss is hard to see because each revision is usually compared only with the one before it: a specific lost early is already missing from every later baseline, and a first draft that dropped the author's point passes every faithful edit after it.

**Fix:**

- Compare the revision with the author's original or last approved text, the cumulative changes and every later instruction, not only with the previous version.
- For each substantive deletion or replacement, point to the words in the revision that still do its job, and restore from the source whatever has no such words.
- Check a first draft against the author's brief or dictation before it becomes the baseline.
- When the source leaves a fact open, keep it open. A plausible invented number, name or date hides the loss and adds a claim the author never made.

The method and five worked cases: [`synthesis-writing-craft`](../../synthesis-writing-craft/SKILL.md) binding rule 11 and its references/revision-fidelity.md.

**Edge case:** A cut the author asked for, or made themselves, is part of the source; putting it back is not a repair. A deliberate disclosure choice, such as a name the author left out, stays out.
