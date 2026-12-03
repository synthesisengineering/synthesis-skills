"""The brief pipeline: a meeting brief built from sources read and recorded, honest about what it lacks, scoped to the
readers of each pack, and a meeting's decisions and commitments carried on.

R13 (2026-11-30, the principal's request through the operations seat), requirements 3 to 9 and four of its acceptance
rows, built on the readiness records of requirements 1, 2, 7, 11 and 12 (`occurrences.py`, `readiness.py`). `brief.py`
records each source a brief reads with its kind, read time or version, the account that read it and the fact it
supports; marks an early brief's missing sources and updates the same brief in place when they are read; keeps each
agenda item's question, decision maker, evidence, deliverable, dependents and due time apart, a request apart from an
inferred contribution, and a failed search open until a bounded read or a named gap; moves what needs the principal
through draft, staged, approved, sent and acknowledged, a send recorded as sent only when its source shows it; writes the
private brief and each room's pack from records scoped to their readers; and closes the loop into the owning project and
the next meeting's dependencies. `prep_lint.py --brief` and `--share` check the text, and `meeting_briefs.py --store`
judges a brief by its evidence. Every person, meeting and figure here is invented. Committed before the script.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
BRIEF, READINESS, LINT = SCRIPTS / "brief.py", SCRIPTS / "readiness.py", SCRIPTS / "prep_lint.py"
SKILL = SCRIPTS.parent
SKILLS = SKILL.parent
OCCURRENCES = SKILLS / "synthesis-chief-of-staff" / "scripts" / "occurrences.py"
MEETING_BRIEFS = SKILLS / "synthesis-daily-rituals" / "scripts" / "meeting_briefs.py"
SEATS = ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "SYNTHESIS_HOME")
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com"], "working_hours": {"start": "09:00", "end": "17:00"},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}
ACCOUNT = "pat@example.com"


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def me(answer: str = "accepted") -> dict:
    return {"email": ACCOUNT, "displayName": "Pat Example", "self": True, "responseStatus": answer}


def person(name: str, answer: str = "accepted", domain: str = "example.com") -> dict:
    return {"email": f"{name.split()[0].lower()}@{domain}", "displayName": name, "responseStatus": answer}


def event(ident: str, title: str, day: str, start: str, end: str, *people: dict, **more) -> dict:
    return {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end), "attendees": list(people),
            "calendar": ACCOUNT, "status": "confirmed", "iCalUID": f"{ident}@example.com",
            "organizer": {"email": ACCOUNT, "self": True}, **more}


def calendar_read(*events: dict) -> dict:
    return {"window": {"from": "2026-12-01", "through": "2027-01-31"},
            "calendars": [{"id": ACCOUNT, "read": True, "timeZone": "America/New_York"}], "events": list(events)}


PRICING = event("pd-1", "Pricing decision", "2026-12-15", "10:00", "11:00", me(), person("Jordan Rivers"),
                person("Dana Fox", domain="partner.example"))
KEY = f"{ACCOUNT}|pd-1"
OCC = ("--key", KEY)
AIMS = ("--purpose", "Agree the 2027 pricing floor with the partner.", "--ask", "Dana's yes on holding the floor at the Q4 discount.")


class Desk:
    """One workspace's private records (its readiness folder, prep packs and projects) and the principal's
    preferences, in a home of the test's own, so no seat's board or session is read."""

    def __init__(self, tmp_path: Path):
        self.tmp, self.root = tmp_path, tmp_path / "knowledge"
        self.store, self.packs = self.root / "meeting-readiness", self.root / "meeting-preps"
        self.config = tmp_path / "preferences.json"
        self.config.write_text(json.dumps(PREFS), encoding="utf-8")
        self.packs.mkdir(parents=True)
        home = tmp_path / "home"
        self.env = {**{k: v for k, v in os.environ.items() if k not in SEATS}, "HOME": str(home), "TZ": "America/New_York",
                    "SYNTHESIS_HOME": str(home / ".synthesis" / "v5")}
        self.reads = 0

    def run(self, script: Path, command: str, *args, by: str = "seat-claude") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), command, "--store", str(self.store), "--config", str(self.config),
                               "--by", by, *map(str, args)], capture_output=True, text=True, env=self.env)

    def json(self, script: Path, command: str, *args, codes=(0,), by: str = "seat-claude") -> dict:
        done = self.run(script, command, *args, "--json", by=by)
        assert done.returncode in codes and done.stdout.strip().startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def brief(self, command: str, *args, **kwargs) -> dict:
        return self.json(BRIEF, command, *args, **kwargs)

    def refused(self, command: str, *args, word: str) -> str:
        """A refusal: exit 2, one line on the error stream that names `word`, nothing on the output."""
        done = self.run(BRIEF, command, *args)
        assert done.returncode == 2 and word in done.stderr and len(done.stderr.strip().splitlines()) == 1 and not done.stdout, (
            command, word, done.returncode, done.stdout, done.stderr)
        return done.stderr

    def reconcile(self, read: dict, now: str, trigger: str = "day-start") -> None:
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        done = self.run(OCCURRENCES, "reconcile", "--read", path, "--trigger", trigger, "--now", now)
        assert done.returncode == 0, done.stderr

    def status(self, now: str, *args) -> dict:
        return self.brief("status", "--now", now, *args, codes=(0, 1))

    def readiness(self, now: str, key: str, artifact: str = "pack") -> dict:
        return next(i for i in self.json(READINESS, "status", "--now", now, "--key", key)["items"] if i["artifact"] == artifact)

    def lines(self, journal: str) -> int:
        return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in (self.store / journal).glob("*.jsonl"))

    def entries(self, journal: str) -> list:
        return [json.loads(row) for f in sorted((self.store / journal).glob("*.jsonl"))
                for row in f.read_text(encoding="utf-8").splitlines()]

    def lint(self, path: Path, *flags: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(LINT), *flags, str(path)], capture_output=True, text=True, env=self.env)

    def meeting_briefs(self, read: dict, now: str) -> dict:
        path = self.tmp / "today.json"
        path.write_text(json.dumps(read), encoding="utf-8")
        done = subprocess.run([sys.executable, str(MEETING_BRIEFS), "--events", str(path), "--packs", str(self.packs),
                               "--config", str(self.config), "--now", now, "--store", str(self.store), "--json"],
                              capture_output=True, text=True, env=self.env)
        assert done.returncode in (0, 1) and done.stdout.startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)


def refreshed(desk: Desk, key: str, now: str, sweep: str = "2026-12-14T18:00", read: str = "2026-12-14T21:50",
              artifact: str = "pack") -> None:
    """What a brief stands on: the latest completed sweep, then the occurrence, its live thread and the participants'
    recent messages read again after it (requirement 3)."""
    occ = ("--key", key, "--artifact", artifact)
    desk.brief("source", *occ, "--id", "sweep", "--kind", "sweep", "--supports", "the day-end sweep: mail, chat and the calendars",
               "--read-at", sweep, "--now", now)
    for ident, kind, says in (("invitation", "occurrence", "the invitation, its agenda and its people as they stand"),
                              ("thread", "thread", "the meeting's thread, read whole"),
                              ("messages", "messages", "the participants' messages since the sweep")):
        desk.brief("source", *occ, "--id", ident, "--kind", kind, "--supports", says, "--read-at", read, "--account", ACCOUNT,
                   "--now", now)


def one(found: list, **match) -> dict:
    hits = [x for x in found if all(x.get(k) == v for k, v in match.items())]
    assert len(hits) == 1, (match, found)
    return hits[0]


# ---- requirement 3: refresh the sources before drafting ---------------------------------------------------------------

def test_a_source_is_recorded_with_its_version_or_read_time_and_the_fact_it_supports(tmp_path):
    """Record source, version or read time and the fact it supports; limit sources to the authorized account; never
    export confidential context in a search query; draft only after the latest completed sweep and a direct read again
    of the occurrence, its live thread and the participants' recent messages."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-14T18:01")
    export = (*OCC, "--id", "finance-export", "--kind", "document", "--account", ACCOUNT, "--now", "2026-12-14T21:45")
    desk.refused("source", *export, "--read-at", "2026-12-14T21:40", word="--supports")
    desk.refused("source", *export, "--supports", "the Q4 discount totals", word="--read-at")
    desk.refused("source", *export, "--supports", "the Q4 discount totals", "--read-at", "2026-12-14T22:30", word="after now")
    bare = (*OCC, "--id", "finance-export", "--kind", "document", "--supports", "the Q4 discount totals", "--read-at", "2026-12-14T21:40",
            "--now", "2026-12-14T21:45")
    desk.refused("source", *bare, word="--account")                                  # a document is read through an account
    desk.refused("source", *bare, "--account", "pat@home.example", word="pat@home.example")   # and only this workspace's
    assert not (desk.store / "briefs").exists()

    first = desk.brief("source", *export, "--supports", "the Q4 discount totals by partner", "--read-at", "2026-12-14T21:40",
                       "--source-version", "revision 14, edited 2026-12-13 16:02", "--link", "https://docs.example.com/finance-export")
    assert first["recorded"] is True
    assert {k: first["record"][k] for k in ("kind", "supports", "read_at", "source_version", "account", "link")} == {
        "kind": "document", "supports": "the Q4 discount totals by partner", "read_at": "2026-12-14T21:40:00-05:00",
        "source_version": "revision 14, edited 2026-12-13 16:02", "account": ACCOUNT, "link": "https://docs.example.com/finance-export"}
    counts = (desk.lines("briefs"), desk.lines("work"))
    again = desk.brief("source", *export, "--supports", "the Q4 discount totals by partner", "--read-at", "2026-12-14T21:40",
                       "--source-version", "revision 14, edited 2026-12-13 16:02")
    assert again["recorded"] is False and (desk.lines("briefs"), desk.lines("work")) == counts   # a retry writes nothing
    research = [e["set"]["sources"]["finance-export"] for e in desk.entries("work") if e["op"] == "source"]
    assert research == [{"supports": "the Q4 discount totals by partner", "read_at": "2026-12-14T21:40:00-05:00", "access": "ok",
                         "source_version": "revision 14, edited 2026-12-13 16:02", "account": ACCOUNT}]  # readiness holds the same read

    desk.brief("restrict", "--subject", "falcon", "--terms", "Falcon,the acquisition", "--people", "jordan@example.com",
               "--source", "the general counsel's note, 2026-12-01: 'Falcon stays with the steering group'", "--now", "2026-12-14T21:46")
    web = (*OCC, "--id", "web", "--kind", "external", "--supports", "the partner's public list prices for 2027",
           "--read-at", "2026-12-14T21:47", "--now", "2026-12-14T21:48")
    desk.refused("source", *web, "--query", "Falcon pricing floor partner.example", word="Falcon")   # confidential context
    desk.brief("source", *web, "--query", "partner.example list prices 2027")

    said = desk.refused("write", *OCC, *AIMS, "--now", "2026-12-14T21:50", word="refresh")
    assert "sweep" in said and "thread" in said and "messages" in said
    refreshed(desk, KEY, "2026-12-14T21:55")
    written = desk.brief("write", *OCC, *AIMS, "--now", "2026-12-14T22:00")
    sources = {s["id"]: s for s in desk.status("2026-12-14T22:01", "--key", KEY)["sources"]}
    assert (sources["finance-export"]["read_at"], sources["thread"]["kind"], sources["web"]["query"]) == (
        "2026-12-14T21:40:00-05:00", "thread", "partner.example list prices 2027")
    evidence = Path(written["path"]).read_text(encoding="utf-8").split("## Evidence", 1)[1]
    line = next(row for row in evidence.splitlines() if "finance-export" in row)
    assert "[finance-export](https://docs.example.com/finance-export)" in line and "revision 14" in line
    assert "21:40" in line and "the Q4 discount totals by partner" in line
    version = [e["set"]["sources"] for e in desk.entries("work") if e["op"] == "source" and e["key"][3] == "1"]
    assert {sid for sources in version for sid in sources} >= {"finance-export", "invitation", "thread", "messages", "sweep", "web"}

    desk.reconcile(calendar_read({**PRICING, "attendees": [*PRICING["attendees"], person("Casey Morgan")]}), "2026-12-14T22:30",
                   trigger="amendment")
    said = desk.refused("write", *OCC, "--now", "2026-12-14T22:35", word="refresh")   # read again after the meeting changed
    assert "changed" in said and "people" in said


# ---- requirement 4: get the early meeting right -----------------------------------------------------------------------

KICKOFF = event("kc-1", "Kickoff call", "2026-12-15", "09:00", "09:30", me(), person("Riley Chen", domain="client.example"))
KICK = f"{ACCOUNT}|kc-1"


def test_an_early_brief_marks_its_missing_sources_and_is_updated_in_place_never_by_a_newer_file_time(tmp_path):
    """When the full sweep would finish after the first meeting: a focused sweep now, a usable early brief that names
    what it has not read, then the same brief updated when the full sweep reads it, the change surfaced while it can
    still help. A file's time says nothing of its evidence."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(KICKOFF), "2026-12-15T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:31")
    occ = ("--key", KICK)
    refreshed(desk, KICK, "2026-12-15T07:36", read="2026-12-15T07:35")                       # the focused sweep
    for ident, kind, says in (("scope-deck", "deck", "the client's latest scope slide"),
                              ("client-mail", "messages", "the client's mail since the day-end")):
        desk.brief("source", *occ, "--id", ident, "--kind", kind, "--expected", "--due", "2026-12-15T09:40", "--supports", says,
                   "--now", "2026-12-15T07:37")
    desk.brief("item", *occ, "--id", "scope", "--question", "Is phase 2 still in scope?", "--decider", "Riley Chen",
               "--due", "2026-12-15T09:00", "--asked-by", "Riley Chen", "--request", "Riley's invitation, 2026-12-12: 'confirm the scope'",
               "--asked-on", "2026-12-12", "--names-none", "--now", "2026-12-15T07:38")
    early = desk.brief("write", *occ, "--purpose", "Confirm the project's scope with the client.",
                       "--ask", "Riley's confirmation that phase 2 stays in.", "--now", "2026-12-15T07:40")
    path = Path(early["path"])
    assert (path, early["version"]) == (desk.packs / "2026-12-15-0900-kickoff-call.md", 1)
    body = path.read_text(encoding="utf-8")
    missing = next(row for row in body.splitlines() if row.startswith("**Missing sources:**"))
    assert "scope-deck" in missing and "client-mail" in missing and "09:40" in missing
    seen = one(desk.status("2026-12-15T07:41", "--key", KICK)["briefs"], artifact="pack")
    assert (seen["evidence"], [m["id"] for m in seen["missing"]]) == ("early", ["client-mail", "scope-deck"])
    ready = desk.readiness("2026-12-15T07:41", KICK)
    assert (ready["usable"], ready["ready"]) == (True, False)
    assert any(w.startswith("read-scope-deck") for w in ready["not_ready"])               # readiness waits for the read too
    pack = desk.meeting_briefs(calendar_read(KICKOFF), "2026-12-15T07:45")["brief"][0]["pack"]
    assert (pack["action"], pack["path"]) == ("briefed", str(path))
    assert pack["evidence"]["early"] == ["client-mail", "scope-deck"]

    later = path.stat().st_mtime + 3600
    os.utime(path, (later, later))                                                         # a newer file time, no new evidence
    assert one(desk.status("2026-12-15T08:10", "--key", KICK)["briefs"], artifact="pack")["evidence"] == "early"
    assert path.read_text(encoding="utf-8") == body

    desk.brief("source", *occ, "--id", "scope-deck", "--kind", "deck", "--read-at", "2026-12-15T08:20", "--account", ACCOUNT,
               "--supports", "the scope slide now drops phase 2", "--item", "scope", "--now", "2026-12-15T08:21")
    desk.brief("source", *occ, "--id", "client-mail", "--kind", "messages", "--read-at", "2026-12-15T08:22", "--account", ACCOUNT,
               "--supports", "no client mail since the day-end", "--now", "2026-12-15T08:23")
    seen = one(desk.status("2026-12-15T08:25", "--key", KICK)["briefs"], artifact="pack")
    assert (seen["evidence"], seen["missing"], seen["surface"]["minutes_before"]) == ("changed", [], 35)
    deck = one(seen["changes"], id="scope-deck")
    assert deck["now"]["supports"] == "the scope slide now drops phase 2" and deck["affects"][0]["item"] == "scope"
    pack = desk.meeting_briefs(calendar_read(KICKOFF), "2026-12-15T08:26")["brief"][0]["pack"]
    assert (pack["action"], pack["path"]) == ("refresh", str(path))

    updated = desk.brief("write", *occ, "--now", "2026-12-15T08:30")
    assert (updated["path"], updated["version"]) == (str(path), 2)
    assert sorted(p.name for p in desk.packs.iterdir()) == [path.name]                    # the same brief, never a second
    body = path.read_text(encoding="utf-8")
    assert "**Missing sources:**" not in body and "the scope slide now drops phase 2" in body
    assert one(desk.status("2026-12-15T08:31", "--key", KICK)["briefs"], artifact="pack")["evidence"] == "current"
    assert desk.meeting_briefs(calendar_read(KICKOFF), "2026-12-15T08:32")["brief"][0]["pack"]["action"] == "briefed"
    assert (desk.readiness("2026-12-15T08:32", KICK)["version"], desk.readiness("2026-12-15T08:32", KICK)["ready"]) == (2, True)


# ---- requirement 5: research, action and decision kept apart ------------------------------------------------------------

def test_an_items_parts_stay_apart_a_request_apart_from_an_inferred_contribution_and_a_failed_search_ends_in_a_read_or_a_gap(tmp_path):
    """For each agenda item: the question, decision maker, evidence, promised deliverable, people who depend on it and
    due time. A request explicitly made is told from an inferred useful contribution; a quoted reply is read beyond;
    permissions, proposals, estimates, planned releases, spend, acceptance and publication are different facts; a
    search that finds nothing needs a bounded direct read or an explicit gap."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-14T18:01")
    desk.json(READINESS, "promise", *OCC, "--artifact", "pricing-sheet", "--to", "Dana Fox", "--source", "Dana's email, 2026-12-10 09:12",
              "--now", "2026-12-14T18:02")
    now = ("--now", "2026-12-14T18:10")
    for ident, kind, says in (("estimate-memo", "document", "the integration's cost estimate"), ("invoices", "tracker", "the integration's invoices"),
                              ("jordan-reply", "messages", "Jordan's reply, quoting Dana"), ("dana-yes", "messages", "Dana's own message of 12-13"),
                              ("crm-reports", "document", "every churn report in the CRM for 2026")):
        desk.brief("source", *OCC, "--id", ident, "--kind", kind, "--supports", says, "--read-at", "2026-12-14T18:05", "--account", ACCOUNT,
                   *(("--quoted",) if ident == "jordan-reply" else ()), *now)
    floor = (*OCC, "--id", "floor", "--question", "Hold the 2027 floor at the Q4 discount?", "--decider", "Dana Fox",
             "--due", "2026-12-15T10:00", "--needs", "acceptance", "--deliverable", "pricing-sheet",
             "--dependents", "Jordan Rivers (sales);the partner's finance team")
    asked = ("--asked-by", "Dana Fox", "--request", "Dana's email, 2026-12-10 09:12: 'bring the sheet and your recommendation'",
             "--asked-on", "2026-12-10", "--names-none")
    desk.refused("item", *floor, *now, word="--inferred")                                  # neither asked for nor inferred
    desk.refused("item", *floor, *asked, "--inferred", *now, word="--inferred")            # and never both
    desk.refused("item", *floor, "--asked-by", "Dana Fox", *now, word="--request")
    desk.refused("item", *OCC, "--id", "deck", "--question", "Show the deck?", "--decider", "Dana Fox", "--due", "2026-12-15T10:00",
                 "--deliverable", "board-deck", "--inferred", *now, word="board-deck")     # a deliverable no one promised
    desk.brief("item", *floor, *asked, *now)
    desk.brief("item", *OCC, "--id", "churn", "--question", "Would a lower floor cut churn?", "--decider", "the principal",
               "--due", "2026-12-15T10:00", "--needs", "measure:churn", "--inferred", *now)
    desk.brief("item", *OCC, "--id", "cost", "--question", "What has the integration cost so far?", "--decider", "Jordan Rivers",
               "--due", "2026-12-15T10:00", "--needs", "spend", "--inferred", *now)
    items = {i["id"]: i for i in desk.status("2026-12-14T18:11", "--key", KEY)["items"]}
    assert {k: items["floor"][k] for k in ("question", "decider", "deliverable", "dependents", "due", "request", "inferred")} == {
        "question": "Hold the 2027 floor at the Q4 discount?", "decider": "Dana Fox", "deliverable": "pricing-sheet",
        "dependents": ["Jordan Rivers (sales)", "the partner's finance team"], "due": "2026-12-15T10:00:00-05:00",
        "request": {"asked_by": "Dana Fox", "source": "Dana's email, 2026-12-10 09:12: 'bring the sheet and your recommendation'",
                    "asked_on": "2026-12-10"},
        "inferred": False}
    assert (items["churn"]["inferred"], items["churn"]["request"], items["floor"]["evidence"]) == (True, None, [])

    desk.brief("fact", *OCC, "--id", "estimate", "--item", "cost", "--kind", "estimate", "--says", "about $40,000 in all",
               "--source", "estimate-memo", *now)
    cost = one(desk.status("2026-12-14T18:12", "--key", KEY)["items"], id="cost")
    assert cost["answered"] is False and "a cost estimate" in cost["why"] and "actual spend" in cost["why"]
    desk.brief("fact", *OCC, "--id", "spent", "--item", "cost", "--kind", "spend", "--says", "$38,200 invoiced to date",
               "--source", "invoices", *now)
    desk.brief("fact", *OCC, "--id", "proposed", "--item", "floor", "--kind", "proposal", "--says", "Dana proposed holding at 12%",
               "--source", "dana-yes", *now)
    desk.brief("fact", *OCC, "--id", "accepted", "--item", "floor", "--kind", "acceptance", "--says", "Dana: 'we accept 12%'",
               "--source", "jordan-reply", *now)
    items = {i["id"]: i for i in desk.status("2026-12-14T18:13", "--key", KEY)["items"]}
    assert items["cost"]["answered"] is True and items["cost"]["evidence"] == ["estimate", "spent"]
    assert items["floor"]["answered"] is False and "quoted" in items["floor"]["why"]       # read beyond the quoted reply
    desk.brief("fact", *OCC, "--id", "accepted", "--item", "floor", "--kind", "acceptance", "--says", "Dana: 'we accept 12%'",
               "--source", "dana-yes", *now)
    assert one(desk.status("2026-12-14T18:14", "--key", KEY)["items"], id="floor")["answered"] is True

    desk.brief("search", *OCC, "--id", "s1", "--item", "churn", "--in", "the CRM's churn reports, 2026", "--query", "churn by price floor",
               "--found", "0", *now)
    found = desk.status("2026-12-14T18:15", "--key", KEY)
    assert one(found["searches"], id="s1")["state"] == "open"
    text = desk.run(BRIEF, "status", "--now", "2026-12-14T18:15")
    assert text.returncode == 1 and "s1" in text.stdout and "bounded" in text.stdout
    desk.refused("search", *OCC, "--id", "s1", "--read", "every churn report in the CRM for 2026", *now, word="--source")
    desk.brief("search", *OCC, "--id", "s1", "--read", "every churn report in the CRM for 2026, read one by one", "--source", "crm-reports", *now)
    desk.brief("search", *OCC, "--id", "s2", "--item", "churn", "--in", "#pricing, 2026-12-01 to 2026-12-14", "--query", "churn",
               "--found", "0", *now)
    desk.brief("search", *OCC, "--id", "s2", "--gap", "no churn figure by price floor exists; Avery Lee (finance) could build one", *now)
    found = desk.status("2026-12-14T18:16", "--key", KEY)
    assert (one(found["searches"], id="s1")["state"], one(found["searches"], id="s2")["state"]) == ("read", "gap")
    churn = one(found["items"], id="churn")
    assert churn["answered"] is False and "Avery Lee (finance) could build one" in churn["why"]


# ---- requirement 6: the preparatory work, and what waits for the principal -------------------------------------------

def test_a_draft_a_sent_item_and_an_acknowledged_item_are_distinct_states_and_a_principal_only_send_waits_for_its_source(tmp_path):
    """Stage the exact action, obtain its required approval, allow review time, then verify the resulting state. Honor
    a principal-only send. A draft, a sent item and an acknowledged item have distinct states."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-14T07:31")
    sheet = (*OCC, "--artifact", "pricing-sheet")
    desk.json(READINESS, "promise", *sheet, "--to", "Dana Fox", "--source", "Dana's email, 2026-12-10 09:12", "--now", "2026-12-14T07:32")
    send = (*sheet, "--id", "send-sheet")
    drafted = desk.brief("action", *send, "--kind", "send", "--to", "dana@partner.example", "--deadline", "2026-12-14T17:00",
                         "--review-hours", "2", "--what", "Email Dana Fox the pricing sheet, the cover note in its first lines",
                         "--state", "draft", "--now", "2026-12-14T09:00")
    assert drafted["record"]["state"] == "draft"
    desk.refused("action", *send, "--state", "sent", "--source", "the sent mail", "--read-at", "2026-12-14T09:05",
                 "--now", "2026-12-14T09:06", word="staged")
    desk.brief("action", *send, "--state", "staged", "--now", "2026-12-14T10:00")
    desk.refused("action", *send, "--state", "sent", "--source", "the sent mail", "--read-at", "2026-12-14T10:30",
                 "--now", "2026-12-14T10:31", word="approved")                              # approval comes first
    desk.refused("action", *send, "--state", "approved", "--now", "2026-12-14T11:00", word="--evidence")
    desk.brief("action", *send, "--state", "approved", "--evidence", "the principal, 2026-12-14 11:00: 'send it as drafted'",
               "--now", "2026-12-14T11:01")
    desk.refused("action", *send, "--state", "sent", "--now", "2026-12-14T11:10", word="--source")
    desk.refused("action", *send, "--state", "sent", "--source", "the sent mail of pat@example.com", "--read-at", "2026-12-14T10:55",
                 "--now", "2026-12-14T11:10", word="before")                                # a read from before the approval
    desk.brief("action", *send, "--state", "sent", "--source", "the sent mail of pat@example.com: 'Pricing sheet for 2027', 11:14",
               "--read-at", "2026-12-14T11:20", "--now", "2026-12-14T11:21")
    desk.refused("action", *send, "--state", "acknowledged", "--source", "Dana's reply", "--read-at", "2026-12-14T11:15",
                 "--now", "2026-12-14T11:22", word="before")
    acked = desk.brief("action", *send, "--state", "acknowledged", "--source", "Dana's reply, 2026-12-14 13:02: 'got it, thanks'",
                       "--read-at", "2026-12-14T13:05", "--now", "2026-12-14T13:06")
    assert [h["state"] for h in acked["record"]["history"]] == ["draft", "staged", "approved", "sent", "acknowledged"]
    desk.refused("action", *send, "--state", "draft", "--now", "2026-12-14T13:07", word="acknowledged")   # no state goes back
    marks = [e["set"] for e in desk.entries("work") if e["op"] == "mark" and e["key"][2] == "pricing-sheet"]
    assert marks[-1]["delivery"] == "done" and "the sent mail of pat@example.com" in marks[-1]["delivery_evidence"]

    terms = (*sheet, "--id", "send-terms")
    desk.brief("action", *terms, "--kind", "send", "--to", "dana@partner.example", "--principal-only", "--deadline", "2026-12-15T09:00",
               "--review-hours", "3", "--what", "The principal emails Dana the revised terms from the principal's own account",
               "--state", "staged", "--now", "2026-12-14T14:00")
    desk.refused("action", *terms, "--state", "approved", "--evidence", "the principal: 'looks right'", "--now", "2026-12-14T14:05",
                 word="principal")                                                          # the principal sends it: no one approves it
    desk.refused("action", *terms, "--state", "sent", "--evidence", "the principal said it went", "--now", "2026-12-14T16:00",
                 word="--source")
    held = one(desk.status("2026-12-14T16:01", "--key", KEY)["actions"], id="send-terms")
    assert (held["state"], held["held"], held["review_from"]) == ("staged", True, "2026-12-15T06:00:00-05:00")
    sent = desk.brief("action", *terms, "--state", "sent", "--source", "the principal's sent mail: 'Revised terms', 2026-12-14 16:40",
                      "--read-at", "2026-12-14T16:45", "--now", "2026-12-14T16:46")
    assert [h["state"] for h in sent["record"]["history"]] == ["staged", "sent"]
    assert one(desk.status("2026-12-14T16:47", "--key", KEY)["actions"], id="send-terms")["held"] is False


# ---- requirement 8: the private brief for the particular room -------------------------------------------------------

def test_the_brief_core_fits_one_screen_with_its_evidence_behind_links_and_a_shareable_pack_carries_nothing_restricted(tmp_path):
    """Lead with the purpose and the exact decision or ask; show the usable meeting time, prep status and next check;
    keep the core to a screen, with evidence behind links; keep principal-only and restricted matters out of shareable
    materials."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-14T18:01")
    refreshed(desk, KEY, "2026-12-14T21:55")
    now = ("--now", "2026-12-14T21:56")
    for n in range(8):
        desk.brief("item", *OCC, "--id", f"q{n}", "--question", f"Open question {n} on the 2027 terms?", "--decider", "Dana Fox",
                   "--due", "2026-12-15T10:00", "--needs", "acceptance", "--inferred", *now)
    written = desk.brief("write", *OCC, *AIMS, "--now", "2026-12-14T22:00")
    path = Path(written["path"])
    clean = desk.lint(path, "--brief")
    assert (clean.returncode, clean.stdout) == (0, "")
    body = path.read_text(encoding="utf-8")
    core, evidence = body.split("## Evidence", 1)
    assert len(core.splitlines()) <= 40 and sum(f"q{n}:" in body for n in range(8)) == 8   # what does not fit is below
    head = [row for row in core.splitlines() if row.startswith("**")]
    assert [row.split(":**")[0] for row in head[4:9]] == ["**Purpose", "**Decision or ask", "**Usable time", "**Prep status",
                                                          "**Next check"]
    assert "**Usable time:** 60 of 60 minutes" in core and "**Next check:** Tue 2026-12-15 09:30" in core
    assert all(source in evidence for source in ("invitation", "thread", "messages", "sweep"))

    header = ("# Pricing decision\n\n**When:** Tue 2026-12-15 10:00-11:00\n**Purpose:** Agree the 2027 floor.\n"
              "**Decision or ask:** Dana's yes on the floor.\n**Usable time:** 60 of 60 minutes\n**Prep status:** ready\n"
              "**Next check:** Tue 2026-12-15 09:30, the last look before the meeting\n\n")
    tail = "\n## Evidence\n\nBasis: the finance export, read 2026-12-14 21:40.\n"
    cases = {"long": header + "".join(f"- point {n} on the terms\n" for n in range(45)) + tail,
             "pasted": header + "## What changes it\n\n" + "".join(f"> line {n} of the export, pasted\n" for n in range(6)) + tail,
             "no status": header.replace("**Usable time:** 60 of 60 minutes\n", "") + tail,
             "purpose late": header.replace("**Purpose:** Agree the 2027 floor.\n", "") + "## Context\n\n**Purpose:** Agree it.\n" + tail,
             "no recommendation": header + "## Options\n\n- Hold the floor.\n- Lower it to 10%.\n" + tail}
    expected = {"long": "R15", "pasted": "R15", "no status": "R14", "purpose late": "R14", "no recommendation": "R14"}
    for name, text in cases.items():
        draft = tmp_path / f"{name.replace(' ', '-')}.md"
        draft.write_text(text, encoding="utf-8")
        found = desk.lint(draft, "--brief")
        assert found.returncode == 1 and f": {expected[name]}: " in found.stdout, (name, found.stdout)

    shared = tmp_path / "shared.md"
    shared.write_text("# Vendor renewal\n\n**Shared with:** Jordan Rivers, Lee Park\n\n- The renewal quote is $48,000.\n"
                      "- Our walk-away (principal only): $46,000\n- [the budget](meeting-preps/2026-12-10-budget.md)\n"
                      "- The acquisition may end this contract.\n\nBasis: the vendor's quote, 2026-12-09.\n", encoding="utf-8")
    found = desk.lint(shared, "--share", "--restricted-term", "the acquisition")
    assert found.returncode == 1 and found.stdout.count(": R16: ") == 3
    assert "principal only" in found.stdout and "meeting-preps/2026-12-10-budget.md" in found.stdout and "the acquisition" in found.stdout


# ---- requirement 9: close the loop --------------------------------------------------------------------------------------

SERIES = {"recurringEventId": "pd", "iCalUID": "pd@example.com"}
FIRST = event("pd-1", "Pricing decision", "2026-12-15", "10:00", "11:00", me(), person("Jordan Rivers"),
              person("Dana Fox", domain="partner.example"), originalStartTime=at("2026-12-15", "10:00"), **SERIES)
NEXT = event("pd-2", "Pricing decision", "2026-12-22", "10:00", "11:00", me(), person("Jordan Rivers"),
             person("Dana Fox", domain="partner.example"), originalStartTime=at("2026-12-22", "10:00"), **SERIES)
SYNC = event("ps-1", "Partner sync", "2026-12-15", "15:00", "15:30", me("needsAction"), person("Dana Fox", domain="partner.example"),
             organizer={"email": "dana@partner.example", "displayName": "Dana Fox"})


def test_closing_the_loop_writes_decisions_and_commitments_once_to_the_project_and_into_the_next_meetings_dependencies(tmp_path):
    """Capture decisions, commitments, owners, evidence of delivery and dates from the meeting and its verbatim record;
    write them once to their owning project; carry them into the next meeting's dependency list; tell a summary or an
    unanswered invitation from attendance and the words actually said."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(FIRST, NEXT, SYNC), "2026-12-15T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:31")
    project = desk.root / "projects" / "partner-pricing"
    project.mkdir(parents=True)
    (project / "CONTEXT.md").write_text("# Partner pricing\n", encoding="utf-8")
    first, now = ("--key", f"{ACCOUNT}|pd-1"), ("--now", "2026-12-15T12:00")
    terms = ("--id", "send-terms", "--kind", "commitment", "--text", "Send the revised terms", "--record", "transcript", "--at", "00:52:03",
             "--consequence", "the partner signs on the old terms", "--meanwhile", "draft the terms for Jordan")
    desk.refused("capture", *first, *terms, "--due", "2026-12-18", *now, word="--owner")    # no ownerless commitment
    desk.refused("capture", *first, *terms, "--owner", "Jordan Rivers", *now, word="--due")
    desk.refused("capture", *first, "--id", "pilot", "--kind", "commitment", "--text", "Run a pilot in Q1", "--owner", "Dana Fox",
                 "--due", "2027-01-15", "--record", "summary", "--at", "the summary's action items", "--quote", "we'll pilot in Q1",
                 "--said-by", "Dana Fox", "--consequence", "no pilot data", "--meanwhile", "ask Dana for its scope", *now, word="summary")
    desk.brief("capture", *first, "--id", "hold-floor", "--kind", "decision", "--text", "Hold the 2027 floor at 12%", "--record", "transcript",
               "--at", "00:41:10", "--quote", "Let's hold it at twelve.", "--said-by", "Dana Fox", *now)
    desk.brief("capture", *first, *terms, "--owner", "Jordan Rivers", "--due", "2026-12-18", *now)
    desk.brief("capture", *first, "--id", "pilot", "--kind", "commitment", "--text", "Run a pilot in Q1", "--owner", "Dana Fox",
               "--due", "2027-01-15", "--record", "summary", "--at", "the summary's action items",
               "--consequence", "no pilot data for the Q1 review", "--meanwhile", "ask Dana for the pilot's scope", *now)
    elsewhere = tmp_path / "other" / "projects" / "partner-pricing"
    elsewhere.mkdir(parents=True)
    desk.refused("close", *first, "--project", elsewhere, "--now", "2026-12-15T12:05", word="workspace")

    closed = desk.brief("close", *first, "--project", project, "--present", "Pat Example,Dana Fox,Jordan Rivers", "--now", "2026-12-15T12:05")
    record = Path(closed["path"])
    assert record == project / "resources" / "meetings" / "2026-12-15-1000-pricing-decision.md"
    assert (closed["next"], sorted(closed["carried"])) == (f"{ACCOUNT}|pd-2", ["pilot", "send-terms"])
    text = record.read_text(encoding="utf-8")
    rows = text.splitlines()
    decision = next(row for row in rows if "hold-floor" in row)
    assert "Hold the 2027 floor at 12%" in decision and "Dana Fox" in decision and "00:41:10" in decision
    assert '"Let\'s hold it at twelve."' in decision
    pilot = next(row for row in rows if row.startswith("- pilot"))
    assert "Dana Fox" in pilot and "2027-01-15" in pilot and "the summary" in pilot and "not the words said" in pilot
    attendance = next(row for row in rows if row.startswith("**Attendance:**"))
    assert "the transcript shows Pat Example, Dana Fox and Jordan Rivers" in attendance

    following = desk.readiness("2026-12-15T12:06", f"{ACCOUNT}|pd-2")
    owed = one(following["prerequisites"], id="send-terms")
    assert (owed["owner"], owed["owes"], owed["status"], owed["need_by"]) == (
        "Jordan Rivers", "Send the revised terms", "open", "2026-12-18T17:00:00-05:00")
    assert "transcript" in owed["source"] and "00:52:03" in owed["source"]
    assert "summary" in one(following["prerequisites"], id="pilot")["source"]

    counts = (desk.lines("briefs"), desk.lines("work"))
    again = desk.brief("close", *first, "--project", project, "--present", "Pat Example,Dana Fox,Jordan Rivers", "--now", "2026-12-15T12:10")
    assert again["recorded"] is False and record.read_text(encoding="utf-8") == text
    assert (desk.lines("briefs"), desk.lines("work")) == counts                             # once, and a retry writes nothing
    assert [p for p in desk.root.rglob("*.md") if "Hold the 2027 floor at 12%" in p.read_text(encoding="utf-8")] == [record]
    desk.refused("close", *first, "--project", desk.root / "projects" / "elsewhere", "--now", "2026-12-15T12:11", word="partner-pricing")
    carried = one(desk.status("2026-12-15T12:12", "--key", f"{ACCOUNT}|pd-2")["briefs"], artifact="pack")["carried"]
    assert (carried["from"], carried["decisions"], sorted(carried["commitments"])) == (f"{ACCOUNT}|pd-1", ["hold-floor"],
                                                                                       ["pilot", "send-terms"])

    desk.json(READINESS, "mark", "--key", f"{ACCOUNT}|pd-2", "--artifact", "pack", "--id", "send-terms", "--status", "done",
              "--evidence", "Jordan's email to Dana, 2026-12-17 16:40, the terms attached", "--now", "2026-12-17T17:00")
    desk.brief("close", *first, "--project", project, "--now", "2026-12-17T17:05")
    delivered = next(row for row in record.read_text(encoding="utf-8").splitlines() if row.startswith("- send-terms"))
    assert "delivered: Jordan's email to Dana, 2026-12-17 16:40, the terms attached" in delivered

    sync = ("--key", f"{ACCOUNT}|ps-1")
    desk.brief("capture", *sync, "--id", "rates", "--kind", "decision", "--text", "Keep the 2026 rates", "--record", "summary",
               "--at", "the summary's decisions", "--now", "2026-12-15T16:00")
    synced = Path(desk.brief("close", *sync, "--project", project, "--now", "2026-12-15T16:05")["path"]).read_text(encoding="utf-8")
    attendance = next(row for row in synced.splitlines() if row.startswith("**Attendance:**"))
    assert "unknown" in attendance and "never answered" in attendance and "summary" in attendance
    assert "not the words said" in next(row for row in synced.splitlines() if row.startswith("- rates"))


# ---- the acceptance rows ------------------------------------------------------------------------------------------------

def test_a_participants_correction_after_the_overnight_brief_reaches_the_same_pack_with_its_source_and_the_decision_it_affects(tmp_path):
    """The acceptance row: the same occurrence links to the corrected pack; the change, its source and the decision
    affected are visible before the meeting."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-14T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-14T18:01")
    refreshed(desk, KEY, "2026-12-14T21:55")
    desk.brief("source", *OCC, "--id", "finance-export", "--kind", "document", "--supports", "the Q4 discount totals by partner",
               "--read-at", "2026-12-14T21:40", "--source-version", "revision 14", "--account", ACCOUNT, "--now", "2026-12-14T21:56")
    desk.brief("item", *OCC, "--id", "floor", "--question", "Hold the 2027 pricing floor at the Q4 discount?", "--decider", "Dana Fox",
               "--due", "2026-12-15T10:00", "--needs", "acceptance", "--asked-by", "Dana Fox",
               "--request", "Dana's email, 2026-12-10 09:12: 'come with a recommendation on the floor'", "--asked-on", "2026-12-10",
               "--names-none", "--now", "2026-12-14T21:57")
    desk.brief("fact", *OCC, "--id", "q4-discount", "--item", "floor", "--kind", "measure", "--measure", "discount",
               "--says", "the Q4 discount total is 15%", "--source", "finance-export", "--now", "2026-12-14T21:58")
    overnight = desk.brief("write", *OCC, *AIMS, "--now", "2026-12-14T22:00")
    path = Path(overnight["path"])
    assert (overnight["version"], path.parent) == (1, desk.packs)

    desk.brief("source", *OCC, "--id", "jordan-correction", "--kind", "messages", "--read-at", "2026-12-15T07:40", "--account", ACCOUNT,
               "--supports", "Jordan Rivers: the Q4 discount total is 12%, not 15%; the export counted returns twice",
               "--now", "2026-12-15T07:41")
    desk.brief("fact", *OCC, "--id", "q4-discount", "--item", "floor", "--kind", "measure", "--measure", "discount",
               "--says", "the Q4 discount total is 12%", "--source", "jordan-correction", "--now", "2026-12-15T07:42")
    seen = one(desk.status("2026-12-15T07:45", "--key", KEY)["briefs"], artifact="pack")
    assert (seen["evidence"], seen["version"], seen["surface"]["minutes_before"]) == ("changed", 1, 135)
    change = one(seen["changes"], id="q4-discount")
    assert change["was"] == {"says": "the Q4 discount total is 15%", "source": "finance-export"}
    assert change["now"] == {"says": "the Q4 discount total is 12%", "source": "jordan-correction", "read_at": "2026-12-15T07:40:00-05:00"}
    assert change["affects"] == [{"item": "floor", "question": "Hold the 2027 pricing floor at the Q4 discount?", "decider": "Dana Fox"}]
    shown = desk.run(BRIEF, "status", "--now", "2026-12-15T07:45").stdout
    assert "UPDATE" in shown and "jordan-correction" in shown and "Dana Fox" in shown

    desk.json(READINESS, "claim", *OCC, "--artifact", "pack", "--now", "2026-12-15T07:46", by="seat-codex")
    held = desk.run(BRIEF, "write", *OCC, "--now", "2026-12-15T07:47")
    assert held.returncode == 1 and "HELD" in held.stdout and "seat-codex" in held.stdout   # another seat's brief waits for it
    desk.json(READINESS, "release", *OCC, "--artifact", "pack", "--now", "2026-12-15T07:48", by="seat-codex")
    corrected = desk.brief("write", *OCC, "--now", "2026-12-15T07:50")
    assert (corrected["path"], corrected["version"]) == (str(path), 2)
    assert sorted(p.name for p in desk.packs.iterdir()) == [path.name]
    changed = next(row for row in path.read_text(encoding="utf-8").splitlines() if row.startswith("**Changed since version 1"))
    for words in ("the Q4 discount total is 15%", "the Q4 discount total is 12%", "jordan-correction", "07:40",
                  "Hold the 2027 pricing floor at the Q4 discount?", "Dana Fox decides"):
        assert words in changed, words
    linked = desk.readiness("2026-12-15T07:55", KEY)
    assert (linked["path"], linked["version"]) == (str(path), 2)                            # the occurrence links to it
    assert one(desk.status("2026-12-15T07:55", "--key", KEY)["briefs"], artifact="pack")["evidence"] == "current"


COMPARE = event("vc-1", "Vendor comparison", "2026-12-16", "14:00", "14:45", me(), person("Riley Chen"), person("Avery Lee"))
CKEY = f"{ACCOUNT}|vc-1"


def test_a_tab_that_needs_access_is_read_as_far_as_allowed_or_its_provider_named_and_its_missing_metric_reported_never_substituted(tmp_path):
    """The acceptance row: read the exact allowed range or mark who can provide it; make the comparison model ready;
    report the missing metric and never substitute clicks for sales."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(COMPARE), "2026-12-15T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-15T18:01")
    model = ("--key", CKEY, "--artifact", "comparison")
    desk.json(READINESS, "promise", *model, "--to", "the principal", "--source", "the principal's note, 2026-12-15 09:00: "
              "'compare the two vendors on Q3 sales'", "--now", "2026-12-15T18:02")
    summary = ("--id", "vendor-sheet", "--kind", "tab", "--access", "partial", "--range", "Summary!A1:F40", "--read-at", "2026-12-15T18:10",
               "--supports", "clicks, spend and terms by vendor, Q3", "--link", "https://sheets.example.com/vendors#summary", "--account", ACCOUNT)
    sales = ("--id", "sales-tab", "--kind", "tab", "--access", "none", "--provider", "Riley Chen (finance)", "--read-at", "2026-12-15T18:12",
             "--supports", "Q3 sales by vendor", "--item", "sales", "--account", ACCOUNT)
    desk.brief("item", "--key", CKEY, "--id", "sales", "--question", "Which vendor drove more Q3 sales?", "--decider", "the principal",
               "--due", "2026-12-16T14:00", "--needs", "measure:sales", "--deliverable", "comparison", "--asked-by", "the principal",
               "--request", "the principal's note, 2026-12-15 09:00", "--asked-on", "2026-12-15", "--names-none",
               "--now", "2026-12-15T18:09")
    desk.brief("source", *model, *summary, "--now", "2026-12-15T18:11")
    desk.brief("source", *model, *sales, "--now", "2026-12-15T18:12")
    desk.brief("fact", "--key", CKEY, "--id", "clicks", "--item", "sales", "--kind", "measure", "--measure", "clicks",
               "--says", "Vendor A drove 41,200 clicks in Q3, vendor B 38,900", "--source", "vendor-sheet", "--now", "2026-12-15T18:14")
    found = desk.status("2026-12-15T18:15", "--key", CKEY)
    item = one(found["items"], id="sales")
    assert item["answered"] is False and "sales" in item["why"] and "clicks" in item["why"] and "Riley Chen (finance)" in item["why"]
    assert one(found["sources"], id="vendor-sheet")["range"] == "Summary!A1:F40"
    text = desk.run(BRIEF, "status", "--now", "2026-12-15T18:15").stdout
    assert "missing sales" in text and "Riley Chen (finance)" in text

    table = desk.packs / "2026-12-16-1400-vendor-comparison-model.md"
    table.write_text("| Q3 | Vendor A | Vendor B |\n|---|---|---|\n| Clicks | 41,200 | 38,900 |\n| Spend | $52,000 | $47,500 |\n"
                     "| Sales | missing: Riley Chen (finance) can open the Sales tab | missing |\n", encoding="utf-8")
    desk.json(READINESS, "version", *model, "--path", table, "--now", "2026-12-15T18:20")
    for args in (summary, sales):
        flags = [a for a in args if a not in ("--kind", "tab", "--link", "https://sheets.example.com/vendors#summary", "--item", "sales")]
        desk.json(READINESS, "source", *model, "--version", "1", *flags, "--now", "2026-12-15T18:21")
    built = desk.readiness("2026-12-15T18:22", CKEY, "comparison")
    assert (built["usable"], built["ready"], built["version"]) == (True, False, 1)
    assert built["unresolved"] == [{"id": "sales-tab", "supports": "Q3 sales by vendor", "access": "none", "provider": "Riley Chen (finance)"}]
    assert len(built["not_ready"]) == 1 and built["not_ready"][0].startswith("sales-tab: no access")   # ready but for the metric

    desk.brief("source", *model, *[a if a != "none" else "ok" for a in sales if a not in ("--provider", "Riley Chen (finance)")],
               "--now", "2026-12-16T09:00")
    desk.brief("fact", "--key", CKEY, "--id", "sales", "--item", "sales", "--kind", "measure", "--measure", "sales",
               "--says", "Vendor A sold $1.21M in Q3, vendor B $1.48M", "--source", "sales-tab", "--now", "2026-12-16T09:05")
    assert one(desk.status("2026-12-16T09:06", "--key", CKEY)["items"], id="sales")["answered"] is True


STEERING = event("st-1", "Steering review", "2026-12-10", "09:00", "09:45", me(), person("Jordan Rivers"), person("Sam Taylor"))
VENDOR = event("vr-1", "Vendor renewal", "2026-12-10", "11:00", "11:45", me(), person("Jordan Rivers"), person("Sam Taylor"),
               person("Lee Park", domain="vendor.example"))


def test_a_restricted_subject_and_a_vendor_meeting_that_share_people_get_packs_each_scoped_to_its_own_readers(tmp_path):
    """The acceptance row: two differently scoped packs reach the right audience; private evidence and internal
    negotiations stay within the owning workspace."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(STEERING, VENDOR), "2026-12-09T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-09T18:01")
    desk.brief("restrict", "--subject", "falcon", "--terms", "Falcon,the acquisition", "--people", "jordan@example.com,sam@example.com",
               "--source", "the general counsel's note, 2026-12-01: 'Falcon stays with the steering group'", "--now", "2026-12-09T18:02")
    st, vr = f"{ACCOUNT}|st-1", f"{ACCOUNT}|vr-1"
    desk.json(READINESS, "promise", "--key", st, "--artifact", "steering-pack", "--to", "Jordan Rivers, Sam Taylor",
              "--source", "the steering group's standing ask", "--now", "2026-12-09T18:03")
    desk.json(READINESS, "promise", "--key", vr, "--artifact", "vendor-pack", "--to", "the renewal call",
              "--source", "Lee Park's invitation, 2026-12-05", "--now", "2026-12-09T18:03")
    now = ("--now", "2026-12-09T21:00")
    for key in (st, vr):
        refreshed(desk, key, "2026-12-09T20:55", sweep="2026-12-09T18:00", read="2026-12-09T20:50")
        desk.brief("source", "--key", key, "--id", "deal-memo", "--kind", "document", "--supports", "the deal's effect on our vendors",
                   "--read-at", "2026-12-09T20:30", "--account", ACCOUNT, "--subject", "falcon", "--link", "https://docs.example.com/memo", *now)
    desk.brief("source", "--key", vr, "--id", "quote", "--kind", "messages", "--supports", "the vendor's renewal quote", "--scope", "room",
               "--read-at", "2026-12-09T20:40", "--account", ACCOUNT, "--link", "https://mail.example.com/quote", *now)
    desk.brief("source", "--key", vr, "--id", "budget", "--kind", "document", "--supports", "the 2027 software budget", "--scope", "internal",
               "--read-at", "2026-12-09T20:41", "--account", ACCOUNT, "--link", "https://docs.example.com/budget-2027", *now)
    desk.brief("item", "--key", vr, "--id", "renew", "--question", "Renew for 2027 at the quoted price?", "--decider", "Jordan Rivers",
               "--due", "2026-12-10T11:00", "--needs", "acceptance", "--scope", "room", "--asked-by", "Lee Park",
               "--request", "Lee Park's invitation, 2026-12-05", "--asked-on", "2026-12-05", "--names-none", *now)
    for ident, says, source, scope in (("quoted", "the vendor quotes $48,000 for 2027", "quote", ("--scope", "room")),
                                       ("ceiling", "the budget holds $44,000 for this line", "budget", ("--scope", "internal")),
                                       ("walk-away", "walk away above $46,000", "budget", ("--scope", "principal")),
                                       ("deal-effect", "the acquisition would end this contract in Q3", "deal-memo", ("--subject", "falcon"))):
        desk.brief("fact", "--key", vr, "--id", ident, "--item", "renew", "--kind", "statement", "--says", says, "--source", source, *scope, *now)
    desk.brief("item", "--key", st, "--id", "close", "--question", "Approve the deal's Q3 timeline?", "--decider", "Jordan Rivers",
               "--due", "2026-12-10T09:00", "--subject", "falcon", "--inferred", *now)
    desk.brief("fact", "--key", st, "--id", "timeline", "--item", "close", "--kind", "proposal", "--says", "the acquisition closes in Q3",
               "--source", "deal-memo", "--subject", "falcon", *now)

    room = Path(desk.brief("write", "--key", vr, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")["path"])
    text = room.read_text(encoding="utf-8")
    assert "$48,000" in text and "Lee Park (vendor.example)" in text and "https://mail.example.com/quote" in text
    for kept in ("$44,000", "$46,000", "Falcon", "acquisition", "memo", "budget-2027", "meeting-preps", "meeting-readiness"):
        assert kept not in text, kept
    assert desk.lint(room, "--share", "--restricted-term", "Falcon", "--restricted-term", "the acquisition").returncode == 0
    private = Path(desk.brief("write", "--key", vr, "--purpose", "Renew on terms the budget holds.", "--ask", "Jordan's yes at $44,000 or less.",
                              "--now", "2026-12-09T21:06")["path"]).read_text(encoding="utf-8")
    assert "$46,000" in private and "$44,000" in private and "**Restricted:**" in private
    assert "acquisition" not in private and "Falcon" not in private                          # a mixed room's brief keeps it out
    steering = Path(desk.brief("write", "--key", st, "--artifact", "steering-pack", "--for", "room", "--now", "2026-12-09T21:07")["path"])
    assert "the acquisition closes in Q3" in steering.read_text(encoding="utf-8") and "Lee Park" not in steering.read_text(encoding="utf-8")

    share = ("--kind", "share", "--deadline", "2026-12-10T08:30", "--state", "staged", "--now", "2026-12-09T21:10")
    desk.brief("action", "--key", vr, "--artifact", "vendor-pack", "--id", "share-room", "--to", "jordan@example.com,sam@example.com,lee@vendor.example",
               "--what", "Attach the vendor pack to the renewal call's invitation", *share)
    desk.refused("action", "--key", st, "--artifact", "steering-pack", "--id", "share-wide", "--to", "jordan@example.com,lee@vendor.example",
                 "--what", "Send the steering pack to the renewal call", *share, word="lee@vendor.example")
    desk.brief("action", "--key", st, "--artifact", "steering-pack", "--id", "share-steering", "--to", "jordan@example.com,sam@example.com",
               "--what", "Send the steering pack to the steering group", *share)
    desk.refused("action", "--key", vr, "--artifact", "pack", "--id", "share-brief", "--to", "jordan@example.com",
                 "--what", "Forward the brief", *share, word="principal")                   # the private brief is the principal's alone

    room.write_text(room.read_text(encoding="utf-8") + "\nNote: the acquisition may end this contract.\n", encoding="utf-8")
    desk.refused("write", "--key", vr, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:20", word="the acquisition")
    desk.refused("action", "--key", vr, "--artifact", "vendor-pack", "--id", "share-again", "--to", "lee@vendor.example",
                 "--what", "Send the pack again", *share, word="the acquisition")
    desk.json(READINESS, "promise", "--key", vr, "--artifact", "handout", "--to", "the renewal call", "--source", "the principal's note",
              "--now", "2026-12-09T21:21")
    desk.refused("write", "--key", vr, "--artifact", "handout", "--for", "room", "--path", tmp_path / "outside" / "handout.md",
                 "--now", "2026-12-09T21:22", word="workspace")
    assert all(desk.root in p.parents for p in tmp_path.rglob("*.md") if "acquisition" in p.read_text(encoding="utf-8"))
    plan = desk.meeting_briefs(calendar_read(STEERING, VENDOR), "2026-12-10T08:00")
    assert one(plan["brief"], title="Vendor renewal")["pack"]["path"] == str(desk.packs / "2026-12-10-1100-vendor-renewal.md")
    assert plan["packs_unmatched"] == []                                                    # a room's pack is no second brief


REVIEW = event("pr-1", "Partner pricing review", "2026-12-16", "14:00", "15:00", me(), person("Dana Fox", domain="partner.example"))
RKEY = f"{ACCOUNT}|pr-1"


def test_a_deliverable_held_for_the_principals_own_send_is_delivered_finished_with_its_deadline_and_never_recorded_sent_unconfirmed(tmp_path):
    """The acceptance row: deliver the finished artifact and highlight the deadline; never record it as sent until the
    source confirms."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(REVIEW), "2026-12-13T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-13T18:01")
    sheet = ("--key", RKEY, "--artifact", "pricing-sheet")
    desk.json(READINESS, "promise", *sheet, "--to", "Dana Fox", "--promised-by", "the principal", "--read-days", "1",
              "--source", "the principal's email to Dana, 2026-12-10 17:05: 'I will send the pricing sheet on Monday'", "--now", "2026-12-13T18:02")
    finished = desk.packs / "2026-12-16-1400-pricing-sheet.md"
    finished.write_text("# Pricing sheet, 2027\n\n| Tier | List | Floor |\n|---|---|---|\n| Standard | $120 | $105 |\n", encoding="utf-8")
    desk.json(READINESS, "version", *sheet, "--path", finished, "--now", "2026-12-14T08:00")
    desk.brief("action", *sheet, "--id", "send-sheet", "--kind", "send", "--to", "dana@partner.example", "--principal-only",
               "--deadline", "2026-12-14T17:00", "--review-hours", "3", "--state", "staged",
               "--what", "The principal emails Dana the pricing sheet from the principal's own account", "--now", "2026-12-14T08:05")
    refreshed(desk, RKEY, "2026-12-14T08:10", sweep="2026-12-14T07:00", read="2026-12-14T08:09")
    brief = Path(desk.brief("write", "--key", RKEY, "--purpose", "Settle the 2027 price list with Dana.",
                            "--ask", "Dana's sign-off on the floor.", "--now", "2026-12-14T08:15")["path"]).read_text(encoding="utf-8")
    held = next(row for row in brief.split("## Evidence")[0].splitlines() if row.startswith("**Held for your send:**"))
    assert "pricing-sheet" in held and "Mon 2026-12-14 17:00" in held and "14:00" in held and str(finished) in held

    status = desk.run(BRIEF, "status", "--now", "2026-12-14T15:00")
    assert status.returncode == 1
    line = next(row for row in status.stdout.splitlines() if "send-sheet" in row)
    assert line.startswith("HELD") and "Mon 2026-12-14 17:00" in line and "your send" in line
    desk.refused("action", *sheet, "--id", "send-sheet", "--state", "sent", "--evidence", "the principal said it went", "--now", "2026-12-14T17:30",
                 word="--source")
    late = one(desk.status("2026-12-14T17:30", "--key", RKEY)["actions"], id="send-sheet")
    assert (late["state"], late["held"], late["late"]) == ("staged", True, True)          # past its deadline, still not sent
    assert not [e for e in desk.entries("work") if e["op"] == "mark" and e["key"][2] == "pricing-sheet"]
    desk.brief("action", *sheet, "--id", "send-sheet", "--state", "sent", "--read-at", "2026-12-14T17:45",
               "--source", "the principal's sent mail: 'Pricing sheet for 2027' to Dana Fox, 2026-12-14 17:42", "--now", "2026-12-14T17:46")
    after = one(desk.status("2026-12-14T17:47", "--key", RKEY)["actions"], id="send-sheet")
    assert (after["state"], after["held"]) == ("sent", False)
    marks = [e["set"] for e in desk.entries("work") if e["op"] == "mark" and e["key"][2] == "pricing-sheet"]
    assert marks == [{"delivery": "done", "delivery_evidence": "the principal's sent mail: 'Pricing sheet for 2027' to Dana Fox, "
                                                                "2026-12-14 17:42, read Mon 2026-12-14 17:45"}]


# ---- the skill binds the pipeline, and the rituals run it --------------------------------------------------------------

def test_the_skill_binds_the_brief_pipeline_and_the_rituals_and_the_inventory_document_it():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.encode("utf-8")) < 8000
    rules = text.split("## Binding rules")[1].split("## Contents")[0]
    assert any(line[:3].rstrip(". ").isdigit() and "`brief.py`" in line for line in rules.splitlines())
    contents = text.split("## Contents")[1]
    assert "references/briefs.md" in contents and "references/prep-loop.md" in contents
    reference = " ".join((SKILL / "references" / "briefs.md").read_text(encoding="utf-8").split())
    for words in ("brief.py restrict", "brief.py source", "brief.py item", "brief.py fact", "brief.py search", "brief.py action",
                  "brief.py write", "brief.py status", "brief.py capture", "brief.py close", "briefs/<host>.jsonl", "draft", "staged",
                  "approved", "acknowledged", "prep_lint.py --brief", "--share", "--expected", "meeting_briefs.py", "--store"):
        assert words in reference, words
    loop = " ".join((SKILL / "references" / "prep-loop.md").read_text(encoding="utf-8").split())
    assert "## 2. The prep loop" in (SKILL / "references" / "prep-loop.md").read_text(encoding="utf-8")
    for words in ("brief.py source", "brief.py write", "prep_lint.py", "--brief", "brief.py action"):
        assert words in loop, words
    debrief = " ".join((SKILL / "references" / "debrief-loop.md").read_text(encoding="utf-8").split())
    assert "brief.py capture" in debrief and "brief.py close" in debrief
    contract = (SKILL / "references" / "requirements.md").read_text(encoding="utf-8")
    assert all(f"## {code} " in contract for code in ("R14", "R15", "R16"))
    assert "briefs/<host>.jsonl" in (SKILL / "references" / "readiness.md").read_text(encoding="utf-8")
    rituals = SKILLS / "synthesis-daily-rituals" / "references"
    start = " ".join((rituals / "day-start.md").read_text(encoding="utf-8").split())
    assert "brief.py status" in start and "brief.py write" in start and "--store <store>" in start
    assert "brief.py status" in " ".join((rituals / "day-sweep.md").read_text(encoding="utf-8").split())
    assert "brief.py close" in " ".join((rituals / "day-end.md").read_text(encoding="utf-8").split())
    assert "--store" in (rituals / "scripts.md").read_text(encoding="utf-8").split("meeting_briefs.py", 1)[1]
    inventory = (SKILLS / "synthesis-chief-of-staff" / "references" / "forward-inventory.md").read_text(encoding="utf-8")
    assert "briefs/<host>.jsonl" in inventory and "brief.py" in inventory
