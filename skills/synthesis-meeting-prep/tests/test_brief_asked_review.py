"""A63's review, round 1 (2026-12-02): each finding reproduced before its fix.

The reviewer's probes found four ways the answer check still failed the asked question, and five rough edges. A narrow
answer reached the reply as the answer through another item, since a room's pack listed its facts with no question; an
answer was labelled the full outcome without being matched, under an item that names no scope or with a coverage the
item never recorded; evidence behind a scoped question was refused, and the way out labelled it a milestone; and a
changed full outcome recorded as a new fact had no way out. The refusals did not say how to clear them; a placeholder
owner and a passed next date stood; the day-start did not name REFUSE; executive communication's description did not
cover replies; and an asked item could leave its scope unsaid. Every person, system and date here is invented.
Committed before each fix.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path

from test_brief import ACCOUNT, BRIEF, one
from test_brief_asked import (AIMS, ASKED, ATLAS_A, ATLAS_B, DELIVERY, INDEX, KEY, NOW, OCC, SEND, TEAMS, UNIVERSAL, answer, answered_desk,
                              refusals, review_desk, scoped)


def test_an_asked_question_records_what_it_covers_or_says_it_names_none(tmp_path):
    """S5: the check runs only on the scope a seat records, so an asked item records its population, systems or proof, or
    says plainly that its question names none of them; a contribution no one asked for needs neither."""
    desk, now = review_desk(tmp_path), ("--now", "2027-04-27T11:00")
    budget = (*OCC, "--id", "budget", "--question", "Hold next year's budget flat?", "--due", "2027-04-29T10:00", *ASKED)
    desk.refused("item", *budget, "--decider", "Robin Shaw", *now, word="--names-none")
    desk.refused("item", *budget, "--decider", "Robin Shaw", "--names-none", "--population", "next year's budget", *now,
                 word="--names-none")
    assert desk.brief("item", *budget, "--decider", "Robin Shaw", "--names-none", *now)["record"]["names_none"] is True
    assert one(desk.status("2027-04-27T11:01", "--key", KEY)["items"], id="budget")["names_none"] is True
    kept = desk.brief("item", *budget, "--decider", "Mira Santos", *now)["record"]           # restated, it keeps what it said
    assert kept["names_none"] is True
    scoped = desk.brief("item", *budget, "--decider", "Mira Santos", "--population", "next year's budget", *now)["record"]
    assert scoped["population"] == "next year's budget" and not scoped.get("names_none")     # a scope found later replaces it
    desk.refused("item", *budget, "--decider", "Mira Santos", "--names-none", *now, word="records")
    desk.brief("item", *OCC, "--id", "idea", "--question", "Would a quarterly budget review help?", "--decider", "Robin Shaw",
               "--due", "2027-04-29T10:00", "--inferred", *now)


def test_the_full_outcome_is_said_only_of_an_answer_matched_to_a_question_that_names_its_scope(tmp_path):
    """Blocker 2 (probes P3b2, P3b3, O9, P4i): an answer says only the coverage its question records, and an interim
    milestone needs a scope to be less than. Under a question that names none, a dated fact is a fact with its date:
    never labelled the full outcome, never a second outcome to keep one of, and never in place of the kind the question
    needs. An undated fact answers no question."""
    desk = scoped(tmp_path, *DELIVERY)                                                        # systems and proof, no population
    desk.refused("fact", *answer("beta", "delivery", "The 2026 documents reach Atlas A and Atlas B on May 20", "--date", "2027-05-20",
                                 "--population", "the 2026 documents only", "--systems", "Atlas A,Atlas B",
                                 "--proof", "delivered into the application"), *NOW, word="records no population")
    desk.brief("item", *OCC, "--id", "renew", "--question", "Renew the vendor for 2027?", "--decider", "Robin Shaw", "--due",
               "2027-04-29T10:00", "--needs", "acceptance", *ASKED, "--names-none", *NOW)
    notice = answer("notice", "renew", "The renewal notice is due May 1", "--date", "2027-05-01")
    desk.refused("fact", *notice, "--population", "the vendor's contracts", *NOW, word="records no population")
    desk.refused("fact", *notice, "--interim", *NOW, word="interim milestone")
    desk.brief("fact", *OCC, "--id", "yes", "--item", "renew", "--kind", "acceptance", "--says", "Finance accepts the renewal",
               "--source", "plan", *NOW)
    desk.brief("fact", *notice, *NOW)
    desk.brief("fact", *answer("quote", "renew", "The vendor quotes $48,000 for 2027", "--date", "2027-04-20"), *NOW)
    desk.brief("item", *OCC, "--id", "sheet", "--question", "When is next year's price sheet ready?", "--decider", "Robin Shaw",
               "--due", "2027-04-29T10:00", *ASKED, "--names-none", *NOW)
    desk.brief("fact", *answer("sheet-date", "sheet", "The price sheet has no date yet", "--undated", "--owner", "Ari Cole",
                               "--missing", "finance's final rates", "--settle-by", "2027-05-03"), *NOW)
    items = {i["id"]: i for i in desk.status("2027-04-27T14:01", "--key", KEY)["items"]}
    assert (items["renew"]["refused"], items["renew"]["answered"]) == ([], True)              # O9, P4i
    assert (items["sheet"]["refused"], items["sheet"]["answered"]) == ([], False)
    assert ("sheet-date is undated (owner: Ari Cole; missing: finance's final rates; next date to settle it: Mon 2027-05-03)"
            in items["sheet"]["why"])
    evidence = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:02")["path"]).read_text(encoding="utf-8").split(
        "## Evidence", 1)[1]
    rows = {fid: next(row for row in evidence.splitlines() if row.startswith(f"- fact {fid} for ")) for fid in ("notice", "quote", "sheet-date")}
    assert rows["notice"] == "- fact notice for renew: Sat 2027-05-01: The renewal notice is due May 1 (a planned release, from plan)"
    assert rows["sheet-date"].startswith("- fact sheet-date for sheet: Undated: The price sheet has no date yet (owner: Ari Cole;")
    assert not any("Full outcome" in row or "Interim milestone" in row for row in rows.values())


def test_a_room_s_pack_puts_each_fact_under_its_own_question_and_says_when_a_scoped_one_has_no_full_outcome(tmp_path):
    """Blocker 1 (probes P3e, P3c): a pack others read listed its facts with no question, so a pilot filed under another
    item sat beside the scoped question it narrows and read as its answer. Each fact now sits under its own question; a
    scoped question shows its full outcome first, then its interim milestones, and says when it has no full outcome yet;
    a fact whose question its readers may not see stays out with it."""
    desk = answered_desk(tmp_path)
    for whole in (ATLAS_A, ATLAS_B):
        desk.brief("fact", *whole, "--now", "2027-04-27T14:20")
    desk.brief("fact", *INDEX, "--interim", "--now", "2027-04-27T14:20")
    desk.brief("item", *OCC, "--id", "rollout", "--question", "Where does the rollout stand?", "--decider", "Robin Shaw", "--due",
               "2027-04-29T10:00", "--scope", "room", "--inferred", "--now", "2027-04-27T14:21")
    pilot = (*OCC, "--id", "pilot", "--item", "rollout", "--kind", "planned-release", "--says", "One team tries the automatic check on "
             "May 5", "--source", "pilot-plan", "--date", "2027-05-05")
    desk.refused("fact", *pilot, "--population", "one team's new orders", "--now", "2027-04-27T14:22", word="records no population")
    desk.brief("fact", *pilot, "--now", "2027-04-27T14:22")
    desk.brief("item", *OCC, "--id", "budget", "--question", "Hold next year's budget flat?", "--decider", "Robin Shaw", "--due",
               "2027-04-29T10:00", *ASKED, "--names-none", "--now", "2027-04-27T14:23")              # the principal's alone
    desk.brief("fact", *OCC, "--id", "flat", "--item", "budget", "--kind", "statement", "--says", "Finance holds next year's budget "
               "flat", "--source", "pilot-plan", "--now", "2027-04-27T14:23")                        # its source the room's
    assert all(b["refused"] == [] for b in desk.status("2027-04-27T14:24", "--key", KEY)["briefs"])
    reply = Path(desk.brief("write", *OCC, "--artifact", "reply", "--for", "room", "--now", "2027-04-27T14:31")["path"]).read_text(
        encoding="utf-8")
    assert reply.split("<!-- brief:room -->\n")[1].split("<!-- /brief:room -->")[0].splitlines() == [
        "## Agenda", "",
        "- archive: When will the full eligible archive be usable in Atlas A and Atlas B? (Robin Shaw decides by Thu 2027-04-29 10:00)",
        "  - Full outcome (the full eligible archive; Atlas A; usable inside the application), Thu 2027-05-20: The full eligible "
        "archive is targeted to be usable in Atlas A on May 20 ([atlas-a-plan](https://docs.example.com/atlas-a-plan))",
        "  - Full outcome (the full eligible archive; Atlas B; usable inside the application), undated: Atlas B has no date while its "
        "permissions are pending (owner: Theo Grant (Atlas B's owner); missing: permissions for the archive in Atlas B; next date to "
        "settle it: Wed 2027-05-12) ([atlas-b-note](https://docs.example.com/atlas-b-note))",
        "  - Interim milestone, less than asked (the full eligible archive; the keyword index; searchable by keyword), Sat 2027-05-15: "
        "Keyword indexing of the archive finishes May 15 ([index-tracker](https://docs.example.com/index-tracker))",
        "- orders: When will every new order be checked automatically across both ordering systems, even if nobody changes it? (Robin "
        "Shaw decides by Thu 2027-04-29 10:00)",
        "  - No full outcome yet (every new order; first ordering system and second ordering system; checked automatically, even if "
        "nobody changes it)",
        "- rollout: Where does the rollout stand? (Robin Shaw decides by Thu 2027-04-29 10:00)",
        "  - Wed 2027-05-05: One team tries the automatic check on May 5 ([pilot-plan](https://docs.example.com/pilot-plan))"]
    assert "Finance holds" not in reply


def room(desk, now: str) -> list:
    """The lines of the reply to Mira, written now."""
    reply = Path(desk.brief("write", *OCC, "--artifact", "reply", "--for", "room", "--now", now)["path"]).read_text(encoding="utf-8")
    return reply.split("<!-- brief:room -->\n")[1].split("<!-- /brief:room -->")[0].splitlines()


def test_a_proposed_date_cannot_fill_an_acceptance_slot_in_a_reply_or_private_brief(tmp_path):
    desk = answered_desk(tmp_path)
    desk.brief("item", *OCC, "--id", "shops", "--question", "When did all shops accept the plan?",
               "--population", "all shops", "--needs", "acceptance", "--decider", "Project lead",
               "--due", "2027-04-29T10:00", "--scope", "room", *ASKED, *NOW)
    coverage = ("--item", "shops", "--population", "all shops")
    proposed = "All shops are proposed for May 4."
    desk.brief("fact", *OCC, "--id", "proposed", *coverage, "--source", "pilot-plan", "--kind", "proposal",
               "--says", proposed, "--date", "2027-05-04", *NOW)
    desk.brief("source", *OCC, "--id", "quoted", "--kind", "document", "--supports", "A reply quoting a decision",
               "--quoted", "--read-at", "2027-04-27T13:50", "--account", ACCOUNT, "--scope", "room", *NOW)
    reported = "A reply quotes a May 5 acceptance."
    desk.brief("fact", *OCC, "--id", "reported", *coverage, "--source", "quoted", "--kind", "acceptance",
               "--says", reported, "--date", "2027-05-05", *NOW)
    now = "2027-04-27T14:03"
    item = one(desk.status(now, "--key", KEY)["items"], id="shops")
    assert not item["answered"] and not item["full"]
    rows = room(desk, now)
    assert any("No full outcome yet (all shops)" in row for row in rows)
    assert "Evidence" in next(row for row in rows if proposed in row)
    assert "Evidence" in next(row for row in rows if reported in row)
    private = Path(desk.brief("write", *OCC, *AIMS, "--now", now)["path"]).read_text()
    assert "Evidence" in next(row for row in private.splitlines() if row.startswith("- fact proposed "))
    accepted = "All shops accepted on May 7."
    desk.brief("fact", *OCC, "--id", "accepted", *coverage, "--source", "pilot-plan", "--kind", "acceptance",
               "--says", accepted, "--date", "2027-05-07", *NOW)
    item = one(desk.status(now, "--key", KEY)["items"], id="shops")
    assert item["answered"] and item["full"] == ["accepted"]
    rows = room(desk, now)
    shown = [row for row in rows if proposed in row or accepted in row]
    assert len(shown) == 2 and "Full outcome" in shown[0] and accepted in shown[0] and "Evidence" in shown[1] and proposed in shown[1]


def test_untyped_question_and_partial_register_leave_the_outcome_open(tmp_path):
    desk = answered_desk(tmp_path)
    question = (*OCC, "--id", "consent", "--question", "When did every shop accept?", "--population", "all shops",
                "--decider", "Project lead", "--due", "2027-04-29T10:00", "--scope", "room", *ASKED)
    desk.brief("item", *question, *NOW)
    coverage = (*OCC, "--item", "consent", "--population", "all shops", "--date", "2027-05-07")
    desk.brief("fact", *coverage, "--id", "offer", "--kind", "proposal", "--source", "pilot-plan",
               "--says", "A date was proposed.", *NOW)
    def standing():
        return one(desk.status(NOW[1], "--key", KEY)["items"], id="consent")

    assert not standing()["answered"] and standing()["full"] == []
    assert "--needs" in standing()["why"]
    desk.brief("item", *question, "--needs", "acceptance", *NOW)
    desk.brief("source", *OCC, "--id", "cover", "--kind", "document", "--supports", "The cover of the register",
               "--access", "partial", "--range", "Cover page only", "--account", ACCOUNT, "--read-at", "2027-04-27T13:50",
               "--scope", "room", *NOW)
    desk.brief("fact", *coverage, "--id", "cover-note", "--kind", "acceptance", "--source", "cover",
               "--says", "The cover says the shops accepted.", *NOW)
    item = standing()
    assert not item["answered"] and not item["full"] and "partial" in item["why"]
    received = room(desk, NOW[1])
    assert any("No full outcome yet (all shops)" in row for row in received)
    assert all("Evidence" in next(row for row in received if text in row) for text in ("A date was proposed", "The cover says"))
    private = Path(desk.brief("write", *OCC, *AIMS, *NOW)["path"]).read_text()
    assert "Evidence" in next(row for row in private.splitlines() if row.startswith("- fact cover-note "))
    assert desk.brief("action", *SEND, *NOW)["record"]["state"] == "staged"
    desk.brief("fact", *coverage, "--id", "decision", "--kind", "acceptance", "--source", "pilot-plan",
               "--says", "The complete signed register records acceptance.", *NOW)
    assert standing()["answered"] and standing()["full"] == ["decision"]


def test_a_fact_cannot_carry_foreign_coverage_when_reassigned(tmp_path):
    desk = answered_desk(tmp_path)
    desk.brief("fact", *ATLAS_A, *NOW)
    desk.brief("item", *OCC, "--id", "system-only", "--question", "When does Atlas A release?", "--systems", "Atlas A",
               "--decider", "Project lead", "--needs", "planned-release", "--due", "2027-04-29T10:00", *ASKED, *NOW)
    desk.refused("fact", *OCC, "--id", "atlas-a", "--item", "system-only", "--kind", "planned-release",
                 "--says", "The full eligible archive reaches Atlas A.", "--source", "atlas-a-plan", *NOW, word="records no")
    target = one(desk.status(NOW[1], "--key", KEY)["items"], id="system-only")
    assert not target["answered"] and not target["full"]
    assert "atlas-a" in one(desk.status(NOW[1], "--key", KEY)["items"], id="archive")["evidence"]


def test_concurrent_facts_can_fill_the_same_requested_outcome_only_once(tmp_path):
    desk = answered_desk(tmp_path)
    ready = Barrier(2)

    def record(fid):
        ready.wait(timeout=30)
        return desk.run(BRIEF, "fact", *OCC, "--id", fid, "--item", "archive", "--kind", "planned-release",
                        "--source", "atlas-a-plan", "--says", "All eligible entries are scheduled for Atlas A.",
                        "--date", "2027-05-20", "--population", "the full eligible archive", "--systems", "Atlas A",
                        "--proof", "usable inside the application", *NOW, by=f"seat-{fid}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(record, ("plan", "release")))
    assert sorted(result.returncode for result in results) == [0, 2]
    assert "already gives the full outcome" in next(result.stderr for result in results if result.returncode)
    item = one(desk.status(NOW[1], "--key", KEY)["items"], id="archive")
    assert len(item["full"]) == 1 and item["full"][0] in {"plan", "release"}


def test_evidence_behind_a_scoped_question_stands_after_its_answers_and_never_holds_an_early_brief(tmp_path):
    """Blocker 3 (probes P4b, P4c): the prep loop has a seat record each fact behind an item by its kind, yet a scoped
    question refused every one, and the way out labelled a cost estimate an interim milestone. Evidence now stands: shown
    after the answers and labelled evidence, and an early brief with context alone is written, saying it has no full
    outcome yet."""
    desk = answered_desk(tmp_path)
    desk.brief("fact", *OCC, "--id", "feed-status", "--item", "orders", "--kind", "statement", "--says",
               "The second system's event feed is in design review", "--source", "feed-thread", "--now", "2027-04-27T14:10")
    assert all(b["refused"] == [] for b in desk.status("2027-04-27T14:11", "--key", KEY)["briefs"])
    desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:11")                                   # P4c: the early brief
    early = room(desk, "2027-04-27T14:12")
    at = next(n for n, row in enumerate(early) if row.startswith("- orders:"))
    assert early[at + 1].startswith("  - No full outcome yet (every new order;")
    assert early[at + 2] == ("  - Evidence: The second system's event feed is in design review "
                             "([feed-thread](https://docs.example.com/feed-thread))")
    for whole in (UNIVERSAL, ATLAS_A, ATLAS_B):
        desk.brief("fact", *whole, "--now", "2027-04-27T14:20")
    desk.brief("fact", *OCC, "--id", "cost", "--item", "orders", "--kind", "estimate", "--says",
               "Connecting the second system's event feed is estimated at $40,000", "--source", "feed-thread", "--now", "2027-04-27T14:21")
    assert all(b["refused"] == [] for b in desk.status("2027-04-27T14:22", "--key", KEY)["briefs"])  # P4b
    desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:22")
    later = room(desk, "2027-04-27T14:23")
    at = next(n for n, row in enumerate(later) if row.startswith("- orders:"))
    assert later[at + 1].startswith("  - Full outcome (every new order; first ordering system and second ordering system;")
    assert later[at + 2:at + 4] == [
        "  - Evidence: Connecting the second system's event feed is estimated at $40,000 ([feed-thread](https://docs.example.com/feed-thread))",
        "  - Evidence: The second system's event feed is in design review ([feed-thread](https://docs.example.com/feed-thread))"]


def test_a_changed_full_outcome_is_the_same_fact_restated_and_a_second_one_is_refused_naming_it(tmp_path):
    """Blocker 4 (probes P4e, P4e2, O5): Atlas A's date moved, recorded from the new message as a second fact, left two
    full outcomes for one system and no way out. A second full outcome for a part is now refused as it is recorded,
    naming the fact to restate; the moved date restated on that fact stands, as does a settled outcome restated; and a
    system named twice on an item is one system."""
    desk = answered_desk(tmp_path)
    for whole in (UNIVERSAL, ATLAS_A, ATLAS_B):
        desk.brief("fact", *whole, "--now", "2027-04-27T14:20")
    desk.brief("source", *OCC, "--id", "atlas-a-update", "--kind", "messages", "--supports", "Atlas A's owner: now May 27", "--read-at",
               "2027-04-27T14:40", "--account", ACCOUNT, "--scope", "room", "--now", "2027-04-27T14:41")
    moved = ("--item", "archive", "--kind", "planned-release", "--says", "The full eligible archive is now targeted to be usable in "
             "Atlas A on May 27", "--source", "atlas-a-update", "--date", "2027-05-27", "--population", "the full eligible archive",
             "--systems", "Atlas A", "--proof", "usable inside the application")
    desk.refused("fact", *OCC, "--id", "atlas-a-moved", *moved, "--now", "2027-04-27T14:42", word="restate atlas-a")
    desk.brief("fact", *OCC, "--id", "atlas-a", *moved, "--now", "2027-04-27T14:43")                 # the same fact, restated
    desk.brief("fact", *OCC, "--id", "universal", "--item", "orders", "--kind", "planned-release", "--says", "Every new order on "
               "both systems is checked automatically from June 15", "--source", "feed-thread", "--date", "2027-06-15",
               "--now", "2027-04-27T14:44")                                                           # settled, restated (P4e2)
    items = {i["id"]: i for i in desk.status("2027-04-27T14:45", "--key", KEY)["items"]}
    assert (items["orders"]["refused"], items["orders"]["answered"], items["archive"]["refused"]) == ([], True, [])
    evidence = Path(desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:46")["path"]).read_text(encoding="utf-8").split(
        "## Evidence", 1)[1]
    assert "Thu 2027-05-27: The full eligible archive is now targeted to be usable in Atlas A on May 27" in evidence
    assert "Tue 2027-06-15: Every new order on both systems is checked automatically from June 15" in evidence
    twice = desk.brief("item", *OCC, "--id", "delivery", "--needs", "planned-release", "--question", "When is the archive delivered into Atlas A?", "--decider",
                       "Robin Shaw", "--due", "2027-04-29T10:00", "--systems", "Atlas A,atlas  a", "--proof",
                       "delivered into the application", *ASKED, "--now", "2027-04-27T14:47")
    assert twice["record"]["systems"] == ["Atlas A"]                                                   # O5
    desk.brief("fact", *OCC, "--id", "a", "--item", "delivery", "--kind", "planned-release", "--says", "The archive reaches Atlas A on "
               "May 18", "--source", "atlas-a-update", "--date", "2027-05-18", "--systems", "Atlas A", "--proof",
               "delivered into the application", "--now", "2027-04-27T14:48")
    delivery = one(desk.status("2027-04-27T14:49", "--key", KEY)["items"], id="delivery")
    assert (delivery["refused"], delivery["answered"]) == ([], True)


MISSING = ("and its --date, or --undated with its owner, the missing evidence and the next date to settle it")


def test_each_refusal_says_how_to_clear_it(tmp_path):
    """S1: the refusals named what was wrong and not always how to clear it. A narrower answer is restated with
    --interim; a full outcome labelled interim clears only when its outcome is restated (probe P4f); a missing full
    outcome names the coverage words its answer must carry."""
    desk = scoped(tmp_path, *DELIVERY)
    pilot = answer("pilot", "delivery", "One team's archive reaches Atlas A on May 6", "--date", "2027-05-06", "--systems", "Atlas A",
                   "--proof", "a pilot in one team's workspace")
    desk.brief("fact", *pilot, *NOW)
    assert refusals(desk, "delivery") == [
        "pilot covers a pilot in one team's workspace where delivered into the application was asked: it cannot stand as the "
        "answer; restate it with --interim, beside the full outcome",
        f'the full outcome for Atlas A is missing: record it with --systems "Atlas A" --proof "delivered into the application" {MISSING}',
        f'the full outcome for Atlas B is missing: record it with --systems "Atlas B" --proof "delivered into the application" {MISSING}']
    desk.brief("fact", *pilot, "--interim", *NOW)
    both = answer("both", "delivery", "The archive is delivered into Atlas A and Atlas B on May 20", "--date", "2027-05-20",
                  "--systems", "Atlas A,Atlas B", "--proof", "delivered into the application")
    desk.brief("fact", *both, "--interim", *NOW)
    labelled = ("both covers all that was asked of Atlas A and Atlas B: it is the full outcome, not an interim milestone; restate it "
                "with its --date, or --undated, and without --interim: the label clears only with its outcome restated")
    assert labelled in refusals(desk, "delivery")
    desk.brief("fact", *answer("both", "delivery", "The archive is delivered into Atlas A and Atlas B on May 20"), *NOW)
    assert labelled in refusals(desk, "delivery")                                            # restated with no outcome: it stays
    desk.brief("fact", *both, *NOW)
    assert refusals(desk, "delivery") == []


def test_an_undated_outcome_names_a_real_owner_and_missing_evidence_and_a_next_date_still_to_come(tmp_path):
    """S2 (probes P3d, P3d2): "TBD" stood as the owner and as the missing evidence, a next date already past was taken,
    and nothing flagged one once it passed. A placeholder is refused, a next date before today is refused, and the status
    names each undated outcome whose next date has passed on a LAPSED line."""
    desk = scoped(tmp_path, *TEAMS)
    every = answer("every-team", "teams", "Every team has no date yet", "--undated", "--population", "every team")
    desk.refused("fact", *every, "--owner", "TBD", "--missing", "the form's translations", "--settle-by", "2027-05-09", *NOW, word="--owner")
    desk.refused("fact", *every, "--owner", "Ari Cole", "--missing", "t.b.d.", "--settle-by", "2027-05-09", *NOW, word="--missing")
    desk.refused("fact", *every, "--owner", "Ari Cole", "--missing", "the form's translations", "--settle-by", "2027-04-01", *NOW,
                 word="has passed")
    desk.brief("fact", *every, "--owner", "Ari Cole", "--missing", "the form's translations", "--settle-by", "2027-04-28", *NOW)
    desk.brief("write", *OCC, *AIMS, "--now", "2027-04-27T14:02")
    assert desk.status("2027-04-27T14:03", "--key", KEY)["lapsed"] == []
    later = desk.status("2027-04-29T09:00", "--key", KEY)
    assert [(x["id"], x["item"], x["settle_by"], x["owner"]) for x in later["lapsed"]] == [("every-team", "teams", "2027-04-28", "Ari Cole")]
    text = desk.run(BRIEF, "status", "--now", "2027-04-29T09:00", "--key", KEY)
    assert text.returncode == 1 and [row for row in text.stdout.splitlines() if row.startswith("LAPSED")] == [
        "LAPSED       teams · Order checks review · every-team: its next date to settle it, Wed 2027-04-28, has passed: ask Ari "
        "Cole and restate it"]


SKILLS = Path(__file__).resolve().parents[2]


def flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def test_the_day_start_names_refuse_and_lapsed_and_the_references_carry_each_fix():
    """S3, S4 and the references: the day-start's reconcile step names the REFUSE and LAPSED lines; executive
    communication's description covers replies to decision questions; meeting prep's brief reference and prep loop say
    what an asked item records, how a room's pack groups its facts, what evidence is, how a moved outcome is restated
    and what the status flags."""
    step = flat(SKILLS / "synthesis-daily-rituals" / "references" / "day-start.md").split("**Reconcile each brief with the sync**")[1]
    step = step.split("- [ ]")[0]
    assert "`REFUSE`" in step and "`LAPSED`" in step
    text = (SKILLS / "synthesis-executive-communication" / "SKILL.md").read_text(encoding="utf-8")
    description = re.search(r'^description:\s*"(.*)"\s*$', text, re.M).group(1)
    assert "replies to decision questions" in description and len(description) <= 300 and len(text.encode("utf-8")) < 8000
    briefs = flat(SKILLS / "synthesis-meeting-prep" / "references" / "briefs.md")
    for words in ("--names-none", "under its own question", "No full outcome yet", "Evidence:", "the same fact restated",
                  "placeholder", "`LAPSED`", "`lapsed`"):
        assert words in briefs, words
    assert "it is refused: shown there, it would be read as the answer" not in briefs                 # evidence stands now
    assert "--names-none" in flat(SKILLS / "synthesis-meeting-prep" / "references" / "prep-loop.md")
