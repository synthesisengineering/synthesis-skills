"""The forward inventory: every occurrence on the principal's chosen calendars, known by its provider id.

R13, requirement 1 (2026-11-30, the principal's request through the operations seat): at invitation, amendment,
day-start, day-close and weekly review, reconcile the chosen calendars, their time zones and each occurrence's
organizer, attendees, response, agenda, files, location and conflicts; link moved, recurring and duplicate-looking
events by provider occurrence id; tell a person, a reserved room and a private busy mirror apart; treat an unanswered
invitation as conditional; record declines and cancellations. Requirement 11 gives occurrence identity and change
detection to this skill. `occurrences.py` keeps the inventory as an append-only journal in the workspace's own
records and writes nothing else. These tests hold it to the acceptance rows that are this skill's: two same-day
meetings that share a title, a reschedule that needs other people's consent, and a vendor's phone room the host says
nobody uses. Every person, meeting and place here is invented. Committed before the script.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
OCCURRENCES = SCRIPTS / "occurrences.py"
TRAVEL = SCRIPTS / "travel_check.py"
SKILL = SCRIPTS.parent
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com", "pat@example.org"],
         "working_hours": {"start": "09:00", "end": "17:00"},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]},
         "travel_policy": {"home": {"label": "Home", "address": "10 River St, Springfield"}, "places": [], "car": False,
                           "local_minutes": 15, "arrive_early_minutes": 15, "latest_return": "23:30", "block_title": "Travel",
                           "online": ["zoom", "google meet", "phone", "online", "virtual"]}}
WORK = {"id": "pat@example.com", "read": True, "timeZone": "America/New_York"}
HOME = {"id": "pat@example.org", "read": True, "timeZone": "America/New_York"}


def at(day: str, hhmm: str, offset: str = "-05:00", zone: str = "America/New_York") -> dict:
    return {"dateTime": f"{day}T{hhmm}:00{offset}", "timeZone": zone}


def me(answer: str = "accepted", email: str = "pat@example.com", **more) -> dict:
    return {"email": email, "displayName": "Pat Example", "self": True, "responseStatus": answer, **more}


def person(name: str, answer: str = "accepted", domain: str = "example.com", **more) -> dict:
    return {"email": f"{name.split()[0].lower()}@{domain}", "displayName": name, "responseStatus": answer, **more}


def room(name: str, answer: str = "accepted") -> dict:
    slug = "-".join(name.lower().split())
    return {"email": f"c_{slug}@resource.calendar.google.com", "displayName": name, "responseStatus": answer, "resource": True}


def event(ident: str, title: str, day: str, start: str, end: str, *people: dict, calendar: str = "pat@example.com",
          organizer=None, **more) -> dict:
    found = {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": list(people),
             "calendar": calendar, "status": "confirmed", "iCalUID": f"{ident}@example.com",
             "organizer": organizer or {"email": "pat@example.com", "self": True}}
    found.update(more)
    return found


def calendar_read(*events: dict, calendars=None, window=("2026-12-01", "2027-01-31")) -> dict:
    return {"window": {"from": window[0], "through": window[1]}, "calendars": calendars or [WORK], "events": list(events)}


class Desk:
    """One workspace's readiness folder and the principal's preferences, in a home of the test's own."""

    def __init__(self, tmp_path: Path, prefs=PREFS):
        self.tmp, self.store = tmp_path, tmp_path / "knowledge" / "meeting-readiness"
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(prefs), encoding="utf-8")
        self.reads = 0

    def save(self, read: dict) -> Path:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        return path

    def run(self, script: Path, *args, env=None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.tmp / "home"), "TZ": "America/New_York", **(env or {})})

    def occ(self, command: str, *args, by: str = "seat-claude", config: bool = True, env=None) -> subprocess.CompletedProcess:
        return self.run(OCCURRENCES, command, "--store", self.store, *(["--config", self.config] if config else []),
                        "--by", by, *args, env=env)

    def json(self, command: str, *args, code=(0,), **kwargs) -> dict:
        done = self.occ(command, *args, "--json", **kwargs)
        assert done.returncode in code and done.stdout.strip().startswith(("{", "[")), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def reconcile(self, read: dict, now: str, trigger: str = "day-start", **kwargs) -> dict:
        return self.json("reconcile", "--read", self.save(read), "--trigger", trigger, "--now", now, **kwargs)

    def show(self, now: str, *args) -> dict:
        return self.json("show", "--now", now, "--from", "2026-12-01", "--through", "2027-01-31", *args)

    def lines(self, journal: str) -> int:
        return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in (self.store / journal).glob("*.jsonl"))


def occurrence(found: dict, key: str) -> dict:
    return next(o for o in found["occurrences"] if o["key"] == key)


# ---- two same-day meetings share a title, and a reschedule crosses a consent boundary ------------------------------

AM = event("dr-am", "Design review", "2026-12-08", "10:00", "11:00", me(), person("Sam Taylor"), person("Jordan Rivers"),
           organizer={"email": "sam@example.com", "displayName": "Sam Taylor"})
PM = event("dr-pm", "Design review", "2026-12-08", "15:00", "16:00", me(), person("Jordan Rivers"),
           person("Casey Morgan", domain="client.example"))
BUDGET = event("bs-1", "Budget sync", "2026-12-09", "15:00", "15:30", me(), person("Riley Chen"))


def test_two_same_day_meetings_that_share_a_title_stay_two_and_a_reschedule_moves_one_and_is_complete_only_on_consent(tmp_path):
    """The acceptance row: changes target one occurrence; the organizer, audience and expected effect are verified;
    no change or contact is labeled complete without confirmation."""
    desk = Desk(tmp_path)
    first = desk.reconcile(calendar_read(AM, PM, BUDGET), "2026-12-07T07:30")
    assert sorted((c["key"], c["change"]) for c in first["changes"]) == [
        ("pat@example.com|bs-1", "new"), ("pat@example.com|dr-am", "new"), ("pat@example.com|dr-pm", "new")]

    by_title = desk.occ("change", "--title", "Design review", "--day", "2026-12-08", "--start", "2026-12-09T15:00",
                        "--end", "2026-12-09T16:00", "--now", "2026-12-07T08:00")
    assert by_title.returncode == 2 and by_title.stdout == ""           # a title is no identity: nothing is requested
    assert "pat@example.com|dr-am" in by_title.stderr and "pat@example.com|dr-pm" in by_title.stderr

    request = desk.json("change", "--key", "pat@example.com|dr-pm", "--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00",
                        "--why", "the client asked for Wednesday", "--now", "2026-12-07T08:00")
    assert request["id"].startswith("ch-") and request["state"] == "requested" and request["key"] == "pat@example.com|dr-pm"
    assert (request["from"]["start"], request["to"]["start"]) == ("2026-12-08T15:00:00-05:00", "2026-12-09T15:00:00-05:00")
    assert request["principal_organizes"] is True and "the principal's write" in request["action"]
    assert [(c["email"], c["state"]) for c in request["consent"]] == [("casey@client.example", "awaiting"),
                                                                      ("jordan@example.com", "awaiting")]
    assert [p["email"] for p in request["audience"]["people"] if p["outside"]] == ["casey@client.example"]
    assert request["effect"]["conflicts"] == ["pat@example.com|bs-1"] and request["effect"]["scope"] == "this occurrence"
    assert request["untouched"] == ["pat@example.com|dr-am"]           # the other Design review that day, named
    lines = desk.lines("occurrences")
    again = desk.json("change", "--key", "pat@example.com|dr-pm", "--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00",
                      "--why", "the client asked for Wednesday", "--now", "2026-12-07T08:05")
    assert again["id"] == request["id"] and desk.lines("occurrences") == lines  # the same request again records nothing

    moved = {**PM, "start": at("2026-12-09", "15:00"), "end": at("2026-12-09", "16:00"),
             "attendees": [me(), person("Jordan Rivers"), person("Casey Morgan", "needsAction", domain="client.example")]}
    second = desk.reconcile(calendar_read(AM, moved, BUDGET), "2026-12-07T12:00", trigger="sweep")
    assert [(c["key"], c["change"]) for c in second["changes"]] == [("pat@example.com|dr-pm", "moved")]
    state = next(r for r in second["requests"] if r["id"] == request["id"])
    assert state["state"] == "applied" and state["verified"] == {"time": True, "audience": True, "added": [], "removed": []}
    assert {c["email"]: c["state"] for c in state["consent"]} == {"casey@client.example": "awaiting",
                                                                  "jordan@example.com": "carried over"}
    text = desk.occ("show", "--now", "2026-12-07T12:01", "--from", "2026-12-07", "--through", "2026-12-10").stdout
    assert request["id"] in text and not any(word in text.lower() for word in ("confirmed", "complete", " done"))

    accepted = {**moved, "attendees": [me(), person("Jordan Rivers"), person("Casey Morgan", domain="client.example")]}
    third = desk.reconcile(calendar_read(AM, accepted, BUDGET), "2026-12-08T07:30")
    state = next(r for r in third["requests"] if r["id"] == request["id"])
    assert state["state"] == "applied"                                  # Jordan's acceptance came over from before the move
    assert {c["email"]: c["state"] for c in state["consent"]} == {"casey@client.example": "confirmed",
                                                                  "jordan@example.com": "carried over"}
    confirmed = desk.json("confirm", "--change", request["id"], "--who", "jordan@example.com", "--now", "2026-12-08T08:00",
                          "--evidence", "Jordan's reply, 2026-12-07 13:10: 'Wednesday at 3 works'")
    assert confirmed["state"] == "confirmed" and all(c["state"] == "confirmed" for c in confirmed["consent"])

    found = desk.show("2026-12-08T08:01")
    assert occurrence(found, "pat@example.com|dr-am")["start"] == "2026-12-08T10:00:00-05:00"  # never touched
    assert occurrence(found, "pat@example.com|dr-am")["changed_at"] == "2026-12-07T07:30:00-05:00"
    theirs = desk.json("change", "--key", "pat@example.com|dr-am", "--start", "2026-12-08T11:00", "--end", "2026-12-08T12:00",
                       "--now", "2026-12-08T08:10")
    assert theirs["principal_organizes"] is False and "Sam Taylor" in theirs["action"]  # Sam's to make; the principal proposes
    assert "sam@example.com" in [c["email"] for c in theirs["consent"]]


def test_an_acceptance_from_before_the_move_a_person_the_move_added_and_a_move_back_are_never_consent(tmp_path):
    """The first review's findings 2 and 9: an acceptance the provider carried through the move, a person the move added
    who never answered, a move back to the old time, and the same change asked again once one ended."""
    desk = Desk(tmp_path)
    pm = event("dr-pm", "Design review", "2026-12-08", "15:00", "16:00", me(), person("Casey Morgan", "needsAction", domain="client.example"))
    desk.reconcile(calendar_read(pm), "2026-12-07T07:30")
    to = ("--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00")
    request = desk.json("change", "--key", "pat@example.com|dr-pm", *to, "--now", "2026-12-07T08:00")

    def state_at(read: dict, now: str) -> dict:
        found = desk.reconcile(calendar_read(read), now, trigger="sweep")["requests"]
        return next(r for r in found if r["id"] == request["id"])
    old_yes = {**pm, "attendees": [me(), person("Casey Morgan", domain="client.example")]}  # Casey accepts the old time
    assert state_at(old_yes, "2026-12-07T10:00")["state"] == "requested"
    moved = {**old_yes, "start": at("2026-12-09", "15:00"), "end": at("2026-12-09", "16:00"),
             "attendees": [*old_yes["attendees"], person("Riley Chen", "needsAction", domain="rival.example")]}
    state = state_at(moved, "2026-12-07T12:00")  # the provider kept Casey's answer, and the move added Riley
    assert state["state"] == "applied" and state["verified"] == {"time": True, "audience": False, "added": ["riley@rival.example"],
                                                                 "removed": []}
    assert {c["email"]: c["state"] for c in state["consent"]} == {"casey@client.example": "carried over",
                                                                  "riley@rival.example": "awaiting"}
    text = desk.occ("show", "--now", "2026-12-07T12:01", "--from", "2026-12-07", "--through", "2026-12-10").stdout
    assert "the audience differs from the plan (+ riley@rival.example)" in text and "may be from before the move" in text
    assert state_at({**moved, "start": pm["start"], "end": pm["end"]}, "2026-12-07T14:00")["state"] == "requested"  # moved back
    desk.reconcile(calendar_read({**moved, "start": at("2026-12-10", "15:00"), "end": at("2026-12-10", "16:00")}),
                   "2026-12-07T15:00", trigger="sweep")
    assert next(r for r in desk.show("2026-12-07T15:01")["requests"] if r["id"] == request["id"])["state"] == "differs"
    unanswered = {**moved, "attendees": [me(), person("Casey Morgan", "needsAction", domain="client.example"),
                                         person("Riley Chen", "needsAction", domain="rival.example")]}
    assert state_at(unanswered, "2026-12-07T16:00")["state"] == "applied"  # at the new time again: a first look once more
    yes = {**moved, "attendees": [me(), person("Casey Morgan", domain="client.example"), person("Riley Chen", domain="rival.example")]}
    assert state_at(yes, "2026-12-07T17:00")["state"] == "confirmed"  # each person now on it accepted after the move
    desk.reconcile(calendar_read({**yes, "start": pm["start"], "end": pm["end"]}), "2026-12-08T07:30")  # later moved back
    again = desk.json("change", "--key", "pat@example.com|dr-pm", *to, "--now", "2026-12-08T08:00")
    assert again["id"] != request["id"] and again["state"] == "requested"  # a new request, never the finished one


def test_a_read_older_than_the_last_is_refused_and_one_run_records_each_read_and_each_gone_once(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile({**calendar_read(AM, PM, calendars=[WORK, HOME]), "read_at": "2026-12-07T14:00:00Z"}, "2026-12-07T09:10")
    assert {c["account"] for c in desk.show("2026-12-07T09:11")["calendars"]} == {"pat@example.com", "pat@example.org"}
    older = {**calendar_read(AM), "read_at": "2026-12-07T13:00:00Z"}  # read at 08:00, before the 09:00 read above
    done = desk.occ("reconcile", "--read", desk.save(older), "--trigger", "day-start", "--now", "2026-12-07T09:15")
    assert done.returncode == 2 and "would move the inventory back" in done.stderr and done.stdout == ""
    lines = desk.lines("occurrences")
    twice = desk.json("reconcile", "--read", desk.save(calendar_read(AM)), "--read", desk.save(calendar_read(AM)), "--trigger",
                      "sweep", "--now", "2026-12-07T09:30")
    assert [(c["key"], c["change"]) for c in twice["changes"]] == [("pat@example.com|dr-pm", "gone")]
    assert desk.lines("occurrences") == lines + 2  # one read and one gone, however many reads say so

    sweep = desk.save({**calendar_read(AM), "read_at": "2026-12-07T09:50"})  # saved at 09:50, reconciled after what follows
    coverage = [(c["account"], c["read_at"], c["through"]) for c in desk.show("2026-12-07T09:51")["calendars"]]
    call = event("pc-1", "Pricing call", "2026-12-08", "13:00", "13:30", me("needsAction"), person("Dana Fox", domain="partner.example"),
                 organizer={"email": "dana@partner.example", "displayName": "Dana Fox"})
    invited = desk.reconcile({**calendar_read(call, window=("2026-12-08", "2026-12-08")), "read_at": "2026-12-07T09:56"},
                             "2026-12-07T09:56", trigger="invitation")
    assert [(c["key"], c["change"]) for c in invited["changes"]] == [("pat@example.com|pc-1", "new")]
    later = {**AM, "start": at("2026-12-08", "11:00"), "end": at("2026-12-08", "12:00")}
    desk.reconcile({**calendar_read(later, window=("2026-12-08", "2026-12-08")), "read_at": "2026-12-07T09:57"}, "2026-12-07T09:57",
                   trigger="amendment")
    assert [(c["account"], c["read_at"], c["through"]) for c in desk.show("2026-12-07T09:58")["calendars"]] == coverage
    done = desk.occ("reconcile", "--read", sweep, "--trigger", "sweep", "--now", "2026-12-07T10:00")  # older than both
    assert done.returncode == 2 and "would move the inventory back" in done.stderr and done.stdout == ""
    found = desk.show("2026-12-07T10:01")
    assert occurrence(found, "pat@example.com|pc-1")["attendance"] == "conditional"  # never marked gone by the older read
    assert occurrence(found, "pat@example.com|dr-am")["start"] == "2026-12-08T11:00:00-05:00"  # never moved back


def test_two_machines_each_record_a_consent_and_both_stand_once_their_journals_meet(tmp_path):
    """The first review's finding 10: an update made on one Mac before the other's journal arrived carried every
    consent it knew, so the later one undid the other Mac's confirmation."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(AM, PM, BUDGET), "2026-12-07T07:30")
    request = desk.json("change", "--key", "pat@example.com|dr-pm", "--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00",
                        "--now", "2026-12-07T08:00")
    moved = {**PM, "start": at("2026-12-09", "15:00"), "end": at("2026-12-09", "16:00"),
             "attendees": [me(), person("Jordan Rivers", "needsAction"), person("Casey Morgan", "needsAction", domain="client.example")]}
    desk.reconcile(calendar_read(AM, moved, BUDGET), "2026-12-07T12:00", trigger="sweep")
    yes = {**moved, "attendees": [me(), person("Jordan Rivers", "needsAction"), person("Casey Morgan", domain="client.example")]}
    desk.reconcile(calendar_read(AM, yes, BUDGET), "2026-12-07T12:20", trigger="sweep")  # this Mac sees Casey's
    reply = ("--change", request["id"], "--who", "jordan@example.com", "--evidence", "Jordan's reply, 12:10: 'Wednesday works'")
    desk.json("confirm", *reply, "--now", "2026-12-07T12:10", env={"SYNTHESIS_HOST": "the-other-mac"})  # synced in after
    assert len(list((desk.store / "occurrences").glob("*.jsonl"))) == 2
    final = desk.json("confirm", *reply, "--now", "2026-12-07T12:30")
    assert final["state"] == "confirmed" and [c["state"] for c in final["consent"]] == ["confirmed", "confirmed"]


SYNC = event("ds-1", "Design sync", "2026-12-08", "15:00", "16:00", me(), person("Jordan Rivers"))


def test_a_reply_on_one_mac_stands_against_the_other_macs_first_look_and_never_confirms_a_move_taken_back(tmp_path):
    """The second review's finding 2, on two Macs whose journals meet as git brings them: a first look at the move on a
    Mac that had not seen the other's reply wrote the consent back to 'carried over', and a confirm wrote its own Mac's
    stale request state, so a move the organizer had taken back read as confirmed."""
    macs = {}
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        macs[name] = Desk(tmp_path / name)
    host = {name: {"SYNTHESIS_HOST": f"mac-{name}"} for name in macs}

    def pull(to: str, frm: str) -> None:
        """`to` receives `frm`'s own journal file, as a git pull brings it."""
        (macs[to].store / "occurrences").mkdir(parents=True, exist_ok=True)
        for f in (macs[frm].store / "occurrences").glob(f"mac-{frm}-*.jsonl"):
            shutil.copy(f, macs[to].store / "occurrences" / f.name)

    def requests(name: str, now: str) -> dict:
        return {r["id"]: (r["state"], {c["email"]: c["state"] for c in r["consent"]}) for r in macs[name].show(now)["requests"]}
    review = event("rv-2", "Roadmap review", "2026-12-08", "13:00", "14:00", me(), person("Jordan Rivers"),
                   person("Casey Morgan", "needsAction", domain="client.example"))
    a, b = macs["a"], macs["b"]
    a.reconcile(calendar_read(SYNC, review), "2026-12-07T07:30", env=host["a"])
    first = a.json("change", "--key", "pat@example.com|ds-1", "--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00",
                   "--now", "2026-12-07T08:00", env=host["a"])["id"]
    second = a.json("change", "--key", "pat@example.com|rv-2", "--start", "2026-12-09T13:00", "--end", "2026-12-09T14:00",
                    "--now", "2026-12-07T08:01", env=host["a"])["id"]
    pull("b", "a")
    reply = ("--change", first, "--who", "jordan@example.com", "--evidence", "Jordan, 09:10: 'Wednesday works'")
    assert b.json("confirm", *reply, "--now", "2026-12-07T09:15", env=host["b"])["state"] == "requested"  # B has not seen the move
    pm_wed = {**SYNC, "start": at("2026-12-09", "15:00"), "end": at("2026-12-09", "16:00")}
    review_wed = {**review, "start": at("2026-12-09", "13:00"), "end": at("2026-12-09", "14:00")}
    a.reconcile(calendar_read(pm_wed, review_wed), "2026-12-07T09:30", trigger="sweep", env=host["a"])  # A sees the move first
    assert requests("a", "2026-12-07T09:31")[first] == ("applied", {"jordan@example.com": "carried over"})
    pull("a", "b")
    assert first not in requests("a", "2026-12-07T09:40")  # Jordan's reply stands: confirmed, so no longer open
    lines = a.lines("occurrences")
    assert a.json("confirm", *reply, "--now", "2026-12-07T09:45", env=host["a"])["state"] == "confirmed"
    assert a.lines("occurrences") == lines  # the same reply again: nothing to write

    yes = {**review_wed, "attendees": [me(), person("Jordan Rivers"), person("Casey Morgan", domain="client.example")]}
    a.reconcile(calendar_read(pm_wed, yes), "2026-12-07T10:00", trigger="sweep", env=host["a"])  # Casey accepts after the move
    pull("b", "a")
    back = {**yes, "start": review["start"], "end": review["end"]}
    a.reconcile(calendar_read(pm_wed, back), "2026-12-07T10:30", trigger="sweep", env=host["a"])  # the organizer puts it back
    late = ("--change", second, "--who", "jordan@example.com", "--evidence", "Jordan, 10:35: 'Wednesday works for the roadmap too'")
    b.json("confirm", *late, "--now", "2026-12-07T10:40", env=host["b"])  # B has not seen it put back
    pull("a", "b")
    pull("b", "a")
    for name in macs:  # once the journals meet, both Macs say what the calendar says
        assert requests(name, "2026-12-07T10:50")[second] == ("requested", {"casey@client.example": "confirmed",
                                                                            "jordan@example.com": "confirmed"})
    listed = a.reconcile(calendar_read(pm_wed, back), "2026-12-07T11:00", trigger="sweep", env=host["a"])["requests"]
    assert [(r["id"], r["state"], r["now_at"]) for r in listed] == [(second, "requested", "2026-12-08T13:00:00-05:00")]


def test_a_decline_on_the_calendar_after_a_reply_takes_it_back_and_a_change_no_one_must_consent_to_completes_once_applied(tmp_path):
    """The second review's findings 6 and 7: a consent confirmed in a reply never looked at the calendar again, and a
    change that needed no one's consent stayed applied and open."""
    desk = Desk(tmp_path)
    town = event("th-1", "Town hall", "2026-12-08", "11:00", "12:00", me(), person("Jordan Rivers", optional=True),
                 person("Casey Morgan", optional=True))
    desk.reconcile(calendar_read(SYNC, town), "2026-12-07T07:30")
    request = desk.json("change", "--key", "pat@example.com|ds-1", "--start", "2026-12-09T15:00", "--end", "2026-12-09T16:00",
                        "--now", "2026-12-07T08:00")
    reply = ("--change", request["id"], "--who", "jordan@example.com", "--evidence", "Jordan, 08:30: 'Wednesday works'")
    desk.json("confirm", *reply, "--now", "2026-12-07T08:35")
    hall = desk.json("change", "--key", "pat@example.com|th-1", "--start", "2026-12-09T11:00", "--end", "2026-12-09T12:00",
                     "--now", "2026-12-07T08:40")
    assert (hall["state"], hall["consent"]) == ("requested", [])  # every guest optional: no one's consent is needed
    no = {**SYNC, "start": at("2026-12-09", "15:00"), "end": at("2026-12-09", "16:00"), "attendees": [me(), person("Jordan Rivers", "declined")]}
    moved = {**town, "start": at("2026-12-09", "11:00"), "end": at("2026-12-09", "12:00")}
    found = {r["id"]: r for r in desk.reconcile(calendar_read(no, moved), "2026-12-07T12:00", trigger="sweep")["requests"]}
    assert found[request["id"]]["state"] == "applied"
    assert [(c["email"], c["state"]) for c in found[request["id"]]["consent"]] == [("jordan@example.com", "declined")]
    assert hall["id"] not in {r["id"] for r in desk.show("2026-12-07T12:01")["requests"]}  # confirmed once applied
    lines = desk.lines("occurrences")
    again = desk.occ("confirm", *reply, "--now", "2026-12-07T12:05")  # the old reply cannot speak over the later decline
    assert again.returncode == 2 and "declined the new time on the calendar after that reply" in again.stderr
    assert desk.lines("occurrences") == lines
    since = ("--change", request["id"], "--who", "jordan@example.com", "--evidence", "Jordan, 12:20: 'declined by mistake, I will be there'")
    assert desk.json("confirm", *since, "--now", "2026-12-07T12:25")["state"] == "confirmed"
    assert desk.reconcile(calendar_read(no, moved), "2026-12-07T13:00", trigger="sweep")["requests"] == []  # it stands over that decline


def test_an_all_day_occurrence_moves_by_days(tmp_path):
    desk = Desk(tmp_path)
    offsite = {**event("os-1", "Team offsite", "2026-12-08", "09:00", "17:00", me(), person("Jordan Rivers")),
               "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-09"}}
    desk.reconcile(calendar_read(offsite), "2026-12-07T07:30")
    timed = desk.occ("change", "--key", "pat@example.com|os-1", "--start", "2026-12-09T09:00", "--end", "2026-12-09T17:00",
                     "--now", "2026-12-07T08:00")
    assert timed.returncode == 2 and "whole days" in timed.stderr
    request = desk.json("change", "--key", "pat@example.com|os-1", "--start", "2026-12-09", "--end", "2026-12-09", "--now", "2026-12-07T08:00")
    moved = {**offsite, "start": {"date": "2026-12-09"}, "end": {"date": "2026-12-10"}}
    found = desk.reconcile(calendar_read(moved), "2026-12-07T12:00", trigger="sweep")["requests"]
    state = next(r for r in found if r["id"] == request["id"])
    assert (state["state"], state["to"]) == ("applied", {"start": "2026-12-09", "end": "2026-12-09"})


def test_a_change_request_waits_while_its_occurrence_is_missing_from_a_narrow_read_and_ends_only_when_cancelled(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(AM, PM, BUDGET), "2026-12-07T07:30")
    request = desk.json("change", "--key", "pat@example.com|dr-pm", "--start", "2026-12-14T15:00", "--end", "2026-12-14T16:00",
                        "--now", "2026-12-07T08:00")
    swept = desk.reconcile(calendar_read(AM, BUDGET, window=("2026-12-07", "2026-12-09")), "2026-12-07T14:00", trigger="sweep")
    assert next(r for r in swept["requests"] if r["id"] == request["id"])["state"] == "requested"  # moved past the sweep's days
    moved = {**PM, "start": at("2026-12-14", "15:00"), "end": at("2026-12-14", "16:00")}
    later = desk.reconcile(calendar_read(AM, moved, BUDGET), "2026-12-08T07:30")
    assert next(r for r in later["requests"] if r["id"] == request["id"])["state"] == "applied"
    desk.reconcile(calendar_read(AM, {**moved, "status": "cancelled"}, BUDGET), "2026-12-08T09:00")
    assert request["id"] not in [r["id"] for r in desk.show("2026-12-08T09:01")["requests"]]  # superseded: no longer open


# ---- a vendor's phone room on the calendar while the host says remote ----------------------------------------------

RAW = "Northwind HQ, Phone Room 3B\n200 Example Street, Springfield"
VENDOR = event("vo-1", "Vendor onboarding", "2026-12-10", "11:00", "12:00", me(), person("Dana Fox", domain="northwind.example"),
               organizer={"email": "dana@northwind.example", "displayName": "Dana Fox"}, location=RAW,
               description="Agenda\n- Account setup\n- Data import\n\nDial in: +1 555 0100")
LUNCH = event("pl-1", "Partner lunch", "2026-12-10", "13:00", "14:00", me(), person("Riley Chen"),
              location="Harbor Grill, 45 Pier Road, Springfield")
DINNER = event("cd-1", "Client dinner", "2026-12-10", "19:00", "21:00", me(), person("Casey Morgan", domain="client.example"),
               location="The Grand Bistro, 12 Main Street, Springfield")


def test_a_vendor_phone_room_keeps_its_raw_location_and_travel_follows_the_hosts_word_that_the_principal_attends_remotely(tmp_path):
    desk = Desk(tmp_path)
    declined = {**DINNER, "attendees": [me("declined"), person("Casey Morgan", domain="client.example")]}
    desk.reconcile(calendar_read(VENDOR, LUNCH, declined), "2026-12-09T07:30")
    events = desk.save(calendar_read(VENDOR, LUNCH, DINNER))  # read later, after the principal accepted the dinner again
    before = desk.run(TRAVEL, "--events", events, "--config", desk.config, "--today", "2026-12-09", "--json")
    assert before.returncode == 1 and json.loads(before.stdout)["in_person"] == 3  # the room's address reads as a trip

    source = "email from Dana Fox, 2026-12-01 10:02: 'we will all join remotely; the phone room is our own team's'"
    said = desk.json("attend", "--key", "pat@example.com|vo-1", "--mode", "remote", "--source", source,
                     "--said-by", "Dana Fox, the host", "--now", "2026-12-09T07:40")
    assert said["mode"] == "remote" and said["source"] == source
    found = occurrence(desk.show("2026-12-09T07:41"), "pat@example.com|vo-1")
    assert found["location"] == RAW                                    # the calendar's words, byte for byte
    assert found["evidence"] == {"mode": "remote", "source": source, "said_by": "Dana Fox, the host"}
    assert found["travel"].startswith("none: the principal attends remotely") and "Dana Fox, the host" in found["travel"]
    assert found["attended"] is None                                   # the calendar and the host's word prove no attendance

    after = desk.run(TRAVEL, "--events", events, "--config", desk.config, "--today", "2026-12-09", "--inventory", desk.store, "--json")
    report = json.loads(after.stdout)
    assert after.returncode == 1 and report["in_person"] == 2  # the lunch, and the dinner the read says the principal goes to
    assert [e["summary"] for e in report["events"]] == ["Partner lunch", "Client dinner"]
    remote = report["not_in_person"]
    assert [(r["summary"], r["start"]) for r in remote] == [("Vendor onboarding", "2026-12-10T11:00:00-05:00")]
    assert "remote" in remote[0]["why"] and source in remote[0]["why"]
    rows = [json.loads(row) for f in (desk.store / "occurrences").glob("*.jsonl") for row in f.read_text(encoding="utf-8").splitlines()]
    assert [r["record"]["location"] for r in rows if r.get("kind") == "occurrence" and r["key"] == "pat@example.com|vo-1"] == [RAW]


# ---- a person, a reserved room and a private busy mirror ------------------------------------------------------------

def test_a_person_a_reserved_room_and_a_private_busy_mirror_are_told_apart(tmp_path):
    desk = Desk(tmp_path)
    planning = event("pl-9", "Planning", "2026-12-07", "13:00", "14:00", me(), person("Jordan Rivers"), room("Conference Room 4A"))
    mirror = event("busy-1", "Busy", "2026-12-07", "13:00", "14:00", calendar="pat@example.org", visibility="private",
                   organizer={"email": "pat@example.org", "self": True})
    stray = event("busy-2", "Busy", "2026-12-07", "16:00", "17:00", calendar="pat@example.org", visibility="private",
                  organizer={"email": "pat@example.org", "self": True})
    london = {**event("ld-1", "London check-in", "2026-12-07", "15:00", "15:30", me(), person("Morgan Lee", domain="example.co.uk")),
              "start": at("2026-12-07", "20:00", "+00:00", "Europe/London"), "end": at("2026-12-07", "20:30", "+00:00", "Europe/London")}
    found = desk.reconcile(calendar_read(planning, mirror, stray, london, calendars=[WORK, HOME]), "2026-12-07T07:30")
    assert found["mirrors"] == [{"key": "pat@example.org|busy-1", "of": "pat@example.com|pl-9"},
                                {"key": "pat@example.org|busy-2", "of": None}]
    shown = desk.show("2026-12-07T07:31")
    plan = occurrence(shown, "pat@example.com|pl-9")
    assert [p["email"] for p in plan["people"]] == ["jordan@example.com"]
    assert plan["rooms"] == [{"email": "c_conference-room-4a@resource.calendar.google.com", "name": "Conference Room 4A",
                              "response": "accepted"}]
    assert plan["attendance"] == "planned" and plan["conflicts"] == []   # its own mirror is no collision
    assert (occurrence(shown, "pat@example.org|busy-1")["attendance"], occurrence(shown, "pat@example.org|busy-1")["mirror_of"]) == (
        "mirror", "pat@example.com|pl-9")
    loose = occurrence(shown, "pat@example.org|busy-2")
    assert loose["attendance"] == "mirror" and loose["mirror_of"] is None and "no calendar read" in loose["why"]
    abroad = occurrence(shown, "pat@example.com|ld-1")
    assert (abroad["start"], abroad["zone"]) == ("2026-12-07T15:00:00-05:00", "Europe/London")
    assert [(c["account"], c["zone"]) for c in shown["calendars"]] == [("pat@example.com", "America/New_York"),
                                                                       ("pat@example.org", "America/New_York")]


def test_explicit_empty_mirror_title_preference_keeps_a_personal_booking_in_the_inventory(tmp_path):
    desk = Desk(tmp_path, prefs={**PREFS, "calendar_guardian": {"mirror_titles": []}})
    held = event("busy-1", "Busy", "2026-12-07", "13:00", "14:00", calendar="pat@example.org", visibility="private",
                 organizer={"email": "pat@example.org", "self": True})
    report = desk.reconcile(calendar_read(held, calendars=[HOME]), "2026-12-07T07:30")
    assert report["mirrors"] == []
    assert occurrence(desk.show("2026-12-07T07:31"), "pat@example.org|busy-1")["attendance"] == "own"


# ---- links by provider id, never by title ----------------------------------------------------------------------------

def test_a_moved_recurring_instance_and_one_meeting_on_two_calendars_link_by_provider_id_and_never_by_title(tmp_path):
    desk = Desk(tmp_path)
    series = {"recurringEventId": "ts", "iCalUID": "ts@example.com", "originalStartTime": at("2026-12-08", "10:00")}
    work = event("ts_20261208T150000Z", "Team sync", "2026-12-08", "10:00", "10:30", me(), person("Jordan Rivers"), **series)
    home = {**work, "calendar": "pat@example.org", "attendees": [me(email="pat@example.org"), person("Jordan Rivers")]}
    lookalike = event("zz-9", "Team sync", "2026-12-08", "10:00", "10:30", me(), person("Sam Taylor"))
    desk.reconcile(calendar_read(work, home, lookalike, calendars=[WORK, HOME]), "2026-12-07T07:30")
    shown = desk.show("2026-12-07T07:31")
    first = occurrence(shown, "pat@example.com|ts_20261208T150000Z")
    assert first["series"] == "ts" and first["primary"] == first["key"]
    assert first["copies"] == ["pat@example.org|ts_20261208T150000Z"] and first["conflicts"] == ["pat@example.com|zz-9"]
    assert occurrence(shown, "pat@example.org|ts_20261208T150000Z")["primary"] == first["key"]
    assert occurrence(shown, "pat@example.com|zz-9")["looks_like"] == ["pat@example.com|ts_20261208T150000Z"]

    later = {"start": at("2026-12-08", "11:00"), "end": at("2026-12-08", "11:30")}
    moved = desk.reconcile(calendar_read({**work, **later}, {**home, **later}, lookalike, calendars=[WORK, HOME]), "2026-12-07T12:00")
    assert sorted((c["key"], c["change"]) for c in moved["changes"]) == [
        ("pat@example.com|ts_20261208T150000Z", "moved"), ("pat@example.org|ts_20261208T150000Z", "moved")]
    assert all("from 2026-12-08T10:00" in " ".join(c["what"]) for c in moved["changes"])
    assert occurrence(desk.show("2026-12-07T12:01"), "pat@example.com|zz-9")["looks_like"] == []
    weekly = [event(f"wk_{day}", "Weekly sync", f"2026-12-{day}", "09:00", "09:30", me(), person("Sam Taylor"),
                    iCalUID="wk@example.com", recurringEventId="wk") for day in ("09", "16")]  # read with no original start
    desk.reconcile(calendar_read(*weekly), "2026-12-07T13:00", trigger="invitation")
    shown = desk.show("2026-12-07T13:01")
    assert [(occurrence(shown, k)["primary"], occurrence(shown, k)["copies"]) for k in ("pat@example.com|wk_09", "pat@example.com|wk_16")] == [
        ("pat@example.com|wk_09", []), ("pat@example.com|wk_16", [])]  # two instances, never one meeting's copies


# ---- the journal: a retry records nothing; declines, cancellations and gone meetings are recorded --------------------

def test_a_second_reconcile_of_the_same_read_records_nothing_and_declines_cancellations_and_gaps_are_recorded(tmp_path):
    desk = Desk(tmp_path)
    one = event("rr-1", "Roadmap review", "2026-12-08", "09:00", "10:00", me(), person("Sam Taylor"),
                organizer={"email": "sam@example.com", "displayName": "Sam Taylor"})
    two = event("vd-1", "Vendor demo", "2026-12-08", "11:00", "12:00", me(), person("Casey Morgan", domain="client.example"))
    three = event("hs-1", "Hiring sync", "2026-12-08", "14:00", "14:30", me(), person("Jordan Rivers"))
    read = calendar_read(one, two, three)
    desk.reconcile(read, "2026-12-07T07:30")
    lines = desk.lines("occurrences")
    retry = desk.reconcile(read, "2026-12-07T07:45")
    assert retry["changes"] == [] and retry["unchanged"] == 3 and desk.lines("occurrences") == lines

    declined = {**one, "attendees": [me("declined"), person("Sam Taylor")]}
    cancelled = {**two, "status": "cancelled"}
    after = desk.reconcile(calendar_read(declined, cancelled), "2026-12-07T18:00", trigger="day-close")
    assert sorted((c["key"], c["change"]) for c in after["changes"]) == [
        ("pat@example.com|hs-1", "gone"), ("pat@example.com|rr-1", "declined"), ("pat@example.com|vd-1", "cancelled")]
    shown = desk.show("2026-12-07T18:01")
    assert [(o["key"], o["attendance"]) for o in shown["occurrences"]] == [
        ("pat@example.com|rr-1", "declined"), ("pat@example.com|vd-1", "cancelled"), ("pat@example.com|hs-1", "gone")]
    lines = desk.lines("occurrences")
    morning = desk.reconcile(calendar_read(declined, cancelled), "2026-12-08T06:00")  # the same calendar, read again the next day
    assert morning["changes"] == [] and desk.lines("occurrences") == lines + 1  # one entry, the read, so its freshness is known

    unread = calendar_read(calendars=[{"id": "pat@example.com", "read": False, "error": "the sign-in expired"}])
    done = desk.occ("reconcile", "--read", desk.save(unread), "--trigger", "day-start", "--now", "2026-12-08T07:30")
    assert done.returncode == 2 and "GAP" in done.stdout and "unknown, not none" in done.stdout
    assert not [line for line in done.stdout.splitlines() if line.startswith("GONE")]  # an unread calendar says nothing of its meetings
    assert [o["attendance"] for o in desk.show("2026-12-08T07:31")["occurrences"]] == ["declined", "cancelled", "gone"]


def test_an_invitation_read_names_its_own_events_and_concludes_nothing_of_the_rest(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(AM, PM, BUDGET), "2026-12-07T07:30")
    invite = event("nw-1", "Pricing call", "2026-12-08", "12:00", "12:30", me("needsAction"), person("Dana Fox", domain="partner.example"),
                   organizer={"email": "dana@partner.example", "displayName": "Dana Fox"})
    found = desk.reconcile(calendar_read(invite, window=("2026-12-08", "2026-12-08")), "2026-12-07T09:00", trigger="invitation")
    assert [(c["key"], c["change"]) for c in found["changes"]] == [("pat@example.com|nw-1", "new")]
    assert occurrence(desk.show("2026-12-07T09:01"), "pat@example.com|nw-1")["attendance"] == "conditional"


# ---- what cannot be read is refused, and nothing is recorded ---------------------------------------------------------

@pytest.mark.parametrize("case", ["no id", "no calendar in a read of two", "not json", "no preferences", "no timezone",
                                  "an unknown key to attend", "an unknown key to change", "a mode that is none"])
def test_what_cannot_be_read_is_refused_in_one_line_and_nothing_is_recorded(tmp_path, case):
    desk = Desk(tmp_path, prefs={k: v for k, v in PREFS.items() if k != "timezone"} if case == "no timezone" else PREFS)
    if case in ("an unknown key to attend", "an unknown key to change", "a mode that is none"):
        desk.reconcile(calendar_read(PM), "2026-12-07T07:30")
    lines = desk.lines("occurrences") if (desk.store / "occurrences").is_dir() else 0
    nameless = {k: v for k, v in PM.items() if k != "id"}
    homeless = {k: v for k, v in PM.items() if k != "calendar"}
    args = {
        "no id": ("reconcile", "--read", desk.save(calendar_read(nameless)), "--trigger", "day-start"),
        "no calendar in a read of two": ("reconcile", "--read", desk.save(calendar_read(homeless, calendars=[WORK, HOME])),
                                         "--trigger", "day-start"),
        "not json": ("reconcile", "--read", desk.tmp / "broken.json", "--trigger", "day-start"),
        "no preferences": ("reconcile", "--read", desk.save(calendar_read(PM)), "--trigger", "day-start"),
        "no timezone": ("reconcile", "--read", desk.save(calendar_read(PM)), "--trigger", "day-start"),
        "an unknown key to attend": ("attend", "--key", "pat@example.com|nope", "--mode", "remote", "--source", "x", "--said-by", "y"),
        "an unknown key to change": ("change", "--key", "pat@example.com|nope", "--start", "2026-12-09T10:00", "--end", "2026-12-09T11:00"),
        "a mode that is none": ("attend", "--key", "pat@example.com|dr-pm", "--mode", "maybe", "--source", "x", "--said-by", "y"),
    }[case]
    (desk.tmp / "broken.json").write_text("{calendars", encoding="utf-8")
    done = desk.occ(*args, "--now", "2026-12-07T08:00", config=case != "no preferences")
    assert done.returncode == 2 and done.stdout == "" and "Traceback" not in done.stderr, (case, done.stderr)
    assert len(done.stderr.strip().splitlines()) == 1 and done.stderr.startswith("occurrences: "), (case, done.stderr)
    assert (desk.lines("occurrences") if (desk.store / "occurrences").is_dir() else 0) == lines, case


# ---- the skill tells an agent to run it ------------------------------------------------------------------------------

def test_the_skill_names_the_inventory_its_commands_and_what_it_owns():
    reference = (SKILL / "references" / "forward-inventory.md").read_text(encoding="utf-8")
    text = " ".join(reference.split())
    for words in ("occurrences.py reconcile", "occurrences.py show", "occurrences.py attend", "occurrences.py change",
                  "occurrences.py confirm", "--trigger", "invitation", "amendment", "day-start", "day-close", "weekly-review",
                  "provider occurrence id", "a reserved room", "private busy mirror", "conditional", "carried over",
                  "never by title", "travel_check.py", "--inventory", "append-only", "readiness.md", "lead_times.py"):
        assert words in text, words
    contents = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("## Contents")[1]
    assert "references/forward-inventory.md" in contents
    guardian = " ".join((SKILL / "references" / "calendar-guardian.md").read_text(encoding="utf-8").split())
    assert "forward-inventory.md" in guardian and "mirror_titles" in guardian
    travel = " ".join((SKILL / "references" / "in-person-travel.md").read_text(encoding="utf-8").split())
    assert "--inventory" in travel
