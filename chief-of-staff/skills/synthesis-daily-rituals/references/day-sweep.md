# Day Sweep

Read when the principal asks for a Day Sweep ("do a day sweep", "sweep everything", "sync and clean up the inboxes"), at
any hour of the workday and as often as asked.
`<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`; `<W>` is the workspace (its folder under `~/workspaces/`).
`<cos>` is the runtime's copy of synthesis-chief-of-staff, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.
`<meeting-prep>` is the runtime's copy of synthesis-meeting-prep, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder ([day-start.md](day-start.md), its header).

What it is · The order · [Correspondence in the daily plan](#correspondence-in-the-daily-plan) · The report and the record · Beside other seats · What it never does · Why.

## What it is

A sweep of everything that came in since the last verified read: the mid-day sync ([mid-day-and-modes.md](mid-day-and-modes.md))
and its scripts, widened to the calendar and reminders of today and tomorrow, the inbox cleanup, a brief for each meeting
that changed, and the recordings that still lack a transcript. It runs on demand and is repeatable the same day: every
window opens at its source's last verified read, so a sweep at 15:00 picks up what arrived after the one at 11:00, and
nothing twice. `day_sweep.py` checks the sources, calendar, recordings and saved actions. The other steps use the
same [scripts](scripts.md) as the mid-day sync.

## The order

1. **What other people rely on, first.** `date`; then `python3 -s <rituals>/scripts/relied_on.py --workspace <W>`. A
   `DOWN` line, or a run that could not check, leads the report, as at every sync. Then `synthesis who` and
   `synthesis inbox`: with other seats live, the sweep runs as below, beside them. Then the sweep's plan:
   `python3 -s <rituals>/scripts/day_sweep.py plan --workspace <W> [--concurrent-seats]`. It lists each source the
   workspace declares or has read, as `READ` from its last verified read, `HELD` where an earlier sweep deferred it
   within the day (an inbox that could not be reached: its window still opens at its last read, so nothing of it is
   lost), or `NEW` where it is declared and never read; then today and tomorrow, whether the inbox cleanup is in scope,
   the recordings provider, travel, and the repositories the sweep leaves alone (`SKIP`).

   Follow each `DISCOVER` line on every sweep. Use the workspace's signed-in
   account to enumerate conversations in its configured scope, including
   direct and group messages. Read recent Slack replies even when their parent
   thread predates the window. For a mailbox or conversation that has never
   been read, use the workspace's backfill bound and report the earliest time
   covered. Keep a partial enumeration visible as a gap in the plan.
   The plan lists each due mailbox and each LinkedIn or Messenger inbox named by
   this workspace’s declaration. A newly included inbox appears on its first sweep.
2. **Every declared source, from its last verified read.** Open the run:
   `python3 -s <rituals>/scripts/sync_watermark.py begin --workspace <W> --label day-sweep`. Read each source the plan
   lists the way the mid-day sync reads it, each `oldest` from `sync_watermark.py window` and each saved read recorded
   with `advance`: Slack (`/synthesis-slack-sync`), Google Chat (`gchat_preflight.py`), each due mailbox through
   `mailboxes.py`, its inbound mail and the principal's own sent mail, every messaging platform and inbox the workspace
   declares (LinkedIn, Messenger, local messages through `synthesis-local-messaging`), meeting notes and transcripts
   (`synthesis-meeting-transcripts`, Step 0), document comments, and the recordings below. Each source keeps its own
   read and custody rules. A source that fails or reads stale is deferred with its reason (`defer`; `unreachable: ...`
   when its transport failed) and named as a gap: its watermark stays where it was, and the healthy sources go on.
   - **Recordings, where the workspace declares a provider** (`"recordings": {"provider": "<name>"}` in its ritual
     settings). List the provider's recordings from that source's last verified read through now, with every recording
     the last sweep left pending, and save the listing: `{"provider", "complete": true, "recordings": [{"id", "start",
     "title", "transcript": "ready" | "processing" | "none" | "failed"}]}`, `complete` only when the listing was read to
     its end. Run `python3 -s <rituals>/scripts/day_sweep.py recordings --listing <it> --workspace <W> --since <the last
     sweep's result> [--holds <file>] [--custody <file>] --json` and save what it prints for the next sweep. `START`:
     start the provider's transcription, then read its processing state back. `KEEP`: a job already runs, so leave it
     and read its state back. `READY`: nothing to start. `HELD` (a hold on that recording) and `OTHER` (another
     workspace's by its custody): nothing is started or saved here. `GAP`: a failure after a sweep started it, a state
     it cannot read, a recording pending before and gone from the listing, or a listing that is not complete; each is
     said in the report, and nothing is started again in a loop. Saving a transcript stays with the workspace that owns
     the recording, under its own custody rules.
3. **The calendar and reminders, today and tomorrow.** Read every calendar the workspace owns live for both days, each
   through its own account's connector, and the principal's reminders, and save the read as day-start Step 1a saves one,
   its `"window"` covering both days and a `"reminders"` list of `{"id", "title", "due", "completed"}`. Run
   `python3 -s <rituals>/scripts/day_sweep.py calendar --events <this read> --since <the last sweep's read, or the
   day-start's> --packs <the workspace's meeting-preps folder>`. It says what is `NEW`, `CHANGED` (moved, newly
   answered, cancelled), `GONE`, `UNCLEAR` (an answer owed: a decision, put with a recommendation and what it costs),
   each `CONFLICT`, the reminders `DUE` and `DONE` since, and a `GAP` for a calendar not read, which is never a day
   without meetings; a day no earlier read covers is first seen.
   - **Reconcile.** An item a reply, a sent message or a completed reminder discharged is closed in the plan with its
     evidence. Flag urgent requests and security notices from what was read. Sound the critical alert:
     `decay_sweep.py --as-of <today> --workspace <W> --alert`; a deadline first seen is classified now
     ([critical-deadlines.md](critical-deadlines.md)). A cutoff written in the plan is the one the original notice
     gives, with its time and zone and the notice linked; a date the plan sets for itself (a working block, a day to
     look again) says that it is the plan's, so the two are never mistaken for each other.
   - **Briefs.** Each `BRIEF` line is a meeting the principal attends that is new since the last read, newly accepted,
     self-scheduled, moved, or on a day no read covered. Build its private brief with talking points through
     `synthesis-meeting-prep`, as day-start Step 1a builds one: the purpose and the decision or ask first, the
     invitation and the agenda read live, the primary sources. `refresh <pack>` updates the pack in place; `write
     <path>` writes a new one; a meeting never gets a second pack. Then reconcile each brief with what this sweep read
     (R13, requirement 4): record each source it read for a brief with `brief.py source`, and run
     `python3 -s <meeting-prep>/scripts/brief.py status --store <store>`. An `UPDATE` brief (a correction, a source read
     again with other words, a missing source now read, or its meeting changed) is written again in place with
     `brief.py write`, and its change, its source and the decision it affects lead the report while the change can
     still help; an `EARLY` brief names the sources it still lacks; a `HELD` or `APPROVE` line goes into the plan's
     tasks with its deadline ([briefs.md](../../synthesis-meeting-prep/references/briefs.md)).
   - **The inventory and its lead times.** Reconcile the same read and plan again:
     `python3 -s <cos>/scripts/occurrences.py reconcile --store <store> --read <this read> --trigger sweep`,
     `python3 -s <cos>/scripts/conflicts.py scan --store <store> --read <this read> --owner <this seat>`,
     `python3 -s <meeting-prep>/scripts/readiness.py discover --store <store>`,
     `python3 -s <meeting-prep>/scripts/readiness.py status --record --store <store>` and
     `python3 -s <rituals>/scripts/lead_times.py plan --store <store> --workspace <W> --trigger sweep`. The sweep's two
     days never take back how far the morning's read reached. A `MOVED` step re-dates its item in the plan; a `LATE` step
     or a `NUDGE` group goes into the report's first lines; a deliverable that reopened is named with why. A meeting new
     since the last read whose work starts past tomorrow is read through its horizon before the plan is trusted. A new
     calendar conflict gets its recommended disposition (`conflicts.py propose`) and joins the plan's
     `## Calendar conflicts: needs your attention` by its id; one whose start has passed is `MISSED` only on a read
     made after it, this one given to the scan with its `read_at`, and then names what became of each side (A62).
   - **Travel**, where the workspace checks it: `travel_check.py` over today and the next six days, as the mid-day sync
     runs it ([in-person-travel.md](../../synthesis-chief-of-staff/references/in-person-travel.md)), with
     `--inventory <store>` so travel follows the principal's actual attendance; an event whose travel is already over
     is registered as planned, and a sweep over its gaps is recorded partial ("An elapsed day" there; A60).
     At opening, sweep and close, compare both reserved legs with their current route readings. Carry a
     shortfall, a stale reading or a setup conflict into the dated plan with the commitment it affects and
     the latest workable departure. Recheck changed conditions before departure. Keep estimated and actual
     arrival distinct. If a trip is imminent, lead with its warnings and the last safe time to act.
     A tentative event can remain undecided. When travel is unresolved, save the checker's complete
     result and record the sweep as partial. In the dated plan under `## Travel follow-up`, list each
     issue exactly as the registrar prints it, one per bullet. Add `Next action:` with a specific
     step and when to take it. Keep the reservations and the reported gaps until verified.
   - **Quiet hours.** Keep the read's busy times for the alerts of the evening: `synthesis audio busy --read <this read>`
     (times only, never a title; [mid-day-and-modes.md](mid-day-and-modes.md), "Autonomous Work and Audio Alerts").
4. **The inbox cleanup, dry run first,** where `~/.synthesis/inbox-cleanup/scopes.yaml` exists:
   `resolve_scope.py --workspace <W> --json`, then the inbox-cleanup skill's sweep over exactly those accounts, dry run
   first, under the rules each account already has. A message that still needs action stays; an uncertain case goes to
   the plan's decisions. Exit 2 from the scope stops this step with its error said, never an improvised account list.
5. **The gate, the plan, the record.** `sync_watermark.py status --workspace <W> --surface <s> ... --targets-from
   <declared.json> --since run` names each source this sweep did not read, until it is read or deferred with a reason.
   Change the day's plan only where the sweep found something: an item closed with its evidence, a new one tagged with
   its Decays line, a decision added, a brief linked under `## 📋 Prep packs`. Nothing is rewritten to show that a sweep
   ran. Then record it (below).

## Correspondence in the daily plan

At day open, each sweep and day close, read the full conversation in the
workspace's verified account. Include read and archived mail, forwards,
introductions, sent mail and replies without a mention. A subject line or a
single product watch can identify a thread to open. Neither establishes
coverage of the mailbox. Keep the account, targets, time window and any
remaining pages or inaccessible sources with the report.

Date the plan for the workday selected by the ritual in the workspace time
zone. Keep future deadlines on that plan. At each sweep or close, update the
same entry for each obligation. Put replies, decisions and actions due from
the principal under `Open Actions`. Put someone else's promise under
`Waiting On Others`. Record what they will deliver and by when. Keep it
open until a later message confirms delivery.

For each entry, name who owes what, who expects the result, the source message
and any stated deadline. For an introduction or a forward, read the addressing
and the request itself. The person who passed it along and the people awaiting
a reply may be different. If the conversation leaves the recipient unclear,
record that question. Keep a deadline's original wording and the date of the
message that gave it. When converting a weekday to a date, verify that they
agree. A saved draft keeps the request open. A thank-you alone creates no action.

A reply may be in a different channel. Link the original ask and the actual
sent reply, then read whether the reply answers that specific question. Mark
only the part it answers as resolved. An unanswered cost or scheduling
question keeps its owner and next action. Check the saved plan before
reporting a clear day. If a source could only be read in part, say what was
checked and what remains unknown.

### Check each request against the saved plan

Before looking at the plan, open each linked priority list in the same
workspace and check the original conversations through this read. Count the
requests in source order. Give each one its own stable Decay ID. Keep an
existing ID for the same ask. One list item can contain several asks.
Read past a reply that answered an earlier question. A new request in that
thread gets its own ID even on the same day. A thank-you alone gets none.

After saving, check the plan against those IDs. For example, a review lists
a request for a time and place, then a question about the entrance. Someone
later asks about access in the same thread.

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-11-13 --plan 2026-11-13.md \
  --source-count 4 --review-list review.md 'Priority replies' time+place,door --ask access \
  --expect door resolved --expect access open --json
```

Use the original Markdown file and exact heading of a flat list. Each comma
starts the next list item. A plus joins separate requests in that item.
Repeat `--review-list` for another list and `--ask` for each other request.
For a mixed or nested source, enumerate each request from the full read
with `--ask` and account separately for any items that need no action.

Supply `--source-count` once for the entire review. In this example, time,
place, entrance and access make four requests. Include answered questions
in the count. Count a request once even when the reply comes through a
second channel. Use the total you recorded before opening the plan.
If the ID count differs in either direction, the command stops with exit 2.
Check the conversations for a missing question or a duplicate. Keep the
review partial until the counts agree and the entries match the evidence.

For a spot check, omit the count. JSON sets `source_count` to `null`.
The `expected` field counts distinct IDs, including any earlier commitments
you asked to check. A successful spot check leaves the full review open.

When an ID is missing, the result also counts the plan's action entries
(`plan_entries`) and those that carry no Decay ID (`entries_without_id`),
and the text output says which case applies. When every entry carries an
ID, each missing ID is a request the plan does not hold. When some entries
carry none, a missing ID may be one of them. A plan written before requests
had IDs can hold every request in prose and still report all of them
missing. Give each entry the ID of its request from the source, then run
the comparison again. The exit status stays 1 until no ID is missing.

A comparison that passes gives the same two counts when some entries carry
no ID, and the text output says so in one line, such as `3 of 45 plan
entries carry no Decay ID.` Every ID compared has its own entry there, so
an entry with no ID is outside the comparison. Read those entries yourself
where one could hold a request. When every entry carries an ID, a passing
result adds nothing.

An ID can also stand in the plan where the check does not read. It reads
entries under a heading for tasks, things waited on or things carried
([decay-sweep.md](decay-sweep.md), "Which headings"). An entry under any
other heading, a draft included, or above the first heading is reported as
`unread` with the line where it starts and the line of its heading, and its
ID is left out of `missing`. The request is in the plan, so it is not a
missed one, and it is neither open nor resolved until the check can read
it. Rename the heading, move the entry, or name the heading as one to
read, then run the comparison again. The exit status stays 1 while any
entry is unread.

**To have a further heading read**, name it with `--read-heading`, once for
each heading:

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-11-13 --plan 2026-11-13.md \
  --read-heading 'Reminders' --review-list review.md 'Priority replies' time,door --ask pass
```

Name a heading by its whole text. Its case, its spacing and the marks
around it (emphasis, a colon, an emoji) are set aside. Part of a heading's
text does not name it. A named heading is read at any level, the plan's
title included. It then works as a heading of tasks does: the entries under
it are compared like any other, a heading of things finished beneath it
still holds none, and a heading you did not name stays unread. Two shapes
of entry are read under it:

- a list row, with a task box or without;
- a heading whose own lines carry a `**Decay ID:**`, as the plan format
  writes a deadline: the named heading itself or a deeper one. It is one
  entry up to the next heading. A bullet beneath it is its detail, such as
  its owner, its source or a note. A bullet that is an entry with a Decay
  ID of its own stays an entry.

Write such a heading's ID line directly beneath the heading, flush or as a
bullet, above its other bullets. An ID line that follows another bullet, an
owner or a note for example, is reported as unread. A deeper heading is
read this way where the named heading is the nearest one that says what its
entries are. Under a built-in heading for tasks, use list rows.

The named headings are read in the `--carry-from` plan too. An open
reminder in the earlier plan is carried like any other open entry, and one
with no Decay ID stops the comparison and gives its line, as under a
heading of tasks. The result says where each named heading was read. JSON
lists each name under `headings_read` with its `lines` in the plan and,
with an earlier plan, its `prior_lines`. The text output prints `also read:
Reminders (plan line 14)`, or `no such heading: Reminders (plan)` when no
heading has that text. A name the plan does not have fails nothing by
itself: an entry it was meant to cover stays unread.

For example, one message asks you to confirm a time, correct a map and send
a badge list. A plan entry titled “Follow up” with the ID `time` can pass a
check for `time` alone. With `--source-count 3`, that same input stops
before the plan comparison. Check the source row as `time+map+badges`. Keep
`time` for the original time request and give the map and badge list their
own entries. Carry each owner, source and deadline with that request.
If the old ID covers the group and its original purpose is unclear, keep
the old reference for review. Verify the split before closing any part.
Run the comparison again against the same source requests.

Check the latest evidence for each request, including replies in other channels.
Record each answer separately. Keep a promise to do something open until it is fulfilled.
When a later request replaces an offer, close the offer with the reply as evidence
and give the new request its own entry with the current owner. Supply
`--expect ID open` or `--expect ID resolved` for each state you established from
the source. A plan can include every ID and still be wrong. A mismatch names the
ID and both states and makes the comparison fail.

### Compare the action itself

A plan can name the right person, cite the right request and reverse what
the person asked. Before looking at the plan, save each request's precise
action in a private JSON file in the same workspace. Give it a stable ID.
Preserve the object, negation and conditions. Read that sentence against
the original. For example, a reply accepts an old map and a later message
asks the team to hold the new one.

```json
{"first":"Approve the old map.","later":"Do not approve the new map."}
```

Count again from the original conversations through the cutoff, including
replies under older messages. Use that count with the IDs in the review.
Keep the source reading separate from the plan and the roles and references
in `--review-from`. Never recompute it from the plan to make an error clear.

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-09 \
  --plan 2026-12-09.md --source-actions requests.json --source-count 2 \
  --ask first --ask later --expect first resolved --expect later open
```

The file must contain exactly the newly reviewed IDs. Earlier commitments
added only by `--carry-from` have their own check. An unreviewed difference
fails the comparison even if the plan and the supplied count agree. Keep the reviewed
sentence in the entry, including any continuation lines. Use separate
labeled lines for roles, dates, IDs, source and evidence. The check ignores
the list number or bullet and folds whitespace. It preserves Markdown,
punctuation and case. The report identifies the affected IDs without printing
the private sentences. A match cannot detect an omission made in every
source read or decide whether a paraphrase is accurate.

**A relative link is compared by the file it leads to.** A request's row
and the plan's row are often read in different folders, where one file is
written two ways: `../../shared/notes.md` in a list two folders down and
`../shared/notes.md` in the plan. Each link is read from the folder of the
file its row stands in. For the entry that is the plan's folder. For the
request it is the folder of the `--review-list` file that gives its ID. For
a request given with `--ask`, name the file its row was read in:

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-09 \
  --plan 2026-12-09.md --source-actions requests.json --source-count 2 \
  --ask first --ask later --source-file lists/week.md first,later
```

Separate the IDs with commas and repeat `--source-file` for each file.
Without it, the links of a request given with `--ask` are compared as
written. Only the destination of an inline link is read this way,
`[text](destination)` with or without angle brackets, up to any `#` or `?`.
The link's text, its title, an anchor, an address with a scheme such as
`https:`, a path from the root and every other word are compared as
written. So a link to another file, a changed link text and any other
difference in wording still fail. Two rows that are the same as written
match as before. JSON lists the IDs matched this way under
`actions_matched_by_link`, and the text output counts them.

**When a saved plan uses different wording**, keep the independent inventory
unchanged. Compare each flagged entry with the original question and any later
reply. A sent answer about timing can leave a room decision open. If the entry
reverses the request or misses a condition, keep the gap open and correct the
plan through its owner. When a reviewer has checked that both sentences mean
the same thing, record that exact pair in the private `--review-from` file.
For example, the later request above could have this review.

```json
{
  "later": {
    "owner": "Editor",
    "recipient": "Printer",
    "source": "request-2",
    "reviewed_wording": {
      "request": "Do not approve the new map.",
      "entry": "Withhold approval of the new map.",
      "state": "open",
      "deadline": "none"
    }
  }
}
```

Repeat the comparison with `--review-from review.json --json` and the same
`--source-actions` file. Supply both roles, the source, each exact sentence,
state and deadline. Use `unknown` for an uncertain role and `none` for a
verified absence of a deadline. For `resolved`, also give the answer's
distinct `evidence` reference alongside `source`. Keep `**Resolved:**` and
`**Evidence:**` in the plan. Explicit state and deadline arguments must agree.

`action_differences` retains every wording difference when a pair is supplied.
`wording_reviewed` lists exact pairs that still match their evidence.
`action_gaps` lists unresolved or stale entries. Changing either sentence,
role, deadline, state or citation requires another check. The tool never
judges equivalence or grants authority to send, approve or close a request.

### Compare prior open commitments

A colleague promised to bring printed copies on Tuesday. No one mentioned
the copies on Wednesday. After saving Wednesday's plan, include Tuesday's
plan in the comparison so that counting Wednesday's messages cannot hide
the missing promise.

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-09 \
  --plan daily-plans/2026-12-09.md --carry-from daily-plans/2026-12-08.md \
  --source-count 2 --ask workshop-time --ask second-room
```

Use the last applicable dated plan in the same folder, including across a
weekend. Count requests from the original conversations independently.
The check adds each open ID from the earlier plan once, even when a new
reply concerns that ID. Previous answers stay closed. With just
`--carry-from`, the check covers the earlier open items alone.

Keep each open item in its own list entry with one distinct **Decay ID**.
An unkeyed entry or open table row stops the comparison and gives its line.
Review those entries against the source before claiming complete coverage.
Leave the original plan intact.

If the promise is open, keep its labeled owner, recipient, source and
deadline. The check flags a missing or changed role and compares the deadline.
Read the original to verify who and where. Use a fresh role review when
someone takes over. When a newer reply changes the deadline, supply
the verified replacement with `--expect-deadline`. If the reply settles
the promise, record the ID with a dated **Resolved:** line and a separate
**Evidence:** line. Check the cited reply even if it came by another channel.

### Check who owes a reply and who expects it

An organizer introduces two guests and asks you to send next steps by
Wednesday. The message leaves the recipient unclear. The organizer also
asks you for an agenda in a different conversation. Only the agenda has a
known recipient. A saved draft cannot settle the first question.

When an introduction, forward or reassignment leaves room to confuse the
two roles, record them from the conversation before reading the plan.
Use the same stable IDs you counted. Keep the review in a private local
JSON file in the correct workspace. Use a neutral filename. Keep names
out of command arguments. For these two requests the file would contain

```json
{
  "next": {"owner": "Principal", "recipient": "unknown"},
  "agenda": {"owner": "Principal", "recipient": "Organizer"}
}
```

In each plan entry, put **Owner:** and **Recipient:** on separate lines.
**Who owes:** and **Who expects:** also work. Use one value per role. For a
group, use one consistent description of the full group. The comparison
uses the exact wording after stripping outer spaces. Preserve the question
in the next action when using the literal value `unknown`.

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-08 \
  --plan 2026-12-08.md --ask next --ask agenda --source-count 2 \
  --expect next open --expect agenda open --review-from review.json --json
```

A later reply might name just the first guest. Read it, keep the evidence
on the task and update the recipient for `next` in the review and the plan.
The organizer still expects the agenda. A carried open task keeps its
earlier labeled roles until a fresh review supplies the replacement.

- `roles_checked` lists the selected IDs. Each needs both fields in the
  review. A role missing from the plan, repeated or different appears in
  `role_gaps` and returns 1. A second entry cannot supply a missing field.
- `clarify` lists roles the source left unknown. A correct record of that
  uncertainty can pass. Keep the task open and verify the recipient before
  preparing a reply. A matching plan grants no authority to send.
- The comparison reports IDs and field names. It checks only the IDs in the
  review file with roles. Read the original conversation to establish who is involved.
  A second file, repeated key, empty value or unrelated ID stops the check.

### Match each answer to its question

An editor answered a check-in by chat. Two days later the same writer
asked for another update by email. The plan needs two requests, one
answered and one open. The status count can look right when the plan
cites the wrong email or a different chat reply.

Read the conversation before opening the plan. In the same private review
file, give each question its own source and include the reply that answered
it. One message may contain several questions. Check what the answer
actually covers before using its reference for more than one.

```json
{
  "first": {"source": "mail-1", "evidence": "chat-2"},
  "later": {"source": "mail-3"}
}
```

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-18 \
  --plan 2026-12-18.md --ask first --ask later --source-count 2 \
  --expect first resolved --expect later open --review-from review.json --json
```

Use a stable local ID or a link to the specific message. For several
messages use a JSON list. In the plan, put each reference on its own
**Source:** or **Evidence:** line in the matching task. Record the date on
a separate **Resolved:** line. Link captions and the order of messages
can change. The destinations must agree. An inbox or composer link cannot
identify an answer. If a link opens the whole thread, use the local
message ID to distinguish replies.

A task may already start with a specific instruction such as
“Answer WhatsApp 124” or “Reply to iMessage 235.” When it has no
**Source:** line, use the exact channel and local message number in
the review. The instruction can follow a bold title. Numbers elsewhere
in the description cannot identify the source.

- `references_checked` lists requests with a reviewed source.
  `reference_gaps` reports missing, extra or different references by ID and
  field. A citation elsewhere in the plan cannot substitute for the right one.
- On a resolved entry, review the source and the answer together.
  Checking only the source leaves an evidence gap. Supplying an
  answer requires a resolved entry.
  Keep a partial answer in the notes and check the remaining request as
  open. Review roles on the same ID when needed. A source alone leaves
  previous role checks in place.
- The command compares the supplied records locally. It cannot read the
  original conversation or establish that a reply kept a promise.

### Keep the original conversation with the request

An inbox link can help someone find new messages. It cannot identify
the question you read yesterday. For example, LinkedIn's
`/messaging/thread/new/` opens a blank composer. It gives the reader
no particular conversation to inspect.

Keep the original message link or a stable local record ID under
`**Source:**` on the task itself. Give each source its own line. Keep it
when moving the task to Answered Questions, alongside the reply in
`**Evidence:**`. If a reply in a second channel answers only part of
the request, keep the remaining action open.

The comparison checks labeled source destinations or, in the absence of
a web link, the exact text on each source line. It also recognizes common
inline links to LinkedIn and Messenger threads, Slack messages, Gmail
conversations and Outlook messages. Keep the whole destination, including
the account, query and fragment. Link captions can change. Use a labeled
record ID for other formats. The command reads no provider and reports
only the task ID and field for a source gap.

- A previous reference missing from the same ID appears in `carry_gaps`
  and returns 1. Another task's link cannot fill that gap.
- With only a recognized inbox, composer or channel link, `source_review`
  identifies the row. For a request selected through `--ask` or
  `--review-list`, this also appears in `unverified_sources` and returns 1.
  When carried solely from a prior plan it is a reminder. A recurring
  instruction to check an inbox can legitimately refer to the whole inbox.
- An entry with no recognized link or label still needs a reader to
  confirm its source. A successful comparison establishes neither access
  to the message nor the accuracy of its contents.

### Compare a deadline with the original request

An email on Tuesday, December 8 asks you to confirm a Thursday workshop
at 14:00 UTC and decide on a second room by Thursday at 10:00 UTC.
A reply in chat confirms the workshop time. The room decision stays open.
Wednesday at 10:00 would be a day early even if both IDs and states match.

Before reading the plan, keep the original wording, the date of the request
and the source reference. Establish which Thursday the writer means.
For the room entry, save a separate `**Deadline:** 2026-12-10 10:00 UTC`
line under its own ID. A **Decays** date can remind you to check a day
earlier. Use the source reading for the comparison.

```sh
python3 -s <rituals>/scripts/day_sweep.py actions --day 2026-12-08 --plan 2026-12-08.md \
  --source-count 2 --ask time --ask room --expect time resolved --expect room open \
  --expect-deadline room 'Thursday 2026-12-10 10:00 UTC' --json
```

Repeat `--expect-deadline` for each request with a deadline, including
promises by someone else. Use the full English weekday when the source
names one. Use `YYYY-MM-DD` for a date alone. Keep the same 24-hour
clock and zone label on both sides when stated. The check compares the
label literally and performs no zone conversion. If the week or time
zone is uncertain, keep the question open. Never guess a date.

To check an explicitly undated request, use `none` with a corresponding
`**Deadline:** none` line. A missing line cannot establish that no deadline
was given. The command checks only the deadlines supplied. It stops on
a source weekday that disagrees with its date. A missing, duplicate,
unreadable or changed saved deadline leaves the review incomplete. In
JSON each requested check gives its ID, expected value and the saved value
or `null` when it cannot identify one valid deadline.

### Keep the evidence with each answer

Give each request a separate entry under the corresponding action heading
with its own `**Decay ID:**` line. To record an answer, keep the ID and add
`**Resolved:**` with the date and `**Evidence:**` with the specific reply
under Answered Questions. A group link, a saved draft or a sent marker
cannot settle the other requests. A missing or unclear ID requires review.
Check what the evidence actually says, who answered and whether it came
after the question. The command checks plan coverage only. It cannot
discover an omitted source or decide whether an answer was sufficient.
If any match remains uncertain, report the gap and record a partial result.

## The report and the record

The report to the principal leads with what needs attention first: a `DOWN` line, a critical deadline, the next brief
due and any decision owed. Then what each source and account gave since its last read, then what the cleanup did per
account, kept apart from the reads, then every gap with its source. A source deferred, read stale or failed is a gap,
never a quiet one.

Each sweep is its own record, as many in a day as were run, and none opens or closes a workday:
`python3 -s <rituals>/scripts/ritual_state.py record --direction day-sweep --workspace <W> --date <today> --mode
day-sweep [--outcome partial] --count read=<sources read> --count gaps=<n> --count cleanup=<accounts cleaned>
--pointer <the session log> [--travel <saved result>]`. Pass the result wherever travel checks apply.
The record holds the counts. The per-account detail lives in the session log it points
to. A source not read makes the outcome partial. The record is held to the critical deadlines, the travel, the day's
choices, its calendar conflicts and its commitments, as a mid-day sync's is.

If registration failed, check the history for that workspace, date and sweep before retrying.
When there is no entry and the saved evidence is complete, retry only registration with the original
workday, counts, session log and saved result. The registrar stamps the actual recording time. Keep
the original read times and watermarks. A new sweep gets its own evidence and record.

## Beside other seats

Under Concurrent-Seats mode ([mid-day-and-modes.md](mid-day-and-modes.md)) the sweep claims only the files it writes,
advances only the watermarks of what it read, folds a peer's artifacts as they are, refreshes a pack inside a live
seat's claim through that seat, and repairs nothing a live seat holds. The plan's `--concurrent-seats` says so in a
line of its own.

## What it never does

- **No repository is fetched, pulled or pushed, and no PR queue is scanned,** beside other seats or not. That is
  day-start Step 3a and day-end Step 2; the plan's `SKIP` line counts the repositories it leaves alone.
- **No day-end close, retention or weekly review.** Each keeps its own routine.
- **No gate is lowered.** A draft waits for the principal's approval of its exact text; a calendar write and a
  destructive action wait for theirs; the cleanup moves to Trash and never empties it.

## Why

The principal asked on 2026-11-20, through the personal operations seat, for a ritual to run during the day whenever he
asks, with every configured messaging surface synced and every configured inbox cleaned and no repository synced. He
approved the proposal the same evening and added two parts: a private brief with talking points for each newly
accepted or self-scheduled meeting, an existing one refreshed and never doubled, and, for the recordings provider of
the personal workspace, a transcription started only where a transcript is truly missing, a running job kept, its
state read back, every gap said, and the workspace's custody and each recording's holds honored.
