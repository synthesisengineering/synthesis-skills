"""A brief or an outbound reply answers the decision question that was asked, never a narrower one.

A63, the operations seat's report of 2026-12-02: a draft reply answered "when will every new order be checked
automatically across both ordering systems" and "when will the full eligible archive be usable in two named
applications" with a pilot date for one team and an index date, both accurate, so the requester would have had to ask
again. `brief.py item` now keeps the asked question whole: who asked and where, the decision maker it was relayed from,
the day it was asked, the population it covers, the systems it names and the proof asked for. Each answer (a fact with
its outcome date, or undated) says what it covers; one that covers less than was asked stands only as an interim
milestone, labelled so, beside the full outcome for each system named, dated, or undated with its owner, the missing
evidence and the next date to settle it. `status` names any other answer on a REFUSE line, and `write`, and a send or
share of a reply, refuse it. Executive communication and meeting prep bind the same rule for a reply drafted anywhere.
Every person, system and date here is invented. Committed before each change.
"""
from __future__ import annotations

from pathlib import Path

from test_brief import ACCOUNT, BRIEF, READINESS, Desk, me, one, person, refreshed

ZONE = "America/New_York"


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-04:00", "timeZone": ZONE}


REVIEW = {"id": "oc-1", "summary": "Order checks review", "start": at("2027-04-29", "10:00"), "end": at("2027-04-29", "10:30"),
          "attendees": [me(), person("Mira Santos")], "calendar": ACCOUNT, "status": "confirmed", "iCalUID": "oc-1@example.com",
          "organizer": {"email": ACCOUNT, "self": True}}
KEY = f"{ACCOUNT}|oc-1"
OCC = ("--key", KEY)
READ = {"window": {"from": "2027-04-26", "through": "2027-06-30"}, "calendars": [{"id": ACCOUNT, "read": True, "timeZone": ZONE}],
        "events": [REVIEW]}
MIRA = "Mira's message, 2027-04-27 09:40: 'Robin asked me two things for Thursday'"
ASKED = ("--asked-by", "Mira Santos", "--request", MIRA, "--asked-on", "2027-04-27", "--relayed-from", "Robin Shaw (Mira's director)")
ORDERS = ("--id", "orders", "--needs", "planned-release", "--question", "When will every new order be checked automatically across both ordering systems, even "
          "if nobody changes it?", "--decider", "Robin Shaw", "--due", "2027-04-29T10:00", "--scope", "room",
          "--population", "every new order", "--systems", "first ordering system,second ordering system",
          "--proof", "checked automatically, even if nobody changes it")
ARCHIVE = ("--id", "archive", "--needs", "planned-release", "--question", "When will the full eligible archive be usable in Atlas A and Atlas B?", "--decider",
           "Robin Shaw", "--due", "2027-04-29T10:00", "--scope", "room", "--population", "the full eligible archive",
           "--systems", "Atlas A,Atlas B", "--proof", "usable inside the application")
AIMS = ("--purpose", "Answer the two questions Mira relayed from Robin.", "--ask", "Mira's go-ahead to send the answers on to Robin.")


def review_desk(tmp_path) -> Desk:
    desk = Desk(tmp_path)
    desk.reconcile(READ, "2027-04-27T10:00")
    desk.json(READINESS, "discover", "--now", "2027-04-27T10:01")
    return desk


def test_an_item_keeps_the_asked_question_whole(tmp_path):
    """Who asked and where, the decision maker it was relayed from, the day it was asked, the population it covers, the
    systems it names and the proof asked for, each in a field of its own; a question with no scope names none."""
    desk, now = review_desk(tmp_path), ("--now", "2027-04-27T11:00")
    bare = (*OCC, *ORDERS, "--asked-by", "Mira Santos", "--request", MIRA)
    desk.refused("item", *bare, *now, word="--asked-on")                                  # the day it was asked is part of it
    desk.refused("item", *bare, "--asked-on", "2027-04-28", *now, word="after")           # and never a day still to come
    desk.refused("item", *bare, "--asked-on", "April 27", *now, word="YYYY-MM-DD")
    desk.refused("item", *OCC, *ORDERS, "--inferred", "--relayed-from", "Robin Shaw", *now, word="--relayed-from")
    desk.brief("item", *OCC, *ORDERS, *ASKED, *now)
    item = one(desk.status("2027-04-27T11:01", "--key", KEY)["items"], id="orders")
    assert item["request"] == {"asked_by": "Mira Santos", "source": MIRA, "asked_on": "2027-04-27",
                               "relayed_from": "Robin Shaw (Mira's director)"}
    assert (item["population"], item["systems"], item["proof"]) == (
        "every new order", ["first ordering system", "second ordering system"], "checked automatically, even if nobody changes it")
    plain = desk.brief("item", *OCC, "--id", "budget", "--question", "Hold next year's budget flat?", "--decider", "Robin Shaw",
                       "--due", "2027-04-29T10:00", "--asked-by", "Mira Santos", "--request", MIRA, "--asked-on", "2027-04-27",
                       "--names-none", *now)
    assert plain["record"]["request"] == {"asked_by": "Mira Santos", "source": MIRA, "asked_on": "2027-04-27"}
    assert plain["record"]["names_none"] is True
    assert not any(plain["record"].get(field) for field in ("population", "systems", "proof"))


# ---- each answer matched to the population, systems and proof asked --------------------------------------------------

SOURCES = (("mira-ask", "messages", "Mira's message relaying Robin's two questions"),
           ("pilot-plan", "document", "the rollout plan: one team tries the automatic check on May 5"),
           ("feed-thread", "messages", "the integration thread: the second ordering system's event feed is outstanding; Ari Cole "
                                       "gives a forecast by May 9"),
           ("index-tracker", "tracker", "the indexing tracker: keyword indexing of the archive finishes May 15"),
           ("atlas-a-plan", "document", "Atlas A's plan: the full eligible archive usable inside it from May 20"),
           ("atlas-b-note", "messages", "Theo Grant's note: Atlas B's permissions are pending; he reviews them May 12"))
PILOT = (*OCC, "--id", "pilot", "--item", "orders", "--kind", "planned-release", "--says", "One team tries the automatic check on May 5",
         "--source", "pilot-plan", "--date", "2027-05-05", "--population", "one team's new orders", "--systems", "first ordering system",
         "--proof", "checked automatically, even if nobody changes it")
INDEX = (*OCC, "--id", "index", "--item", "archive", "--kind", "planned-release", "--says",
         "Keyword indexing of the archive finishes May 15", "--source", "index-tracker", "--date", "2027-05-15",
         "--population", "the full eligible archive", "--systems", "the keyword index", "--proof", "searchable by keyword")
UNIVERSAL = (*OCC, "--id", "universal", "--item", "orders", "--kind", "statement", "--says",
             "Checking every new order on both systems has no date yet", "--source", "feed-thread", "--undated", "--owner", "Ari Cole",
             "--missing", "the second ordering system's event feed", "--settle-by", "2027-05-09", "--population", "every new order",
             "--systems", "first ordering system,second ordering system", "--proof", "checked automatically, even if nobody changes it")
ATLAS_A = (*OCC, "--id", "atlas-a", "--item", "archive", "--kind", "planned-release", "--says",
           "The full eligible archive is targeted to be usable in Atlas A on May 20", "--source", "atlas-a-plan", "--date", "2027-05-20",
           "--population", "the full eligible archive", "--systems", "Atlas A", "--proof", "usable inside the application")
ATLAS_B = (*OCC, "--id", "atlas-b", "--item", "archive", "--kind", "statement", "--says", "Atlas B has no date while its permissions are pending",
           "--source", "atlas-b-note", "--undated", "--owner", "Theo Grant (Atlas B's owner)", "--missing",
           "permissions for the archive in Atlas B", "--settle-by", "2027-05-12", "--population", "the full eligible archive",
           "--systems", "Atlas B", "--proof", "usable inside the application")
SEND = (*OCC, "--artifact", "reply", "--id", "send-reply", "--kind", "send", "--to", "mira@example.com", "--what",
        "Reply to Mira with the answers for Robin", "--deadline", "2027-04-28T17:00", "--state", "staged")


def answered_desk(tmp_path) -> Desk:
    """The review, the reply to Mira promised, its sources read, and her director's two questions kept whole."""
    desk = review_desk(tmp_path)
    desk.json(READINESS, "promise", *OCC, "--artifact", "reply", "--to", "Mira Santos", "--source", MIRA, "--now", "2027-04-27T10:02")
    refreshed(desk, KEY, "2027-04-27T13:31", sweep="2027-04-27T13:00", read="2027-04-27T13:30")
    for ident, kind, says in SOURCES:
        desk.brief("source", *OCC, "--id", ident, "--kind", kind, "--supports", says, "--read-at", "2027-04-27T13:40", "--account", ACCOUNT,
                   "--scope", "room", "--link", f"https://docs.example.com/{ident}", "--now", "2027-04-27T13:41")
    for item in (ORDERS, ARCHIVE):
        desk.brief("item", *OCC, *item, *ASKED, "--now", "2027-04-27T13:42")
    return desk


def test_a_reply_that_answers_narrower_questions_is_refused_and_the_whole_answer_with_its_interim_milestones_is_written(tmp_path):
    """The seat's case: Mira relays her director's two questions. The draft that gives one team's pilot on May 5 and
    keyword indexing on May 15 as the answers is refused in the brief, the reply and its send. The corrected reply, every
    new order on both systems undated with the outstanding event feed, its owner and the May 9 forecast, the archive in
    Atlas A targeted May 20 and in Atlas B undated pending permissions with its owner's review on May 12, and May 5 and
    May 15 labelled interim, is written and may go for approval."""
    desk = answered_desk(tmp_path)
    for draft in (PILOT, INDEX):
        desk.brief("fact", *draft, "--now", "2027-04-27T14:00")
    found = desk.status("2027-04-27T14:01", "--key", KEY)
    refused = {i["id"]: " ".join(i["refused"]) for i in found["items"]}
    assert "pilot covers one team's new orders where every new order was asked: it cannot stand as the answer" in refused["orders"]
    assert "the keyword index, none of Atlas A and Atlas B" in refused["archive"]
    assert "searchable by keyword where usable inside the application was asked" in refused["archive"]
    pack = [(r["item"], r["why"].split(":")[0]) for r in one(found["briefs"], artifact="pack")["refused"]]
    assert pack == [("archive", "index covers searchable by keyword where usable inside the application was asked; the keyword index, "
                                "none of Atlas A and Atlas B"),
                    ("archive", "the full outcome for Atlas A is missing"), ("archive", "the full outcome for Atlas B is missing"),
                    ("orders", "pilot covers one team's new orders where every new order was asked"),
                    ("orders", "the full outcome for first ordering system is missing"),
                    ("orders", "the full outcome for second ordering system is missing")]   # given as the answer, each leaves it short
    text = desk.run(BRIEF, "status", "--now", "2027-04-27T14:01")
    assert text.returncode == 1
    assert [row.split()[1] for row in text.stdout.splitlines() if row.startswith("REFUSE")] == ["archive"] * 3 + ["orders"] * 3
    desk.refused("write", *OCC, *AIMS, "--now", "2027-04-27T14:02", word="less than was asked")
    desk.refused("write", *OCC, "--artifact", "reply", "--for", "room", "--now", "2027-04-27T14:02", word="less than was asked")
    desk.refused("action", *SEND, "--now", "2027-04-27T14:03", word="less than was asked")
    assert not list(desk.packs.iterdir())                                                    # nothing narrower was written

    for draft in (PILOT, INDEX):
        desk.brief("fact", *draft, "--interim", "--now", "2027-04-27T14:10")
    alone = " ".join(r["why"] for r in one(desk.status("2027-04-27T14:11", "--key", KEY)["briefs"], artifact="pack")["refused"])
    for part in ("first ordering system", "second ordering system", "Atlas A", "Atlas B"):
        assert f"the full outcome for {part} is missing" in alone, part                     # an interim milestone never stands alone
    for whole in (UNIVERSAL, ATLAS_A, ATLAS_B):
        desk.brief("fact", *whole, "--now", "2027-04-27T14:20")
    found = desk.status("2027-04-27T14:21", "--key", KEY)
    assert one(found["briefs"], artifact="pack")["refused"] == [] and not any(i["refused"] for i in found["items"])
    items = {i["id"]: i for i in found["items"]}
    assert (items["orders"]["answered"], items["archive"]["answered"]) == (False, False)    # each still waits for a date
    for words in ("universal (first ordering system and second ordering system) is undated (owner: Ari Cole; missing: the second "
                  "ordering system's event feed; next date to settle it: Sun 2027-05-09)", "pilot is an interim milestone, Wed 2027-05-05"):
        assert words in items["orders"]["why"], words
    for words in ("atlas-b (Atlas B) is undated (owner: Theo Grant (Atlas B's owner); missing: permissions for the archive in Atlas B; "
                  "next date to settle it: Wed 2027-05-12)", "index is an interim milestone, Sat 2027-05-15"):
        assert words in items["archive"]["why"], words
    assert "atlas-a" not in items["archive"]["why"]                                          # Atlas A has its date

    path = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:30")["path"])
    core, evidence = path.read_text(encoding="utf-8").split("## Evidence", 1)
    waiting = next(row for row in core.splitlines() if row.startswith("**Open:**"))
    assert "owner: Ari Cole" in waiting and "owner: Theo Grant" in waiting
    rows = {fid: next(row for row in evidence.splitlines() if row.startswith(f"- fact {fid} for "))
            for fid in ("pilot", "index", "universal", "atlas-a", "atlas-b")}
    assert "Interim milestone, less than asked (one team's new orders; first ordering system;" in rows["pilot"]
    assert "Wed 2027-05-05: One team tries" in rows["pilot"] and "Sat 2027-05-15: Keyword indexing" in rows["index"]
    assert rows["universal"].startswith("- fact universal for orders: Full outcome (every new order; first ordering system and "
                                        "second ordering system; checked automatically, even if nobody changes it), undated:")
    assert "(owner: Ari Cole; missing: the second ordering system's event feed; next date to settle it: Sun 2027-05-09)" in rows["universal"]
    assert "Full outcome (the full eligible archive; Atlas A; usable inside the application), Thu 2027-05-20:" in rows["atlas-a"]
    assert "(owner: Theo Grant (Atlas B's owner); missing: permissions for the archive in Atlas B; next date to settle it: " \
           "Wed 2027-05-12)" in rows["atlas-b"]
    assert desk.lint(path, "--brief").returncode == 0

    reply = Path(desk.brief("write", *OCC, "--artifact", "reply", "--for", "room", "--now", "2027-04-27T14:31")["path"])
    lines = reply.read_text(encoding="utf-8").splitlines()
    keys = ("Atlas A on May 20", "Atlas B has no date", "Keyword indexing", "Checking every new order", "One team tries")
    said = {key: next(row for row in lines if key in row) for key in keys}
    places = [lines.index(said[key]) for key in keys]
    assert places == sorted(places)                                  # by question, each full outcome before its interim milestones
    assert said["One team tries"].startswith("  - Interim milestone, less than asked") and "Wed 2027-05-05" in said["One team tries"]
    assert said["Keyword indexing"].startswith("  - Interim milestone, less than asked") and "Sat 2027-05-15" in said["Keyword indexing"]
    assert said["Checking every new order"].startswith("  - Full outcome") and "owner: Ari Cole" in said["Checking every new order"]
    assert said["Atlas A on May 20"].startswith("  - Full outcome") and "Thu 2027-05-20" in said["Atlas A on May 20"]
    assert "next date to settle it: Wed 2027-05-12" in said["Atlas B has no date"]
    assert desk.lint(reply, "--share").returncode == 0
    assert desk.brief("action", *SEND, "--now", "2027-04-27T14:32")["record"]["state"] == "staged"

    desk.brief("fact", *ATLAS_B, "--scope", "principal", "--now", "2027-04-27T14:40")     # kept from Mira, it leaves her reply short
    found = desk.status("2027-04-27T14:41", "--key", KEY)
    assert one(found["briefs"], artifact="pack")["refused"] == []
    assert [r["why"] for r in one(found["briefs"], artifact="reply")["refused"]] == [
        'the full outcome for Atlas B is missing: record it with --population "the full eligible archive" --systems "Atlas B" --proof '
        '"usable inside the application" and its --date, or --undated with its owner, the missing evidence and the next date to '
        'settle it']
    desk.refused("write", *OCC, "--artifact", "reply", "--now", "2027-04-27T14:42", word="Atlas B")


def scoped(tmp_path, *item) -> Desk:
    """One asked question with what it covers, and the plan its answers come from."""
    desk = review_desk(tmp_path)
    refreshed(desk, KEY, "2027-04-27T13:31", sweep="2027-04-27T13:00", read="2027-04-27T13:30")
    desk.brief("source", *OCC, "--id", "plan", "--kind", "document", "--supports", "the rollout plan, read whole",
               "--read-at", "2027-04-27T13:40", "--account", ACCOUNT, "--now", "2027-04-27T13:41")
    desk.brief("item", *OCC, "--decider", "Robin Shaw", "--due", "2027-04-29T10:00", *item, *ASKED, "--now", "2027-04-27T13:42")
    return desk


TEAMS = ("--id", "teams", "--needs", "planned-release", "--question", "When will every team use the new intake form?", "--population", "every team")
DELIVERY = ("--id", "delivery", "--needs", "planned-release", "--question", "When is the archive delivered into Atlas A and Atlas B?", "--systems", "Atlas A,Atlas B",
            "--proof", "delivered into the application")
NOW = ("--now", "2027-04-27T14:00")


def answer(ident: str, item: str, says: str, *more) -> tuple:
    return (*OCC, "--id", ident, "--item", item, "--kind", "planned-release", "--says", says, "--source", "plan", *more)


def refusals(desk: Desk, item: str) -> list:
    return one(desk.status("2027-04-27T14:01", "--key", KEY)["items"], id=item)["refused"]


def test_a_one_team_pilot_is_no_answer_to_every_team(tmp_path):
    desk = scoped(tmp_path, *TEAMS)
    desk.brief("fact", *answer("pilot", "teams", "The returns team starts on the form May 5", "--date", "2027-05-05",
                               "--population", "the returns team"), *NOW)
    desk.brief("fact", *answer("go-live", "teams", "The form goes live May 6", "--date", "2027-05-06"), *NOW)
    said = " ".join(refusals(desk, "teams"))
    assert "pilot covers the returns team where every team was asked: it cannot stand as the answer" in said
    assert "go-live covers no population where every team was asked" in said              # saying nothing of it covers none
    desk.refused("write", *OCC, *AIMS, "--now", "2027-04-27T14:02", word="less than was asked")


def test_a_fact_that_gives_no_outcome_under_a_scoped_question_is_evidence_never_its_answer(tmp_path):
    """The same pilot recorded with no date and nothing said of what it covers is evidence: it answers nothing, the
    question stays open until its full outcome is given, and the brief labels it evidence. A question that names no
    scope keeps its evidence as before."""
    desk = scoped(tmp_path, *TEAMS)
    desk.brief("fact", *answer("pilot", "teams", "The returns team starts on the form May 5"), *NOW)
    item = one(desk.status("2027-04-27T14:01", "--key", KEY)["items"], id="teams")
    assert (item["refused"], item["answered"]) == ([], False) and "no fact gives the outcome yet" in item["why"]
    evidence = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:02")["path"]).read_text(encoding="utf-8").split(
        "## Evidence", 1)[1]
    assert "- fact pilot for teams: Evidence: The returns team starts on the form May 5 (a planned release, from plan)" in evidence
    desk.brief("fact", *answer("pilot", "teams", "The returns team starts on the form May 5", "--date", "2027-05-05",
                               "--population", "the returns team", "--interim"), *NOW)
    desk.brief("fact", *answer("every-team", "teams", "Every team is on the form by June 1", "--date", "2027-06-01",
                               "--population", "every team"), *NOW)
    assert refusals(desk, "teams") == []
    desk.brief("item", *OCC, "--id", "budget", "--question", "Hold next year's budget flat?", "--decider", "Robin Shaw",
               "--due", "2027-04-29T10:00", *ASKED, "--names-none", *NOW)
    desk.brief("fact", *answer("flat", "budget", "Finance holds next year's budget flat"), *NOW)
    item = one(desk.status("2027-04-27T14:01", "--key", KEY)["items"], id="budget")
    assert (item["refused"], item["answered"]) == ([], True)
    desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:03")


def test_a_standalone_index_is_no_delivery_into_both_named_applications(tmp_path):
    desk = scoped(tmp_path, *DELIVERY)
    desk.brief("fact", *answer("index", "delivery", "A standalone keyword index of the archive is ready May 15", "--date", "2027-05-15",
                               "--proof", "a standalone keyword index"), *NOW)
    assert refusals(desk, "delivery") == [
        "index covers a standalone keyword index where delivered into the application was asked; no system, none of Atlas A and "
        "Atlas B: it cannot stand as the answer; restate it with --interim, beside the full outcome",
        *(f'the full outcome for {app} is missing: record it with --systems "{app}" --proof "delivered into the application" and its '
          '--date, or --undated with its owner, the missing evidence and the next date to settle it' for app in ("Atlas A", "Atlas B"))]
    desk.refused("write", *OCC, *AIMS, "--now", "2027-04-27T14:02", word="less than was asked")


def test_a_fully_dated_full_answer_stands(tmp_path):
    desk = scoped(tmp_path, *DELIVERY)
    both = answer("both", "delivery", "The archive is delivered into Atlas A and Atlas B on May 20", "--date", "2027-05-20",
                  "--systems", "Atlas A,Atlas B", "--proof", "delivered into the application")
    desk.brief("fact", *both, *NOW)
    item = one(desk.status("2027-04-27T14:01", "--key", KEY)["items"], id="delivery")
    assert (item["refused"], item["answered"], item["why"]) == ([], True, None)
    core, evidence = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:02")["path"]).read_text(encoding="utf-8").split(
        "## Evidence", 1)
    assert "**Open:**" not in core
    assert ("- fact both for delivery: Full outcome (Atlas A and Atlas B; delivered into the application), Thu 2027-05-20: The archive is "
            "delivered into Atlas A and Atlas B on May 20 (a planned release, from plan)") in evidence
    desk.refused("fact", *answer("atlas-a", "delivery", "The archive reaches Atlas A on May 18", "--date", "2027-05-18", "--systems",
                                 "Atlas A", "--proof", "delivered into the application"), *NOW, word="restate both")  # one outcome a system
    desk.brief("fact", *both, "--interim", *NOW)                                             # labelled interim, it is still the whole
    assert any(r.startswith("both covers all that was asked of Atlas A and Atlas B: it is the full outcome, not an interim milestone")
               for r in refusals(desk, "delivery"))


def test_an_interim_milestone_beside_the_undated_full_outcome_stands(tmp_path):
    desk = scoped(tmp_path, *TEAMS)
    desk.brief("fact", *answer("pilot", "teams", "The returns team starts on the form May 5", "--date", "2027-05-05",
                               "--population", "the returns team", "--interim"), *NOW)
    every = (*OCC, "--id", "every-team", "--item", "teams", "--kind", "statement", "--says", "Every team has no date yet", "--source", "plan",
             "--population", "every team")
    desk.refused("fact", *every, "--undated", "--owner", "Ari Cole", "--missing", "the form's translations", *NOW, word="--settle-by")
    desk.refused("fact", *every, "--date", "2027-06-01", "--undated", *NOW, word="not both")
    desk.refused("fact", *every, "--owner", "Ari Cole", *NOW, word="--undated")
    desk.refused("fact", *every, *NOW, word="--date")                                     # what it covers is said of an answer
    desk.brief("fact", *every, "--undated", "--owner", "Ari Cole", "--missing", "the form's translations", "--settle-by", "2027-05-09", *NOW)
    item = one(desk.status("2027-04-27T14:01", "--key", KEY)["items"], id="teams")
    assert (item["refused"], item["answered"]) == ([], False)
    for words in ("every-team is undated (owner: Ari Cole; missing: the form's translations; next date to settle it: Sun 2027-05-09)",
                  "pilot is an interim milestone, Wed 2027-05-05"):
        assert words in item["why"], words
    core, evidence = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:02")["path"]).read_text(encoding="utf-8").split(
        "## Evidence", 1)
    assert "every-team is undated (owner: Ari Cole;" in next(row for row in core.splitlines() if row.startswith("**Open:**"))
    assert ("- fact pilot for teams: Interim milestone, less than asked (the returns team), Wed 2027-05-05: The returns team starts on "
            "the form May 5") in evidence
    assert ("- fact every-team for teams: Full outcome (every team), undated: Every team has no date yet (owner: Ari Cole; missing: the "
            "form's translations; next date to settle it: Sun 2027-05-09)") in evidence


# ---- the writing rule, bound in both skills ---------------------------------------------------------------------------

SKILLS = Path(__file__).resolve().parents[2]


def binding(skill: str) -> str:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.encode("utf-8")) < 8000, skill
    return " ".join(text.split("## Binding rules")[1].split("## Contents")[0].split())


def reference(skill: str, name: str) -> str:
    return " ".join((SKILLS / skill / "references" / name).read_text(encoding="utf-8").split())


def test_both_skills_bind_the_rule_and_meeting_prep_holds_a_reply_drafted_outside_a_brief_to_it():
    rules = binding("synthesis-executive-communication")
    assert "narrower" in rules and "interim milestone" in rules and "references/writing-upward.md" in rules
    upward = reference("synthesis-executive-communication", "writing-upward.md")
    for words in ("## Answer the question that was asked", "population", "the proof it asks for", "interim milestone", "undated",
                  "the next date", "every team", "synthesis-meeting-prep"):
        assert words in upward, words
    rules = binding("synthesis-meeting-prep")
    assert "`brief.py item`" in rules and "interim milestone" in rules and "drafted outside a brief" in rules
    briefs = reference("synthesis-meeting-prep", "briefs.md")
    for words in ("## The question asked, answered whole", "--asked-on", "--relayed-from", "--population", "--systems", "--proof",
                  "--date", "--undated", "--owner", "--missing", "--settle-by", "--interim", "`REFUSE`", "`refused`",
                  "drafted outside a brief", "synthesis-executive-communication"):
        assert words in briefs, words
    loop = reference("synthesis-meeting-prep", "prep-loop.md")
    assert "--asked-on" in loop and "--interim" in loop
