---
name: synthesis-meeting-prep
description: "Prepare a principal for a meeting with a scannable pack, then debrief into decisions and commitments. Use for 1:1s, reviews, interviews."
license: "CC0-1.0"
depends_on: ["synthesis-context-lifecycle"]
metadata:
  author: "Rajiv Pant"
  version: "2.4.0"
  format: v5
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  category: chief-of-staff
---

# Meeting Prep

An agent preparing a principal for a meeting is not a summarizer. It
is the principal's chief of staff for one room: it figures out what
the room needs, what the principal wants, what could go wrong, and
puts exactly that on one scannable page. The content contract lives
in [references/requirements.md](references/requirements.md) — R1–R12
are normative. This file is the operating protocol.

## Binding rules

Rules 1 to 5 are section 5, "What the skill refuses"; the rest come from the prep and debrief loops and the configuration contract. New rules are appended.

1. **No model, no draft.** Model each key reader (relationship, technical depth, cares), the power map and the disclosure boundary before writing (R2).
2. **Re-verify every number.** Stale figures kill credibility.
3. **Mark confidence: fact, inference, guess.** Never fill a material gap with a guess presented as fact (factor 62); cut the line instead.
4. **Never contradict the principal's recorded positions.**
5. **Never cross the disclosure boundary for the room's least-trusted attendee.**
6. **Ground the register in 2–3 samples** of the principal's own writing to a comparable reader (R13); if none exists, say so in the pack.
7. **State the basis (R10) and the drivers** (the 3–5 factors that set the pack's shape) on the pack.
8. **Run `scripts/prep_lint.py` on every draft;** fix each finding or record why it is wrong. The linter is a backstop, not the author.
9. **Deliver assembled packages, never assembly kits:** no brackets for the principal to fill in.
10. **Debrief transcript-primary.** Never derive who said or decided what from a summary; no commitment without an owner and a date.
11. **Profiles belong to one workspace.** Pass the explicit `--context-repo` and `--workspace`; missing or ambiguous ownership blocks profile reads and writes and never triggers a search of other workspaces.
12. **Contribute to a pack another session holds through that session:** `synthesis msg <holder>` with the path and text; it writes the text or releases that one file for you. Never write inside another session's claim; a contribution covers one artifact and nothing else.
13. **Say ready only when it is.** `readiness.py` keeps each deliverable's records; a deliverable is `ready` only with a current check of its material sources and every due prerequisite done, verified or waived by the principal, and a usable one with an unresolved input stays available with that input named (references/readiness.md).
14. **Draft from sources read and recorded.** `brief.py` keeps each source's read time or version and the fact it supports; an early brief names what it has not read and is updated in place once it is read. A file's time is no evidence.
15. **A send is sent when its source shows it.** Draft, staged, approved, sent and acknowledged stay distinct; an approval is of the version the principal read, a principal-only send waits for the principal, and nothing is recorded sent on anyone's word.
16. **A pack others read carries nothing principal-only or restricted, and keeps the readers it was first written for:** write it with `brief.py write --for room` and check it with `prep_lint.py --share`.
17. **Close the loop once.** `brief.py close` writes the decisions and commitments to the owning project once and carries each commitment into the next meeting's dependencies; a summary is never the words said.
18. **Answer the question asked, whole.** `brief.py item` keeps who asked, for whom and when, and the population, systems and proof asked, or that it names none; an answer that covers less is an interim milestone beside the full outcome for each system named, dated or undated with its owner, the missing evidence and the next date to settle it. A reply drafted outside a brief meets the same rule.

## Contents

- [references/requirements.md](references/requirements.md): R1 to R16, the normative content contract. Read it before drafting.
- [references/factor-inventory.md](references/factor-inventory.md): the 64 factors in six groups, marked for sizing, tone, content and risk. Read it in the Model step.
- [references/structures.md](references/structures.md): the structure variants by meeting type, and the capture half. Read it in the Draft step.
- [references/profiles-and-sharing.md](references/profiles-and-sharing.md): section 1, the configuration contract (`python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep/scripts/prep_init.py" resolve --context-repo <abs repo root> --workspace <id>`, and `init` or `add-reader` in place of `resolve`; it prints JSON and exits 2 on any refusal), and shared prep contributions through the board. Read it before any profile operation or shared write.
- [references/workspace-profiles.md](references/workspace-profiles.md): who owns a profile, and what to do with a stray legacy one. Read it when a profile's owner is unclear.
- [references/preserved.md](references/preserved.md): the retired migration and grant procedures, verbatim. Read only to review the change.
- [references/background.md](references/background.md): the 1.0.0 release note and section 4, integration seams with daily rituals, meeting transcripts, OKF and the console. Read it when deciding which skill owns a step.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 1.3.0 text now lives.
- [references/readiness.md](references/readiness.md): the readiness records (`readiness.py`): keys and files, the six states and what ready needs, each command, and each dependency's owner and clock. Read it before preparing work that spans more than the meeting's day, before calling a pack ready, and at each ritual that runs it.
- [references/debrief-loop.md](references/debrief-loop.md): section 3, the debrief loop, moved whole from this file. Read it after the meeting, when a transcript or notes exist.
- [references/prep-loop.md](references/prep-loop.md): section 2, the prep loop, moved whole from this file. Read it before preparing any meeting.
- [references/briefs.md](references/briefs.md): the brief pipeline (`brief.py`): sources and their reads, the early brief, items and facts, the question asked and its answers, staged actions, a room's pack, closing the loop. Read it before drafting a brief or a reply to a decision question, and after the meeting.
- 5. What the skill refuses: below.

## 5. What the skill refuses

- Prep for a reader it has not modeled — no model, no draft.
- Numbers it has not re-verified — stale figures kill credibility.
- Guesses presented as facts — mark confidence or cut the line.
- Prep that contradicts the principal's recorded positions.
- Anything that crosses the disclosure boundary for the room's
  least-trusted attendee.
