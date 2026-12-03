# The forward inventory

Read at every reconcile (an invitation, an amendment, each day-start, day-close, Day Sweep and weekly review), before
changing any occurrence, when a meeting's attendance or place is in question, and whenever two meetings overlap.
`<cos>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.
`<store>` is the workspace's readiness folder, a folder of its private knowledge repository (`meeting-readiness/`
beside `meeting-preps/` is the usual place), never a shared or public one.

Contents: What it owns · The store and its journals · Reconcile · One occurrence, known by its provider's id ·
People, rooms and busy mirrors · Attendance, and travel by it · Changing one occurrence · Conflicts, carried until
settled · The setting · Why.

## What it owns

The principal asked on 2026-11-30 (R13, requirement 11) that the work around a meeting have one owner per part:

- **This skill, the calendar and the Chief of Staff:** occurrence identity, capacity and change detection.
  `occurrences.py` keeps the inventory.
- **synthesis-daily-rituals:** multi-day review, sweep freshness, deadlines and escalation. `lead_times.py` plans each
  deliverable back from when others need it.
- **synthesis-meeting-prep:** research, audience modeling, deliverables, the one-screen pack and capture.
  `readiness.py` keeps each deliverable's records and says how far along it is (its `references/readiness.md`).
- **The owning project** keeps the decision or the deliverable itself, as its records already do.

## The store and its journals

Five append-only journals live under `<store>`, each written by one script and read by the others:

| Journal | Written only by | What it holds |
|---|---|---|
| `occurrences/<host>.jsonl` | `occurrences.py` | each calendar read, each occurrence when it is first seen or changes, what someone said of the principal's attendance, each change request and its state |
| `work/<host>.jsonl` | `readiness.py` (synthesis-meeting-prep) | each deliverable, its versions, the sources checked for them, its prerequisites, claims and hand edits |
| `schedule/<host>.jsonl` | `lead_times.py` (synthesis-daily-rituals) | each step's dates when they change, and each nudge sent |
| `briefs/<host>.jsonl` | `brief.py` (synthesis-meeting-prep) | each brief's sources, agenda items, facts, searches, staged actions and versions written, the restricted subjects, and each meeting's closed loop |
| `conflicts/<host>.jsonl` | `conflicts.py` | each calendar conflict as first seen, its proposals, each step of its follow-through with its evidence, what the calendar showed of it, and each scan |

Each machine appends only to its own file (`<host>` is `SYNTHESIS_HOST`, or the machine's name with a short hash), so
two Macs that sync the workspace's records through git never write one file. A reader takes every machine's file and
orders the entries by time, then file, then line. A line is never edited or removed: a correction is a later entry.
Each write holds a lock on its machine's file while it reads, compares and appends, so a second seat waits and then
finds the first one's entries, and a retry writes nothing. The journals are shared by every seat: never claim them on
the board and never edit them by hand; a record an agent works on is claimed inside the records (`readiness.py claim`).
Nothing is judged on a journal that cannot be read whole: a line that is no entry stops every script, with its file and
line named. A last line still being written is left for the next read, and a machine's file whose last line was cut
short takes no further entries until someone looks at it.

An occurrence is keyed `<calendar account>|<provider occurrence id>`, the account the calendar read names and the
id the provider gives the occurrence (for an instance of a series, the instance's own id). Work records add the
artifact, its version and the prerequisite to that key (`readiness.md`).

## Reconcile

```bash
python3 -s <cos>/scripts/occurrences.py reconcile --store <store> --read <read.json> --trigger day-start [--config <prefs>] [--json]
python3 -s <cos>/scripts/occurrences.py show --store <store> [--from YYYY-MM-DD] [--through YYYY-MM-DD] [--json]
```

`--read` is a saved calendar read, the day-start's form (synthesis-daily-rituals, `meeting_briefs.py`): its `window`,
each chosen calendar with `read` and, where the read failed, the `error` its connector gave, and its `timeZone`; each
event in Google Calendar's field names with its `id` and, where the read holds more than one calendar, its `calendar`.
Repeat `--read` for reads of several accounts. `--trigger` is `invitation`, `amendment`, `day-start`, `day-close`,
`weekly-review` or `sweep`: the last four read whole windows of each calendar, so only they say how far and when a
calendar was read and that an occurrence the read no longer holds is gone; an invitation or an amendment read names its
own events and concludes nothing of the rest. Each read is recorded once a day, with the read's own `read_at` where it
gives one (the reconcile's time otherwise): a retry the same day records nothing, and the next day's read, even
unchanged, says the calendar was read again. A calendar counts as read as far as its whole reads of the last day
reached, so a sweep's two days never take back the morning's horizon. A read made before any read the inventory
already holds for that calendar, an invitation's or an amendment's included, is refused, since reconciling it would
move the inventory back. The preferences are required (binding rule 1), with their `timezone`.

```text
inventory: day-start at Mon 2026-12-07 07:30; calendars read 1 of 2
GAP         pat@example.org: not read (the sign-in expired): its occurrences are unknown, not none
NEW         Tue 2026-12-08 10:00 Design review [pat@example.com|dr-am]
MOVED       Wed 2026-12-09 15:00 Design review [pat@example.com|dr-pm]: moved from 2026-12-08T15:00:00-05:00
DECLINED    Tue 2026-12-08 09:00 Roadmap review [pat@example.com|rr-1]: the principal's answer: declined (was accepted)
MIRROR      pat@example.org|busy-1 mirrors pat@example.com|pl-9
LOOKS ALIKE pat@example.com|zz-9 and pat@example.com|ts_20261208T150000Z: one title and time, linked by no id; both stand until someone says which is real
summary: new 1, moved 1, amended 0, answered 0, declined 1, cancelled 0, gone 0, returned 0; unchanged 9
```

Each line names a change since the inventory last saw the occurrence: `NEW`, `MOVED`, `AMENDED` (its title,
organizer, people, rooms, agenda, files, location or call link), `ANSWERED` (the principal's own answer), `DECLINED`,
`CANCELLED`, `GONE` (a whole read of its days no longer holds it) and `RETURNED`; then each mirror, each pair that
looks alike and each open change request. A second reconcile of the same read records nothing and prints `unchanged`.
Exit 0; 2 when a calendar was not read (the report still prints: its occurrences are unknown, not none) or when
anything is refused, said in one line beginning `occurrences:`, with nothing recorded. `show` prints the inventory for
the days given (today and the next seven by default): each occurrence with its attendance, its location as the calendar
gives it, its conflicts, copies, look-alikes and mirror, and each open change request. `--json` gives each occurrence's
`organizer`, `people`, `rooms`, `response`, `attendance`, `agenda`, `files`, `location`, `conflicts`, `copies`,
`primary`, `work_key`, `group`, `mirror_of`, `looks_like`, `evidence`, `travel`, `first_seen` and `changed_at`, and
each calendar's latest whole read with its `zone` and the day it reaches.

## One occurrence, known by its provider's id

An occurrence is linked by the provider's ids and never by title:

- **Moved:** the same provider occurrence id at another time is the same occurrence, `MOVED`, whose work moves with it.
- **Recurring:** an instance carries its series (`recurringEventId`) and where it first stood (`originalStartTime`),
  which the provider keeps through a move.
- **One meeting on two calendars:** the same `iCalUID` and original start on two accounts is one meeting; an instance
  read with no original start is linked by its own id, which a move keeps. A second entry still on one calendar is a
  meeting of its own, while a copy gone from that calendar never splits the rest, so a copy back under a new id joins
  its meeting again. Its copies are linked. The copy first seen is its `work_key`, under which its work is kept
  whichever copy a command names, so a meeting is prepared once; its `primary` is the copy that stands for it now, the
  first seen of those still read, on a calendar whose last whole read succeeded when one is, so a meeting whose first
  copy goes missing, or whose other calendar could not be read, keeps its work, its steps and its conflicts at the time
  the calendar read shows. The principal's answers
  on its copies are read together, as the day-start briefs read them: accepted on one and declined on another is
  conditional.
- **Duplicate-looking:** two entries with one title at one time that no id links stay two occurrences, each listed as
  looking like the other until someone says which is real. Two same-day meetings that share a title are two.

## People, rooms and busy mirrors

The inventory tells a person, a reserved room and a private busy mirror apart:

- **A person** is an attendee with an address or a name; the principal's own entries say the principal's answer.
- **A reserved room** is an attendee the provider marks as a resource (or a room's address, `resource.calendar.google.com`).
  It is listed under `rooms` with its answer, never among the people, and never counted as an attendee.
- **A private busy mirror** is a block another calendar keeps of an event, titled `Busy` (or a title of
  `calendar_guardian.mirror_titles`), with no one else on it. When an event on another calendar of the read stands at
  exactly its time, the mirror links to it (`mirror_of`); one whose original is on no calendar read says so, since the
  meeting behind it is unknown. A mirror is no meeting, no conflict and no work; the time it holds is still taken.

## Attendance, and travel by it

The calendar's word is recorded as it is, and nothing past it is inferred. `attendance` is one of:

- `planned`: accepted, or organized by the principal. It is a plan, not proof: the inventory never says a meeting
  was attended (`attended` stays empty).
- `conditional`: invited and not answered, answered maybe, not among the attendees, or answered both ways. An
  unanswered invitation is conditional, and work promised for it independently is still prepared (`readiness.md`).
- `declined` and `cancelled`: recorded with the day it happened, so they stop generating work: `readiness.py discover`
  supersedes what it generated, and restores it when the meeting is planned again.
- `gone`: no longer in a read of its days. That proves no cancellation, since a meeting moved past a sweep's two days
  looks the same: look it up by its id. Its work and any change request wait until it is found, at its new time or
  cancelled.
- `hold`, `own` (the principal's own time: no one else on it, a personal marker, focus time, out of office) and `mirror`.

What someone says of how the principal attends is recorded beside the calendar's word, never over it:

```bash
python3 -s <cos>/scripts/occurrences.py attend --store <store> --key "<account>|<id>" --mode remote --source "<where it is said, with when>" --said-by "<who said it>"
```

`--mode` is `remote` or `in-person`. The location stays as the calendar gives it, raw: a vendor's phone room on the
invitation is kept as written, while the host's message saying everyone joins remotely is kept as the evidence. Travel
follows the principal's actual attendance: `travel_check.py --inventory <store>` leaves out an event its own read
shows cancelled or declined by the principal (the read is newer than the inventory), and one the principal attends
remotely by what someone said, from the inventory, and lists each under `not_in_person` with why
([in-person-travel.md](in-person-travel.md), "The check"). An invitation not yet answered is still checked, so its
trip is worked out before the ask (binding rule 14).

## Changing one occurrence

```bash
python3 -s <cos>/scripts/occurrences.py change --store <store> --key "<account>|<id>" --start YYYY-MM-DDTHH:MM --end YYYY-MM-DDTHH:MM --why "<the reason>"
python3 -s <cos>/scripts/occurrences.py confirm --store <store> --change <ch-id> --who <email> --evidence "<their reply, quoted, with when>"
```

A change names one occurrence by its key. Named by `--title` and `--day` instead, it is refused whenever more than one
meeting fits, with each key named: a title is no identity, and two same-day meetings can share one (one meeting's
copies on two calendars count once). An all-day occurrence moves by days: `--start` and `--end` are its first and
last day. Before anything is written to a calendar, the request says:

- **The organizer** and what that makes the change: the principal's write, on the principal's approval of this exact
  change, or another organizer's to make, proposed to them in a message the principal approves.
- **The audience:** each person it notifies, those outside the principal's own domains marked, and the rooms to book again.
- **The expected effect:** this occurrence alone or an instance of a series, the conflicts at the new time with meetings
  the principal plans to attend, and the other occurrences of that title that day, which it leaves untouched.
- **Whose consent it needs:** each required attendee, and the organizer when the principal is not.

A request moves through its states at each reconcile, and nothing calls it complete before the last:

- `requested`: planned; the calendar shows the old time, including after a move back to it.
- `applied`: the calendar shows the new time. The audience is checked against the plan, and anyone the move added or
  removed is said; a person it added is asked too, and one it removed is no longer asked.
- `confirmed`: applied, and each person now required on the occurrence, and the organizer when the principal is not,
  accepted after the move or confirmed it in a reply (`confirm`, with the reply as evidence); at once when no one's
  consent is needed, every guest optional. The first read that shows the move cannot tell an acceptance carried over
  from before it, so an acceptance it finds is shown as `carried over` and that person is asked again; only an
  acceptance that follows an unanswered one after the move counts. A reply stands until the calendar shows that person
  declining after it; then only what they said since confirms them, and `confirm` refuses the old reply.
- `differs` (the calendar shows a third time, until it shows the new one) and `superseded` (the occurrence was
  cancelled). One missing from a read of its days keeps its state until it is found.

Consents are recorded person by person, so two machines' records of two consents both stand once their journals meet,
and a reply recorded on one stands against a reconcile on the other that had not seen it. `confirm` records the
person's consent alone, with the calendar's answer it speaks over; the request's state is the calendar's to say.
The same request made twice records nothing; the same change asked again after one ended is a new request. Series changes keep the guardian's rules: preview occurrence by
occurrence, split rather than move, and read back every date the write touched ([calendar-guardian.md](calendar-guardian.md)).

## Conflicts, carried until settled

An overlap of two meetings that take the principal's time, one of them accepted or organized by the principal, is a
conflict, and `conflicts.py` keeps it as a record from first sight until it is settled (A62, the operations seat's report
of 2026-12-02: a Monday plan named an overlap between a Wednesday workshop and a standing 1:1 in prose, both stayed on
the calendar, the principal told the other person a minute before the start, and Wednesday's brief showed nothing
open). Every ritual that reconciles runs the scan right after the reconcile, given the read the reconcile took:

```bash
python3 -s <cos>/scripts/conflicts.py scan --store <store> --read <the read> --owner <the seat responsible for the calendar>
python3 -s <cos>/scripts/conflicts.py show --store <store> [--all] [--through YYYY-MM-DD] [--json]
python3 -s <cos>/scripts/conflicts.py propose --store <store> --conflict <cf-id> --side "<account>|<id>" --action move|cancel|decline|ask [--start YYYY-MM-DDTHH:MM --end YYYY-MM-DDTHH:MM --read <the read>] --why "<why this side, and this>"
python3 -s <cos>/scripts/conflicts.py step --store <store> --conflict <cf-id> --step approved|told|offered|sent|confirmed|attended|let-go|decided [--side "<account>|<id>"] [--who <email>] --evidence "<what shows it, quoted, with when>"
```

**What is a conflict.** The inventory's own `conflicts`: two meetings, both planned or conditional and timed, that
overlap, at least one planned, the overlap not over when it is first seen. An invitation accepted on one calendar while
its copy on another still waits for an answer is accepted, and one side, since its copies are linked. A private busy
mirror, focus time and the principal's other own blocks, a hold, a declined invitation (an optional one included) and a
cancelled meeting are no side of a conflict; their time is still taken when an alternative is checked. Two entries of
one title at one time that no id links are named `LOOKS ALIKE` by reconcile and are not recorded as a conflict. Its id
(`cf-` and eight hex digits) comes from the two meetings' work keys, so each scan finds the same conflict again and
records it once; it is recorded again only when its overlap returns after a change the calendar showed, or at another
time.

**What its record holds.** Both meetings by key, provider id and each copy, with their organizer, their people and
answers; what each side allows: the principal's own meeting is moved or cancelled (this occurrence, which asks or tells
its required people), another's is declined (which moves no one: its group keeps its time) or its organizer is asked to
move it; the owner (`--owner`, the seat responsible for the calendar, else the scanning seat), kept from first sight;
and the decision deadline: the principal's `meeting_defaults.minimum_notice_hours` (24 where unset) before the earlier
start, or the moment it was first seen when that is already past. A proposal (`propose`) is the recommended
disposition: its side, its action, the people it affects and `--why`. A move or an ask carries the new time, which must
be ahead and pass the slot check over the read given, with the moving meeting's own copies and what was declined or
cancelled left out: a time the check refuses, one that runs into any entry (another meeting, a busy mirror, focus time)
or stands at exactly its hours, and one outside working hours is no alternative. The slot check takes one entry at the
slot's own hours for the slot checked again, as its other callers need; with the moving meeting's copies already out,
`conflicts.py` refuses such an entry, naming it (review round 1). A decline or a cancel takes no time. Another organizer's meeting is
never moved or cancelled by a proposal, nor the principal's own declined; a newer proposal replaces the last and needs
its own approval.

**It goes to the principal as a proposal.** The day's plan puts each open conflict as a choice with its consequences and
the recommendation (synthesis-daily-rituals, `references/plan-format.md`), and `step approved` records the principal's
approval of that exact proposal, in their words. A proposal is never the action: the calendar write, the RSVP or the
message to an organizer goes out only on the send guard's own code for it, and a move of one occurrence is planned with
`occurrences.py change` ("Changing one occurrence", above) before it is written.

**Stages, each its own.** `proposed`, `approved`, `offered` (an alternative put to the person, a possible time: no
reschedule), `sent` (the change or the request went out: still no reschedule), `applied` (the calendar shows it, read
back) and `confirmed` (each person a move of the principal's own meeting asks accepted it after the change, or said so in
a reply, `step confirmed --who`, or in its change request; an acceptance the first read after the move finds may be from
before it, and counts for nothing, and a reply counts only while the calendar shows the meeting at the proposal's time,
the time the reply agreed to). `told` records a heads-up to the person and moves no stage. `approved`, `offered`, `sent`
and `confirmed` bind to the latest proposal for the meeting `--side` names, or without it to the latest proposal; once
a missed overlap has a replacement proposed for each side, a step without `--side` is refused.

**What closes it, and nothing else.** A change the calendar shows, read back by a reconcile and the scan after it: a side
moved, declined, cancelled or no longer a meeting. It is settled at once when no one's consent is needed (a decline, a
cancellation, another organizer's own move) and otherwise once each person the move asks has confirmed. Or the
principal's own words (`step decided`). A side missing from a read of its days closes nothing: look it up by its id. A
message sent, an offer, a heads-up and a promise to reschedule close nothing.

**Missed.** Once a read made after the overlap began still holds both meetings, the overlap is missed: a read given to
the scan (`--read`) saved with its `read_at`, made after the start (one with no `read_at` may be an earlier read passed
again, and proves nothing), or a whole read the inventory recorded since. The inventory records an unchanged read once a day, so the scan is always given the read it follows;
until a read like that exists, a conflict past its start is a gap (`stale`), never missed and never closed. A missed
conflict needs each side's disposition: `attended`, or `let-go` in the principal's words, each with `--side`; or a
replacement, a move proposed after the overlap began, through its stages: `applied` when the calendar shows a meeting
the principal plans to attend at that time with each person it owes (the missed occurrence moved there, or a new
meeting, whose acceptances count at once), `confirmed` when each has accepted. A replacement whose time passes before
the calendar shows it makes the conflict late, as an open conflict past its decision deadline is. It settles once every
side has its disposition, or on the principal's own words.

**What it prints.** `scan` and `show` give each conflict (`OPEN`, `APPLIED` or `MISSED`): both meetings with their people
and options, the proposal, each step with its evidence, the decision deadline, the owner and what it waits for; `scan`
adds a `SETTLED` line for each it closed. `--json` gives each conflict's `id`, `state` (open, applied, missed or
settled), `stage`, `late` (open past its decision deadline with no approval, or missed with a replacement past its time
off the calendar), `stale`, `gone`, `overlap`, `deadline`, `owner`, `sides` (each with its `options` and, once missed,
its `disposition`), `proposal`, `steps`, `consent`, `applied`, `missed`, `settled`, `waits` and `summary` (the one line a
brief carries: a conflict past its start, its day read only before it, says to read that day again and save that read
with its `read_at`, since one saved without it proves nothing after the start; a missed one names whom each side owes
and the owner), and the report's `inventory` (its mark, its latest whole read, and `attempted`, the
latest tried, failed or not), `scanned`, `fresh` (the last scan covers the inventory as it stands) and `gaps`. `show
--through YYYY-MM-DD` judges a past day by the conflicts and reads known by its end, as of then, for a close recorded
after that day. Exit 0 when nothing is unsettled, 1 when
something is, 2 for a gap or a conflict past its start whose day was read only before it (the report still prints), or
a refusal in one line. A ritual is not recorded while an unsettled conflict is dropped (synthesis-daily-rituals,
`references/scripts.md`), and the day-start briefs and each meeting's own brief carry it (`meeting_briefs.py --store`,
and synthesis-meeting-prep's `brief.py`).

```text
OPEN      cf-1a2b3c4d Wed 2026-12-16 10:30-11:00: Pat / Casey weekly [pat@example.com|pc-1216] and Pricing workshop [pat@example.com|ws-1216]
          Pat / Casey weekly 10:30-11:00, the principal's, with Casey Lee (casey@example.com, accepted): move this occurrence: asks Casey Lee; cancel this occurrence: tells Casey Lee
          Pricing workshop 10:30-12:30, Morgan Hale's, with Jordan Park (jordan@example.com, accepted), Morgan Hale (morgan@partner.example, accepted), Riley Chen (riley@partner.example, accepted) and 1 more: decline this occurrence: moves no one, and its 4 people keep their time; ask Morgan Hale to move it, with its 4 people
          proposal: move Pat / Casey weekly to Thu 2026-12-17 10:00-10:30, affects Casey Lee (proposed): a standing 1:1 moves more easily than a one-off workshop; slot check OK
          decide by Tue 2026-12-15 10:30 · owner ops-seat · waits: the principal's approval of the proposal, by Tue 2026-12-15 10:30
```

## The setting

`calendar_guardian.mirror_titles` in the preferences lists the titles a busy mirror carries (`["Busy"]` when it is not
set). The rest comes from the settings the day-start briefs read: `timezone`, `principal_addresses`, the hold's title
and the personal markers.

## Why

The principal asked on 2026-11-30, through the operations seat, for a forward inventory reconciled at invitation,
amendment, day-start, day-close and weekly review, because a brief could predate a decisive message and a promise could
first appear after its delivery deadline. The rituals run it (synthesis-daily-rituals, each ritual's steps), meeting
prep builds on it (synthesis-meeting-prep, `references/readiness.md`), and the deadlines come from `lead_times.py`.
