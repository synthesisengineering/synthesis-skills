"""Backward planning: when must each piece of a meeting's work start, so that others have it when they need it.

R13 (2026-11-30, the principal's request through the operations seat), requirements 2, 7 and 11. The rituals own
multi-day review, deadlines and escalation: `lead_times.py` reads the Chief of Staff's forward inventory
(`occurrences.py`) and meeting prep's records (`readiness.py`) and plans each deliverable back from its decision date
through the readers' reading time, each owner's own time zone, holidays and review or approval windows, to a latest
practical start; it scans at least a week at a day-start and several weeks at the weekly review, extended by the
longest known dependency, recalculates on new evidence, groups live blockers by owner and never proposes the same nudge
twice. It writes only its own schedule. These tests run the three scripts as the rituals run them, and once as Claude
Code and once as Codex would call them. Every person and meeting here is invented. Committed before the script.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
LEAD = SCRIPTS / "lead_times.py"
SKILL = SCRIPTS.parent
SKILLS = SKILL.parent
OCCURRENCES = SKILLS / "synthesis-chief-of-staff" / "scripts" / "occurrences.py"
READINESS = SKILLS / "synthesis-meeting-prep" / "scripts" / "readiness.py"
WS = "desk"
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com", "pat@example.org"],
         "working_hours": {"start": "09:00", "end": "17:00"},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}
WORK = {"id": "pat@example.com", "read": True, "timeZone": "America/New_York"}
SAM = {"email": "sam@example.com", "displayName": "Sam Taylor"}


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def me(answer: str = "accepted", email: str = "pat@example.com") -> dict:
    return {"email": email, "displayName": "Pat Example", "self": True, "responseStatus": answer}


def person(name: str, answer: str = "accepted", domain: str = "example.com") -> dict:
    return {"email": f"{name.split()[0].lower()}@{domain}", "displayName": name, "responseStatus": answer}


def event(ident: str, title: str, day: str, start: str, end: str, *people: dict, organizer=None, **more) -> dict:
    return {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": list(people),
            "calendar": "pat@example.com", "status": "confirmed", "iCalUID": f"{ident}@example.com",
            "organizer": organizer or {"email": "pat@example.com", "self": True}, **more}


def calendar_read(*events: dict, calendars=None, through: str = "2027-01-31") -> dict:
    return {"window": {"from": "2026-12-01", "through": through}, "calendars": calendars or [WORK], "events": list(events)}


def step(*words: str) -> tuple:
    """The words of `readiness.py require` for one step: its id, kind, owner, days and what comes after it."""
    ident, kind, owner, days, before = words
    return ("--id", ident, "--kind", kind, "--owner", owner, "--days", days, "--before", before,
            "--owes", f"{ident} of the work", "--source", f"the request for {ident}, 2026-11-30",
            "--consequence", f"without {ident} the work arrives late", "--meanwhile", f"prepare what {ident} needs")


class Desk:
    """A workspace's readiness folder, its ritual settings and the principal's preferences, in a home of the test's
    own. `client` is how a harness calls the scripts: its interpreter flags, folder and environment."""

    def __init__(self, tmp_path: Path, holidays=("2026-12-25", "2027-01-01"), client=None):
        self.tmp, self.store = tmp_path, tmp_path / "knowledge" / "meeting-readiness"
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(PREFS), encoding="utf-8")
        state = tmp_path / "rituals"
        state.mkdir(exist_ok=True)
        (state / "config.json").write_text(json.dumps({"workspaces": {WS: {"non_working_dates": list(holidays)}}}), encoding="utf-8")
        self.client = client or {"flags": ["-s"], "cwd": None, "env": {"TZ": "America/New_York"}}
        self.env = {**os.environ, "HOME": str(tmp_path / "home"), "RITUAL_STATE_DIR": str(state), **self.client["env"]}
        self.reads = 0

    def run(self, script: Path, command: str, *args, by: str = "seat-claude") -> subprocess.CompletedProcess:
        extra = ["--workspace", WS] if script == LEAD and command == "plan" else []
        return subprocess.run([sys.executable, *self.client["flags"], str(script), command, "--store", str(self.store),
                               "--config", str(self.config), "--by", by, *extra, *map(str, args)],
                              capture_output=True, text=True, env=self.env, cwd=self.client["cwd"] or str(self.tmp))

    def json(self, script: Path, command: str, *args, code: int = 0, **kwargs) -> dict:
        done = self.run(script, command, *args, "--json", **kwargs)
        assert done.returncode == code and done.stdout.strip().startswith("{"), (script.name, done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def reconcile(self, read: dict, now: str, trigger: str = "day-start", code: int = 0) -> dict:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        return self.json(OCCURRENCES, "reconcile", "--read", path, "--trigger", trigger, "--now", now, code=code)

    def ready(self, command: str, *args, code: int = 0, **kwargs) -> dict:
        return self.json(READINESS, command, *args, code=code, **kwargs)

    def plan(self, trigger: str, now: str, *args, code=None) -> dict:
        done = self.run(LEAD, "plan", "--trigger", trigger, "--now", now, *args, "--json")
        assert done.stdout.strip().startswith("{") and (code is None or done.returncode == code), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def text(self, trigger: str, now: str, *args) -> list:
        return self.run(LEAD, "plan", "--trigger", trigger, "--now", now, *args).stdout.splitlines()

    def lines(self, journal: str) -> int:
        return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in (self.store / journal).glob("*.jsonl"))


def steps(plan: dict) -> list:
    return [(s["id"], s["start"], s["due"]) for s in plan["steps"]]


# ---- a meeting in three weeks, two reviews, and the pack two business days ahead ------------------------------------

BOARD = event("qbp-1", "Quarterly board preview", "2026-12-22", "10:00", "11:00", me(), person("Avery Lee"), person("Blake Kim"),
              person("Dana Fox", domain="board.example"))
BOARD_PACK = ("--key", "pat@example.com|qbp-1", "--artifact", "pack")


def board_work(desk: Desk) -> None:
    desk.reconcile(calendar_read(BOARD), "2026-12-01T08:00")
    desk.ready("discover", "--now", "2026-12-01T08:05")
    desk.ready("promise", *BOARD_PACK, "--to", "the board members", "--read-days", "2",
               "--source", "the chair's note, 2026-11-30: 'the pack two business days ahead'", "--now", "2026-12-01T08:10")
    desk.ready("require", *BOARD_PACK, *step("draft", "work", "assistant", "1", "review-1"), "--now", "2026-12-01T08:11")
    desk.ready("require", *BOARD_PACK, *step("review-1", "review", "Avery Lee", "2", "review-2"), "--now", "2026-12-01T08:12")
    desk.ready("require", *BOARD_PACK, *step("review-2", "review", "Blake Kim", "2", "delivery"), "--now", "2026-12-01T08:13")


def test_a_meeting_three_weeks_out_puts_its_first_action_owner_and_handoff_in_the_weekly_review_and_a_rebooking_moves_them(tmp_path):
    """The acceptance row: the next weekly review surfaces the first action, the person who owns it and a dated
    handoff; rebooking moves the relevant deadlines without duplicating work."""
    desk = Desk(tmp_path)
    board_work(desk)
    stale = desk.plan("weekly-review", "2026-12-04T15:50", code=2)  # planned on Tuesday's read alone
    assert stale["gaps"] == ["pat@example.com: last read Tue 2026-12-01 08:00, before today: read it again before the plan is trusted"]
    desk.reconcile(calendar_read(BOARD), "2026-12-04T15:55", trigger="weekly-review")  # the review reads the calendars first
    weekly = desk.plan("weekly-review", "2026-12-04T16:00", code=0)
    assert weekly["horizon"]["base_days"] == 42
    first = weekly["first"]
    assert (first["id"], first["owner"], first["start"]) == ("draft", "assistant", "2026-12-11T09:00:00-05:00")
    assert first["handoff"] == {"to": "Avery Lee", "step": "review-1", "by": "2026-12-14T09:00:00-05:00"}
    assert steps(weekly) == [("draft", "2026-12-11T09:00:00-05:00", "2026-12-14T09:00:00-05:00"),
                             ("review-1", "2026-12-14T09:00:00-05:00", "2026-12-16T09:00:00-05:00"),
                             ("review-2", "2026-12-16T09:00:00-05:00", "2026-12-18T09:00:00-05:00"),
                             ("delivery", "2026-12-18T09:00:00-05:00", "2026-12-18T09:00:00-05:00")]
    delivery = weekly["steps"][-1]
    assert (delivery["owner"], delivery["handoff"]["to"]) == ("the principal", "the board members")
    assert ("FIRST    Fri 2026-12-11 09:00 draft · Quarterly board preview, Tue 2026-12-22 10:00 · owner assistant · "
            "hand to Avery Lee (review-1) by Mon 2026-12-14 09:00") in desk.text("weekly-review", "2026-12-04T16:00")
    ids = {s["id"]: s["decay_id"] for s in weekly["steps"]}
    counts = (desk.lines("work"), desk.lines("schedule"))

    moved = {**BOARD, "start": at("2026-12-29", "10:00"), "end": at("2026-12-29", "11:00")}
    desk.reconcile(calendar_read(moved), "2026-12-07T08:00")
    assert desk.ready("discover", "--now", "2026-12-07T08:05")["discovered"] == []
    daily = desk.plan("day-start", "2026-12-07T08:30")
    assert steps(daily) == [("draft", "2026-12-17T09:00:00-05:00", "2026-12-18T09:00:00-05:00"),
                            ("review-1", "2026-12-18T09:00:00-05:00", "2026-12-22T09:00:00-05:00"),
                            ("review-2", "2026-12-22T09:00:00-05:00", "2026-12-24T09:00:00-05:00"),
                            ("delivery", "2026-12-24T09:00:00-05:00", "2026-12-24T09:00:00-05:00")]  # the 25th is a holiday
    assert daily["first"]["handoff"] == {"to": "Avery Lee", "step": "review-1", "by": "2026-12-18T09:00:00-05:00"}
    assert sorted((m["id"], m["from"]["start"], m["to"]["start"]) for m in daily["moved"]) == [
        ("delivery", "2026-12-18T09:00:00-05:00", "2026-12-24T09:00:00-05:00"),
        ("draft", "2026-12-11T09:00:00-05:00", "2026-12-17T09:00:00-05:00"),
        ("review-1", "2026-12-14T09:00:00-05:00", "2026-12-18T09:00:00-05:00"),
        ("review-2", "2026-12-16T09:00:00-05:00", "2026-12-22T09:00:00-05:00")]
    assert {s["id"]: s["decay_id"] for s in daily["steps"]} == ids        # the plan re-dates the same items
    assert desk.lines("work") == counts[0]                              # no work is duplicated
    item = next(i for i in desk.ready("status", "--now", "2026-12-07T08:31")["items"] if i["occurrence"] == "pat@example.com|qbp-1")
    assert [p["id"] for p in item["prerequisites"]] == ["draft", "review-1", "review-2"]
    schedule = desk.lines("schedule")
    assert desk.plan("day-start", "2026-12-07T08:45")["moved"] == [] and desk.lines("schedule") == schedule  # a retry records nothing


# ---- the arithmetic: reading time, each owner's zone, holidays, and new evidence ------------------------------------

def test_each_latest_start_counts_back_through_reading_time_each_owners_zone_and_holidays_and_moves_on_new_evidence(tmp_path):
    desk = Desk(tmp_path, holidays=())
    review = event("cb-1", "Cross-border review", "2026-12-09", "10:00", "11:00", me(), person("Morgan Lee", domain="example.co.uk"))
    pack = ("--key", "pat@example.com|cb-1", "--artifact", "pack")
    desk.reconcile(calendar_read(review), "2026-12-01T08:00")
    desk.ready("discover", "--now", "2026-12-01T08:01")
    desk.ready("promise", *pack, "--to", "the regional leads", "--read-days", "1", "--source", "the leads' standing ask",
               "--now", "2026-12-01T08:02")
    desk.ready("require", *pack, *step("review-london", "review", "Morgan Lee", "1", "delivery"), "--zone", "Europe/London",
               "--now", "2026-12-01T08:03")
    desk.ready("require", *pack, *step("review-tokyo", "review", "Kenji Sato", "1", "review-london"), "--zone", "Asia/Tokyo",
               "--now", "2026-12-01T08:04")
    desk.reconcile(calendar_read(review), "2026-12-02T07:30")
    plan = desk.plan("day-start", "2026-12-02T08:00", code=0)
    assert steps(plan) == [("review-tokyo", "2026-12-06T19:00:00-05:00", "2026-12-07T04:00:00-05:00"),  # Monday 09:00 in Tokyo
                           ("review-london", "2026-12-07T04:00:00-05:00", "2026-12-08T09:00:00-05:00"),  # Monday 09:00 in London
                           ("delivery", "2026-12-08T09:00:00-05:00", "2026-12-08T09:00:00-05:00")]
    assert [s["zone"] for s in plan["steps"]] == ["Asia/Tokyo", "Europe/London", "America/New_York"]
    desk.ready("require", *pack, *step("review-tokyo", "review", "Kenji Sato", "1", "review-london"), "--zone", "Asia/Tokyo",
               "--holidays", "2026-12-07", "--now", "2026-12-02T09:00")   # a holiday of the reviewer's own
    plan = desk.plan("day-start", "2026-12-02T09:05")
    assert steps(plan)[0] == ("review-tokyo", "2026-12-03T19:00:00-05:00", "2026-12-07T04:00:00-05:00")
    assert [(m["id"], m["from"]["start"], m["to"]["start"]) for m in plan["moved"]] == [
        ("review-tokyo", "2026-12-06T19:00:00-05:00", "2026-12-03T19:00:00-05:00")]
    desk.ready("require", *pack, *step("review-london", "review", "Morgan Lee", "2", "delivery"), "--zone", "Europe/London",
               "--now", "2026-12-02T09:10")                              # new evidence: the review takes two days
    plan = desk.plan("day-start", "2026-12-02T09:15")
    assert steps(plan)[:2] == [("review-tokyo", "2026-12-03T19:00:00-05:00", "2026-12-04T04:00:00-05:00"),
                               ("review-london", "2026-12-04T04:00:00-05:00", "2026-12-08T09:00:00-05:00")]


# ---- the horizon: a week daily, several weeks weekly, each extended by the longest known dependency --------------------

def test_the_daily_scan_reaches_a_week_the_weekly_review_several_and_both_reach_further_for_the_longest_known_dependency(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(through="2027-01-05"), "2026-12-02T07:30")
    daily = desk.plan("day-start", "2026-12-02T08:00", code=0)
    assert (daily["horizon"]["base_days"], daily["horizon"]["days"], daily["horizon"]["through"]) == (7, 7, "2026-12-09")
    weekly = desk.plan("weekly-review", "2026-12-02T08:00", code=2)     # the read stops short of six weeks
    assert (weekly["horizon"]["days"], weekly["horizon"]["through"]) == (42, "2027-01-13")
    assert weekly["gaps"] == ["pat@example.com: read through 2027-01-05; the horizon reaches 2027-01-13: read it through 2027-01-13"]
    short = desk.run(LEAD, "plan", "--trigger", "day-start", "--now", "2026-12-02T08:00", "--days", "3")
    assert short.returncode == 2 and "at least 7" in short.stderr and short.stdout == ""

    annual = event("ab-1", "Annual board meeting", "2027-01-27", "10:00", "12:00", me(), person("Avery Lee"))
    invitation = {**calendar_read(annual), "window": {"from": "2027-01-27", "through": "2027-01-27"}}
    desk.reconcile(invitation, "2026-12-02T08:10", trigger="invitation")  # names its own event: no calendar is read further
    pack = ("--key", "pat@example.com|ab-1", "--artifact", "pack")
    desk.ready("discover", "--now", "2026-12-02T08:11")
    desk.ready("promise", *pack, "--to", "the directors", "--read-days", "5", "--source", "the bylaws' notice rule", "--now", "2026-12-02T08:12")
    desk.ready("require", *pack, *step("legal", "legal", "Outside counsel", "15", "delivery"), "--now", "2026-12-02T08:13")
    daily = desk.plan("day-start", "2026-12-02T08:30", code=2)
    assert steps(daily) == [("legal", "2026-12-29T09:00:00-05:00", "2027-01-20T09:00:00-05:00"),
                            ("delivery", "2027-01-20T09:00:00-05:00", "2027-01-20T09:00:00-05:00")]
    assert daily["horizon"]["longest"] == {"occurrence": "pat@example.com|ab-1", "artifact": "pack",
                                           "title": "Annual board meeting", "days": 30}
    assert (daily["horizon"]["days"], daily["horizon"]["through"]) == (37, "2027-01-08")
    assert daily["gaps"] == ["pat@example.com: read through 2027-01-05; the horizon reaches 2027-01-08 (the longest known "
                             "chain, 30 days: Annual board meeting, pack): read it through 2027-01-08"]
    assert desk.plan("weekly-review", "2026-12-02T08:30")["horizon"]["through"] == "2027-02-12"
    desk.reconcile(calendar_read(annual, through="2026-12-03"), "2026-12-02T14:00", trigger="sweep")  # a sweep's two days
    assert desk.plan("day-start", "2026-12-02T14:05")["coverage"] == [  # never take back what the morning's read reached
        {"account": "pat@example.com", "read": True, "through": "2027-01-05"}]


# ---- live blockers, grouped by owner, and a nudge said once -----------------------------------------------------------

def test_live_blockers_are_grouped_by_owner_with_their_clock_and_a_nudge_is_never_proposed_twice_for_one_date(tmp_path):
    desk = Desk(tmp_path)
    pricing = event("pd-1", "Pricing decision", "2026-12-10", "10:00", "11:00", me(), person("Avery Lee"), person("Blake Kim"))
    contract = event("cr-1", "Contract review", "2026-12-10", "15:00", "16:00", me(), person("Avery Lee"))
    desk.reconcile(calendar_read(pricing, contract), "2026-12-08T07:30")
    desk.ready("discover", "--now", "2026-12-08T07:31")
    one, two = ("--key", "pat@example.com|pd-1", "--artifact", "pack"), ("--key", "pat@example.com|cr-1", "--artifact", "pack")
    desk.ready("require", *one, *step("review-avery", "review", "Avery Lee", "1", "delivery"), "--now", "2026-12-08T07:32")
    desk.ready("require", *one, *step("approval-blake", "approval", "Blake Kim", "1", "delivery"), "--now", "2026-12-08T07:33")
    desk.ready("require", *two, *step("review-avery", "review", "Avery Lee", "1", "delivery"), "--now", "2026-12-08T07:34")

    desk.reconcile(calendar_read(pricing, contract), "2026-12-09T07:30")
    plan = desk.plan("day-start", "2026-12-09T08:00", code=1)
    assert [(n["owner"], sorted((i["occurrence"], i["id"]) for i in n["items"])) for n in plan["nudges"]] == [
        ("Avery Lee", [("pat@example.com|cr-1", "review-avery"), ("pat@example.com|pd-1", "review-avery")]),
        ("Blake Kim", [("pat@example.com|pd-1", "approval-blake")])]
    blocker = next(s for s in plan["steps"] if s["id"] == "approval-blake")
    assert {k: blocker[k] for k in ("owner", "owes", "due", "source", "status", "consequence", "meanwhile")} == {
        "owner": "Blake Kim", "owes": "approval-blake of the work", "due": "2026-12-10T10:00:00-05:00",
        "source": "the request for approval-blake, 2026-11-30", "status": "open",
        "consequence": "without approval-blake the work arrives late", "meanwhile": "prepare what approval-blake needs"}
    for item in plan["nudges"][0]["items"]:
        desk.json(LEAD, "nudged", "--key", item["occurrence"], "--artifact", "pack", "--id", item["id"], "--to", "Avery Lee",
                  "--due", item["due"], "--evidence", "one message to Avery, 2026-12-09 08:05", "--now", "2026-12-09T08:05")
    plan = desk.plan("day-start", "2026-12-09T08:10")
    assert [n["owner"] for n in plan["nudges"]] == ["Blake Kim"]
    assert sorted(n["id"] for n in plan["nudged"]) == ["review-avery", "review-avery"]
    late = desk.plan("day-start", "2026-12-09T10:00")
    assert sorted((s["occurrence"], s["id"]) for s in late["late"]) == [("pat@example.com|cr-1", "review-avery"),
                                                                       ("pat@example.com|pd-1", "approval-blake"),
                                                                       ("pat@example.com|pd-1", "review-avery")]
    text = "\n".join(desk.text("day-start", "2026-12-09T10:00"))
    assert "LATE" in text and "without approval-blake the work arrives late" in text and "prepare what approval-blake needs" in text

    later = {**contract, "start": at("2026-12-11", "15:00"), "end": at("2026-12-11", "16:00")}
    desk.reconcile(calendar_read(pricing, later), "2026-12-09T10:30", trigger="amendment")
    desk.reconcile(calendar_read(pricing, later), "2026-12-10T07:30")
    plan = desk.plan("day-start", "2026-12-10T08:00", code=1)
    assert [(n["owner"], [i["occurrence"] for i in n["items"]]) for n in plan["nudges"]] == [
        ("Avery Lee", ["pat@example.com|cr-1"]), ("Blake Kim", ["pat@example.com|pd-1"])]  # the moved one's date changed


# ---- declines and cancellations generate no work --------------------------------------------------------------------

def test_declines_and_cancellations_are_recorded_and_generate_no_work(tmp_path):
    desk = Desk(tmp_path)
    roadmap = event("rr-1", "Roadmap review", "2026-12-09", "09:00", "10:00", me(), person("Sam Taylor"), organizer=SAM)
    demo = event("vd-1", "Vendor demo", "2026-12-10", "11:00", "12:00", me(), person("Casey Morgan", domain="vendor.example"))
    desk.reconcile(calendar_read(roadmap, demo), "2026-12-07T07:30")
    assert len(desk.ready("discover", "--now", "2026-12-07T07:31")["discovered"]) == 2
    desk.ready("require", "--key", "pat@example.com|rr-1", "--artifact", "pack", *step("review-sam", "review", "Sam Taylor", "1", "delivery"),
               "--now", "2026-12-07T07:32")
    desk.ready("promise", "--key", "pat@example.com|vd-1", "--artifact", "demo-notes", "--to", "Casey Morgan",
               "--source", "the principal's email to Casey, 2026-12-04: 'I will send our notes ahead of the demo'", "--now", "2026-12-07T07:33")

    mixer = event("pm-1", "Partner mixer", "2026-12-11", "18:00", "20:00", me("declined"), person("Riley Chen"),
                  organizer={"email": "riley@example.com", "displayName": "Riley Chen"})
    declined = {**roadmap, "attendees": [me("declined"), person("Sam Taylor")]}
    found = desk.reconcile(calendar_read(declined, {**demo, "status": "cancelled"}, mixer), "2026-12-08T07:30")
    assert sorted((c["key"], c["change"]) for c in found["changes"]) == [
        ("pat@example.com|pm-1", "new"), ("pat@example.com|rr-1", "declined"), ("pat@example.com|vd-1", "cancelled")]
    swept = desk.ready("discover", "--now", "2026-12-08T07:31")
    assert swept["discovered"] == []
    assert sorted((s["occurrence"], s["artifact"]) for s in swept["superseded"]) == [
        ("pat@example.com|rr-1", "pack"), ("pat@example.com|vd-1", "pack")]
    assert [(d["occurrence"], d["artifact"]) for d in swept["decisions"]] == [("pat@example.com|vd-1", "demo-notes")]
    items = {(i["occurrence"], i["artifact"]): i for i in desk.ready("status", "--now", "2026-12-08T07:32")["items"]}
    assert items[("pat@example.com|rr-1", "pack")]["state"] == "superseded" and "declined" in items[("pat@example.com|rr-1", "pack")]["superseded"]
    assert items[("pat@example.com|vd-1", "pack")]["state"] == "superseded" and "cancelled" in items[("pat@example.com|vd-1", "pack")]["superseded"]
    notes = items[("pat@example.com|vd-1", "demo-notes")]
    assert notes["state"] != "superseded" and "cancelled" in notes["decision"] and "still owed" in notes["decision"]
    assert not [key for key in items if key[0] == "pat@example.com|pm-1"]
    plan = desk.plan("day-start", "2026-12-08T08:00")
    assert plan["steps"] == [] and plan["first"] is None
    assert [(d["occurrence"], d["artifact"]) for d in plan["decisions"]] == [("pat@example.com|vd-1", "demo-notes")]
    lines = desk.lines("work")
    assert desk.ready("discover", "--now", "2026-12-08T09:00")["superseded"] == [] and desk.lines("work") == lines


def test_a_meeting_missing_from_a_narrow_read_keeps_its_work_and_a_decline_taken_back_restores_it(tmp_path):
    """Absence from a read of its days proves no cancellation: a sweep reads two days, and a meeting moved past them
    looks deleted. Its work waits until a wider read finds it; only a decline or a cancellation ends generated work."""
    desk = Desk(tmp_path)
    review = event("rv-9", "Partner review", "2026-12-08", "10:00", "11:00", me(), person("Dana Fox", domain="partner.example"))
    desk.reconcile(calendar_read(review), "2026-12-07T07:30")
    desk.ready("discover", "--now", "2026-12-07T07:31")
    pack = ("--key", "pat@example.com|rv-9", "--artifact", "pack")
    desk.ready("require", *pack, *step("review-avery", "review", "Avery Lee", "1", "delivery"), "--now", "2026-12-07T07:32")
    lines = desk.lines("work")
    swept = desk.reconcile({**calendar_read(), "window": {"from": "2026-12-07", "through": "2026-12-08"}}, "2026-12-07T14:00",
                           trigger="sweep")
    assert [(c["key"], c["change"]) for c in swept["changes"]] == [("pat@example.com|rv-9", "gone")]
    found = desk.ready("discover", "--now", "2026-12-07T14:01")
    assert found["superseded"] == [] and [m["occurrence"] for m in found["missing"]] == ["pat@example.com|rv-9"]
    item = desk.ready("status", "--now", "2026-12-07T14:02")["items"][0]
    assert item["state"] != "superseded" and any("look it up by its id" in gap for gap in item["gaps"])
    plan = desk.plan("sweep", "2026-12-07T14:03")
    assert plan["steps"] == [] and any("look it up by its id" in gap for gap in plan["gaps"])

    later = {**review, "start": at("2026-12-15", "10:00"), "end": at("2026-12-15", "11:00")}
    back = desk.reconcile(calendar_read(later), "2026-12-08T07:30")     # the day-start's wider read finds it a week on
    assert [(c["key"], c["change"]) for c in back["changes"]] == [("pat@example.com|rv-9", "returned")]
    assert desk.ready("discover", "--now", "2026-12-08T07:31")["discovered"] == [] and desk.lines("work") == lines
    assert [s["id"] for s in desk.plan("day-start", "2026-12-08T07:32")["steps"]] == ["review-avery", "delivery"]

    declined = {**later, "attendees": [me("declined"), person("Dana Fox", domain="partner.example")]}
    desk.reconcile(calendar_read(declined), "2026-12-08T09:00")
    assert [s["artifact"] for s in desk.ready("discover", "--now", "2026-12-08T09:01")["superseded"]] == ["pack"]
    desk.reconcile(calendar_read(later), "2026-12-08T10:00")              # the principal accepts again
    assert [r["artifact"] for r in desk.ready("discover", "--now", "2026-12-08T10:01")["restored"]] == ["pack"]
    assert desk.ready("status", "--now", "2026-12-08T10:02")["items"][0]["state"] != "superseded"


def test_one_meeting_on_two_calendars_is_prepared_once_and_its_live_copy_stands_for_it_when_the_first_goes(tmp_path):
    """The first review's finding 8: a promise made through the second copy made a second pack, a title named the
    meeting twice, and when the copy first seen went missing its work had no steps and its conflicts were lost."""
    desk = Desk(tmp_path)
    home_cal = {"id": "pat@example.org", "read": True, "timeZone": "America/New_York"}
    sync = event("ps-1", "Partner sync", "2026-12-10", "10:00", "11:00", me(), person("Dana Fox", domain="partner.example"),
                 iCalUID="ps@partner.example")
    home = {**sync, "calendar": "pat@example.org", "attendees": [me(email="pat@example.org"), person("Dana Fox", domain="partner.example")]}
    other = event("ot-1", "Budget review", "2026-12-10", "10:30", "11:30", me(), person("Riley Chen"))
    desk.reconcile(calendar_read(home, calendars=[home_cal]), "2026-12-07T07:30")  # the home copy is seen first
    desk.reconcile(calendar_read(sync, other, home, calendars=[WORK, home_cal]), "2026-12-07T07:40")
    found = desk.ready("discover", "--now", "2026-12-07T07:41")["discovered"]
    assert [d["occurrence"] for d in found] == ["pat@example.org|ps-1", "pat@example.com|ot-1"]
    desk.ready("promise", "--key", "pat@example.com|ps-1", "--artifact", "pack", "--to", "Dana Fox", "--read-days", "1",
               "--source", "Dana's ask, 2026-12-04", "--now", "2026-12-07T07:42")  # named through the other copy
    items = [(i["occurrence"], i["artifact"]) for i in desk.ready("status", "--now", "2026-12-07T07:43")["items"]]
    assert items == [("pat@example.com|ot-1", "pack"), ("pat@example.org|ps-1", "pack")]  # one pack for the partner sync

    desk.reconcile(calendar_read(sync, other, calendars=[WORK, home_cal]), "2026-12-08T07:30")  # the home copy is gone
    plan = desk.plan("day-start", "2026-12-08T08:00")
    assert [(s["occurrence"], s["id"], s["start"]) for s in plan["steps"]] == [
        ("pat@example.org|ps-1", "delivery", "2026-12-09T09:00:00-05:00"), ("pat@example.com|ot-1", "delivery", "2026-12-10T10:30:00-05:00")]
    assert not any("look it up" in gap for gap in plan["gaps"])  # the live copy stands for the meeting
    shown = desk.json(OCCURRENCES, "show", "--now", "2026-12-08T08:01", "--from", "2026-12-10", "--through", "2026-12-10")
    live = next(o for o in shown["occurrences"] if o["key"] == "pat@example.com|ps-1")
    assert (live["primary"], live["work_key"], live["conflicts"]) == ("pat@example.com|ps-1", "pat@example.org|ps-1",
                                                                     ["pat@example.com|ot-1"])
    request = desk.json(OCCURRENCES, "change", "--title", "Partner sync", "--day", "2026-12-10", "--start", "2026-12-11T10:00",
                        "--end", "2026-12-11T11:00", "--now", "2026-12-08T08:02")
    assert (request["key"], request["untouched"]) == ("pat@example.com|ps-1", [])


def test_a_moved_instance_read_on_one_calendar_and_a_copy_back_under_a_new_id_stay_one_meeting_with_one_pack(tmp_path):
    """The second review's findings 4 and 5: an instance read with no original start was grouped by its time, so a move
    read on one calendar split its copies and made a second pack while the first kept the old time; two entries on
    one calendar split the whole group, a gone copy among them, so a copy back under a new id stranded the promised
    brief and made new packs; and status by the other copy's key found nothing."""
    desk = Desk(tmp_path)
    home_cal = {"id": "pat@example.org", "read": True, "timeZone": "America/New_York"}
    weekly = event("ws_20261208", "Weekly sync", "2026-12-08", "10:00", "10:30", me(), person("Jordan Rivers"),
                   recurringEventId="ws", iCalUID="ws@example.com")
    weekly_home = {**weekly, "calendar": "pat@example.org", "attendees": [me(email="pat@example.org"), person("Jordan Rivers")]}
    review = event("pr-1", "Partner review", "2026-12-10", "13:00", "14:00", me(), person("Dana Fox", domain="partner.example"),
                   iCalUID="pr@partner.example", organizer={"email": "dana@partner.example", "displayName": "Dana Fox"})
    review_home = {**review, "calendar": "pat@example.org",
                   "attendees": [me(email="pat@example.org"), person("Dana Fox", domain="partner.example")]}
    desk.reconcile(calendar_read(weekly_home, calendars=[home_cal]), "2026-12-07T07:00", trigger="invitation")
    desk.reconcile(calendar_read(weekly, review, weekly_home, review_home, calendars=[WORK, home_cal]), "2026-12-07T07:30")
    found = desk.ready("discover", "--now", "2026-12-07T07:31")["discovered"]
    assert [d["occurrence"] for d in found] == ["pat@example.org|ws_20261208", "pat@example.com|pr-1"]
    brief = ("--key", "pat@example.org|pr-1", "--artifact", "brief")  # named through the copy the work is not kept under
    desk.ready("promise", *brief, "--to", "Dana Fox", "--source", "Dana's ask, 2026-12-04", "--now", "2026-12-07T07:32")
    desk.ready("require", *brief, *step("review-avery", "review", "Avery Lee", "1", "delivery"), "--now", "2026-12-07T07:33")
    for key in ("pat@example.com|pr-1", "pat@example.org|pr-1"):
        shown = desk.ready("status", "--key", key, "--now", "2026-12-07T07:34")["items"]
        assert [(i["occurrence"], i["artifact"]) for i in shown] == [("pat@example.com|pr-1", "brief"), ("pat@example.com|pr-1", "pack")]

    moved = {**weekly, "start": at("2026-12-08", "14:00"), "end": at("2026-12-08", "14:30")}
    unread = {"id": "pat@example.org", "read": False, "error": "the sign-in expired"}
    desk.reconcile(calendar_read(moved, review, calendars=[WORK, unread]), "2026-12-07T12:00", trigger="sweep", code=2)
    assert desk.ready("discover", "--now", "2026-12-07T12:01")["discovered"] == []  # one meeting, still one pack
    plan = desk.plan("sweep", "2026-12-07T12:02")
    assert [(s["occurrence"], s["meeting"]) for s in plan["steps"] if s["artifact"] == "pack" and s["id"] == "delivery"][0] == (
        "pat@example.org|ws_20261208", "2026-12-08T14:00:00-05:00")  # the time the calendar read today shows

    desk.reconcile(calendar_read(moved, {**weekly_home, "start": moved["start"], "end": moved["end"]}, review_home,
                                 calendars=[WORK, home_cal]), "2026-12-08T07:30")  # the work copy of the review is gone
    again = {**review, "id": "pr-1-copy"}  # and back on the work calendar under a new id
    desk.reconcile(calendar_read(moved, {**weekly_home, "start": moved["start"], "end": moved["end"]}, again, review_home,
                                 calendars=[WORK, home_cal]), "2026-12-08T12:00", trigger="sweep")
    assert {k: v for k, v in desk.ready("discover", "--now", "2026-12-08T12:01").items() if v} == {}  # no new pack, nothing lost
    items = [(i["occurrence"], i["artifact"], i["attendance"]) for i in desk.ready("status", "--now", "2026-12-08T12:02")["items"]]
    assert items == [("pat@example.com|pr-1", "brief", "planned"), ("pat@example.com|pr-1", "pack", "planned"),
                     ("pat@example.org|ws_20261208", "pack", "planned")]
    plan = desk.plan("sweep", "2026-12-08T12:03")
    assert ("pat@example.com|pr-1", "brief", "review-avery") in [(s["occurrence"], s["artifact"], s["id"]) for s in plan["steps"]]
    assert not any("look it up" in gap for gap in plan["gaps"])


# ---- the same fixture, as Claude Code and as Codex call it -----------------------------------------------------------

CLIENTS = {
    "claude-code": {"flags": ["-s"], "cwd": "workspace", "env": {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "0f1e2d3c-claude",
                                                                 "TZ": "America/Los_Angeles", "PYTHONHASHSEED": "0", "LANG": "en_US.UTF-8"}},
    "codex": {"flags": ["-I"], "cwd": "/", "env": {"CODEX_THREAD_ID": "0199aaaa-codex", "CODEX_SANDBOX": "seatbelt",
                                                    "TZ": "UTC", "LANG": "C", "LC_ALL": "C"}},
}


def fixture(desk: Desk) -> dict:
    """The day the rituals see, through all three scripts: two calendars, one not read; a mirror; a conditional
    invitation with a promised deliverable; a meeting with reviews in two zones."""
    london = person("Morgan Lee", domain="example.co.uk")
    board = event("qbp-1", "Quarterly board preview", "2026-12-22", "10:00", "11:00", me(), person("Avery Lee"), london)
    mirror = {**event("busy-1", "Busy", "2026-12-22", "10:00", "11:00", organizer={"email": "pat@example.com", "self": True}),
              "visibility": "private"}
    invite = event("pp-1", "Partner pricing review", "2026-12-10", "14:00", "15:00", me("needsAction"),
                   person("Dana Fox", domain="partner.example"), organizer={"email": "dana@partner.example", "displayName": "Dana Fox"})
    unread = {"id": "pat@example.org", "read": False, "error": "the sign-in expired"}
    desk.reconcile(calendar_read(board, mirror, invite, calendars=[WORK, unread], through="2027-01-08"), "2026-12-04T08:00", code=2)
    desk.ready("discover", "--now", "2026-12-04T08:01")
    pack, sheet = ("--key", "pat@example.com|qbp-1", "--artifact", "pack"), ("--key", "pat@example.com|pp-1", "--artifact", "pricing-sheet")
    desk.ready("promise", *pack, "--to", "the board members", "--read-days", "2", "--source", "the chair's note", "--now", "2026-12-04T08:02")
    desk.ready("require", *pack, *step("review-1", "review", "Avery Lee", "2", "review-2"), "--now", "2026-12-04T08:03")
    desk.ready("require", *pack, *step("review-2", "review", "Morgan Lee", "1", "delivery"), "--zone", "Europe/London", "--now", "2026-12-04T08:04")
    desk.ready("promise", *sheet, "--to", "Dana Fox", "--read-days", "1", "--source", "email to Dana, 2026-11-30", "--now", "2026-12-04T08:05")
    seen = {"inventory": desk.json(OCCURRENCES, "show", "--now", "2026-12-04T16:00", "--from", "2026-12-01", "--through", "2027-01-08"),
            "readiness": desk.ready("status", "--now", "2026-12-04T16:00"),
            "deadlines": desk.plan("weekly-review", "2026-12-04T16:00", code=2),
            "text": desk.text("weekly-review", "2026-12-04T16:00")}
    return json.loads(json.dumps(seen).replace(str(desk.tmp), "<desk>"))


def test_the_same_fixture_gives_the_same_inventory_deadlines_and_coverage_gaps_as_claude_code_and_as_codex_call_it(tmp_path):
    """The acceptance row: exercised across the supported clients, the fixture produces the same agenda, deadlines and
    coverage gaps. Each client calls the scripts its own way: other interpreter flags, folder, clock zone, locale, hash
    seed and session variables."""
    seen = {}
    for name, client in CLIENTS.items():
        where = tmp_path / name
        (where / "workspace").mkdir(parents=True)
        seen[name] = fixture(Desk(where, client={**client, "cwd": str(where / "workspace") if client["cwd"] == "workspace" else "/"}))
    assert seen["claude-code"] == seen["codex"]
    found = seen["codex"]
    assert [o["key"] for o in found["inventory"]["occurrences"]] == ["pat@example.com|pp-1", "pat@example.com|busy-1",
                                                                    "pat@example.com|qbp-1"]
    assert any(gap.startswith("pat@example.org: not read") for gap in found["deadlines"]["gaps"])
    assert [s["id"] for s in found["deadlines"]["steps"]] == ["delivery", "review-1", "review-2", "delivery"]
    assert any(line.startswith("GAP") for line in found["text"]) and any(line.startswith("FIRST") for line in found["text"])


# ---- the rituals run it -------------------------------------------------------------------------------------------

def reference(name: str) -> str:
    return " ".join((SKILL / "references" / name).read_text(encoding="utf-8").split())


def test_each_ritual_runs_the_inventory_the_readiness_records_and_the_lead_times_with_its_own_trigger():
    for name, trigger in (("day-start.md", "day-start"), ("day-end.md", "day-close"), ("weekly-and-longer.md", "weekly-review"),
                          ("day-sweep.md", "sweep")):
        text = reference(name)
        for words in ("occurrences.py reconcile", "readiness.py discover", "readiness.py status --record",
                      f"lead_times.py plan --store <store> --workspace <W> --trigger {trigger}"):
            assert words in text, (name, words)
    weekly = reference("weekly-and-longer.md")
    assert "first action" in weekly and "dated handoff" in weekly
    procedure = reference("procedure.md")
    assert procedure.count("lead_times.py") >= 4
    row = next((line for line in (SKILL / "references" / "scripts.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("| `python3 -s <rituals>/scripts/lead_times.py plan")), "")
    for words in ("`FIRST", "`GAP", "`LATE", "`MOVED", "`NUDGE", "| 0 ", "; 1 ", "; 2 "):
        assert words in row, words
    assert re.search(r"lead_times\.py nudged", (SKILL / "references" / "scripts.md").read_text(encoding="utf-8"))
