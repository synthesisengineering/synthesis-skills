# The forward inventory

Read at every reconcile (an invitation, an amendment, each day-start, day-close, Day Sweep and weekly review), before
changing any occurrence, and when a meeting's attendance or place is in question.
`<cos>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.
`<store>` is the workspace's readiness folder, a folder of its private knowledge repository (`meeting-readiness/`
beside `meeting-preps/` is the usual place), never a shared or public one.

Contents: What it owns · The store and its journals · Reconcile · One occurrence, known by its provider's id ·
People, rooms and busy mirrors · Attendance, and travel by it · Changing one occurrence · The setting · Why.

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

Four append-only journals live under `<store>`, each written by one script and read by the others:

| Journal | Written only by | What it holds |
|---|---|---|
| `occurrences/<host>.jsonl` | `occurrences.py` | each calendar read, each occurrence when it is first seen or changes, what someone said of the principal's attendance, each change request and its state |
| `work/<host>.jsonl` | `readiness.py` (synthesis-meeting-prep) | each deliverable, its versions, the sources checked for them, its prerequisites, claims and hand edits |
| `schedule/<host>.jsonl` | `lead_times.py` (synthesis-daily-rituals) | each step's dates when they change, and each nudge sent |
| `briefs/<host>.jsonl` | `brief.py` (synthesis-meeting-prep) | each brief's sources, agenda items, facts, searches, staged actions and versions written, the restricted subjects, and each meeting's closed loop |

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

## The setting

`calendar_guardian.mirror_titles` in the preferences lists the titles a busy mirror carries (`["Busy"]` when it is not
set). The rest comes from the settings the day-start briefs read: `timezone`, `principal_addresses`, the hold's title
and the personal markers.

## Why

The principal asked on 2026-11-30, through the operations seat, for a forward inventory reconciled at invitation,
amendment, day-start, day-close and weekly review, because a brief could predate a decisive message and a promise could
first appear after its delivery deadline. The rituals run it (synthesis-daily-rituals, each ritual's steps), meeting
prep builds on it (synthesis-meeting-prep, `references/readiness.md`), and the deadlines come from `lead_times.py`.
