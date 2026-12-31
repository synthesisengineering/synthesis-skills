# Daily rituals — version history and rationale

The operating checklists live in [SKILL.md](../SKILL.md). This file keeps the
release-by-release record of why each rule exists — the incidents, the
design choices, the config schemas each version introduced — so the main
document can stay within the repository's size limit for a `SKILL.md`
(8,000 bytes since v5; 500 lines before it) without losing the reasoning. Newest first.

## The incidents behind binding rules 2, 3, 12 and 16

Moved word for word from the ends of those rules in SKILL.md, to make room there for binding rule 18 (same-day meeting
briefs, [day-start.md](day-start.md), Step 1a). Each rule keeps its words before the passage.

- Rule 2, the declared lists decide: "a judgment layer let a repo drift unseen for six weeks."
- Rule 3, a run proves its own coverage: "2026-09-01: a 09:15 read hid a 09:27 answer."
- Rule 12, a critical deadline is never one item among many: "An enrollment window once closed as one dated row among a hundred."
- Rule 16, what another person relies on is checked first: "A test two colleagues relied on once stopped, unseen through two check-ins."

## v3.35.1 — A fix is there before the reply

[draft-grounding.md](draft-grounding.md), "Investigate First, Ask Questions Later": a reply with a fix goes out once the person can
use the fix where they work. Two sentences changed; nothing moved.

## v3.35.0 — A line for each project's finish

Projects had run for days and weeks on work they gave themselves, and shipped nothing (the principal, 2026-12-26). The
day start named projects that had gone quiet for 30 days, and said nothing of one that was busy every day and closed no
step. `synthesis finish` reads each project's finish line and what it has shipped, and the day start puts its lines in
the plan, the stopped ones first.

## v3.34.1 — An empty archive, and the home folder in a service's check

The released extractor's first read of all three Messenger inboxes, on 2026-12-23, found the archive empty: its panel
holds the grid, and the grid one row with the page's words `No archived chats`. `parse` counted that row as a chat it
could not read. A row that holds the inbox's own empty words and no link, options button or age is now the page saying
the inbox is empty, and `--empty` makes that a complete read. A chat that bears those words as its name is still a chat.

The same evening the doctor's home paths check failed a `relied_on` entry that named its script by the full home path,
and asked for `~`. `relied_on.py` starts a check with no shell, so an entry written that way would have been down for
ever. A `~` that starts a word is now the home folder, put in before the guard judges the words.

## v3.34.0 — Where a reply to a listed message is written and sent

The references on LinkedIn's and Messenger's lists now name the steps for answering a message on either site
(`synthesis-agent-correspondence`, references/linkedin-and-messenger.md): the conversation opened and read, one approval
for the exact words, the send, the read back. The daily read itself still opens no Messenger chat and sends nothing.
3.33.0 was never released.

The first live run of Messenger's extractor through Claude in Chrome, on 2026-12-23, showed that no read could be saved:
the script returned its report as one JSON string, and the browser tool cuts a string at 1,000 characters. It now
returns an object of short strings within that tool's bounds ([messenger-messages.md](messenger-messages.md), step 3).
A read the tool cut is refused, words it withheld are counted and marked, and rows past what one read holds are
counted. LinkedIn's list is saved with the page-text tool, which gave both inboxes whole the same day.

## v3.32.0 — A further heading read by name, the count on a passing result, a link compared by its file

On 2026-12-20 an operations seat ran a full comparison on the released check and reported three limits, each apart
from a missed request. `day_sweep.py actions` now handles all three ([day-sweep.md](day-sweep.md), "Check each
request against the saved plan" and "Compare the action itself").

Twenty-one reminders stood in the plan under headings the check does not read, and each was reported as `unread`.
Six were headings with their fields beneath them and fifteen were list rows. `--read-heading TEXT`, repeated for
each heading, names a further heading to read. A heading is named by its whole text, with its case, its spacing and
the marks around it set aside. It is read at any level and then works as a heading of tasks does, in the plan and in
the `--carry-from` plan. Under it a list row is an entry. So is a heading whose own lines carry a Decay ID, the
named one or a deeper one: it runs to the next heading, and a bullet beneath it is its detail unless that bullet is
an entry with a Decay ID of its own. The result says where each named heading was read (`headings_read`, and `also
read:` in the text output) and names one the plan does not have. An entry under a heading neither built in nor named
is still `unread`, and the comparison still fails.

A separate count found 45 readable entries, three of them with no ID, where the passing result said nothing of
them. A comparison that passes now gives `plan_entries` and `entries_without_id`, and one line in the text output,
when some entries carry no ID. When every entry carries one it adds nothing. What a failing comparison prints is
unchanged.

The exact comparison of 40 rows reported ten differences, and seven were one file written relative to two folders.
A relative link is now compared by the file it leads to, read from the folder of the file its row stands in: the
plan's folder for the entry, the `--review-list` file's folder for the request, and the file named with
`--source-file FILE IDS` for a request given with `--ask`. The link's text, its title, an anchor, an address with a
scheme and every other word are compared as written, so a link to another file and any other difference in wording
still fail. The IDs matched this way are listed under `actions_matched_by_link`.

## v3.31.0 — A missing ID is told apart from a missed request

On 2026-12-19 an operations seat compared two older plans with their requests: nine requests, nine missing IDs, both
times. Both plans were written before requests carried IDs and held their commitments in prose, so the result read as
nine missed requests when the plans may have held all nine. The seat asked for the two to be told apart. When an ID is
missing, `day_sweep.py actions` now counts the plan's action entries and those with no Decay ID (`plan_entries`,
`entries_without_id`), and says whether a missing ID can be one of them. The exit status and every other field are
unchanged: a missing ID still fails the comparison until each entry carries its request's ID
([day-sweep.md](day-sweep.md), "After saving, check the plan against those IDs").

On 2026-12-20 the same seat ran its ordinary day-open comparison: eight requests, two reported missing. Both stood in
the plan with their IDs, under a heading the check does not read. With that heading renamed and nothing else changed,
both were open and the comparison passed. The seat asked for heading coverage to be told apart from a request absent
from the plan. An ID that stands in an entry the check passed over, under a heading it does not read or above the
first heading, is now reported as `unread` with its line and its heading's line, and is left out of `missing`. The
comparison still fails until the check can read the entry.

## v3.26.0 — The day-start sets each refused answer right

The first review of A63 (2026-12-02) found that meeting prep's brief reference asked the day-start to set each `REFUSE`
line of `brief.py status` right before writing the brief, while the day-start's own step to reconcile each brief named
only `UPDATE`, `EARLY`, `HELD` and `APPROVE`. The step now names `REFUSE`, an answer that covers less than its question
asked, which the brief's write refuses, and `LAPSED`, an undated outcome whose next date to settle it has passed, whose
owner is asked again (synthesis-meeting-prep 2.4.0, references/briefs.md, "The question asked, answered whole").

## v3.25.0 — A calendar conflict carried until it is settled

On 2026-12-02 an operations seat reported (A62) that a Monday plan named an overlap between a Wednesday workshop and the
principal's standing 1:1, in prose: both stayed on the calendar, the principal told the other person a minute before the
start, and the Wednesday brief showed nothing open for the missed meeting, though the day-start already asked for each
collision's movable side and the day-end for drafted reschedule notes. Nothing carried the overlap from one ritual to the
next but words. Each ritual that reconciles the calendar now runs the Chief of Staff's `conflicts.py scan` (2.9.0),
given the read it follows, which records each conflict by its id; each open one gets its recommended disposition and
stands in the plan under `## Calendar conflicts: needs your attention` until the calendar shows it settled, read back,
with each person's consent, or the principal decides it, and a missed one names what became of each side until the
replacement promised is accepted. `meeting_briefs.py --store` carries each unsettled conflict, and meeting prep's brief
(2.3.0) carries its own and never says nothing is open while one is. A workspace that sets `conflict_check` has
`ritual_state.py record` refuse a ritual while a conflict is dropped from the day's plan or left without what carries it,
and a clean one past a decision deadline nobody met or while a side of a missed one waits on its disposition. Review
round 1 kept the record possible on the days that need it most: a partial one stands while a side's fate is still
unknown or the calendar could not be read, and a close written the next morning is judged by what was known by its
day's end. Review round 2 let that close record partial over what its day lacked by its end, a recommended disposition
or a read after a start, which nothing done since can give it and a clean close still cannot claim; and a stale read's
refusal and brief line say to save the new read with its `read_at`, since one saved without it proves nothing.

## v3.24.0 — An elapsed day's travel, registered as what it was

On 2026-12-02 an operations seat could not register a real close or day-start (A60): events whose travel was already
over still had to pass the travel check as plans, and a past invitation or block could be changed only by writing it
again, which the seat would not do for validation. The Chief of Staff's travel check (2.7.0) now registers an event
whose travel is over as planned, each fact with its evidence, what it cannot establish named, and no actual arrival
or attendance claimed. `ritual_state.py record` takes that registration: it refuses a clean outcome over facts not
established and records a partial one with their counts, and refuses a result that claims what happened, calls a trip
still ahead of its own clock elapsed, or gives a planned fact no evidence. A past day's registration resolves no trip
still ahead; binding rule 14 holds as written, since an elapsed event no longer lacks anything that can be done.

## v3.22.0 — Lead times: each meeting's work planned back from when others need it

The principal's request of 2026-11-30, through the operations seat (R13, requirements 1, 2, 7, 11 and 12): a brief
opened just before a meeting should say what the room can decide and what still needs attention, while a brief could
predate a decisive message and a promise could first appear after its deadline. Each ritual now reconciles the
calendars into the Chief of Staff's forward inventory (`occurrences.py`, each occurrence known by its provider id),
keeps each meeting's deliverables and what they depend on through meeting prep (`readiness.py`), and plans each step
back from when others need it (`lead_times.py`): through the readers' reading days, each owner's own zone, holidays and
review or approval windows, to a latest practical start, over at least a week at a day-start and six weeks at the
weekly review, each reaching further for the longest known chain of steps. The first action, its owner and its dated
handoff go into the plan with a stable decay id, so a rebooking re-dates its item and never adds a second; a live
blocker is grouped by its owner for one message and nudged once for each date (day-start Step 4, day-end Step 4a, the
Day Sweep's step 3, the weekly review's week ahead). SKILL.md had no room for a binding rule, so the step is in
[procedure.md](procedure.md), which every ritual reads first.

## v3.21.0 — The Day Sweep, a close's logical cutoff, the worker plan, a host's travel, quiet hours

**The Day Sweep** ([day-sweep.md](day-sweep.md)). The principal asked on 2026-11-20, through the personal operations
seat, for a ritual run during the day whenever he asks, more than once the same day, with every configured messaging
surface synced and every configured inbox cleaned, and no repository synced. Built on the mid-day sync and its scripts,
in the order he approved: what others rely on first; every declared source from its last verified read, his sent mail
included; the calendar and reminders of today and tomorrow, reconciled against the last read; the dry-run-first inbox
cleanup; the plan changed only where something changed; each sweep recorded as `day-sweep`. His addendum is part of
it: a private brief with talking points for each newly accepted or self-scheduled meeting, an existing one refreshed,
and for the declared recordings provider a transcription started only where none exists, a running job kept, its
state read back and every gap said, custody and holds honored. `day_sweep.py` plans the sweep, reconciles the calendar
and judges the recordings; it writes nothing.

**A close's logical cutoff.** On 2026-11-24 a close written the next morning read every target through the logical day,
and the gate held each stale against the morning's run start. `sync_watermark.py begin --cutoff <day>` makes the cutoff
part of the run: its windows end there, and its gate asks for a read through the cutoff recorded in this run. A run
begun without one is unchanged ([sync-watermarks.md](sync-watermarks.md), [day-end.md](day-end.md) Step 1).

**The worker plan.** On 2026-11-25 a seat whose workspace keeps its plans as ritual-worker artifacts recorded its
day-start with 0 choices, since the record read only `YYYY-MM-DD.md`, while the plan it named put one. The record now
reads the day's dated plan, the worker plan of its own run and a `--pointer` named as a plan of that day; the sweep and
the plate read the newest day's plans of both kinds, and the plate takes the same pointer (`plate.py --pointer`).

**A host's travel.** On 2026-12-01 a dinner and its group ride were both an outside organizer's; the travel gate could
be passed only by editing a colleague's events or writing times that were not theirs, and the registrar recorded the
morning while the checker refused it. The principal's private cross-reference now carries such a way, its exception
for arriving at the start and a night the host books (synthesis-chief-of-staff's in-person-travel.md); the record
judges any travel result it is handed and keeps the travel facts, partial or clean.

**Quiet hours** (BACKLOG A26, the principal's request of 2026-11-20). The critical alert's spoken line keeps the
principal's audio windows through `synthesis audio`: quiet in weekday working hours, heard in the evening and weekend
windows only while a fresh free/busy read shows no meeting, quiet when the calendar cannot be read; the mute flag and a
timed `audio on --until` stand above the schedule, and banners always post ([mid-day-and-modes.md](mid-day-and-modes.md)).

## v3.20.0 — Same-day meeting briefs at day-start

The principal's request of 2026-11-20, relayed by an operations seat: same-day prep becomes a required day-start
step. After the live calendar read, `meeting_briefs.py` sorts the day's meetings: the ones to brief (accepted, optional
ones included), each existing lead-time pack to refresh rather than rewrite, declined meetings, holds and unclear
attendance listed apart, and a calendar that could not be read reported as a coverage gap, never as a day without
meetings; the earliest meeting comes first. Each brief is built with synthesis-meeting-prep, led by the purpose and the
decision or ask, written as a private note and linked in the plan (day-start Step 1a, with Steps 4, 6 and 8). Binding
rule 18 carries the step; to make room, the incident sentences of rules 2, 3, 12 and 16 moved here word for word, a
move the principal saw and approved before it was committed.

## v3.10.0 — What other people rely on

v3.10.0 (2026-11-12) adds a health check of everything a person other than the principal relies
on. A workspace declares each one as `relied_on` in the ritual config, with who relies on it and
the command that says whether it is healthy, and `relied_on.py` runs them: whatever is down prints
first, a check still running at its timeout is stopped with everything it started, and an entry
that cannot be run as written counts as down. Day-start, each mid-day sync and day-end run it
first, in every mode. A `DOWN` line is the first thing in the plan, under
`## Down: needs your attention`, and in the reply to the principal, ahead of the critical
deadlines (binding rule 16). It is an incident: the principal is told first, with who is affected
and what the fix is, and the people affected are told only on the principal's approval. A test
set up on a principal's own laptop had been given to two colleagues, who came to rely on it. It
stopped when the app that ran it restarted, two scheduled check-ins ran afterwards without looking
at it, and it was found hours later by accident. The rule in prose had not held, so the check is a
command each ritual runs. An autopilot run checks the same at every wake (synthesis-autopilot
4.1.0).

## v3.9.0 — Travel for in-person events

v3.9.0 (2026-11-11) makes travel a mechanical part of the rituals. A workspace turns the check on
with `travel_check` in the ritual config. Day-start, mid-day and day-end then run
`travel_check.py` (in synthesis-chief-of-staff) over that day and the six after, put each flagged
event in the plan under `## Travel: needs your attention`, and read the live source again for the
travel blocks of today and tomorrow. `ritual_state.py record` takes the result as `--travel` and
refuses without it, with one for other days, or while it holds an event that lacks its travel. A
leaving or returning time in a plan or draft comes from a travel block. An evening event 28 miles
from a principal's home had been carried through three plans and a day-start with no way to get
there, and two estimated times had gone out.

The same release reads the plan's choices. The invitation to that evening had been put to the
principal as a bare accept or decline, with no recommendation and no trip, and he said yes.
`ritual_state.py record` now reads the day's plan in each declared plan folder and refuses while an
open item that offers options has no `Recommendation:` line, or, when it is an accept-or-decline or
carries a `Commits:` line, no `Consequences:` line (binding rule 15, `plan-format.md`). A travel
result must also agree with itself: its dates are read as dates, and its counts and verdict are
checked against its events.

## v3.8.0 — LinkedIn messages; deadlines that live in drafts

v3.8.0 (2026-11-11) adds LinkedIn messages as a declared surface: `linkedin_messages.py` reads the
conversation list's saved text, lists the conversations that end with someone else and states how
far back the read went; the `linkedin` watermark moves only with a complete read. Both inboxes are
read, the focused one and the other one, where messages from people the account is not connected
to are filed; each has its own address and its own watermark target. The read opens LinkedIn's
new-message view, because the bare messaging page opens the newest conversation by
itself and marks it read, and it stops at a named day, because the list loads older conversations
for as long as it is scrolled ([linkedin-messages.md](linkedin-messages.md)). A principal had found
messages there that no ritual had shown him. The deadline sweep also reads folders a workspace declares as
`records_dirs` (drafts, a ledger): nine draft files and a ledger carried their own `**Decays:**`
lines and were never read. A plan outranks a record.

## v3.7.0 — Critical deadlines

v3.7.0 (2026-11-11) adds the `**Critical:**` tag for a deadline whose miss cannot be undone. On
2026-11-06 an enrollment window closed with its item still open: seen three weeks ahead, it had
been carried as a line in daily email reviews, one row among two hundred in a decision packet and
one dated item among a hundred, written up as optional, never calendared and never escalated. The
deadline sweep now reports critical items apart from the dated list, leading from seven days out,
due an alert at three days and one day, never lapsed, closed only when a closing mark carries
evidence; it also lists untagged items that read like a critical class. `ritual_state.py record`
refuses while one is past due, refuses a clean outcome over plans it could not read whole, and
needs each workspace to declare its plan folders in the ritual config. The 16:55 nudge sounds the
same alert on a day with no ritual. The rules are in [critical-deadlines.md](critical-deadlines.md).
The ritual procedure moved, word for word, from SKILL.md into [procedure.md](procedure.md) to make
room for the binding rule. `sync_watermark.py` writes its store under a lock: two workers advancing
at once had each rewritten the file from their own reading and lost 27 of 632 advances.

## v3.0.0 — Rewritten for synthesis v5

v3.0.0 (2026-10-05) rewrites the skill in the v5 format: a short SKILL.md with binding rules and
a contents list, and the checklists in files read when each is needed ([day-start.md](day-start.md),
[day-end.md](day-end.md), [mid-day-and-modes.md](mid-day-and-modes.md),
[weekly-and-longer.md](weekly-and-longer.md)). The rituals use the v5 commands: the board
(`synthesis who`, `synthesis inbox`), `synthesis doctor`, the context records doctor and
`synthesis handoff`. Scripts run as plain `python3` on the standard library, with a small YAML
reader so they work on Apple's Python. The acquisition receipts that gated every watermark are
gone (2026-10-01: connector syncs ran but bookmarks stopped advancing), as are the verified
launcher, worker artifact custody, credential-path inventories (the commit check refuses
credential file names instead) and the day-end installer (`synthesis install` lays out the
launcher and nudge). The ritual log and the watermark store move under the v5 home. Day-end
gains the native-memory sweep, the provenance scan and the lapse register. Every rule kept, and
every rule retired with its reason: [coverage-map.md](coverage-map.md).

## Earlier versions

- [version-history-2.27-to-2.45.md](version-history-2.27-to-2.45.md): 2.27.0 to 2.45.1 (watermarks, ritual state, the PR queue, mailboxes, ownership routing, concurrent seats, acquisition evidence).
- [version-history-2.3-to-2.26.md](version-history-2.3-to-2.26.md): 2.3.0 to 2.26.0 (lead-time preps, desk and workers, plan storage separation, Calendar Guardian, day-end closure, cockpit mode, draft conventions) and the rationale notes and principles.
