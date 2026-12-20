#!/usr/bin/env python3
"""Check that every in-person commitment in a calendar read has its travel worked out.

A commitment with a place has four parts: the time, the place, the way there and the way back. On
2026-11-11 a principal who owns no car found an evening event 28 miles from home that had been on
his calendar for six days with only the first, and half of the second ("address on the card").
Given a saved calendar read and the principal's travel policy, this lists each in-person event in
the days asked for with what it lacks: an exact address, its travel line, a travel block on each
side, a line of a block, an arrival before the start, and the cases that are the principal's to
decide (a return that leaves early or gets home late, a car on a personal trip). It plans no trip
and reads no timetable: an agent does that from a live source. It reads the files it is given and writes nothing.

    travel_check.py --events read.json [--from YYYY-MM-DD] [--days 7] [--today YYYY-MM-DD] [--now YYYY-MM-DDTHH:MM]
        [--config ~/.synthesis/chief-of-staff/preferences.json] [--arranged FILE] [--json]

`read.json` is the calendar read `slot_check.py` takes, each event with its `location` and
`description` as well. A travel block is an event whose title starts with the policy's
`block_title`, with labeled lines in its description: `For:`, `Paid by:`, `Leave:`, `Route:`,
`Arrive:`, `Backup:`, `Fare:`, `Ticket:`, and `Decision:` where the principal decided something.
A block's end is its arrival, unless its Arrive line states the cushion that end holds (`Arrive: 08:45 at
58 Orchard Rd; 15 minutes before the meeting`): that line's one time is then the arrival, held to the block.
The commitment's own description says where its travel stands on a `Travel:` line: blocks, or
`local, N min walk`, or `none, <why>`. A location that names only a venue takes its street address from the
principal's own block for it, by the read's `organizer`, whose Arrive or Leave line names the venue with one.
Exit 0 when no in-person event lacks travel that can still be worked out (an elapsed event's facts not
established are registered, not flagged), 1 when one is flagged, 2 when it was not shown enough to judge (no policy,
a read that does not cover the days).

`--arranged` is the principal's private cross-reference of transport an outside host arranges and the
principal confirmed riding (2026-12-01: a dinner and its group ride were both an organizer's, and the check could be
passed only by editing a colleague's events): {"arranged": [{"event", "start", "way": "there" or "back", "host",
"ride", "ride_start", "confirmed"}]}, the event and the host's ride named as the calendar shows them, the
confirmation with the day it was given (a real one, no later than the day the check runs) and where, and, for a way
there, `arrive_buffer_minutes` with its `buffer_reason`
where arriving that close to the start is accepted, or for a way back the principal's `decision` and `overnight`
where the host arranges a night away. The host's ride, as read, is then that way: the event needs no line of the
principal's, and nothing of the host's is edited. Its `local` list is the walks the principal keeps privately for an
event whose invitation is another's (A60, 2026-12-02): {"event", "start", "place", "there": {"from", "minutes"},
"back": {"to", "minutes"}, "measured", "confirmed": {"on", "source"}}, measured to the event's place, each way within
the policy's local minutes and clear of the meetings around it, one walk to an event and start. A program may name
the principal's separate reservation. A `blocks` entry links an external invitation to two private busy travel blocks
by calendar and occurrence ID, with the date and source of the principal's confirmation.

An event whose travel is over by `--now` (the clock, or the start of `--today` where that is given) is registered as
planned: each fact with the entry or record it was read from, what is missing named as not established, and no actual
arrival or attendance, which no calendar read holds.

`--inventory` is the workspace's readiness folder, whose forward inventory (occurrences.py) says how the principal
attends (R13, 2026-11-30: a vendor's phone room stood on the calendar while the host said everyone joins remotely). An
event the read shows cancelled or declined by the principal, and one the principal attends remotely by what someone
said, is no trip: it is listed under `not_in_person` with why, its location left as the calendar gives it.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import html
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical
sys.path.insert(0, str(Path(__file__).resolve().parent))
import slot_check as slot  # noqa: E402  the same calendar read, read the same way
import route_timing as timing  # noqa: E402

LINES = ("Paid by", "Leave", "Route", "Arrive", "Backup", "Fare", "Ticket")
LABEL = re.compile(r"(?im)^\s*(For|Paid by|Leave|Route|Arrive|Backup|Fare|Ticket|Decision|Travel)\s*:[ \t]*(.*)$")
EMPTY = re.compile(r"(?i)\s*(?:tbd|tbc|tba|tk|n/?a|unknown|to be (?:confirmed|decided|determined|announced)|\?+|-+)?\s*")
BREAK = re.compile(r"(?i)<br\s*/?>|</(?:p|div|li|tr|h\d)>")  # a connector may return a description as HTML
NOTION_CALENDAR_PRODUCT_LINK = re.compile(
    r"""<a\s+href=(["'])https://www\.notion\.com/product/calendar(?:\?source=blockedEvent)?\1\s*>Notion Calendar</a>""")
STREET = re.compile(r"(?i)(?:^|[,;(@]|\bat\s)\s*\d+[^\W\d_]?(?:[-–/]\d+)*(?:[ \t]+\d+)*[ \t]+(?:\d+(?:st|nd|rd|th)\b|[^\W\d_])")
CLOCK = re.compile(r"(?i)\b\d{1,2}(?::\d{2})?\s*[ap]\.?m\b\.?|\b\d{1,2}:\d{2}\b")
UNIT = re.compile(r"(?i)\s*(?:room|rm|suite|ste|floor|fl|level|hall|gate|pier|studio|unit|apt|apartment|bldg|building|"
                  r"terminal|platform|track|door|box|booth|stand|table)\b")  # what a number in a venue's name counts
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")  # an address in these scripts runs number and name together
CAR = re.compile(r"(?i)\b(?:car|uber|lyft|taxi|cab|rideshare|ride[ -]share|limo|car service)\b")
NEAR = timedelta(hours=12)  # farther than this from every commitment, a block with no `For:` line serves none
BESIDE = timedelta(hours=1)  # an entry this close to a commitment, titled like a trip, is its travel in another form
TRIP = re.compile(r"(?i)\b(?:travel|return|commute)\b")
ASK = "the principal's decision, written on a `Decision:` line of that block"
CUSHION = re.compile(r"(?i)\b(\d{1,3})[ -]?min(?:ute)?s?\b\s+(?:of\s+)?(?:(?:arrival\s+)?(?:cushion|buffer|margin)\b|before\b|"
                     r"ahead\b|early\b)|\b(?:cushion|buffer|margin)\b\D{0,15}?\b(\d{1,3})[ -]?min")  # what an Arrive line says its block's end holds
ROUGHLY = re.compile(r"(?i)(?:\b(?:about|around|approx(?:imately|\.)?|roughly|circa)|~|±)\s*$")  # near enough, said before a time
OR_SO = re.compile(r"(?i)-?ish\b|\s*,?\s*(?:give or take|or so|or thereabouts)\b")  # or said right after it
RANGE = re.compile(r"\b\d{1,2}:\d{2}[-–—](?:\d{1,2}:)?\d{2}(?!\d)")  # a span of times, nothing but the dash between: 08:45-50
TIMED = re.compile(r"(?i)\b\d{1,2}(?::\d{2})?\s*[ap]\.?m\b\.?|\b\d{1,2}:\d{2}(?!\d)")  # a clock time with a word after it too (08:45ish)
TYPES = (r"street|st|road|rd|avenue|ave|av|boulevard|blvd|lane|ln|drive|dr|way|place|pl|court|ct|square|sq|terrace|ter|"
         r"parkway|pkwy|highway|hwy|circle|cir|crescent|cres|close|row|alley|plaza|mews|quay|wharf|expressway|expy|"
         r"freeway|fwy|turnpike|tpke|trail|trl|loop|broadway")  # the word that makes a name a street, as an address writes it
SPAN = re.compile(r"(?i)\b\d+(?:\.\d+)?\s*-?\s*(?:min(?:ute)?s?|hrs?|hours?|blocks?|miles?|km|kilomet(?:er|re)s?|met(?:er|re)s?|"
                  r"f(?:ee)?t|yards?|steps?)\b(?!\s+(?:" + TYPES + r")\b)[^,;()]*")  # a cushion, a duration or a distance, no street
ROAD = re.compile(r"\d+[^\W\d_]?(?:[-–/]\d+[^\W\d_]?)*\s+(?:(?:\d+(?:st|nd|rd|th)|[^\W\d_][\w'’.-]*)\s+){0,3}(?=[A-Z])(?i:"
                  + TYPES + r")\b")  # a house number, the street's name and its type: 19 Wharf Rd, 405 5th Ave, 19 Mile Rd


def stop(message: str):
    raise SystemExit(f"travel_check: {message}")


STEP = re.compile(r"(?i)\s*(?:$|[:\-–—]|(?:to|from|home|back|there)\b)")  # what follows the block's word in a block's title


def is_block(summary: str, said: dict, title: str) -> bool:
    """Whether an entry is a travel block: titled with the block's word alone, or with it and then a colon, a dash or
    a direction (`Travel: to the theatre`, `Travel home`), or titled with it and carrying one of a block's lines. An
    event whose title only begins with the word (`Travel planning workshop`) is an event (the ninth review)."""
    found = re.match(rf"(?i){re.escape(title)}\b(.*)", summary.strip())
    return bool(found) and bool(STEP.match(found[1]) or {"for", *(line.lower() for line in LINES)} & set(said))


def lines(description: str) -> dict:
    """The labeled lines of a description, a placeholder counting as no line and a label given twice keeping both
    values, one to a line. HTML is read as the text it shows."""
    text, said = html.unescape(re.sub(r"<[^<>]+>", "", BREAK.sub("\n", str(description or "")))), {}
    for label, value in LABEL.findall(text):
        if not EMPTY.fullmatch(value):
            said[label.lower()] = "\n".join(filter(None, [said.get(label.lower()), value.strip()]))
    return said


def form(travel: str):
    """A travel line in one of its three forms, or None: `blocks …`, `local, N min …` (group 2 the minutes), `none, <why>`.
    A line that only begins like one (`locally unavailable`) or mentions one later is none of them."""
    return re.match(r"(?i)(blocks?\b)|local\b\W*?(\d+)\s*min|(none\b\W+\w)", str(travel or "").split("\n")[0].strip())


def tidy(location) -> str:
    """A location on one line, each line of it a part as a comma would make it."""
    return ", ".join(" ".join(row.split()) for row in str(location or "").splitlines() if row.strip())


def street(text: str):
    """A house number with its street, or a postcode with its town, after it (`149 Main St`, `10115 Berlin`); a
    time of day is set aside first."""
    return STREET.search(CLOCK.sub("", text))


def exact(location: str) -> bool:
    """Whether a location reads as an address a route can be planned to: a street number as above, or a number in
    one part and a name in another (`Calle Mayor, 5`). A venue whose name ends in a number (`Studio 54`), a room
    or a floor (`Room 4, Harbor Town`) and a time of day are not one. It reads the form of what is written, not
    a map."""
    text = CLOCK.sub("", location)
    parts = [part for part in re.split(r"[,;]", text) if part.strip()]
    numbered = [part for part in parts if re.search(r"\d", part) and not UNIT.match(part)]  # a room or a floor is no street number
    return bool(street(location) or (numbered and (len(numbered) < len(parts) or CJK.search(text))))


def plain(text) -> str:
    """Words as words, without their punctuation or case."""
    return " ".join(re.sub(r"[^\w\s]", " ", str(text).lower()).split())


def place(location: str, policy: dict) -> str:
    """'' for no place (empty, a link, a number to call, an online meeting), 'base' for the home or a named
    place with a standing route, 'away' for anywhere else. A location that holds a street address is a place
    whatever else it says: a venue called Zoom Hall, a map link beside it, a number to call as well."""
    text = tidy(location)
    low = text.lower()
    online = [str(w).lower() for w in policy.get("online") or []]
    if not text or (not street(text) and ("://" in low or low.startswith("www.") or re.fullmatch(r"[\d\s()+.-]{7,}", text)
                                          or any(re.search(rf"\b{re.escape(w)}\b", low) for w in online))):
        return ""
    bases = [slot.part(policy, "home"), *[p for p in policy.get("places") or [] if isinstance(p, dict)]]
    for base in bases:
        label, address = str(base.get("label") or "").lower(), plain(base.get("address") or "")
        if (label and re.match(rf"{re.escape(label)}\s*(?:$|[,(:;/–-])", low)) or (
                address and re.search(rf"(?<!\w){re.escape(address)}(?!\w)", plain(low))):
            return "base"  # its label, alone or with a room or a note after it, or its address anywhere
    return "away"


def days(entry: dict, a, b):
    """The first and last day an entry covers; None when it has no start, which makes it no event. An all-day end
    names the day after its last, as calendars give it, and a timed entry that ends at midnight ends the day before."""
    if a:
        return a.date(), max(a, (b or a) - timedelta.resolution).date()
    try:
        first, last = (date.fromisoformat(str(v.get("date") if isinstance(v, dict) else v)[:10])
                       for v in (entry.get("start"), entry.get("end") or entry.get("start")))
    except ValueError:
        if entry.get("start"):
            stop(f"the start or end of {str(entry.get('summary'))!r} is not a date or a time this can read")
        return None
    if not entry.get("end"):
        return first, first
    if b or last <= first:
        stop(f'the date-only entry "{entry.get("summary")}" needs an exclusive end date after its start')
    return first, last - timedelta(days=1)


class Booking(NamedTuple):
    """One calendar occurrence as read. The row identifies it even in a read without provider IDs."""
    start: datetime
    end: datetime
    title: str
    calendar: str
    occurrence: str
    row: int
    busy: bool


def walk_time(at: datetime, show_day: bool = False) -> str:
    clock = at.time().isoformat(timespec="auto" if at.second or at.microsecond else "minutes")
    return f"{at.date()} {clock}" if show_day else clock


def norm(title) -> str:
    return " ".join(str(title).lower().split())


def associate_visits(timed, blocks, entries, owned, home):
    """Associate the two outside legs of a declared visit with meetings at that site on that day.

    A street address identifies the outward destination. The return names the street or a venue
    preceding it in the meeting location. Cities, rooms, times and meeting titles cannot identify
    a site by themselves. An ambiguous leg stays open.
    """
    def site_key(c):
        parts = [plain(s) for s in c["location"].split(",") if plain(s)]
        interior = r"(?:(?:conference )?room|suite|floor|level)\b|\d+(?:st|nd|rd|th) (?:floor|level)\b"
        return c["start"].date(), tuple(part for part in parts if not re.match(interior, part))

    visits = {site_key(c): c for c in timed if re.search(r"(?i)^blocks?\b.*\bvisit\b", c["said"].get("travel", ""))}
    legs = {}
    shared = Counter()
    for key, ref in visits.items():
        day, parts = key
        streets = {plain(s) for s in ref["location"].split(",") if street(s)}
        if not streets:
            continue
        venue = set()
        for part in parts:
            if part in streets:
                break
            if not UNIT.match(part):
                venue.add(part)
        names = {c["title"] for c in timed if site_key(c) == key}
        legs[key] = {"there": [], "back": []}
        for block in blocks:
            if (block["entry"] not in owned or block["start"].date() != day or block["end"] <= block["start"]
                    or any(n not in names and not re.search(r"\b(?:office|site|venue) (?:start|visit|arrival)$", n)
                           for n in block["names"])):
                continue
            location = tidy(entries[block["entry"] - 1].get("location"))
            source, to, destination = plain(location).rpartition(" to ")
            if (streets.intersection(plain(s) for s in location.split(","))
                    and re.search(rf"\bfrom {re.escape(home)}$", plain(block["said"].get("leave", "")))):
                way = "there"
            elif to and destination == home and source in streets | venue:
                way = "back"
            else:
                continue
            legs[key][way].append(block)
            shared[block["entry"]] += 1
    for c in timed:
        options = legs.get(site_key(c))
        if options is None:
            continue
        selected = {}
        for way, candidates in options.items():
            if len(candidates) == 1 and shared[candidates[0]["entry"]] == 1:
                block = candidates[0]
                distance = c["start"] - block["end"] if way == "there" else block["start"] - c["end"]
                if timedelta(0) <= distance <= NEAR:
                    selected[way] = block
        c["visit"] = selected
    return set(shared)


def clock(text: str) -> list:
    """The times of day a clock time can be as written: one with am or pm, or past 12 (`8:45 pm`, `20:45`, `00:30`), and
    otherwise the morning's and the evening's (`6:45`: 06:45 or 18:45); none that is no time of day."""
    found = re.match(r"(?i)\s*(\d{1,2})(?::(\d{2}))?\s*([ap])?", text)
    hour, minute = int(found[1]), int(found[2] or 0)
    hours = [hour % 12 + 12 * (found[3].lower() == "p")] if found[3] else [hour] if not 0 < hour <= 12 else [hour % 12, hour % 12 + 12]
    return [time(h, minute) for h in hours if h < 24 and minute < 60]


def arrives(block: dict, start: datetime) -> tuple:
    """When a block before an event plans to arrive: its end, as always, or, where its Arrive line states the cushion that
    end holds (`Arrive: 08:45 at 58 Orchard Rd; 15 minutes before the meeting`), the time that line gives, held to its
    block: one time, given exactly, inside the block, and with its cushion coming to the block's end, which is no later
    than the start (a block moved keeps a line left behind). A line whose time is the block's end, or that gives no time,
    leaves the end as the arrival. (the moment, '') or (None, why the line cannot be read): a line that cannot be held to
    its block gives no arrival at all (A60, 2026-12-02: a walk block's end was read as the arrival its Arrive line put 15
    minutes before it)."""
    line, end = block["said"].get("arrive", ""), block["end"]
    stated = CUSHION.search(line)
    times = [t for t in TIMED.finditer(line) if start.time() not in clock(t[0])]  # a time that is the start names the start
    if not (stated and times) or end.time() in clock(times[0][0]):  # the end is the arrival, as it always was
        return end, ""
    minutes, first, said = int(stated[1] or stated[2]), times[0], line.replace("\n", " / ")
    moments = sorted({m for hour in clock(first[0]) for day in {block["start"].date(), end.date()}  # the hour inside the block
                      for m in [datetime.combine(day, hour, end.tzinfo)] if block["start"] <= m <= end})
    if ROUGHLY.search(line[:first.start()]) or OR_SO.match(line, first.end()) or RANGE.search(line) or len(moments) > 1 or any(
            end.time() not in clock(t[0]) for t in times[1:]):  # a second time may be only the block's end
        return None, (f'the block before states a {minutes}-minute cushion and its Arrive line gives no one time of arrival ("{said}"): '
                      f"write it as `Arrive: HH:MM at <address>; {minutes} minutes before the start`")
    moment = moments[0] if moments else None
    if moment is None:
        return None, (f"the block before's Arrive line says {first[0].strip()}, outside the block's own {slot.hm(block['start'])} "
                      f"to {slot.hm(end)}: the line and the block disagree")
    if moment + timedelta(minutes=minutes) != end or end > start:  # the cushion fills the block to its end, by the start
        return None, (f"the block before's Arrive line says {first[0].strip()} and a {minutes}-minute cushion, which comes to "
                      f"{slot.hm(moment + timedelta(minutes=minutes))}, and the block runs {slot.hm(block['start'])} to "
                      f"{slot.hm(end)} for the {slot.hm(start)} start: a line's time is the arrival only where its cushion "
                      "comes to the block's end, no later than the start, so the line and the block disagree")
    return moment, ""


def confirmation(on, source, today: date) -> bool:
    """Whether a confirmation shows the day it was given, a real day written YYYY-MM-DD and no later than the day the
    check runs, and in words where it was given (A60 review: date-shaped text, a day not yet come included, had passed
    with no word of where)."""
    try:
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(on))) and date.fromisoformat(str(on)) <= today and bool(
            re.search(r"[^\W\d_]", str(source or "")))
    except ValueError:
        return False


def occurrence_key(ref):
    """A saved provider occurrence is identified within its source calendar."""
    if isinstance(ref, dict) and all(isinstance(ref.get(k), str) and ref[k].strip() for k in ("calendar", "id")):
        return ref["calendar"], ref["id"]
    return None


def arranged(path: Path, zone) -> tuple:
    """The principal's cross-reference: the ways a host arranges and the walks the principal keeps privately, each held
    to its words; any that cannot be stops the check."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the cross-reference {path} cannot be read ({exc})")
    entries, walks, pairs = (found.get(key, []) if isinstance(found, dict) else None for key in ("arranged", "local", "blocks"))
    if not (isinstance(found, dict) and {"arranged", "local", "blocks"} & set(found)) or not all(
            isinstance(given, list) and all(isinstance(e, dict) for e in given) for given in (entries, walks, pairs)):
        stop(f'the cross-reference {path} holds no list of arrangements: use an "arranged", "local" or "blocks" list')
    today = datetime.now(zone).date()  # the day the check runs: no confirmation is given later, whatever --today says
    for e in entries:
        what = f'the cross-reference\'s arrangement for "{e.get("event") or "an event"}"'
        if not all(isinstance(e.get(k), str) and e[k].strip() for k in ("event", "start", "way", "host", "ride", "ride_start", "confirmed")):
            stop(f"{what} lacks one of event, start, way, host, ride, ride_start and confirmed")
        minutes, why, night = e.get("arrive_buffer_minutes"), str(e.get("buffer_reason") or "").strip(), e.get("overnight")
        dated = re.search(r"\d{4}-\d{2}-\d{2}", e["confirmed"])
        if not (held := bool(dated and confirmation(dated[0], e["confirmed"].replace(dated[0], "", 1), today))) or e["way"] not in ("there", "back") or (
                minutes is not None and not (type(minutes) is int and minutes >= 0 and why and e["way"] == "there")) or (
                night is not None and not (isinstance(night, str) and night.strip() and e["way"] == "back")):
            stop(f"{what} is a way there or back, confirmed on a real day no later than today, with words of where; an "
                 "arrival exception is whole minutes with its reason, on a way there, and a night the host arranges is said on a way back"
                 + (f'; the confirmation "{e["confirmed"]}" is what fails' if not held else ""))
        try:
            e["key"], e["ride_key"] = ((norm(e[name]), slot.moment(e[at], zone, precise=True)) for name, at in
                                       (("event", "start"), ("ride", "ride_start")))
        except SystemExit:
            e["key"] = None
        if e["key"] is None or None in (e["key"][1], e["ride_key"][1]):
            stop(f"{what} gives a start or a ride's start that is no date and time")
    for w in walks:  # a walk the principal keeps for an event whose invitation is another's (A60, 2026-12-02)
        what = f'the cross-reference\'s walk for "{w.get("event") or "an event"}"'
        if "program" in w:
            program = w["program"]
            if not (occurrence_key(program) and isinstance(program.get("source"), str) and confirmation(program.get("on"), program["source"], today)):
                stop(f"{what} names a host program: give its calendar and event id, and the day (on) and source of the agenda linking it")
            originals = [program]
            if "reservation" in program:
                hold = program["reservation"]
                if not (occurrence_key(hold) and occurrence_key(hold) != occurrence_key(program) and isinstance(hold.get("source"), str)
                        and confirmation(hold.get("on"), hold["source"], today)):
                    stop(f"{what} names a reservation: give its distinct calendar occurrence and the dated source linking it to the program")
                originals.append(hold)
            seen = {occurrence_key(original) for original in originals}
            for original in originals:
                mirrors = original.get("mirrors", [])
                if not isinstance(mirrors, list):
                    stop(f"{what} needs a list of confirmed availability mirrors for the named occurrence")
                for mirror in mirrors:
                    key = occurrence_key(mirror)
                    if (not key or key in seen or key[0] == original["calendar"] or not isinstance(mirror.get("source"), str)
                            or not confirmation(mirror.get("on"), mirror["source"], today)):
                        stop(f"{what} needs each mirror's distinct occurrence on another calendar and dated evidence of what it copies")
                    seen.add(key)
        confirmed = w.get("confirmed") if isinstance(w.get("confirmed"), dict) else {}
        if not (all(isinstance(w.get(k), str) and w[k].strip() for k in ("event", "start", "place", "measured"))
                and confirmation(confirmed.get("on"), confirmed.get("source"), today) and all(
                    isinstance(way, dict) and type(way.get("minutes")) is int and way["minutes"] > 0 and isinstance(way.get(end), str)
                    and way[end].strip() for way, end in ((w.get("there"), "from"), (w.get("back"), "to")))):
            stop(f"{what} is a walk there and back to the place it was measured to (`place`), each way with its whole minutes "
                 "and its other end (`there`: `from`, `back`: `to`), where the minutes come from (`measured`), and the principal's "
                 "confirmation: the day it was given, no later than today, and where (`confirmed`: `on`, `source`)")
        try:
            w["key"] = (norm(w["event"]), slot.moment(w["start"], zone, precise=True))
        except SystemExit:
            w["key"] = (None, None)
        if w["key"][1] is None:
            stop(f"{what} gives a start that is no date and time")
    twice = next((e for i, e in enumerate(entries) if any((x["key"], x["way"]) == (e["key"], e["way"]) for x in entries[:i])), None)
    if twice:  # which of two would count would be the file's order, not the principal's word
        stop(f'the cross-reference holds two ways {twice["way"]} for "{twice["event"]}" at {twice["start"]}: keep the one confirmed')
    twice = next((w for i, w in enumerate(walks) if any(x["key"] == w["key"] for x in walks[:i])), None)
    if twice:
        stop(f'the cross-reference holds two walks for "{twice["event"]}" at {twice["start"]}: keep the one measured')
    linked = {}
    for pair in pairs:
        target, there, back = (occurrence_key(ref) for ref in (pair, pair.get("there"), pair.get("back")))
        signed = pair.get("confirmed")
        if (not all((target, there, back)) or len({target, there, back}) != 3 or target in linked
                or not isinstance(signed, dict) or not isinstance(signed.get("source"), str)
                or not confirmation(signed.get("on"), signed["source"], today)
                or not all(isinstance(pair.get(k), str) and pair[k].strip() for k in ("event", "start"))):
            stop("private blocks need one invitation, two distinct calendar occurrences, its title and start, and dated confirmation")
        try:
            pair["at"] = slot.moment(pair["start"], zone, precise=True)
        except SystemExit:
            pair["at"] = None
        if pair["at"] is None:
            stop("the private blocks' invitation needs a dated start time")
        linked[target] = pair
    return entries, walks, linked


def absences(store: Path, config: dict, zone):
    """Why an event of the read is no trip, or None: the read's own word for a cancellation or the principal's decline
    (the inventory may be older than the read), and the forward inventory's (occurrences.py) for remote attendance
    someone stated, found by calendar account and provider id, or by the id alone where no other account holds it."""
    import occurrences  # the inventory, read only when it is named
    occurrences.NAME = "travel_check"
    found = occurrences.view(store, config, zone)["occurrences"]
    if not found:
        stop(f"the inventory at {store} holds no occurrences: reconcile the calendar with occurrences.py first")
    addresses = [str(a).strip().lower() for a in config.get("principal_addresses") or [] if str(a).strip()]
    remote, ids = {}, {}
    for r in found.values():
        said = r["evidence"] or {}
        if said.get("mode") == "remote":
            remote[(r["account"], r["id"])] = f"the principal attends remotely, as {said['said_by']} said: {said['source']}"
            ids.setdefault(r["id"], set()).add(remote[(r["account"], r["id"])])
    remote.update({("", i): next(iter(w)) for i, w in ids.items() if len(w) == 1})

    def absent(entry: dict):
        mine = [p for p in entry.get("attendees") or [] if isinstance(p, dict) and occurrences.briefs.mine(p, addresses)]
        if str(entry.get("status") or "").lower() == "cancelled":
            return "cancelled on the calendar"
        if mine and all(occurrences.answer(p) == "declined" for p in mine):
            return "the principal declined it"
        return remote.get((str(entry.get("calendar") or ""), str(entry.get("id") or ""))) or remote.get(("", str(entry.get("id") or "")))
    return absent


def judge(args, config: dict, read: dict) -> dict:
    policy = slot.part(config, "travel_policy")
    if not policy:
        stop("the preferences hold no travel_policy: no policy, no check")
    zone = ZoneInfo(str(config.get("timezone") or "UTC"))
    try:
        now = slot.moment(args.now, zone, precise=True) if args.now else None
    except SystemExit:
        now = None
    if args.now and not now:
        stop(f"--now {args.now!r} is no date and time: write YYYY-MM-DDTHH:MM")
    if now and args.today and now.date() != date.fromisoformat(args.today):
        stop(f"--now {args.now} and --today {args.today} name two days: give one, or the same day in both")
    today = date.fromisoformat(args.today) if args.today else now.date() if now else datetime.now(zone).date()
    now = now or (datetime.combine(today, time.min, zone) if args.today else datetime.now(zone))  # what is over by then has elapsed
    first = date.fromisoformat(args.start) if args.start else today
    last = first + timedelta(days=args.days - 1)
    try:
        covered = [date.fromisoformat(str(read["window"][key])[:10]) for key in ("from", "through")]
    except (TypeError, KeyError, ValueError):
        stop('the calendar read must say which days it covers: {"window": {"from": ..., "through": ...}, "events": [...]}')

    def require_days(begin: date, end: date) -> None:
        if covered[0] > begin or covered[1] < end:
            stop(f"the calendar read does not cover {begin} through {end} (it covers {covered[0]} through {covered[1]}); "
                 "read the calendar for those days first")

    require_days(first, last)
    calendars = read.get("calendars", [])
    if "calendars" in read and not (isinstance(calendars, list) and calendars and
                                    all(isinstance(c, dict) and c.get("id") for c in calendars)):
        stop('the calendar list must identify each source calendar and whether it was read')
    unread = [str(c["id"]) for c in calendars if c.get("read") is not True]
    if unread:
        stop("calendar coverage is incomplete: read " + ", ".join(unread))
    sources = {str(c["id"]) for c in calendars}
    sole_calendar = next(iter(sources)) if len(sources) == 1 else ""
    title = str(policy.get("block_title") or "Travel").lower()
    cross, walks, linked = arranged(args.arranged, zone) if args.arranged else ([], [], {})
    away = absences(args.inventory, config, zone) if args.inventory else None
    blocks, commitments, others, loose, untimed, rides, remote, spans = [], [], [], [], [], {}, [], []
    principal = [str(a).strip().lower() for a in config.get("principal_addresses") or [] if str(a).strip()]

    def me(person) -> bool:  # the principal, by the read's own flag or an address or pattern the preferences give, as slot_check reads them
        email = str(person.get("email") or "").strip().lower() if isinstance(person, dict) else ""
        return isinstance(person, dict) and (person.get("self") is True or bool(email) and any(fnmatch.fnmatchcase(email, a) for a in principal))

    def busy(entry: dict) -> bool:  # an entry that holds the principal's time: not cancelled, not free, not declined by the principal
        said = [p for p in entry.get("attendees") or [] if me(p)]
        return (str(entry.get("status") or "").lower() != "cancelled" and str(entry.get("transparency") or "").lower() != "transparent"
                and not (said and all(str(p.get("responseStatus") or "").lower() == "declined" for p in said)))
    entries = read.get("events")
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        stop('the calendar read\'s "events" is not a list of entries, so it cannot be judged: save the read again')
    for row, entry in enumerate(entries, 1):
        if entry.get("eventType") == "workingLocation":  # a provider location status holds no time and requires no trip
            continue
        summary, said = str(entry.get("summary") or "an event"), lines(entry.get("description"))
        identity = (str(entry.get("calendar") or sole_calendar), str(entry.get("id") or ""))
        holds_time = busy(entry)
        if entry.get("recurrence") and not entry.get("recurringEventId"):
            if holds_time or place(tidy(entry.get("location")), policy) == "away":
                stop(f'"{summary}" is a recurring series: read its dated instances covering the travel window')
            continue
        try:
            a, b = (slot.moment(entry.get(bound), zone, precise=True) for bound in ("start", "end"))
        except SystemExit as exc:
            stop(f'the start or end of "{summary}": ' + str(exc.code).split(": ", 1)[-1])
        others += [(a, summary, row)] if a else []  # every timed entry, a trip included: what a night runs into the next morning
        # A provider's all-day end is exclusive. An opaque day occupies the walk just as a timed meeting does.
        lo, hi = a, b
        span = days(entry, a, b)
        if not a and span:
            lo = datetime.combine(span[0], time.min, zone)
            hi = datetime.combine(span[1] + timedelta(days=1), time.min, zone)
        if lo and hi and lo < hi and str(entry.get("status", "")).lower() != "cancelled":
            spans.append(Booking(lo, hi, summary, str(entry.get("calendar") or sole_calendar), str(entry.get("id") or ""), row, holds_time))
        if a and b and any(x["ride_key"] == (norm(summary), a) for x in cross):  # the host's ride: a way, never an event to reach
            rides[(norm(summary), a)] = {"start": a, "end": b, "entry": row}
            continue
        if is_block(summary, said, title):  # with clock times or without: a block all day is a block, a workshop all day is an event
            names = [" ".join(name.lower().split()).strip("\"'“”‘’ .:;,!") for name in said.get("for", "").splitlines()]
            blocks += [{"start": a, "end": b, "said": said, "names": names, "entry": row, "summary": summary, "occurrence": identity,
                        "own": me(entry.get("organizer"))}] if a and b else []
            continue
        loose += [(a, b, summary)] if a and b and (TRIP.search(summary) or title in summary.lower()) else []
        spot = tidy(entry.get("location"))
        absent = away and away(entry)
        if absent and span:  # the principal goes nowhere for it: no trip, whatever its location says
            shown = {"summary": summary, "start": a.isoformat() if a else span[0].isoformat(), "why": absent}
            remote += [shown] if place(spot, policy) == "away" and span[0] <= last and span[1] >= first and shown not in remote else []
            continue
        if not span and place(spot, policy) == "away":
            stop(f'"{summary}" is at a place and has no start this can read, so it cannot be judged: read the calendar again')  # never passed over
        found = {"summary": summary, "title": " ".join(summary.lower().split()), "start": a, "end": b or a,
                 "days": span, "said": said, "location": spot}
        if identity in linked:
            found["linked"] = identity
        if span and place(spot, policy) == "away" and found not in commitments:  # one event read from two calendars is one event
            commitments.append(found)
        if span and not a and place(spot, policy) and found not in untimed:  # all day at a place, the principal's own included: it holds a morning and gives no hour
            untimed.append(found)
    timed = [c for c in commitments if c["start"]]
    occurrences, busy_by_interval = {}, {}
    for span in spans:
        if span.busy:
            busy_by_interval.setdefault((span.start.timestamp(), span.end.timestamp()), []).append(span)
        key = (span.calendar, span.occurrence)
        occurrences[key] = None if key in occurrences else span  # a repeated provider row is ambiguous
    blocks_at = {b["entry"]: b for b in blocks}

    def return_setup(c, departure, arrival, minutes, exclude=(), *, walks_checked=False):
        end = c["end"].timestamp()
        overlap_from = max(departure.timestamp(), end)
        following = ((s.start, s.title, entries[s.row - 1]) for s in spans if s.busy and s.row not in exclude
                     and ((s.row not in blocks_at and s.start.timestamp() >= end)
                          or (s.start.timestamp() < arrival.timestamp() and s.end.timestamp() > overlap_from)))
        return timing.setup_issues(departure, arrival, minutes, following, overlaps_already_checked=walks_checked)

    def personal(span):
        if not span or not span.busy:
            return False
        raw = entries[span.row - 1]
        return (me(raw.get("organizer")) and not raw.get("attendeesOmitted")
                and all(me(p) for p in raw.get("attendees") or []))

    mirror_titles = slot.mirror_titles(config)

    def program_booking(ref):
        booking = occurrences.get(occurrence_key(ref))
        if booking and sources and booking.calendar not in sources:
            stop(f"calendar coverage is incomplete: read {booking.calendar} for the host program and its reservation")
        return booking

    def same_uid(copy, original):
        uid = entries[original.row - 1].get("iCalUID")
        return isinstance(uid, str) and bool(uid.strip()) and uid == entries[copy.row - 1].get("iCalUID")

    def matches_mirror(copy, original, *, infer=False):
        if not personal(copy) or not original.busy or not {copy.calendar, original.calendar} <= sources:
            return False
        if (copy.start.timestamp(), copy.end.timestamp()) != (original.start.timestamp(), original.end.timestamp()):
            return False
        raw = entries[copy.row - 1]
        description = html.unescape(str(raw.get("description") or ""))
        footer = NOTION_CALENDAR_PRODUCT_LINK.sub("Notion Calendar", description, count=1).strip().removesuffix(".")
        provider_footer = footer in ("Event blocked with Notion Calendar", "Event blocked with <b>Notion Calendar</b>")
        if infer:
            if copy.calendar == original.calendar or not copy.occurrence or occurrences.get((copy.calendar, copy.occurrence)) != copy:
                return False
            if not (provider_footer or (same_uid(copy, original) and not description.strip())):
                return False
        linked = re.search(r"<a\b[^>]*?\shref\s*=", description, re.IGNORECASE) or re.search(
            r"\b(?:https?://|www\.)", re.sub(r"<[^<>]+>", " ", description), re.IGNORECASE)
        return (copy.title.casefold() in mirror_titles and not tidy(raw.get("location"))
                and not (raw.get("conferenceData") or raw.get("hangoutLink") or (linked and not provider_footer))
                and raw.get("visibility", "default") in ("private", "default") and raw.get("eventType", "default") == "default")

    def return_copies(block):
        """Suppress identified availability copies only for this reserved leg. A coincident booking can be another original."""
        if not block or not all(block["occurrence"]):
            return set()
        original = occurrences.get(block["occurrence"])
        if not personal(original):
            return set()
        peers = busy_by_interval[(original.start.timestamp(), original.end.timestamp())]
        copies = [p for p in peers if matches_mirror(p, original, infer=True)]
        if len(peers) == 1 + len(copies):
            return {p.row for p in copies}
        return {p.row for p in copies if same_uid(p, original)}

    def apart(block, c):  # how far a block stands from a commitment
        return min(abs(c["start"] - block["end"]), abs(block["start"] - c["end"]))
    reserved = {}
    for target, pair in linked.items():
        for way in ("there", "back"):
            reserved.setdefault(occurrence_key(pair[way]), set()).add(target)
    owned = {b["entry"] for b in blocks if b["occurrence"] not in reserved and all(b["occurrence"])
             and personal(occurrences.get(b["occurrence"]))}
    visit_rows = associate_visits(timed, blocks, entries, owned, plain(slot.part(policy, "home").get("label") or "home"))
    for block in blocks:  # a block serves each commitment it names; one that names none, the commitment nearest to it
        if block["entry"] in visit_rows:
            block["serves"] = [c for c in timed if any(b is block for b in c.get("visit", {}).values())]
            continue
        if not block["names"] and block["occurrence"] in reserved:
            block["serves"] = [c for c in timed if c.get("linked") in reserved[block["occurrence"]]]
            continue
        titled = [[c for c in timed if c["title"] == name] or [c for c in timed if c["title"].startswith(name)] for name in block["names"]]
        nearest = min(timed, key=lambda c: apart(block, c), default=None)
        block["serves"] = ([min(found, key=lambda c: apart(block, c)) for found in titled if found] if block["names"]
                           else [nearest] if nearest and apart(block, nearest) <= NEAR else [])
    commitments = [c for c in commitments if c["days"][0] <= last and c["days"][1] >= first]  # under way on a day judged counts
    early, local = int(policy.get("arrive_early_minutes", 15)), int(policy.get("local_minutes", 15))
    latest = slot.hour(policy, "latest_return")
    events = []

    def addressed(c, sides) -> tuple:
        """The street address of an event whose location names only its venue, from the principal's own block for that
        event (its organizer the principal, a `For:` line naming the event, every line written, within half a day of it)
        whose line at the venue, Arrive on the way there or Leave on the way back, gives the venue as the location names it,
        a comma and its house number and street (`from The Copper Pot, 19 Wharf Rd`), and the location's other parts
        besides; a time, a cushion, a duration or a distance is no street (A60, 2026-12-02: a host's dinner named its
        restaurant alone, and the address stood in the principal's own return block). Two that give two streets settle
        nothing. (the address, '') or (None, why no block gave it)."""
        parts, given, why = [part for part in re.split(r"[,;]", c["location"]) if plain(part)], [], ""
        name = r"\W+".join(map(re.escape, re.findall(r"\w+", parts[0]))) if parts else ""  # the venue as the location names it
        for side, block in sides:
            said = block["said"].get("arrive" if side == "before" else "leave", "") if block and not block.get("host") else ""
            rest = SPAN.sub("", CLOCK.sub("", said))  # the line without its times, cushions, durations and distances
            road = (re.search(rf"(?i)(?<!\w){name}\W*?,\s*([^,;()]+)", rest) or [None, ""])[1].strip() if name else ""
            if not (ROAD.match(road) and all(re.search(rf"(?<!\w){re.escape(plain(v))}(?!\w)", plain(rest))
                                                                for v in parts[1:])):
                continue
            fault = ("its organizer is not the principal in the read" if not block["own"] else
                     "it names the event on no `For:` line" if not (block["names"] and any(s is c for s in block["serves"])) else
                     "it lacks a line" if any(not block["said"].get(line.lower()) for line in LINES) else
                     "it stands more than half a day from the event" if apart(block, c) > NEAR else "")
            why = f'; the block {side} gives "{said}", and {fault}, so it is not taken' if fault else why
            given += [] if fault else [(side, said, block, " ".join(plain(road).split()[:2]))]  # its house number and street
        if len({key for *_, key in given}) > 1:
            return None, "; the principal's blocks give it two addresses: " + " and ".join(f'"{said}"' for _, said, *_ in given)
        return ({"reads": given[0][1], "line": "Arrive" if given[0][0] == "before" else "Leave", "block": given[0][2]["summary"],
                 "at": given[0][2]["start"].isoformat()}, "") if given else (None, why)

    def leg(way: str, block: dict, arrival=None) -> dict:  # a way as planned, with the entry it was read from
        if block.get("host"):
            return {"fact": f"{way}: the host's ride, leave {slot.hm(block['start'])}, arrive {slot.hm(block['end'])}",
                    "evidence": f'the host\'s entry "{block["host"]["ride"]}", and the principal\'s confirmation: {block["host"]["confirmed"]}'}
        return {"fact": f"{way}: leave {slot.hm(block['start'])}" + (f", arrive {slot.hm(arrival)}" if arrival else ""),
                "evidence": f'the travel block "{block["summary"]}" from {slot.hm(block["start"])} to {slot.hm(block["end"])}'
                            + ", its Arrive line" * bool(arrival and arrival != block["end"])}

    def close(c, found: dict, lacks: list, unplaced, through: datetime | None, planned: list, until=None) -> None:
        """The event as judged. One whose travel is over by now is registered as planned (A60, 2026-12-02: an elapsed day
        could be registered only by writing past events again): each fact with the entry or record it was read from, what
        the check found missing named as not established, and no actual arrival or attendance, which no calendar read
        holds. Nothing in it is left to act on. Any other keeps what it lacks, and so does one whose finding about the next
        morning still has that morning ahead (`until`): a short night can still be settled before its commitment begins."""
        lacks[:0] = [unplaced] if unplaced else []  # the address first, where it has always been said
        address = found.get("address")
        planned += ([{"fact": f"the address: {address['reads']}", "evidence": f'the travel block "{address["block"]}" at '
                      f'{address["at"][11:16]}, its {address["line"]} line'}] if address else
                    [] if unplaced else [{"fact": f"the address: {c['location']}", "evidence": "the event's location"}])
        if through is not None and through <= now and not (until and until > now):
            found["elapsed"], lacks = {"through": through.isoformat(), "planned": planned, "not_established": lacks, "actual": None}, []
        events.append({**found, "lacks": lacks})
    for c in sorted(commitments, key=lambda c: (c["days"][0], c["start"] or datetime.min.replace(tzinfo=zone))):
        lacks, found = [], {"summary": c["summary"], "start": c["start"].isoformat() if c["start"] else c["days"][0].isoformat(),
                            "end": c["end"].isoformat() if c["end"] else c["days"][-1].isoformat(), "location": c["location"]}
        unplaced = None if exact(c["location"]) else f'no exact address: the location reads "{c["location"]}"'
        dusk = datetime.combine(c["days"][1] + timedelta(days=1), time.min, zone)  # a way back no entry gives is over when the day is
        hosted = {x["way"]: x for x in cross if x["key"] == (c["title"], c["start"])}  # what the principal's cross-reference says
        walked = next((w for w in walks if w["key"] == (c["title"], c["start"])), None)
        if walked and plain(walked["place"]) != plain(c["location"]):  # the host moved it: another place is another trip
            lacks.append(f'its private walk was measured to "{walked["place"]}", and its location now reads "{c["location"]}": '
                         "measure the walk again")
            walked["used"], walked = True, None
        travel = c["said"].get("travel", "").split("\n")[0]
        stands, bare = form(travel), re.match(r"(?i)local\b", travel)  # bare: it says local and gives no minutes
        pair = linked.get(c.get("linked"))
        visit = c.get("visit") if not (hosted or walked or pair or (stands and stands[3])) else None
        if visit:
            found["visit_blocks"] = {way: dict(zip(("calendar", "id"), b["occurrence"])) for way, b in visit.items()}
        if pair:
            pair["used"] = True
            if hosted or walked or (travel and not (stands and stands[1])):
                lacks.append("the private blocks conflict with another travel instruction for this invitation")
        if walked and (hosted or travel):
            twice = "the host's ride" if hosted else "its own travel line"
            lacks.append(f"its travel is said twice, by {twice} and by the principal's private walk: keep one")
        if hosted or walked or pair:
            pass  # the host's event carries no line of the principal's: the cross-reference stands for it
        elif not travel and visit is not None:
            pass  # another meeting at the same site declared the visit
        elif not travel:
            lacks.append("no travel line in the event: `Travel: blocks before and after`, or `Travel: local, N min walk`")
        elif not stands:
            lacks.append("the travel line says local and gives no minutes" if bare else
                         f'the travel line reads "{travel[:60]}": it begins `blocks`, `local, N min` or `none, <why>`')
        elif stands[2] and int(stands[2]) > local:
            lacks.append(f"{stands[2]} minutes is over the {local} the policy calls local: it needs travel blocks")
        if walked:  # each way within the local minutes and clear of every entry that holds the principal's time
            walked["used"] = True
            ours = {b["entry"] for b in blocks if c["title"] in b["names"] and any(s is c for s in b["serves"])}
            there, back = walked["there"], walked["back"]
            confirmed = walked["confirmed"]
            planned = [{"fact": f"{way}: a {w['minutes']}-minute walk {end} {w[end]}", "evidence": f"the principal's private record, its "
                        f"minutes from {walked['measured']}, confirmed on {confirmed['on']}: {confirmed['source']}"}
                       for way, w, end in (("there", there, "from"), ("back", back, "to"))]
            leave, returned = c["start"] - timedelta(minutes=there["minutes"]), c["end"] + timedelta(minutes=back["minutes"])
            for row in tuple(ours):
                block = blocks_at[row]
                if (block["start"].timestamp(), block["end"].timestamp()) == (c["end"].timestamp(), returned.timestamp()):
                    ours.update(return_copies(block))
            require_days(leave.date(), (returned - timedelta.resolution).date())  # neither walk occupies its right endpoint
            program, verified = walked.get("program"), {}
            bookings, coverage, program_rows = {}, {}, set()
            if program:
                parent = program_booking(program)
                if not parent or parent.start > c["start"] or parent.end < c["end"]:
                    lacks.append("the host program on the private walk does not identify one calendar occurrence containing the outing")
                else:
                    bookings["program"] = parent
                    program_record = {k: program[k] for k in ("id", "calendar", "on", "source")}
                    planned.append({"fact": "the host program includes this outing", "evidence": f'{program["on"]}: {program["source"]}'})
                    if "reservation" in program:
                        evidence = program["reservation"]
                        hold = program_booking(evidence)
                        if personal(hold) and hold.start <= c["start"] and hold.end >= c["end"]:
                            bookings["reservation"] = hold
                            program_record["reservation"] = {k: evidence[k] for k in ("id", "calendar", "on", "source")}
                            planned.append({"fact": "the principal reserved the same program", "evidence": f'{evidence["on"]}: {evidence["source"]}'})
                        else:
                            lacks.append("the program reservation must identify one busy personal hold containing the outing, with no other attendees")
                    for name, booking in bookings.items():
                        program_rows.add(booking.row)
                        evidence, record = (program, program_record) if name == "program" else (program[name], program_record[name])
                        for ref in evidence.get("mirrors", []):
                            copy = occurrences.get(occurrence_key(ref))
                            if matches_mirror(copy, booking):
                                program_rows.add(copy.row)
                                record.setdefault("mirrors", []).append({k: ref[k] for k in ("id", "calendar", "on", "source")})
                            else:
                                lacks.append(f'the {name} mirror {ref["calendar"]}|{ref["id"]} is missing, ambiguous, '
                                             "or does not match the confirmed personal availability copy")
            for way, w, lo, hi in (("there", there, leave, c["start"]), ("back", back, c["end"], returned)):
                exempt = ours
                if bookings:
                    source = next((name for name, booking in bookings.items() if booking.start <= lo and hi <= booking.end), None)
                    if source:
                        coverage[way] = source
                        exempt = ours | program_rows
                    else:
                        lacks.append(f"the host program or a verified personal reservation must cover the entire walk {way}")
                lacks += [f"the private walk {way} is {w['minutes']} minutes, over the {local} the policy calls local: it needs travel "
                          "blocks"] if w["minutes"] > local else []
                hits = sorted({(s.start, s.end, s.title, s.calendar, s.occurrence or f"row {s.row}") for s in spans
                               if s.busy and s.row not in exempt and s.start < hi and s.end > lo})
                alike = Counter((a, b, label) for a, b, label, _, _ in hits)
                for a, b, label, calendar, occurrence in hits:
                    crosses_day = a.date() != b.date()
                    hours = f"{walk_time(a, crosses_day)} to {walk_time(b, crosses_day)}"
                    identity = " [" + "|".join(filter(None, (calendar, occurrence))) + "]" if alike[a, b, label] > 1 else ""
                    lacks.append(f'the walk {way} ({w["minutes"]} min) does not fit: "{label}" runs {hours}, '
                                 f"and the walk {'leaves' if way == 'there' else 'ends'} {walk_time(lo if way == 'there' else hi)}{identity}")
            if coverage:
                verified["coverage"] = coverage
                if len(coverage) == 2:
                    verified["program"] = program_record
            found["local"] = {"place": walked["place"], "there": there, "back": back, "measured": walked["measured"],
                              "confirmed": confirmed, "cross_reference": str(args.arranged), **verified}
            setup = return_setup(c, c["end"], returned, back["minutes"], exempt, walks_checked=True)
            lacks.extend(message for _, message in setup)
            close(c, found, lacks, unplaced, returned, planned, max((at for at, _ in setup), default=None))
            continue
        if visit is None and not (hosted or pair) and (bare or (stands and not stands[1])):  # local or none
            returned = timing.shift(c["end"], int(stands[2] or 0)) if stands and c["start"] else dusk
            setup = return_setup(c, c["end"], returned, int(stands[2])) if stands and stands[2] and c["start"] else []
            lacks.extend(message for _, message in setup)
            close(c, found, lacks, unplaced, returned,
                  [{"fact": f"there and back: {travel}", "evidence": "the event's own travel line"}] if stands else [],
                  max((at for at, _ in setup), default=None))
            continue
        if not c["start"]:
            lacks += ["the event holds no clock times, so its blocks cannot be checked: give it times"] if travel else []
            close(c, found, lacks, unplaced, dusk, [])
            continue
        mine = [b for b in blocks if any(served is c for served in b["serves"])]
        before = max((b for b in mine if b["start"] < c["start"]), key=lambda b: b["start"], default=None)
        after = min((b for b in mine if b["start"] >= c["start"]), key=lambda b: b["start"], default=None)
        if visit is not None:
            before, after = visit.get("there"), visit.get("back")
        if pair:
            invite = occurrences.get(c["linked"])
            organizer = entries[invite.row - 1].get("organizer") if invite else None
            selected = {}
            if (not isinstance(organizer, dict) or not (organizer.get("email") or organizer.get("self") is False)
                    or me(organizer) or pair["at"] != c["start"] or norm(pair["event"]) != c["title"]):
                lacks.append("the private blocks do not identify one external invitation with its confirmed title and start")
            else:
                for way in ("there", "back"):
                    span = occurrences.get(occurrence_key(pair[way]))
                    block = blocks_at.get(span.row) if span else None
                    if (not block or not personal(span) or entries[span.row - 1].get("visibility") != "private"
                            or (block["names"] and not any(served is c for served in block["serves"]))):
                        lacks.append(f'the private block {way} does not identify one private, busy travel block owned by the principal for this invitation')
                        continue
                    if (way == "there") != (block["start"] < c["start"]):
                        lacks.append(f'the private block {way} starts on the wrong side of the invitation')
                        continue
                    require_days(span.start.date(), (span.end - timedelta.resolution).date())
                    selected[way] = block
                if len(selected) == 2:
                    found["private_blocks"] = {way: {k: pair[way][k] for k in ("calendar", "id")} for way in selected}
                    found["private_blocks"].update(confirmed={k: pair["confirmed"][k] for k in ("on", "source")},
                                                   cross_reference=str(args.arranged))
            before, after = selected.get("there"), selected.get("back")
        sides = {{"there": "before", "back": "after"}[way] for way in hosted}  # the sides a host's ride stands for
        for way, x in hosted.items():  # the host's ride as the calendar shows it, its times the host's own
            x["used"] = ride = rides.get(x["ride_key"]) and {**rides[x["ride_key"]], "said": {"decision": x.get("decision", "")}, "host": x}
            lacks += [] if ride else [f'the host\'s ride "{x["ride"]}" at {slot.hm(x["ride_key"][1])}, which the cross-reference '
                                      "names, is not in the read: read the calendar again, since the host may have moved it"]
            before, after = (ride, after) if way == "there" else (before, ride)
        if unplaced:  # a venue named alone: the principal's own block for the event may give its street
            address, why = addressed(c, [("before", before), ("after", after)])
            unplaced = None if address else unplaced + why
            found.update({"address": address} if address else {})
        # A side that lies outside the read is not judged from it: the way to an event already under way when the
        # read begins, the way back from one that outlasts it.
        for side, block in [("before", before)] * (c["days"][0] >= covered[0]) + [("after", after)] * (c["days"][1] <= covered[1]):
            if not block and side in sides:
                continue  # a host's way whose ride is not in the read: said once, above
            if block and block.get("host"):
                continue  # the host's ride: no fare, ticket or route of the principal's to write
            if not block:
                beside = next((b for b in blocks if b not in mine and apart(b, c) <= NEAR and (b["start"] < c["start"]) == (side == "before")), None)
                whose = beside and ("; ".join(beside["said"].get("for", "").splitlines())
                                    or next((served["summary"] for served in beside["serves"]), "the invitation named in the private record"))
                # An entry beside the event that is titled like a trip is its travel written another way: it is named,
                # since "no block" sends a reader looking for a trip nobody planned (2026-11-11).
                other = next(((a, s) for a, b, s in loose if s != c["summary"] and timedelta(0) <= (
                    c["start"] - b if side == "before" else a - c["end"]) <= BESIDE), None)
                lacks.append((f'"{other[1]}" at {slot.hm(other[0])} stands {side} it and is not in the labeled form: a travel block\'s '
                              f'title starts with "{str(policy.get("block_title") or "Travel")}" and its description gives leave, route, '
                              "arrive, backup, fare and ticket") if other and not beside else (
                    f"no travel block {side} it (leave, route, arrive, backup, fare, ticket)" + (
                        f'; the block at {slot.hm(beside["start"])} is for "{whose}"' + (
                            " in the private travel record" if not beside["names"] and beside["occurrence"] in reserved
                            else ", and a block serves only the events its `For:` lines name")
                        if beside else "")))
                continue
            lacks += [f"the block {side} has no `{line}:` line" for line in LINES if not block["said"].get(line.lower())]
            if (CAR.search(block["said"].get("route", "")) and "personal" in block["said"].get("paid by", "").lower()
                    and not block["said"].get("decision")):
                lacks.append(f"a car on a personal trip (the block {side}): {ASK}")
        arrival = pending = projected_return = None
        if before:
            host = before.get("host") or {}
            arrival, unread = (before["end"], "") if host else arrives(before, c["start"])  # a line that cannot be held gives none
            lacks += [unread] if unread else []
            gap = arrival and int((c["start"] - arrival).total_seconds() // 60)
            what, need = ("the host's ride", host.get("arrive_buffer_minutes", early)) if host else ("the block before", early)
            if not host:
                evidence = entries[before["entry"] - 1].get("route_estimate")
                duration, issue = timing.route_reading(before["said"].get("route", ""), evidence,
                                                      before["start"], c["location"], now)
                found.setdefault("route_readings", {})["there"] = timing.describe(duration, evidence, issue)
                if issue:
                    lacks.append(f"outbound: {issue}")
                if arrival:
                    shortfall = timing.reserved_issue("outbound", before["start"], arrival, duration, timing.shift(c["start"], -need))
                    if shortfall:
                        lacks.append(shortfall)
            if arrival and gap < 0:
                lacks.append(f"{what} arrives {slot.hm(arrival)}, after the {slot.hm(c['start'])} start")
            elif arrival and gap < need:
                lacks.append(f"{what} arrives {slot.hm(arrival)}, {gap} minutes before the start; the policy asks for {early}"
                             + ", and the cross-reference gives no exception" * bool(host))
            found.update(leave=slot.hm(before["start"]), paid_by=f"arranged by {host['host']}" if host else before["said"].get("paid by", ""),
                         **({"arrive": slot.hm(arrival)} if arrival else {}))
        if after:
            decided, word = bool(after["said"].get("decision")), "the host's ride back" if after.get("host") else "the block after"
            ask = "the principal's decision, written as the cross-reference's `decision`" if after.get("host") else ASK
            if after["start"] < c["end"] and not decided:
                lacks.append(f"{word} leaves {slot.hm(after['start'])}, before the {slot.hm(c['end'])} end: {ask}")
            # A night the host arranges is spent where it says, so the ride home the next day is no late return; the
            # event's own last day is the day a return is late after (2026-12-01: overnight travel a host arranged).
            night = (after.get("host") or {}).get("overnight")
            if night and after["start"].date() <= c["days"][1]:
                lacks.append(f"the cross-reference says the principal stays the night, and {word} leaves {slot.hm(after['start'])} "
                             "the same day: read the host's ride again, or say no night")
            late = latest and ((after["end"].date() > c["days"][1] and not night) or after["end"].time() > latest)
            if late and not decided:
                lacks.append(f"home at {slot.hm(after['end'])}, after {latest:%H:%M}: {ask}")
            apart_from = {b["entry"] for b in (before, after) if b}  # the outing's own way there and back is no commitment of the next morning
            apart_from.update(return_copies(blocks_at.get(after["entry"])))
            duration = None
            if not after.get("host"):
                evidence = entries[after["entry"] - 1].get("route_estimate")
                duration, issue = timing.route_reading(after["said"].get("route", ""), evidence,
                                                      after["start"], c["location"], now)
                found.setdefault("route_readings", {})["back"] = timing.describe(duration, evidence, issue)
                if issue:
                    lacks.append(f"return: {issue}")
                shortfall = timing.reserved_issue("return", after["start"], after["end"], duration, after["end"])
                if shortfall:
                    lacks.append(shortfall)
            projected_return = max(after["end"], timing.shift(after["start"], duration or 0), key=lambda t: t.timestamp())
            since = after["start"] if night else c["start"]  # after a night away, the trip home is the outing the morning follows
            short = slot.morning_after(after["end"], [(a, s) for a, s, entry in others if entry not in apart_from],
                                       policy.get("sleep_hours"), slot.hour(policy, "morning_starts"), since)
            if decided and duration is None and short and short[0].timestamp() < after["end"].timestamp():
                # The traveler already accepted this next-morning booking during the unmeasured overnight return.
                on_the_way = [s for s in spans if s.busy and (s.start, s.title) == short[:2] and s.row not in apart_from]
                if len(on_the_way) == 1 and timing.setup_minutes(entries[on_the_way[0].row - 1])[0] == 0:
                    apart_from.add(on_the_way[0].row)
            setup = return_setup(c, after["start"], after["end"], duration, apart_from)
            lacks.extend(message for _, message in setup)
            pending = max((at for at, _ in setup), default=None)
            morning = slot.morning_day(after["end"], slot.hour(policy, "morning_starts"), since)
            blank = next((u["summary"] for u in untimed if u is not c and u["days"][0] <= morning <= u["days"][1]), None)
            if short and not decided:
                lacks.append(f"home at {slot.hm(after['end'])} and {slot.first_thing(short, policy['sleep_hours'])}: {ask}")
                pending = short[0]
            elif blank and policy.get("sleep_hours") and not decided:  # a commitment that holds that day and gives no hour
                lacks.append(f'home at {slot.hm(after["end"])} and "{blank}" the next morning is all day, with no hour this can read, '
                             f"so the night cannot be judged: give it its times, or {ask}")
                pending = datetime.combine(morning + timedelta(days=1), time.min, zone)  # an all-day commitment: until that day ends
            found.update(home=slot.hm(after["end"]))
        if hosted:  # each way the host arranges, with its real times and the principal's confirmation, for the record
            found["arranged"] = [{"way": way, "host": x["host"], "ride": x["ride"], "leave": f"{x['used']['start']:%Y-%m-%dT%H:%M}",
                                  "arrive": f"{x['used']['end']:%Y-%m-%dT%H:%M}", "confirmed": x["confirmed"],
                                  "buffer": {"minutes": x["arrive_buffer_minutes"], "reason": x["buffer_reason"].strip()}
                                  if x.get("arrive_buffer_minutes") is not None else None, "overnight": x.get("overnight"),
                                  "cross_reference": str(args.arranged)} for way, x in hosted.items() if x.get("used")]
        planned = ([leg("there", before, arrival)] if before else []) + ([leg("back", after, after["end"])] if after else [])
        if visit is not None and stands and stands[2]:
            planned.append({"fact": travel, "evidence": "the meeting's own local route during the visit"})
        if "private_blocks" in found:
            signed = found["private_blocks"]["confirmed"]
            planned.append({"fact": "the principal associated both travel blocks with this invitation",
                            "evidence": f'{signed["on"]}: {signed["source"]}'})
        through = projected_return if after else (None if visit is not None else dusk)
        close(c, found, lacks, unplaced, through, planned, pending)
    flagged = sum(bool(e["lacks"]) for e in events)
    return {"window": {"from": first.isoformat(), "through": last.isoformat()}, "in_person": len(events), "flagged": flagged,
            "verdict": "REFUSE" if flagged else "OK", "events": events, **({"not_in_person": remote} if args.inventory else {}),
            **({"unmatched": [{"event": x["event"], "start": x["start"], "way": x["way"]} for x in cross if "used" not in x]
                + [{"event": w["event"], "start": w["start"], "way": way} for collection, way in ((walks, "walk"), (linked.values(), "blocks"))
                   for w in collection if "used" not in w]} if cross or walks or linked else {})}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", required=True, type=Path, help="the saved calendar read, with the days it covers")
    parser.add_argument("--events-sha256", action="append", help="require exactly this earlier calendar snapshot for a replay")
    parser.add_argument("--from", dest="start", help="the first day to judge, YYYY-MM-DD; defaults to today")
    parser.add_argument("--days", type=int, default=7, help="how many days to judge, the first included")
    parser.add_argument("--today", help="YYYY-MM-DD; defaults to today in the principal's zone")
    parser.add_argument("--now", help="YYYY-MM-DDTHH:MM, by which an event's travel is over or not; defaults to the clock, or the start of --today")
    parser.add_argument("--config", type=Path, default=Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json")
    parser.add_argument("--arranged", type=Path, help="the principal's private record of host rides, walks and paired travel blocks")
    parser.add_argument("--inventory", type=Path, help="the workspace's readiness folder, whose inventory says how the principal attends")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the principal's preferences cannot be read ({exc}); no preferences, no check")
    try:
        original = args.events.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        if args.events_sha256 is not None and args.events_sha256 != [digest]:
            stop("the calendar read must match one original SHA-256. Check the earlier result before replaying it")
        read = json.loads(original.decode("utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the calendar read cannot be read ({exc})")
    result = judge(args, config if isinstance(config, dict) else {}, read)
    if args.json:
        result["events_sha256"] = digest
        print(json.dumps(result, indent=2))
        return 1 if result["flagged"] else 0
    count, flagged = result["in_person"], result["flagged"]
    past = [e["elapsed"] for e in result["events"] if e.get("elapsed")]
    gaps = sum(len(x["not_established"]) for x in past)
    ahead = " ahead" * bool(gaps)  # an elapsed event whose travel was never worked out lacked it, and nothing can be done now
    print(f"travel: {count} in-person event{'s' * (count != 1)} from {result['window']['from']} through {result['window']['through']}; "
          + (f"none{ahead} lacks its travel" if not flagged else f"1{ahead} lacks its travel" if flagged == 1 else f"{flagged}{ahead} lack their travel")
          + (f"; {len(past)} elapsed, registered as planned (no actual arrival or attendance established)"
             + f", {gaps} fact{'s' * (gaps != 1)} not established" * bool(gaps)) * bool(past))
    for e in result["events"]:
        at = datetime.fromisoformat(e["start"]) if "T" in e["start"] else date.fromisoformat(e["start"])
        when = at.strftime("%a %Y-%m-%d %H:%M") if isinstance(at, datetime) else at.strftime("%a %Y-%m-%d") + " all day"
        print(f"  {'REFUSE' if e['lacks'] else 'ELAPSED' if e.get('elapsed') else 'OK':<7} {when} {e['summary']}"
              + (f" (leave {e['leave']}, home {e['home']})" if e.get("leave") and e.get("home") and not e["lacks"] else ""))
        for way, reading in e.get("route_readings", {}).items():
            duration = f", {reading['minutes']} minutes" if "minutes" in reading else ""
            print(f"          {way}: {reading['status']}{duration}")
        for item in e["lacks"] + [f"not established: {gap}" for gap in (e.get("elapsed") or {}).get("not_established", [])]:
            print(f"          - {item}")
    for x in result.get("unmatched", []):
        print(f"  CROSS-REFERENCE {x['start']} {x['event']}: matches no event in the days judged; the host may have moved it")
    for x in result.get("not_in_person", []):
        print(f"  NOT IN PERSON {x['start'][:16].replace('T', ' ')} {x['summary']}: {x['why']}")
    return 1 if flagged else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  a read it cannot make sense of was not shown enough: never 0 or 1
        print(f"travel_check: this calendar read could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
