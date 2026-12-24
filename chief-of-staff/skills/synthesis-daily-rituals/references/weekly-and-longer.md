# The Weekly Loose-Ends Review, and Quarterly and Longer Reviews

Read when the weekly review is owed (the session-start ritual line or
`ritual_state.py query weekly-review --workspace <W>` says so), and when running a quarterly,
six-month or annual review. `<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`.
`<cos>` is the runtime's copy of synthesis-chief-of-staff, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.
`<meeting-prep>` is the runtime's copy of synthesis-meeting-prep, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder ([day-start.md](day-start.md), its header).

Contents: When the weekly review is owed · Scope · Sources to scan · Classify each item · Output
requirements · Slipped through: the lapse register · Quarterly, six-month and annual reviews ·
Why the weekly review exists.

## When the weekly review is owed

At Friday’s close, run the [per-profile browser-tab review](#friday-browser-tab-review). Check for an unfinished pass during a weekend catch-up, including when the broader weekly review was completed early.

**A workspace worked occasionally owes none.** One whose ritual config sets `quiet_after_days` (an advisory seat, say) is flagged instead when it has gone that many days without a ritual record ([scripts.md](scripts.md)). On 2026-09-02 the principal ruled a daily streak meaningless for such a seat, yet the line counted its weekly review as owed until 2026-10-27, when an action sheet asked the principal to run that seat's rituals and the answer was that the seat need not be worked on most days.

**Owed-weekly gating (replaces the v2.8.0 Friday-only rule).** The review is owed once per week per workspace, anchored to Friday, and tracked as `weekly-review` records in the append-only ritual log. Run `python3 -s <rituals>/scripts/ritual_state.py query weekly-review --workspace <W>`: it answers `owed: false` when the latest review is dated on/after the most recent Friday, and then skip this step silently. When it answers `owed: true`, run the scan below — in whichever ritual notices first (Day-Start Step 1 checks the same condition), in any day-end mode including Quick Close — then record it:
`python3 -s <rituals>/scripts/ritual_state.py record --direction weekly-review --workspace <W> --date <the Friday this review satisfies>`.

**Record the obligation, not the day of the labor.** A review pulled forward to Thursday is recorded with Friday's date, because the marker names the obligation discharged. On 2026-08-20 a review done deliberately early was recorded as 2026-08-20; Friday was 2026-08-21, so every ritual for a week reported the review as owed, inviting either a wasted re-run or a trained-in habit of ignoring the flag. A review run late (Saturday, or Monday after a missed Friday) is recorded with the Friday it satisfies as well. That coming Friday is the one date after today the record takes, and only for a weekly review: any other day ahead is refused, as it is for a day-start and a day-end.

A `synthesis-catchup-ledger` sweep on/after that Friday counts as the week's review (record its date); and if this scan finds 2+ consecutive missed rituals, suggest running that skill — it is the recovery tool for broken cadence. This decoupling exists because a Friday-evening-only review is disabled by exactly the skip it is meant to catch.

## Friday browser-tab review

**When a task ends on any day.** The chat that opened a temporary page can check that page alone. Finish your own hold first. Use the command below with `--ritual task-complete` and today's date. Supply a fresh `--read` for that one ordinary tab in the verified profile. The read uses the same fields as the Friday inventory below, with `tab_count: 1`. You can omit `all_normal_windows` and `window_tabs` for this single-tab check. Check every protection flag directly, including `uploading`, `downloading` and `in_call`. An unknown flag keeps the tab open. This pass never completes a weekly review.

If the result is `reserve`, use `synthesis tabs reserve` for the exact identity. After it succeeds, inspect the live tab again. Put the returned `read_id` on that new tab record, keeping the original reviewed URL and the fresh `current_url` separate. Run the single-tab check again. Never add the identifier to the old read. A new reservation invalidates the previous identifier. On `inspect`, refresh the read. On `cancel`, release the reservation with `synthesis tabs cancel` and preserve the page. On `retire`, retire only the earlier identity. If the board or browser is unavailable, leave the tab open. Only `close` advances to the normal one-tab UI check below. When Claude Code closes its own reserved tab with the extension's close call, the extension's own results [confirm the disappearance](https://github.com/synthesisengineering/synthesis-skills/blob/v5.77.0/skills/synthesis-project-management/references/coordination.md#browser-tabs-shared-by-chats). Everywhere else, use a fresh profile inventory with a second known tab, described there, to confirm it with `synthesis tabs closed --read FILE`. The single-tab read cannot confirm a close.

Keep a pointer for each machine, browser and profile in this workspace’s weekly record. Use that pointer to read the prior completion receipt before a pass and to store the new receipt afterward. Browser and profile names may contain spaces. Pass each identifier as one argument.

Run this pass at Friday's day-end, including Quick Close. If Friday was missed or a profile was only partly reviewed, pick it up at the next Saturday or Sunday ritual. A weekly review completed earlier in the week does not discharge the tab pass. Each browser profile on each machine has its own completion record. Run the other ritual steps while a tab awaits a decision.

**Choose one scope before reading any tabs.** Use the workspace's established browser routing and the principal's profile assignment. In Chrome, check the profile menu in the window and select the matching connected browser. In Safari, check the profile name in the window's profile or Tab Group menu and identify its ordinary windows and groups. A familiar page, window title, color or the account signed in to a website cannot establish the browser profile. If the available browser tool cannot distinguish profiles, use the browser's own UI. Leave an inaccessible or unverified profile open and record the coverage gap. Exclude private and incognito windows and profiles owned by other workspaces. [Chrome profiles](https://support.google.com/chrome/answer/2364824) · [Safari profiles](https://support.apple.com/en-ie/105100)

**Check when the pass is due.** Run `python3 -s <rituals>/scripts/weekly_tabs.py --workspace <W> --browser chrome --profile <id> --ritual day-end` with the verified profile identifier. Use `safari` for Safari and the actual ritual name on a weekend. Pass `--receipt <file>` when this machine, workspace, browser and profile already have a completion record. Use the emitted `scope` in the read below. Keep the receipt and private review notes with this workspace. A profile without a complete read stays open for catch-up.

**Classify tabs from the work they serve.** Keep every tab the principal or an active chat still uses, including a monitor or a reference for an unfinished task. A background tab can still be in use after days. When this chat finishes its task, it can close a tab it used on any day after checking shared use and saving any useful link. The Friday pass covers older tabs left open. Keep ongoing work, drafts, unsaved forms, pinned tabs, active uploads, downloads and calls. Include pinned and active tabs in the count. A title, age, duplicate address or background window is insufficient evidence that a task finished. Save a useful link in the owning project's private notes with a short explanation, or in a bookmark destination the principal uses for that profile and audience. Safari lets a profile choose its Favorites folder. Verify its destination before saving a work link. Keep a tab open if its address contains an access token, if only the page holds unsaved state, or if the intended destination cannot be verified.

**Use one private inventory per scope.** Supply the same command with `--read <file>`. Its JSON has `scope` from the due check, `observed_on` (today's local date), `verified_profile` (the identifier seen in the browser), `all_normal_windows` (true after checking every normal window and group of this profile), `window_tabs`, `tab_count` and `tabs`. Each tab has its window/tab `id`, its `profile`, `private: false` and a `status` of `active`, `draft`, `keep`, `completed` or `unclear`. Work within this profile's private storage. The completion record holds the scope, Friday, total count and popup tab count. It needs no browsing history or page titles.

Read the full tab list and independently inspect normal windows and popup windows in that same profile. Record the tab IDs from the window inspection in `window_tabs`, for example `{"normal":["w1-t93"],"popup":["w2-t94"]}`. Each tab in the full list must appear exactly once across the two lists. Use an empty list only after checking that window type. A normal window can remain open after a popup disappears or vice versa. If Chrome or Safari cannot show both types, the profile is uncertain or the views disagree, leave the review open. Never inspect a private window to fill a gap.

For a completed tab, record the evidence in `completion`, whether anyone still needs the tab in `in_use`, whether it has protected state in `protected`, the reviewed address in `url`, the just-verified address in `current_url`, and whether it is worth saving in `useful`. For a saved useful link, `saved` holds the same `scope`, its actual `location`, the URL read back there, and `read_back: true`. Restore an interrupted pass by rereading its destinations and tabs. An existing saved link can satisfy this check without a second bookmark.

For each tab considered for closure, check `active`, `pinned`, `audible`, `unsaved`, `sensitive`, `handed_off`, `uploading`, `downloading` and `in_call`. Record each flag as false only after verifying it. If a browser cannot report a flag, check that risk directly. Leave the page open when any answer is positive or uncertain. The board also remembers a person’s explicit handoff through `synthesis tabs keep`. Leave these tabs under the person’s control. A handoff of one tab says nothing about another tab with the same address.

For an identifiable tab, include `native: {"kind":"browser.tabs","instance":"RUN","id":42}` from a fresh browser read. The browser lifetime and native ID must match the ones used by the chats. A UI handle or a position in Safari is insufficient. The helper consults both exact and profile-wide holds on the local board, across projects. A chat's own `in_use: false` cannot release another chat's hold. Follow [shared browser tabs](https://github.com/synthesisengineering/synthesis-skills/blob/v5.77.0/skills/synthesis-project-management/references/coordination.md#browser-tabs-shared-by-chats) when opening, borrowing, handing over or finishing browser work.

**Check a new or uncertain connection.** On any day, use the same command with `--ritual client-check` and no receipt. It checks the current chat's route without selecting a browser. A Chrome route marked `device-only` has no verified [local tab profile](https://github.com/synthesisengineering/synthesis-skills/blob/v5.77.0/skills/synthesis-agent-guardrails/references/config.md#keys). Only the Claude Code Chrome extension can report `selection-confirmed`. A confirmed selection alone cannot tell you whether a page has a hold.

To compare two clients, verify the same local profile independently in each. Run the check with `--read` on each client's own fresh inventory as described above. Omit page contents, addresses and titles. Keep the inventory in its workspace. Give the second check `--compare <file>` with the first check's JSON result from that read. It carries fingerprints of the native tab numbers in each window type, tied to the host, profile, browser lifetime and day. Use observations from the same pass. `same-native-tabs` means both reads showed the same native tabs in normal windows and popups. `no-live-popup` leaves popup support untested. Recheck differences before relying on the connection.

For `explicit-tab`, use an explicit hold on the verified tab. For `check-mine`, check `synthesis tabs mine` for the task and take the hold explicitly if missing. For `profile`, protect the whole verified profile while the identity is uncertain. On `wait`, a failed read or a refused hold, leave the tabs alone and resolve the reported conflict or interrupted close. The check records no hold, changes no settings and grants no permission to close a tab. It cannot complete a weekly pass.

For `check-owner`, contact only the listed owners using the existing board. Group tabs from the same task into one question. Record the owners actually asked in the tab's `asked_owners`; `await-owner` carries the open question into the next pass. A chat may explain the unfinished task or release its own hold. If the owner cannot be reached, present one specific tab to the principal. For an untracked or borrowed tab, ask before a close. Keep an uncertain, foreground or unsaved tab open.

**Resume the weekly pass in the reviewing chat.** A Friday or weekend reviewer can finish work on a tab another chat opened once every holder releases it. On `reserve`, use `synthesis tabs reserve` for that exact tab. Check the whole profile again, including popups. Put the returned `read_id` on the fresh tab record. Keep the previously reviewed URL separate from what the browser shows now. Run the same weekly command with today's new inventory. A different chat cannot use your reservation.

On `inspect`, check the missing information, including another identifiable tab in this browser lifetime to verify the result. When that is impossible, leave the tab open. On `cancel`, cancel your reservation and preserve the tab. On `retire`, retire only the identity from before a verified restart. Only `close` advances to the browser action below.

On `reserve-missing`, the browser no longer lists a temporary tab that every chat released. This result gives its native identity. Leave every visible tab alone, even if one shows the same page. Use `synthesis tabs reserve` on the missing identity. A new reader can still block the reservation. If it succeeds, take a new inventory with its `read_id` and a different known tab as the control. Follow the confirmation procedure below. If the missing tab reappears, cancel the reservation and review it from the beginning.

On `verify-close`, your reserved tab is missing from the inventory. Do not click again. Check `synthesis tabs mine`, inspect both window types and [confirm the disappearance](https://github.com/synthesisengineering/synthesis-skills/blob/v5.77.0/skills/synthesis-project-management/references/coordination.md#browser-tabs-shared-by-chats) against your latest reservation and the other known tab. If you lost the reservation identifier, reserve the same identity again and get a fresh read. Leave an uncertain result open. Run the weekly check again after confirmation.

**Act on one tab at a time in the normal browser UI.** For `inspect` or `verify-save`, recheck the live tab or the saved destination. For `save`, save the link and read it back before considering closure. For `close`, recheck the exact profile, window, tab, URL, current use and protected state immediately before closing that tab only. A changed page, ambiguous window, discard-edits alert or changed work state leaves the tab open. Refresh the inventory after each action and verify which tab actually closed. Never use close-window, close-other-tabs or a bulk close. If a tab cannot safely be classified, mark it unclear, finish clear work across the authorized profiles, then ask the principal about one tab and wait for that answer before asking about another. A decision to keep it counts as reviewed.

When the helper says `verify-profile`, read all normal windows and popups of the same verified profile again and set `final_read: true` on that fresh inventory. Save its `complete` result in the workspace. Record counts reviewed, kept, saved, closed and awaiting a decision. On the weekend `already-complete` skips only that same profile. An older receipt without a popup count requires a fresh review. An inaccessible profile remains outstanding. Observer mode may prepare the review and leave changes to its active owner.

A past hold identifies whom to ask. For a completed-looking tab marked `in_use`, record the owner's current answer or the work directly observed during this pass in `current_use_evidence`. Copying an old hold into the inventory leaves the owner question open until someone answers.

## Scope

**Scope: past 14 calendar days.** Look back from today through 14 days ago. This captures the current week + the previous week — enough to surface items deferred across one weekend boundary, which is the typical failure mode.

## Sources to scan (read each one; do not infer)

- [ ] **Calendar Guardian — week and month horizons (v2.20.0).** Part of the owed-weekly review, so a skipped Friday still gets caught by the same gating:
  - **Week ahead:** sweep all configured calendars for collisions, overcommitted days (config thresholds), unanswered RSVPs, and prep-less meetings — while there is still time to move things. Flag every lead-time meeting (`.agents/meeting-preps.yaml`) in the coming week so research that needs more than a day starts early (v2.26.0). Candidates-to-move come with drafted notes, same contract as the nightly review.
  - **Lead times across the coming weeks (R13):** read every owned calendar through the horizon the last lead-times plan
    named (six weeks, and further for the longest known dependency), then run
    `python3 -s <cos>/scripts/occurrences.py reconcile --store <store> --read <the read> --trigger weekly-review`,
    `python3 -s <cos>/scripts/conflicts.py scan --store <store> --read <the read> --owner <this seat>` (each conflict the
    weeks ahead hold, recorded and carried until it is settled, each with its recommended disposition while there is
    still time to move things),
    `python3 -s <meeting-prep>/scripts/readiness.py discover --store <store>`,
    `python3 -s <meeting-prep>/scripts/readiness.py status --record --store <store>` and
    `python3 -s <rituals>/scripts/lead_times.py plan --store <store> --workspace <W> --trigger weekly-review`. The
    review surfaces the first action, its owner and a dated handoff (`FIRST`), each step that must start before the next
    review, each live blocker grouped by its owner (`NUDGE`) and each `GAP`: a meeting three weeks out whose pack two
    reviewers must see two working days ahead is on the list the week its draft must begin, not the week it is due.
    Each step goes into the plan with its date and decay id; record what the meeting needs (`readiness.py promise` and
    `require`) the day it is known, so the next plan dates it.
  - **Month ahead:** scan for anything needing lead time — travel, conferences, deadlines, visits. Any commitment that should start an absence-coordination notification clock (its `notify_on_commit` cohort, or a lead-time deadline inside the coming month) gets flagged NOW; this scan is what makes "people hear as soon as it is known" true in practice rather than in intention.
- [ ] **The pull-request queue for this workspace's own repos (v2.35.0).** Run `python3 -s <rituals>/scripts/pr_queue_scan.py --workspace <W>`. It reads the workspace's `.agents/repos.yaml` — the same declaration the source-code sync uses — and reports, oldest first: review requests naming the principal, their own open PRs, and PRs in the declared repos that nobody else was asked to review (where dependency bots land). **Scope follows the manifest, so each workspace's review sees only its own repos** and no second list has to be maintained. The scan is deliberately NOT filtered by `ritual_sync`: that flag governs whether a working copy is fast-forwarded, which is a different question from whether a repo has a request waiting on a human — skill sources and context repos carry `ritual_sync: no` and still have PRs. It exits 0 always and names every repo it could not read, because **an unscanned queue must never read as an empty one**. Since v2.36.0 the scan dispatches by origin host: `bitbucket.org` repositories are scanned through the `pr_queue` helper the synthesis-bitbucket skill ships, and any other non-GitHub host stays NOT SCANNED with the host named as the reason. Origin: on 2026-08-28 the review reported one waiting-on item past seven days while a review request naming the principal sat 139 days old, unseen — the review had not missed it, it had not looked. The gap was written down that day and stayed open until 2026-09-05 because the day that found it never closed.
- [ ] `daily-plans/YYYY-MM-DD.md` for the past 14 calendar days. In each plan, look for:
  - Drafts (`### Draft N: ...`) without a following `**Sent:**` marker — these are unsent and the deadline already passed
  - Items under `## Priority Tasks → Do today — not negotiable` that lack a completion marker (✅ or "DONE" or strikethrough)
  - Existing `## Carryover open items` / `## Stale targets` sections — these are last week's loose ends that may or may not still be relevant
  - Anything under `## Decisions needed` that did not get a decision recorded
- [ ] Each active project's `CONTEXT.md` "Open Items" / "Decisions Needed" / "Open Questions" sections — flag items whose surrounding text has not changed in 14+ days
- [ ] Each active project's `## Waiting On Others` table — flag rows whose "Last asked" / "Asked at" timestamp is >7 days ago (one full work-week without a follow-up signals the ask got buried or forgotten)
- [ ] `sessions/YYYY-MM.md` for the current AND previous calendar month — scan for explicit personal commitments (the principal saying "I'll do X tomorrow" or "I'll send Y by EOD") and verify each has a matching completion record. Pattern-match on first-person future-tense verbs in the principal's own text, not in quoted teammate messages.
- [ ] **The lapse register's last 14 days** (see "Slipped through" below).
- [ ] **The Stop hook's send-backs this week (v3.5.0).** Run `python3 -s <rituals>/scripts/stop_reprompts.py --workspace <W>`. It counts the replies the Stop hook sent back in the last seven days, by check (shortcut phrasing, unsourced quotes, file links), from the archive `synthesis sessions` keeps, and names the phrase or file that came up more than once. Put the counts in the scan summary. A check that fires week after week points at a habit to fix where it starts (the skill, the instruction or the phrasing that produces it), not at the reply. The principal asked for this on 2026-10-30, after a reply sent back showed up as two drafts; October's first count: 88 send-backs in 11 sessions, 29 of them for "your call".

## Classify each surfaced item

- **STILL RELEVANT** → carry into Monday by appending to Friday's daily plan `## Carried Items` section in the canonical format the cockpit reads. Include: the item description, the original date it surfaced, the original source (which plan / which CONTEXT.md / which Slack thread). This is what Monday's day-start picks up.
- **OBSOLETE** → annotate IN PLACE on the original source file with a one-line reason (e.g., "obviated by Y on YYYY-MM-DD", "stakeholder OOO through Z", "decision moot post-X"). These items stop appearing in future weekly reviews because they're now marked. Do NOT delete — the annotation is the record that the item was triaged.
- **AMBIGUOUS** → surface to the user with a brief context block. They decide carry-forward vs close. Do not guess; for items that touch other people's commitments or strategic direction, the user must be the one to call it.

An item whose date passed with no decision is not OBSOLETE by default: mark it `**Lapsed:**` at its source and give it a register row (Day-End Step 4b) before classifying it. A critical deadline is the exception: it is never marked Lapsed or OBSOLETE; it stays open and leads the plan until evidence or the principal's own words close it ([critical-deadlines.md](critical-deadlines.md)).

## Output requirements

- [ ] Add a `## Weekly Loose-Ends Review` section to today's (Friday's) daily plan. Structure: scan summary at top (count of items by classification + per-source breakdown), then the explicit STILL RELEVANT list (these are what Monday picks up), then OBSOLETE-with-reason list (audit trail), then AMBIGUOUS list (decision queue for the user), then **Slipped through**.
- [ ] If items in STILL RELEVANT need to be tracked across the weekend, populate today's daily plan `## Carried Items` section. (Monday's plan, when created, will pull from there as part of normal day-start.)
- [ ] Annotate OBSOLETE items in their ORIGINAL source files (not in this review section) so they get marked once and stay marked.
- [ ] Leave every changed plan and annotation on disk under this session's claims; Day-End Step 11 publishes the final day-end batch.

**Failure mode to avoid:** writing a `## Weekly Loose-Ends Review` section header without actually scanning the sources. The value is in the scan. If sources have not been read in this invocation, do not write the section — note "Weekly Loose-Ends Review skipped — scan not performed this invocation" in the plan and surface the gap to the user.

## Slipped through: the lapse register

Each workspace keeps a lapse register in its own records (the workspace instructions name the file). It is **permanent history: append rows, never remove or rewrite them.** One row per item that slipped:

- it passed its date with no decision from the principal (**lapsed**), or
- it sat past its date until the principal let it go (**let go after its date**).

Rows are facts, each with a pointer to where the item waited: `| Lapsed | Item | Where it waited | Why it lapsed | Outcome |`. The rows the helper writes (`lapse.py`, Day-End Step 4b) carry two more cells, whom the lapse affected and what can still be done, in a table of their own beneath the first, and name the item by its Decay ID in code at the end of the Item cell (a title's own code is written there between plain quotes, so the one code span such a row holds is the ID); the rows above it stay as they are. What came of a lapse later is a later row for the same item and the same day (`lapse.py --came`): the lapse is one, read by its last row (rows of one ID and one day; for an item with no ID, rows with the same Item cell, Where cell and day). A row added in error is corrected by a dated note beneath the table, never by deleting it.

The weekly review reads the register for its 14-day window and lists every lapse under **Slipped through**, with where each one waited and any pattern that repeats (the same kind of item, the same source, the same day of the week). `python3 -s <rituals>/scripts/lapse_review.py --workspace <W> --as-of <verified-current-date>` prints that section from the register: how many lapses the window holds, what repeats among them (the same item more than once, by the ID its row carries, the last code span of its Item cell, which in a row written by hand is whatever code stands last there; the weekday a lapse was recorded on, the day its row gives, or a place it waited at, three times or more; how many outcomes are still open), then each lapse's row, newest first, as the register has it. A line that cannot be read as a row (its first cell gives no day, or it stands beneath the table under no header of its own with fewer than five cells) is named by its line and never passed over without a word: mend it in a note beneath the table, and give a table of another kind kept beneath the register a header of its own. Why a thing repeats and what to change is the review's to say. Origin, 2026-10-01: an event-bound decision passed with no answer and was logged as "released", which hid the slip from the review it exists to inform.

## Quarterly, six-month and annual reviews

These read the lapse register for their whole window, so a longer review shows what slipped through the cracks and which patterns persist. The principal asked for this on 2026-10-05. No script runs them; `lapse_review.py --window quarter|half|year` (or `--since` and `--until`) reads the register for the window, and whichever session runs one starts from what it prints.

- [ ] Read every register row in the window, plus the weekly reviews' **Slipped through** sections.
- [ ] Group the rows by pattern: the kind of item (acknowledgment, event decision, reply, registration), the source where it waited (a plan section, a context ledger, a thread), the weekday, and what was happening (travel, illness, a launch week).
- [ ] For each pattern that repeats, name one change that would have caught it (a decay tag at creation, an earlier do-by, a calendar block, a delegate), and put it to the principal as a decision. Never change a rule on the principal's behalf.
- [ ] Record the review with the window, counts by pattern and the decisions asked, in the principal's records, and point to it from that day's plan.

## Why the weekly review exists

This step exists because work falls through the cracks during a week. A missed close-of-business ritual means the next day's plan doesn't pick up the open threads from the day before. By Friday, several items can be stranded invisibly. The Friday review catches these BEFORE the weekend disconnects fresh context, and assembles a clean carryover list for Monday.

**Idempotency:** if a Friday review was missed and the agent runs this step on a later weekday, the scan still works because it's date-bounded (past 14 calendar days from today), not weekday-bounded. The Friday-default is about WHEN it normally fires; the scan output is meaningful on any day.
