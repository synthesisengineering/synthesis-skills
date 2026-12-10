"""Compare a reserved leg with a route reading and the time the next commitment needs."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone


MINUTES = r"(?<![\w.:-])(\d{1,4})(?:\s*(?:[-–—]|to)\s*(\d{1,4}))?\s*min(?:ute)?s?\b"
DOOR = r"door[ -]to[ -]door"
COMPONENT = re.compile(MINUTES, re.I)
HOURS = r"(?<![\w.:-])(\d{1,3})\s*(?:hours?|hrs?|h)\b"
DURATION = rf"(?:{HOURS}\s*(?:(?:and\s+)?{MINUTES})?|{MINUTES})"
TOTAL = re.compile(rf"(?P<before>{DURATION})[\s,()-]*{DOOR}\b|\b{DOOR}[\s:=(]*(?P<after>{DURATION})", re.I)
SETUP = re.compile(r"(?im)^\s*setup(?: time)?(?: required)?\s*:[ \t]*([^\n]*)")


def stated_minutes(route):
    """Use the slower explicit total. Add disjoint components only when they are marked as such."""
    totals = []
    for match in TOTAL.finditer(route):
        amount = match["before"] or match["after"]
        hours = re.search(HOURS, amount, re.I)
        minutes = COMPONENT.search(amount)
        totals.append((60 * int(hours[1]) if hours else 0) + (max(int(n) for n in minutes.groups() if n) if minutes else 0))
    if totals:
        return max(totals)
    parts = re.search(r"\bcomponents:\s*(.+?)(?:;|$)", route, re.I)
    if parts or "+" in route:
        components = [list(COMPONENT.finditer(part)) for part in (parts[1] if parts else route).split("+")]
        if all(len(matches) == 1 for matches in components):
            return sum(max(int(v) for v in matches[0].groups() if v) for matches in components)
    return None


def route_reading(route, evidence, departure, place, now):
    """An explicit total in a saved route remains usable. A dated reading also has to match this trip."""
    stated = stated_minutes(route)
    if evidence is None:
        if stated == 0 or (stated is None and (COMPONENT.search(route) or "components:" in route.lower())):
            return None, "give a positive door-to-door total or label disjoint travel components joined by +"
        return stated, ""
    if not isinstance(evidence, dict):
        return None, "the route reading is incomplete; obtain a current door-to-door estimate"
    duration = evidence.get("minutes")
    bounds = duration if isinstance(duration, list) else [duration]
    if (len(bounds) not in (1, 2) or any(type(n) is not int or n <= 0 for n in bounds)
            or bounds != sorted(bounds) or not all(isinstance(evidence.get(k), str) and evidence[k].strip()
                                                  for k in ("mode", "source", "route", "place"))):
        return None, "the route reading needs positive minutes or an ordered range, mode, source, route and place"
    try:
        checked, until, planned = [datetime.fromisoformat(evidence[k].replace("Z", "+00:00"))
                                   for k in ("checked_at", "valid_until", "departure")]
        if any(t.tzinfo is None for t in (checked, until, planned)):
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError):
        return None, "give the route reading's checked_at, valid_until and departure with their UTC offsets"
    try:
        shift(departure, bounds[-1])
        shift(departure, -bounds[-1])
    except (OverflowError, ValueError):
        return None, "the route duration lies outside the supported calendar dates"
    if (not checked <= now <= until or planned.timestamp() != departure.timestamp() or evidence["route"].strip() != route.strip()
            or evidence["place"].strip().casefold() != place.strip().casefold() or evidence.get("disrupted", False) is not False):
        return None, "refresh the route reading for the current departure, place, route and service conditions"
    return max(bounds[-1], stated or 0), ""


def shift(moment, minutes):
    """Elapsed minutes across a clock change, displayed in the calendar's zone."""
    return (moment.astimezone(timezone.utc) + timedelta(minutes=minutes)).astimezone(moment.tzinfo)


def clock(at, reference):
    return at.strftime("%H:%M" if at.date() == reference.date() else "%Y-%m-%d %H:%M")


def describe(minutes, evidence, issue):
    if issue:
        return {"status": "needs a new reading"}
    if evidence:
        return {"status": "dated estimate", "minutes": minutes,
                **{k: evidence[k] for k in ("source", "mode", "checked_at", "valid_until")}}
    if minutes is not None:
        return {"status": "stated estimate, freshness unverified", "minutes": minutes}
    return {"status": "duration unverified"}


def reserved_issue(side, departure, arrival, minutes, due):
    reserved = int((arrival.timestamp() - departure.timestamp()) // 60)
    if minutes is not None and minutes > reserved:
        latest = clock(shift(due, -minutes), due)
        return (f"the {side} trip reserves {reserved} minutes for {minutes} minutes door to door "
                f"({minutes - reserved} minutes short); leave by {latest} to arrive by {clock(due, departure)}")
    return ""


def setup_minutes(entry):
    """Return the minutes and whether the booking declared them. A malformed label has no usable duration."""
    raw = str(entry.get("description") or "")
    text = html.unescape(re.sub(r"<[^<>]*>", "", re.sub(r"(?i)<br\s*/?>|</(?:p|div)>", "\n", raw)))
    labels = SETUP.findall(text)
    if not labels:
        return 0, False
    matches = [COMPONENT.match(label.strip()) for label in labels]
    if any(m is None for m in matches):
        return None, True
    return max(int(n) for m in matches for n in m.groups() if n), True


def setup_issues(departure, arrival, minutes, bookings, *, overlaps_already_checked=False):
    """Use the reserved return or the slower route, then reserve setup once, immediately before each booking."""
    allowance = max(minutes or 0, (arrival.timestamp() - departure.timestamp()) / 60)
    ready = shift(departure, allowance)
    issues = []
    for start, title, entry in bookings:
        setup, stated = setup_minutes(entry)
        if setup is None:
            if start.date() in (departure.date(), ready.date()):
                issues.append((start, f'give the setup time for "{title}" in whole minutes before checking the return'))
        elif allowance > 0 and not stated and ready.timestamp() == start.timestamp():
            issues.append((start, f'the return leaves no setup time before "{title}" at {clock(start, departure)}; '
                           'record the setup it needs or confirm that zero minutes is enough'))
        elif (setup or not overlaps_already_checked) and ready.timestamp() > shift(start, -setup).timestamp():
            gap = int((start.timestamp() - ready.timestamp()) // 60)
            latest = clock(shift(start, -setup - allowance), start)
            available = f"the return leaves {gap} minutes before it" if gap >= 0 else f"the return arrives {-gap} minutes after it starts"
            appointment = f'"{title}" at {clock(start, departure)}'
            issue = f"{appointment} needs {setup} minutes of setup" if setup else f"the return overlaps {appointment}"
            issues.append((start, f"{issue}; {available}; leave by {latest} to keep the planned allowance"))
    return list(dict.fromkeys(issues))
