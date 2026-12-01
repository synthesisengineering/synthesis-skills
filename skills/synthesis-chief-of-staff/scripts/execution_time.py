#!/usr/bin/env python3
"""Plan the time the work takes beside the time meetings take: each workday's execution blocks, long blocks first.

A calendar that counts only meetings counts half the load: the work the meetings produce takes time too, and a week fills
with other people's requests until none is left (R13, requirement 10, 2026-12-01). Given a read of every calendar the
principal schedules from and the private target (`execution_time` in the preferences), this prints for each workday the
minutes protected against the target, the longest block, the fragments too short to hold one and the shortfall left,
with the calendar trades that would recover it, for the principal's approval:

  RECURRING  more short workdays in a week than its exceptions allow, or one weekday short in two weeks: bring it now
  CAUSE      a meeting that recurs on those days, with the minutes its occurrences there hold back
  PLACED     a block already on the calendar, found by its title (or the calendar's own focus time): it counts
  PLACE      a block to place, the longest free time first, inside working hours on a workday only
  TRADE      a meeting moved beside others to a time where it takes no block, that time passed by slot_check.py, or one
             the principal is optional on skipped; each trade counts the ones above it, and `none:` says why a short day
             has none

    execution_time.py --events read.json [--from YYYY-MM-DD] [--days 7] [--now YYYY-MM-DDTHH:MM]
        [--config ~/.synthesis/chief-of-staff/preferences.json] [--json]

`read.json` is the calendar read slot_check.py takes, `{"window": {"from", "through"}, "calendars": [{"id", "read": true
or false, "error"}], "events": [...]}`, each event as the connector gives it (`summary`, `start`, `end`, `attendees` with
`email`, `self`, `optional`, `resource` and `responseStatus`, `organizer`, `status`, `transparency`, `eventType`,
`iCalUID`, `recurringEventId`) with the `calendar` it was read from. The same busy time on two calendars counts once. It
reads two files and writes nothing. Exit 0: every workday reaches the target with the blocks to place. 1: a workday stays
short. 2: it was not shown enough to judge (no target, a calendar not read, a read that does not cover the days).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical
sys.path.insert(0, str(Path(__file__).resolve().parent))
import slot_check as slot  # noqa: E402  the same calendar read, read the same way

COPIES = {"", "(no title)", "no title", "busy", "private", "private event", "blocked", "unavailable"}  # what a copy shows
KINDS = {"own": 3, "meeting": 2, "block": 1, "free": 0}  # what one event is when its invitations disagree: the principal's own first
TRADES = 3  # a short day's trades: the few that recover the most


def stop(message: str):
    raise SystemExit(f"execution_time: {message}")


def mins(span) -> int:
    return int((span[1] - span[0]).total_seconds() // 60)


def union(spans) -> list:
    """The spans joined where they meet or overlap, in order."""
    joined = []
    for a, b in sorted(s for s in spans if s[1] > s[0]):
        if joined and a <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], b))
        else:
            joined.append((a, b))
    return joined


def minus(spans, cuts) -> list:
    """What of the spans no cut covers."""
    left, cuts = [], union(cuts)
    for a, b in union(spans):
        for c, d in cuts:
            if c < b and d > a:
                left += [(a, c)] if c > a else []
                a = max(a, d)
        left += [(a, b)] if a < b else []
    return left


def total(spans) -> int:
    return sum(mins(s) for s in union(spans))


def strings(value, where: str) -> list:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        stop(f"{where} must be a list of strings")
    return [v.strip().lower() for v in value if v.strip()]


def settings(config: dict) -> SimpleNamespace:
    """The preferences this reads, checked. No target or title, no plan: both are the principal's to set."""
    own, guardian, tiers = slot.part(config, "execution_time"), slot.part(config, "calendar_guardian"), slot.part(config, "tiers")
    if not own.get("daily_minutes") or not str(own.get("title") or "").strip():
        stop("the preferences hold no execution_time.daily_minutes and execution_time.title: the daily target and the block's "
             "title are the principal's to set (preferences.example.json shows the keys)")

    def whole(key, default, least):
        value = own.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < least:
            stop(f"execution_time.{key} is {value!r}: write it as a whole number, {least} or more")
        return value
    title, hold = " ".join(str(own["title"]).split()), " ".join(str(slot.part(guardian, "holds").get("title") or "Hold").split())
    if title.lower() == hold.lower():
        stop(f'execution_time.title is "{title}", the holds\' title: a block would be read as one of the agent\'s holds')
    days = own.get("days", [0, 1, 2, 3, 4])
    if not isinstance(days, list) or not days or not all(type(d) is int and 0 <= d <= 6 for d in days):
        stop(f"execution_time.days is {days!r}: list the workdays the target applies to, Monday 0 to Sunday 6")
    marks = strings(guardian.get("personal_markers") or [], "calendar_guardian.personal_markers")
    worded = [m for m in marks if not re.search(r"[^\w\s]", m)]
    if worded:  # a word would hide every meeting whose title carries it, as slot_check.py refuses it too
        stop(f"calendar_guardian.personal_markers holds {worded[0]!r}, a plain word a meeting's title might carry: a marker is a "
             "tag the principal puts on their own blocks, such as #reserved")
    hours = slot.part(config, "working_hours")
    try:
        zone = ZoneInfo(str(config.get("timezone") or "UTC"))
        start, end = str(hours.get("start", "09:00")), str(hours.get("end", "17:00"))
        if slot.clock(date(2026, 1, 5), end, zone) <= slot.clock(date(2026, 1, 5), start, zone):
            stop(f"working_hours run from {start} to {end}: the end must come after the start")
    except (KeyError, ValueError) as exc:  # a zone the system does not know
        stop(f"the preferences' timezone cannot be read ({exc!r})")
    except SystemExit as exc:
        stop(str(exc.code).split(": ", 1)[-1])
    return SimpleNamespace(
        zone=zone, start=start, end=end, target=whole("daily_minutes", 0, 1), title=title, focus=title.lower(), hold=hold.lower(),
        least=whole("min_block_minutes", 30, 1), exceptions=whole("exceptions_per_week", 1, 0), days=set(days), marks=marks,
        personal=set(strings(own.get("personal_calendars") or [], "execution_time.personal_calendars")),
        own=strings(config.get("principal_addresses") or [], "principal_addresses"),
        senior=[str(e).lower() for name in ("priority", "above") for e in tiers.get(name) or [] if "@" in str(e)],
        named={" ".join(str(e).split()).casefold() for name in ("priority", "above") for e in tiers.get(name) or [] if "@" not in str(e)} - {""},
        long=int(slot.part(guardian, "thresholds").get("maker_block_minutes", 120)))


def matches(address, patterns) -> bool:
    return bool(address) and any(fnmatch.fnmatchcase(str(address).strip().lower(), p) for p in patterns)


def records(read: dict, cfg) -> tuple:
    """One record for each event however many calendars carry it, and how many entries were copies of another. An entry
    is a copy when it has the event's id or title at the same hours, or shows only busy time there (`Busy`, no title) on
    another calendar with no one else on it: it takes the original's part, so a block's copy is that block."""
    entries = read.get("events")
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        stop('the calendar read\'s "events" is not a list of entries: save the read again')
    found = {}
    for n, entry in enumerate(entries):
        raw = " ".join(str(entry.get("summary") or "").split())
        title = raw or "(no title)"
        try:
            a, b = slot.moment(entry.get("start"), cfg.zone), slot.moment(entry.get("end"), cfg.zone)
        except SystemExit as exc:
            stop(f'the start or end of "{title}": ' + str(exc.code).split(": ", 1)[-1])
        whole = a is None
        if whole:  # all day: from the first day's midnight to the midnight after the last
            days = slot.whole_days(entry)
            if not days:
                stop(f'"{title}" has no start this can read: save the read again')
            a, b = datetime.combine(days[0], time.min, cfg.zone), datetime.combine(days[1] + timedelta(days=1), time.min, cfg.zone)
        elif b is None:
            stop(f'"{title}" has no end this can read: save the read again')
        if b <= a or str(entry.get("status") or "").lower() == "cancelled":
            continue
        guests = entry.get("attendees") or []
        if not isinstance(guests, list):
            stop(f'the attendees of "{title}" are not a list: save the read again as the connector gives them')
        guests = [g if isinstance(g, dict) else {"email": str(g)} for g in guests]
        me = [g for g in guests if g.get("self") is True or matches(g.get("email"), cfg.own)]
        others = sorted({str(g.get("email") or g.get("displayName")).strip().lower() for g in guests  # a room is no one
                         if g not in me and not g.get("resource") and (g.get("email") or g.get("displayName"))})
        names = {" ".join(str(g.get("displayName") or "").split()).casefold() for g in guests if g not in me and not g.get("resource")}
        said = {re.sub(r"[\s_-]", "", str(g.get("responseStatus") or "")).lower() for g in me}
        boss = entry.get("organizer") if isinstance(entry.get("organizer"), dict) else {}
        low, form = raw.lower(), re.sub(r"[\s_-]", "", str(entry.get("eventType") or "")).lower()
        shown, calendar = str(entry.get("transparency") or "").lower(), str(entry.get("calendar") or "")
        marked = any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", low) for m in cfg.marks)
        if low == cfg.focus or form == "focustime":
            kind = "block"
        elif low == cfg.hold or form == "workinglocation" or shown == "transparent" or ("declined" in said and "accepted" not in said):
            kind = "free"  # the agent's own hold keeps time open; the rest say the principal is free
        elif whole and not (marked or form == "outofoffice" or shown == "opaque"):
            kind = "free"  # a note on the day, such as a birthday, takes none of it
        elif marked or form == "outofoffice" or not others or calendar in cfg.personal:
            kind = "own"  # personal obligations, travel and recovery: kept where they are
        else:
            kind = "meeting"
        found.setdefault((a, b), []).append({
            "start": a, "end": b, "title": title, "kind": kind, "whole": whole, "people": others, "entries": [n],
            "optional": any(g.get("optional") is True for g in me),  # whose timing binds: by address, or by the name shown
            "binds": any(matches(p, cfg.senior) for p in others) or bool(names & cfg.named),
            "organizer": "" if not boss or boss.get("self") is True or matches(boss.get("email"), cfg.own)
            else str(boss.get("email") or boss.get("displayName") or ""), "series": str(entry.get("recurringEventId") or ""),
            "calendar": calendar, "calendars": {calendar}, "uids": {str(entry.get("iCalUID") or "")} - {""},
            "copy": low in COPIES and not others, "hold": low == cfg.hold})
    kept, copies = [], 0
    for group in found.values():
        here = []
        for r in sorted(group, key=lambda r: r["copy"]):  # named entries first, then what shows only busy time
            same = next((h for h in here if r["uids"] & h["uids"] or not r["copy"] and r["title"].casefold() == h["title"].casefold()), None)
            twin = same or next((h for h in here if r["copy"] and (h["kind"] != "free" or h["hold"])  # a copy of what takes time,
                                 and (not r["calendar"] or r["calendar"] not in h["calendars"])), None)    # or of the agent's hold
            if twin is None:
                here.append(r)
                continue
            copies += 1
            twin.update(entries=twin["entries"] + r["entries"], calendars=twin["calendars"] | r["calendars"], uids=twin["uids"] | r["uids"])
            if same:  # another copy of the same event says what it is too; a bare copy of an invitation is that invitation
                kind = (r if r["people"] else twin)["kind"] if bool(r["people"]) != bool(twin["people"]) else max(
                    twin["kind"], r["kind"], key=KINDS.get)
                twin.update(kind=kind, people=sorted(set(twin["people"]) | set(r["people"])),
                            optional=twin["optional"] or r["optional"], binds=twin["binds"] or r["binds"],
                            organizer=twin["organizer"] or r["organizer"], series=twin["series"] or r["series"])
        kept += here
    return [r for r in kept if r["kind"] != "free"], copies


def assess(day: date, recs: list, cfg, now: datetime) -> dict:
    """A workday as the calendar stands: its taken time, the blocks on it, the blocks the target still needs (the longest
    free time first, inside working hours and after now), the fragments too short to hold one, and the shortfall."""
    opens, closes = slot.clock(day, cfg.start, cfg.zone), slot.clock(day, cfg.end, cfg.zone)
    inside = [(max(r["start"], opens), min(r["end"], closes), r) for r in recs if r["start"] < closes and r["end"] > opens]
    taken = union([(a, b) for a, b, r in inside if r["kind"] != "block"])
    blocks = minus([(a, b) for a, b, r in inside if r["kind"] == "block"], taken)
    begin = min(max(opens, now), closes) if day == now.date() else opens
    free = minus([(begin, closes)], taken + blocks)
    need, place = cfg.target - total(blocks), []
    for a, b in sorted(free, key=lambda g: (-mins(g), g[0])):
        if need <= 0 or mins((a, b)) < cfg.least:
            break
        size = min(mins((a, b)), max(need, cfg.least))  # a remainder shorter than a block is placed as one
        place.append((a, a + timedelta(minutes=size)))
        need -= size
    protected = total(blocks) + sum(mins(p) for p in place)
    return {"opens": opens, "closes": closes, "taken": taken, "blocks": blocks, "place": sorted(place), "protected": protected,
            "off": not minus([(opens, closes)], [(a, b) for a, b, r in inside if r["kind"] == "own"]),
            "short": max(0, cfg.target - protected), "longest": max((mins(s) for s in union(blocks + place)), default=0),
            "fragments": [g for g in minus(free, place) if mins(g) < cfg.least]}


def kin(r) -> tuple:
    """What makes two meetings occurrences of one: their series, or one title with the same people."""
    return ("series", r["series"]) if r["series"] else ("title", r["title"].casefold(), tuple(r["people"]))


def movable(r, res) -> bool:
    """A meeting a trade may move or skip: no one on it whose timing binds, inside the day's working hours, not all day and
    not moved already. The principal's own time is never one."""
    return (r["kind"] == "meeting" and not r["whole"] and not r["binds"] and not r.get("moved")
            and res["opens"] <= r["start"] and r["end"] <= res["closes"])


def search(cfg, now, days, state, results, read, config, window) -> dict:
    """Up to TRADES changes for each short day after today, the best first, each made before the next is sought: a meeting
    moved beside what is already there, to a time on a workday after today where it takes no block, if slot_check.py does
    not refuse that time; or one the principal is optional on skipped. The state holds the blocks the plan proposes, so no
    trade lands on one. Never a meeting with someone whose timing binds, the principal's own time, a day under way, a
    meeting moved twice, or one moved into a week where it meets again (two standups on one morning). A trade counts when
    it recovers a block's worth of the shortfall, or all that is left of it, or gives the day its first long block. Best:
    the most recovered; then one that gives the day its first long block; then the lightest: a skip, a move on the same
    day, the fewest minutes asked of the fewest people; then the longest block; then the nearest day, a later one before an
    earlier one as near, since a meeting put off asks less of its people than one brought forward; then the earliest."""
    found, gone, added, today = {d: [] for d in days}, set(), [], now.date()

    def score(d, d2, r, s=None, e=None):
        moved = dict(r, start=s, end=e, moved=True) if s else None
        rest = [x for x in state[d] if x is not r]
        after = assess(d, rest + ([moved] if moved and d2 == d else []), cfg, now)
        there = assess(d2, state[d2] + [moved], cfg, now) if moved and d2 != d else None
        gain, before = results[d]["short"] - after["short"], results[d]
        if there and there["short"] > results[d2]["short"]:
            return None
        reaches = after["longest"] >= cfg.long > before["longest"]
        if (gain > 0 and gain >= min(cfg.least, before["short"])) or (gain >= 0 and reaches):
            return gain, int(reaches), after["longest"] - before["longest"]
        return None

    def meets(r, d2) -> bool:
        """Whether another occurrence of r's meeting is in d2's week."""
        week = tuple(d2.isocalendar())[:2]
        return any(x is not r and x["kind"] == "meeting" and kin(x) == kin(r)
                   for d3 in days if tuple(d3.isocalendar())[:2] == week for x in state[d3])

    def spots(r, d2):
        """Times on d2 for r beside what is there, taking no block, placed or planned."""
        res, length = results[d2], r["end"] - r["start"]
        busy = union([(max(x["start"], res["opens"]), min(x["end"], res["closes"])) for x in state[d2] if x is not r and
                      x["kind"] != "block" and x["start"] < res["closes"] and x["end"] > res["opens"]] + res["blocks"] + res["place"])
        for s in sorted({res["opens"], res["closes"] - length} | {b for _, b in busy} | {a - length for a, _ in busy}):
            if res["opens"] <= s and s + length <= res["closes"] and s != r["start"] and not any(a < s + length and b > s for a, b in busy):
                yield s, s + length

    def checks(r, s, e) -> list:
        """slot_check.py's checks of r at s-e, on the calendar as the trades so far and the planned blocks leave it."""
        planned = [(x["start"], x["end"]) for d in days for x in state[d] if x.get("planned")] + [p for d in days for p in results[d]["place"]]
        events = [x for i, x in enumerate(read["events"]) if i not in gone and i not in r["entries"]] + added + [
            {"start": a.isoformat(), "end": b.isoformat(), "summary": cfg.title} for a, b in planned]
        ask = SimpleNamespace(start=s.isoformat(), end=e.isoformat(), attendee=[p for p in r["people"] if "@" in p], requester=None,
                              deadline=None, in_person=False, travel_before=0, travel_after=0, today=today.isoformat())
        return slot.judge(ask, config, {"window": window, "events": events})["checks"]

    def vetted(r, s, e, inside: bool):
        """(verdict, notes) for r's new time, or None when slot_check.py refuses it. Moved inside its own day, r adds
        nothing to that day, so a check of the day's whole (deep work, meeting load) that refuses r where it stands now
        as well is the day's, not the move's: it stays as a note. A check of the time itself binds as for any new time."""
        said = checks(r, s, e)
        refused = {c["check"] for c in said if c["level"] == "REFUSE"}
        excused = refused & {"deep work", "meeting load"} if inside and refused else set()
        excused &= {c["check"] for c in checks(r, r["start"], r["end"]) if c["level"] == "REFUSE"} if excused else set()
        if refused - excused:
            return None
        return ("REVIEW" if excused or any(c["level"] == "REVIEW" for c in said) else "OK",
                [f"{c['check']}: {c['detail']}" + (" (so it is where the meeting stands now)" if c["check"] in excused else "")
                 for c in said if c["level"] != "OK"])

    while True:
        options = []
        for d in (d for d in days if d > today and results[d]["short"] and not results[d]["off"] and len(found[d]) < TRADES):
            for r in (r for r in state[d] if movable(r, results[d])):
                scored = score(d, d, r) if r["optional"] else None
                options += [((*scored[:2], 2, 0, scored[2], 0, 0, 0, -r["start"].timestamp()), d, d, r, None, None)] if scored else []
                asked = -mins((r["start"], r["end"])) * (1 + len(r["people"]))  # the minutes a move asks, of everyone on it
                for d2 in (d2 for d2 in days if d2 > today and not results[d2]["off"] and (d2 == d or not meets(r, d2))):
                    for s, e in spots(r, d2):
                        scored = score(d, d2, r, s, e)
                        options += [((*scored[:2], int(d2 == d), asked, scored[2], -abs((d2 - d).days), int(d2 > d), -s.timestamp(),
                                      -r["start"].timestamp()), d, d2, r, s, e)] if scored else []
        chosen = verdict = None
        for option in sorted(options, key=lambda o: o[0], reverse=True):
            verdict = vetted(option[3], option[4], option[5], option[1] == option[2]) if option[4] else ("", [])
            if verdict:
                chosen = option
                break
        if not chosen:
            return found
        key, d, d2, r, s, e = chosen
        trade = {"kind": "move" if s else "skip", "title": r["title"], "from": {"start": r["start"].isoformat(), "end": r["end"].isoformat()},
                 "gain_minutes": key[0], "people": r["people"], "organizer": r["organizer"], "series": bool(r["series"])}
        if s:
            near = [x for x in state[d2] if x is not r and x["end"] == s] + [x for x in state[d2] if x is not r and x["start"] == e]
            planned = any(b == s or a == e for a, b in results[d2]["blocks"] + results[d2]["place"])
            trade.update(to={"start": s.isoformat(), "end": e.isoformat()}, beside=near[0]["title"] if near else cfg.title if planned else "",
                         slot_check=verdict[0], notes=verdict[1])
            added.append({"start": s.isoformat(), "end": e.isoformat(), "summary": r["title"], "attendees": list(r["people"])})
        state[d] = [x for x in state[d] if x is not r]
        state[d2] = state[d2] + [dict(r, start=s, end=e, moved=True)] if s else state[d2]
        gone.update(r["entries"])
        results[d], results[d2] = assess(d, state[d], cfg, now), assess(d2, state[d2], cfg, now)
        found[d].append(trade)


def causes(cfg, now, short_days, state, results) -> list:
    """A meeting that recurs on two or more of the recurring short days (one series, or one title with the same people),
    with the minutes its occurrences there hold back: what a change to it would recover."""
    groups = {}
    for d in short_days:
        for r in (r for r in state[d] if r["kind"] == "meeting" and not r["whole"]):
            groups.setdefault(kin(r), {}).setdefault(d, []).append(r)
    found = []  # occurrences on two days or more: one event over several days, or two on one day, is no recurring meeting
    for by_day in (g for g in groups.values() if len(g) > 1 and len({id(r) for held in g.values() for r in held}) > 1):
        gain = sum(results[d]["short"] - assess(d, [x for x in state[d] if all(x is not y for y in held)], cfg, now)["short"]
                   for d, held in by_day.items())
        one = next(iter(by_day.values()))[0]
        found += [{"title": one["title"], "start": slot.hm(one["start"]), "end": slot.hm(one["end"]), "series": bool(one["series"]),
                   "days": sorted(d.isoformat() for d in by_day), "gain_minutes": gain}] if gain > 0 else []
    return sorted(found, key=lambda c: (-c["gain_minutes"], c["title"]))


def judge(args, config: dict, read: dict) -> dict:
    cfg = settings(config)
    try:  # the moment on the minute, as the slot check reads every time: a block starts on one
        now = slot.moment(args.now, cfg.zone) if args.now else datetime.now(cfg.zone).replace(second=0, microsecond=0)
        first = date.fromisoformat(args.start) if args.start else None
    except (ValueError, SystemExit):
        now = None
    if not now:
        stop("--now is written YYYY-MM-DDTHH:MM and --from YYYY-MM-DD")
    first = first or now.date()
    if first < now.date() or not 1 <= args.days <= 31:
        stop(f"the plan covers today or later, for 1 to 31 days: --from {first} and --days {args.days} do not")
    last = first + timedelta(days=args.days - 1)
    try:
        covered = [date.fromisoformat(str(read["window"][key])[:10]) for key in ("from", "through")]
    except (TypeError, KeyError, ValueError):
        stop('the calendar read must say which days it covers: {"window": {"from": ..., "through": ...}, "events": [...]}')
    if covered[0] > first or covered[1] < last:
        stop(f"the calendar read does not cover {first} through {last} (it covers {covered[0]} through {covered[1]}); "
             "read the calendars for those days first")
    listed = read.get("calendars")
    if listed == []:
        stop("the calendar read lists no calendars, so nothing in it was read: list each calendar the principal schedules from")
    if listed is not None and (not isinstance(listed, list) or not all(isinstance(c, dict) and c.get("id") for c in listed)):
        stop('the calendar read\'s "calendars" must list each calendar as {"id": ..., "read": true}, or "read": false with its "error"')
    unread = [c for c in listed or [] if c.get("read") is not True]
    if unread:
        stop("; ".join(f"calendar {c['id']} was not read ({str(c.get('error') or 'no reason given').strip()})" for c in unread)
             + ": its busy time is unknown, not free; read it, then plan")
    recs, copies = records(read, cfg)
    days = [first + timedelta(days=n) for n in range(args.days) if (first + timedelta(days=n)).weekday() in cfg.days]
    state = {d: [r for r in recs if r["start"] < datetime.combine(d + timedelta(days=1), time.min, cfg.zone)
                 and r["end"] > datetime.combine(d, time.min, cfg.zone)] for d in days}
    base = {d: assess(d, state[d], cfg, now) for d in days}
    # The trades are sought on the calendar as it will stand with the proposed blocks placed, so none lands on one.
    held = {d: state[d] + [{"start": a, "end": b, "title": cfg.title, "kind": "block", "whole": False, "people": [], "entries": [],
                            "binds": False, "series": "", "planned": True} for a, b in base[d]["place"]] for d in days}
    final = {d: assess(d, held[d], cfg, now) for d in days}
    window = {"from": covered[0].isoformat(), "through": covered[1].isoformat()}  # by its days, as slot_check.py compares it
    trades = search(cfg, now, days, held, final, read, config, window)

    # Recurring: more short workdays in a week than its exceptions allow, or one weekday short in two weeks. A day already
    # under way says nothing of the pattern.
    counted = [d for d in days if base[d]["short"] and not base[d]["off"] and not (d == now.date() and now > base[d]["opens"])]
    weeks, weekdays, recurring, flagged = {}, {}, [], set()
    for d in counted:
        weeks.setdefault(tuple(d.isocalendar())[:2], []).append(d)
        weekdays.setdefault(d.weekday(), []).append(d)
    for short in (s for s in weeks.values() if len(s) > cfg.exceptions):
        monday = short[0] - timedelta(days=short[0].weekday())
        workdays = [d for d in days if monday <= d < monday + timedelta(days=7) and not base[d]["off"]]
        recurring.append({"days": [d.isoformat() for d in short], "why": f"short on {len(short)} of {len(workdays)} workdays in the "
                          f"week of {monday} ({', '.join(d.strftime('%a') for d in short)})"})
        flagged |= set(short)
    for short in (s for s in weekdays.values() if len({tuple(d.isocalendar())[:2] for d in s}) > 1 and not set(s) <= flagged):
        recurring.append({"days": [d.isoformat() for d in short], "why": f"short on {short[0].strftime('%A')} in "
                          f"{len(short)} weeks ({', '.join(d.isoformat() for d in short)})"})
        flagged |= set(short)

    result = {"from": first.isoformat(), "through": last.isoformat(), "now": now.isoformat(timespec="minutes"),
              "target_minutes": cfg.target, "title": cfg.title, "min_block_minutes": cfg.least, "working_hours": [cfg.start, cfg.end],
              "calendars": {"listed": listed is not None, "read": sorted({str(c["id"]) for c in listed} if listed is not None
                                                                         else {r for x in recs for r in x["calendars"] if r})},
              "copies": copies, "recurring": recurring, "causes": causes(cfg, now, sorted(flagged), state, base), "days": []}
    for d in days:
        res = base[d]
        own = [r for r in state[d] if r["kind"] == "own"]
        off = max(own, key=lambda r: min(r["end"], res["closes"]) - max(r["start"], res["opens"]))["title"] if res["off"] else ""
        placed = []
        for r in (r for r in state[d] if r["kind"] == "block"):
            span = [(max(r["start"], res["opens"]), min(r["end"], res["closes"]))]
            placed.append({"start": r["start"].isoformat(), "end": r["end"].isoformat(), "title": r["title"],
                           "minutes": total(minus(span, res["taken"])), "outside_minutes": mins((r["start"], r["end"])) - total(span),
                           "under": [x["title"] for x in state[d] if x["kind"] in (
                               "own", "meeting") and max(x["start"], r["start"], res["opens"]) < min(x["end"], r["end"], res["closes"])]})
        result["days"].append({
            "date": d.isoformat(), "status": "off" if off else "met" if not res["short"] else "recurring" if d in flagged else "exception",
            "off": off, "working_minutes": mins((res["opens"], res["closes"])), "taken_minutes": total(res["taken"]),
            "protected_minutes": res["protected"], "placed_minutes": total(res["blocks"]), "longest_block_minutes": res["longest"],
            "fragments": [] if off else [{"start": slot.hm(a), "end": slot.hm(b), "minutes": mins((a, b))} for a, b in res["fragments"]],
            "shortfall_minutes": 0 if off else res["short"], "after_trades_minutes": 0 if off else final[d]["short"], "placed": placed,
            "place": [] if off else [{"start": a.isoformat(), "end": b.isoformat(), "title": cfg.title} for a, b in res["place"]],
            "trades": trades[d], "no_trade": "" if off or not res["short"] or trades[d] else "a day under way takes no trade"
            if d <= now.date() else "no move or skip recovers time here without taking a block or failing the slot check"
            if any(movable(r, res) for r in state[d]) else "every meeting here is with someone whose timing binds, or is the principal's own time"
            if all(r["binds"] for r in state[d] if r["kind"] == "meeting") else
            "every meeting here binds, runs past the working day or lasts all day, or is the principal's own time"})
    result["short_days"] = sum(1 for day in result["days"] if day["shortfall_minutes"])
    return result


def report(result: dict) -> list:
    """The plan as text: what it covers, the calendars read, a recurring shortfall first, then each workday."""
    def named(iso: str) -> str:
        return date.fromisoformat(iso[:10]).strftime("%a %Y-%m-%d")
    cals, copies = result["calendars"], result["copies"]
    lines = [f'execution time {named(result["from"])} through {named(result["through"])}: {result["target_minutes"]} min each workday '
             f'as "{result["title"]}", in blocks of {result["min_block_minutes"]} min or more inside {"-".join(result["working_hours"])}',
             "calendars: " + (f"{len(cals['read'])} read" if cals["listed"] else f"not listed in the read; its entries name {len(cals['read'])}")
             + (f" ({', '.join(cals['read'])})" if cals["read"] else "")
             + ("; 1 entry counted once as a copy of another" if copies == 1 else f"; {copies} entries counted once as copies of others"
                if copies else "")]
    lines += [f"RECURRING {r['why']}: bring it to the principal now, before more meetings fill the week" for r in result["recurring"]]
    lines += [f"  CAUSE   \"{c['title']}\" at {c['start']}-{c['end']} on {', '.join(named(d)[:3] for d in c['days'])}: without it those "
              f"days recover {c['gain_minutes']} min; a change to it is the principal's decision, previewed occurrence by occurrence"
              for c in result["causes"]]
    for d in result["days"]:
        if d["off"]:
            lines.append(f"{named(d['date'])}: OFF: \"{d['off']}\" holds the working day")
            continue
        count = len(d["fragments"])
        pieces = "no fragments" if not count else f"{count} fragment{'s' * (count != 1)} ({sum(f['minutes'] for f in d['fragments'])} min)"
        lines.append(f"{named(d['date'])}: " + (f"SHORT {d['shortfall_minutes']} min ({d['status']})" if d["shortfall_minutes"] else "MET")
                     + f": protected {d['protected_minutes']} of {result['target_minutes']}, longest block {d['longest_block_minutes']}, "
                     + f"{pieces}, taken {d['taken_minutes']} of {d['working_minutes']}"
                     + (f"; after the trades {d['after_trades_minutes']}" if d["trades"] else ""))
        for p in d["placed"]:
            whole = mins((datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"])))
            lines.append(f"  PLACED  {p['start'][11:16]}-{p['end'][11:16]} \"{p['title']}\"" + (
                f", counts {p['minutes']} of its {whole} min" + "".join(f'; under "{u}"' for u in p["under"])
                + (f"; {p['outside_minutes']} min outside working hours" if p["outside_minutes"] else "") if p["minutes"] < whole else ""))
        lines += [f"  PLACE   {p['start'][11:16]}-{p['end'][11:16]} \"{p['title']}\"" for p in d["place"]]
        for t in d["trades"]:
            what = f"\"{t['title']}\"" + (" (one occurrence of a series)" if t["series"] else "")
            ask = f"; {t['organizer']} organizes it" if t["organizer"] else ""
            if t["kind"] == "skip":
                lines.append(f"  TRADE   skip {what} {t['from']['start'][11:16]}-{t['from']['end'][11:16]}, where the principal is "
                             f"optional: +{t['gain_minutes']} min{ask}")
                continue
            start, end = datetime.fromisoformat(t["to"]["start"]), datetime.fromisoformat(t["to"]["end"])
            where = (f"beside \"{t['beside']}\"" if t["beside"] else "at the start of the working day"
                     if t["to"]["start"][11:16] == result["working_hours"][0] else "at the end of the working day")
            checked = t["slot_check"] + (": " + ", ".join(n.split(":")[0] for n in t["notes"]) if t["notes"] else "")
            lines.append(f"  TRADE   move {what} from {t['from']['start'][11:16]}-{t['from']['end'][11:16]} to {start:%a %Y-%m-%d} "
                         f"{start:%H:%M}-{end:%H:%M}, {where}: +{t['gain_minutes']} min (slot check {checked}){ask}")
        lines += [f"  TRADE   none: {d['no_trade']}"] if d["no_trade"] else []
    short = [d for d in result["days"] if d["shortfall_minutes"]]
    workdays = [d for d in result["days"] if not d["off"]]
    blocks, trades = sum(len(d["place"]) for d in workdays), sum(len(d["trades"]) for d in workdays)
    lines.append(f"in all: {len(workdays) - len(short)} of {len(workdays)} workdays met, {len(short)} short by "
                 f"{sum(d['shortfall_minutes'] for d in short)} min (after the trades {sum(d['after_trades_minutes'] for d in short)}); "
                 f"{blocks} block{'s' * (blocks != 1)} to place, {trades} trade{'s' * (trades != 1)} for approval")
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", required=True, type=Path, help="the saved calendar read, with its window and calendars")
    parser.add_argument("--from", dest="start", help="the first day to plan, YYYY-MM-DD; defaults to today")
    parser.add_argument("--days", type=int, default=7, help="how many days to plan, the first included (1 to 31)")
    parser.add_argument("--now", help="YYYY-MM-DDTHH:MM; defaults to now in the principal's zone")
    parser.add_argument("--config", type=Path, default=Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the principal's preferences cannot be read ({exc}); no preferences, no plan")
    try:
        read = json.loads(args.events.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the calendar read cannot be read ({exc})")
    result = judge(args, config if isinstance(config, dict) else {}, read if isinstance(read, dict) else {})
    print(json.dumps(result, indent=2) if args.json else "\n".join(report(result)))
    return 1 if result["short_days"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  a read it cannot make sense of was not shown enough: never 0 or 1
        print(f"execution_time: this calendar read could not be planned ({exc!r})", file=sys.stderr)
        sys.exit(2)
