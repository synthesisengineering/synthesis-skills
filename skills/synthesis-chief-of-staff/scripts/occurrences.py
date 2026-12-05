#!/usr/bin/env python3
"""The forward inventory: every occurrence on the principal's chosen calendars, known by its provider occurrence id.

The principal asked on 2026-11-30, through the operations seat (R13, requirements 1 and 11), that the chief of staff
reconcile the chosen calendars at each invitation, amendment, day-start, day-close and weekly review: their time zones
and each occurrence's organizer, attendees, response, agenda, files, location and conflicts. A moved, recurring or
duplicate-looking event is linked by its provider's ids and never by its title; a person, a reserved room and a private
busy mirror are told apart; an unanswered invitation is conditional; declines and cancellations are recorded so they
stop generating work. A change to one occurrence is planned with its organizer, audience and effect, and is complete
only when the calendar shows it and each person whose consent it needs has given it. The inventory is an append-only
journal in the workspace's own records, one file per machine, and this script writes nothing else.

    occurrences.py reconcile --store DIR --read READ.json [--read ...] --trigger TRIGGER [--config PREFS]
        [--now YYYY-MM-DDTHH:MM] [--by SEAT] [--json]
    occurrences.py show --store DIR [--from YYYY-MM-DD] [--through YYYY-MM-DD] [common options]
    occurrences.py attend --store DIR --key KEY --mode remote|in-person --source TEXT --said-by WHO [common options]
    occurrences.py change --store DIR (--key KEY | --title TITLE --day YYYY-MM-DD) --start TIME --end TIME [--why TEXT]
    occurrences.py confirm --store DIR --change ID --who EMAIL --evidence TEXT [common options]

A read is the day-start's calendar read (meeting_briefs.py), each event with its `calendar` where the read lists more
than one. TRIGGER is invitation, amendment, day-start, day-close, weekly-review or sweep; only the last four read whole
windows, so only they say an occurrence is gone. reconcile prints NEW, MOVED, AMENDED, ANSWERED, DECLINED, CANCELLED,
GONE and RETURNED lines, each mirror, each look-alike, each open change request and a GAP for a calendar not read;
show prints the inventory. Exit 0; 2 for a calendar not read (the report still prints) or a refusal, said in one line.
The journals' format and their fold live here too: readiness.py and lead_times.py read them through this module.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import socket
import sys
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parent))
import slot_check as slot  # noqa: E402  the same availability title policy as the travel check
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "synthesis-daily-rituals" / "scripts"))
import meeting_briefs as briefs  # noqa: E402  the calendar read, read as the day-start's briefs read it

NAME = "occurrences"  # the word a refusal starts with; a script that reads the journals through this module sets its own
TRIGGERS = ("invitation", "amendment", "day-start", "day-close", "weekly-review", "sweep")
WHOLE = ("day-start", "day-close", "weekly-review", "sweep")  # an invitation or amendment read names only its own events
MODES = ("remote", "in-person")
SEATS = ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID")  # as the runtime names a session
ATTENDANCE = {"brief": "planned", "unclear": "conditional", "declined": "declined", "holds": "hold", "not_meetings": "own"}
MEETINGS = ("planned", "conditional", "declined")
FIELDS = {"start": "time", "end": "time", "all_day": "time", "title": "title", "organizer": "organizer", "people": "people",
          "rooms": "rooms", "agenda": "agenda", "files": "files", "location": "location", "conference": "conference"}
RANK = ("cancelled", "returned", "declined", "moved", "amended", "answered")  # one word for a run's changes to one occurrence
MISSING = ("no longer in a read of its days: moved past the read, deleted, or the principal taken off it; look it up by its id "
           "before its work is moved or dropped")  # absence from a window proves no cancellation
EPOCH = datetime(1970, 1, 1)
OPEN = ("requested", "applied", "differs")  # a change request the calendar may still settle


def stop(message: str):
    raise SystemExit(f"{NAME}: {message}")


def borrowed(call, *args):
    """A call into meeting_briefs.py, its refusal said as this script's own."""
    try:
        return call(*args)
    except SystemExit as exc:
        if isinstance(exc.code, str):
            stop(exc.code.split(": ", 1)[-1])
        raise


# ---- the journals: one append-only file per machine, read whole, appended under a lock -------------------------------

def host() -> str:
    """This machine's file in each journal: SYNTHESIS_HOST, or its host name folded to what a file name holds, with a
    short hash of the name so that two names that fold alike keep two files. A machine appends only to its own, so two
    Macs that sync a workspace's records through git never write one file."""
    name = os.environ.get("SYNTHESIS_HOST") or socket.gethostname()
    folded = re.sub(r"[^A-Za-z0-9._-]", "-", name[:-6] if name.endswith(".local") else name)[:60] or "unnamed"
    return f"{folded}-{hashlib.sha256(name.encode('utf-8')).hexdigest()[:8]}"


def seat(given: str = "") -> str:
    """Who writes: --by, else the harness's session as the runtime reads it, else unknown."""
    return given or next((os.environ[k] for k in SEATS if os.environ.get(k)), "unknown")


def entries(store: Path, journal: str, upto=None) -> list:
    """Every entry of one journal, from every machine's file, in the order they were made: by time, then file, then
    line; with `upto`, those made before it (a past day judged by what was known by its end). A last line still being
    written (no newline yet) is left for the next read; any other line that is no entry stops the read, since nothing is
    judged on a journal that cannot be read whole."""
    found = []
    for path in sorted((store / journal).glob("*.jsonl")):
        try:
            rows = path.read_text(encoding="utf-8").split("\n")[:-1]
        except (OSError, UnicodeDecodeError) as exc:
            stop(f"{path} cannot be read ({exc}); nothing is judged on a journal that cannot be read whole")
        for n, row in enumerate(rows, 1):
            try:
                entry = json.loads(row)
                made = datetime.fromisoformat(entry["at"])
                if made.tzinfo is None:
                    raise ValueError("a time with no offset")
                found.append((made, path.name, n, entry))
            except (ValueError, KeyError, TypeError):
                stop(f"{path}:{n} is no journal entry: look at it; nothing is judged on a journal that cannot be read whole")
    return [f[3] for f in sorted(found, key=lambda f: f[:3]) if upto is None or f[0] < upto]


@contextmanager
def held(store: Path, journal: str):
    """This machine's file of one journal, locked for one read, compare and append: a second seat waits, then reads
    what the first wrote, so a retry writes nothing twice. Yields the function that appends."""
    path = store / journal / f"{host()}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            stop(f"{path} ends in an interrupted line; it is left as found for you to look at")

        def append(new: list) -> None:
            data = "".join(json.dumps(e, sort_keys=True, separators=(",", ":")) + "\n" for e in new).encode("utf-8")
            if data and os.write(fd, data) != len(data):
                stop(f"the append to {path} did not complete; look at its last line before anything else is written")
        yield append
    finally:
        os.close(fd)


def records(store: Path, journal: str = "work") -> dict:
    """A journal of records, folded: each record's fields in the order they were set, keyed by its tuple (calendar
    account, occurrence id, artifact, version, prerequisite). A field a person or an agent edited by hand (`edit`)
    keeps its text against any later write but another edit; `claim` and `release` say who holds the record."""
    found = {}
    for e in entries(store, journal):
        key, op = tuple(e.get("key") or ()), e.get("op")
        rec = found.setdefault(key, {"_edited": [], "_claim": None, "_at": e["at"]})
        if op in ("claim", "release"):
            rec["_claim"] = {"by": e["by"], "at": e["at"]} if op == "claim" else None
        for name, value in (e.get("set") or {}).items():
            if name in rec["_edited"] and op != "edit":
                continue  # a hand edit wins over a retry's text
            rec[name] = {**(rec.get(name) or {}), **value} if name in ("sources",) else value
            rec["_edited"] += [name] if op == "edit" and name not in rec["_edited"] else []
        rec["_at"] = e["at"]
    return found


def holder(found: dict, key: tuple, me: str):
    """The seat whose claim keeps `me` from writing a record: one on the record itself, or on the artifact it belongs
    to (its versions and prerequisites go with it); None when no other seat holds either."""
    for whose in (key, key[:3] + ("", "")):
        claim = (found.get(whose) or {}).get("_claim")
        if claim and claim["by"] != me:
            return claim
    return None


# ---- times and the principal ----------------------------------------------------------------------------------------

def preferences(path) -> dict:
    """The principal's preferences: no preferences, no work (synthesis-chief-of-staff, binding rule 1), and no time
    zone, no time: every time here is the principal's."""
    path = Path(path) if path else Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json"
    if not path.is_file():
        stop(f"no preferences at {path}: no preferences, no work (synthesis-chief-of-staff, binding rule 1)")
    try:
        prefs = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the preferences {path} cannot be read ({exc})")
    if not isinstance(prefs, dict) or not str(prefs.get("timezone") or "").strip():
        stop(f"the preferences {path} give no timezone: every time here is the principal's, so nothing is judged without one")
    return prefs


def principal(prefs: dict, given_now=None):
    """(the hold's title, the personal markers, the principal's addresses, the zone, now), as meeting_briefs.py reads them."""
    return borrowed(briefs.principal, prefs, given_now)


def when(text, zone, what: str) -> datetime:
    """A time the caller gives, YYYY-MM-DDTHH:MM in the principal's zone or with an offset (a closing Z read as UTC,
    which Python 3.9 does not read itself), as an aware moment."""
    raw = str(text).strip()
    try:
        found = datetime.fromisoformat(re.sub(r"(\d{2}:\d{2}:\d{2})\.\d+", r"\1", raw[:-1] + "+00:00" if raw.endswith("Z") else raw))
    except ValueError:
        stop(f"{what} reads {text!r}, which is no time this can read: write YYYY-MM-DDTHH:MM")
    return (found.astimezone(zone) if found.tzinfo else found.replace(tzinfo=zone)).replace(second=0, microsecond=0)


def moment(text: str, zone):
    """A stored start or end as a moment to compare: a date stands for its first minute in the principal's zone."""
    found = datetime.fromisoformat(text)
    return found if found.tzinfo else datetime.combine(found.date(), time.min, zone)


def shown(text, zone) -> str:
    found = moment(text, zone).astimezone(zone)
    return found.strftime("%a %Y-%m-%d") + ("" if "T" not in text else found.strftime(" %H:%M"))


# ---- a calendar entry as an occurrence -------------------------------------------------------------------------------

def answer(person: dict) -> str:
    return briefs.ANSWERS.get(re.sub(r"[\s_-]", "", str(person.get("responseStatus") or "")).lower(),
                              f"other:{person.get('responseStatus')}")


def is_room(person: dict) -> bool:
    """A reserved room or other resource, never a person: the provider's resource mark, or a room's address."""
    email = str(person.get("email") or "").lower()
    return person.get("resource") is True or str(person.get("type") or "").lower() in ("resource", "room") or email.endswith(
        "resource.calendar.google.com")


def snapshot(entry: dict, account: str, calendar_zone, ctx: dict) -> dict:
    """One provider entry as the inventory records it: the calendar's own words, nothing inferred past them."""
    zone, addresses = ctx["zone"], ctx["addresses"]
    title = " ".join(str(entry.get("summary") or "(no title)").split())
    start, first = borrowed(briefs.moment, entry.get("start"), zone, title)
    end, last = borrowed(briefs.moment, entry.get("end") or entry.get("start"), zone, title)
    if start is None:
        last = max(first, last - timedelta(days=1))  # a calendar gives an all-day end as the day after its last
    people = entry.get("attendees") or []
    if not isinstance(people, list) or not all(isinstance(p, dict) for p in people):
        stop(f'the attendees of "{title}" are not a list of people: save the read again as the connector gives them')
    me = [p for p in people if briefs.mine(p, addresses)]
    organizer = entry.get("organizer") if isinstance(entry.get("organizer"), dict) else {}
    organizes = briefs.mine(organizer, addresses) or any(p.get("organizer") is True for p in me)
    others = [p for p in people if p not in me and not is_room(p) and (p.get("email") or p.get("displayName"))]
    said = {answer(p) for p in me}
    status = str(entry.get("status") or "confirmed").lower()
    group, why = briefs.classify({"title": title, "cancelled": status == "cancelled", "type": str(entry.get("eventType") or "").lower(),
                                  "others": {str(p.get("email") or p.get("displayName")): 1 for p in others}, "start": start,
                                  "end": end or start, "free": str(entry.get("transparency") or "").lower() == "transparent",
                                  "said": said, "organizer": organizes}, EPOCH.replace(tzinfo=zone), ctx["hold"], ctx["markers"])
    original = entry.get("originalStartTime")
    if original:  # where a moved instance of a series first stood, which the provider keeps through the move
        at_, day = borrowed(briefs.moment, original, zone, title)
        original = (at_ or day).isoformat()
    files = [{"title": str(a.get("title") or ""), "url": str(a.get("fileUrl") or a.get("url") or "")}
             for a in entry.get("attachments") or [] if isinstance(a, dict)]
    files += [{"title": "", "url": link} for link in briefs.links_of(entry.get("description")) if link not in {f["url"] for f in files}]
    given = entry.get("start") if isinstance(entry.get("start"), dict) else {}
    return {"key": f"{account}|{entry['id']}", "account": account, "id": str(entry["id"]),
            "series": entry.get("recurringEventId"), "ical": entry.get("iCalUID"), "original_start": original or None, "title": title, "start": (start or first).isoformat(), "end": (end or last).isoformat(), "all_day": start is None,
            "zone": str(given.get("timeZone") or calendar_zone or zone), "status": status,
            "organizer": {"email": str(organizer.get("email") or "").lower(), "name": str(organizer.get("displayName") or ""),
                          "self": bool(organizes)},
            "people": sorted(({"email": str(p.get("email") or "").lower(), "name": str(p.get("displayName") or p.get("email")),
                               "response": answer(p), "optional": p.get("optional") is True,
                               "organizer": p.get("organizer") is True or str(p.get("email") or "").lower() == str(organizer.get(
                                   "email") or "").lower()} for p in others), key=lambda p: (p["email"], p["name"])),
            "rooms": sorted(({"email": str(p.get("email") or "").lower(), "name": str(p.get("displayName") or p.get("email")),
                              "response": answer(p)} for p in people if p not in me and is_room(p)), key=lambda p: p["email"]),
            "response": briefs.combine(said, organizes), "attendance": "cancelled" if status == "cancelled" else ATTENDANCE[group],
            "why": why, "agenda": briefs.agenda_of(briefs.plain(entry.get("description"))), "files": files,
            "location": entry["location"] if isinstance(entry.get("location"), str) else "",
            "conference": str(entry.get("hangoutLink") or "")}


def load_read(path, ctx: dict) -> dict:
    """One saved calendar read, held to its form: the days it covers, each calendar with whether it was read, and each
    event under the calendar it came from."""
    try:
        read = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"the calendar read {path} cannot be read ({exc}): its meetings are unknown, which is a gap, not a day without meetings")
    calendars, _ = borrowed(briefs.checked, read, [], ctx["addresses"], "the days it names")
    try:
        window = tuple(date.fromisoformat(str(read["window"][k])[:10]) for k in ("from", "through"))
    except (TypeError, KeyError, ValueError):
        stop(f'the calendar read {path} must say which days it covers: {{"window": {{"from": ..., "through": ...}}}}')
    known = {str(c["id"]): c for c in calendars}
    events = []
    for entry in read["events"]:
        account = str(entry.get("calendar") or (next(iter(known)) if len(known) == 1 else ""))
        if not str(entry.get("id") or "").strip():
            stop(f'"{entry.get("summary")}" in {path} has no id: an occurrence with no provider id cannot be tracked')
        if account not in known:
            stop(f'"{entry.get("summary")}" in {path} names no calendar the read lists ({account or "none"}): save each event '
                 "with its `calendar`")
        if known[account].get("read") is not True:
            stop(f'"{entry.get("summary")}" in {path} is on {account}, which the read says it did not read')
        events.append(snapshot(entry, account, known[account].get("timeZone"), ctx))
    return {"window": window, "calendars": calendars, "events": events, "read_at": read.get("read_at")}


# ---- the inventory as it stands ----------------------------------------------------------------------------------------

def fold(store: Path, upto=None) -> dict:
    """The journal folded: each occurrence's latest record with when it was first seen and when its material last
    changed, each calendar's reads, what someone said of the principal's attendance, and each change request, whose
    consents merge person by person so that two machines' entries both stand: a consent confirmed in a reply stands
    against a reconcile that did not know of it, and gives way only to a decline the calendar shows after it."""
    occurrences, reads, said, requests = {}, {}, {}, {}
    for e in entries(store, "occurrences", upto):
        kind = e.get("kind")
        if kind == "occurrence":
            prior = occurrences.get(e["key"]) or {}
            content = e["change"] in ("new", "cancelled", "returned", "gone") or bool(e.get("fields"))  # not the principal's answer alone
            occurrences[e["key"]] = {**e["record"], "first_seen": prior.get("first_seen", e["at"]),
                                     "changed_at": e["at"] if content or not prior else prior["changed_at"],
                                     "changed": e.get("fields", []) if content or not prior else prior["changed"],
                                     "last_change": {"change": e["change"], "at": e["at"]}}
        elif kind == "read":
            reads.setdefault(e["account"], []).append(e)
        elif kind == "attendance":
            said[e["key"]] = e
        elif kind == "request":
            old = requests.get(e["id"], {})
            consent = dict(old.get("consent", {}))
            for k, v in (e.get("consent") or {}).items():
                was = consent.get(k, {})
                replied = was.get("state") == "confirmed" and was.get("evidence") and not v.get("evidence")
                if not replied or (v.get("state") == "declined" and was.get("calendar_answer") != "declined"):
                    consent[k] = {**was, **v}
            merged = {**old, **{k: v for k, v in e.items() if k not in ("v", "kind", "by")}, "consent": consent}
            if merged.get("state") == "applied" and all(c["state"] in ("confirmed", "removed") for c in consent.values()):
                merged["state"] = "confirmed"  # each consent in, whichever machine recorded which; or none needed
            requests[e["id"]] = merged
    return {"occurrences": occurrences, "reads": reads, "said": said, "requests": requests}


def view(store: Path, prefs: dict, zone, state=None) -> dict:
    """The inventory with what follows from the whole set: each occurrence's copies on other calendars, the copy first
    seen (`work_key`, which keys the meeting's work) and the copy that stands for it now (`primary`: the first seen of
    those still read, on a calendar whose last whole read succeeded when one is), the busy block it mirrors, the entries
    it looks like but is not, its conflicts, and what someone said of the principal's attendance. Nothing here is
    attendance proven."""
    state = state or fold(store)
    recs = {k: dict(r) for k, r in state["occurrences"].items()}
    reads = {}
    for acct, rows in state["reads"].items():  # a narrow read (a sweep's two days) never takes back what a wider one reached
        rows = [r for r in rows if r.get("whole", True)]  # an invitation's read names its own events: it covers no days
        if not rows:
            continue
        last = datetime.fromisoformat(rows[-1]["read_at"])
        reach = max((r["window"]["through"] for r in rows if r["read"] and last - datetime.fromisoformat(r["read_at"]) <= timedelta(hours=24)),
                    default=None)
        reads[acct] = {**rows[-1], "reach": reach if rows[-1]["read"] else None}
    titles = slot.mirror_titles(prefs)
    groups = {}
    for r in recs.values():  # an instance read with no original start is known by its own id, which a move keeps
        groups.setdefault(f"{r['ical']}|{r['original_start'] or (r['id'] if r['series'] else '')}" if r["ical"] else r["key"], []).append(r)
    for group, members in list(groups.items()):  # copies stand on different calendars: a second live entry on one is a meeting
        taken = set()
        for m in sorted(members, key=lambda r: (moment(r["first_seen"], zone), r["key"])):
            if m["attendance"] != "gone" and m["account"] in taken:
                members.remove(m)
                groups[m["key"]] = [m]
            taken |= {m["account"]} if m["attendance"] != "gone" else set()
    for group, members in groups.items():
        order = sorted(members, key=lambda r: (moment(r["first_seen"], zone), r["key"]))
        live = [r for r in order if r["attendance"] != "gone"] or order
        current = [r for r in live if (reads.get(r["account"]) or {}).get("read")] or live  # a copy whose calendar failed may be stale
        answers = {r["response"] for r in live}
        if len(live) > 1 and all(r["attendance"] in MEETINGS for r in live):
            together = briefs.combine({a for a in answers if a and a != "both"} | ({"accepted", "declined"} if "both" in answers else set()),
                                      any(r["organizer"]["self"] for r in live))
            for r in live:
                r["attendance"] = {"accepted": "planned", "declined": "declined"}.get(together, "conditional")
                r["why"] = r["why"] if r["attendance"] != "conditional" else briefs.WHY.get(together, r["why"])
        evidence = max((state["said"][r["key"]] for r in members if r["key"] in state["said"]), default=None,
                       key=lambda e: datetime.fromisoformat(e["at"]))
        for r in members:
            r.update(group=group, work_key=order[0]["key"], primary=current[0]["key"], copies=sorted(m["key"] for m in members if m is not r),
                     attended=None, evidence=evidence and {k: evidence[k] for k in ("mode", "source", "said_by")}, mirror_of=None)
            r["travel"] = evidence and evidence["mode"] == "remote" and (
                f"none: the principal attends remotely ({evidence['said_by']}: {evidence['source']})") or None
    mirrors = {k for k, r in recs.items() if r["attendance"] == "own" and not r["people"] and not r["rooms"]
               and r["title"].casefold() in titles}
    for r in (recs[k] for k in sorted(mirrors)):
        found = sorted({x["primary"] for x in recs.values() if x["key"] not in mirrors and x["account"] != r["account"] and (
            x["start"], x["end"]) == (r["start"], r["end"]) and x["attendance"] not in ("cancelled", "gone")})
        r["attendance"], r["mirror_of"] = "mirror", found[0] if len(found) == 1 else None
        r["why"] = (f"a private busy block mirroring {recs[found[0]]['title']} on {recs[found[0]]['account']}" if len(found) == 1 else
                    "a busy block whose original is on no calendar read: the meeting behind it is unknown" if not found else
                    f"a busy block at the time of {len(found)} entries on other calendars: which it mirrors is unknown")
    primaries = [r for r in recs.values() if r["primary"] == r["key"]]
    for r in recs.values():
        span = (moment(r["start"], zone), ends(r, zone))
        r["looks_like"] = sorted(x["key"] for x in primaries if x["group"] != r["group"] and r["attendance"] in MEETINGS
                                 and x["attendance"] in MEETINGS and briefs.norm(x["title"]) == briefs.norm(r["title"])
                                 and (x["start"], x["end"]) == (r["start"], r["end"]))
        r["conflicts"] = sorted(x["key"] for x in primaries if x["group"] != r["group"] and r["attendance"] in MEETINGS[:2]
                                and x["attendance"] in MEETINGS[:2] and not x["all_day"] and not r["all_day"]
                                and moment(x["start"], zone) < span[1] and span[0] < moment(x["end"], zone))
    return {"occurrences": recs, "calendars": reads, "requests": state["requests"]}


def ordered(recs, zone) -> list:
    return sorted(recs, key=lambda r: (moment(r["start"], zone), r["key"]))


def ends(r: dict, zone) -> datetime:
    """When an occurrence is over: its end, or for an all-day one the midnight after its last day."""
    return moment(r["end"], zone) + (timedelta(days=1) if r["all_day"] else timedelta(0))


def days_of(r: dict, zone) -> tuple:
    """The first and last day an occurrence takes, in the principal's zone: a timed one that ends at midnight ends the
    day before."""
    if r["all_day"]:
        return date.fromisoformat(r["start"]), date.fromisoformat(r["end"])
    first = moment(r["start"], zone).astimezone(zone)
    return first.date(), max(first, moment(r["end"], zone).astimezone(zone) - timedelta(minutes=1)).date()


# ---- reconcile: what changed since the inventory last saw each occurrence ---------------------------------------------

def compare(prior, rec: dict):
    """(the one word for what changed, the lines that say it, the fields it touched); (None, [], []) for nothing."""
    if prior is None:
        return "new", [], []
    found, what, fields = set(), [], []
    if (prior["start"], prior["end"], prior["all_day"]) != (rec["start"], rec["end"], rec["all_day"]):
        found.add("moved")
        what.append(f"moved from {prior['start']}")
    if rec["status"] == "cancelled" and prior["status"] != "cancelled":
        found.add("cancelled")
    elif prior["status"] in ("cancelled", "gone") and rec["status"] not in ("cancelled", "gone"):
        found.add("returned")
    if prior["response"] != rec["response"]:
        found.add("declined" if rec["attendance"] == "declined" else "answered")
        what.append(f"the principal's answer: {rec['response']} (was {prior['response']})")
    for name, label in FIELDS.items():
        if label != "time" and prior.get(name) != rec.get(name):
            found.add("amended")
            fields += [label] if label not in fields else []
            if name == "people":
                was, now = ({p["email"]: p["response"] for p in r["people"]} for r in (prior, rec))
                what += [f"people: + {e}" for e in sorted(set(now) - set(was))] + [f"people: - {e}" for e in sorted(set(was) - set(now))]
                what += [f"people: {e} {now[e]} (was {was[e]})" for e in sorted(set(now) & set(was)) if now[e] != was[e]]
            else:
                what.append(f"{label} changed")
    fields = (["time"] if "moved" in found else []) + fields
    return (next((w for w in RANK if w in found), None), what, fields) if found else (None, [], [])


def reconcile(args) -> dict:
    prefs = preferences(args.config)
    hold, markers, addresses, zone, now = principal(prefs, args.now)
    trigger = args.trigger if args.trigger in TRIGGERS else stop(f"--trigger reads {args.trigger!r}: one of {', '.join(TRIGGERS)}")
    ctx = {"zone": zone, "addresses": addresses, "hold": hold, "markers": markers}
    if not args.read:
        stop("no --read: reconcile a saved calendar read")
    reads = [load_read(path, ctx) for path in args.read]
    seen = {rec["key"]: rec for read in reads for rec in read["events"]}
    by, at = seat(args.by), now.isoformat()
    with held(Path(args.store), "occurrences") as append:
        state = fold(Path(args.store))
        new, changes, gaps, gone_now, stamps = [], [], [], set(), {r["fingerprint"] for rows in state["reads"].values() for r in rows}
        for path, read in zip(args.read, reads):
            for cal in read["calendars"]:
                account = str(cal["id"])
                made = when(read["read_at"] or at, zone, "the read's read_at")  # a retry the same day records nothing; a new day's read does
                latest = max((datetime.fromisoformat(r["read_at"]) for r in state["reads"].get(account, [])), default=None)
                if latest and made < latest:
                    stop(f"the read {path} of {account} was made {made:%Y-%m-%d %H:%M}, before the inventory's read of it at "
                         f"{latest.astimezone(zone):%Y-%m-%d %H:%M}: reconciling it would move the inventory back; read the calendar again")
                mine = sorted((r for r in read["events"] if r["account"] == account), key=lambda r: r["key"])
                stamp = hashlib.sha256(json.dumps([account, read["window"][0].isoformat(), read["window"][1].isoformat(), cal.get("read") is True,
                                                   str(cal.get("error") or ""), mine, made.date().isoformat(), trigger in WHOLE],
                                                  sort_keys=True).encode("utf-8")).hexdigest()[:16]
                gaps += [] if cal.get("read") is True else [{"account": account, "why": str(cal.get("error") or cal.get("why") or "").strip()}]
                if stamp not in stamps:  # every read, so that one older than any the inventory took is refused
                    stamps.add(stamp)
                    new.append({"v": 1, "at": at, "by": by, "trigger": trigger, "kind": "read", "account": account, "whole": trigger in WHOLE,
                                "read": cal.get("read") is True, "why": str(cal.get("error") or cal.get("why") or "").strip(),
                                "window": {"from": read["window"][0].isoformat(), "through": read["window"][1].isoformat()},
                                "zone": cal.get("timeZone"), "read_at": made.isoformat(), "fingerprint": stamp})
        for key, rec in sorted(seen.items()):
            change, what, fields = compare(state["occurrences"].get(key), rec)
            if change:
                new.append({"v": 1, "at": at, "by": by, "trigger": trigger, "kind": "occurrence", "key": key, "change": change,
                            "what": what, "fields": fields, "record": rec})
                changes.append({"key": key, "title": rec["title"], "start": rec["start"], "change": change, "what": what})
        for read in reads if trigger in WHOLE else []:  # what a whole read of a calendar no longer holds is gone
            for cal in (c for c in read["calendars"] if c.get("read") is True):
                for key, prior in sorted(state["occurrences"].items()):
                    first = date.fromisoformat(prior["start"][:10])
                    if (prior["account"] == str(cal["id"]) and key not in seen and key not in gone_now
                            and prior["status"] not in ("cancelled", "gone") and read["window"][0] <= first <= read["window"][1]):
                        gone_now.add(key)
                        gone = {k: v for k, v in prior.items() if k not in ("first_seen", "changed_at", "changed", "last_change")}
                        gone.update(status="gone", attendance="gone", why=MISSING)
                        new.append({"v": 1, "at": at, "by": by, "trigger": trigger, "kind": "occurrence", "key": key,
                                    "change": "gone", "what": [MISSING], "fields": ["time"], "record": gone})
                        changes.append({"key": key, "title": prior["title"], "start": prior["start"], "change": "gone", "what": [MISSING]})
        append(new)
        after = fold(Path(args.store))
        updates = [u for u in (settle(request, after, zone, at, by) for request in after["requests"].values()
                               if request["state"] in OPEN) if u]
        append(updates)
    found = view(Path(args.store), prefs, zone)
    open_ = [r for r in state["requests"].values() if r["state"] in OPEN]
    return {"trigger": trigger, "now": at, "calendars": [{"account": str(c["id"]), "read": c.get("read") is True,
                                                           "why": str(c.get("error") or c.get("why") or "").strip(),
                                                           "through": read["window"][1].isoformat() if c.get("read") is True else None,
                                                           "zone": c.get("timeZone")} for read in reads for c in read["calendars"]],
            "changes": changes, "unchanged": len(seen) - len([c for c in changes if c["key"] in seen]),
            "mirrors": [{"key": k, "of": found["occurrences"][k]["mirror_of"]} for k in sorted(seen)
                        if found["occurrences"][k]["attendance"] == "mirror"],
            "looks_alike": sorted({tuple(sorted((k, x))) for k in seen for x in found["occurrences"][k]["looks_like"]}),
            "requests": [request_view(found, r["id"], zone) for r in open_], "gaps": gaps}


# ---- change requests: one occurrence, its organizer, audience and effect, and each consent --------------------------

def domains(addresses: list, recs: dict) -> set:
    found = {a.split("@", 1)[1] for a in addresses if "@" in a and not re.search(r"[*?\[]", a)}
    return found or {r["organizer"]["email"].split("@", 1)[1] for r in recs.values() if r["organizer"]["self"] and "@" in r["organizer"]["email"]}


def settle(request: dict, state: dict, zone, at: str, by: str):
    """A request's state against the calendar as it now stands, as an entry to append (carrying only the consents that
    moved), or None when nothing did. At the new time it is applied, and confirmed once each person now required on the
    occurrence (and an organizer other than the principal) accepted it after the move or confirmed it in a reply, at once
    when no one's consent is needed: an acceptance the first read of the move finds may be from before it, so it counts
    for nothing, and a decline the calendar shows after a reply takes the reply back. Back at the old time it is
    requested again; elsewhere it differs; cancelled, it is superseded; missing from a read of its days, it waits."""
    rec = state["occurrences"].get(request["key"])
    if rec is None or rec["status"] == "gone":
        return None
    consent, verified = {k: dict(v) for k, v in request["consent"].items()}, request.get("verified")
    where = (rec["start"], rec["end"])
    if rec["status"] == "cancelled":
        state_ = "superseded"
    elif where == (request["to"]["start"], request["to"]["end"]):
        first = request["state"] not in ("applied", "confirmed")  # the move is seen now: what came before it counts for nothing
        required = {p["email"]: p for p in rec["people"] if not p["optional"] and p["email"]}
        added = sorted({p["email"] for p in rec["people"]} - set(request["audience_emails"]))
        removed = sorted(set(request["audience_emails"]) - {p["email"] for p in rec["people"]})
        verified = {"time": True, "audience": not added and not removed, "added": added, "removed": removed}
        for email, p in required.items():  # a person the move added is asked too
            consent.setdefault(email, {"name": p["name"], "state": "awaiting", "response": None, "open": True})
        for email, c in consent.items():
            if c["state"] == "confirmed" and c.get("evidence"):  # confirmed in a reply, unless the calendar declines it since
                said = required[email]["response"] if email in required else None
                if said == "declined" and c.get("calendar_answer") != "declined":
                    c.update(state="declined", response=said, open=True)
                continue
            if email not in required and email != request["organizer"]["email"]:
                c["state"] = "removed"  # taken off the occurrence: no longer asked
                continue
            response = required[email]["response"] if email in required else None
            c["open"] = response != "accepted" if first else bool(c.get("open")) or response != "accepted"
            c.update(response=response, state="declined" if response == "declined" else "awaiting" if response != "accepted" else
                     "carried over" if first or not c["open"] else "confirmed")
        state_ = "confirmed" if all(c["state"] in ("confirmed", "removed") for c in consent.values()) else "applied"
    elif where == (request["from"]["start"], request["from"]["end"]):
        state_ = "requested"
    else:
        state_ = "differs"
    moved = {k: v for k, v in consent.items() if request["consent"].get(k) != v}
    if (state_, verified) == (request["state"], request.get("verified")) and not moved:
        return None
    return {"v": 1, "at": at, "by": by, "kind": "request", "id": request["id"], "state": state_, "consent": moved, "verified": verified}


def request_view(found: dict, ident: str, zone) -> dict:
    r = found["requests"][ident]
    rec = found["occurrences"].get(r["key"]) or {}
    return {"id": ident, "key": r["key"], "title": r["title"], "state": r["state"], "from": r["from"], "to": r["to"],
            "why": r.get("why", ""), "organizer": r["organizer"], "principal_organizes": r["principal_organizes"], "action": r["action"],
            "consent": [{"email": e, "name": c["name"], "state": c["state"], "response": c.get("response")}
                        for e, c in sorted(r["consent"].items())],
            "audience": r["audience"], "effect": r["effect"], "untouched": r["untouched"], "verified": r.get("verified"),
            "now_at": rec.get("start")}


def change(args) -> dict:
    prefs = preferences(args.config)
    _, _, addresses, zone, now = principal(prefs, args.now)
    store = Path(args.store)
    found = view(store, prefs, zone)
    recs = found["occurrences"]
    if args.key:
        key = args.key if args.key in recs else stop(f"the inventory holds no occurrence {args.key}: reconcile the calendar first")
    elif args.title and args.day:
        same = [r["key"] for r in ordered(recs.values(), zone) if r["primary"] == r["key"] and briefs.norm(r["title"]) == briefs.norm(
            args.title) and r["start"][:10] == args.day and r["attendance"] not in ("cancelled", "gone")]
        if len(same) != 1:
            stop(f"{len(same)} occurrences are titled {args.title!r} on {args.day}" + (f" ({', '.join(same)})" if same else "")
                 + ": a title is no identity; name one with --key")
        key = same[0]
    else:
        stop("name the occurrence: --key, or --title with --day")
    rec = recs[key]
    if rec["all_day"]:  # an all-day occurrence moves by days, its last day as the inventory keeps it
        try:
            start_, end_ = (date.fromisoformat(str(v).strip()) for v in (args.start, args.end))
        except ValueError:
            stop(f"{rec['title']} takes whole days: give --start and --end as days, YYYY-MM-DD, --end its last day")
        if end_ < start_:
            stop("--end comes before --start")
        to, span = {"start": start_.isoformat(), "end": end_.isoformat()}, None
    else:
        start, end = when(args.start, zone, "--start"), when(args.end, zone, "--end")
        if end <= start:
            stop("--end comes before --start")
        to, span = {"start": start.isoformat(), "end": end.isoformat()}, (start, end)
    mine = domains(addresses, recs)
    organizes = rec["organizer"]["self"]
    boss = rec["organizer"]["name"] or rec["organizer"]["email"]
    consent = {p["email"]: {"name": p["name"], "state": "awaiting", "response": p["response"], "open": True}
               for p in rec["people"] if not p["optional"] and p["email"]}
    if not organizes and rec["organizer"]["email"]:
        consent.setdefault(rec["organizer"]["email"], {"name": boss, "state": "awaiting", "response": None, "open": True})
    primaries = [r for r in recs.values() if r["primary"] == r["key"] and r["group"] != rec["group"]]
    base = "ch-" + hashlib.sha256(f"{key}|{to['start']}|{to['end']}".encode("utf-8")).hexdigest()[:8]
    known = fold(store)["requests"]
    ident = next(i for i in [base] + [f"{base}-{n}" for n in range(2, 99)] if i not in known or (
        known[i]["state"] in OPEN or (rec["start"], rec["end"]) == (to["start"], to["end"])))  # ended, and asked again: a new request
    entry = {"v": 1, "at": now.isoformat(), "by": seat(args.by), "kind": "request", "id": ident, "key": key, "title": rec["title"],
             "state": "requested", "why": args.why or "", "from": {"start": rec["start"], "end": rec["end"]}, "to": to,
             "organizer": rec["organizer"], "principal_organizes": organizes,
             "action": ("the principal's write, on the principal's approval of this exact change" if organizes else
                        f"{boss}'s to make: propose it to {boss}, in a message the principal approves"),
             "consent": consent, "audience_emails": sorted(p["email"] for p in rec["people"]),
             "audience": {"people": [{"email": p["email"], "name": p["name"], "outside": p["email"].split("@")[-1] not in mine}
                                     for p in rec["people"]], "rooms": rec["rooms"]},
             "effect": {"scope": "this occurrence" if not rec["series"] else "this occurrence of its series", "series": rec["series"],
                        "conflicts": sorted(x["key"] for x in primaries if span and x["attendance"] in MEETINGS[:2] and not x["all_day"]
                                            and moment(x["start"], zone) < span[1] and span[0] < moment(x["end"], zone))},
             "untouched": sorted(r["key"] for r in recs.values() if r["group"] != rec["group"] and r["primary"] == r["key"]
                                 and briefs.norm(r["title"]) == briefs.norm(rec["title"]) and r["start"][:10] == rec["start"][:10])}
    with held(store, "occurrences") as append:
        if ident not in fold(store)["requests"]:
            append([entry])
    return request_view(view(store, prefs, zone), ident, zone)


def confirm(args) -> dict:
    prefs = preferences(args.config)
    _, _, _, zone, now = principal(prefs, args.now)
    store = Path(args.store)
    if not str(args.evidence or "").strip():
        stop("--evidence is empty: a consent is confirmed by what the person said, quoted with when")
    with held(store, "occurrences") as append:
        state = fold(store)
        request = state["requests"].get(args.change) or stop(f"no change request {args.change}")
        who = str(args.who).lower()
        if who not in request["consent"] or request["consent"][who]["state"] == "removed":
            stop(f"{args.who} is not among those whose consent {args.change} needs ({', '.join(sorted(request['consent']))})")
        c = request["consent"][who]
        if c["state"] == "declined" and c.get("evidence") == args.evidence:
            stop(f"{args.who} declined the new time on the calendar after that reply was recorded: confirm with what they said since")
        if c.get("evidence") != args.evidence or c["state"] != "confirmed":  # the request's state stays the calendar's to say
            said = next((p["response"] for p in (state["occurrences"].get(request["key"]) or {}).get("people", []) if p["email"] == who), None)
            append([{"v": 1, "at": now.isoformat(), "by": seat(args.by), "kind": "request", "id": args.change,
                     "consent": {who: {"state": "confirmed", "evidence": args.evidence, "calendar_answer": said}}}])
    return request_view(view(store, prefs, zone), args.change, zone)


def attend(args) -> dict:
    prefs = preferences(args.config)
    _, _, _, zone, now = principal(prefs, args.now)
    store = Path(args.store)
    if args.mode not in MODES:
        stop(f"--mode reads {args.mode!r}: remote or in-person")
    if not (str(args.source or "").strip() and str(args.said_by or "").strip()):
        stop("--source and --said-by say where the attendance is said and by whom: neither may be empty")
    with held(store, "occurrences") as append:
        state = fold(store)
        if args.key not in state["occurrences"]:
            stop(f"the inventory holds no occurrence {args.key}: reconcile the calendar first")
        said = {"mode": args.mode, "source": args.source, "said_by": args.said_by}
        prior = state["said"].get(args.key)
        recorded = not prior or {k: prior[k] for k in said} != said
        if recorded:
            append([{"v": 1, "at": now.isoformat(), "by": seat(args.by), "kind": "attendance", "key": args.key, **said}])
    return {"key": args.key, **said, "recorded": recorded}


# ---- what is printed ---------------------------------------------------------------------------------------------------

def span_text(r: dict, zone) -> str:
    if r["all_day"]:
        return shown(r["start"], zone) + " all day"
    return f"{shown(r['start'], zone)}-{moment(r['end'], zone).astimezone(zone):%H:%M}"


def request_text(r: dict, zone) -> str:
    said = []
    for c in r["consent"]:
        said += ([f"awaiting {c['name']} ({c['response'] or 'no answer'})"] if c["state"] == "awaiting" else
                 [f"{c['name']} shows accepted, which may be from before the move: ask them again"] if c["state"] == "carried over" else
                 [f"{c['name']} declined the new time"] if c["state"] == "declined" else [])
    head = {"requested": "requested; the calendar shows the old time", "applied": "applied: the calendar shows the new time",
            "confirmed": "confirmed: the calendar shows it and each consent is in", "differs": "the calendar shows another time",
            "superseded": "superseded: the occurrence is cancelled"}[r["state"]]
    seen = r.get("verified") or {}
    said += [f"the audience differs from the plan ({', '.join(['+ ' + e for e in seen.get('added', [])] + ['- ' + e for e in seen.get('removed', [])])})"
             ] if seen.get("audience") is False else []
    return (f"REQUEST     {r['id']} {r['title']} [{r['key']}] {shown(r['from']['start'], zone)} → {shown(r['to']['start'], zone)}: "
            + head + "".join(f"; {s}" for s in said))


def show(args) -> dict:
    prefs = preferences(args.config)
    _, _, _, zone, now = principal(prefs, args.now)
    found = view(Path(args.store), prefs, zone)
    first = date.fromisoformat(args.start) if args.start else now.date()
    last = date.fromisoformat(args.through) if args.through else now.date() + timedelta(days=7)
    keep = [r for r in ordered(found["occurrences"].values(), zone) if days_of(r, zone)[0] <= last and first <= days_of(r, zone)[1]]
    return {"now": now.isoformat(), "from": first.isoformat(), "through": last.isoformat(),
            "calendars": [{"account": acct, "read": e["read"], "why": e["why"], "read_at": e["read_at"], "through": e["reach"],
                           "zone": e.get("zone")}
                          for acct, e in sorted(found["calendars"].items())],
            "occurrences": keep, "requests": [request_view(found, i, zone) for i in sorted(found["requests"])
                                              if found["requests"][i]["state"] not in ("confirmed", "superseded")]}


def show_text(result: dict, zone) -> list:
    cals = result["calendars"]
    lines = [f"inventory at {shown(result['now'], zone)} from {result['from']} through {result['through']}: "
             f"{len(result['occurrences'])} occurrences; calendars read {sum(c['read'] for c in cals)} of {len(cals)}"]
    lines += [f"GAP         {c['account']}: not read ({c['why'] or 'no reason given'}): its occurrences are unknown, not none"
              for c in cals if not c["read"]]
    for r in result["occurrences"]:
        who = "the principal" if r["organizer"]["self"] else r["organizer"]["name"] or r["organizer"]["email"] or "unknown"
        lines.append(f"{r['attendance'].upper():<12}{span_text(r, zone)} {r['title']} [{r['key']}]"
                     + (f" · {r['why']}" if r["why"] and r["attendance"] not in ("planned",) else "")
                     + (f" · organizer {who}; people {len(r['people'])}, rooms {len(r['rooms'])}" if r["attendance"] in MEETINGS else ""))
        extra = [f"location: {' '.join(r['location'].split())}"] * bool(r["location"]) + [f"travel: {r['travel']}"] * bool(r["travel"])
        extra += [f"conflicts: {', '.join(r['conflicts'])}"] * bool(r["conflicts"]) + [f"copies: {', '.join(r['copies'])}"] * bool(r["copies"])
        extra += [f"looks like: {', '.join(r['looks_like'])}, linked by no id"] * bool(r["looks_like"])
        extra += [f"mirrors: {r['mirror_of']}"] * bool(r["mirror_of"]) + [f"zone: {r['zone']}"] * (r["zone"] != str(zone))
        lines += [" " * 12 + e for e in extra]
    return lines + [request_text(r, zone) for r in result["requests"]]


def reconcile_text(result: dict, zone) -> list:
    reads = result["calendars"]
    lines = [f"inventory: {result['trigger']} at {shown(result['now'], zone)}; calendars read {sum(c['read'] for c in reads)} of {len(reads)}"]
    lines += [f"GAP         {g['account']}: not read ({g['why'] or 'no reason given'}): its occurrences are unknown, not none"
              for g in result["gaps"]]
    lines += [f"{c['change'].upper():<12}{shown(c['start'], zone)} {c['title']} [{c['key']}]" + (f": {'; '.join(c['what'])}" if c["what"] else "")
              for c in result["changes"]]
    lines += [f"MIRROR      {m['key']}" + (f" mirrors {m['of']}" if m["of"] else ": its original is on no calendar read") for m in result["mirrors"]]
    lines += [f"LOOKS ALIKE {a} and {b}: one title and time, linked by no id; both stand until someone says which is real"
              for a, b in result["looks_alike"]]
    lines += [request_text(r, zone) for r in result["requests"]]
    count = {w: sum(c["change"] == w for c in result["changes"]) for w in ("new", "moved", "amended", "answered", "declined",
                                                                         "cancelled", "gone", "returned")}
    return lines + ["summary: " + ", ".join(f"{w} {n}" for w, n in count.items()) + f"; unchanged {result['unchanged']}"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {name: sub.add_parser(name, help=text) for name, text in (
        ("reconcile", "reconcile saved calendar reads with the inventory"), ("show", "the inventory as it stands"),
        ("attend", "record what someone said of the principal's attendance"), ("change", "plan a change to one occurrence"),
        ("confirm", "record one person's consent to a change, with its evidence"))}
    for name, each in commands.items():
        each.add_argument("--store", required=True, help="the workspace's readiness folder, in its private records")
        each.add_argument("--config", help="the principal's preferences (default ~/.synthesis/chief-of-staff/preferences.json)")
        each.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
        each.add_argument("--by", default="", help="the seat that writes; defaults to the harness's session")
        each.add_argument("--json", action="store_true")
    commands["reconcile"].add_argument("--read", action="append", default=[], help="a saved calendar read; repeat it")
    commands["reconcile"].add_argument("--trigger", required=True, help=", ".join(TRIGGERS))
    commands["show"].add_argument("--from", dest="start")
    commands["show"].add_argument("--through")
    for name in ("attend", "change"):
        commands[name].add_argument("--key", help="the occurrence: <calendar account>|<provider occurrence id>")
    for flag in ("--mode", "--source", "--said-by"):
        commands["attend"].add_argument(flag, required=True)
    for flag in ("--title", "--day", "--why"):
        commands["change"].add_argument(flag)
    for flag in ("--start", "--end"):
        commands["change"].add_argument(flag, required=True)
    for flag in ("--change", "--who", "--evidence"):
        commands["confirm"].add_argument(flag, required=True)
    args = parser.parse_args(argv)
    if args.command == "attend" and not args.key:
        stop("--key names the occurrence")
    result = {"reconcile": reconcile, "show": show, "attend": attend, "change": change, "confirm": confirm}[args.command](args)
    zone = principal(preferences(args.config), args.now)[3]
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif args.command == "reconcile":
        print("\n".join(reconcile_text(result, zone)))
    elif args.command == "show":
        print("\n".join(show_text(result, zone)))
    elif args.command == "attend":
        print(f"ATTEND      {result['key']}: {result['mode']}, said by {result['said_by']} ({result['source']})"
              + ("" if result["recorded"] else "; already recorded"))
    else:
        lines = [request_text(result, zone), f"            organizer: {'the principal' if result['principal_organizes'] else result['organizer']['name']}; "
                 f"{result['action']}", "            audience: " + "; ".join(
                     f"{p['name']} ({p['email']}{', outside' if p['outside'] else ''})" for p in result["audience"]["people"]),
                 "            consent: " + ("; ".join(f"{c['name']}: {c['state']}" for c in result["consent"]) or "none needed"),
                 f"            effect: {result['effect']['scope']}; conflicts at the new time: {', '.join(result['effect']['conflicts']) or 'none'}"]
        print("\n".join(lines + [f"            untouched: {k}, the same title that day" for k in result["untouched"]]))
    return 2 if args.command == "reconcile" and result["gaps"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  what it cannot make sense of was not shown enough: never 0
        print(f"{NAME}: this could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
