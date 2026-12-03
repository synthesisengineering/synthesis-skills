"""A meeting's brief carries the calendar conflict it is a side of until the conflict is settled.

A62, the operations seat's report of 2026-12-02: the brief of a standing 1:1 that a workshop overlapped showed no
usable minutes, read "nothing open" and recommended catching up next time, while the 1:1 had been missed and a
replacement promised. `brief.py` now reads the Chief of Staff's conflict ledger (`conflicts.py`): the principal's brief
carries a Conflict row for each unsettled conflict on its meeting, its prep status never says nothing is open while one
is, and a change in the conflict changes the brief's evidence, so the day-start refreshes it. Every person, meeting and
date here is invented. Committed before the change.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
BRIEF, READINESS = SCRIPTS / "brief.py", SCRIPTS / "readiness.py"
COS = SCRIPTS.parents[1] / "synthesis-chief-of-staff" / "scripts"
OCCURRENCES, CONFLICTS = COS / "occurrences.py", COS / "conflicts.py"
SEATS = ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "SYNTHESIS_HOME")
ACCOUNT = "pat@example.com"
PREFS = {"timezone": "America/New_York", "principal_addresses": [ACCOUNT], "working_hours": {"start": "09:00", "end": "17:00"},
         "meeting_defaults": {"minimum_notice_hours": 24}, "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}
MON, WED, THU = "2026-12-14", "2026-12-16", "2026-12-17"
WEEKLY_KEY = f"{ACCOUNT}|pc-weekly_20261216"


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def attendee(name: str, email: str, **more) -> dict:
    return {"email": email, "displayName": name, "responseStatus": "accepted", **more}


ME = {"email": ACCOUNT, "displayName": "Pat Example", "self": True, "responseStatus": "accepted"}
WEEKLY = {"id": "pc-weekly_20261216", "summary": "Pat / Casey weekly", "start": at(WED, "10:30"), "end": at(WED, "11:00"),
          "calendar": ACCOUNT, "status": "confirmed", "iCalUID": "pc-weekly@example.com", "recurringEventId": "pc-weekly",
          "originalStartTime": at(WED, "10:30"), "organizer": {"email": ACCOUNT, "self": True},
          "attendees": [ME, attendee("Casey Lee", "casey@example.com")]}
WORKSHOP = {"id": "ws-1216", "summary": "Pricing workshop", "start": at(WED, "10:30"), "end": at(WED, "12:30"), "calendar": ACCOUNT,
            "status": "confirmed", "iCalUID": "ws-1216@partner.example", "organizer": {"email": "morgan@partner.example", "displayName": "Morgan Hale"},
            "attendees": [ME, attendee("Morgan Hale", "morgan@partner.example", organizer=True), attendee("Riley Chen", "riley@partner.example")]}
BUDGET = {"id": "bs-1217", "summary": "Budget sync", "start": at(THU, "09:30"), "end": at(THU, "10:00"), "calendar": ACCOUNT,
          "status": "confirmed", "iCalUID": "bs-1217@example.com", "organizer": {"email": ACCOUNT, "self": True},
          "attendees": [ME, attendee("Alex Kim", "alex@example.com")]}


def week(first: str = MON, through: str = "2026-12-23") -> dict:
    return {"window": {"from": first, "through": through}, "calendars": [{"id": ACCOUNT, "read": True, "timeZone": "America/New_York"}],
            "events": [WEEKLY, WORKSHOP, BUDGET]}


class Desk:
    """One workspace's private records and the principal's preferences, in a home of the test's own."""

    def __init__(self, tmp_path: Path):
        self.tmp, self.root = tmp_path, tmp_path / "knowledge"
        self.store, self.packs = self.root / "meeting-readiness", self.root / "meeting-preps"
        self.packs.mkdir(parents=True)
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(PREFS), encoding="utf-8")
        home = tmp_path / "home"
        self.env = {**{k: v for k, v in os.environ.items() if k not in SEATS}, "HOME": str(home), "TZ": "America/New_York",
                    "SYNTHESIS_HOME": str(home / ".synthesis" / "v5")}
        self.reads = 0

    def run(self, script: Path, command: str, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), command, "--store", str(self.store), "--config", str(self.config),
                               "--by", "ops-seat", *map(str, args)], capture_output=True, text=True, env=self.env)

    def json(self, script: Path, command: str, *args, codes=(0, 1)) -> dict:
        done = self.run(script, command, *args, "--json")
        assert done.returncode in codes and done.stdout.strip().startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def reconcile(self, read: dict, now: str, trigger: str = "day-start") -> Path:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        done = self.run(OCCURRENCES, "reconcile", "--read", path, "--trigger", trigger, "--now", now)
        assert done.returncode == 0, done.stderr
        return path

    def sources(self, now: str, sweep: str, read: str) -> None:
        """The latest completed sweep, then the occurrence, its thread and the participants' messages read after it."""
        occ = ("--key", WEEKLY_KEY, "--artifact", "pack")
        self.json(BRIEF, "source", *occ, "--id", "sweep", "--kind", "sweep", "--supports", "the morning sweep", "--read-at", sweep,
                  "--now", now, codes=(0,))
        for ident, kind in (("invitation", "occurrence"), ("thread", "thread"), ("messages", "messages")):
            self.json(BRIEF, "source", *occ, "--id", ident, "--kind", kind, "--supports", f"the {ident} as it stands",
                      "--read-at", read, "--account", ACCOUNT, "--now", now, codes=(0,))


def test_the_brief_of_a_meeting_in_an_unsettled_conflict_carries_it_and_never_says_nothing_is_open(tmp_path):
    desk = Desk(tmp_path)
    monday = desk.reconcile(week(), f"{MON}T09:05")
    cid = desk.json(CONFLICTS, "scan", "--now", f"{MON}T09:06")["conflicts"][0]["id"]
    desk.json(CONFLICTS, "propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T10:00",
              "--end", f"{THU}T10:30", "--read", monday, "--why", "the standing 1:1 moves more easily", "--now", f"{MON}T09:10", codes=(0,))
    desk.reconcile(week(WED), f"{WED}T07:30")
    desk.json(CONFLICTS, "scan", "--now", f"{WED}T07:31")
    desk.json(READINESS, "discover", "--now", f"{WED}T07:32")
    desk.sources(f"{WED}T07:40", sweep=f"{WED}T07:30", read=f"{WED}T07:35")
    written = desk.json(BRIEF, "write", "--key", WEEKLY_KEY, "--purpose", "Casey's weekly check-in.", "--ask",
                        "Casey's read on the Q1 hiring plan.", "--now", f"{WED}T07:45", codes=(0,))
    body = Path(written["path"]).read_text(encoding="utf-8")
    row = next(line for line in body.splitlines() if line.startswith("**Conflict:**"))
    assert cid in row and "Pricing workshop" in row and "open" in row
    assert "nothing open" not in body

    desk.reconcile(week(WED, THU), f"{WED}T11:05", trigger="sweep")  # read after the start: both still there
    desk.json(CONFLICTS, "scan", "--now", f"{WED}T11:06")
    status = desk.json(BRIEF, "status", "--now", f"{WED}T11:07", "--key", WEEKLY_KEY)
    pack = next(b for b in status["briefs"] if b["artifact"] == "pack")
    assert pack["evidence"] == "changed" and "Conflict" in {c["id"] for c in pack["changes"]}
    assert "missed" in pack["prep_status"] and "nothing open" not in pack["prep_status"]
