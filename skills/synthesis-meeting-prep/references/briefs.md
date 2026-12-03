# The brief pipeline: a brief built from what was read, scoped to its readers, and its meeting's loop closed

Read before drafting a brief or a pack for any meeting, before staging anything that needs the principal, and after the
meeting, when its record exists. `brief.py` keeps the records; this file is its contract.
`<meeting-prep>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-meeting-prep`.
`<store>` is the workspace's readiness folder, the one the readiness records use ([readiness.md](readiness.md)).

Contents: What it is for · Who owns what · Its records · The commands · Refresh before drafting · The early meeting ·
Research, action and decision · The question asked, answered whole · The preparatory work and what waits for the
principal · Owners and clocks in the brief · The private brief and a room's pack · Closing the loop · The rituals · Why.

## What it is for

The principal asked on 2026-11-30, through the operations seat (R13, requirements 3 to 9), that a brief opened just
before a meeting say what decision the room can make, carry the material to make it, and name each promise, approval
or missing fact that still needs attention. A polished document can still leave the principal unprepared: a brief can
predate a decisive message, an attachment can be listed without being read, and a promise can first appear after its
deadline. `brief.py` makes the brief answer to its evidence: each source it reads, each fact it rests on, each item the
room decides, each action that waits for the principal, and each decision and commitment the meeting makes.

## Who owns what

Meeting prep owns research, audience modeling, deliverables, the one-screen pack and capture (requirement 11).
`brief.py` is that part's script: it keeps the brief's own records and writes the brief and each room's pack. What
the readiness records keep, it keeps through `readiness.py`'s commands and never around them: each source read for a
deliverable and for each version of it, each version written, each prerequisite and its mark, each delivery. The Chief
of Staff's inventory (`occurrences.py`) says which meeting a key names; the rituals' schedule (`lead_times.py`) says
when each step is due. The owning project keeps each decision and commitment.

## Its records

A fourth journal beside the inventory's, the readiness records' and the schedule's: `briefs/<host>.jsonl` under
`<store>`, written only by `brief.py`, one file per machine, append-only, read and locked as the others are
([forward-inventory.md](../../synthesis-chief-of-staff/references/forward-inventory.md), "The store and its journals").
Its records are keyed as the readiness records are, by calendar account, occurrence id, artifact and version, with the
record's own name last:

| Record | Key | Holds |
|---|---|---|
| A source | `[account, id, "", "", "source:<id>"]` | its kind, the fact it supports, its read time (or `expected`, not read yet, with when the full sweep reads it), its version, the account that read it, its access, range and provider, its link, the query that found it, the items it bears on, its scope and restricted subject, and whether it was seen only quoted in a reply |
| An item | `[account, id, "", "", "item:<id>"]` | its question, decision maker, due time, what answers it, the deliverable promised for it, the people who depend on it, the request behind it (who asked and where, the day it was asked, and the decision maker it was relayed from) or that it is inferred, and the population, systems and proof it asks about, or that it names none |
| A fact | `[account, id, "", "", "fact:<id>"]` | its item, kind (and what a measure counts), what it says, its source, scope and restricted subject; and for an answer, its date, or that it is undated with its owner, the evidence still missing and the next date to settle it, the population, systems and proof it covers, and whether it is an interim milestone |
| A search | `[account, id, "", "", "search:<id>"]` | its item, where it looked, its query and what it found; then the bounded read that ended it, or the named gap |
| An action | `[account, id, artifact, "", "action:<id>"]` | its kind, readers, the exact action, its deadline and review hours, whether it is principal-only, its state and each step's evidence |
| A version written | `[account, id, artifact, "<n>", "built"]` | when it was written and last confirmed against its meeting, its path and the readers it was written for, every source, fact and item it was built from and which of them its readers could see, and a digest of each block it wrote |
| A write under way | `[account, id, artifact, "", "pending"]` | the digests of the blocks a write is about to put in its file, recorded first, so a write cut off after replacing the file is finished by the next one, never refused as a hand edit |
| A restricted subject | `["", "", "", "", "subject:<id>"]` | the terms that mark it, the people it is open to, and where it was said to be restricted |
| A capture | `[account, id, "", "", "capture:<id>"]` | a decision or commitment, its record and where in it, the words said and who said them, the owner, due date, consequence and meanwhile |
| A closed loop | `[account, id, "", "", "loop"]` | the owning project and the file written there, the next meeting, the commitments carried, who the record shows present |

A retry records nothing new: a write that would change nothing writes nothing, and one keyed like a record updates it in
place. An option left out keeps what is recorded. A deliverable another seat claims in the readiness records
(`readiness.py claim`) is left as it is, and any write about it prints `HELD` with the seat (exit 1): contribute through
that seat, as binding rule 12 says for a pack. A file another live session claims on the board is held the same way.

## The commands

Each takes `--store <store>` and `[--config <prefs>] [--now YYYY-MM-DDTHH:MM] [--by <seat>] [--json]`. A record prints
`RECORDED`, `UNCHANGED` or `HELD`; `write` and `close` print `WROTE` or `UNCHANGED` with the file. Exit 0; 1 when held,
or when `status` finds something waiting; 2 when refused, with one line on the error stream beginning `brief:`.

```bash
python3 -s <meeting-prep>/scripts/brief.py restrict --store <store> --subject <id> --terms "<word>,<word>" --people "<address>,<address>" --source "<where it was said, with when>"
python3 -s <meeting-prep>/scripts/brief.py source --store <store> --key "<account>|<id>" --id <source> --kind <kind> --supports "<the fact it supports>" --read-at YYYY-MM-DDTHH:MM [--source-version "<its version>"] [--account <the account read with>] [--access ok|partial|none] [--range "<the part read>"] [--provider "<who can give access>"] [--link <url>] [--query "<the search>"] [--item <item>,...] [--scope room|internal|principal] [--subject <id>] [--context] [--quoted] [--artifact <deliverable>]
python3 -s <meeting-prep>/scripts/brief.py source --store <store> --key "<account>|<id>" --id <source> --kind <kind> --supports "<what it would support>" --expected [--due YYYY-MM-DDTHH:MM]
python3 -s <meeting-prep>/scripts/brief.py item --store <store> --key "<account>|<id>" --id <item> --question "<the question>" --decider "<who decides>" --due YYYY-MM-DDTHH:MM (--asked-by "<who>" --request "<the request, quoted, with when>" --asked-on YYYY-MM-DD [--relayed-from "<the decision maker it was relayed from>"] | --inferred) ([--population "<whom or what it covers>"] [--systems "<system>,<system>"] [--proof "<the proof asked for>"] | --names-none) [--needs <kind>|measure:<what it counts>] [--deliverable <deliverable>] [--dependents "<who>;<who>"] [--scope <scope>] [--subject <id>]
python3 -s <meeting-prep>/scripts/brief.py fact --store <store> --key "<account>|<id>" --id <fact> --item <item> --kind <kind> [--measure <what it counts>] --says "<the fact>" --source <source> [--scope <scope>] [--subject <id>] [--date YYYY-MM-DD | --undated --owner "<who owns it>" --missing "<the evidence still missing>" --settle-by YYYY-MM-DD] [--population "<whom or what it covers>"] [--systems "<system>,<system>"] [--proof "<the proof it gives>"] [--interim]
python3 -s <meeting-prep>/scripts/brief.py search --store <store> --key "<account>|<id>" --id <search> --item <item> --in "<where it looked>" --query "<the search>" --found <n> [--outside]
python3 -s <meeting-prep>/scripts/brief.py search --store <store> --key "<account>|<id>" --id <search> (--read "<the bounded range read>" --source <source> | --gap "<what is missing, and who could say>")
python3 -s <meeting-prep>/scripts/brief.py action --store <store> --key "<account>|<id>" --artifact <deliverable> --id <action> --state draft|staged --kind send|share|spend|file|deploy|credentials --to "<address>,..." --what "<exactly what is done>" --deadline YYYY-MM-DDTHH:MM [--review-hours <n>] [--principal-only]
python3 -s <meeting-prep>/scripts/brief.py action --store <store> --key "<account>|<id>" --artifact <deliverable> --id <action> --state approved --evidence "<the principal's own words, quoted, with when>"
python3 -s <meeting-prep>/scripts/brief.py action --store <store> --key "<account>|<id>" --artifact <deliverable> --id <action> --state sent|done|acknowledged --source "<where it shows>" --read-at YYYY-MM-DDTHH:MM
python3 -s <meeting-prep>/scripts/brief.py write --store <store> --key "<account>|<id>" [--artifact <deliverable>] [--for principal|room|<address>,...] [--path <file>] [--purpose "<the principal's purpose>"] [--ask "<the exact decision or ask>"] [--fresh-hours 24]
python3 -s <meeting-prep>/scripts/brief.py status --store <store> [--key "<account>|<id>"] [--fresh-hours 24]
python3 -s <meeting-prep>/scripts/brief.py capture --store <store> --key "<account>|<id>" --id <capture> --kind decision|commitment --text "<what>" --record transcript|notes|summary --at "<where in the record>" [--quote "<the words as said>" --said-by "<who>"] [--owner "<who>" --due YYYY-MM-DD --consequence "<what missing it costs>" --meanwhile "<what can be done meanwhile>"]
python3 -s <meeting-prep>/scripts/brief.py close --store <store> --key "<account>|<id>" --project <the owning project's folder> [--next "<account>|<id>"] [--present "<name>,<name>"]
```

`status` covers the meetings not yet over, and a past one only when `--key` names it: a meeting that has met is the
debrief's, save each action of it not yet sent or done, which stays until its source shows it. It prints one line per
brief or pack: `UPDATE` (something it was built from changed since it was written: a record its readers may see added,
changed in any field or taken from them; in the principal's brief, what is held for the principal's send or approval,
who it waits on, a loop carried in, a search for one of its items or the meetings that overlap it; the meeting itself,
or its file), `EARLY`
(sources it has not read yet), `CURRENT` or `UNWRITTEN`, with its
meeting, version and file, and under it each change, each missing source and how long is left to surface the change.
Then a `REFUSE` line for each answer a brief or pack would give that cannot stand ("The question asked, answered
whole"), a `LAPSED` line for each undated outcome whose next date to settle it has passed, a `HELD` line for each action held for the principal's own send, an `APPROVE` line for each one staged for the
principal's approval, an `OPEN` line for each other item its evidence does not answer, and a `SEARCH` line for each
search that found nothing and has not ended. `--json` gives `briefs` (each with `evidence`, `changes`, `missing`,
`surface`, `usable`, `next_check`, `prep_status`, `refresh`, `carried` and `refused`), `items` (each with what it asks
about, or `names_none`, whether it `asks`, its `full` outcome's facts and `refused`), `sources`, `searches`, `actions`,
`gaps`, `lapsed` and `counts`.

## Refresh before drafting

Requirement 3. A brief is drafted after the latest completed workspace sweep (`--kind sweep`, read at the time it
completed) and a direct read again of the occurrence (`occurrence`), its live thread (`thread`) and the participants'
recent messages (`messages`), each after that sweep and after the meeting last changed. `write` refuses until they are
recorded, and names what is missing. A read that finds nothing is still a read: record it with what it found. Open
what could change the decision, each with its own kind: the referenced document (`document`), the selected tab (`tab`),
attachments, comments, tracker rows, decks, the earlier verbatim record (`transcript`), internal knowledge
(`knowledge`), operational evidence (`operational`) and a primary outside source (`external`) where the answer depends
on a current outside fact.

- **Each source carries its read time or version and the fact it supports.** `--supports` is required and `--read-at`
  is when it was read, never later than now; `--source-version` says which version of a document was read.
- **The authorized account only.** A source read through an account (an occurrence, thread, messages, document, tab,
  attachment, comments, tracker, deck or transcript) names it with `--account`, and an address there must be one of
  the calendars this workspace's inventory reads. Another workspace's account is refused.
- **No restricted or private context in an outside search.** An `external` source's `--query`, and a `search
  --outside`, are refused when they carry a term of a restricted subject (`restrict`). Choose sources for the question.
- **What readiness keeps.** Each read goes to the readiness records as research for the deliverable (`--artifact`,
  the pack at first), and `write` records each one on the version it writes, with its own read time: the readiness
  records then judge freshness as they always do.

## The early meeting

Requirement 4. When the full sweep would finish after the first meeting starts, do a focused sweep now (the refresh
above), record each source the full sweep still has to read with `--expected` (and `--due`, when the sweep is expected
to read it), and `write` the brief: it is usable, and its `**Missing sources:**` line names each unread source and when
the sweep reads it. Each expected source is a prerequisite of the readiness records (`read-<source>`, owed by the
assistant), so the deliverable is never ready while it is unread.

When the full sweep reads a missing source, record it again, read: the prerequisite is marked done, and `status` shows
the brief `UPDATE` with what the source now says and the items it bears on. `write` again updates the same brief in
place, the same file, never a second one; its `**Changed since version <n>:**` line says what changed, its source and
the decision it affects, and `status` says how many minutes are left to surface it to the principal, or that the
meeting has begun and the change belongs in its follow-up. A file's time proves nothing: touching a brief changes no
state, and its `**Briefed:**` line moves only when what the brief says moves.

## Research, action and decision

Requirement 5. Each agenda item (`item`) keeps its question, decision maker, due time, the deliverable promised for it
(which the readiness records must hold) and the people who depend on it apart, each in a field of its own. A request
explicitly made names who asked and where, quoted with when (`--asked-by`, `--request`), and the day it was asked
(`--asked-on`); a useful contribution no one asked for is `--inferred`, and the two never mix.

Each fact behind an item (`fact`) is of one kind: a permission, a proposed outcome (`proposal`), a cost estimate
(`estimate`), a planned release, actual spend (`spend`), an acceptance, a publication, a measure (with what it counts)
or a statement. An item that `--needs` a kind is answered only by a fact of that kind, from a source read whole: a cost
estimate is no actual spend, a proposed outcome no acceptance, a planned release no publication, and a measure never a
stand-in for another (clicks are never sales). A fact seen only quoted in a later reply (`--quoted` on its source)
answers nothing until the original message is read. A source with no access that bears on an item (`--item`) is named
in it, with who can provide it.

A search that finds nothing proves nothing: `search --found 0` keeps its item open until it ends in a bounded direct
read (`--read`, naming the range read and the source recorded for it) or a named gap (`--gap`, what is missing and who
could say).

## The question asked, answered whole

A63, the operations seat's report of 2026-12-02, and its first review. An asked item keeps the question whole: who asked
and where, the day it was asked (`--asked-on`, never a day still to come) and, when someone passes on another's
question, the decision maker it was relayed from (`--relayed-from`). It records the question's scope: the population
it covers (`--population`: every team, every new order, the full eligible archive), the systems or applications it
names (`--systems`, each once, case and spacing aside) and the proof it asks for (`--proof`: checked automatically,
usable inside the application), or `--names-none` when the question names none of them, so a seat that misses the
scope is stopped rather than left unchecked. A scope recorded later replaces that statement.

An answer is a fact with its outcome: the day it is or will be so (`--date`), or `--undated` with who owns it
(`--owner`), the evidence still missing (`--missing`) and the next date to settle it (`--settle-by`, today or later).
The owner and the missing evidence name something: a placeholder such as "TBD", "unknown" or "n/a" is refused. To an
item that names a scope, an answer says what it covers in the same words: its `--population`, the `--systems` of the
question it covers and its `--proof`, and only those the item records (`fact` refuses the rest). A fact with no outcome
is evidence: it answers nothing and is shown after the answers, labelled so (`Evidence:`).

- An answer that covers less than was asked (another population, none of the systems named, another proof, or a part
  of the scope it leaves unsaid) cannot stand as the answer. It is restated `--interim` and shown as an interim
  milestone, less than asked; an interim milestone is said only under a question that names its scope.
- The full outcome stands beside it for each system the question names, one answer each: dated, or undated with its
  owner, the missing evidence and the next date to settle it. A full answer is never labelled interim; the label
  clears only when its outcome is restated.
- A settled or moved outcome is the same fact restated: record it again under its id, with the new date or the undated
  details, its words and the source that says so. A second fact giving the full outcome for a part is refused as it is
  recorded, naming the fact to restate, so the reply gives one outcome for each part.
- The item is answered only once each part of its full outcome is dated, from a source read whole; until then its open
  line names each undated part, with its owner, the missing evidence and the next date, and each interim milestone.
  Use `--needs` to say which kind of fact settles a scoped question. Until the kind is recorded, the brief keeps the
  question open and shows the facts as evidence. A partial read can support a note but cannot establish the outcome.
  A direct, complete source can establish that an outcome is still undated. Record the owner's statement as such,
  with the missing evidence and next date to check, until a fact of the requested kind establishes the date.
  A proposal dated for every shop is still evidence when the question asks which shops accepted. A secondhand account
  of acceptance stays evidence too. The reply leaves the outcome open until a source supports it.
- Under an item that names no scope a fact is judged as any other: a dated one shows its date and an undated one its
  owner, missing evidence and next date, and neither is labelled the full outcome or an interim milestone. An undated
  fact answers no question.

`status` names each answer that cannot stand on a `REFUSE` line (`refused` in `--json`), for the brief and for each
pack whose readers see it, and each undated outcome whose next date has passed on a `LAPSED` line naming its owner
(`lapsed` in `--json`), and exits 1 while either stands. Each refusal says how to clear it. `write` refuses a brief or
pack that would answer less than was asked, and a send or share of a reply refuses the same, for the readers the pack
was written for or, before it is written, the readers it goes to: a full outcome kept from a pack's readers leaves its
interim milestones alone there. A room's pack puts each fact under its own question: under a question that names its
scope, the full outcome first, then each interim milestone, then the evidence, and `No full outcome yet`, with what the
question asks, when it has none; a fact whose question its readers may not see stays out of the pack with it.

A reply drafted outside a brief, in mail or chat, is held to the same rule by hand: keep the question whole, match each
answer to the population, systems and proof asked, label a narrower one as an interim milestone, and give the full
outcome dated, or undated with its owner, the missing evidence and the next date to settle it
(synthesis-executive-communication, references/writing-upward.md, "Answer the question that was asked").

## The preparatory work and what waits for the principal

Requirement 6. Within authority, do the work the meeting needs before it: reconcile figures, inspect a working demo,
test each link with the intended account, check the document version and each reader's access, assemble the decision
table or write the missing deliverable. Each is a prerequisite of the readiness records (`readiness.py require`, kind
`work` or `access`, then `mark` with its evidence): a test of a link or a demo is `work`, since kind `test` is a check
of the deliverable's own text, done for one version. Each material conclusion in the brief is a fact with its source.

What needs the principal (a send, a share, a spend, a filing, a deploy or a credential) is an `action`, and its states
are distinct:

- `draft`: being written; `staged`: the exact action prepared, its text and readers, for the principal to review from
  its review time (`--review-hours` before its deadline).
- `approved`: the principal approved this exact action, in the principal's own words quoted with when (`--evidence`),
  and the version of its deliverable then written. Once the deliverable is written again (or its file changed), the
  action waits for approval again, and it is sent or done only on the approval of the version that goes; an action
  the principal's own brief carries goes to no one, so it is approved once.
- `sent` (a send or share) or `done` (the rest): only when its source shows it, read after it was staged or approved
  (`--source`, `--read-at`). A read from before shows nothing; no one's word is a source.
- `acknowledged` (a send or share): the recipient's reply, read after the send.

No state goes back, and from approval on an action is the one approved: its kind, readers, words, deadline and review
time cannot change, and a changed action is staged again under a new id. A principal-only action (`--principal-only`)
is the principal's to make, so no one approves it: it goes from staged to sent when its source shows it, and until then
the brief shows it under `**Held for your send:**` with its deadline, its review time and the finished deliverable's
file. A sent send or share marks the deliverable's delivery in the readiness records with its source, unless the
delivery is already settled there. A send or share goes only to the readers its pack was written for, only while the
pack is as its records stand (one out of date is written again first), never carries a restricted term of a subject any
recipient is outside of, and never carries the principal's own brief.

## Owners and clocks in the brief

Requirement 7, as the brief uses it. Each open prerequisite of the deliverable is shown under `**Waiting on:**`,
grouped by owner for a single decision, with what they owe and when it is due (the rituals' schedule, or its need-by
time); its source, status, the consequence of missing it and what the assistant can do meanwhile are listed under
Evidence. A reopened determination, a decision owed by a named person and a missing input appear in the prep status in
the readiness records' own terms. Nudges stay the rituals' (`lead_times.py`), proposed once per date.

## The private brief and a room's pack

Requirement 8. `write` writes the principal's own brief (the pack, always for the principal alone) or a pack for others
(another deliverable, `--for room` or the readers' addresses), in the workspace's folder of prep packs, named as the
day-start names a pack (`YYYY-MM-DD-HHMM-<title>.md`, a room's pack with its deliverable's name added), inside the
workspace's own records and never elsewhere. A file keeps the readers it was first written for, a pack for the room
included, whoever later leaves the invitation: a pack for other readers is a deliverable of its own. What the script
writes sits in blocks of its own, between `<!-- brief:<name> -->` and `<!-- /brief:<name> -->` lines: the header, the
status (or, in a room's pack, the agenda and what the room has) and the evidence. Every other line is kept as it is; a
block edited by hand since it was written is refused, never written over. A file written before these blocks gets them,
the header lines under its title taken into the header block. A write with nothing new changes nothing: the file, its
version and the checks made of it stand.

The private brief leads with the principal's purpose and the exact decision or ask (`--purpose`, `--ask`, required for a
new brief). Its status block shows the usable meeting time (what is left of it, less what other planned meetings
overlap), the prep status, the next check (the earliest of the full sweep's read, the last look thirty minutes before,
the oldest source leaving its freshness window, a prerequisite's due time, and an action's review time or deadline),
and, where they apply, what changed since the last version, each calendar conflict the meeting is a side of and that is
not settled (`**Conflict:**`, first: its id, the other meeting, where it stands and what it waits on, as the Chief of
Staff's `conflicts.py` keeps it), the missing sources, what is held for the principal's send or approval, who it waits
on, the open items, and what a closed loop carried in. While such a conflict stands, the prep status names it as what
keeps the brief open, so the brief never says nothing is open, and a change in the conflict changes the brief's
evidence, so the next brief step refreshes it (A62). Each line shows three entries and lists
the rest under Evidence, so the core stays on one screen. A check of the brief itself (a review, approval, legal check
or test, done for one version) is named there without its state, since stating it would change the text it checked; its
state, and its due time in the next check, are in `status` and the readiness records. The few facts that change the
decision, concrete options, a recommendation, any missing fact that could reverse it, links to finished material, terms
the room may not know, and credit for the people who did the work are written around the blocks
([structures.md](structures.md), "Brief"). `prep_lint.py --brief` checks the order, the three status lines, a
recommendation for options, the core's screen and evidence pasted into it (requirements.md, R14 and R15).

Each record is read only by those its scope admits: `principal` (the default for a record with no restricted subject:
the principal alone), `internal` (people of the principal's own organization) or `room` (the meeting's people), and,
for a record of a restricted subject (`restrict`; the default scope is then `room`), only that subject's people. A
fact takes its source's scope unless it names its own, and the restricted subject of the fact, its item or its source. A
guest the calendar names with no address is a reader no scope or subject admits, and is named in the header. A room's
pack is written from what every reader may read, links only the sources it cites, and is checked with the linter's
share check before it is written. The principal's own brief carries principal-only and internal matter, but keeps out a
restricted matter whose people are not all of this room, so it never reaches a mixed room: its `**Restricted:**` line
counts the matters marked so that stay out. Nothing the script writes carries a term of such a matter: an action's
words, a prerequisite, a change, a loop carried in, a meeting that overlaps it or a record not marked with its subject
that would show one reads `restricted matter, kept out of this brief` in its place, and a record taken from the brief
is counted, never named, so no record a command cannot re-word holds the brief back. The text written around the blocks
that carries one is refused until it does not. Run `prep_lint.py --share --restricted-term <term>` on any pack others
read (requirements.md, R16).

## Closing the loop

Requirement 9, after the meeting, in the debrief loop ([debrief-loop.md](debrief-loop.md), step 6). `capture` records
each decision and commitment with its record (`transcript`, `notes` or `summary`) and where in it; only a transcript
gives the words said (`--quote`, `--said-by`), and a commitment needs an owner, a due date, the consequence of missing
it and what can be done meanwhile. Nothing is captured before the meeting begins.

`close` writes them once to the owning project, `<project>/resources/meetings/YYYY-MM-DD-HHMM-<title>.md`, inside this
workspace's records: one file per meeting (two meetings of one title at one time told apart by the meeting's id), each
item once, written again in place as delivery evidence arrives. A meeting closed into one project is closed into no
other. Each commitment is carried into the next meeting's dependencies (`--next`, or the next occurrence of the same
series): a prerequisite of that meeting's pack with its owner, what it owes, the record it came from, its consequence
and meanwhile, and its due date as its need-by time; its delivery is marked there (`readiness.py mark`), and the next
`close` writes the evidence of delivery into the project's record. Commitments carried into a meeting stay with it while
it is planned, and one id already a dependency there, carried from another meeting or recorded by hand, is refused:
capture the commitment under another id. A capture recorded again from notes or a summary keeps no quote.
The record says what it rests on: the transcript, notes or a summary, and a summary's items are marked as its account,
not the words said. Its attendance line says who the transcript shows speaking (`--present`), or, where only a summary
or an unanswered invitation exists, that neither shows who attended nor the words said; a calendar's word proves no
attendance. The next meeting's brief shows what was carried in.

## The rituals

The rituals run the pipeline at their brief steps (synthesis-daily-rituals, `references/day-start.md` Steps 1a and 4,
`references/day-sweep.md`, `references/day-end.md`):

- `meeting_briefs.py --store <store>` judges a brief the records hold by its evidence: `refresh` when anything it was
  built from changed, `early: missing <sources>` while it has not read them all, and never a file's time. A meeting
  moved to another day is matched to its one brief by the meeting's id, and a room's pack is never taken for the
  principal's brief. It also lists each calendar conflict not yet settled, and names it on its meetings' lines.
- At day-start, the first meeting's early brief comes from a focused sweep before the sync; after the sync, `brief.py
  status` names each brief to update in place, each change to surface before its meeting, each answer that cannot
  stand (`REFUSE`), set right before the brief is written, and each undated outcome whose next date has passed
  (`LAPSED`), its owner asked again.
- The Day Sweep reconciles each brief with what it read the same way.
- At day-end, tonight's briefs are written through `brief.py`, so the morning tells a correction from a reread, and
  each meeting that ended today with a record is closed.

## Why

The principal asked on 2026-11-30, through the operations seat, that the brief steps close the gaps between gathering
sources and the meeting: a brief that predates a decisive message, an attachment listed without being read, a promise
that first appears after its deadline. Judge success by what the principal can do in the room. On 2026-12-02 an
operations seat found a brief written for a standing 1:1 that a workshop overlapped: no usable minutes, "nothing open",
and a recommendation to catch up next time, while the 1:1 had been missed and a replacement promised (A62). A brief now
carries the conflict until the calendar or the principal settles it. The same day, the operations seat found a draft
reply that answered when every new order would be checked automatically across two ordering systems, and when a full
archive would be usable in two named applications, with a pilot date for one team and an index date: both accurate,
and the requester would have had to ask again (A63). An item now keeps the question whole, and an answer that covers
less stands only as an interim milestone beside the full outcome. Its first review found a narrow answer reaching the
reply through another item, answers labelled the full outcome unmatched, evidence refused and a moved date with no way
out; a room's pack now puts each fact under its own question.
