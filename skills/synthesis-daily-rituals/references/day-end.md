# Day-End Checklist

Read at day-end. `<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`; `<W>` is the workspace name.
`<cos>` is the runtime's copy of synthesis-chief-of-staff, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.
`<meeting-prep>` is the runtime's copy of synthesis-meeting-prep, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder ([day-start.md](day-start.md), its header).
**Distributed mode (v2.23.0):** each worker runs its workspace's close steps and files a
`day-end` artifact; the desk folds artifacts, runs the guardian review and the publication
boundary, and writes the one close-out with its coverage line
([ritual-worker-contract.md](ritual-worker-contract.md)).

Contents: Day-end modes · 1 Transcript sync · 2 Source-code sync · 3 Integration sweep · 4
Communications: the send-or-release pass (4a Calendar Guardian, 4b deadlines and lapses) · 5
Lessons learned · 5a Native-memory sweep · 5b Provenance scan · 5c What was asked reached a record · 6 Career amplification · 7
Context capture · 8 Skills maintenance · 9 Machine sync · 10 Weekly loose-ends review · 11
Remote readiness and final verification · Publishing at day-end.

## Day-End Modes (v2.14.0) — ask first, every time

**Before the question, in every mode, check what other people rely on:** `python3 -s <rituals>/scripts/relied_on.py --workspace <W>`. **A `DOWN` line is the first thing in the plan and in the reply to the principal, before anything else,** the mode question and the critical deadlines included. It is an incident, so the principal is told first, with who is affected and what the fix is, and the people affected are told only on the principal's approval. Exit 2 means nothing was checked, and that is said in the same place ([day-start.md](day-start.md), Step 1). So is a run that never started or that printed none of the lines [scripts.md](scripts.md) documents: it is reported first, as not checked, and never read as healthy.

Before Step 1, ask the user the one-letter mode question — **f** (full) / **q** (Quick Close) / **o** (observer) — every time, even when a mode seems obvious. If a launcher or opening prompt already named the mode, confirm it in one line instead of re-asking. Record the chosen mode in Step 7.

| Mode | Human moments | Steps run | Steps skipped |
|------|---------------|-----------|---------------|
| **Full** | as written | 1-11 | — |
| **Quick Close** (~10 min; the recommended default for ordinary evenings) | exactly three | 1, 4, 5, 7, 10 (only if owed), 11 | 2, 3, 6, 8, 9 |
| **Observer** | none | per the [Vacation / Observer Mode](mid-day-and-modes.md#vacation--observer-mode-ritual) section | comms + career steps |

**Quick Close's three human moments:** (1) the **send-or-release pass** over all due or overdue decay-tagged items (Step 4) — the step that protects overnight communication timing; (2) **keep/drop** on the day's `## 🌱 Lesson candidates` (Step 5); (3) the **closure read-back** — the agent ends with one on-screen paragraph: "Day closed. N sent, M released, lessons kept: X. Tomorrow opens with Y." Any audio accompanying it stays generic per the alert-confidentiality rules. Everything else in Quick Close runs agentlessly around those three moments. Steps 5a and 5b ride Quick Close too: they are reads and moves, with no human moment of their own.

The Weekly Loose-Ends Review (Step 10) attaches to whichever ritual runs first on/after Friday, in any mode — a Friday Quick Close carries it. Every mode, observer included, records the ritual in Step 7 (`ritual_state.py record`).

## 1. Transcript Sync

- [ ] Open the run: `python3 -s <rituals>/scripts/sync_watermark.py begin --workspace <W> --label day-end`. **A close written after the day it closes** (the next morning, say) adds `--cutoff <the workday being closed>`: every window of the run then ends at that day's last second, so the next morning's messages stay out of its capture, and the gate below asks of each target a read through that cutoff, recorded in this run, rather than a read since the run began (2026-11-24: a close written the next morning read every target through the day and the gate held each stale against the morning's start). Where a morning ritual has already read a target past the cutoff, this run's read through the cutoff is recorded as its receipt and moves nothing back. A close of today, written today, begins without one.
- [ ] **Run `/synthesis-slack-sync`** for final capture of the day. The `synthesis-slack-sync` skill ensures all channels, threads, and DMs are captured.
- [ ] **Google Chat final capture (v2.17.0)** — if the workspace declares `.agents/gchat-sync.yaml`, run the same Chat sweep as Day-Start Step 3b for the day's window (fresh space enumeration through `gchat_preflight.py`, per-target reads and advances, raw sender IDs preserved).
- [ ] **Email + document-comment final capture (v2.19.0)** — when the workspace syncs those surfaces (per Day-Start 3b's declared-set rule): the day's inbound and sent mail, meeting transcripts for any meeting that ended since the last sync, and document comments/engagement for the day's window. Name any surface not swept.
- [ ] **LinkedIn messages final capture** — when the workspace declares `.agents/linkedin-sync.yaml`: the same read as Day-Start Step 3b, from the new-message view and never the bare messaging page ([linkedin-messages.md](linkedin-messages.md)). Its coverage line goes in the day-end record word for word, and its `linkedin` targets are part of the gate below.
- [ ] **Messenger final capture** — when the workspace declares `.agents/messenger-sync.yaml`: the same read as Day-Start Step 3b, from the list's own address and never a chat's ([messenger-messages.md](messenger-messages.md)). Its coverage line goes in the day-end record word for word, and its `messenger` targets are part of the gate below.
- [ ] **Watermark gate (v2.30.0):** the final capture recorded each saved read with `advance`; now run `python3 -s <rituals>/scripts/sync_watermark.py status --workspace <W> --surface <s> --since run` with every declared surface and read target passed explicitly (same rule and same reason as Day-Start Step 3b's gate). The day does not close over a surface or target this run did not re-read: read it or defer it with a reason now.
- [ ] Check the day's open requests against actual replies in every in-scope channel. Carry the owner, source, deadline and any remaining question into the plan using [correspondence in the daily plan](day-sweep.md#correspondence-in-the-daily-plan).
- [ ] Update CONTEXT.md to mark any items resolved by day's conversations (so tomorrow's day-start does not re-propose them).
- [ ] **Agent session transcripts (v3.4.0):** `synthesis sessions sync` exports the last two days' sessions of Claude Code, Codex and Muse into the transcript archive, then copies each workspace's conversation and tool calls to that workspace's sessions repo and pushes it (`synthesis-context-lifecycle`, references/session-transcripts.md). It prints a line per month committed and `<workspace>: <repo> up to date`; a `FAILED <workspace>` line names what stopped that workspace (a refused commit, a rejected push), and nothing is recorded as synced until it clears. With no sessions repo configured it says so, and `synthesis sessions export --days 2` still keeps the local archive current. Claude Code deletes its own copies 30 days after their last use unless `cleanupPeriodDays` is set, so a day-end that skips this for a month loses them.

## 2. Source-Code Sync

End-of-day code sync ensures local main/develop reflects everything that landed during the day and that tomorrow's day-start begins from a clean, current state. Run the same source-code sync as Day-Start Step 3a — same workspace repo list, same fetch + fast-forward semantics, same surfacing of divergence.

- [ ] Publish this ritual session's own source work first: for each repo where this session holds a claim (`synthesis who` shows it), run its required tests, inspect `git -C <repo> diff --cached --name-only`, commit only the paths inside the claim, and push under the repository's branch, review, and deployment policy. Do not touch another active claim.
- [ ] `python3 -s <rituals>/scripts/repo_state.py --workspace-root ~/workspaces/<W> --fetch --ff` for every repo the workspace manifest marks for sync (`<workspace>/.agents/repos.yaml` `ritual_sync: yes`; fallback: the `AGENTS.md` table's Yes rows — the complete set, no activity judgment; v2.12.1/v2.13.0).
- [ ] Surface any branches that are diverged or have local-only commits not yet pushed. These are decisions to make NOW, not at next day-start, so the agent can act on them while context is fresh.
- [ ] Note the day's net change per repo (e.g., "develop +11 commits, includes ticket-id-here"). This summary becomes part of the day-end log and feeds tomorrow's day-start briefing.

This step is intentionally not "merge ready PRs" — that's Integration Sweep below. This step is pure sync: pull latest state, surface divergence, do not modify history.

## 3. Integration Sweep

- [ ] Check PR queue — merge any ready PRs, push to staging.
- [ ] Close GitHub PRs with integration comments (if using adopt-and-adapt pattern).
- [ ] If a new version was deployed to staging or production, follow your team's release notification process. Best practice: list all PRs included, credit all contributors by name and PR number, post to both product and engineering channels. Production deploys need the principal's explicit approval each time; the deploy guard holds the command until they type `approve <code>`.

## 4. Communications — the send-or-release pass (v2.14.0)

### 4a. Calendar Guardian — tomorrow's review (v2.20.0)

Runs first inside Step 4, in **every mode including Quick Close** — the next-day review is the highest-value evening act the ritual performs, and it generates drafts the send-or-release pass below then handles. The review protocol itself lives in the chief-of-staff skill's **Calendar guardian** section; this step is its evening cadence.

- [ ] Review the **next working day** across every configured calendar — and on the last working day of the week, the **weekend too**. Run the full per-entry checklist (real? answered? prepared? outcome? shape? physically possible?) and the whole-day overcommitment check against config thresholds.
- [ ] **Place holds over tomorrow's remaining open windows** per the same-day shield: generically titled, busy, id-tracked in the holds ledger, auto-expiring. Release/move only holds the ledger says the agent created.
- [ ] Conflicts and overcommitment produce **named candidates to move with drafted reschedule notes** — into the plan's drafts region, where this step's parent pass picks them up. A warning without candidates is not done. Each conflict of two meetings is carried by its record, not by these words: the scan below records it, `conflicts.py propose` gives it its recommended disposition, and it stands in the plan of the day being closed under `## Calendar conflicts: needs your attention`, by its id, which is the plan Step 7's record reads; the next day-start carries it into the new plan until it is settled (A62).
- [ ] Anything only the principal can decide → one line each in the plan's decisions region. Tomorrow's calendar picture → the plan's calendar section.
- [ ] **Travel for in-person events** — when the workspace checks travel: run the travel check again on a fresh calendar read for the workday being closed and the six days after (events arrive during the day), work out each flagged event or put it to the principal, read the live source again for tomorrow's travel blocks, and keep the result for Step 7's `--travel` ([in-person-travel.md](../../synthesis-chief-of-staff/references/in-person-travel.md)). An event whose travel is already over is registered as planned, with what cannot be established named and no arrival claimed ("An elapsed day" there): never write a past invitation or block again to pass, and close over such gaps with `--outcome partial`, which Step 7 requires (A60, 2026-12-02).
- [ ] **The forward inventory and its lead times (R13)**, in every mode including Quick Close: on a fresh read of every
  owned calendar from today through the horizon the last lead-times plan named, run
  `python3 -s <cos>/scripts/occurrences.py reconcile --store <store> --read <the read> --trigger day-close`,
  `python3 -s <cos>/scripts/conflicts.py scan --store <store> --read <the read> --owner <this seat>`,
  `python3 -s <meeting-prep>/scripts/readiness.py discover --store <store>`,
  `python3 -s <meeting-prep>/scripts/readiness.py status --record --store <store>` and
  `python3 -s <rituals>/scripts/lead_times.py plan --store <store> --workspace <W> --trigger day-close`. A step due
  tomorrow (`DUE`), a `LATE` one and a `NUDGE` group lead tomorrow's plan, each with its date and decay id; a `MOVED`
  step re-dates its item rather than adding one; a decline or cancellation recorded tonight supersedes the work it
  generated, and a deliverable promised for it goes to the principal as a decision ([day-start.md](day-start.md), Step 4).
- [ ] **Lead-time prep packs (v2.26.0):** when `.agents/meeting-preps.yaml` exists, generate or refresh the prep pack for every flagged meeting whose lead window includes tomorrow — built from the declared `sources` (prior transcript, mandate sources, project contexts), per the v2.26.0 rules and the `.agents/meeting-preps.yaml` schema in [version-history-2.3-to-2.26.md](version-history-2.3-to-2.26.md); the pack states its own basis (which declared sources were read, and the newest source's date). This runs in every mode including Quick Close, because it rides the tomorrow-review that already does. On the meeting's day, the day-start refreshes this pack in place rather than writing another, and briefs every other meeting the principal plans to attend ([day-start.md](day-start.md), Step 1a).
- [ ] **Tonight's briefs through the brief records, and today's meetings closed** (R13, requirements 3 and 9): a pack
  written tonight records each source it reads with `brief.py source` and is written with `brief.py write`, so the
  morning tells a correction from a reread. Each meeting that ended today with a transcript, notes or a summary is
  closed through synthesis-meeting-prep's debrief loop (`references/debrief-loop.md`, step 6): `brief.py capture` for
  each decision and commitment, then `python3 -s <meeting-prep>/scripts/brief.py close --store <store> --key "<account>|<id>" --project <the owning project's folder>`,
  which writes them once to that project and carries each commitment into the next meeting's dependencies.

### 4b. Deadlines, sends and lapses

- [ ] Run `python3 -s <rituals>/scripts/decay_sweep.py --as-of <verified-current-date> --workspace <W> --alert --json` (or name the roots: `--plans-dir <declared-daily-plans-directory>`, repeated, and this workspace's `--artifacts-dir` when applicable). **Critical deadlines first:** every item under `critical` is handled by [critical-deadlines.md](critical-deadlines.md), leads tonight's brief and tomorrow's plan, and takes none of the outcomes below; one past due stops Step 7's record until the principal answers. Collect every unresolved `**Decays:**` date on or before today across the complete declared plan/archive scope, with **no lookback cutoff**, plus unanswered threads from today. Source boundaries, carry-forward identity and outcome rules: [decay-sweep.md](decay-sweep.md).
- [ ] Read the returned source items and reconcile their current outcomes. `BLOCKED` (exit 2) or any unscanned source is an explicit coverage gap, never an empty pass; due items remain visible alongside gaps. Continue reviewing recovered candidates and running the remaining ritual steps, while recording the incomplete sweep; the gap blocks a clean sweep/closure conclusion, not all ritual work. `REVIEW` requires the decisions below. Only a complete, reconciled scan can support a clean closure; the helper's exit 0 grants no send authority. Workers report their own coverage in existing artifacts; the desk reports missing worker coverage without reading across workspace boundaries.
- [ ] For each item, one of three outcomes — nothing decay-tagged carries silently past its date: **send now** (with the user's one-tap approval; nothing sends without them), **re-date** with a stated reason on the Decays line, or **release** (strike through with a one-line why).
- [ ] **Read the sweep's other lists.** `untagged`: each open commitment of the newest plan with no date and no park gets one or the other before the plan is saved. A due item marked `unannounced` passed its date with nothing written: it is the first to be marked Lapsed or decided. `no_id`: an open dated item with no Decay ID gets one where it sits. `owed`: a ledger's open rows, those with no date first and then the oldest; the count goes in the plan and the oldest come into this pass. What each reads and lets pass: [decay-sweep.md](decay-sweep.md), "What else the sweep reads".
- [ ] **A critical deadline never lapses and is never released on an agent's judgment.** It stays open until a closing mark carries `**Evidence:**`: a confirmation, or the principal's own words quoted with the time.
- [ ] **Lapses are recorded, never relabeled.** When a decay-tagged item, a decision or an owed reply has passed its date with no decision from the principal, it **lapsed**; it was not released. Record a dated item's lapse in one step: `python3 -s <rituals>/scripts/lapse.py --workspace <W> --as-of <verified-current-date> --id <Decay ID> --why "<why it lapsed>" --affected "<whom that affected>" --still "<what can still be done>"` (`--at <file>:<line>`, as the sweep prints it, for an item with no ID; each mark it writes moves what stands under it down a line, so take the next item's line from the sweep again, or from the refusal, which says where that file's items now stand). It appends one row to the workspace's lapse register, the file the ritual config names as `lapse_register`, and writes `**Lapsed:** YYYY-MM-DD — <why>` on a line under the item's Decays tag. The three answers are yours, grounded as any draft is; the row's outcome reads `open` unless you give one (`--outcome`). It refuses, with both files as they were, a critical item, a date that has not passed, words that say nothing, and a gap of the sweep where a copy of the item could stand: mend it first, since a row is permanent and is not written from a reading that is not whole (a gap the sweep ties to another item, and a declared folder that holds no file, do not stand in the way, and it says how many it passed). Where the item is already marked and the register has no row that names its ID, look in the register: a row written by hand may name it in words, and only if none does is `--row-missing` given. Where an item with no ID has a row of its title at another place (another line of its plan, or another plan that carries a copy of it), the helper asks which it is and does not guess, whether the item is still to be marked or already marked: `--row <line>` where that row is this lapse's, `--row-missing` where it is another item's; a row whose line still holds a marked item of that title is that item's, and `--row` naming it is refused. If it exits 1 the row is written and its message says what is not: run it again with `--row` and the line it names, which writes the mark alone, or look at the row it names before anything else is written there. **What came of a lapse later** (sent late, answered, let go) is said with `python3 -s <rituals>/scripts/lapse.py --workspace <W> --as-of <verified-current-date> --id <Decay ID> --came "<what came of it>"`: a row is never rewritten, so this appends a row for the same lapse, and the reviews read a lapse by its last row. Where the rows it finds are those of more than one item (each mark moves what stands under it, so a second item can lapse at a line a first one lapsed at), or the line it is given now holds another item, it lists the lapses and takes `--row <line>` to say which. A thing that lapsed and is no dated item (a decision, an owed reply with no tag) is marked where it sat with `**Lapsed:** YYYY-MM-DD — <what lapsed, and where it waited>` and given its row by hand, in the register's cells. Keep "released" for an explicit decision to let something go. An item that sat past its date until the principal let it go lapsed first and was let go after: record the lapse if it is not recorded (`--outcome "let go after its date"`), or say what came of it if it is (`--came "let go after its date"`), and mark the item `**Released:**` at its source as their decision. **The register is permanent history: append rows, never remove or rewrite them.** The weekly and longer reviews read it ([weekly-and-longer.md](weekly-and-longer.md)).
- [ ] Post end-of-day status updates; send appreciation for the day's contributions (grounded per the appreciation rule in [draft-grounding.md](draft-grounding.md)).
- [ ] In Quick Close this pass is human moment #1: it caps at the tagged set plus a one-line "anything else you want to send tonight?" check.

## 5. Lessons Learned

Every lesson is its own file in the knowledge repository's `lessons/`, where later sessions search. A project record may tell the story; it links to the lesson rather than holding it (2026-11-02: a sweep found 165 lesson sections and 71 **Lesson:** lines in project records with no link to a lesson file).

- [ ] **Curate the day's `## 🌱 Lesson candidates` (v2.14.0):** present the accumulated one-liners from today's plan; the user answers keep/drop per line. Each keeper becomes a file in `lessons/`, linked from where it came up; a keeper that is a fact about one project, not a lesson, goes to that project's REFERENCE.md. Drops get struck through in place. In Quick Close this is human moment #2.
- [ ] Document any additional reusable lessons in `lessons/` (patterns, mistakes, solutions that apply beyond this session).
- [ ] **Find lessons written outside the folder:** `python3 -s <rituals>/scripts/stray_lessons.py --since <last day-end date> --repo <each knowledge repository>` prints each lesson heading or **Lesson:** line added to a project record since then whose section links to no lessons folder. Move each into `lessons/` and link the section to it; a lesson from a workspace-private record goes to the personal lessons folder too, with client detail kept or removed by the principal's own rule, and the record stays where it is. Leave a line that is not a lesson.
- [ ] Update project REFERENCE.md with any new stable facts discovered today.

## 5a. Native-Memory Sweep

Native memory stays ON in every harness as a capture buffer; synthesis records are authoritative and win any conflict. This step moves what the harnesses remembered today into the records. Listing the stores is one command, so there is no script.

- [ ] **List what changed since the last close** (the session-start ritual line names the last day-end date):
  `find ~/.claude/projects/*/memory ~/.codex/memories -type f -newermt "<last day-end date>" 2>/dev/null`
  Claude Code keeps one store per project folder (`MEMORY.md` plus topic files); Codex keeps `~/.codex/memories/` (`MEMORY.md`, `memory_summary.md`, `raw_memories.md`, rollout summaries). Muse has no memory store to sweep; do not invent one. Whether DeepSeek Harness, OpenCode and Google Antigravity keep one has not been checked. A store that is missing, moved or unreadable is reported as a gap, never as "nothing new".
- [ ] **Read each changed entry and decide whether it is durable.** Route durable ones by kind: reusable lessons to the personal lessons folder, project facts to the owning project's REFERENCE.md, voice and drafting patterns to the owning private skill, workspace-private content to that workspace's records (its deletion unit). Contracts, pay and equity, hiring and negotiation, termination, reviews about the principal, IP assignments and dispute evidence always go to the personal records, even from a workspace store. Unknown ownership stays a decision for the principal.
- [ ] **Archive first.** Before writing any derived entry, copy the raw memory text as it is into the destination project's `resources/memory-archive/<harness>/<date>.md`, then write the canonical entry, then check both landed. Exact text already in the records is not written twice. An entry that contradicts a canonical record never overwrites it; it becomes a decision. A candidate for public writing is a publication decision, never an automatic edit.
- [ ] **Never delete, edit or empty a raw memory file, and never turn native memory off** to make the sweep tidier. A harness session that is live now may still be writing its store: read it again at the end of the ritual, and leave anything written after that for tomorrow.
- [ ] Report counts only in any alert: "memory sweep: 2 stores changed, 3 entries recorded, 1 decision".

## 5b. Provenance Scan

A quote or timestamp written into a record must come from something a tool actually read. An agent once fabricated a chat message by tweaking a real message's timestamp.

- [ ] Run `python3 <synthesis-agent-guardrails>/scripts/provenance_scan.py --since <today> <today's transcripts, daily plan, and the CONTEXT.md and session logs written today>`, with `--records <folder>` for each plan folder the workspace declares (`plans_dirs` in the ritual config) that is not named `daily-plans`, `ritual-workers` or `drafts`: a plan kept somewhere else is a record too, and the line the scan ends with says how many records it read. A record it names as unreadable was not checked: read it another way, or take what is not a record out of that folder. Each Slack timestamp written today must match a synced read; the scan names every one that does not. Fix or remove each named line before the close (correct it from the source, or mark it unverified); never "fix" it by inventing a source.

## 5c. What Was Asked Reached A Record

Applies where the workspace's ritual config has `"prompt_reconcile": {"records": ["<folder of project records>"]}`
(with `"from": "YYYY-MM-DD"` for the first day it applies: turn it on from the day after the upgrade that brings it,
since a session exported before then keeps the kinds its records were given). Only leaving the key out, or `false`,
turns it off: any other value that is not that setting (`null`, `0`, `{}`, a folder outside a `records` list), and a
`from` that is not a day written `YYYY-MM-DD`, is refused when the day-end is recorded, with the value named.
The principal should never have to say "make sure nothing is lost": every prompt they typed today is in the
transcript archive, and a record accounts for one by citing it.

- [ ] Run `synthesis sessions prompts --workspace <W> --date <today> --records <each folder the config names>`. It first copies every transcript written since the day began, and stops, listing nothing, while one that may hold the day's prompts is not copied (`synthesis doctor` says how each is cleared). Then it lists each prompt of today's that no record cites, as `<harness> <session> --seq <n>  HH:MM  <first words>`, with as much of each session's id as tells it from the others (eight characters, or more), and says under which folders it looked. That name opens the prompt and is no citation.
- [ ] For each line, open it with `synthesis sessions show <session> --seq <n>`, which prints the whole prompt. Where its substance is in a record, cite it there as `<harness> <session> #<n>` (or `#<first>-<last>` for a stretch one entry covers). Where it is not, write the record first: the request into the plan with its tag, the decision or correction into the project's session log. The listing, its JSON answer and the list the record prints when it refuses name a prompt with `--seq`, so no copy of them accounts for anything: a citation is yours to write, and it says the record accounts for that prompt. Never cite a prompt in a record that does not hold it; to note that prompts are open, give their number or their names as listed.
- [ ] Record the day-end. The record runs the same listing itself: a clean close is refused while any prompt is left, `--outcome partial` records the day and says how many are open, and nothing is recorded when the listing cannot be made, or when its answer is not the listing's own: one that is for another workspace, day or set of folders (each folder by its real path, links followed, which is how the listing reads and names it and how the record reads the config's; a folder the config writes from no fixed place, such as `kb/records`, is refused), that leaves a field out, or whose exit status, count and list of open prompts disagree (an exit of 1 with none open, an exit of 0 with one open, more open than typed, one listed twice).

## 6. Career Amplification

- [ ] Review today's work for content opportunities: blog posts, articles, videos, talks.
- [ ] Note ideas in a running list (see thought-leadership writing skill for the full workflow when ready to write).
- [ ] Themes to watch for: novel patterns, hard-won solutions, process innovations, team dynamics insights, industry observations.

## 7. Context Capture

**Date discipline (matches Day-Start Step 1 and the global agent rules).** All session-log entries and CONTEXT.md updates written tonight MUST use today's verified date—not a date inferred from session continuity or memory. If the conversation has been running for multiple days, the agent's sense of "today" may be wrong by hours or days. Re-anchor before writing.

- [ ] Run `date "+%Y-%m-%d %H:%M:%S %Z (%A)"` once at the start of this step. Use the output as today's authoritative date for every file write that follows. (If `synthesis-checkpoint` is loaded, invoke it instead — it does this anchoring plus a git-log cross-check.)
- [ ] For each project worked on today: append a session-log entry to `sessions/YYYY-MM.md` with today's verified date in the header. Format the date as ISO `YYYY-MM-DD` (e.g., `## 2026-05-27 (Wed) — Day-end summary`).
- [ ] Update CONTEXT.md. Refresh the "Last session" field with today's verified date and update "Recent Sessions" with a one-line summary. **Every live entry in an open-items section carries its own age:** stamp it `(as of YYYY-MM-DD, review Nd)` when you write it, and re-stamp it only when you have actually re-checked it — a stamp advanced without a check is a false receipt, which is worse than an obviously old one. Entries that are genuinely done are closed out into `sessions/YYYY-MM.md` — write them there, verify they landed, then remove them from CONTEXT.md. `context_doctor.py` reports a stamped entry as `item-currency` once it passes its review horizon (14 days when `review Nd` is omitted); match the horizon to the item — owed work at the default, backlogs and wishlists at `(as of YYYY-MM-DD, review 180d)` — and park a settled decision under a decisions heading, since the section heading is what the checker reads as owed.
- [ ] Update MEMORY.md if current state info is stale (version numbers, environment status, team assignments).
- [ ] Update `last_session` date in `index.yaml` for each active project worked on today — use today's verified date. Where the index is generated from each project's own status, update the project's own status line instead.
- [ ] **Local context gate:** run `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-context-lifecycle/scripts/context_doctor.py" --project <path>` for every project worked today. Exit 1 names the file and the defect; fix structural defects before the close. Exit 2 (cannot tell) is never a pass.
- [ ] **Record the ritual (v2.28.0):** `python3 -s <rituals>/scripts/ritual_state.py record --direction day-end --workspace <W> --date <logical workday> --mode <mode> --outcome <outcome> [--count k=v] --session <this session's id> [--pointer <session log>] [--travel <travel.json>]` (`--travel` where the workspace checks travel: the result's first day is the workday being closed). **`--date` is the workday being closed, never inferred from the clock** — closes are routinely written the next morning, and one person's workspace workdays open and close at different times. Records are structured data capped at 2048B so the append stays atomic under concurrent seats; the narrative belongs in the session log the `--pointer` names. Every mode records, observer included; day-start uses `--direction day-start`. Outcomes: clean, complete, completed, success, partial, failed, skipped, blocked, degraded; an unread or failed surface makes the run partial, never clean. The record is refused while a critical deadline is past due and open (each is named), and a clean outcome is refused over plans the sweep could not read whole. Where the workspace checks conflicts, it is refused while a calendar conflict is dropped from the day's plan or left without what carries it, as at day-start ([day-start.md](day-start.md), Step 8); a close written after its day is judged by what that day's end knew, so a conflict that lacked its recommended disposition or a read after its start by then holds back only a clean close, and a partial one names it. A `--date` after today is refused too, since nothing has been typed, planned or decided on a day that has not come: a workday is closed on that day or later, never ahead.

- [ ] **Say what still waits for the principal's approval.** After it records a day-end, `ritual_state.py record` prints `approval asks still waiting: none`, or the count and one line for each ask in every chat on this Mac: its project, its kind, how long ago it was asked and when it ends, never its text or its code. Put those lines in the closing reply: each is answered in the chat that asked, and it ends at the time its line gives: an ordinary ask waits a day from its filing, and one tied to the moment waits 15 minutes from its telling. `not known` means this shell cannot read them: say that, never "none". They are printed and never recorded, since an ask may be another workspace's.

At close, pass the principal's private walk and travel-block records to the checker. A host program and the principal's
reservation can cover the same outing. A dinner invitation can rely on the two private blocks the principal confirmed.
Keep the source and both legs in the saved result. An independent conflict still needs a decision. For an elapsed trip,
record the plan and any missing facts. [Travel checks](../../synthesis-chief-of-staff/references/in-person-travel.md)

Use the verified return block to tell when the whole office visit ended. If the check ran and a travel issue remains,
record the close as partial. Copy each issue the registrar prints under `## Travel follow-up` in the dated plan and
write the specific next action on a `Next action:` line. Retry when the evidence changes.

## 8. Skills Maintenance

- [ ] If any installed skill copies changed, check whether those edits need to be synced back to the source repo. `synthesis doctor` reports installed files that differ from their source.
- [ ] If skills were updated in source repos, verify they were installed in each harness that uses them.

## 9. Machine Sync

- [ ] If work moves to another Mac tonight, run the leave procedure in `synthesis-machine-sync` (handoff per project, then the strand scan). For config and repository sync across Macs, run `synthesis-mac-sync`.

## 10. Weekly Loose-Ends Review (owed weekly — v2.14.0)

- [ ] On Friday and at weekend catch-up, check each assigned Chrome and Safari profile using the [browser-tab review](weekly-and-longer.md#friday-browser-tab-review), including in Quick Close. Assess this separately from the general weekly-review marker.

- [ ] If `ritual_state.py query weekly-review --workspace <W>` says `owed: true`, run the review in [weekly-and-longer.md](weekly-and-longer.md), in any day-end mode including Quick Close, and record it.

## 11. Remote Readiness and Final Verification

**This step is mandatory and is the final mutating day-end step.**

- [ ] Re-read the board (`synthesis who`). Do not mutate paths held by another active session; report them as active local work rather than defects in this ritual.
- [ ] Publish every source path owned by this ritual under its repository policy (Step 2). Inspect status and the staged index before each exact-path commit; run required tests and normal hooks.
- [ ] For every project worked today, run `synthesis handoff -m "<generic message>"`. It commits and pushes only the records inside this session's claims, and refuses dirty or unpushed records rather than reporting ready. Read its report; a refusal names what to fix.
- [ ] Run the context records doctor with `--project <path>` for each of those projects. Require exit 0.
- [ ] Run the strand scan across the full workspace: `python3 -s <rituals>/scripts/repo_state.py --discover ~/workspaces/<W> --fetch`. Every path owned by this ritual must be clean and upstream-current. Dirty state protected by another active claim is reported and left untouched.
- [ ] Verify intended remote heads independently (`git -C <repo> status -sb` shows no `ahead`). The day-end outcome is `clean` only when these gates pass. If Step 7 already recorded `clean` and a gate here fails, append a corrected record (`ritual_state.py record --direction day-end ... --outcome blocked` or `partial`, same `--date`): the later record wins, and the log is never edited. Leave the local recovery state intact.

This gate distinguishes incomplete publication from legitimate parallel work. It never sweeps another session, discards local changes, bypasses hooks, or turns a local-only pass into a cross-machine claim.

## Publishing at day-end

Day-start, mid-day sync, and observer mode leave their writes on disk. They do not commit or push merely to preserve same-machine continuity: on one Mac the files are the handoff, and every supported harness reads them. Day-end and an explicit move to another Mac publish the batch.

Publish source paths first under each repository branch, review, test, and deployment policy. Then hand off the project records with `synthesis handoff`. Before each source commit, inspect the full staged index and include only paths inside this session's claims: another session may have staged its own work in the same index (`git add` adds to whatever is there), so commit with explicit paths. Never use broad staging, never touch another active claim, never bypass hooks, and never retry a refused commit with `--no-verify`. Leave a `.git/index.lock` you did not create where it is and report it. If the remote moved ahead, fetch and push only as a fast-forward; on divergence leave the local commit and report it; never rebase or force-push on its own. With the network down, keep the local commit and report it unpushed; a rerun pushes it. Judge a commit by `git log` and `git status`, not by the absence of an error line.

Commit messages follow the global hygiene rule: generic in public and private repositories, with no sensitive names, titles, rationale, or prior values. Git history is not a session transcript.

Remote publication is complete only when the context records doctor passes for each project, intended remote heads are verified, and no claimed record is left dirty or unpushed.
