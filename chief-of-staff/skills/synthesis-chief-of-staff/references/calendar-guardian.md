# Calendar guardian

The calendar guardian (v1.1.0) as written in 1.3.0: look-ahead horizons, the next-day review, the same-day shield with its holds ledger, and the config keys; and, since 2.5.0, the execution-time plan. The daily-rituals skill runs it on its cadence; this file owns what each pass checks.

Contents:
- Calendar guardian: the three parts and who owns the cadence
- The horizons: next working day, week ahead, month ahead
- The next-day review: checks 1 to 8, including the overcommitment check and the day's execution time
- The same-day shield: hold events, the `holds_state.py` commands (recurring instances included), the append-only ledger, expiry, routing
- Changing a recurring series: preview occurrence by occurrence, split rather than move, read back
- Execution time: the weekly plan of blocks with `execution_time.py`, its output, what it counts, and what follows approval
- Config keys: the `calendar_guardian` and `execution_time` blocks

## Calendar guardian (v1.1.0)

A human EA team working around the clock would not *check* the calendar; they
would *hold a perimeter* around it. Guardianship has three parts — look-ahead
at fixed horizons, active defense of open time, and a quality bar applied to
every entry — and it runs on the daily-rituals cadence (day-start and day-end
steps reference this section; the rituals own *when*, this section owns *what*).

### The horizons

Each horizon answers a different question. Do not blur them.

| When | Horizon | The question |
|---|---|---|
| Every day-end | The next working day (plus the weekend, on the last working day of the week) | *Can tomorrow actually be lived as booked?* |
| Last working day of the week | The week ahead | *Where are the collisions and the crunches, while there is still time to move things?* |
| Last working day of the week | The month ahead | *What is approaching that needs lead time — travel, deadlines, absences whose notification clocks should start now?* |

The month-ahead pass is where this section meshes with absence coordination:
a commitment spotted four weeks out is what triggers `notify_on_commit` while
notification is still early, cheap, and conflict-preventing.

The week-ahead pass also plans the week's execution time, and each day-start plans
today through the rest of the week ("Execution time", below): the time the work
takes is defended at the same horizons as the meetings.

### The next-day review — a checklist, not a glance

For every entry on tomorrow's calendar:

1. **Is it real?** Resolve mirror blocks («Busy») to their originating event.
   Flag entries that are placeholders for plans that fell through. The forward
   inventory links each mirror to its original by time across calendars, and
   names one whose original is on no calendar read ([forward-inventory.md](forward-inventory.md)).
2. **Is it answered?** Unanswered RSVPs on tomorrow's meetings are a hygiene
   failure visible to every other attendee. Surface them for decision.
3. **Is it prepared?** Every meeting should have its prep artifact or an
   explicit "no prep needed." A meeting with neither goes on the decisions
   list — prep it or question attending it.
4. **Does it have a desired outcome?** (This skill's meeting bar.) A recurring
   meeting is not exempt; it is the most likely to have quietly lost its point.
5. **Does the day obey the principal's shape?** Protected blocks intact, floor
   respected, formats correct, after-hours entries visible to the family
   calendar per config.
6. **Is it physically possible?** Back-to-backs across locations, video calls
   with no gap, time-zone arithmetic on anything involving travel. Verify
   against the clock, not against impressions.

Then the day as a whole:

7. **Overcommitment check, against config thresholds.** Total meeting hours,
   count of context switches, and surviving maker blocks. When a day exceeds
   thresholds, do not merely report it — **name the candidates to move**,
   ranked by the triage tiers, with a drafted reschedule note for each. A
   warning without candidates delegates the thinking back to the principal.
   Two meetings at once are a conflict, which `conflicts.py` carries by record
   from the first review that sees it until it is settled, with its proposal
   for the principal's approval: named in prose, an overlap was missed on
   2026-12-02 (A62; [forward-inventory.md](forward-inventory.md), "Conflicts,
   carried until settled").
8. **Does the day leave the time its work takes?** Tomorrow's line of the
   execution-time plan: its blocks placed, or its shortfall with its trades in
   the decisions ("Execution time", below).

The review's output feeds the day plan's calendar section; anything needing
the principal's call goes to the plan's decisions region, one line each.

### The same-day shield — holds, not hopes

The config's same-day rule (no same-day meetings except VIP tiers or explicit
approval) is policy; open calendar space silently repeals it, because an open
slot is an invitation anyone with scheduling access can accept. The shield
makes the policy mechanical:

- At the day-start ritual, place **hold events** over the day's remaining open
  windows; at day-end, over the next day's. Title them generically ("Hold");
  mark them busy.
- **Track every hold the agent creates in the holds ledger.** The agent
  releases or moves **only holds it created, matched by id** — never any event
  it merely believes is a hold. This is the invariant that makes the shield
  safe to automate, and `scripts/holds_state.py` is the only way to touch it.
  Never hand-edit the ledger, and never decide releasability by reading it.
  The guard reads it to decide whether moving an event to today is a send, so
  a write of it by hand (a redirect, a program, a file tool) waits for the
  principal's code (H9); `holds_state.py record` needs none, run from the
  runtime's copy (`~/.synthesis/v5/current/skills/synthesis-chief-of-staff/scripts/`)
  or from a copy whose every byte is the release's (an older plugin cache's copy
  waits, naming the runtime's):

  ```bash
  holds_state.py record place --id <event-id> --by <seat> --calendar <cal> \
      --title "Hold" --kind same-day-shield \
      --start 2026-09-04T14:00:00-04:00 --end 2026-09-04T16:00:00-04:00 \
      --purpose "why this window is worth defending"
  holds_state.py is-releasable <event-id>   # exit 0 = the agent placed it
  holds_state.py record release --id <event-id> --by <seat> --reason "..."
  holds_state.py query current              # what is held today
  holds_state.py query expired              # calendar debt to clear
  holds_state.py doctor                     # log integrity, orphan releases, privacy
  ```

  A recurring hold (placed with `--recurring`, or an older record whose kind
  says recurring) is one calendar id for every instance, so a bare release is
  refused (exit 2). Name what is being released:

  ```bash
  holds_state.py record release --id <event-id> --by <seat> --instance 2026-09-10 --reason "..."  # that day only
  holds_state.py record release --id <event-id> --by <seat> --series --reason "..."              # every instance
  holds_state.py query for-date --date 2026-09-10   # an instance released for that day drops out
  ```

  After any write that changes availability, check the derived state
  (`is-releasable`, `query for-date`) rather than trusting the write; a mistake
  is repaired by appending a corrective event, never by editing the log
  (lesson 2026-09-03: releasing one day of a recurring hold once marked the
  whole series released).

- **Ask `is-releasable`; do not judge.** Exit 1 means no `place` event exists
  for that id, so the agent did not create it: leave the event alone and ask
  the principal. This is the whole invariant, answered mechanically rather
  than from an agent's recollection of what it did earlier.
- **A hold that gets guests is a meeting** (A59). The ledger records a hold as
  guest-less for good, so on the ledger alone a hold an approved update gave a
  guest would move to today with notifications off and no code. So the send
  guard keeps its own sealed record of each calendar write it lets through
  that names a guest, and with `same_day_meetings` in the synthesis config it
  moves a hold to today with no code only while that record shows the hold has
  none. A hold given guests, one whose window a create with guests named, one
  placed before the guard began its record (at the first calendar write it saw
  after the upgrade), and one whose `place` carries no date the guard can read
  wait for the principal's code for that same-day meeting, like any meeting
  with people on it, each time they move to today; placing such a hold again
  changes nothing, and releasing it and placing a new hold ends it. Never
  record a place for an event made with guests: it is a meeting, not a hold
  (synthesis-message-guard, `references/config.md`, "Same-day meetings").
- **Delete a hold before recording its release** (2026-12-02). The principal's
  ruling has deleting a meeting that has guests wait for his code, and the
  send guard cannot read guests, so it holds every calendar delete but one of
  holds the ledger still holds that its record shows have none. Delete the
  hold's event first, while `is-releasable` still answers yes, then record the
  release. A hold given guests, one whose window a create with guests named,
  one placed before the guard began its record, and a call that deletes
  anything else besides wait for the principal's code
  (synthesis-message-guard, `references/config.md`, "Deleting a calendar
  event").
- **The ledger is an append-only event log** (`holds/events.jsonl`), because
  more than one seat runs the principal's rituals against one calendar. Its
  predecessor was a single JSON array that every seat read, modified and
  rewrote; under concurrent seats that loses holds outright, and a lost
  `place` record makes a real calendar event permanently unreleasable. Events
  are appended, never rewritten, so seats cannot overwrite one another.
- Holds **expire automatically** at the end of their day, computed from the
  window — which is why `--start`/`--end` are ISO-8601 with an offset and not
  prose. A hold that outlives its purpose is calendar debt and erodes trust in
  every real entry; `query expired` names them.
- A request that hits the shield is not refused; it is **routed**: VIP tiers
  pass per config, everything else becomes a proposal for a later slot, in
  this skill's scheduling voice. The shield converts ambush into triage.
  The later slot passes `slot_check.py` first
  ([scheduling-protocol.md](scheduling-protocol.md)), and with `same_day_meetings`
  in the synthesis config the send guard holds any invitation for today until the
  principal types a code for that same-day meeting.
- Protected personal blocks (training, rituals, family time) are **not**
  holds. They are real commitments and are never released for anything below
  the config's override tiers. The difference is exactly why holds carry ids.

### Changing a recurring series (2026-10-27)

An agent canceled one occurrence of a biweekly 1:1 with a senior peer, at 13:00. Later, with approval, it moved the
whole series to 14:00 by updating the recurring master. The calendar keys a canceled occurrence to its original
start time, so the moved series brought that day's meeting back at 14:00, on top of a meeting the principal had
accepted. The approval request had listed the next occurrences and warned only that past ones would show the new
hour. The principal found the double booking; undoing it cost a second cancellation, and the peer received five
notices about one meeting in a day.

- **Preview before asking.** For a change to a series' time or recurrence, or a delete, list every occurrence
  from today through the next three, canceled and moved exceptions included, each with what it becomes and any
  conflict with an accepted meeting. Put that list in the approval request itself.
- **Split rather than move.** Change this and following occurrences, starting after the last exception that
  matters, rather than the master; then no cancellation is re-keyed.
- **Read back after every write.** Read the principal's calendar for today and every date the change touched,
  not only the event: an exception that came back shows up only there.

The send guard puts the preview request into the approval text of any call that deletes an event or sets its
time or recurrence, and the turn-end check sends a reply back once when a calendar write this turn was not
followed by a calendar read.

### Execution time (2026-12-01)

A calendar that counts only meetings counts half the load: the work the meetings produce takes time too, and a
week fills with other people's requests until none is left. The guardian plans that time beside the meetings.
Each workday gets the principal's daily target (`execution_time.daily_minutes`) in blocks titled
`execution_time.title`, the longest free time first, and the principal sees what the week cannot give, with the
calendar trades that would recover it.

Run it at the weekly review for the next two weeks (`--days 14`): the coming week's blocks to place, and a
second week that shows whether a weekday falls short every week, which a plan of seven days cannot. Run it at
each day-start for today through the rest of the week, and again after the principal approves:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff/scripts/execution_time.py" --events read.json --from 2026-11-16 --days 14   # the weekly review
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff/scripts/execution_time.py" --events read.json                             # a day-start: today and the six days after
```

`read.json` is the read `slot_check.py` takes ([scheduling-protocol.md](scheduling-protocol.md)), from every
calendar the principal schedules from, each event with the `calendar` it came from, and the calendars listed at
the top: `"calendars": [{"id": "work", "read": true}, {"id": "home", "read": false, "error": "..."}]`. Give the
events as the connector does: `attendees` (`email`, `displayName`, `self`, `optional`, `resource`,
`responseStatus`), `organizer`, `status`, `transparency`, `eventType`, `iCalUID` and `recurringEventId`; an
all-day entry with its `transparency` as the calendar shows it, `opaque` when it shows the principal as busy.
`--from` defaults to today and `--days` to 7 (at most 31); `--now` names the moment when it is not this
machine's; `--config` another preferences file; `--json` prints the same plan as JSON. Its output for a plan of
seven days, as an illustration of the fixed shape (the week is the synthetic one its tests use):

```text
execution time Mon 2026-11-16 through Sun 2026-11-22: 180 min each workday as "Focus block", in blocks of 30 min or more inside 09:00-17:00
calendars: 2 read (home, work); 1 entry counted once as a copy of another
RECURRING short on 2 of 5 workdays in the week of 2026-11-16 (Mon, Wed): bring it to the principal now, before more meetings fill the week
Mon 2026-11-16: SHORT 150 min (recurring): protected 30 of 180, longest block 30, 2 fragments (35 min), taken 415 of 480; after the trades 0
  PLACE   16:30-17:00 "Focus block"
  TRADE   move "Design review" from 13:00-14:00 to Tue 2026-11-17 09:30-10:30, beside "Standup": +80 min (slot check OK)
  TRADE   move "Vendor demo" from 10:15-11:00 to Tue 2026-11-17 10:30-11:15, beside "Design review": +60 min (slot check OK)
  TRADE   move "Interview" from 14:20-15:00 to Tue 2026-11-17 11:15-11:55, beside "Vendor demo": +10 min (slot check OK)
Tue 2026-11-17: MET: protected 180 of 180, longest block 180, no fragments, taken 150 of 480
  PLACE   14:00-17:00 "Focus block"
Wed 2026-11-18: SHORT 180 min (recurring): protected 0 of 180, longest block 0, no fragments, taken 480 of 480
  TRADE   none: every meeting here is with someone whose timing binds, or is the principal's own time
Thu 2026-11-19: MET: protected 180 of 180, longest block 180, no fragments, taken 300 of 480
  PLACE   11:00-14:00 "Focus block"
Fri 2026-11-20: MET: protected 180 of 180, longest block 180, no fragments, taken 300 of 480
  PLACE   10:00-13:00 "Focus block"
in all: 3 of 5 workdays met, 2 short by 330 min (after the trades 180); 4 blocks to place, 3 trades for approval
```

A `PLACED` line is a block already on the calendar, with what of it counts when a meeting was booked over it or
it runs outside working hours; a `CAUSE` line under `RECURRING` names a meeting that recurs on the short days and
the minutes a change to it would recover. Exit 0: every workday reaches the target with the blocks to place.
1: a workday stays short. 2: it was not shown enough to judge, and nothing is planned.

What it counts:

- **Every calendar, each minute once.** Taken time is the union of every entry's time inside working hours, so
  time on two calendars counts once. An entry is a copy of another when it has the same id or title at the same
  hours, or shows only busy time there (`Busy`, `Private`, no title) on another calendar with no one else on it.
  A copy takes the original's part: a block's copy is the block, and a bare copy of an invitation is that
  invitation. Only an entry that takes time, or the agent's own hold, has copies: a busy entry beside a declined
  invitation stands as the principal's own, and a hold's busy copy is that hold. A calendar listed as not read,
  or a read that lists no calendars, stops the plan: its busy time is unknown, not free.
- **What takes no time:** an invitation the principal declined, a cancelled meeting, an entry shown as free, a
  working location, the agent's own hold (`calendar_guardian.holds.title`) and an all-day note.
- **Kept time.** The principal's own entries are taken time that no block covers and no trade touches: an entry
  no one else is on (a room is no one), one with a personal marker, out of office, and every timed entry on a
  calendar listed in `execution_time.personal_calendars`. Personal obligations, travel blocks and recovery stay
  where they are. A workday the principal's own entries cover whole is off: no target and no shortfall. An
  all-day entry takes its day, on any calendar, only when it shows the principal as busy or carries a personal
  marker (as `slot_check.py` reads it too) or is out of office: a birthday or a holiday with no busy mark takes
  none of it, so a day away is marked out of office or busy.
- **Blocks already placed.** An entry titled exactly `execution_time.title`, or the calendar's own focus time, is a
  block. It counts for its part inside working hours that no meeting was booked over, and it is never placed
  again, so a run after approval proposes only what the target still lacks. The title is the whole test, as for
  holds: choose one no meeting carries.
- **Long blocks first.** The longest free time takes the first block, then the next longest, until the day reaches
  its target; a remainder shorter than `min_block_minutes` is placed as a block of that length. Free time shorter
  than that is a fragment.
- **Never a longer day.** Blocks and trades stay inside `working_hours`, on the days in `execution_time.days`, and
  on today only after now. A day that cannot reach the target inside its hours is short and says so.
- **Trades.** For each short day after today, up to three changes, best first, each counting the ones above it:
  a meeting moved beside what is already there, to a time on that day or another workday after today where it
  takes no block, placed or proposed, and leaves that day's shortfall no larger, its new time passed by
  `slot_check.py`; or a meeting the principal is optional on, skipped. A trade counts when it recovers a block's
  worth of the shortfall, or all that is left of it, or gives the day its first block of
  `calendar_guardian.thresholds.maker_block_minutes`. Best is the most recovered, then a first long block, then
  the lightest (a skip, a move on the same day, the fewest minutes asked of the fewest people), then the longest
  block, then the nearest day, a later one before an earlier one as near (a meeting put off asks less of its
  people than one brought forward), then the earliest time.
  Never a meeting with someone whose timing binds (`tiers.priority`, by address, or by a name as the calendar
  shows it), never the principal's own time, never on today, and never an occurrence moved into a week where its
  meeting meets again. Moved within its own day, a
  meeting adds nothing to it, so the slot check's deep-work and meeting-load checks bind only when the move makes
  them fail. A short day with no trade says why on a `TRADE   none:` line.
- **An exception, or a recurring shortfall.** Up to `execution_time.exceptions_per_week` short workdays in a week
  are exceptions: the plan shows them with their trades. More, or one weekday short in two weeks of the plan, is
  a recurring shortfall: a `RECURRING` line leads the plan, with a `CAUSE` line for a meeting that meets on two or
  more of those days (one event over several days is no such meeting). The plan keeps no history, so the weekday
  rule needs a plan of two weeks, as the weekly review runs it. A day already under way is not counted.

Bringing it to the principal, and after approval:

- Put the plan in the day plan or the weekly review as decisions ([asks-and-decisions.md](asks-and-decisions.md)):
  the blocks to place, each short day with its trades and a recommendation, and a `RECURRING` line at once, as a
  decision of its own, while the week still has open time to protect. A change to a series is previewed
  occurrence by occurrence ("Changing a recurring series", above).
- After approval, place each approved block on the principal's primary calendar, titled exactly
  `execution_time.title`, shown as busy and with no guests, so it emails no one. Each approved trade goes to the
  people on that meeting through the send guard, at the time the plan gives.
- Read the calendar back for every day the writes touched (binding rule 10), then run the plan again: each block
  shows as `PLACED` and none is proposed again, and time a trade freed is planned anew.
- A trade the principal declines is not brought again that week; the day plan records the decision.

`slot_check.py` reads a placed block, the calendar's own focus time included, and its copy on another calendar,
as the day's deep work, so a day whose work is protected still takes meetings beside its blocks
([scheduling-protocol.md](scheduling-protocol.md)).

### Config keys

Under `calendar_guardian` in the private preferences file:

```json
{
  "calendar_guardian": {
    "thresholds": {
      "max_meeting_hours_per_day": 5,
      "min_maker_blocks_per_day": 1,
      "max_consecutive_meetings": 3
    },
    "holds": {
      "title": "Hold",
      "ledger": "~/.synthesis/chief-of-staff/holds/events.jsonl",
      "expire": "end-of-day"
    },
    "personal_markers": ["#reserved"],
    "same_day_exceptions": "reuse the tiers section",
    "weekly_review_day": "Friday"
  }
}
```

Thresholds are the principal's to tune; the defaults above are a starting
point, not a claim about anyone's ideal day.

`mirror_titles`, a list under `calendar_guardian` (`["Busy"]` when it is not
set), names the titles a private busy mirror carries; the forward inventory
reads it to tell a mirror from a meeting ([forward-inventory.md](forward-inventory.md)).

`personal_markers` are words a title carries when the event is the principal's
own block (a reserved hold, training with a coach). Such an event is taken time
for every check and no part of the day's meeting load, as is any event no one
else is on (`slot_check.py`, [scheduling-protocol.md](scheduling-protocol.md)).

Under `execution_time`, beside `calendar_guardian`, the execution-time plan's
keys (the values are the shipped example's neutral defaults):

```json
{
  "execution_time": {
    "daily_minutes": 120,
    "title": "Focus block",
    "min_block_minutes": 30,
    "exceptions_per_week": 1,
    "days": [0, 1, 2, 3, 4],
    "personal_calendars": []
  }
}
```

`daily_minutes` and `title` are required: with either missing the plan stops
(exit 2), since the target and the title are the principal's to set. The title
differs from the holds' title. `min_block_minutes` is the shortest block worth
placing (default 30); `exceptions_per_week` the short workdays a week may have
before its shortfall is recurring (default 1); `days` the workdays the target
applies to, Monday 0 (default Monday to Friday); `personal_calendars` the ids of
calendars whose every timed entry is the principal's own (default none).
