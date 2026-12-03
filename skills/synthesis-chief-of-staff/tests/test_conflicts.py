"""A calendar conflict that involves a meeting the principal accepted or organizes is carried until it is settled.

The operations seat's report of 2026-12-02 (A62): a Monday plan named an overlap between a Wednesday workshop and the
principal's standing 1:1. Both stayed on the calendar; he told the other person one minute before the start, and the
Wednesday brief showed nothing open for the missed meeting, though the ritual instructions already asked for a movable
side and a drafted resolution. Only prose had carried the overlap from Monday. `conflicts.py` keeps each conflict as a
record in the workspace's readiness folder, read from the forward inventory: both events by id with their people, what
each side allows, the person a proposal affects, a recommended disposition with a slot the slot check passes, an owner
and a decision deadline before the earlier start. It closes only on a calendar change read back or the principal's own
words; offered, sent, applied and attendee-confirmed are each their own stage; and after a missed overlap each side
needs its disposition, with evidence. The week below is the seat's synthetic fixture written again in this
repository's own invented names and dates. Committed before the script.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
OCCURRENCES = SCRIPTS / "occurrences.py"
CONFLICTS = SCRIPTS / "conflicts.py"
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com", "pat@example.org"],
         "working_hours": {"start": "09:00", "end": "17:00"}, "meeting_defaults": {"minimum_notice_hours": 24},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"],
                               "thresholds": {"max_meeting_hours_per_day": 5, "maker_block_minutes": 120,
                                              "min_maker_blocks_per_day": 1, "touchpoint_days": 7}}}
WORK = {"id": "pat@example.com", "read": True, "timeZone": "America/New_York"}
HOME = {"id": "pat@example.org", "read": True, "timeZone": "America/New_York"}
MON, TUE, WED, THU = "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"
WEEKLY_KEY, WORKSHOP_KEY = "pat@example.com|pc-weekly_20261216", "pat@example.com|ws-1216"
CASEY, MORGAN = "casey@example.com", "morgan@partner.example"


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def me(answer: str = "accepted", email: str = "pat@example.com", **more) -> dict:
    return {"email": email, "displayName": "Pat Example", "self": True, "responseStatus": answer, **more}


def person(name: str, email: str, answer: str = "accepted", **more) -> dict:
    return {"email": email, "displayName": name, "responseStatus": answer, **more}


def event(ident: str, title: str, day: str, start: str, end: str, *people: dict, calendar: str = "pat@example.com",
          organizer=None, **more) -> dict:
    found = {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": list(people),
             "calendar": calendar, "status": "confirmed", "iCalUID": f"{ident}@example.com",
             "organizer": organizer or {"email": "pat@example.com", "self": True}}
    found.update(more)
    return found


def own_block(ident: str, title: str, day: str, start: str, end: str, calendar: str = "pat@example.com", **more) -> dict:
    """An entry no one else is on: a busy mirror, focus time."""
    return {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": [], "calendar": calendar,
            "status": "confirmed", "iCalUID": f"{ident}@example.com", "organizer": {"email": calendar, "self": True}, **more}


# The week: the principal's standing 1:1 (his own, one person) and a one-off workshop another organizer runs for a
# group, both at 10:30 on Wednesday; a budget sync on Thursday morning; the 1:1's next instance a week later.
MORGAN_ORG = {"email": MORGAN, "displayName": "Morgan Hale"}
WORKSHOP = event("ws-1216", "Pricing workshop", WED, "10:30", "12:30", me(), person("Morgan Hale", MORGAN, organizer=True),
                 person("Riley Chen", "riley@partner.example"), person("Jordan Park", "jordan@example.com"),
                 person("Sam Ortiz", "sam@partner.example"), organizer=MORGAN_ORG)
WEEKLY = event("pc-weekly_20261216", "Pat / Casey weekly", WED, "10:30", "11:00", me(), person("Casey Lee", CASEY),
               recurringEventId="pc-weekly", iCalUID="pc-weekly@example.com", originalStartTime=at(WED, "10:30"))
NEXT_WEEKLY = event("pc-weekly_20261223", "Pat / Casey weekly", "2026-12-23", "10:30", "11:00", me(), person("Casey Lee", CASEY),
                    recurringEventId="pc-weekly", iCalUID="pc-weekly@example.com", originalStartTime=at("2026-12-23", "10:30"))
BUDGET = event("bs-1217", "Budget sync", THU, "09:30", "10:00", me(), person("Alex Kim", "alex@example.com"))


def calendar_read(*events: dict, calendars=None, window=(MON, "2026-12-23"), read_at=None) -> dict:
    found = {"window": {"from": window[0], "through": window[1]}, "calendars": calendars or [WORK], "events": list(events)}
    return {**found, "read_at": read_at} if read_at else found


def week(weekly=WEEKLY, workshop=WORKSHOP, *more, window=(MON, "2026-12-23"), read_at=None) -> dict:
    return calendar_read(*[e for e in (weekly, workshop, BUDGET, NEXT_WEEKLY, *more) if e], window=window, read_at=read_at)


def moved(entry: dict, day: str, start: str, end: str, **more) -> dict:
    return {**entry, "start": at(day, start), "end": at(day, end), **more}


class Desk:
    """One workspace's readiness folder and the principal's preferences, in a home of the test's own."""

    def __init__(self, tmp_path: Path, prefs=PREFS):
        self.tmp, self.store = tmp_path, tmp_path / "knowledge" / "meeting-readiness"
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(prefs), encoding="utf-8")
        self.reads = 0

    def save(self, read: dict) -> Path:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        return path

    def run(self, script: Path, command: str, *args, by: str = "seat-claude", env=None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), command, "--store", str(self.store), "--config", str(self.config),
                               "--by", by, *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.tmp / "home"), "TZ": "America/New_York", **(env or {})})

    def reconcile(self, read: dict, now: str, trigger: str = "day-start") -> Path:
        path = self.save(read)
        done = self.run(OCCURRENCES, "reconcile", "--read", path, "--trigger", trigger, "--now", now)
        assert done.returncode == 0, (done.stdout, done.stderr)
        return path

    def json(self, command: str, *args, codes=(0, 1), by: str = "seat-claude", env=None) -> dict:
        done = self.run(CONFLICTS, command, *args, "--json", by=by, env=env)
        assert done.returncode in codes and done.stdout.startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def scan(self, now: str, *args, **kwargs) -> dict:
        return self.json("scan", "--now", now, *args, **kwargs)

    def show(self, now: str, *args) -> dict:
        return self.json("show", "--now", now, *args)

    def propose(self, cid: str, side: str, action: str, now: str, *args, why: str = "the 1:1 moves more easily") -> dict:
        return self.json("propose", "--conflict", cid, "--side", side, "--action", action, "--now", now, "--why", why, *args,
                         codes=(0,))

    def step(self, cid: str, name: str, now: str, evidence: str, *args) -> dict:
        return self.json("step", "--conflict", cid, "--step", name, "--now", now, "--evidence", evidence, *args, codes=(0,))

    def refused(self, command: str, *args, word: str) -> str:
        """A refusal: exit 2, one line on the error stream that names `word`, nothing on the output."""
        done = self.run(CONFLICTS, command, *args)
        assert done.returncode == 2 and word in done.stderr and len(done.stderr.strip().splitlines()) == 1 and not done.stdout, (
            command, word, done.returncode, done.stdout, done.stderr)
        return done.stderr

    def entries(self) -> list:
        return [json.loads(row) for f in sorted((self.store / "conflicts").glob("*.jsonl"))
                for row in f.read_text(encoding="utf-8").splitlines()]


def side(conflict: dict, title: str) -> dict:
    return next(s for s in conflict["sides"] if s["title"] == title)


def only(found: dict) -> dict:
    assert len(found["conflicts"]) == 1, found["conflicts"]
    return found["conflicts"][0]


# ---- the seat's week: named on Monday, carried, missed on Wednesday, replaced with evidence -------------------------

def test_the_seats_week_the_overlap_is_carried_from_monday_missed_on_wednesday_and_its_replacement_kept_open(tmp_path):
    """The fixture: Monday's plan surfaces both ids and attendees, the movable instance, a workable alternative, the
    responsible seat and a decision deadline before the overlap; a possible alternative and a heads-up are no
    reschedule; after the missed occurrence the promised replacement stays open until each disposition has evidence."""
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    found = desk.scan(f"{MON}T09:06", "--owner", "ops-seat")
    conflict = only(found)
    cid = conflict["id"]
    assert cid.startswith("cf-") and conflict["state"] == "open" and conflict["proposal"] is None
    assert conflict["owner"] == "ops-seat" and conflict["deadline"] == f"{TUE}T10:30:00-05:00"  # a day's notice before 10:30
    assert conflict["overlap"] == {"start": f"{WED}T10:30:00-05:00", "end": f"{WED}T11:00:00-05:00"}
    weekly, workshop = side(conflict, "Pat / Casey weekly"), side(conflict, "Pricing workshop")
    assert weekly["key"] == WEEKLY_KEY and weekly["id"] == "pc-weekly_20261216" and weekly["organizer"]["self"] is True
    assert [p["email"] for p in weekly["people"]] == [CASEY] and weekly["attendance"] == "planned"
    assert workshop["key"] == WORKSHOP_KEY and workshop["organizer"]["email"] == MORGAN
    assert sorted(p["email"] for p in workshop["people"]) == [
        "jordan@example.com", MORGAN, "riley@partner.example", "sam@partner.example"]
    assert [o["action"] for o in weekly["options"]] == ["move", "cancel"]
    assert [o["action"] for o in workshop["options"]] == ["decline", "ask"]
    assert next(o for o in weekly["options"] if o["action"] == "move")["affected"] == [CASEY]
    assert conflict["waits"].startswith("a recommended disposition")
    text = desk.run(CONFLICTS, "show", "--now", f"{MON}T09:07").stdout
    assert f"OPEN      {cid}" in text and WEEKLY_KEY in text and WORKSHOP_KEY in text and "Casey Lee" in text
    assert f"decide by Tue {TUE} 10:30" in text and "owner ops-seat" in text

    # A slot the slot check would not pass is no alternative: here it runs into the workshop.
    desk.refused("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{WED}T11:00",
                 "--end", f"{WED}T11:30", "--read", monday, "--why", "later that morning", "--now", f"{MON}T09:10", word="Pricing workshop")
    proposal = desk.propose(cid, WEEKLY_KEY, "move", f"{MON}T09:10", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30",
                            "--read", monday)["proposal"]
    assert proposal["side"] == WEEKLY_KEY and proposal["action"] == "move" and proposal["affected"] == [CASEY]
    assert proposal["slot"] == {"start": f"{THU}T10:00:00-05:00", "end": f"{THU}T10:30:00-05:00"} and proposal["verdict"] == "OK"

    # Tuesday: the same conflict is carried by its record, never recorded again.
    detections = sum(e["kind"] == "conflict" for e in desk.entries())
    desk.reconcile(week(window=(TUE, "2026-12-23")), f"{TUE}T07:30")
    tuesday = only(desk.scan(f"{TUE}T07:31", "--owner", "another-seat"))
    assert tuesday["id"] == cid and tuesday["state"] == "open" and tuesday["proposal"]["slot"] == proposal["slot"]
    assert tuesday["owner"] == "ops-seat" and sum(e["kind"] == "conflict" for e in desk.entries()) == detections == 1
    assert tuesday["stage"] == "proposed" and not tuesday["late"]

    offered = desk.step(cid, "offered", f"{TUE}T09:00", "Pat to Casey in chat, Tue 09:00: 'could we do Thursday at 10?'")
    assert offered["state"] == "open" and offered["stage"] == "offered" and offered["applied"] is None  # an offer moves nothing
    late = only(desk.show(f"{TUE}T11:00"))
    assert late["late"] is True and "past its decision deadline" in late["waits"]  # no approval, no decision by 10:30
    told = desk.step(cid, "told", f"{WED}T10:29", "Pat to Casey, Wed 10:29: 'Something clashes with ours; I will find us another time.'")
    assert told["state"] == "open" and told["stage"] == "offered"  # a heads-up is no reschedule either

    # Wednesday 11:05: a read after the start still holds both. The overlap was missed, and nothing about it is closed.
    sweep = desk.reconcile(week(window=(WED, THU)), f"{WED}T11:05", trigger="sweep")
    missed = only(desk.scan(f"{WED}T11:06"))
    assert missed["state"] == "missed" and missed["missed"]["read_at"] == f"{WED}T11:05:00-05:00"
    assert {s["title"]: s["disposition"]["state"] for s in missed["sides"]} == {"Pat / Casey weekly": "owed",
                                                                                 "Pricing workshop": "owed"}
    text = desk.run(CONFLICTS, "show", "--now", f"{WED}T11:07").stdout
    assert f"MISSED    {cid}" in text and "nothing open" not in text

    desk.refused("propose", "--conflict", cid, "--side", WORKSHOP_KEY, "--action", "decline", "--why", "too late",
                 "--now", f"{WED}T12:00", word="passed")  # a passed occurrence is declined by no one
    attended = desk.step(cid, "attended", f"{WED}T12:40", "Pat, Wed 12:40: 'I was in the workshop the whole time.'",
                         "--side", WORKSHOP_KEY)
    assert side(attended, "Pricing workshop")["disposition"]["state"] == "attended" and attended["state"] == "missed"
    replacement = desk.propose(cid, WEEKLY_KEY, "move", f"{WED}T12:45", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30",
                               "--read", sweep, why="the replacement Pat promised Casey")
    assert side(replacement, "Pat / Casey weekly")["disposition"]["state"] == "proposed"
    approved = desk.step(cid, "approved", f"{WED}T12:46", "Pat, Wed 12:46: 'yes, Thursday at 10'")
    assert side(approved, "Pat / Casey weekly")["disposition"]["state"] == "approved"
    sent = desk.step(cid, "sent", f"{WED}T12:50", "Calendar update to casey@example.com, Wed 12:50")
    assert side(sent, "Pat / Casey weekly")["disposition"]["state"] == "sent" and sent["state"] == "missed"
    still = only(desk.scan(f"{WED}T12:51"))  # the calendar still shows Wednesday: a send is not a reschedule
    assert side(still, "Pat / Casey weekly")["disposition"]["state"] == "sent"

    # The calendar shows the instance moved to Thursday (read back): applied, and Casey has not accepted yet.
    casey_asked = moved(WEEKLY, THU, "10:00", "10:30", attendees=[me(), person("Casey Lee", CASEY, "needsAction")])
    desk.reconcile(week(casey_asked, window=(WED, THU)), f"{WED}T13:00", trigger="sweep")
    applied = only(desk.scan(f"{WED}T13:01"))
    weekly = side(applied, "Pat / Casey weekly")["disposition"]
    assert applied["state"] == "missed" and weekly["state"] == "applied" and weekly["key"] == WEEKLY_KEY
    assert [(c["email"], c["state"]) for c in weekly["consent"]] == [(CASEY, "awaiting")]

    # Casey accepts: attendee-confirmed, each side disposed with its evidence, and the conflict is settled.
    casey_yes = moved(WEEKLY, THU, "10:00", "10:30")
    desk.reconcile(calendar_read(casey_yes, BUDGET, NEXT_WEEKLY, window=(THU, "2026-12-24")), f"{THU}T07:30")
    final = desk.scan(f"{THU}T07:31")
    assert final["conflicts"] == [] and [c["id"] for c in final["settled_now"]] == [cid]
    done = desk.show(f"{THU}T07:32", "--all")["conflicts"][0]
    assert done["state"] == "settled" and side(done, "Pat / Casey weekly")["disposition"]["state"] == "confirmed"
    kinds = [e.get("what") or e.get("step") for e in desk.entries() if e["kind"] in ("observed", "step")]
    assert kinds == ["offered", "told", "missed", "attended", "approved", "sent", "replaced", "confirmed", "settled"]


# ---- before the overlap: closed only on a change read back, a person's consent, or the principal's own words --------

def test_before_the_overlap_a_change_closes_it_only_once_the_calendar_shows_it_and_the_person_confirms(tmp_path):
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    desk.propose(cid, WEEKLY_KEY, "move", f"{MON}T09:10", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30", "--read", monday)
    approved = desk.step(cid, "approved", f"{MON}T10:00", "Pat, Mon 10:00: 'move it to Thursday at 10'")
    tuesday = desk.json("show", "--now", f"{TUE}T11:00", codes=(2,))  # Tuesday's calendar is not read yet: a gap, said
    assert approved["stage"] == "approved" and not tuesday["conflicts"][0]["late"] and tuesday["gaps"]
    assert desk.step(cid, "sent", f"{MON}T10:05", "Calendar update to casey@example.com, Mon 10:05")["stage"] == "sent"
    desk.reconcile(week(), f"{MON}T11:00", trigger="sweep")  # the update has not reached the calendar
    unchanged = only(desk.scan(f"{MON}T11:01"))
    assert unchanged["state"] == "open" and unchanged["stage"] == "sent" and unchanged["applied"] is None

    # The provider kept Casey's old acceptance through the move: it may be from before it, so it is no consent.
    desk.reconcile(week(moved(WEEKLY, THU, "10:00", "10:30")), f"{MON}T12:00", trigger="sweep")
    applied = only(desk.scan(f"{MON}T12:01"))
    assert applied["state"] == "applied" and applied["stage"] == "applied"
    assert applied["applied"]["changes"] == [{"side": WEEKLY_KEY, "change": "moved",
                                              "to": {"start": f"{THU}T10:00:00-05:00", "end": f"{THU}T10:30:00-05:00"}}]
    assert [(c["email"], c["state"]) for c in applied["consent"]] == [(CASEY, "carried over")]
    desk.refused("step", "--conflict", cid, "--step", "confirmed", "--who", "riley@partner.example", "--evidence", "a reply",
                 "--now", f"{MON}T12:10", word="riley@partner.example")  # no one else's consent is asked
    desk.step(cid, "confirmed", f"{MON}T12:20", "Casey's reply, Mon 12:15: 'Thursday at 10 works'", "--who", CASEY)
    settled = desk.scan(f"{MON}T12:21")
    assert settled["conflicts"] == [] and settled["settled_now"][0]["stage"] == "confirmed"
    assert "Casey" in settled["settled_now"][0]["settled"]["how"]


def test_two_macs_that_each_saw_the_conflict_before_their_records_met_keep_one_record_of_it(tmp_path):
    """Each Mac appends to its own file, and a reader takes every Mac's: a conflict the other Mac also found before the
    two journals met is the same conflict, still open, and what this Mac recorded for it stands."""
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    other = Desk(tmp_path / "the-other-mac")
    shutil.copytree(desk.store, other.store)  # the records as both Macs had them before either scanned
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    desk.propose(cid, WEEKLY_KEY, "move", f"{MON}T09:06", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30", "--read", monday)
    assert only(other.scan(f"{MON}T09:07", env={"SYNTHESIS_HOST": "the-other-mac"}))["id"] == cid
    for path in (other.store / "conflicts").glob("the-other-mac-*.jsonl"):
        shutil.copy(path, desk.store / "conflicts" / path.name)  # the journals meet
    found = only(desk.show(f"{MON}T09:10"))
    assert found["state"] == "open" and found["proposal"]["slot"]["start"] == f"{THU}T10:00:00-05:00"
    assert found["first_seen"] == f"{MON}T09:06:00-05:00"


def test_the_principals_own_words_close_it_and_a_side_missing_from_a_read_never_does(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    desk.reconcile(week(workshop=None), f"{MON}T15:00", trigger="sweep")  # gone from a whole read: no cancellation proven
    gone = only(desk.scan(f"{MON}T15:01"))
    assert gone["state"] == "open" and gone["gone"] == [WORKSHOP_KEY] and "look it up by its id" in gone["waits"]
    desk.refused("step", "--conflict", cid, "--step", "decided", "--evidence", " ", "--now", f"{MON}T15:30", word="evidence")
    decided = desk.step(cid, "decided", f"{MON}T16:00", "Pat, Mon 16:00: 'keep both; I will step out of the workshop for Casey'")
    assert decided["state"] == "settled" and "keep both" in decided["settled"]["how"]
    assert desk.scan(f"{MON}T16:01")["conflicts"] == []


def test_a_read_unchanged_since_the_morning_proves_the_miss_only_when_the_scan_is_given_it(tmp_path):
    """The inventory records an unchanged read once a day, so the sweep after the start leaves no read of its own there:
    the scan takes the read it follows, and until it has one made after the start the conflict is a gap, never missed
    and never closed."""
    desk = Desk(tmp_path)
    desk.reconcile(week(window=(WED, THU)), f"{WED}T07:30")
    cid = only(desk.scan(f"{WED}T07:31"))["id"]
    later = desk.reconcile(week(window=(WED, THU)), f"{WED}T11:05", trigger="sweep")  # the same read: nothing recorded
    stale = desk.json("scan", "--now", f"{WED}T11:06", codes=(2,))["conflicts"][0]
    assert stale["state"] == "open" and stale["stale"] is True and "made after 10:30" in stale["waits"]
    early = desk.save(week(window=(WED, THU), read_at=f"{WED}T10:00:00-05:00"))  # a read from before the start proves nothing
    assert desk.json("scan", "--now", f"{WED}T11:07", "--read", early, codes=(2,))["conflicts"][0]["stale"] is True
    # Should-fix G (probe G): a read saved with no read_at may be the morning's, passed again: it proves nothing after a start
    assert desk.json("scan", "--now", f"{WED}T11:08", "--read", later, codes=(2,))["conflicts"][0]["stale"] is True
    timed = desk.save(week(window=(WED, THU), read_at=f"{WED}T11:05:00-05:00"))  # the same read, saved with when it was made
    missed = only(desk.scan(f"{WED}T11:09", "--read", timed))
    assert missed["id"] == cid and missed["state"] == "missed" and missed["missed"]["read_at"] == f"{WED}T11:05:00-05:00"


def test_a_conflict_first_seen_inside_the_notice_is_due_at_once_and_one_over_before_it_is_seen_is_history(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(week(window=(WED, THU)), f"{WED}T09:00")
    soon = only(desk.scan(f"{WED}T09:01"))
    assert soon["deadline"] == f"{WED}T09:01:00-05:00"  # less than the day's notice is left: decide now
    other = Desk(tmp_path / "late")
    other.reconcile(week(window=(WED, THU)), f"{WED}T11:30")
    assert other.scan(f"{WED}T11:31")["conflicts"] == []  # over before anyone saw it: nothing to carry


# ---- each case on its own -------------------------------------------------------------------------------------------

def test_an_invitation_accepted_on_one_calendar_while_its_rsvp_on_another_is_pending_counts_as_accepted_once(tmp_path):
    desk = Desk(tmp_path)
    pending = {**WORKSHOP, "calendar": "pat@example.org",
               "attendees": [me("needsAction", "pat@example.org"), *WORKSHOP["attendees"][1:]]}
    desk.reconcile(calendar_read(pending, calendars=[HOME]), f"{MON}T08:00")  # the pending copy is seen first
    desk.reconcile(calendar_read(WEEKLY, WORKSHOP, pending, BUDGET, calendars=[WORK, HOME]), f"{MON}T09:05")
    conflict = only(desk.scan(f"{MON}T09:06"))
    workshop = side(conflict, "Pricing workshop")
    assert sorted(workshop["keys"]) == [WORKSHOP_KEY, "pat@example.org|ws-1216"] and workshop["attendance"] == "planned"
    assert conflict["state"] == "open" and side(conflict, "Pat / Casey weekly")["key"] == WEEKLY_KEY


def test_a_private_busy_mirror_is_no_second_conflict_and_the_time_it_holds_is_no_alternative(tmp_path):
    desk = Desk(tmp_path)
    mirror = own_block("busy-ws", "Busy", WED, "10:30", "12:30", calendar="pat@example.org")   # the workshop's mirror
    unknown = own_block("busy-thu", "Busy", THU, "14:00", "15:00", calendar="pat@example.org")  # its original on no read
    read = desk.reconcile(calendar_read(WEEKLY, WORKSHOP, BUDGET, mirror, unknown, calendars=[WORK, HOME]), f"{MON}T09:05")
    conflict = only(desk.scan(f"{MON}T09:06"))
    assert sorted(s["key"] for s in conflict["sides"]) == [WEEKLY_KEY, WORKSHOP_KEY]
    desk.refused("propose", "--conflict", conflict["id"], "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T14:00",
                 "--end", f"{THU}T14:30", "--read", read, "--why", "Thursday afternoon", "--now", f"{MON}T09:10", word="Busy")


def test_protected_focus_time_is_no_meeting_to_move_and_never_takes_the_alternative(tmp_path):
    desk = Desk(tmp_path)
    focus = own_block("focus-wed", "Focus time", WED, "09:30", "11:00", eventType="focusTime")
    later = own_block("focus-thu", "Focus time", THU, "13:00", "15:00", eventType="focusTime")
    read = desk.reconcile(calendar_read(WEEKLY, WORKSHOP, BUDGET, focus, later), f"{MON}T09:05")
    conflict = only(desk.scan(f"{MON}T09:06"))  # the focus block overlaps both, and is neither side
    assert sorted(s["key"] for s in conflict["sides"]) == [WEEKLY_KEY, WORKSHOP_KEY]
    desk.refused("propose", "--conflict", conflict["id"], "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T13:30",
                 "--end", f"{THU}T14:00", "--read", read, "--why", "Thursday afternoon", "--now", f"{MON}T09:10", word="Focus time")


def test_a_declined_optional_invitation_is_no_conflict_and_declining_one_not_yet_answered_settles_it_on_the_read_back(tmp_path):
    dana = {"email": "dana@vendor.example", "displayName": "Dana Fox"}
    demo = event("demo-1216", "Vendor demo", WED, "10:45", "11:15", me("declined", optional=True),
                 person("Dana Fox", "dana@vendor.example", organizer=True), organizer=dana)
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(WEEKLY, demo), f"{MON}T09:05")
    assert desk.scan(f"{MON}T09:06")["conflicts"] == []

    other = Desk(tmp_path / "unanswered")
    unanswered = {**demo, "attendees": [me("needsAction", optional=True), demo["attendees"][1]]}
    other.reconcile(calendar_read(WEEKLY, unanswered), f"{MON}T09:05")
    conflict = only(other.scan(f"{MON}T09:06"))
    invitation = side(conflict, "Vendor demo")
    assert invitation["attendance"] == "conditional" and invitation["options"][0]["action"] == "decline"
    proposal = other.propose(conflict["id"], "pat@example.com|demo-1216", "decline", f"{MON}T09:10",
                             why="an optional demo the 1:1 outranks")["proposal"]
    assert proposal["slot"] is None and proposal["affected"] == ["dana@vendor.example"]
    other.reconcile(calendar_read(WEEKLY, demo), f"{MON}T10:00", trigger="sweep")  # the principal's decline, read back
    settled = other.scan(f"{MON}T10:01")
    assert settled["conflicts"] == [] and settled["settled_now"][0]["consent"] == []
    assert "declined" in settled["settled_now"][0]["settled"]["how"]


def test_a_meeting_someone_else_owns_is_never_moved_by_a_proposal_and_declining_it_leaves_its_group_where_it_is(tmp_path):
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    desk.refused("propose", "--conflict", cid, "--side", WORKSHOP_KEY, "--action", "move", "--start", f"{THU}T10:00",
                 "--end", f"{THU}T12:00", "--read", monday, "--why", "Thursday", "--now", f"{MON}T09:10", word="Morgan Hale")
    proposal = desk.propose(cid, WORKSHOP_KEY, "decline", f"{MON}T09:10", why="the 1:1 is the one Casey is waiting on")["proposal"]
    assert proposal["action"] == "decline" and proposal["slot"] is None and proposal["affected"] == [MORGAN]
    desk.step(cid, "approved", f"{MON}T10:00", "Pat, Mon 10:00: 'decline that one session'")
    desk.step(cid, "sent", f"{MON}T10:05", "RSVP declined for the Wednesday session, Mon 10:05")
    declined = {**WORKSHOP, "attendees": [me("declined"), *WORKSHOP["attendees"][1:]]}
    desk.reconcile(week(workshop=declined), f"{MON}T10:10", trigger="sweep")
    settled = desk.scan(f"{MON}T10:11")
    assert settled["conflicts"] == [] and settled["settled_now"][0]["consent"] == []
    workshop = side(settled["settled_now"][0], "Pricing workshop")
    assert (workshop["start"], workshop["end"]) == (f"{WED}T10:30:00-05:00", f"{WED}T12:30:00-05:00")  # its group stays put
    assert side(settled["settled_now"][0], "Pat / Casey weekly")["start"] == f"{WED}T10:30:00-05:00"   # the 1:1 untouched


# ---- review round 1 (2026-12-02): what the reviewer's probes found, each in this file's own invented week ----------

def test_a_new_time_exactly_on_another_entry_is_no_alternative_whatever_the_entry(tmp_path):
    """Blocker 1 (probes A, A2, A3): the slot check takes one entry at the slot's exact hours for the slot checked again, so
    a move exactly onto another meeting, a busy mirror or a focus block passed. The moving meeting's own copies are left
    out before the check, so an entry still standing at those hours is another's."""
    desk = Desk(tmp_path)
    mirror = own_block("busy-thu", "Busy", THU, "14:00", "15:00", calendar="pat@example.org")  # its original on no read
    focus = own_block("focus-thu", "Focus time", THU, "15:00", "16:00", eventType="focusTime")
    read = desk.reconcile(calendar_read(WEEKLY, WORKSHOP, BUDGET, mirror, focus, calendars=[WORK, HOME]), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    for start, end, entry in (("09:30", "10:00", "Budget sync"), ("14:00", "15:00", "Busy"), ("15:00", "16:00", "Focus time")):
        desk.refused("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T{start}",
                     "--end", f"{THU}T{end}", "--read", read, "--why", "Thursday", "--now", f"{MON}T09:10", word=entry)
    assert desk.propose(cid, WEEKLY_KEY, "move", f"{MON}T09:11", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30",
                        "--read", read)["proposal"]["verdict"] == "OK"  # beside the Budget sync, on no one's hours


def test_a_reply_agreeing_to_the_proposed_time_confirms_nothing_while_the_meeting_stands_at_another(tmp_path):
    """Blocker 2 (probe J): a reply was counted by its proposal alone, so Casey's yes to Thursday at 10 settled a move the
    calendar then showed on Friday afternoon. A reply confirms the time it agreed to: the proposal's."""
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    desk.propose(cid, WEEKLY_KEY, "move", f"{MON}T09:10", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30", "--read", monday)
    desk.step(cid, "confirmed", f"{MON}T09:30", "Casey's reply, Mon 09:28: 'Thursday at 10 works for me'", "--who", CASEY)
    desk.reconcile(week(moved(WEEKLY, "2026-12-18", "15:00", "15:30")), f"{MON}T11:00", trigger="sweep")  # Friday instead
    found = desk.scan(f"{MON}T11:01")
    conflict = only(found)
    assert conflict["state"] == "applied" and found["settled_now"] == []
    assert [(c["email"], c["state"]) for c in conflict["consent"]] == [(CASEY, "carried over")]
    desk.reconcile(week(moved(WEEKLY, THU, "10:00", "10:30")), f"{MON}T12:00", trigger="sweep")  # the time Casey agreed to
    settled = desk.scan(f"{MON}T12:01")["settled_now"][0]
    assert settled["stage"] == "confirmed" and f"moved to Thu {THU} 10:00-10:30" in settled["settled"]["how"]


def test_with_a_replacement_proposed_for_each_side_a_step_names_the_side_it_is_for(tmp_path):
    """Should-fix F (probe F, with the side named): a step went to the episode's latest proposal whatever side it was for,
    so with a replacement proposed for each meeting the approval of the weekly's landed on the workshop's request. A step
    takes --side, and is refused without one while two proposals stand."""
    desk = Desk(tmp_path)
    desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    sweep = desk.reconcile(week(window=(WED, THU)), f"{WED}T11:05", trigger="sweep")
    assert only(desk.scan(f"{WED}T11:06"))["state"] == "missed"
    desk.propose(cid, WEEKLY_KEY, "move", f"{WED}T12:00", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30", "--read", sweep,
                 why="the replacement Casey is owed")
    desk.propose(cid, WORKSHOP_KEY, "ask", f"{WED}T12:01", "--start", f"{THU}T13:00", "--end", f"{THU}T15:00", "--read", sweep,
                 why="ask Morgan for a make-up session")
    desk.refused("step", "--conflict", cid, "--step", "approved", "--evidence", "Pat, Wed 12:02: 'yes'", "--now", f"{WED}T12:02",
                 word="--side")
    approved = desk.step(cid, "approved", f"{WED}T12:03", "Pat, Wed 12:03: 'yes, the weekly on Thursday at 10'", "--side", WEEKLY_KEY)
    assert {s["title"]: s["disposition"]["state"] for s in approved["sides"]} == {"Pat / Casey weekly": "approved",
                                                                                   "Pricing workshop": "proposed"}
    sent = desk.step(cid, "sent", f"{WED}T12:10", "Request to Morgan, Wed 12:10", "--side", WORKSHOP_KEY)
    assert side(sent, "Pricing workshop")["disposition"]["state"] == "sent"


def test_a_replacement_whose_time_passed_before_it_reached_the_calendar_is_past_its_deadline(tmp_path):
    """Should-fix E (probe E): a missed side's replacement proposed for a time now past, never approved and never on the
    calendar, let a clean record stand every day after. It is past its deadline, as an open conflict nobody decided is."""
    desk = Desk(tmp_path)
    desk.reconcile(week(), f"{MON}T09:05")
    cid = only(desk.scan(f"{MON}T09:06"))["id"]
    sweep = desk.reconcile(week(window=(WED, THU)), f"{WED}T11:05", trigger="sweep")
    desk.scan(f"{WED}T11:06")
    desk.step(cid, "attended", f"{WED}T12:40", "Pat, Wed 12:40: 'I was in the workshop.'", "--side", WORKSHOP_KEY)
    desk.propose(cid, WEEKLY_KEY, "move", f"{WED}T12:45", "--start", f"{THU}T10:00", "--end", f"{THU}T10:30", "--read", sweep,
                 why="the replacement Casey is owed")
    assert only(desk.show(f"{WED}T13:00"))["late"] is False
    desk.reconcile(calendar_read(NEXT_WEEKLY, window=("2026-12-18", "2026-12-24")), "2026-12-18T07:30")  # Thursday came and went
    conflict = only(desk.scan("2026-12-18T07:31"))
    assert conflict["state"] == "missed" and conflict["late"] is True and "has passed" in conflict["waits"]


def test_the_brief_line_of_a_conflict_past_its_start_read_only_before_it_says_to_read_that_day_again(tmp_path):
    """Should-fix S: a conflict past its start whose day was read only before it read in a brief as "open past its
    decision deadline"; what to do (read the day again) was only in its wait, which no brief carries."""
    desk = Desk(tmp_path)
    desk.reconcile(week(window=(WED, THU)), f"{WED}T07:30")
    desk.scan(f"{WED}T07:31")
    conflict = desk.json("show", "--now", f"{WED}T11:00", codes=(2,))["conflicts"][0]
    assert conflict["stale"] and f"read {WED} again" in conflict["summary"]


def test_the_brief_line_of_a_stale_conflict_names_read_at_which_a_read_saved_without_it_lacks(tmp_path):
    """Review round 2, R8: the line said only to read the day again, reconcile it and give the scan that read; a read
    saved without its read_at proves nothing after a start, so the same line came back with nothing to say why."""
    desk = Desk(tmp_path)
    desk.reconcile(week(window=(WED, THU)), f"{WED}T07:30")
    desk.scan(f"{WED}T07:31")
    bare = desk.reconcile(week(window=(WED, THU)), f"{WED}T11:00", trigger="sweep")  # read again after 10:30, saved with no read_at
    conflict = only(desk.scan(f"{WED}T11:01", "--read", bare, codes=(2,)))
    assert conflict["stale"] and f"read {WED} again" in conflict["summary"] and "read_at" in conflict["summary"]


def test_the_brief_line_of_a_missed_overlap_names_who_each_side_owes_and_the_owner(tmp_path):
    """Should-fix M: the missed summary dropped the person affected and the owner, both of which the request wanted in
    the brief."""
    desk = Desk(tmp_path)
    desk.reconcile(week(), f"{MON}T09:05")
    desk.scan(f"{MON}T09:06", "--owner", "ops-seat")
    desk.reconcile(week(window=(WED, THU)), f"{WED}T11:05", trigger="sweep")
    conflict = only(desk.scan(f"{WED}T11:06"))
    assert conflict["state"] == "missed"
    assert "Pat / Casey weekly (Casey Lee)" in conflict["summary"] and "Pricing workshop (Morgan Hale)" in conflict["summary"]
    assert conflict["summary"].endswith("owner ops-seat")
