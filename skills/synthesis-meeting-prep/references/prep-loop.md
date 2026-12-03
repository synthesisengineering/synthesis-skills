# Meeting prep: the prep loop

Section 2 of SKILL.md, moved here word for word in 2.2.0 to make room in SKILL.md for the binding rules of the
brief pipeline ([briefs.md](briefs.md)); its one link now points to `structures.md`, one folder down, its wording
unchanged. Read it before preparing any meeting. Binding rules 1, 3 and 6 to 9 come from this loop and stay in SKILL.md.
Steps 1a, 2a, 4a, 5a and 6a, the brief pipeline's (the principal's request of 2026-11-30, R13, requirements 3 to 8),
were added after the move.
`<meeting-prep>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.

## 2. The prep loop

For every meeting, in order:

1. **Gather.** Pull the knowledge factors (inventory §4): workspace
   OKF base, prior transcripts with these participants, comms since,
   tickets/commits/deliverables, docs and decks, reader profiles,
   2–3 samples of the principal's own writing to a comparable
   reader (R13 — required; if none exists, say so in the pack),
   external research for new faces, and re-verified numbers.
   Record the basis (R10) as you go — source, date, what it
   contributed.
1a. **Refresh before drafting.** Start from the latest completed workspace sweep, then read again, directly, the
   occurrence, its live thread and the participants' recent messages, and open what could change the decision: the
   document and the tab the agenda names, attachments, comments, tracker rows, decks and the last verbatim record with
   these people, and a primary outside source where the answer turns on a current outside fact. Record each read with
   `python3 -s <meeting-prep>/scripts/brief.py source`: its kind, read time or version, the account that read it and the
   fact it supports. Choose sources for the question, read each with the workspace's own account, and keep restricted
   or private words out of any search outside the workspace. A source the brief needs and has not read yet is recorded
   `--expected`, and the brief names it ([briefs.md](briefs.md), "Refresh before drafting" and "The early meeting").
2. **Model.** Write the audience model first (R2): each key
   participant's relationship, technical depth, and cares; the power
   map; the disclosure boundary. Then weigh the factor inventory and
   name the drivers (§6, factor 63) — the 3–5 factors that set this
   pack's shape. If a factor is unknown and material, say so; never
   fill a material gap with a guess presented as fact (factor 62).
2a. **Keep research, action and decision apart.** Record each agenda item with `brief.py item`: its question, decision
   maker, due time, the deliverable promised for it and the people who depend on it, and whether it was asked for
   (`--asked-by`, `--request`, `--asked-on`, and `--relayed-from` when someone passes it on) or is a contribution no one
   asked for (`--inferred`). Keep the question asked whole, with the population, systems and proof it names
   (`--population`, `--systems`, `--proof`, or `--names-none` when it names none), and give each answer its outcome,
   dated or undated with its owner, the missing evidence and the next date to settle it; an answer that covers less is
   `--interim`, beside the full outcome, and a fact with no outcome is evidence, shown after the answers
   ([briefs.md](briefs.md), "The question asked, answered whole"). Each fact behind it is
   `brief.py fact`, of its own kind: a permission, a proposed outcome, a cost estimate, a planned release, actual spend,
   an acceptance and a publication are different facts, and one measure is never a stand-in for another. Read past a
   quoted reply to the original. A search that finds nothing is `brief.py search` until it ends in a bounded direct
   read or a named gap ([briefs.md](briefs.md), "Research, action and decision").
3. **Size.** Duration, format, prep budget, and energy set the length
   (factors 4, 31, 32, 57). State the sizing in one line on the pack.
4. **Draft.** Pick the structure variant
   ([structures.md](structures.md)), drop inapplicable
   sections, and write to R1–R9: discuss-forward, dense, translated
   accomplishments, strategic altitude, specific credit, grounded
   register, scannable, positive framing. Mark confidence inline —
   fact, inference, guess.
4a. **Write the brief with `brief.py write`.** It writes the header, the usable meeting time, the prep status, the next
   check, what changed since the last version and what waits for the principal, and the evidence behind links, each in
   a block of its own. The purpose and the exact decision or ask lead it; the few facts that change the decision, the
   options, the recommendation, any missing fact that could reverse it and links to finished material are written
   around the blocks ([structures.md](structures.md), "Brief"), and the core stays on one screen. A pack others read is
   written with `--for room`, from the records its readers may read, so nothing principal-only or restricted reaches
   it. An early brief is written with its missing sources named, and updated in place, the same file, once they are
   read ([briefs.md](briefs.md), "The private brief and a room's pack").
5. **Lint.** Run `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep/scripts/prep_lint.py" [--reader technical|nontechnical]
   [--room SIZE] PACK.md` on the draft (one `LINE: CODE: message` per
   finding, exit 1; exit 0 clean). It checks the
   mechanical half of the contract: footer placement, register leaks
   (ticket numbers and infrastructure terms for non-technical
   readers), empty-sentence patterns, name-drop openers, unverified
   numbers, missing basis. Fix every finding or record why it is
   wrong — the linter is a backstop, not the author.
5a. **Lint the brief and each room's pack:** `prep_lint.py --brief` on the brief (its lead, its three status lines and
   its core on one screen: requirements.md, R14 and R15), and `prep_lint.py --share --restricted-term <term>` on any
   pack others read (R16).
6. **Deliver.** The pack plus its capture half, filed where the
   principal's workflow expects it (workspace `meeting-preps/` by
   default, `<date>-<slug>-prep.md`), and the two-line drivers note
   in chat. Never deliver brackets for the principal to fill in —
   assembled packages, not assembly kits.
6a. **Do the preparatory work, and stage what needs the principal.** Within authority, reconcile the figures, inspect
   the demo, test each link with the intended account, check the document version and each reader's access, assemble
   the decision table or write the missing deliverable, each a prerequisite of the readiness records with its evidence.
   A send, share, spend, filing, deploy or credential the principal must make or approve is `brief.py action`: a draft;
   staged, its exact text and readers prepared, with time to review it; approved in the principal's own words; sent or
   done only when its source shows it; then acknowledged. A principal-only send is never recorded as sent until its
   source shows it, and the brief shows it with its deadline and the finished deliverable ([briefs.md](briefs.md), "The
   preparatory work and what waits for the principal").
