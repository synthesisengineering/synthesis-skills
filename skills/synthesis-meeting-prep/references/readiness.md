# Readiness: each deliverable's records, and where its work stands

Read before preparing for any meeting whose work spans more than the day of it, before calling a pack ready, and at
each ritual that runs it. `readiness.py` keeps the records; this file is its contract, and the one later steps build on.
`<meeting-prep>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder in its private knowledge repository, the one the forward inventory uses
(synthesis-chief-of-staff, `references/forward-inventory.md`).

Contents: Who owns what · Keys and files · The states, and what ready needs · The commands · Each dependency's owner
and clock · Retries, hand edits and claims · Building on it · Why.

## Who owns what

The principal ruled on 2026-11-30 (R13, requirement 11): the calendar and the Chief of Staff own occurrence identity,
capacity and change detection (`occurrences.py`); the rituals own multi-day review, sweep freshness, deadlines and
escalation (`lead_times.py`); meeting prep owns research, audience modeling, deliverables, the one-screen pack and
capture. The owning project keeps the decision or the deliverable itself. `readiness.py` is meeting prep's part: it
records each deliverable, the versions written of it, the sources checked for them and what each depends on, and it
judges how far along each is. It reads the inventory and never writes it.

## Keys and files

Records are keyed by calendar account, occurrence id, artifact version and prerequisite: a list of five strings,
`[account, occurrence id, artifact, version, prerequisite]`, the first two the inventory's key
(`<account>|<occurrence id>`) split in two. A command may name any copy of a meeting on the principal's calendars
(`status --key` too); its
work is kept under the copy the inventory saw first (`work_key`), so one meeting on two calendars has one set of
records, and its time, people and attendance are read from the copy that stands for it now (`primary`).

| Record | Key | Holds |
|---|---|---|
| A deliverable | `[account, id, artifact, "", ""]` | whether it was promised (`explicit`) or found useful (`--inferred`), to whom, by whom, its source, the readers' reading days, zone and holidays, an earlier decision date, a hand-edited title |
| A version of it | `[account, id, artifact, "<n>", ""]` | its file, the file's SHA-256 when recorded, and each source checked for that version |
| A prerequisite | `[account, id, artifact, "", "<id>"]` | its kind, owner, what they owe, source, status, consequence of missing it, what can be done meanwhile, the owner's working days for it, the step it comes before, zone, holidays, a need-by time, and evidence |

Four append-only journals hold everything, each written by one script, one file per machine:
`occurrences/<host>.jsonl` (the inventory, `occurrences.py`), `work/<host>.jsonl` (these records, `readiness.py`),
`schedule/<host>.jsonl` (the dates of each step and the nudges sent, `lead_times.py`) and `briefs/<host>.jsonl` (each
brief's sources, items, facts, searches, staged actions and versions written, `brief.py`: [briefs.md](briefs.md)). How they are read, ordered and
locked is in [forward-inventory.md](../../synthesis-chief-of-staff/references/forward-inventory.md) ("The store and its
journals"). Never edit a journal by hand: a correction is a command, and the command is a later entry.

## The states, and what ready needs

Each deliverable is in one of six states, the first that holds:

1. `superseded`: its meeting was declined or cancelled, and it was not promised on its own. A deliverable that was
   promised stays, with the decision whether it is still owed put to the principal; nothing is sent or dropped before
   that. A meeting planned again gets its generated work back. A meeting missing from a read of its days (`gone`) is
   no cancellation: its work stays, with the gap named, until it is found by its id.
2. `ready`: a version is recorded and its file is as recorded; every material source of that version was checked after
   the meeting last changed (its time, people, rooms, agenda, files, location or organizer), after any reopening and
   within the freshness window (`--fresh-hours`, 24 unless the ritual says otherwise), with access to each; its meeting
   is where the inventory last read it, not missing from a read of its days; and every prerequisite is done, verified
   or waived by the principal. A review, approval, legal review or test done for an earlier version, or before any,
   counts only once verified again for the current one, or waived.
3. `waiting for a named decision`: a prerequisite of kind `decision` is open, and its owner is named in the state:
   `waiting for <owner>'s decision: <what they owe>`.
4. `work in progress`: a version exists and something keeps it from ready. It is usable: a brief with one unresolved
   input stays available, with that input named (`unresolved`).
5. `researching`: no version yet, and sources or prerequisites have begun.
6. `discovered`: recorded, nothing begun.

"Ready" is never said on a guess. What keeps a deliverable from it is listed in `not_ready`, each item in words. A
missing account (a calendar not read), a source with no access, and attendance not confirmed (an invitation not
answered) stay in the item's `gaps` and in its status line until they are resolved: none of them is dropped from the
summary. A meeting on the calendar proves no attendance: the item says `planned` for an accepted meeting and
`conditional` for an unanswered one, and nothing here records that anyone attended.

`status --record` keeps each determination that changed: ready, with its time and version, or reopened, with why. A
ready deliverable reopens when an attendee, its access, its time, its document, an outside fact or a prerequisite
changes; the reopening is shown as `reopened` with the time it was ready and the reasons. A determination of a record
another seat holds waits for that seat (`HELD`, and `held` in the JSON), as any write does.

## The commands

Each takes `--store <store>` and `[--config <prefs>] [--now YYYY-MM-DDTHH:MM] [--by <seat>] [--json]`. A write prints
`RECORDED`, or `UNCHANGED` when it would change nothing (a retry writes nothing), or `HELD` when another seat's claim
covers the record (nothing written, exit 1). Exit 0; 1 when held; 2 when refused, with one line on the error stream
beginning `readiness:`.

```bash
python3 -s <meeting-prep>/scripts/readiness.py discover --store <store>
python3 -s <meeting-prep>/scripts/readiness.py promise --store <store> --key "<account>|<id>" --artifact pack --to "<the readers>" --source "<where it was promised, with when>" [--promised-by "<who>"] [--inferred] [--read-days 2] [--zone <zone>] [--decide-by YYYY-MM-DDTHH:MM] [--holidays YYYY-MM-DD,...]
python3 -s <meeting-prep>/scripts/readiness.py require --store <store> --key "<account>|<id>" --artifact pack --id review-1 --kind review --owner "<who>" --owes "<what>" --source "<where it was asked>" --consequence "<what missing it costs>" --meanwhile "<what can be done meanwhile>" [--days 2] [--before review-2] [--zone <zone>] [--need-by YYYY-MM-DDTHH:MM] [--status open]
python3 -s <meeting-prep>/scripts/readiness.py mark --store <store> --key "<account>|<id>" --artifact pack --id review-1 --status done --evidence "<what shows it, with when>" [--for-version 1]
python3 -s <meeting-prep>/scripts/readiness.py waive --store <store> --key "<account>|<id>" --artifact pack --id legal --evidence "<the principal's own words, quoted, with when>"
python3 -s <meeting-prep>/scripts/readiness.py version --store <store> --key "<account>|<id>" --artifact pack --path <the pack>
python3 -s <meeting-prep>/scripts/readiness.py source --store <store> --key "<account>|<id>" --artifact pack --version 1 --id finance-export --supports "<the fact it supports>" --read-at YYYY-MM-DDTHH:MM [--source-version <its version>] [--access ok] [--range "<the part read>"] [--provider "<who can give access>"] [--account <the account read with>] [--context]
python3 -s <meeting-prep>/scripts/readiness.py edit --store <store> --key "<account>|<id>" --artifact pack [--id review-1] --field title --text "<the text>"
python3 -s <meeting-prep>/scripts/readiness.py claim --store <store> --key "<account>|<id>" --artifact pack [--id review-1]
python3 -s <meeting-prep>/scripts/readiness.py release --store <store> --key "<account>|<id>" --artifact pack [--id review-1]
python3 -s <meeting-prep>/scripts/readiness.py reopen --store <store> --key "<account>|<id>" --artifact pack --why "<the outside fact that changed>"
python3 -s <meeting-prep>/scripts/readiness.py status --store <store> [--key "<account>|<id>"] [--fresh-hours 24] [--record]
```

- **discover** records a `pack` for each meeting the principal plans to attend (accepted or organized, not yet over),
  once per meeting, under its copy first seen. It supersedes the generated work of a meeting declined or cancelled
  (`SUPERSEDED`), restores it when the meeting is planned again (`RESTORED`), and names a meeting missing from a read
  of its days (`MISSING`). It never creates work for an unanswered invitation: that is conditional, and only what
  was promised for it is prepared.
- **promise** records a deliverable someone asked for (`explicit`), or with `--inferred` one the work would gain from
  that no one asked for. `--read-days` is the readers' whole working days with it before the meeting. A promise is
  kept: made for a pack already superseded, it lifts the supersession, and if the meeting is off the principal decides
  whether it is still owed. An inferred one lifts nothing: it goes with its meeting.
- **require** records what the deliverable depends on; each field it asks for is required (below). `--kind` is
  `review`, `approval`, `input`, `decision`, `test`, `legal`, `interview`, `access` or `work` (the assistant's or the
  principal's own drafting). `--before` is the step it must be done before: another prerequisite, `delivery` or
  `meeting`. A new prerequisite starts `open`, before the `delivery`, with 1 working day; a later `require` that
  leaves out `--days`, `--before`, `--need-by`, `--zone`, `--holidays` or `--status` keeps what is recorded.
- **mark** moves a prerequisite to `open`, `requested`, `in-progress`, `done`, `verified` or `missed`, with its evidence;
  `--id delivery` marks the delivery itself. A `review`, `approval`, `legal` or `test` is of one version: the one
  current when its round starts, at its first status past `open` (by `mark`, or `require --status`) or the first after
  it was settled, and version 0 when none is recorded yet, so that version 1 needs it too. A round in progress keeps
  its version, so a pack changed while its reader reads it needs that reader again: a new request starts a round on
  the version there is then, `--for-version` names another, and `open` unbinds it. A waiver is refused here: only the
  principal waives, through **waive**, with the principal's own words quoted with when, and it holds for every version.
- **version** records the file as the next version when its bytes differ from the last one recorded. A file changed
  since then and not recorded keeps the deliverable from ready: a hand edit is never written over, and is recorded
  or restored by a person's choice.
- **source** records a source checked for a version (or, with no `--version`, research before the first): when it was
  read, the fact it supports, and its access. `--access none` with `--provider` names who can give it; `partial`
  needs the `--range` read. A research source with no access stays among the unresolved inputs of every version
  until a version's own check of that source reaches it. `--context` marks a source that informs but decides
  nothing.
- **edit** replaces a deliverable's `title` or `note`, or a prerequisite's `owes`, `consequence`, `meanwhile` or `note`,
  as text a person or an agent chose. That text then holds against every later write but another edit.
- **claim** and **release** hold a record for one seat (`--by`, or the harness's session).
- **reopen** says an outside fact changed; sources checked before it no longer count.
- **status** prints one line per deliverable: `READY`, `WAITING`, `WORKING`, `RESEARCHING`, `DISCOVERED` or
  `SUPERSEDED`, its meeting, its version, what keeps it from ready (`unresolved:`, `open:`), its gaps, and a `GAP` line
  for each calendar not read. `--json` gives each item's `key`, `occurrence`, `artifact`, `title` and `calendar_title`,
  `start`, `attendance`, `state`, `usable`, `ready`, `not_ready`, `version`, `path`, `explicit`, `to`, `promised_by`,
  `waiting_for`, `unresolved`, `gaps`, `prerequisites`, `claimed_by`, `hand_edited`, `reopened`, `superseded` and
  `decision`, and the global `gaps` and `counts` (and `held`, with `--record`, for a determination another seat's claim
  holds back).

## Each dependency's owner and clock

An open dependency carries who can act (`--owner`), what they owe (`--owes`), its source (`--source`) and status, the
consequence of missing it (`--consequence`) and what the assistant can do meanwhile (`--meanwhile`); `require` refuses
one without any of them. When it must be available comes from the rituals: `lead_times.py` plans each step back from
the meeting through the readers' reading days, each owner's zone, holidays and working days, and any need-by time,
and names the first action, its owner and the dated handoff (synthesis-daily-rituals, `references/scripts.md`). A
live blocker is surfaced there early, grouped by owner for one message, and a nudge is proposed once for each date.

## Retries, hand edits and claims

Every command can be run again. A write that would change nothing writes nothing; one keyed like an existing record
updates it in place, so rebooking a meeting (the same occurrence id at another time) moves its deadlines and never
duplicates its work. Text edited by hand (`edit`) is kept against any later write but another edit: a calendar that
renames the meeting changes `calendar_title`, never the `title` a person chose. A record another seat claims is left as
it is, and a write that would change it prints `HELD` with the seat's name: contribute through that seat
(`synthesis msg <seat>`), as binding rule 12 says for a pack.

## Building on it

The brief steps (refreshing sources, the early meeting, research against decisions, the preparatory work, the private
brief and closing the loop) are `brief.py` ([briefs.md](briefs.md)), and they record what they do through these
commands and read the state back from these records: a source read is `source` with its read time and the fact it supports; a pack written
or refreshed is `version`; a promise found in a thread is `promise`; something owed is `require`, and its delivery
`mark`; the principal's waiver is `waive`. Nothing they write goes around the journals, so the states stay honest.

## Why

The principal asked on 2026-11-30, through the operations seat, that a brief opened just before a meeting say what
the room can decide, carry what it needs, and name the promise, approval or missing fact still open, because a polished
document can still leave the principal unprepared: a brief can predate a decisive message, an attachment can be listed
without being read, and a promise can first appear after its deadline.
