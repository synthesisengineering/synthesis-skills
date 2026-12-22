# The rituals' order and commands

The principal's day-start, day-end, the syncs between them and the weekly review: close the gap
between what happened and what the principal knows, plan the day, and close it so nothing owed
slips silently. Each workspace runs its own; a project supplement may add repos and channels.

## Procedure

Each ritual's order and commands, with the scripts they run: [references/procedure.md](procedure.md). Read it every time, then the ritual's own checklist.

Read every time, before the ritual's own checklist. Everything from "`<rituals>` is this skill's
folder" to the paragraph about the launcher and the nudge was the Procedure section of SKILL.md
until v3.7.0 (2026-11-11) and moved here word for word, to make room there for a binding rule.
The last paragraph is new in v3.7.0. The paragraph before it, about what other people rely on, is
new in v3.10.0.

`<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`; `<W>` the workspace (its folder under `~/workspaces/`). Scripts run with plain `python3`, standard library only.

**Day-start** ([day-start.md](day-start.md)): `date`; `synthesis who`, `synthesis inbox`; `synthesis doctor`; `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-context-lifecycle/scripts/context_doctor.py" --root <knowledge root>` (exit 0 healthy, 1 defects, 2 cannot tell); `python3 -s <rituals>/scripts/portfolio_review.py` (at most three stale projects as decisions); `ritual_state.py query summary --workspace <W>` and `query weekly-review`; today's calendars read live and `python3 -s <rituals>/scripts/meeting_briefs.py --events <the read> --packs <meeting-preps folder>`, the earliest meeting briefed and surfaced before the sync (required: every meeting the principal plans to attend is briefed before it starts); context optimization; `repo_state.py --workspace-root ~/workspaces/<W> --fetch --ff`; channel sync under the watermark gate (Slack, Chat via `gchat_preflight.py`, email via `mailboxes.py`, documents, meeting transcripts); inbox hygiene; catch-up read with ownership routing, then the rest of the meeting briefs; the forward inventory, readiness records and lead times over the horizon (`occurrences.py reconcile --trigger day-start`, `conflicts.py scan --read <the read>`, `readiness.py discover` and `status --record`, `lead_times.py plan --trigger day-start`: the first action, its owner and its dated handoff into the plan); `pr_queue_scan.py --workspace <W>`; the day plan with decay tags and the briefs linked under `## 📋 Prep packs`; morning messages; `ritual_state.py record --direction day-start`.

**Mid-day sync** ([mid-day-and-modes.md](mid-day-and-modes.md)): every declared surface, every target re-read, the same gate; where the workspace checks conflicts, a read of today reconciled and scanned once a conflict's start has passed.

**Day Sweep** ([day-sweep.md](day-sweep.md)), on demand and as often as asked: `relied_on.py` first; `day_sweep.py plan`;
`sync_watermark.py begin --label day-sweep` and every declared source from its last verified read, sent mail and
recordings (`day_sweep.py recordings`) included; today's and tomorrow's calendars and reminders read live and
`day_sweep.py calendar` against the last read, its briefs built, the inventory and lead times again (`occurrences.py reconcile --trigger sweep`, `conflicts.py scan --read <the read>`, `readiness.py`, `lead_times.py plan --trigger sweep`), `decay_sweep.py --alert` and the travel check; the
inbox cleanup, dry run first; the gate; the plan changed only where something changed; `ritual_state.py record
--direction day-sweep`. No repository is fetched, pulled or pushed.

**Day-end** ([day-end.md](day-end.md)): ask f, q or o; final capture under the gate (a close written after its day begins
its run with `--cutoff <that day>`); source sync; integration sweep; tomorrow's calendar review with the inventory and lead times (`occurrences.py reconcile --trigger day-close`, `conflicts.py scan --read <the read>`, `readiness.py`, `lead_times.py plan --trigger day-close`); `decay_sweep.py` and the send-or-release pass with lapses recorded; lessons keep or drop, then `stray_lessons.py`; the native-memory sweep; `python3 <synthesis-agent-guardrails>/scripts/provenance_scan.py --since <today> <files written today>`; context capture with stamped open items `(as of YYYY-MM-DD, review Nd)`; `ritual_state.py record --direction day-end`, which lists the approval asks that still wait; the weekly review if owed; then `synthesis handoff` per project worked, the records doctor with `--project`, and `repo_state.py --discover ~/workspaces/<W>` for anything stranded.

**Weekly review** ([weekly-and-longer.md](weekly-and-longer.md)), owed once a week: the week and month ahead, with the inventory and lead times over several weeks (`occurrences.py reconcile --trigger weekly-review`, `conflicts.py scan --read <the read>`, `readiness.py`, `lead_times.py plan --trigger weekly-review`), the pull-request queue, the plans of the past 14 days and the lapse register.

**Browser tabs** at Friday’s close or the first weekend ritual with a pending pass: follow the [profile-by-profile review](weekly-and-longer.md#friday-browser-tab-review) in Chrome and Safari. A weekly review already recorded for the workspace can still have a browser profile outstanding.

**Correspondence at opening, mid-day, every sweep and close.** Before reading the plan, record [what each request asks for](day-sweep.md#compare-the-action-itself) from the original conversations and linked lists. Check each later question separately, even in an answered thread. Independently count requests against those conversations. When there are requests, compare the saved plan with `day_sweep.py actions --source-count N --source-actions FILE`, using that count and one ID per request. A missing source read, unmatched action or check of selected IDs alone leaves the ritual partial.

When a conversation contains a later request or an answer in another channel, [match the original message and each reply to the right question](day-sweep.md#match-each-answer-to-its-question). Record the references in the private review before comparing them with the plan.

For an introduction, forward or change of responsibility, [check who owes a reply and who expects it](day-sweep.md#check-who-owes-a-reply-and-who-expects-it) with `--review-from`. When the conversation leaves the recipient unclear, record `unknown` and keep the question open.

For each stated deadline, [compare the saved date and time with the source](day-sweep.md#compare-a-deadline-with-the-original-request) using `--expect-deadline`. Preserve a weekday from the original request. Keep the deadline separate from the next review date.

When updating a daily plan, [compare prior open commitments](day-sweep.md#compare-prior-open-commitments) with `--carry-from`. A promise can still be open even if the thread has gone quiet. Keep the count of newly reviewed requests separate.

[Keep the original conversation with its request](day-sweep.md#keep-the-original-conversation-with-the-request). Use a direct link or the saved record ID. An inbox or empty composer leaves a reviewed request unverified. When another channel supplies the answer, retain both references.

**Desk** (only with a workers registry): `python3 -s <rituals>/scripts/ritual_workers.py coverage` prints the coverage line that opens every brief.

Every script's exact command line, what it prints and its exit codes: [scripts.md](scripts.md).

The v5 install puts the `day-end` launcher (`day-end -q` opens a harness on the ritual) beside the runtime; `install.py --day-end` loads the weekday 16:55 nudge: one fixed banner unless every workspace expected to close today has closed.

**What other people rely on**, in every ritual and every mode: `python3 -s <rituals>/scripts/relied_on.py --workspace <W>` first, after the date at day-start Step 1, before any surface at each mid-day sync and before the mode question at day-end. **A `DOWN` line is the first thing in the plan and in the reply to the principal, before anything else,** the critical deadlines included. It is an incident, so the principal is told first, with who is affected and what the fix is, and the people affected are told only on the principal's approval. Exit 2, a run that never started, or one that printed none of the lines [scripts.md](scripts.md) documents means nothing was checked: that is reported first, in the same place, as not checked, and never read as healthy.

**Critical deadlines** ([critical-deadlines.md](critical-deadlines.md)), in every ritual: `python3 -s <rituals>/scripts/decay_sweep.py --as-of <today> --workspace <W> --alert` at day-start Step 1, at each mid-day sync and at day-end Step 4b. Whatever it lists as critical leads the brief and the plan, and a deadline first seen in the run is classified in that run. `ritual_state.py record` refuses while a critical deadline is past due and open.

**Calendar conflicts** (A62; synthesis-chief-of-staff's `references/forward-inventory.md`, "Conflicts, carried until settled"), in every ritual that reconciles the calendar: right after the reconcile, `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff/scripts/conflicts.py" scan --store <store> --read <the read> --owner <this seat>`, the read saved with its `read_at`. Each open conflict gets its recommended disposition (`conflicts.py propose`) and stands in the plan under `## Calendar conflicts: needs your attention`, by its id, until it is settled ([plan-format.md](plan-format.md)); each step of its follow-through is recorded with its evidence (`conflicts.py step`). Where the workspace sets `conflict_check`, `ritual_state.py record` refuses while one is dropped ([scripts.md](scripts.md)).
