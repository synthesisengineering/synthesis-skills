"""The readiness API: what each meeting's deliverables need, and an honest word for how far along they are.

R13 (2026-11-30, the principal's request through the operations seat), requirements 7, 11 and 12. Meeting prep owns
deliverables and the pack, so `readiness.py` keeps their records: each promised deliverable, each dependency with
its owner, what they owe, its source, status, the consequence of missing it and what can be done meanwhile, each
recorded version of an artifact and the sources checked for it. It says where each stands: discovered, researching,
work in progress, waiting for a named decision, ready or superseded. "Ready" needs a current check of the material
sources and every due prerequisite done, verified or waived by the principal; a usable brief with one unresolved
input stays available with that input named; a missing account, attachment or attendance stays in the evidence and
the summary. Records are keyed by calendar account, occurrence id, artifact version and prerequisite; a retry records
nothing new and keeps hand-edited text and another agent's claim. The occurrences come from the Chief of Staff's
inventory (`occurrences.py`). Every person and meeting here is invented. Committed before the script.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
READINESS = SCRIPTS / "readiness.py"
SKILL = SCRIPTS.parent
OCCURRENCES = SKILL.parent / "synthesis-chief-of-staff" / "scripts" / "occurrences.py"
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com"], "working_hours": {"start": "09:00", "end": "17:00"},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}
DANA = {"email": "dana@partner.example", "displayName": "Dana Fox"}
SAM = {"email": "sam@example.com", "displayName": "Sam Taylor"}


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def me(answer: str = "accepted") -> dict:
    return {"email": "pat@example.com", "displayName": "Pat Example", "self": True, "responseStatus": answer}


def person(name: str, answer: str = "accepted", domain: str = "example.com") -> dict:
    return {"email": f"{name.split()[0].lower()}@{domain}", "displayName": name, "responseStatus": answer}


def event(ident: str, title: str, day: str, start: str, end: str, *people: dict, organizer=None, **more) -> dict:
    return {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": list(people),
            "calendar": "pat@example.com", "status": "confirmed", "iCalUID": f"{ident}@example.com",
            "organizer": organizer or {"email": "pat@example.com", "self": True}, **more}


def calendar_read(*events: dict) -> dict:
    return {"window": {"from": "2026-12-01", "through": "2027-01-31"},
            "calendars": [{"id": "pat@example.com", "read": True, "timeZone": "America/New_York"}], "events": list(events)}


class Desk:
    """One workspace's readiness folder, its packs and the principal's preferences, in a home of the test's own."""

    def __init__(self, tmp_path: Path):
        self.tmp, self.store, self.packs = tmp_path, tmp_path / "knowledge" / "meeting-readiness", tmp_path / "knowledge" / "meeting-preps"
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(PREFS), encoding="utf-8")
        self.packs.mkdir(parents=True)
        self.reads = 0

    def run(self, script: Path, command: str, *args, by: str = "seat-claude") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), command, "--store", str(self.store), "--config", str(self.config),
                               "--by", by, *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.tmp / "home"), "TZ": "America/New_York"})

    def reconcile(self, read: dict, now: str, trigger: str = "day-start") -> dict:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        done = self.run(OCCURRENCES, "reconcile", "--read", path, "--trigger", trigger, "--now", now, "--json")
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    def ready(self, command: str, *args, **kwargs) -> subprocess.CompletedProcess:
        return self.run(READINESS, command, *args, **kwargs)

    def json(self, command: str, *args, code: int = 0, **kwargs) -> dict:
        done = self.ready(command, *args, "--json", **kwargs)
        assert done.returncode == code and done.stdout.strip().startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def item(self, now: str, occurrence: str, artifact: str = "pack", *args) -> dict:
        found = self.json("status", "--now", now, *args)
        return next(i for i in found["items"] if (i["occurrence"], i["artifact"]) == (occurrence, artifact))

    def pack(self, name: str, text: str) -> Path:
        path = self.packs / name
        path.write_text(text, encoding="utf-8")
        return path

    def lines(self, journal: str) -> int:
        return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in (self.store / journal).glob("*.jsonl"))


def prerequisite(item: dict, ident: str) -> dict:
    return next(p for p in item["prerequisites"] if p["id"] == ident)


# ---- conditional attendance, a promised deliverable and a missing source ---------------------------------------------

def test_conditional_attendance_still_plans_a_promised_deliverable_labels_its_unknowns_and_proves_no_attendance(tmp_path):
    """The acceptance row: an explicitly promised deliverable is still prepared; the brief labels unknowns; a meeting
    on the calendar does not prove attendance."""
    desk = Desk(tmp_path)
    pricing = event("pp-1", "Partner pricing review", "2026-12-10", "14:00", "15:00", me("needsAction"),
                    person("Dana Fox", domain="partner.example"), organizer=DANA)
    offsite = event("sx-1", "Offsite planning", "2026-12-11", "10:00", "11:00", me("tentative"), person("Sam Taylor"), organizer=SAM)
    kickoff = event("kc-1", "Kickoff call", "2026-12-09", "09:00", "09:30", me(), person("Riley Chen"))
    desk.reconcile(calendar_read(pricing, offsite, kickoff), "2026-12-07T07:30")
    found = desk.json("discover", "--now", "2026-12-07T07:35")
    assert [(i["occurrence"], i["artifact"]) for i in found["discovered"]] == [("pat@example.com|kc-1", "pack")]

    sheet = ("--key", "pat@example.com|pp-1", "--artifact", "pricing-sheet")
    promised = desk.json("promise", *sheet, "--to", "Dana Fox", "--promised-by", "the principal", "--read-days", "1",
                         "--source", "email to Dana Fox, 2026-11-30 17:05: 'I will send the pricing sheet before we meet'",
                         "--now", "2026-12-07T07:40")
    assert promised["recorded"] is True
    status = desk.json("status", "--now", "2026-12-07T08:00")
    items = {(i["occurrence"], i["artifact"]): i for i in status["items"]}
    assert set(items) == {("pat@example.com|kc-1", "pack"), ("pat@example.com|pp-1", "pricing-sheet")}  # nothing for a maybe
    planned = items[("pat@example.com|pp-1", "pricing-sheet")]
    assert (planned["explicit"], planned["attendance"], planned["state"]) == (True, "conditional", "discovered")
    assert "attendance unconfirmed: invited, not answered" in planned["gaps"]
    assert items[("pat@example.com|kc-1", "pack")]["attendance"] == "planned"

    path = desk.pack("2026-12-10-pricing-sheet.md", "# Pricing sheet for the partner review\n\nList prices, 2027.\n")
    desk.json("version", *sheet, "--path", path, "--now", "2026-12-08T10:00")
    desk.json("source", *sheet, "--version", "1", "--id", "price-list", "--supports", "the list prices for 2027",
              "--read-at", "2026-12-08T09:40", "--now", "2026-12-08T10:01")
    desk.json("source", *sheet, "--version", "1", "--id", "q3-sales", "--supports", "Q3 sales by region", "--access", "none",
              "--provider", "Riley Chen", "--read-at", "2026-12-08T09:45", "--now", "2026-12-08T10:02")
    sheet_now = desk.item("2026-12-08T10:05", "pat@example.com|pp-1", "pricing-sheet")
    assert (sheet_now["state"], sheet_now["usable"], sheet_now["ready"], sheet_now["version"]) == ("work in progress", True, False, 1)
    assert sheet_now["unresolved"] == [{"id": "q3-sales", "supports": "Q3 sales by region", "access": "none", "provider": "Riley Chen"}]
    assert any("q3-sales" in gap and "Riley Chen" in gap for gap in sheet_now["gaps"])
    assert "attendance unconfirmed: invited, not answered" in sheet_now["gaps"]   # still said, beside the missing input
    text = desk.ready("status", "--now", "2026-12-08T10:05").stdout
    line = next(row for row in text.splitlines() if "Partner pricing review" in row)
    assert "unresolved: q3-sales" in line and "Riley Chen" in line and "attendance unconfirmed" in line
    assert "attended" not in text.lower()
    shown = json.loads(desk.run(OCCURRENCES, "show", "--now", "2026-12-08T10:06", "--from", "2026-12-01", "--through",
                                "2026-12-31", "--json").stdout)
    assert [o["attended"] for o in shown["occurrences"]] == [None, None, None]   # the calendar proves no one went


# ---- ready, and only when it is -------------------------------------------------------------------------------------

PRICING = event("pd-1", "Pricing decision", "2026-12-15", "10:00", "11:00", me(), person("Jordan Rivers"),
                person("Dana Fox", domain="partner.example"))
KEY = "pat@example.com|pd-1"
PACK = ("--key", KEY, "--artifact", "pack")
REVIEW = ("--id", "review-jordan", "--kind", "review", "--owner", "Jordan Rivers", "--days", "1",
          "--owes", "a check of the pack's discount figures", "--source", "Jordan's message, 2026-12-11 09:12",
          "--consequence", "unchecked figures in front of the partner",
          "--meanwhile", "reconcile the figures against the finance export")
LEGAL = ("--id", "legal", "--kind", "approval", "--owner", "Morgan Lee", "--days", "1",
         "--owes", "approval of the discount language", "--source", "the deal desk's checklist, item 4",
         "--consequence", "language the partner may hold the company to", "--meanwhile", "mark the clause as a draft in the pack")


def prepared(desk: Desk) -> Path:
    desk.reconcile(calendar_read(PRICING), "2026-12-14T07:30")
    desk.json("discover", "--now", "2026-12-14T07:31")
    desk.json("require", *PACK, *REVIEW, "--now", "2026-12-14T07:40")
    desk.json("require", *PACK, *LEGAL, "--now", "2026-12-14T07:41")
    path = desk.pack("2026-12-15-1000-pricing-decision.md", "# Pricing decision\n**Event:** `pd-1`\n\nThe ask: hold the floor.\n")
    desk.json("version", *PACK, "--path", path, "--now", "2026-12-14T09:00")
    desk.json("source", *PACK, "--version", "1", "--id", "finance-export", "--supports", "the Q4 discount totals",
              "--read-at", "2026-12-14T08:50", "--now", "2026-12-14T09:01")
    return path


def test_ready_needs_a_current_source_check_and_each_due_prerequisite_done_verified_or_waived_by_the_principal(tmp_path):
    desk = Desk(tmp_path)
    prepared(desk)
    item = desk.item("2026-12-14T09:05", KEY)
    assert (item["state"], item["usable"], item["ready"]) == ("work in progress", True, False)
    assert any(w.startswith("review-jordan") and "open" in w for w in item["not_ready"])
    assert any(w.startswith("legal") and "open" in w for w in item["not_ready"])

    desk.json("mark", *PACK, "--id", "review-jordan", "--status", "done",  # a review reads the version there is: version 1
              "--evidence", "Jordan's reply, 2026-12-14 10:40: 'the numbers check out'", "--now", "2026-12-14T10:45")
    agent = desk.ready("mark", *PACK, "--id", "legal", "--status", "waived", "--evidence", "it is fine", "--now", "2026-12-14T10:46")
    assert agent.returncode == 2 and "only the principal waives" in agent.stderr and agent.stdout == ""
    desk.json("waive", *PACK, "--id", "legal", "--evidence", "the principal, 2026-12-14 10:50: 'skip legal for this one, it is internal'",
              "--now", "2026-12-14T10:55")
    item = desk.item("2026-12-14T11:00", KEY)
    assert (item["state"], item["ready"], item["not_ready"]) == ("ready", True, [])
    assert (prerequisite(item, "legal")["status"], prerequisite(item, "legal")["waived_by"]) == ("waived", "principal")
    assert prerequisite(item, "review-jordan")["for_version"] == 1
    stale = desk.item("2026-12-15T09:30", KEY, "pack", "--fresh-hours", "12")   # the morning of: the check is a day old
    assert stale["ready"] is False and any("sources last checked" in w for w in stale["not_ready"])


def test_a_ready_determination_reopens_when_the_attendees_the_pack_or_its_version_change(tmp_path):
    desk = Desk(tmp_path)
    path = prepared(desk)
    desk.json("mark", *PACK, "--id", "review-jordan", "--status", "verified", "--for-version", "1",
              "--evidence", "the reviewed figures match the export", "--now", "2026-12-14T10:45")
    desk.json("waive", *PACK, "--id", "legal", "--evidence", "the principal, 2026-12-14 10:50: 'skip legal'", "--now", "2026-12-14T10:55")
    recorded = desk.json("status", "--record", "--now", "2026-12-14T11:00")
    assert next(i for i in recorded["items"] if i["occurrence"] == KEY)["ready"] is True

    added = {**PRICING, "attendees": [*PRICING["attendees"], person("Casey Morgan", domain="client.example")]}
    desk.reconcile(calendar_read(added), "2026-12-14T12:00", trigger="amendment")
    item = next(i for i in desk.json("status", "--record", "--now", "2026-12-14T12:05")["items"] if i["occurrence"] == KEY)
    assert (item["ready"], item["state"]) == (False, "work in progress")
    assert any("the meeting changed after its sources were checked" in w and "people" in w for w in item["not_ready"])
    assert item["reopened"]["was_ready_at"] == "2026-12-14T11:00:00-05:00" and item["reopened"]["why"] == item["not_ready"]

    desk.json("source", *PACK, "--version", "1", "--id", "finance-export", "--supports", "the Q4 discount totals",
              "--read-at", "2026-12-14T12:10", "--now", "2026-12-14T12:11")
    assert desk.item("2026-12-14T12:15", KEY)["ready"] is True
    desk.json("reopen", *PACK, "--why", "the partner published a new price list", "--now", "2026-12-14T12:16")  # an outside fact
    item = desk.item("2026-12-14T12:17", KEY)
    assert item["ready"] is False and any("reopened: the partner published a new price list" in w for w in item["not_ready"])
    desk.json("source", *PACK, "--version", "1", "--id", "finance-export", "--supports", "the Q4 discount totals",
              "--read-at", "2026-12-14T12:18", "--now", "2026-12-14T12:18")
    assert desk.item("2026-12-14T12:19", KEY)["ready"] is True

    path.write_text(path.read_text(encoding="utf-8") + "\nA line added by hand.\n", encoding="utf-8")
    item = desk.item("2026-12-14T12:20", KEY)
    assert item["ready"] is False and any("changed since version 1 was recorded" in w for w in item["not_ready"])
    desk.json("version", *PACK, "--path", path, "--now", "2026-12-14T12:25")
    item = desk.item("2026-12-14T12:30", KEY)
    assert item["version"] == 2 and item["ready"] is False
    assert any("review-jordan" in w and "version 1" in w and "version 2" in w for w in item["not_ready"])
    assert any("version 2" in w and "no source" in w for w in item["not_ready"])


def test_a_check_is_of_the_version_its_round_started_on_and_one_made_before_any_version_is_of_none(tmp_path):
    """The second review's finding 1: a review marked done was bound to the version current when it was marked, so a
    pack changed while its reader read the old one read ready, and a review done before any version counted for all."""
    desk = Desk(tmp_path)
    path = prepared(desk)
    desk.json("waive", *PACK, "--id", "legal", "--evidence", "the principal, 2026-12-14 09:02: 'skip legal'", "--now", "2026-12-14T09:02")
    sent = desk.json("mark", *PACK, "--id", "review-jordan", "--status", "requested", "--evidence", "sent v1 to Jordan, 09:05",
                     "--now", "2026-12-14T09:05")
    assert sent["record"]["for_version"] == 1
    path.write_text(path.read_text(encoding="utf-8").replace("hold the floor", "lower the floor"), encoding="utf-8")
    desk.json("version", *PACK, "--path", path, "--now", "2026-12-14T10:00")  # changed while Jordan reads version 1
    desk.json("source", *PACK, "--version", "2", "--id", "finance-export", "--supports", "the Q4 discount totals",
              "--read-at", "2026-12-14T10:01", "--now", "2026-12-14T10:01")
    done = desk.json("mark", *PACK, "--id", "review-jordan", "--status", "done", "--evidence", "Jordan, 10:30, on v1: 'the figures check out'",
                     "--now", "2026-12-14T10:35")
    assert done["record"]["for_version"] == 1
    item = desk.item("2026-12-14T10:40", KEY)
    assert item["ready"] is False and any(w.startswith("review-jordan: done for version 1") and "version 2" in w for w in item["not_ready"])
    desk.json("mark", *PACK, "--id", "review-jordan", "--status", "requested", "--evidence", "sent v2 to Jordan, 10:45",
              "--now", "2026-12-14T10:45")  # a new round, of the version there is now
    desk.json("mark", *PACK, "--id", "review-jordan", "--status", "done", "--evidence", "Jordan, 11:10: 'v2 checks out too'",
              "--now", "2026-12-14T11:10")
    item = desk.item("2026-12-14T11:15", KEY)
    assert (item["ready"], prerequisite(item, "review-jordan")["for_version"]) == (True, 2)

    brief = ("--key", KEY, "--artifact", "brief")
    desk.json("promise", *brief, "--to", "Dana Fox", "--source", "Dana's ask, 2026-12-11", "--now", "2026-12-14T11:20")
    desk.json("require", *brief, *REVIEW, "--status", "done", "--now", "2026-12-14T11:21")  # done before any version was written
    first = desk.pack("2026-12-15-brief.md", "# Brief for Dana\n")
    desk.json("version", *brief, "--path", first, "--now", "2026-12-14T11:30")
    desk.json("source", *brief, "--version", "1", "--id", "price-list", "--supports", "the list prices", "--read-at", "2026-12-14T11:30",
              "--now", "2026-12-14T11:31")
    item = desk.item("2026-12-14T11:35", KEY, "brief")
    assert prerequisite(item, "review-jordan")["for_version"] == 0 and item["ready"] is False
    assert any("before any version was recorded" in w and "version 1" in w for w in item["not_ready"])
    desk.json("mark", *brief, "--id", "review-jordan", "--status", "done", "--for-version", "1",
              "--evidence", "Jordan, 11:40, on version 1: 'fine'", "--now", "2026-12-14T11:40")
    assert desk.item("2026-12-14T11:45", KEY, "brief")["ready"] is True


def test_a_decision_owed_by_a_named_person_is_the_state_until_it_is_made(tmp_path):
    desk = Desk(tmp_path)
    prepared(desk)
    desk.json("require", *PACK, "--id", "floor", "--kind", "decision", "--owner", "Dana Fox", "--days", "0",
              "--owes", "a yes or no on the pricing floor", "--source", "the deal desk's thread, 2026-12-12",
              "--consequence", "no ask can be made in the room", "--meanwhile", "draft both versions of the ask", "--now", "2026-12-14T09:10")
    item = desk.item("2026-12-14T09:15", KEY)
    assert item["state"] == "waiting for a named decision" and item["usable"] is True
    assert item["waiting_for"] == {"id": "floor", "owner": "Dana Fox", "owes": "a yes or no on the pricing floor"}
    text = desk.ready("status", "--now", "2026-12-14T09:15").stdout
    assert "waiting for Dana Fox's decision: a yes or no on the pricing floor" in text


def test_an_input_no_one_can_reach_stays_named_from_research_to_the_last_version(tmp_path):
    """The first review's finding 7: a source found unreachable while researching dropped out of view once a version was
    recorded, and the brief read ready."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T07:30")
    desk.json("discover", "--now", "2026-12-14T07:31")
    desk.json("source", *PACK, "--id", "q3-sales", "--supports", "Q3 sales by region", "--access", "none", "--provider", "Riley Chen",
              "--read-at", "2026-12-14T08:00", "--now", "2026-12-14T08:01")
    item = desk.item("2026-12-14T08:05", KEY)
    assert item["state"] == "researching" and [u["id"] for u in item["unresolved"]] == ["q3-sales"]
    line = next(row for row in desk.ready("status", "--now", "2026-12-14T08:05").stdout.splitlines() if "Pricing decision" in row)
    assert "unresolved: q3-sales" in line and "Riley Chen" in line
    path = desk.pack("2026-12-15-1000-pricing-decision.md", "# Pricing decision\n\nThe ask: hold the floor.\n")
    desk.json("version", *PACK, "--path", path, "--now", "2026-12-14T09:00")
    desk.json("source", *PACK, "--version", "1", "--id", "finance-export", "--supports", "the Q4 discount totals",
              "--read-at", "2026-12-14T08:50", "--now", "2026-12-14T09:01")
    item = desk.item("2026-12-14T09:05", KEY)
    assert item["ready"] is False and [u["id"] for u in item["unresolved"]] == ["q3-sales"]
    assert any("q3-sales" in gap and "Riley Chen" in gap for gap in item["gaps"])
    desk.json("source", *PACK, "--version", "1", "--id", "q3-sales", "--supports", "Q3 sales by region", "--access", "partial",
              "--range", "the regional tab, rows 1 to 40", "--read-at", "2026-12-14T09:10", "--now", "2026-12-14T09:10")
    item = desk.item("2026-12-14T09:15", KEY)
    assert (item["unresolved"], item["ready"]) == ([], True)  # read now, its range named


def test_a_promise_made_after_a_decline_goes_to_the_principal_an_inferred_one_does_not_and_a_whole_day_workshop_is_prepared(tmp_path):
    """The first review's findings 6 and 11: a promise on a superseded pack stayed superseded, and an all-day meeting
    read that morning counted as over. The second review's finding 8: an inferred one took the supersession back, and
    discover put it back, two entries at every retry."""
    desk = Desk(tmp_path)
    review = event("rv-1", "Partner review", "2026-12-10", "10:00", "11:00", me(), person("Dana Fox", domain="partner.example"))
    workshop = {**event("ws-1", "Strategy workshop", "2026-12-08", "09:00", "17:00", me(), person("Jordan Rivers")),
                "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-09"}}
    desk.reconcile(calendar_read(review), "2026-12-07T07:30")
    desk.json("discover", "--now", "2026-12-07T07:31")
    declined = {**review, "attendees": [me("declined"), person("Dana Fox", domain="partner.example")]}
    desk.reconcile(calendar_read(declined, workshop), "2026-12-08T07:30")
    found = desk.json("discover", "--now", "2026-12-08T07:31")
    assert [(d["occurrence"], d["artifact"]) for d in found["superseded"]] == [("pat@example.com|rv-1", "pack")]
    assert [d["occurrence"] for d in found["discovered"]] == ["pat@example.com|ws-1"]  # all day today: still ahead this morning
    desk.json("promise", "--key", "pat@example.com|rv-1", "--artifact", "pack", "--to", "Dana Fox",
              "--source", "the principal's note, 08:00: 'send Dana the pack anyway'", "--now", "2026-12-08T08:00")
    item = desk.item("2026-12-08T08:05", "pat@example.com|rv-1")
    assert item["state"] != "superseded" and "still owed" in item["decision"]
    again = desk.json("discover", "--now", "2026-12-08T08:06")
    assert again["superseded"] == [] and [(d["occurrence"], d["artifact"]) for d in again["decisions"]] == [("pat@example.com|rv-1", "pack")]
    notes, lines = ("--key", "pat@example.com|rv-1", "--artifact", "notes"), desk.lines("work")
    for now in ("2026-12-08T08:10", "2026-12-08T08:20", "2026-12-08T08:30"):  # no one asked for it: off with the meeting, once
        desk.json("promise", *notes, "--inferred", "--to", "Dana Fox", "--source", "background Dana may find useful", "--now", now)
        desk.json("discover", "--now", now)
    assert desk.lines("work") == lines + 2 and desk.item("2026-12-08T08:31", "pat@example.com|rv-1", "notes")["state"] == "superseded"


# ---- each open dependency carries its owner and its clock -------------------------------------------------------------

def test_an_open_dependency_must_carry_its_owner_what_is_owed_its_source_consequence_and_what_can_be_done_meanwhile(tmp_path):
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-07T07:30")
    desk.json("discover", "--now", "2026-12-07T07:31")
    full = {"--id": "invoice", "--kind": "input", "--owner": "Avery Lee (finance)", "--days": "3",
            "--owes": "the November invoice totals", "--source": "Avery's message, 2026-12-04 16:20",
            "--consequence": "the spend line stays an estimate", "--meanwhile": "use the October actuals, marked as such",
            "--need-by": "2026-12-11T12:00"}
    lines = desk.lines("work")
    for missing in ("--owner", "--owes", "--source", "--consequence", "--meanwhile"):
        args = [word for k, v in full.items() if k != missing for word in (k, v)]
        done = desk.ready("require", *PACK, *args, "--now", "2026-12-07T08:00")
        assert done.returncode == 2 and missing in done.stderr and len(done.stderr.strip().splitlines()) == 1, missing
    assert desk.lines("work") == lines
    desk.json("require", *PACK, *[word for pair in full.items() for word in pair], "--now", "2026-12-07T08:00")
    found = prerequisite(desk.item("2026-12-07T08:05", KEY), "invoice")
    assert {k: found[k] for k in ("owner", "owes", "source", "status", "consequence", "meanwhile", "days", "before", "need_by")} == {
        "owner": "Avery Lee (finance)", "owes": "the November invoice totals", "source": "Avery's message, 2026-12-04 16:20",
        "status": "open", "consequence": "the spend line stays an estimate", "meanwhile": "use the October actuals, marked as such",
        "days": 3, "before": "delivery", "need_by": "2026-12-11T12:00:00-05:00"}
    again = [word for k, v in full.items() if k not in ("--days", "--need-by") for word in (k, v)]
    desk.json("require", *PACK, *again, "--now", "2026-12-07T08:10")          # a later call that leaves them out keeps them
    found = prerequisite(desk.item("2026-12-07T08:15", KEY), "invoice")
    assert (found["days"], found["need_by"], found["status"]) == (3, "2026-12-11T12:00:00-05:00", "open")


# ---- a retry is idempotent and keeps what a person or another agent wrote --------------------------------------------

BOARD = event("qbp-1", "Quarterly board preview", "2026-12-22", "10:00", "11:00", me(), person("Avery Lee"), person("Blake Kim"))
BOARD_PACK = ("--key", "pat@example.com|qbp-1", "--artifact", "pack")
REVIEW_1 = ("--id", "review-1", "--kind", "review", "--owner", "Avery Lee", "--days", "2", "--owes", "a review of the draft",
            "--source", "the chair's note, 2026-11-30", "--consequence", "an unreviewed pack reaches the board",
            "--meanwhile", "tighten the summary page")


def test_a_second_run_records_nothing_and_keeps_a_hand_edited_title_and_another_agents_claim(tmp_path):
    desk = Desk(tmp_path)

    def run_all(now: str, by: str) -> None:
        desk.reconcile(calendar_read(BOARD), now)
        desk.json("discover", "--now", now, by=by)
        desk.json("promise", *BOARD_PACK, "--to", "the board members", "--read-days", "2",
                  "--source", "the chair's note, 2026-11-30: 'the pack two business days ahead'", "--now", now, by=by)
        desk.json("require", *BOARD_PACK, *REVIEW_1, "--now", now, by=by)

    run_all("2026-12-01T08:00", "seat-claude")
    edited = desk.json("edit", *BOARD_PACK, "--field", "title", "--text", "Board preview: the pricing ask", "--now", "2026-12-01T08:10")
    assert edited["recorded"] is True
    claimed = desk.json("claim", *BOARD_PACK, "--id", "review-1", "--now", "2026-12-01T08:11", by="seat-codex")
    assert claimed["recorded"] is True and claimed["record"]["claimed_by"] == "seat-codex"
    counts = (desk.lines("occurrences"), desk.lines("work"))

    run_all("2026-12-01T09:00", "seat-claude")                         # the same run again, as a retry
    assert (desk.lines("occurrences"), desk.lines("work")) == counts
    held = desk.ready("require", *BOARD_PACK, *REVIEW_1[:-2], "--meanwhile", "something else", "--now", "2026-12-01T09:05")
    assert held.returncode == 1 and "HELD" in held.stdout and "seat-codex" in held.stdout
    assert desk.lines("work") == counts[1]

    desk.reconcile(calendar_read({**BOARD, "summary": "Q4 board preview"}), "2026-12-02T08:00", trigger="amendment")
    assert desk.json("discover", "--now", "2026-12-02T08:01")["discovered"] == []
    assert desk.lines("work") == counts[1]                              # the calendar's new title is read, never written over
    item = desk.item("2026-12-02T08:05", "pat@example.com|qbp-1")
    assert (item["title"], item["calendar_title"], item["hand_edited"]) == ("Board preview: the pricing ask", "Q4 board preview", ["title"])
    review = prerequisite(item, "review-1")
    assert (review["claimed_by"], review["meanwhile"]) == ("seat-codex", "tighten the summary page")
    released = desk.json("release", *BOARD_PACK, "--id", "review-1", "--now", "2026-12-02T08:10", by="seat-codex")
    assert released["record"]["claimed_by"] is None
    path = desk.pack("2026-12-22-1000-quarterly-board-preview.md", "# Board preview: the pricing ask\n")
    desk.json("version", *BOARD_PACK, "--path", path, "--now", "2026-12-02T08:11")
    desk.json("source", *BOARD_PACK, "--version", "1", "--id", "deck", "--supports", "the quarter's figures",
              "--read-at", "2026-12-02T08:11", "--now", "2026-12-02T08:11")
    desk.json("mark", *BOARD_PACK, "--id", "review-1", "--status", "done", "--evidence", "Avery's reply, 08:11", "--now", "2026-12-02T08:11")
    desk.json("claim", *BOARD_PACK, "--now", "2026-12-02T08:12", by="seat-codex")  # the whole pack, this time
    lines = desk.lines("work")
    recorded = desk.json("status", "--record", "--now", "2026-12-02T08:13")  # by seat-claude: the pack is ready, and it waits
    assert recorded["held"] == [{"occurrence": "pat@example.com|qbp-1", "artifact": "pack", "held_by": "seat-codex"}]
    assert desk.lines("work") == lines
    assert "held" not in desk.json("status", "--record", "--now", "2026-12-02T08:14", by="seat-codex")
    assert desk.lines("work") == lines + 1  # the seat that holds it records it


# ---- the skill binds it ---------------------------------------------------------------------------------------------

def test_the_skill_binds_ready_and_documents_the_api_its_keys_and_files():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    rules = text.split("## Binding rules")[1].split("## Contents")[0]
    rule = next((line for line in rules.splitlines() if "`readiness.py`" in line), "")
    assert rule[:3].rstrip(". ").isdigit() and "ready" in rule and "waived by the principal" in rule
    assert "references/readiness.md" in text.split("## Contents")[1] and len(text.encode("utf-8")) <= 8000
    reference = " ".join((SKILL / "references" / "readiness.md").read_text(encoding="utf-8").split())
    for words in ("readiness.py discover", "readiness.py promise", "readiness.py require", "readiness.py mark", "readiness.py waive",
                  "readiness.py source", "readiness.py version", "readiness.py edit", "readiness.py claim", "readiness.py release",
                  "readiness.py reopen", "readiness.py status", "discovered", "researching", "work in progress",
                  "waiting for a named decision", "ready", "superseded", "calendar account, occurrence id, artifact version and prerequisite",
                  "work/<host>.jsonl", "occurrences/<host>.jsonl", "schedule/<host>.jsonl", "forward-inventory.md", "lead_times.py"):
        assert words in reference, words
