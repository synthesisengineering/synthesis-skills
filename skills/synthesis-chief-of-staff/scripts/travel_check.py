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

    travel_check.py --events read.json [--from YYYY-MM-DD] [--days 7] [--today YYYY-MM-DD]
        [--config ~/.synthesis/chief-of-staff/preferences.json] [--arranged FILE] [--json]

`read.json` is the calendar read `slot_check.py` takes, each event with its `location` and
`description` as well. A travel block is an event whose title starts with the policy's
`block_title`, with labeled lines in its description: `For:`, `Paid by:`, `Leave:`, `Route:`,
`Arrive:`, `Backup:`, `Fare:`, `Ticket:`, and `Decision:` where the principal decided something.
The commitment's own description says where its travel stands on a `Travel:` line: blocks, or
`local, N min walk`, or `none, <why>`. Exit 0 when every in-person event is whole, 1 when one is
flagged, 2 when it was not shown enough to judge (no policy, a read that does not cover the days).

`--arranged` is the principal's private cross-reference of transport an outside host arranges and the
principal confirmed riding (2026-12-01: a dinner and its group ride were both an organizer's, and the check could be
passed only by editing a colleague's events): {"arranged": [{"event", "start", "way": "there" or "back", "host",
"ride", "ride_start", "confirmed"}]}, the event and the host's ride named as the calendar shows them, the
confirmation with the date it was given, and, for a way there, `arrive_buffer_minutes` with its `buffer_reason`
where arriving that close to the start is accepted, or for a way back the principal's `decision` and `overnight`
where the host arranges a night away. The host's ride, as read, is then that way: the event needs no line of the
principal's, and nothing of the host's is edited.

`--inventory` is the workspace's readiness folder, whose forward inventory (occurrences.py) says how the principal
attends (R13, 2026-11-30: a vendor's phone room stood on the calendar while the host said everyone joins remotely). An
event the read shows cancelled or declined by the principal, and one the principal attends remotely by what someone
said, is no trip: it is listed under `not_in_person` with why, its location left as the calendar gives it.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical
sys.path.insert(0, str(Path(__file__).resolve().parent))
import slot_check as slot  # noqa: E402  the same calendar read, read the same way

LINES = ("Paid by", "Leave", "Route", "Arrive", "Backup", "Fare", "Ticket")
LABEL = re.compile(r"(?im)^\s*(For|Paid by|Leave|Route|Arrive|Backup|Fare|Ticket|Decision|Travel)\s*:[ \t]*(.*)$")
EMPTY = re.compile(r"(?i)\s*(?:tbd|tbc|tba|tk|n/?a|unknown|to be (?:confirmed|decided|determined|announced)|\?+|-+)?\s*")
BREAK = re.compile(r"(?i)<br\s*/?>|</(?:p|div|li|tr|h\d)>")  # a connector may return a description as HTML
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


def place(location: str, policy: dict) -> str:
    """'' for no place (empty, a link, a number to call, an online meeting), 'base' for the home or a named
    place with a standing route, 'away' for anywhere else. A location that holds a street address is a place
    whatever else it says: a venue called Zoom Hall, a map link beside it, a number to call as well."""
    text = tidy(location)
    low, plain = text.lower(), lambda s: " ".join(re.sub(r"[^\w\s]", " ", str(s).lower()).split())  # without its punctuation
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
        return a.date(), max(a, (b or a) - timedelta(minutes=1)).date()
    try:
        first, last = (date.fromisoformat(str(v.get("date") if isinstance(v, dict) else v)[:10])
                       for v in (entry.get("start"), entry.get("end") or entry.get("start")))
    except ValueError:
        if entry.get("start"):
            stop(f"the start or end of {str(entry.get('summary'))!r} is not a date or a time this can read")
        return None
    return first, max(first, last - timedelta(days=1))


def norm(title) -> str:
    return " ".join(str(title).lower().split())


def arranged(path: Path, zone) -> list:
    """The arrangements of the principal's cross-reference, each held to its words; any that cannot be stops the check."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the cross-reference {path} cannot be read ({exc})")
    entries = found.get("arranged") if isinstance(found, dict) else None
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        stop(f'the cross-reference {path} holds no list of arrangements: {{"arranged": [{{"event": ..., "start": ...}}]}}')
    for e in entries:
        what = f'the cross-reference\'s arrangement for "{e.get("event") or "an event"}"'
        if not all(isinstance(e.get(k), str) and e[k].strip() for k in ("event", "start", "way", "host", "ride", "ride_start", "confirmed")):
            stop(f"{what} lacks one of event, start, way, host, ride, ride_start and confirmed")
        minutes, why, night = e.get("arrive_buffer_minutes"), str(e.get("buffer_reason") or "").strip(), e.get("overnight")
        if e["way"] not in ("there", "back") or not re.search(r"\d{4}-\d{2}-\d{2}", e["confirmed"]) or (
                minutes is not None and not (type(minutes) is int and minutes >= 0 and why and e["way"] == "there")) or (
                night is not None and not (isinstance(night, str) and night.strip() and e["way"] == "back")):
            stop(f"{what} is a way there or back, confirmed with the date it was given; an arrival exception is whole "
                 "minutes with its reason, on a way there, and a night the host arranges is said on a way back")
        try:
            e["key"], e["ride_key"] = ((norm(e[name]), slot.moment(e[at], zone)) for name, at in (("event", "start"), ("ride", "ride_start")))
        except SystemExit:
            e["key"] = None
        if e["key"] is None or None in (e["key"][1], e["ride_key"][1]):
            stop(f"{what} gives a start or a ride's start that is no date and time")
    return entries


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
    today = date.fromisoformat(args.today) if args.today else datetime.now(zone).date()
    first = date.fromisoformat(args.start) if args.start else today
    last = first + timedelta(days=args.days - 1)
    try:
        covered = [date.fromisoformat(str(read["window"][key])[:10]) for key in ("from", "through")]
    except (TypeError, KeyError, ValueError):
        stop('the calendar read must say which days it covers: {"window": {"from": ..., "through": ...}, "events": [...]}')
    if covered[0] > first or covered[1] < last:
        stop(f"the calendar read does not cover {first} through {last} (it covers {covered[0]} through {covered[1]}); "
             "read the calendar for those days first")
    title = str(policy.get("block_title") or "Travel").lower()
    cross = arranged(args.arranged, zone) if args.arranged else []
    away = absences(args.inventory, config, zone) if args.inventory else None
    blocks, commitments, others, loose, untimed, rides, remote = [], [], [], [], [], {}, []
    entries = read.get("events")
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        stop('the calendar read\'s "events" is not a list of entries, so it cannot be judged: save the read again')
    for entry in entries:
        summary, said = str(entry.get("summary") or "an event"), lines(entry.get("description"))
        try:
            a, b = slot.moment(entry.get("start"), zone), slot.moment(entry.get("end"), zone)
        except SystemExit as exc:
            stop(f'the start or end of "{summary}": ' + str(exc.code).split(": ", 1)[-1])
        others += [(a, summary, id(entry))] if a else []  # every timed entry, a trip included: what a night runs into the next morning
        if a and b and any(x["ride_key"] == (norm(summary), a) for x in cross):  # the host's ride: a way, never an event to reach
            rides[(norm(summary), a)] = {"start": a, "end": b, "entry": id(entry)}
            continue
        if is_block(summary, said, title):  # with clock times or without: a block all day is a block, a workshop all day is an event
            names = [" ".join(name.lower().split()).strip("\"'“”‘’ .:;,!") for name in said.get("for", "").splitlines()]
            blocks += [{"start": a, "end": b, "said": said, "names": names, "entry": id(entry)}] if a and b else []
            continue
        loose += [(a, b, summary)] if a and b and (TRIP.search(summary) or title in summary.lower()) else []
        span, spot = days(entry, a, b), tidy(entry.get("location"))
        absent = away and away(entry)
        if absent and span:  # the principal goes nowhere for it: no trip, whatever its location says
            shown = {"summary": summary, "start": a.isoformat() if a else span[0].isoformat(), "why": absent}
            remote += [shown] if place(spot, policy) == "away" and span[0] <= last and span[1] >= first and shown not in remote else []
            continue
        if not span and place(spot, policy) == "away":
            stop(f'"{summary}" is at a place and has no start this can read, so it cannot be judged: read the calendar again')  # never passed over
        found = {"summary": summary, "title": " ".join(summary.lower().split()), "start": a, "end": b or a,
                 "days": span, "said": said, "location": spot}
        if span and place(spot, policy) == "away" and found not in commitments:  # one event read from two calendars is one event
            commitments.append(found)
        if span and not a and place(spot, policy) and found not in untimed:  # all day at a place, the principal's own included: it holds a morning and gives no hour
            untimed.append(found)
    timed = [c for c in commitments if c["start"]]

    def apart(block, c):  # how far a block stands from a commitment
        return min(abs(c["start"] - block["end"]), abs(block["start"] - c["end"]))
    for block in blocks:  # a block serves each commitment it names; one that names none, the commitment nearest to it
        titled = [[c for c in timed if c["title"] == name] or [c for c in timed if c["title"].startswith(name)] for name in block["names"]]
        nearest = min(timed, key=lambda c: apart(block, c), default=None)
        block["serves"] = ([min(found, key=lambda c: apart(block, c)) for found in titled if found] if block["names"]
                           else [nearest] if nearest and apart(block, nearest) <= NEAR else [])
    commitments = [c for c in commitments if c["days"][0] <= last and c["days"][1] >= first]  # under way on a day judged counts
    early, local = int(policy.get("arrive_early_minutes", 15)), int(policy.get("local_minutes", 15))
    latest = slot.hour(policy, "latest_return")
    events = []
    for c in sorted(commitments, key=lambda c: (c["days"][0], c["start"] or datetime.min.replace(tzinfo=zone))):
        lacks, found = [], {"summary": c["summary"], "start": c["start"].isoformat() if c["start"] else c["days"][0].isoformat(),
                            "end": c["end"].isoformat() if c["end"] else c["days"][-1].isoformat(), "location": c["location"]}
        if not exact(c["location"]):
            lacks.append(f'no exact address: the location reads "{c["location"]}"')
        hosted = {x["way"]: x for x in cross if x["key"] == (c["title"], c["start"])}  # what the principal's cross-reference says
        travel = c["said"].get("travel", "").split("\n")[0]
        stands, bare = form(travel), re.match(r"(?i)local\b", travel)  # bare: it says local and gives no minutes
        if hosted:
            pass  # the host's event carries no line of the principal's: the cross-reference stands for it
        elif not travel:
            lacks.append("no travel line in the event: `Travel: blocks before and after`, or `Travel: local, N min walk`")
        elif not stands:
            lacks.append("the travel line says local and gives no minutes" if bare else
                         f'the travel line reads "{travel[:60]}": it begins `blocks`, `local, N min` or `none, <why>`')
        elif stands[2] and int(stands[2]) > local:
            lacks.append(f"{stands[2]} minutes is over the {local} the policy calls local: it needs travel blocks")
        if not hosted and (bare or (stands and not stands[1])):  # local or none: no blocks to check
            events.append({**found, "lacks": lacks})
            continue
        if not c["start"]:
            lacks += ["the event holds no clock times, so its blocks cannot be checked: give it times"] if travel else []
            events.append({**found, "lacks": lacks})
            continue
        mine = [b for b in blocks if any(served is c for served in b["serves"])]
        before = max((b for b in mine if b["start"] < c["start"]), key=lambda b: b["start"], default=None)
        after = min((b for b in mine if b["start"] >= c["start"]), key=lambda b: b["start"], default=None)
        sides = {{"there": "before", "back": "after"}[way] for way in hosted}  # the sides a host's ride stands for
        for way, x in hosted.items():  # the host's ride as the calendar shows it, its times the host's own
            x["used"] = ride = rides.get(x["ride_key"]) and {**rides[x["ride_key"]], "said": {"decision": x.get("decision", "")}, "host": x}
            lacks += [] if ride else [f'the host\'s ride "{x["ride"]}" at {slot.hm(x["ride_key"][1])}, which the cross-reference '
                                      "names, is not in the read: read the calendar again, since the host may have moved it"]
            before, after = (ride, after) if way == "there" else (before, ride)
        # A side that lies outside the read is not judged from it: the way to an event already under way when the
        # read begins, the way back from one that outlasts it.
        for side, block in [("before", before)] * (c["days"][0] >= covered[0]) + [("after", after)] * (c["days"][1] <= covered[1]):
            if not block and side in sides:
                continue  # a host's way whose ride is not in the read: said once, above
            if block and block.get("host"):
                continue  # the host's ride: no fare, ticket or route of the principal's to write
            if not block:
                beside = next((b for b in blocks if b not in mine and apart(b, c) <= NEAR and (b["start"] < c["start"]) == (side == "before")), None)
                whose = beside and ("; ".join(beside["said"].get("for", "").splitlines()) or beside["serves"][0]["summary"])
                # An entry beside the event that is titled like a trip is its travel written another way: it is named,
                # since "no block" sends a reader looking for a trip nobody planned (2026-11-11).
                other = next(((a, s) for a, b, s in loose if s != c["summary"] and timedelta(0) <= (
                    c["start"] - b if side == "before" else a - c["end"]) <= BESIDE), None)
                lacks.append((f'"{other[1]}" at {slot.hm(other[0])} stands {side} it and is not in the labeled form: a travel block\'s '
                              f'title starts with "{str(policy.get("block_title") or "Travel")}" and its description gives leave, route, '
                              "arrive, backup, fare and ticket") if other and not beside else (
                    f"no travel block {side} it (leave, route, arrive, backup, fare, ticket)" + (
                        f'; the block at {slot.hm(beside["start"])} is for "{whose}", and a block serves only the events its `For:` lines name'
                        if beside else "")))
                continue
            lacks += [f"the block {side} has no `{line}:` line" for line in LINES if not block["said"].get(line.lower())]
            if (CAR.search(block["said"].get("route", "")) and "personal" in block["said"].get("paid by", "").lower()
                    and not block["said"].get("decision")):
                lacks.append(f"a car on a personal trip (the block {side}): {ASK}")
        if before:
            gap, host = int((c["start"] - before["end"]).total_seconds() // 60), before.get("host") or {}
            what, need = ("the host's ride", host.get("arrive_buffer_minutes", early)) if host else ("the block before", early)
            if gap < 0:
                lacks.append(f"{what} arrives {slot.hm(before['end'])}, after the {slot.hm(c['start'])} start")
            elif gap < need:
                lacks.append(f"{what} arrives {slot.hm(before['end'])}, {gap} minutes before the start; the policy asks for {early}"
                             + ", and the cross-reference gives no exception" * bool(host))
            found.update(leave=slot.hm(before["start"]), paid_by=f"arranged by {host['host']}" if host else before["said"].get("paid by", ""))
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
            since = after["start"] if night else c["start"]  # after a night away, the trip home is the outing the morning follows
            short = slot.morning_after(after["end"], [(a, s) for a, s, entry in others if entry not in apart_from],
                                       policy.get("sleep_hours"), slot.hour(policy, "morning_starts"), since)
            morning = slot.morning_day(after["end"], slot.hour(policy, "morning_starts"), since)
            blank = next((u["summary"] for u in untimed if u is not c and u["days"][0] <= morning <= u["days"][1]), None)
            if short and not decided:
                lacks.append(f"home at {slot.hm(after['end'])} and {slot.first_thing(short, policy['sleep_hours'])}: {ask}")
            elif blank and policy.get("sleep_hours") and not decided:  # a commitment that holds that day and gives no hour
                lacks.append(f'home at {slot.hm(after["end"])} and "{blank}" the next morning is all day, with no hour this can read, '
                             f"so the night cannot be judged: give it its times, or {ask}")
            found.update(home=slot.hm(after["end"]))
        if hosted:  # each way the host arranges, with its real times and the principal's confirmation, for the record
            found["arranged"] = [{"way": way, "host": x["host"], "ride": x["ride"], "leave": f"{x['used']['start']:%Y-%m-%dT%H:%M}",
                                  "arrive": f"{x['used']['end']:%Y-%m-%dT%H:%M}", "confirmed": x["confirmed"],
                                  "buffer": {"minutes": x["arrive_buffer_minutes"], "reason": x["buffer_reason"].strip()}
                                  if x.get("arrive_buffer_minutes") is not None else None, "overnight": x.get("overnight"),
                                  "cross_reference": str(args.arranged)} for way, x in hosted.items() if x.get("used")]
        events.append({**found, "lacks": lacks})
    flagged = sum(bool(e["lacks"]) for e in events)
    return {"window": {"from": first.isoformat(), "through": last.isoformat()}, "in_person": len(events), "flagged": flagged,
            "verdict": "REFUSE" if flagged else "OK", "events": events, **({"not_in_person": remote} if args.inventory else {}),
            **({"unmatched": [{"event": x["event"], "start": x["start"], "way": x["way"]} for x in cross if "used" not in x]} if cross else {})}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", required=True, type=Path, help="the saved calendar read, with the days it covers")
    parser.add_argument("--from", dest="start", help="the first day to judge, YYYY-MM-DD; defaults to today")
    parser.add_argument("--days", type=int, default=7, help="how many days to judge, the first included")
    parser.add_argument("--today", help="YYYY-MM-DD; defaults to today in the principal's zone")
    parser.add_argument("--config", type=Path, default=Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json")
    parser.add_argument("--arranged", type=Path, help="the principal's private cross-reference of transport a host arranges")
    parser.add_argument("--inventory", type=Path, help="the workspace's readiness folder, whose inventory says how the principal attends")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the principal's preferences cannot be read ({exc}); no preferences, no check")
    try:
        read = json.loads(args.events.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the calendar read cannot be read ({exc})")
    result = judge(args, config if isinstance(config, dict) else {}, read)
    if args.json:
        print(json.dumps(result, indent=2))
        return 1 if result["flagged"] else 0
    count, flagged = result["in_person"], result["flagged"]
    print(f"travel: {count} in-person event{'s' * (count != 1)} from {result['window']['from']} through {result['window']['through']}; "
          + ("none lacks its travel" if not flagged else "1 lacks its travel" if flagged == 1 else f"{flagged} lack their travel"))
    for e in result["events"]:
        at = datetime.fromisoformat(e["start"]) if "T" in e["start"] else date.fromisoformat(e["start"])
        when = at.strftime("%a %Y-%m-%d %H:%M") if isinstance(at, datetime) else at.strftime("%a %Y-%m-%d") + " all day"
        print(f"  {'REFUSE' if e['lacks'] else 'OK':<7} {when} {e['summary']}"
              + (f" (leave {e['leave']}, home {e['home']})" if e.get("leave") and e.get("home") and not e["lacks"] else ""))
        for item in e["lacks"]:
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
