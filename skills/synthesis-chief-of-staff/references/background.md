# Chief of staff: background

Release notes for 1.1.0 to 2.0.0 and the skill's relationship to other skills.

## Release notes

**Version 2.10.0** recognizes an outing listed in the host’s program. The travel check reports each independent meeting that overlaps either walk.

**Version 2.9.0** (2026-12-02) carries a calendar conflict by record until it is settled (A62). An operations seat
reported that a Monday plan named an overlap between a Wednesday workshop and the principal's standing 1:1 in prose:
both stayed on the calendar, the principal told the other person a minute before the start, and the Wednesday brief
showed nothing open for the missed meeting. `scripts/conflicts.py` now records each overlap of two meetings, one of them
accepted or organized by the principal, from the forward inventory: both meetings by id with their people, what each
side allows, a recommended disposition whose new time the slot check passes on no other entry's hours, an owner and a
decision deadline before the earlier start. It closes only on a change the calendar shows, read back, with the consent
of each person a move asks (a reply counting only at the time it agreed to), or on the principal's own words; offered, sent, applied and confirmed are each a stage of their own; and a missed
overlap keeps each side open until it has its disposition: attended, replaced or let go, each with its evidence.
[forward-inventory.md](forward-inventory.md) ("Conflicts, carried until settled") holds each.

**Version 2.7.0** (2026-12-02) takes the travel the principal's own records show, and registers an elapsed day as
what it was (A60). An operations seat could not register a real close or day-start: a walk block whose Arrive line put
the arrival 15 minutes before the block's end was read as arriving at its end; a host's lunch a short walk from a
meeting day already reserved had no way to record the principal's walk without editing the host's invitation; a host's
dinner named only its restaurant while the street stood in the principal's own return block; and an elapsed day could
pass only by writing past events again. Now a block's Arrive line that states the cushion its end holds gives the
planned arrival, held to its block (the cushion fills it to its end, by the start); the private cross-reference holds a
`local` walk there and back, measured to the event's place, each way's minutes and where they come from, with the
principal's confirmation, its day and where it was given, which must fit beside the meetings around it; the principal's
own block for an event gives a venue's street address, written `<venue>, <number> <street>`; and an event whose travel
is over by `--now` is registered as planned, each fact with its evidence, its gaps named as not established and no
actual arrival or attendance claimed, unless a short night it leaves can still be settled.
[in-person-travel.md](in-person-travel.md) holds each.

**Version 2.5.0** (2026-12-01) plans execution time: the time the work takes, beside the time meetings take.
`scripts/execution_time.py` reads every calendar the principal schedules from, counts the same busy time once,
keeps personal obligations, travel and recovery, and plans each workday's blocks against the private target in
`execution_time` (long blocks first, inside working hours), showing the protected minutes, the longest block,
the fragments, the shortfall and the calendar trades that would recover it. Blocks already placed are found by
their title, so a run after approval places nothing twice; one crowded day is an exception, and a recurring
shortfall leads the plan. `slot_check.py` now reads a placed block, and the calendar's own focus time, as the
day's deep work. Binding rule 15 and
[calendar-guardian.md](calendar-guardian.md) ("Execution time") hold the step.

**Version 2.3.0** (2026-11-11) adds travel for in-person commitments. `scripts/travel_check.py` reads a
calendar read and the `travel_policy` in the preferences and lists each in-person event with what its
travel lacks: an exact address, the event's travel line, a block on each side with every line a traveler
needs, an arrival early enough, and the cases the principal settles (a return that leaves early or ends
late, a car on a personal trip). `slot_check.py` takes `--travel-before` and `--travel-after` and counts
the trip as taken time; `--in-person` with neither is refused. Binding rule 13 and
[in-person-travel.md](in-person-travel.md) hold the step. An evening 28 miles from a principal's home had
sat on his calendar for six days with no way to get there. Shown the repaired plan, he said the trip was
a burden he had not seen when he agreed, and that a chief of staff would have warned him. So the trip is
worked out at the ask: with the trip's minutes, `slot_check.py` says when the principal is home and what the
night leaves (`travel_policy.latest_return`, `sleep_hours`), and `travel_check.py` sends a short night to
the principal as it does a late return. Binding rule 14 and [asks-and-decisions.md](asks-and-decisions.md)
set what every ask carries: what it costs, a recommendation, and a plain challenge when the costs outweigh
the event. To make room in SKILL.md, the prime
directive's four points moved word for word to
[meetings-correspondence-travel.md](meetings-correspondence-travel.md).

**Version 2.2.0** (2026-11-11) adds scheduling on the principal's terms and critical deadlines.
`scripts/slot_check.py` judges every proposed time before it is offered: never today unless the
principal asks, a deep-work block kept, the day's meeting load, placement beside existing
meetings, an existing meeting with the same people first, and a requester's deadline read as
their preference (2026-11-09: a follow-up was staged into the same day three days running). A
deadline whose miss cannot be undone is tagged and calendared the day it is first seen and
closes only on evidence (2026-11-06: an enrollment window closed unanswered). The scheduling
steps moved, word for word, from SKILL.md into [scheduling-protocol.md](scheduling-protocol.md)
to make room for the two binding rules.

**Version 2.0.0** (v5, 2026-10-05) removes `scripts/overlap.py` and the
shared time-block layer it read: no seat ever published the layer, and
scheduling now reads each account's calendar through its own connector, with
the v5 account-routing guard choosing the account. `holds_state.py` drops its
in-file self-test (pytest covers it) and the finished one-time `migrate`, and
gains recurring-instance releases: `--instance YYYY-MM-DD` releases one day,
`--series` the whole series, and a bare release of a recurring hold is refused
(lesson 2026-09-03). The 1.3.0 text that described the layer is in
[preserved.md](preserved.md).

**Version 1.3.0** (2026-09-20) adds the shared time-block layer and the
`scripts/overlap.py` cross-owner overlap service (§3): scheduling checks
consume every seat's published blocks, not just the seat's own reachable
accounts. Nothing here writes to a calendar.

**Version 1.2.0** (2026-09-01) ships
`preferences.example.json` and a guided `synthesis-onboarding init` interview.
Both create the private path below without copying any person's rules from a
reference machine. The onboarding validator checks the required scheduling,
tier, and calendar-guardian shape before the layer is reported installed.

**Version 1.1.0** (2026-08-12)

## Related

- The message-guard skill (the v5 send guard) holds every send or draft this
  skill prepares until the principal approves that exact call, and scans its
  register.
- The daily-rituals skill runs the day-start/day-end cadence this skill's
  ledger and calendar review plug into.
- A principal's private overlay skill may extend this one with
  relationship-specific practice for a human EA; this skill is the doctrine
  layer both agent and overlay share.
