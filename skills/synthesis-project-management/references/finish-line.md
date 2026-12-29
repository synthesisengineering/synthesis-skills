# The finish line

A project with an end says, at the top of its CONTEXT.md, what a person can do once it
ships, where it ships, its date, and the closed list of steps that get it there. A
program reads it in every chat, at the start and after every restart, and stops the
project when the facts say it stands still. The principal's ruling of December 26, 2026
set it: projects had run for days and weeks, found and fixed things of their own, and
shipped nothing.

## Contents

- [The form](#the-form): the section and what goes in each place
- [Homes and builds](#homes-and-builds): which projects have one
- [What the program says](#what-the-program-says): `synthesis finish`, the chat's start, the turn's end
- [What stops a project](#what-stops-a-project), and [the principal's answer](#the-principals-answer)
- [How it is worked](#how-it-is-worked)

## The form

Write it before the first step, right after the header lines. One that is running
already writes it before its next step.

```markdown
## Finish line

**Outcome:** A person keeps notes on their iPhone and finds them again by any word.
**Ships to:** App Store 1234567890
**Started:** 2026-12-26
**Due:** 2027-01-09

- [ ] 1. Save a note and see it in the list
- [ ] 2. Find a note by a word in it
- [ ] 3. The listing: name, two pictures and the privacy answers
- [ ] 4. Submitted, and in the store
```

- **Outcome**: what a person can do once this ships, in one sentence.
- **Ships to**: a public address the program can read: `App Store <the app's number or
  bundle id>`, `GitHub release <owner>/<repository>`, a page's `https://` address, or a
  file's full path. Up to four, and other words around them are fine.
- **Started** and **Due**: dates written `YYYY-MM-DD`. A new product's first version
  ships within two weeks: the smallest thing a person would use, on one platform where
  that is faster. Nothing else is built before it is out.
- **The steps**: at the margin, each said as what a person who uses it will notice. Its
  own parts go under it, indented, and are not counted. `[x]` closes a step.
  `- [-] 3. <step> — not done: <reason>` ends one that is given up. `[wait: <on whom, for
  what>]` marks one that waits, and `[wait: first real use, back 2027-01-20]` one that is
  released and only waits for its first use, for a month at most.

It works for work that is no software: a report ships to a page or a file, and its
steps are what its reader will notice.

## Homes and builds

- **A home** is a standing project (`bounded: false`), named for what it looks after: a
  product, a workspace's operations. It stays for years, has no finish line, and keeps
  one backlog that is worked to its end ([backlog.md](backlog.md)).
- **A build** has an end (`bounded: true`), a verb-first name and a finish line. A new
  product or a large release is one. Its home keeps one line that points at it. When it
  has shipped it closes, and what it learned goes to the home.

No project is named for a period of a standing area, such as a half-year. A period is
no outcome, and each new one starts without what the last one knew. The exception is a
period someone else sets, such as a quarter's program with its own end.

## What the program says

`synthesis finish` prints a line for each active project with an end on this Mac, the
stopped ones first, and reads what each has shipped from its public address:

```text
3 active project(s) with an end, 1 stopped, 1 with no finish line to read
- notes-app: STOPPED, no step closed and nothing shipped since Wed Dec 23. day 9 of 14 · due Thu Dec 31 · 2 of 4 steps closed · nothing shipped yet · next: 3. The listing: name, two pictures and the privacy answers
- notes-site: day 3 of 10 · due Sat Jan 2, 2027 · 1 of 3 steps closed · last shipped v1.2.0 on GitHub on Fri Dec 25 · next: 2. The pricing page
- notes-widget: no finish line yet
```

`synthesis finish <project>` reads one, and says what to do where it is stopped. An
address that could not be read is said, and is never taken for "nothing shipped".

A chat gets its project's line first, at its start and after every restart, with the
question the principal asks of the work: is this something a person who uses the product
will notice and value, or busywork? Answer it before each piece of work, by naming the
listed step it closes and what that person will notice. With no answer to both, don't do
it. A project with an end and no finish line is told to write one before anything else.
The principal sees the same line at a turn's end, once a day, whenever a step closed,
something shipped or the project stopped, and at each hour of work that closed nothing.

Every prompt then carries the open steps, by number and first words, and the rule in one
line. Do what the prompt asks; else only a listed step. What turns up gets one line and
no work. End by naming the step this turn closed, or say that none closed. Where every
open step waits, none is left, or the index lists the project as paused or completed, do
what the prompt asks and nothing else, then end the turn.

## What stops a project

Facts alone. Nobody is asked who suggested a step.

- **Three days with no step closed and nothing shipped.** The days run from the last time
  the open steps reached a new low, the last thing shipped, or the principal's last
  answer. A list that fills as fast as it empties reaches no new low.
- **The date has passed** with a step still open.
- A project whose every open step carries `[wait: ...]` is brought up once.

Hours of work stop nothing, and the principal is asked nothing for them. The time of every
turn in the project's chats on this Mac adds up, whoever or whatever began it, and starts
over when a step closes, something ships or the principal answers. Each two and a half
hours that closed nothing send the chat back to its list, once:

- **The first time**, stop that line of work, say in one line why the hours closed nothing,
  choose the shortest way that closes the next step or ships the part that works, and do
  that: not another check, rehearsal, review or record.
- **From the second time on**, ship the part that works today. Put what blocks the rest as
  indented parts under its step, and tell the principal in one line what ships and what is
  left. No step is dropped.

A chat hears it at a turn's end, or in the middle of a turn that runs for hours: one call is
held with the same words, and runs when it is made again. A helper agent's call is never
held for it, nor is a project that waits, is stopped or is paused.

A stopped project starts nothing new. The chat reads what has shipped
(`synthesis finish <project>`), and if the project is stopped still, ends its reply with
one message: what people can use now, what is in the way, the shortest way to ship, and
as a paragraph of its own: "Ship that, extend it, or end it?" The turn-end check sends
the reply back until it does, and an unattended run can neither start nor go on. While
the question is out, do what the principal asks there and nothing else; the question
comes again after a day, or with the reply to anything they type.

A list settles in its first hour. From then on a step more than the principal accepted,
or a later date, goes back once for each such change: undo it, or bring the words they
asked for it with.

## The principal's answer

Only what they typed in one of the project's chats lifts a stop, adds a step or moves the
date. Change the list and the date to match it, then:

```bash
synthesis finish <project> --said "<their words>"
```

It looks for those words among the last twelve prompts they typed there on this Mac, in
the last two weeks, and refuses words it does not find. For a stopped project they must
have been typed after the question was put, or since it stopped and naming one of its
three answers. It then prints an `**Accepted:**` line. Write it under the Due line, so that a chat on another
Mac has the answer too. A shorter list or an earlier date needs nobody's word.

"End it" closes the project: its status in the index, and each open step as not done,
with the reason.

## How it is worked

- **Progress is what shipped.** Report what people can use now, the steps left, the date
  and what waits for the principal. Tests, commits, reviews, rehearsals and handoffs are
  not progress.
- **Checks fit the risk.** Test what a step changed the way a person would meet it,
  rehearse an install once, then ship. More of either needs a named harm.
- **Tests may not outgrow the product.** The commit check counts what you added to the
  repository since the project started. A commit that adds tests is refused once they are
  more than 200 lines ahead of the product code, and this branch's own more than 50: a fix
  with its test always has room. Take out the tests that no person's use of the product
  would miss, or fold cases into one table, then commit again: a test earns its place when
  it fails for a fault a person would meet. A commit that adds no test lines, net, always
  passes. Documents and data count for neither.
- **One build, one chat.** Start each build in a chat of its own, and end that chat when the
  build ships. One that runs for weeks is cut back to a summary again and again, and each
  time it reads the same files anew.
- **What turns up** gets one line, not work ([backlog.md](backlog.md#what-turns-up-on-the-way)).
- **Ask for no leave you would recommend.** A question that only asks the principal's
  leave, with no code for them to type, goes back once, at a turn's end and on a question
  card: do it, and say so in one line. Theirs to answer are a message in their name,
  something public, money, an account or a permission, what can't be undone or changes
  their own data in bulk, and a choice between outcomes. Then the question says which.
- **When every step left waits** on someone, put all the principal's decisions in one ask,
  say what ships once they answer, and stop.
- **All steps closed**: say what people can use now, close the project, and start nothing.
