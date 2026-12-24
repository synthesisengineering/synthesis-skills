# The plan file

An autopilot run is one markdown plan file in the project, plus the checkpoints
(CONTEXT.md, the session log) and lessons it produces; nothing else (R6.1).

The plan file is the mode's survival mechanism. Chat context compacts; the plan file does not.

It is also the switch the turn-end check reads, so a few lines have fixed
spellings, described here.

## Contents

- [Where it lives](#where-it-lives)
- [Header lines](#header-lines): the lines before the first `##` heading, which the check reads
- [Status values](#status-values): what each status asks of the agent
- [Sections](#sections): the checklists and how evidence is written
- [Ready work](#ready-work) covers software groups, independent work and waits.
- [Origins and the count](#origins-and-the-count): each item's origin and times, what `cycle` counts, when it stops the run, and the principal's answer
- [Default standing checklist](#default-standing-checklist)
- [Template](#template): copy this to start a run
- [Cadence](#cadence)
- [Ownership and takeover](#ownership-and-takeover)

## Where it lives

`<project>/resources/artifacts/<date>-<task-slug>-autopilot-plan.md`, inside the
synthesis project the work belongs to (synthesis-project-management). If the work
has no project yet, create one through that skill first: every record and
artifact of a run lives in the project, never only in a harness's private store
or a scratchpad (R9.2).

Write the plan from the [template](#template), then engage it:

```sh
python3 -S "$HOME/.synthesis/v5/current/skills/synthesis-autopilot/scripts/autopilot_cli.py" engage --plan <plan path>
```

Engage refuses a plan with no `- [ ]` items under `## Checklist`, none under
`## Completion criteria`, or no `Horizon:` line, and refuses a plan another live
session owns. Otherwise it claims the plan file on the coordination board (so
no other session can write or commit it), fills `Owner session:`, `Status:` and
`Engaged:` when they are empty, adds any missing standing-checklist items, and
points the turn-end check at the plan. Its output is shown in
[turn-end-check.md](turn-end-check.md#helper-commands).

## Header lines

One per line, `Name: value`, before the first `## ` heading. Bold markers are
allowed. A value written as `<placeholder>` counts as empty. Lines inside HTML
comments or fenced blocks are ignored everywhere in the file, so comments can
carry guidance.

| Line | Values | What reads it |
|---|---|---|
| `Status:` | `running`, `waiting`, `blocked`, `paused`, `done`, `incomplete — <reason>`, `cancelled — <reason>` | The turn-end check and `close` (see [Status values](#status-values)) |
| `Owner session:` | The harness's session id; `engage` fills it | The check acts only for the owning session; any other session is never blocked |
| `Engaged:` | ISO time with offset; `engage` fills it | The 60-minute grace for a continuation's first wake |
| `Horizon:` | `turn`, `sitting`, `overnight` or `days`, then "until <when>" | `overnight` and `days` require a continuation and a backstop |
| `Continuation:` | The mechanism that causes the next turn, with its job id, or `none: this sitting only` | Needed while waiting; must read `deleted <time>` (or `ended`, `stopped`) before close |
| `First wake:` | `not yet`, or the time the first wake was observed | A scheduled continuation counts once a first wake is recorded, or within 60 minutes of `Engaged:` |
| `Backstop:` | Scheduler job and `stop: <how to stop it>`, or `none (<why>)` for short horizons | Required for `overnight`/`days`; must read `deleted <time>` before close |
| `Waiting on:` | The external event and when it is due | Required while `Status: waiting` |
| `Silent after:` | Minutes (default 480, the board's eight-hour stale rule) | How long the plan may sit unchanged before another session may take it over |
| `Harness:` | `claude-code`, `codex` or `muse` | Information for whoever resumes the run |
| `Principal answer:` | After the count stops the run: the principal's reply in quotes, word for word, then where they gave it and when; one line, updated in place, never written from the agent's own judgement | `cycle` and the turn-end check: a quote whose first word is `continue` or `narrow`, dated after the count blocker's alert and inside the last 24 hours, lets the run go on (see [Origins and the count](#origins-and-the-count)) |

## Status values

- **running**: work is in progress. At turn end the check asks for the next
  open checklist item unless a background task the harness reports (Claude
  Code's `background_tasks`) will wake the session.
- **waiting**: no item can advance until an external event (CI, a reply, a
  scheduled export). Requires `Waiting on:` and a continuation that will wake the
  session: one the harness reports (`session_crons`, `background_tasks`), or a
  recorded `Continuation:` whose first wake was observed or is still inside the
  60-minute grace. Overnight and longer horizons also need the backstop.
- **blocked**: every remaining path needs the principal (a fact only they know,
  a value trade-off, an approval, a credential). Each open blocker carries its
  own `alerted <time> (<outcome>)` note, and a blocker that says a capability is
  missing carries `probe: <command> -> <output>`.
- **paused**: the principal asked to pause. Write who asked and when after the
  word. Never the agent's own choice: using up a budget or a context window is
  not a pause.
- **done**: every checklist item and completion criterion checked with evidence,
  every standing item dispositioned, no open blocker, every file under
  `## Required evidence` present inside the project, and every scheduled job
  recorded as deleted.
- **incomplete — <reason>** and **cancelled — <reason>**: an honest close short
  of the goal. The reason is required, and scheduled jobs must still be deleted.
  Incomplete closure preserves the work and the reason; it cannot be presented as success.

## Sections

Checklists use `- [ ]` (open) and `- [x]` (done). Evidence or a waiver follows
` — ` (an em or en dash, or `--`) after the item text.

- **Checklist** holds the deliverables in priority order. Give each a stable
  number, its [origin and times](#origins-and-the-count) and a next action.
  For a software backlog use [ready work](#ready-work).
- **Completion criteria**: what "done" means, each checked as
  `- [x] <criterion> — <command or observation and its result>`. A criterion
  checked without evidence is not met: missing evidence stays unknown, never a pass.
- **Required evidence**: one cited file per list item (a markdown link, a
  backticked path or a bare path). At a done close each must exist inside the
  project; a file in a scratch or temp folder, a missing file or a URL refuses the
  close. Ordinary links elsewhere in the plan, fenced examples and comments
  create no obligation.
- **Standing checklist**: the standing instructions as items,
  `- [x] <id>: <text> — <evidence>` or `- [ ] <id>: <text> — WAIVED: <reason>`.
  Items added mid-run need a disposition too.
- **Blockers**: `- [ ] <what blocks> — probe: <command> -> <output> — alerted <time> (<outcome>)`;
  check it, with how it was resolved, when it no longer blocks. An open blocker
  lets a turn end only while `Status: blocked`; while the run is running it is a
  record, not a way out of the work, and a done close refuses while one is open.
- **Questions for the principal**: only questions the principal alone can
  answer; `- [ ]` open, `- [x] <question> — <answer and date>` answered.
  `status --all` shows the open ones, so the principal sees them even when a
  harness pane is blank.
- **Cycle ledger**: one line per wake, appended with the `cycle` helper.
- **Backlog count**: the open principal items, one line a day
  (`- 2026-11-16: 7 open principal item(s)`), which `cycle` writes at each day's
  first wake (see [Origins and the count](#origins-and-the-count)). Released work that
  waits for its first real use follows on the same line.
- **Mission, Principal outcome, Standing instructions, Constraints and decisions
  already made, Coordination, Proportionality, Cross-agent orchestration and
  round-trip budget, Budget, Decisions log, Sufficiency checkpoint**: as in the
  template; nothing reads them mechanically.

## Ready work

For a software backlog, use the existing checklist. After applying
[software delivery](https://github.com/synthesisengineering/synthesis-skills/blob/v5.77.1/skills/synthesis-thinking-framework/references/delivery.md),
mark each open row immediately after the checkbox. Keep the stable number
after the marker. Use a short name without brackets.

- `[ready: group]` means eligible for this candidate. Include **all** such groups.
  A label names related work within the build. It never requires another build.
- `[field: owner]` means a check or other action can advance without a build.
- `[separate: reason]` means proceed independently because a specific boundary
  prevents integration. Identify that boundary and the next check in the row.
- `[wait: reason]` requires a real dependency, including a frozen tree under test.
  Separate an independent check from the wait when one can run.
- `[wait: first real use, back 2026-12-16]` is the wait of work that is released and
  installed, and that nothing can finish until the principal uses it once in their own
  work. Name the release in the row, who will see that first use, and the date the item
  comes back to the principal if it has not happened, at most a month ahead. The
  [day's count](#origins-and-the-count) writes it beside the open items until then.
  Never stage a use to close one.

After the marker, put `[critical]` on work needed to prevent harm or meet a
hard deadline, or `[unblocks]` on a prerequisite. Name what it unblocks in
the task. Prioritize those actions in that order, even on a device or another
release. No priority tag clears a wait or grants permission.

```text
- [ ] [wait: CI run 27] 1. Verify the frozen release (origin: principal)
- [ ] [ready: import] 2. Resume an interrupted upload (origin: principal)
- [ ] [wait: operator] 3. Confirm the install on the device (origin: principal)
- [ ] [ready: import] 4. Prevent duplicates on retry (origin: principal)
- [ ] [ready: guides] 5. Show how to recover the upload (origin: principal)
- [ ] [field: device] [unblocks] 6. Verify the installed reader before rollout (origin: principal)
- [ ] [separate: private repository] 7. Prepare its internal policy (origin: principal)
```

The next action highlights row 6 and proposes rows 2, 4 and 5 together. Row 7
can advance separately. Hook rows count checkbox positions starting at one,
including completed rows. Group names match exactly.
Reconcile any unmarked or malformed open row before proceeding. Plans without
these markers follow checklist order. Update marks at a real change, keeping
origins, timestamps, evidence and all open promises. The marks guide attention.
Recheck access and all required approvals at the action itself.

Review dependencies on a wake. If every row waits, name the event and arrange
a verified continuation, or record and alert on the blocker. A whole-run stop
or pause takes precedence. The checklist count and close test include waiting
items. Keep release choices and reasons for separating work in the decisions
log. No second list is needed.

### Check a proposed build in any session

The same read-only check works on a supervised project's existing backlog.
In a multi-section backlog keep the ID first, for example
`- [ ] D2. [ready: import] [unblocks] Restore uploads before testing retries`.
Use a unique ID per open item. For a marker before the ID, use `D2.` before
the task description. A missing ID there gives the checkbox position prefixed
with `#`. Only the Checklist counts in a file headed
`# Autopilot plan:`. In a backlog, all sections except Parked and Moved out
count. Fenced examples and HTML comments are ignored.

Run `python3 -S "$AP" candidate --backlog <path>` from the installed helper
in the skill's procedure. It neither engages a run nor changes a file. Compare
the groups with actual changes and their consumers. Before submitting, add
`--tree <full Git tree ID> --include D2 D5 ...` with every ID the diff covers.
The IDs describe the proposed scope. The command cannot verify the diff or
contact a provider. An omitted ready ID, an outside ID, an ambiguous record or
an unclassified row returns `review` and a nonzero exit. Reconcile the record.
Keep unrelated work and each approval boundary intact.

When a project specifies a Python name or path, use the installed launcher for this check.
Run `"$HOME/.synthesis/v5/bin/synthesis" candidate --project-python python3 --backlog <path>`
with the project's actual name or path and the same planning options. The launcher checks the
first matching file on the caller's search path or the exact path supplied. It runs the planner
in its isolated process only when that file selects the same protected program and base environment.
A shell function, a project virtual environment or a changed selection needs the usual separate
verification and approval. On refusal (exit 2), keep the project’s choice and report the mismatch.
The command never starts an alias or switches to another interpreter.

Record each full candidate's first submission under `## Build history` in
that same file as `- YYYY-MM-DD <full Git tree ID> <evidence or reason>`.
Use one project day and the same timezone on every machine. Reconcile with
live runs first. Only recorded trees count. A history with no entries proves
nothing about hosted usage. Record mandatory gates and retries with the
original entry. The same tree gives `reuse`: inspect the existing result and
its inputs before spending again. Run every required gate.

`combine` proposes one candidate. Target one or two new candidates per day.
The third needs `--reason` explaining the specific harm of waiting. A fourth
returns `hold` even with a reason. Work locally or on field checks and reconcile
priorities with the owner before any emergency exception. A paused, stopped or
blocked run holds regardless of count. `independent`, `wait` and `empty` have
no combined build. The result guides planning and never authorizes a release.

## Origins and the count

A run can keep itself busy: each review of its own fix finds something, each
finding becomes an item, and the plan grows while the principal's own work waits.
The count stops that, and it reads only the plan file.

**Each checklist item carries its origin.**

- `origin: principal`: the item delivers the principal's request, their backlog,
  or a build their ruling ordered. A request from another session counts, since
  the principal added that scope. The items a plan starts with are the delegated
  task, so the template marks them principal.
- `origin: self`: the item only fixes, reviews or re-reviews what the run itself
  produced: a review round's findings, a fix to a fix, another look at its own
  change.

An item added after engagement also carries `added <time>`, and checking any
item adds `closed <time>`: ISO times with the offset, in the same parentheses,
before the evidence dash.

```text
- [x] 1. Migrate /users (origin: principal, closed 2026-11-16T11:02-05:00) — 42 tests pass
- [ ] 2. Migrate /orders (origin: principal)
- [ ] 3. Close the gap the second review found (origin: self, added 2026-11-16T09:30-05:00)
```

**What `cycle` counts.** At every wake, over the last 24 hours: principal items
closed, by their `closed <time>`, and self-generated items added, by their
`added <time>`. It prints both and writes them on the wake's ledger line. At each
day's first wake it also writes the open principal items under `## Backlog count`,
one line a day; that count must fall day by day. Work that is released and waits only
for the principal's first real use (`[wait: first real use, back <date>]`) is written
beside them, as `5 open principal item(s), 2 released and waiting for first real use`,
so that shipping lowers the count and nothing drops out of sight. From its date, or with
no date the count can read or one more than 31 days ahead, it is an open item like any
other.

**When it stops the run.** When the run added more self-generated items than it
closed principal ones in the last 24 hours, or the open principal items rose two
days running (the counts of the day before yesterday, yesterday and today, each
higher than the one before, with no day missing), the count stops the run until the
principal answers. So it does when the run stands still: it has an item it could work on,
and on none of its last three days did the open items get below the lowest count it had
reached before them. Those are the days the count was written, today among them, so days
the run did not work do not count, and they start again from the principal's last answer.
A run whose every open item waits on something outside it is not asked. This rule reads
what the other two miss: new requests that arrive as fast as others close, with nothing
of the run's own added and no two days rising. It holds past its 24 hours: while the count's blocker is open and
alerted with no answer after it, the run stays stopped, and the line says the
question is still waiting for an answer. `cycle --advanced` refuses to record the
advance and prints the one line to bring the principal, which ends "Continue,
narrow, or stop?"; the day's count is still written. A cycle that only names a wait
is recorded, and its first line says to start nothing new until the principal
answers. The turn-end check asks for the line instead of the next item, and the
session-start brief, after compaction too, says the run waits for the principal's
answer and gives the line. The stop holds the whole run, the one exception to never
blocking a run on one question: once the count's blocker is alerted, the turn-end
check names any item added or closed after that alert, in any open status but
paused, until the principal is told what was done and alerted again.
[procedure.md](procedure.md#when-the-count-stops-the-run) says how to ask and what
each answer means.

**The principal's answer.** It goes on the one `Principal answer:` header line,
updated in place: their reply in quotes, word for word, then where they gave it and
when, as `Principal answer: "Continue, but drop the re-reviews." — chat,
2026-11-16T10:40-05:00`. The count reads only the first word of the quote: continue
or narrow lets the run go on, stop holds it. So quote the reply from the word
continue, narrow or stop that they used ("Yes, continue, but skip X" becomes
"continue, but skip X"), keep their whole reply on the checked blocker, and ask
again only when the reply holds none of the three words. It counts only when dated
after the count blocker's alert, inside the last 24 hours and not in the future, and
then holds for 24 hours from when it was given. The line is never written from the
agent's own judgement: the count's question is a checkpoint the principal reserved,
and only their own reply answers it.

**Times the count rejects.** A time more than five minutes ahead of the clock (UTC
written without its `Z` is read as local time, so it can land there), or one that
cannot be read (a date that does not exist, or a year such as 9999 that cannot be
converted), is rejected and named. An item of the run's own whose added time was
rejected counts as added now; one of the principal's whose close time was rejected
does not count as closed. Neither check is switched off by such a time.

**Items the count cannot place.** An item with no origin is unknown, and so is a
checked principal item with no close time, a self item with no added time, and an
item whose time was rejected. The count leaves them out, except as just said, and
the stop line names them. A plan with no origins at all, such as one written before
this convention, counts nothing and never stops; `cycle` says so once, in its output
and on its ledger line. In a plan that counts, `cycle` names each item it could not
read once, on the wake that first finds it. A run that adopts origins mid-run tags
every item, open and checked, and stamps `closed <time>` on each item closed in the
last 24 hours and `added <time>` on each of its own added in that time, so the count
starts true.

## Default standing checklist

`engage` adds these when missing, plus any items the principal's private config
lists under `autopilot.standing_checklist` (each `{"id": ..., "text": ...}`), so
nobody retypes standing instructions for each run:

| id | Item |
|---|---|
| `end-to-end` | Complete the work end to end: every item closed or the run closed honestly incomplete. |
| `framework-decisions` | Open important decisions go through the thinking framework, recorded with rationale. |
| `plan-current` | Plan re-read after any suspected compaction or wake, and updated at every phase boundary. |
| `project-files-current` | Project files (CONTEXT.md, session log) current at every phase boundary and at close. |
| `verify-before-done` | Check affected consumers per change. Run full suites on the integrated candidate at every required gate. |
| `lessons-filed` | Durable lessons filed as work proceeds, not at the end. |
| `completion-report` | Completion report plus batched questions (a decision packet when complex) ready at close. |
| `others-rely-on` | At every wake, check the health of everything a person other than the principal relies on (relied_on.py --all), and lead the reply with any failure, or with not checked when the check never started, exited 2 or printed none of the lines it documents; that is never read as healthy. |

`relied_on.py` is the daily-rituals skill's script; the install keeps it in the runtime beside the
helper. [continuation.md](continuation.md#re-entry-protocol) has the command a wake runs and what a
`DOWN` line asks for. At close the item takes what the wakes found as its evidence.

Blog-material seeds are not a public default; a principal who wants them adds a
`blog-seeds` item in their private config. Deploy authority is never a
checklist item or a grant in any file: each deploy needs the principal's own
approval in the session (R3.2).

## Template

```markdown
# Autopilot plan: <mission in a few words>

Status: running
Owner session: <filled by engage>
Harness: <claude-code, codex or muse>
Engaged: <filled by engage>
Horizon: sitting <!-- turn, sitting, overnight or days, then "until <when>" -->
Continuation: none: this sitting only <!-- the mechanism and job id; references/continuation.md -->
First wake: not yet
Backstop: none (horizon is this sitting) <!-- overnight or days: scheduler job id — stop: <how to stop it> -->
Waiting on: <only while Status is waiting: the external event and when it is due>
Silent after: 480 <!-- minutes unchanged before another session may take the run over -->
Principal answer: <only after the count stops the run: "their reply, word for word" — where they gave it, when>

## Mission
What "done" means, in the user's terms.

## Principal outcome
The artifact or system outcome the principal asked to ship. Reviewer
satisfaction and control construction are not substitutes.

## Standing instructions
The delegation contract (references/delegation.md), restated, so a
post-compaction re-read restores the mode, not just the task.

## Constraints and decisions already made
Everything the user has decided; never re-litigate these.

## Checklist
<!-- For software, classify every task as ready, field, separate or wait as in Ready work. -->
<!-- each item's origin: principal (the principal's request, their backlog, or a build their ruling ordered; another
session's request counts) or self (it only fixes, reviews or re-reviews what this run produced). An item added after
engagement also carries "added <time>", and a checked one "closed <time>": see Origins and the count. -->
- [ ] 1. <first deliverable, written as the next action> (origin: principal)
- [ ] 2. <next deliverable> (origin: principal)

## Completion criteria
- [ ] <criterion> <!-- when checked: — <command or observation and its result> -->

## Required evidence
<!-- one file per line that the completion report or a ruling rests on, e.g. - [report](../evidence/report.md) -->

## Standing checklist
<!-- engage adds the default items; disposition each before close -->

## Blockers
<!-- - [ ] <what blocks> — probe: <command> -> <output> — alerted <time> (<outcome>) -->

## Questions for the principal
<!-- - [ ] <question only the principal can answer> -->

## Coordination
Session id, claimed paths, overlaps checked, and messages pending.

## Proportionality
Consequence being prevented, bounded review universe, justified control
depth, and why the planned review effort is proportionate.

## Cross-agent orchestration and round-trip budget
Counterpart sessions, direct dispatch path, provider-boundary exception if
one exists, allowed principal courier crossings, current count, and the
blocked-state alert threshold.

## Budget
Horizon; maximum cycles or wall-clock; the per-cycle value test; counters
updated each cycle. Stop conditions: goals met · blocker + alert ·
budget exhausted + alert.

## Cycle ledger

## Backlog count
<!-- cycle writes the open principal items at each day's first wake: - YYYY-MM-DD: N open principal item(s) -->

## Decisions log
Dated entries: decision, thinking-framework mode used, rationale.

## Sufficiency checkpoint
Established, open, risk of shipping now, and the principal's ruling.
```

## Cadence

**Cadence.** Re-read the plan file after any suspected compaction (it is the recovery seed — read it before anything else) and before every phase transition. Update it at every phase boundary: checklist state, decisions log, new batched questions. The standing-instructions section makes the file self-carrying: an agent that has lost the conversation can resume the mode from the file alone.

At engagement and at every phase boundary, also write the plan path and the next
open item into the project's CONTEXT.md current-state block. The session-start
hook re-injects that block after compaction, so the run's directive and next step
come back without anyone asking for them (R6.3, R1.2).

## Ownership and takeover

One session owns a plan: the one named on `Owner session:`, holding the board
claim on the plan file. Only the owner records cycles or closes. Another
session that needs the run messages the owner (`synthesis msg <owner> ...`).

When the plan has sat unchanged, and its owner has not touched the board, for
longer than `Silent after:` allows (eight hours by default), another session may
run `takeover --plan <path>`. The project's record writer still controls who
may take the plan. A contributor whose request is refused leaves the original
claim intact. Takeover checks the claims, saves the new `Owner session:` and
cycle entry, then releases the former owner's exact plan claim and notifies
that owner. Wider claims stay with their holders. Deadlines, open items, blockers and
questions stay exactly as they were. A run whose backstop starts a fresh session
(a Claude Code desktop scheduled task) sets `Silent after:` to about twice the
backstop's interval, so the backstop can pick up a run whose owner died.
