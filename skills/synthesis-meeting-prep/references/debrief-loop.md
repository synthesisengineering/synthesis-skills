# Meeting prep: the debrief loop

Section 3 of SKILL.md, moved here word for word in 2.1.0 to make room in SKILL.md for binding rule 13 and the
readiness records ([readiness.md](readiness.md)). Read it after a meeting, when a transcript or notes exist.
Binding rule 10 (debrief transcript-primary; no commitment without an owner and a date) stays in SKILL.md.
Step 6, closing the loop, was added in 2.2.0 (the principal's request of 2026-11-30, R13, requirement 9); binding rule
17 is its rule. `<meeting-prep>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder ([readiness.md](readiness.md)).

## 3. The debrief loop

After the meeting, when a transcript or notes exist:

1. **Verify the record.** Transcript-primary: the verbatim record is
   the only source for attribution-bearing claims. Never derive who
   said or decided what from a summary.
2. **Extract.** Decisions (verbatim where it matters), commitments
   with owner and date — no ownerless commits — quotes worth keeping,
   and the prep-vs-reality gap: what the prep missed or mis-weighted.
3. **Draft the follow-ups.** Assembled, in the principal's register,
   ready to send — not a list of "follow up on X."
4. **Update the profiles.** Reconfirm the workspace owner, then fold the gap
   into its reader profiles:
   what landed, what didn't, what they were told. This is how prep
   compounds.
5. **Capture durable facts.** Anything that belongs in the workspace
   knowledge base goes there now, with provenance — not "later."
6. **Close the loop.** Record each decision and commitment with `brief.py capture`, from the verbatim record where
   there is one: the words said where they matter, an owner, a date, the consequence of missing it and what can be done
   meanwhile for every commitment, and a summary or notes marked as what they are, never as the words said. Then
   `python3 -s <meeting-prep>/scripts/brief.py close --store <store> --key "<account>|<id>" --project <the owning project's folder>`
   writes them once to that project, in this workspace's records, and carries each commitment into the next meeting's
   dependencies, where its delivery is marked with its evidence and written back into the project's record. Where only
   a summary or an unanswered invitation exists, the record says it shows neither who attended nor the words said
   ([briefs.md](briefs.md), "Closing the loop").
