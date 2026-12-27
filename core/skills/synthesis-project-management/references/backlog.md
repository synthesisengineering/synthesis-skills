# The backlog

One closed list per project, worked to its end. The principal's ruling of December 26,
2026 set it: projects had run for days and weeks on work they gave themselves, and
shipped nothing. A review of the work's own fixes can always find one more thing, so
what is found becomes no item by itself.

## One list, in order

A project with an end keeps its list in its finish line, at the top of CONTEXT.md
([finish-line.md](finish-line.md)). A standing project keeps one ordered list: its
`BACKLOG.md`, or the checklist of the plan its CONTEXT.md names on `**Plan:**`
(`resources/artifacts/<date>-<slug>-plan.md`; an autopilot run's plan file is that
plan). For software, order by urgent harm and dependencies.
Scan the entire list for outcomes that can ship together, regardless of when
they arrived. CONTEXT.md names that work and the independent acceptance checks.
Findings files, decision packets, action sheets, peer messages and
chat hold no open work of their own: what they ask for is one of the listed items, or
goes the way of [what turns up](#what-turns-up-on-the-way).

An explicit project resume summarizes open groups in the project's
`BACKLOG.md` or, when it has none, its declared local Markdown plan with
marked delivery rows. This includes an already bound chat. Review any missing
classification before choosing a release. The summary reports local evidence.
Check the board, changed work and hosted runs before acting.

## The list is closed

Only the principal's own words add an item: what they typed, or their words quoted by
the session that passes the request on. A suggestion of yours that they accepted adds
none unless they named the new outcome. A request from another session with no words of
theirs is an offer, not an item.

Each item ends one of two ways, and the list keeps both:

```text
- [x] 1. Migrate /users — 42 tests pass, live since 11:02
- [ ] 2. Migrate /orders
- [-] 3. Keep the v1 route — not done: nobody has called it since October
```

An item's own parts go under it, indented. They are worked and checked with it, and
are not counted.

A standing project never ends, and its list does: work it to the end, one way or the
other, and take new work from the principal alone. A piece of it that a person will
get as one thing, a new product or a large release, is a project of its own with a
finish line, and the home keeps one line that points at it.

## What turns up on the way

Fix it now only if it stops a listed item, could lose data, exposes something private or
breaks what people already use. In the lines being changed, fix what is wrong there too:
that is the item done well. Anything else gets one line, not work. Gather those lines
and send them once a day to the project they belong to, or to the workspace's operations
project:

```bash
synthesis msg --durable project:<id> "<one line for each>"
```

Then go back to the list. Such a line becomes work when the principal picks it. A side
quest, such as helping another project, is a listed step or the principal's request, and
it ends back at the list.

## At every checkpoint

At a checkpoint (synthesis-checkpoint, a phase boundary, a session's end), name the
listed item that the work since the last one closed, or brought nearer, and what a
person will notice of it. Where there is none, stop that work and go back to the list.
Tests, commits, reviews and handoffs are not progress; what people can use now is.

When every item left waits on someone, put all the principal owes in one ask, say what
ships once they answer, and stop. Other work to fill the wait is how a project starts to
feed itself.

## Finish, ship and install before anything new

For software, finish, ship and install the widest compatible set together.
Before each build, use the [delivery method](../../synthesis-thinking-framework/references/delivery.md)
and the [candidate check](https://github.com/synthesisengineering/synthesis-skills/blob/v5.82.0/skills/synthesis-autopilot/references/plan-file.md#ready-work)
on the whole list. Bring the board, open work and installed results into the
same decision. Advance independent acceptance during waits. Account for
requests the principal added and items reopened alongside verified closures. An
item is finished when it is shipped and in place where it is
used: merged and released, published, or delivered by the project's own route,
then installed in every harness for a skill, deployed for a site, read back for a
record. Done on a branch, or waiting on another review round, is not finished.
