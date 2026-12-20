# Travel for in-person commitments

Read this before recording any commitment that has a place, and at each ritual in a workspace that checks
travel. `<cos>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-chief-of-staff`.

## Why it is a step of its own

A commitment in person has four parts: the time, the place, the way there and the way back. On 2026-11-11 a
principal who owns no car found an evening event 28 miles from home that had been on his calendar for six days
with the first part and half of the second: its location read a town and "address on the card". It had been
carried through three daily plans, a guest's arrival logistics and that morning's day-start. A plan said "you
leave about 6" and a draft to the guest promised "back around 11"; no source gave either time, and the real
trains got him home at 11:48. A rule about realistic travel was already in his preferences, filed under
calendar rebuilds, so nothing ran it when one event was added. The event was personal, so a car could not be
expensed.

## At the ask, before the yes

The same principal, shown the repaired plan, said the trip was a burden he had not seen when he agreed: he had
taken the event to be in his own city, and a late return before an early morning is a cost of its own. The
decision he had been given
named the town and showed no trip. Travel worked out after the yes comes too late to change the answer.

So the trip is worked out before an invitation or an ask that would put the principal somewhere is brought to
them. Do steps 1 to 4 below, then run the slot check with the trip's minutes:

```bash
python3 -s <cos>/scripts/slot_check.py --start … --end … --events read.json --in-person --travel-before 85 --travel-after 108
```

Its `return` line says when the principal is home; a return past `travel_policy.latest_return` is theirs to
decide. Its `sleep` line compares that with the next morning's first commitment against
`travel_policy.sleep_hours`. Put what the event costs in the decision itself, beside the invitation: door to
door each way, the fare and who pays, the time home, the night it leaves, and what it collides with that day
and the next morning. Then recommend, as [asks-and-decisions.md](asks-and-decisions.md) sets out.

## At intake

Do this whenever an in-person commitment lands, before the calendar write and before the yes goes out: an
RSVP, an invitation the agent accepts, a decision in a plan.

1. **Say who pays.** Personal or business. It decides the mode (`travel_policy.cost`).
2. **Resolve the exact address.** A street number, not a town or "see the invitation". Read the invitation,
   the venue's own page and earlier correspondence; ask the host when none of them gives it.
3. **Model the trip door to door,** from where the principal will be beforehand (home, an office, the event
   before it), with timetables and waits read from a live source for that date and time. Include the walk at
   each end and every wait. Use the principal's modes (`travel_policy.modes`); `"car": false` means the
   principal does not drive. Never take a time from memory, and never shorten a real journey to make a day fit.
4. **Choose the mode by who pays.** A personal trip takes the cheapest reliable public option, with the fare
   bought ahead where that is cheaper. A business trip may take an expensable car where the policy allows it
   and it saves real time.
5. **Put a travel block on each side** of the commitment and the travel line in the commitment's own event
   (the format is below).
6. **Bring it to the principal now when travel changes the answer:** a return after `latest_return`, a night
   shorter than `sleep_hours` before the next morning's first commitment, a trip longer than the event, a
   fare out of proportion to it, or leaving before the end to catch the last reasonable train. Give the times
   and the cost, and write their words on the block's `Decision:` line.
7. **Run the check** (below). With a time still to choose, give `slot_check.py` the trip:
   `--in-person --travel-before <minutes> --travel-after <minutes>`.

## The travel block

**Compare the reserved time with an independent route reading in each direction.**
Use the slower credible door-to-door duration for the date, departure, place and mode.
For transit, include both walks, a realistic wait, transfers and building access. For a car,
include pickup, traffic at the planned hour and the walk from the curb. State what the
source already counts. A separate arrival cushion or call setup belongs outside that total.

The checker reads an explicit total such as `Route: rail and walk, 38–43 minutes door to door`.
It also accepts `Route: rail; components: 8 min walk + 15 min wait and ride + 20 min walk and entry`.
A stated total takes precedence over its components. Keep alternative modes on the Backup line.
For a following appointment, record `Setup time required: 10 minutes` in its description.
The result names the commitment, the gap and the latest departure that keeps the planned allowance.
If the return ends when the next call begins, record the minutes needed to join. Write `Setup: 0 minutes`
when the traveler confirms they can join immediately.

A personal return can appear on another calendar as a Busy hold. The checker recognizes an availability
copy by its exact times, organizer and provider footer, or its shared calendar UID. If another booking
could be the source, only a copy with the return’s UID is excluded. Other bookings remain visible.

On the saved read, a travel block may carry its dated `route_estimate`, separate from provider fields.
For example, a reading for the outbound block could contain:

```json
{"minutes": [38, 43], "mode": "rail and walk", "source": "Harbor Line weekday planner",
 "checked_at": "2026-11-11T08:00-05:00", "valid_until": "2026-11-11T17:15-05:00",
 "departure": "2026-11-11T17:05-05:00", "place": "The Grand Theatre, 149 Main St, Harbor Town",
 "route": "rail and walk, 38–43 minutes door to door"}
```

Use the source's validity or the next time the planner must check it. A changed departure,
event location or route, an expired reading, or a known service disruption (`"disrupted": true`)
requires a fresh reading. The result gives the source, mode and check time for a dated estimate.
Plain route text can establish a stated duration; its freshness is unverified. A timetable without
a duration is labeled accordingly. Obtain current evidence before offering a consequential time.
Only observed departure and arrival can establish what the trip actually took.

One calendar event on each side, so the time is visibly taken. Its title starts with the policy's
`block_title` (`Travel` unless set): the word alone, or followed by a colon, a dash or a direction
(`Travel: to the theatre`, `Travel home`). An event whose title only begins with that word (`Travel
planning workshop`) is an event, with clock times or without, unless it carries a block's lines. Its description carries these lines:

```text
For: Book launch at the Grand Theatre
Paid by: personal
Leave: 17:05 from home
Route: Line 1 to Central Station, the 17:50 Harbor line train
Arrive: 18:30 at 149 Main St, Harbor Town
Backup: the 18:20 train, arriving 19:02
Fare: $15.00 train and $3.00 subway
Ticket: the rail app, before boarding (more on board)
Decision: <the principal's words>        only where step 6 applied
```

`For:` repeats the commitment's title, or its opening words. A block that serves two commitments, the way
from one place to the next, carries a `For:` line for each. A block with no `For:` line serves the one
in-person commitment nearest to it, so name the commitment whenever two stand within a day of each other.
Free text can follow the lines, and a description a connector returns as HTML is read as the text it shows.

A block's end is when it arrives, unless its Arrive line states the cushion that end holds, in whole minutes (A60,
2026-12-02: a walk block ran to the meeting's start with 15 minutes in hand, its Arrive line said so, and the check took
the end for the arrival):

```text
Arrive: 08:45 at 58 Orchard Rd, Example City; 15 minutes before the meeting
Arrive: 08:45 at 58 Orchard Rd, Example City (a 15-minute cushion)
```

The time that line gives is then the planned arrival: `arrive_early_minutes` is held against it, and `--json` gives it as
`arrive`. The line is held to its block. Its time is the arrival only where it and its cushion come to the block's end,
and that end is no later than the start: 08:45 and 15 minutes in a block from 08:20 to 09:00 for a 09:00 meeting. A time
that is the meeting's start names the start and is never the arrival (`15 minutes before the 09:00 meeting`), and a time
with no am or pm is the hour that falls inside the block (`6:45` in an evening block is 18:45). Its time is one, written
exactly: an approximate word that qualifies it (`about 08:45`, `approximately 08:45`, `08:45ish`, `08:45, give or take`,
`08:45 or so`), a second time other than the block's end, or a range with nothing but the dash between (`08:45-50`,
`08:45-08:50`) gives no one time; words elsewhere in the line (`around the corner`) and a dash before an address
(`08:45 - 58 Orchard Rd`) do not. A line that cannot be held is flagged, and no arrival is read from it: a block moved
later, or past the start, keeps a line that was left behind. A line whose time is the block's end, or that gives no
other time than the start or none at all, leaves the end as the arrival, whatever minutes it mentions (`08:40 at 58
Orchard Rd, 15 minutes before`, `the bus is often 10 min early`). Without a stated cushion the end is the arrival, since
an Arrive line can be left behind when a block is moved. This reads the way there; a block home is judged by its end.

The commitment's own description carries one line that says where its travel stands:

```text
Travel: blocks before and after
Travel: local, 12 min walk               within travel_policy.local_minutes
Travel: none, already at the venue for the session before
```

The line is one of those three forms or it excuses nothing: one that only begins like a form
(`locally unavailable`) or mentions one later is flagged, and the blocks are still asked for. `local` needs its
minutes and `none` its reason.

A place that is the principal's home or one of the policy's named `places` (an office with a standing
commute) needs neither blocks nor a line. A named place is known by its address anywhere in the location, or
by its label alone or with a room or a note after it (`Office, 4th floor`). An address is matched whole:
`110 River St` is not the home at `10 River St`.

## Transport an outside host arranges

Sometimes the way there or back is not the principal's to plan: an outside organizer owns the dinner's invitation and
the group ride to it, and the principal chose to ride with them (2026-12-01). The host's events are theirs. Never edit
them, never add a `Travel:` line to them, and never write a block whose times are not the host's to make the check
pass. The principal's private cross-reference says it instead, a JSON file kept in the workspace's private records and
passed as `travel_check.py --arranged <file>`:

```json
{"arranged": [
  {"event": "Dinner for the visiting team", "start": "2026-12-03T19:00", "way": "there",
   "host": "the organizer", "ride": "Group ride to dinner", "ride_start": "2026-12-03T18:15",
   "confirmed": "2026-12-01 09:40, the principal in chat: \"I'll ride over with them\"",
   "arrive_buffer_minutes": 0, "buffer_reason": "the host's ride arrives at the start, and the principal chose it"},
  {"event": "Dinner for the visiting team", "start": "2026-12-03T19:00", "way": "back",
   "host": "the organizer", "ride": "Group ride back", "ride_start": "2026-12-04T10:00",
   "confirmed": "2026-12-01 09:40, the principal in chat", "overnight": "the hotel the host booked"}]}
```

- `event` and `start` name the host's event as the calendar shows it; `ride` and `ride_start` name the host's own entry
  for the transport. Its real times are the way's times; the ride is a way, never an event to reach.
- `confirmed` is the principal's confirmation with the day it was given and where: their words, or a pointer to them.
  The day is a real one, written YYYY-MM-DD and no later than the day the check runs, and words of where stand beside it;
  a refusal says when the confirmation is what fails.
  Two rides for one event, start and way are not read (the check stops, exit 2), whichever comes first.
- `arrive_buffer_minutes` with its `buffer_reason`, on a way there only, is the principal's exception to
  `arrive_early_minutes`; without it the policy's minutes hold. A ride that arrives after the start is never excused.
- `decision`, on a way back, is the principal's word on a return that leaves before the end, gets home after
  `latest_return` or leaves a short night, as a block's `Decision:` line is.
- `overnight`, on a way back only, says the host arranges a night away: the ride home the next day is no late return,
  and the next morning is judged from the trip home. A night said for a ride that leaves the same day is flagged. A
  ride home that runs through midnight with no night arranged is a late return, the principal's to decide.

The host's event then needs no line of the principal's. A way the cross-reference does not cover still needs the
principal's own block (a private return block, say). A ride the host moved is not the ride the principal confirmed: the
check says it is not in the read, once, until the calendar is read again. An arrangement that matches no event in the
days judged is listed as `CROSS-REFERENCE ...: matches no event in the days judged`. In `--json` each event carries
`arranged`: each way with the host, the ride, its day and time leaving and arriving, the confirmation, the exception,
the night and the file. A return is judged against the event's own last day, so an event over two days that returns on
its last day is no late return, whoever arranges the ride.

## A walk the principal keeps privately

A host's lunch a few minutes' walk from the meeting day the principal is already at has the same gap: its invitation is
the host's, so it can carry no `Travel:` line (A60, 2026-12-02). The same cross-reference file holds the walk, under
`local`, beside or instead of `arranged`:

```json
{"local": [
  {"event": "Lunch with the visiting partners", "start": "2026-12-08T12:00",
   "place": "Fig Room, 212 Market St, Example City",
   "there": {"from": "the office, 200 Market St", "minutes": 4},
   "back": {"to": "the office, 200 Market St", "minutes": 4},
   "measured": "a map, door to door, read 2026-11-30",
   "confirmed": {"on": "2026-11-30", "source": "the principal in chat, 16:10: \"I'll walk over and back\""}}]}
```

- `event` and `start` name the event as the calendar shows it; a host who moves it to another time makes it another
  event. `place` is its location as the walk was measured to, read as words (case, spacing and punctuation aside): a host
  who moves it to another place leaves the walk covering nothing, and the event says so, so measure the walk again.
- `there` and `back` each give the walk's whole minutes and where it starts or ends, and `measured` says where the
  minutes come from. Nearness is no walk: a record that gives either way no whole minutes (none, in words, or zero) is not
  read, nor one with no start, no place, no `measured` or no confirmation (the check stops, exit 2).
- `confirmed` is the principal's word: `on`, the day it was given, a real one written YYYY-MM-DD and no later than the
  day the check runs (the clock's, so a record written today about a past day is read), and `source`, where it was given.
- One walk to an event and start: two are not read (exit 2), whichever comes first.

When the host's agenda puts the outing inside a daylong program, the private walk can carry a `program` record.
Copy the calendar and occurrence id from the calendar read. Give the date and source of the agenda that includes
the outing. For example, `{"calendar":"me@example.com","id":"workshop-day-one","on":"2026-11-30","source":"Host agenda lists the noon lunch as part of the workshop"}`.
The identified occurrence must contain the outing. Each walk needs coverage for its full duration from the program
or its linked personal reservation. The JSON result identifies the source for each covered walk in `local.coverage`.
Use the event's source calendar. A read of one calendar can name it once in its header. Each independent booking
that overlaps a walk still appears, including another booked transfer. A travel block can stand for this outing when
its `For:` line names the outing. Bookings with the same title and times are distinguished by calendar and occurrence.
Save dated instances of recurring meetings, including their moved times. The read must cover every calendar it lists
and both walks through the return. An end exactly at midnight occupies the previous day. A date-only booking with
no end occupies its start day. An explicit date-only end is exclusive and falls after the start.

If the principal also reserved the host program on their own calendar, add a `reservation` inside `program`.
Give the reservation's own `calendar`, occurrence `id`, confirmation date `on` and `source` connecting that hold
to the same program. The reservation must contain the outing. For example, when the program ends at lunch's
end, a verified personal reservation can cover the walk back. The reservation must be busy,
organized by the principal, and show every attendee. A guest makes it a separate booking. Every independent
meeting still occupies its time, even one with the same title as the reservation.

When another calendar marks the principal busy for the host program, list that copy in `program.mirrors`.
Put copies of the personal reservation in `program.reservation.mirrors`. The two bookings can have different hours.
Each item names the copy's `calendar` and occurrence `id`, the date `on`, and the `source` that identifies
which booking it copies. Include every named calendar in the saved read. List each occurrence only once.
For example, one item can be `{"calendar":"second@example.com","id":"busy-copy","on":"2026-11-30","source":"Calendar owner identified this copy of the workshop hold"}`.
Each copy must match its named busy booking's exact start and end, with a configured availability title (`calendar_guardian.mirror_titles`,
default `Busy`), the principal as organizer, complete guest-free attendance, default or private visibility, and no
meeting room or conference link. An empty title list disables these exemptions. A link in the copy’s description,
including one behind linked text, can lead to a separate meeting. A copy whose entire description reads
“Event blocked with Notion Calendar” may link to the provider’s calendar product page, including its
`?source=blockedEvent` address. The provider sometimes bolds the credit or ends it with a period.
The copy still needs the dated confirmation and the other checks above. Additional text or a different link
keeps the copy busy on each walk it overlaps. Put supporting links in the dated private confirmation.
A missing or changed copy leaves a gap. An unlisted booking with identical times and title still holds time.

A provider row with `eventType: workingLocation` describes where the person works. Keep that type in the saved
read so the checker can distinguish it from a booking. An ordinary event with the same title still counts.
For a transfer between rooms in one building, record the measured indoor minutes and the room at each end in
the private walk. For an invitation with separate private travel blocks, use the `blocks` record below.

The event then needs no line of its own and no blocks, as `Travel: local, N min walk` in its own description would, and
more is asked of the record: each way within `local_minutes`, and each clear of every entry that holds the principal's
time. The walk there runs from its minutes before the start to the start, the walk back from the end for its minutes,
and an entry over either (a meeting that ends 11:58 before a 12:00 lunch four minutes away) is named; an entry the read
shows cancelled, free or declined by the principal holds no time. A walk and the event's own travel line, or a walk and a
host's ride, say the event's travel twice: keep one. A walk that matches no event in the days judged is listed with the
unmatched arrangements, `"way": "walk"`. In `--json` the event carries `local`: the place, the two ways, `measured`, the
confirmation and the file, which `elapsed` names as its evidence.

## Private travel blocks for an external invitation

When the principal has booked both legs of a trip on their own calendar, keep the link in their private
`--arranged` file. The host can leave the invitation as issued. Copy each calendar and occurrence ID from the
saved read. Record who confirmed that those two blocks serve this invitation and when.

```json
{"blocks": [{
  "calendar": "desk@example.com", "id": "dinner-occurrence",
  "event": "Visitors dinner", "start": "2026-12-02T19:00:00-05:00",
  "there": {"calendar": "personal@example.com", "id": "train-out"},
  "back": {"calendar": "personal@example.com", "id": "train-home"},
  "confirmed": {"on": "2026-12-01", "source": "The principal confirmed the two train bookings in chat"}
}]}
```

The read must identify an outside organizer and match the invitation's recorded title, start and occurrence. Each named leg must be
a private, busy travel block the principal organized, with all attendees shown and no guests. A `For:` line,
when present, must agree. The checker reads the route and times from those exact blocks, including the arrival
cushion, the return after midnight and the next morning's first commitment. A missing leg is reported. A changed
invitation start needs fresh confirmation. An elapsed trip records the confirmed plan with its source.

## A venue's address from the principal's own block

A host's dinner may name its restaurant and nothing more. Its street address can come from the principal's own block for
that dinner, never from the host's event, which stays as the calendar gives it (A60, 2026-12-02). The block must be one of
the principal's calendar, by the read's `organizer` (`"self": true`, or an address or pattern in the preferences'
`principal_addresses`), which shows only that the principal's account made it, as it made every block an agent writes. It
must name the event on a `For:` line, carry every line, and stand within half a day of the event. Its line at the venue,
`Arrive:` on the way there or `Leave:` on the way back, gives the venue as the location names it, a comma, and its house
number and street, the street's name ending in a street-type word written with a capital (Street, St, Road, Rd, Avenue,
Ave, Boulevard, Lane, Drive, Way, Place, Court, Square, Terrace, Parkway, Highway and the like):

```text
Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town
```

A time, a cushion, a duration, a distance or a count after the venue's name is no street (`from The Copper Pot; 15
minutes after the dinner`, `from The Copper Pot, 2 blocks north`, `3 doors down`, `5 stops past the market`), though a
street named with such a word is one (`19 Mile Rd`), and a street the line gives beside the venue's name (`from Wharf
station, 1 Station Sq, by The Copper Pot`) is another place's. A street with no type word (`1 Market`) gives no address
this way, which fails closed. Two of the principal's blocks that give the venue two
streets settle nothing. Where no block settles it, the event keeps its `no exact address` line, which says why: the two
streets, or the block that named the venue with a street and why it was not taken. In `--json` the event keeps its
`location` and carries `address`: the line as written, which line, the block's title and when it starts. A read with no
`organizer` gives no address this way.

## The policy

`travel_policy` in the principal's preferences:

| Key | What it holds |
|---|---|
| `home` | `label`, `address`, `area`: where a trip starts unless the calendar says otherwise |
| `places` | named places with a standing route: `label`, `address`, `minutes`, `route` |
| `car` | `false` when the principal does not drive |
| `modes` | the modes the principal uses |
| `local_minutes` | a walk or ride this short needs a line and no blocks |
| `arrive_early_minutes` | how long before the start the outbound block must arrive |
| `latest_return` | a return after this hour is the principal's to decide |
| `sleep_hours` | the hours the principal keeps between getting home and the next morning's first commitment; a shorter night is theirs to decide, and a commitment already begun when they get home leaves no night at all. With no `morning_starts`, an outing that begins and ends on one morning is judged against the next night. No key, no rule |
| `morning_starts` | the hour the principal's morning begins whether or not the calendar holds an entry then (a workout, a routine nobody schedules). The night ends at the earlier of this hour and the first entry, and an outing that began on an earlier day and ran past this hour left no night at all. Without it, a morning with no entry costs nothing the check can see |
| `cost` | `personal` and `business`: the rule for each, in words |
| `block_title` | the word a travel block's title starts with |
| `online` | words that mark a location as not a place |

## The check

```bash
python3 -s <cos>/scripts/travel_check.py --events read.json [--from YYYY-MM-DD] [--days 7] [--today YYYY-MM-DD] [--now YYYY-MM-DDTHH:MM] [--arranged <file>] [--inventory <store>] [--json]
```

`read.json` is the calendar read `slot_check.py` takes, each event with its `location` and `description`.
The JSON result includes `events_sha256` for the exact bytes checked. For an incident
replay, keep the original read in the authorized private workspace with its result
under that workspace’s retention rules. Supply the earlier result’s digest with
`--events-sha256` and repeat the original window and evaluation time. A different
snapshot stops the replay. Check the preferences, inventory and arrangements separately.
The digest alone cannot reconstruct a missing read.

Travel follows the principal's actual attendance. `--inventory <store>`, the workspace's readiness folder, reads its
forward inventory ([forward-inventory.md](forward-inventory.md)). An event the read itself shows cancelled, or declined
by the principal, is no trip, and neither is one the principal attends remotely by what someone said (a host's message
that everyone joins by phone, recorded with `occurrences.py attend`). Each is listed under `not_in_person` with why
(`NOT IN PERSON` in the text), and its location stays as the calendar gives it. An invitation not yet answered is
still checked.

```text
travel: 2 in-person events from 2026-11-11 through 2026-11-17; 1 lacks its travel
  REFUSE  Wed 2026-11-11 19:00 Book launch at the Grand Theatre
          - no exact address: the location reads "Harbor Town (address on the invitation)"
          - no travel line in the event: `Travel: blocks before and after`, or `Travel: local, N min walk`
          - no travel block before it (leave, route, arrive, backup, fare, ticket)
          - no travel block after it (leave, route, arrive, backup, fare, ticket)
  OK      Fri 2026-11-13 12:30 Lunch with the board chair (leave 11:40, home 14:35)
```

It flags: no exact address; no travel line; a missing block; a block without one of its lines (a placeholder
such as "TBD" is no line); an outbound block that arrives after the start or less than
`arrive_early_minutes` before it, or whose Arrive line states a cushion and cannot be held to the block; a private walk
over the local minutes, over another entry, measured to a place the event has left, or said beside another line or
ride; and four things only the principal settles, each cleared by a `Decision:` line on the block: a return that leaves
before the end, a return that ends after `latest_return`, a night shorter than `sleep_hours` before the next morning's
first commitment, and a car on a personal trip.

What it takes each word to mean:

- **An exact address** is a house number with its street, or a postcode with its town (`149 Main St`,
  `10115 Berlin`), or a number in one part and a name in another (`Calle Mayor, 5`). A venue whose name ends
  in a number (`Studio 54`), a room, suite or floor (`Room 4, Harbor Town`) and a time of day are not one. A location that holds a street address is a place
  whatever else it says: an online word in a venue's name, a map link beside it.
- **The days it judges** are every day a commitment covers. One under way when the days begin is judged for
  its way back, and its way there is left to a read that holds its start. An all-day event counts on each day
  it covers and needs its travel line; give it clock times to have its blocks checked. When the morning
  after a return holds an all-day commitment at a place (the principal's own office included: it is no
  trip, and it still begins at some hour), the night cannot be judged from the read: the
  event that returns the evening before lacks that, until the all-day one is given its times or the
  return's block carries the principal's `Decision:`.
- **Whose a block is** follows its `For:` lines, as above (quotes around a title do not matter). When a block
  beside an event belongs to another, the report says whose it is. One event read from two calendars is one
  event.
- **A block in another form** (an entry beside the event titled like a trip, such as "Return from …", without
  the block's title or its lines) is named in the event's line as its travel in another form. It does not
  count as a block: no route, fare or backup can be read from it. Rewrite it in the labeled form.
- **The next morning's first commitment** is the earliest timed entry of the day after, a trip included.

Exit 0 when no in-person event lacks travel that can still be worked out (an elapsed event's facts not established are
registered, not flagged; see "An elapsed day"), 1 when one is flagged, 2 when it was not shown enough (no
`travel_policy`, a read that does not cover the days, events that are not a list of entries, a read it cannot make
sense of). `--json` gives the same per event, with `leave`, `arrive`, `home` and `paid_by` taken from the blocks.

It plans nothing and reads no timetable: steps 2 to 4 are the agent's, from a live source. It cannot tell
that a route is wrong, only that one is written down.

## Several meetings during one office visit

A meeting whose travel line specifies blocks around the whole visit can share those blocks with another meeting
at the same listed site that day. The outward block identifies the street and departure from home. The return
identifies the venue or street and the trip home. Each must be a unique, personally owned busy calendar occurrence.
The result names both calendar IDs. A renamed meeting can use these blocks and keep its own local walking instructions.
Recheck a meeting whose location changes. A missing or ambiguous leg stays visible.

## An elapsed day

A close is often written the next morning, and a day-start after the morning's first outing. An event whose travel is
over by then can no longer be planned, and a past invitation or block is never written again to pass the check (A60,
2026-12-02). So an event whose travel is over by `--now` is registered as what was planned, not judged as a plan:

- **Over** means the way back has ended: its block's or the host's ride's end, the walk back's last minute, the end of
  an event whose line says `none`, or, where nothing gives a way back, the end of the event's last day. `--now` is a date
  and time in the principal's zone. A shared office visit requires its verified return to mark it elapsed. Without
  `--now`, the check uses the clock, or the start of `--today` where that is given, so a run with
  `--today` alone takes only the days before it as over.
- **What it registers**, in `--json` under the event's `elapsed`: `through`, the moment its travel was over; `planned`,
  each fact as planned with its evidence, `{"fact": "there: leave 08:20, arrive 08:45", "evidence": "the travel block
  \"Travel\" from 08:20 to 09:00, its Arrive line"}`, and likewise the way back, a host's ride with the principal's
  confirmation, a private walk, the event's own line and the address with where it was read; `not_established`, each
  thing the check would have flagged, in its own words; and `actual`, always `null`, since a calendar read holds the plan
  and never the arrival or the attendance. An arrival that cannot be read is not registered, and no route or time is
  supplied for a way nobody planned.
- The event then lacks nothing to act on: it is never flagged, and the text shows it as `ELAPSED` with each `not
  established:` line. The summary line counts the elapsed events and their facts not established, and says `ahead` where
  an elapsed event's travel had gaps (`none ahead lacks its travel`).
- A historic registration resolves no trip still ahead: every event whose travel is not over is judged as before, in the
  same run, and so is one whose trip home left a short night before a commitment that has not yet begun, or a night
  that cannot be judged before an all-day one whose day has not ended. That night can still be settled, so the event
  stays flagged with all it lacks until then, and is registered as history after.

```text
travel: 2 in-person events from 2026-12-07 through 2026-12-13; none ahead lacks its travel; 2 elapsed, registered as planned (no actual arrival or attendance established), 4 facts not established
  ELAPSED Mon 2026-12-07 09:00 Review with the design board (leave 08:20, home 10:25)
  ELAPSED Mon 2026-12-07 19:00 Supper with the authors
          - not established: no exact address: the location reads "The Lantern"
          - not established: no travel line in the event: `Travel: blocks before and after`, or `Travel: local, N min walk`
          - not established: no travel block before it (leave, route, arrive, backup, fare, ticket); the block at 08:20 is for "Review with the design board", and a block serves only the events its `For:` lines name
          - not established: no travel block after it (leave, route, arrive, backup, fare, ticket)
```

Run with `--from 2026-12-07 --today 2026-12-08`, the morning after. The ritual that records it takes it as "In the
daily rituals" below says.

## At the calendar write

Where the synthesis config carries `in_person_travel`, the guard refuses a calendar write that creates an
event at a place, or gives one a place (under `location`, `where`, `place` or `venue`, written out or as a
structure), when the call carries no `Travel:` line. It asks for no approval:
do steps 1 to 5 above and make the call again. It reads the call alone, so it cannot see whether the blocks
exist; the check above does (synthesis-message-guard, `references/config.md`, "A meeting at a place"). It
reads the travel policy from the preferences file that key names, where it stands, so an agent's edit of that
file waits for the principal's code of that edit (H9): show them the change, and ask for the code the hold gives.

## In the daily rituals

A workspace turns the check on in the ritual config (`<synthesis home>/rituals/config.json`), under the
workspace or under `defaults`: `"travel_check": true`, or `{"days": N}` to look N days ahead where 7 is not
right. Each ritual of that workspace then runs the check on a fresh calendar read, with `--inventory <store>` where
the workspace keeps a forward inventory, and puts what it flags in
the plan, and `ritual_state.py record` takes the result as `--travel <the --json output>`. It refuses with no
result, with one whose first day is not the day being recorded or with one that covers too few days. An open leg
blocks a clean record. A day-start or day-end can record partial when its dated plan carries the issue lines under
`## Travel follow-up` and a specific `Next action:`. Retry on demand. A result it is handed
is judged even in a workspace that has not turned the check on, so the registrar never records a day over what the
checker refused; the record keeps the travel facts (the result, its days, the in-person count and each arranged way's
real day and times, never a name), whatever the outcome (2026-12-01). An elapsed day is registered as the check
registers it: the record keeps how many events were elapsed and how many of their facts are not established, a clean
outcome over any such fact is refused and a partial one records them, and a result that claims an actual arrival or
attendance, registers as elapsed a trip still ahead of the registrar's own clock, or gives a planned fact no evidence is
refused (A60, 2026-12-02).

## The day before and the morning of

Read the live source again for each block of that day and the next: the same train still runs, at the same
time, with no service change. Update the block when it moved and tell the principal what changed. A
timetable read a week ago is a cache.

## Every later use reads the block

A plan, a guest's logistics, a draft that says when the principal leaves or returns: each takes the time from
the travel block and says which block. None of them writes an estimate ("about 6", "back around 11").
