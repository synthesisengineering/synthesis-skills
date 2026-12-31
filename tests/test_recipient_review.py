"""Exercise the same two local commands used for new and saved correspondence."""
import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
A = "sam@example.com"
B = "lee@example.com"
NO_WORK = {"answer": "It tells of no work done for me.", "quote": None}  # what most readers answer to `usable`


def call(tmp_path, action, draft, *, recipient=None, readings=None, filed_body=None):
    current = tmp_path / "current.json"
    current.write_text(json.dumps(draft), encoding="utf-8")
    command = [sys.executable, "-B", "-m", "synthesis", "sends", action, str(current)]
    if recipient is not None:
        command += ["--reader", recipient]
    if readings is not None:
        saved = tmp_path / "readings.json"
        saved.write_text(json.dumps(readings), encoding="utf-8")
        command += ["--readings", str(saved)]
    if filed_body is not None:
        command += ["--filed-body", str(filed_body)]
    return subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=10)


@pytest.fixture
def draft():
    return {
        "body": "The west gate opens at 8 for your water delivery. Just a heads-up.",
        "subject": "Saturday delivery",
        "attachment_names": ["gate-map.pdf"],
        "thread": "delivery-4",
        "recipients": {A: ["I deliver at 8:15."], B: ["I cover the short route."]},
    }


def ready(tmp_path, draft):
    checks = {}
    for recipient in draft["recipients"]:
        response = call(tmp_path, "reader-view", draft, recipient=recipient)
        assert response.returncode == 0, response.stderr
        prepared = json.loads(response.stdout)
        checks[recipient] = {
            "view_sha256": prepared["view_sha256"],
            "verdict": "ready",
            "reading": {
                "trigger": {"answer": "The changed gate time.", "quote": "west gate opens at 8"},
                "recipient": {"answer": "This affects their delivery.", "quote": "your water delivery"},
                "action": {"answer": "No reply is due.", "quote": None},
                "event_status": {"answer": "The announced opening is prospective.", "quote": "opens at 8"},
                "usable": NO_WORK,
            },
        }
    return {"draft_sha256": prepared["draft_sha256"], "readings": checks}


def test_one_recipient_sees_only_their_own_thread(tmp_path, draft):
    result = call(tmp_path, "reader-view", draft, recipient=A)
    assert result.returncode == 0, result.stderr
    view = json.loads(result.stdout)["view"]
    assert view["body"] == draft["body"]
    assert view["recipient"] == A
    assert view["prior_visible_messages"] == draft["recipients"][A]
    assert view["attachment_names"] == ["gate-map.pdf"]
    assert B not in result.stdout and "short route" not in result.stdout


RENAME = "Linen Index is the new name for Clearbox."
EDIT_REQUEST = "Make this courteous about the weekend. Move the request to Monday."
EARLIER = "I am setting up Clearbox for the textile archive."
COURTEOUS = "No need to work this weekend. On Monday, please try the import in Linen Index at linen.example. The old guide is at clearbox.example."


@pytest.mark.parametrize("case", ["omitted", "restored", "known-in-thread"])
def test_a_timing_edit_must_keep_the_relationship_its_recipient_needs(tmp_path, case):
    known = "We renamed our Clearbox catalog to Linen Index yesterday."
    body = COURTEOUS if case != "restored" else COURTEOUS + " You are setting up the same catalog under its new name."
    draft = {"body": body, "thread": "catalog-2", "recipients": {A: [EARLIER] + ([known] if case == "known-in-thread" else [])},
             "revision": {"original": RENAME + " Please try the import today.", "request": EDIT_REQUEST,
                          "retain": {RENAME: ["the same catalog under its new name", "renamed our Clearbox catalog to Linen Index"]}}}
    view = call(tmp_path, "reader-view", draft, recipient=A)
    assert view.returncode == 0, view.stderr
    result = json.loads(view.stdout)
    assert RENAME not in view.stdout and EDIT_REQUEST not in view.stdout
    reading = {"trigger": {"answer": "Check the import Monday.", "quote": "On Monday"},
               "recipient": {"answer": "I am setting up the catalog.", "quote": EARLIER},
               "action": {"answer": "Try the import.", "quote": "please try the import"},
               "event_status": {"answer": "The request is for Monday.", "quote": "No need to work this weekend."},
               "usable": NO_WORK}
    record = {"view_sha256": result["view_sha256"], "reading": reading, "verdict": "ready"}
    evidence = {"draft_sha256": result["draft_sha256"], "readings": {A: record}}
    assert call(tmp_path, "checked-draft", draft, readings=evidence).returncode == 2
    if case == "known-in-thread":
        record["retained_facts"] = {RENAME: {"answer": "The tools are the same catalog.",
                                             "quote": "The old guide is at clearbox.example."}}
        weak = call(tmp_path, "checked-draft", draft, readings=evidence)
        assert weak.returncode == 2 and not weak.stdout
    quote = {"omitted": RENAME, "restored": "the same catalog under its new name", "known-in-thread": known}[case]
    record["retained_facts"] = {RENAME: {"answer": "The tools are the same catalog.", "quote": quote}}
    checked = call(tmp_path, "checked-draft", draft, readings=evidence)
    if case == "omitted":
        assert checked.returncode == 2 and checked.stdout == ""
    else:
        assert checked.returncode == 0, checked.stderr
        assert json.loads(checked.stdout)["body"] == body
        draft["revision"]["request"] += " Also give its new name."
        assert call(tmp_path, "checked-draft", draft, readings=evidence).returncode == 2


def test_checked_draft_reopens_verbatim_without_an_approval(tmp_path, draft):
    draft["body"] += "\n"
    checks = ready(tmp_path, draft)
    for _ in range(2):
        result = call(tmp_path, "checked-draft", draft, readings=checks)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["body"] == draft["body"]


def test_read_back_the_filed_body_without_redisplaying_it(tmp_path, draft):
    draft["body"] += "\nCafé opens at 8.\n"
    checks = ready(tmp_path, draft)
    presented = call(tmp_path, "checked-draft", draft, readings=checks)
    body = json.loads(presented.stdout)["body"].encode("utf-8")
    filed = tmp_path / "saved-message.txt"
    filed.write_bytes(body)
    for _ in range(2):
        result = call(tmp_path, "checked-draft", draft, readings=checks, filed_body=filed)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == {"draft_sha256": checks["draft_sha256"],
                                             "filed_body_sha256": hashlib.sha256(body).hexdigest(),
                                             "filed_body_bytes": len(body)}
    assert filed.read_bytes() == body


@pytest.mark.parametrize("change", ["same length", "newline", "missing", "directory", "fifo", "stale reading"])
def test_a_changed_or_unreadable_filed_copy_returns_no_receipt(tmp_path, draft, change):
    checks = ready(tmp_path, draft)
    body = draft["body"].encode("utf-8")
    filed = tmp_path / "saved-message.txt"
    if change == "same length":
        filed.write_bytes(body.replace(b"west", b"east"))
    elif change == "newline":
        filed.write_bytes(body + b"\n")
    elif change == "directory":
        filed.mkdir()
    elif change == "fifo":
        os.mkfifo(filed)
    elif change == "stale reading":
        filed.write_bytes(body)
        draft["recipients"][A].append("Our delivery has moved.")
    original = filed.read_bytes() if filed.is_file() else None
    result = call(tmp_path, "checked-draft", draft, readings=checks, filed_body=filed)
    assert result.returncode == 2 and not result.stdout
    assert draft["body"] not in result.stderr
    if original is not None:
        assert filed.read_bytes() == original


def test_filed_body_option_is_only_for_a_checked_draft(tmp_path, draft):
    for action in ("reader-view", "status"):
        result = call(tmp_path, action, draft, recipient=A, filed_body=tmp_path / "missing.txt")
        assert result.returncode == 2 and not result.stdout
        assert "--filed-body" in result.stderr


def test_an_editor_replacing_the_saved_file_during_readback_needs_a_fresh_check(tmp_path, draft, monkeypatch):
    from synthesis.recipient_review import Draft

    checks = ready(tmp_path, draft)
    filed = tmp_path / "saved.txt"
    edited = tmp_path / "edited.txt"
    filed.write_text(draft["body"], encoding="utf-8")
    edited.write_text(draft["body"].replace("west", "east"), encoding="utf-8")
    original_stat = os.stat
    visits = 0

    def stat_after_editor_save(path, *args, **kwargs):
        nonlocal visits
        if path == filed:
            visits += 1
            if visits == 2:
                edited.replace(filed)
        return original_stat(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "stat", stat_after_editor_save)
        with pytest.raises(ValueError, match="changed during verification"):
            Draft(draft).checked(checks, filed_body=filed)
    assert visits == 2
    assert filed.read_text(encoding="utf-8") == draft["body"].replace("west", "east")


@pytest.mark.parametrize("revision", [
    None, {"original": RENAME, "request": EDIT_REQUEST}, {"original": RENAME, "request": " ", "retain": {RENAME: []}},
    {"original": RENAME, "request": EDIT_REQUEST, "retain": {}},
    {"original": RENAME, "request": EDIT_REQUEST, "retain": {RENAME: [" "]}},
    {"original": RENAME, "request": EDIT_REQUEST, "retain": {"a fact absent from the original": ["a passage"]}},
])
def test_editorial_basis_requires_a_real_request_and_passages_from_the_original(tmp_path, draft, revision):
    draft["revision"] = revision
    result = call(tmp_path, "reader-view", draft, recipient=A)
    assert result.returncode == 2 and not result.stdout


def test_same_members_and_empty_attachment_list_reuse_the_existing_reads(tmp_path, draft):
    del draft["attachment_names"]
    checks = ready(tmp_path, draft)
    draft["attachment_names"] = []
    draft["recipients"] = dict(reversed(list(draft["recipients"].items())))
    assert call(tmp_path, "checked-draft", draft, readings=checks).returncode == 0


def test_a_missing_check_returns_no_preview(tmp_path, draft):
    result = call(tmp_path, "checked-draft", draft)
    assert result.returncode != 0 and not result.stdout


def test_first_contact_needs_a_visible_explanation_for_this_reader(tmp_path, draft):
    draft["recipients"][A] = []
    introduction = "Our catalog extension gives each delivery a pickup gate."
    draft["body"] = introduction + " " + draft["body"]
    draft["introduction"] = {"introduces": ["catalog extension"], "benefit": ["gives each delivery a pickup gate"],
                             "trigger": ["west gate opens at 8"], "recipient": ["your water delivery"], "names": {}}
    checks = ready(tmp_path, draft)
    missing = call(tmp_path, "checked-draft", draft, readings=checks)
    assert missing.returncode == 2 and not missing.stdout
    assert all(question in missing.stderr for question in ("introduces", "benefit", "names", "example"))
    for who in (A, B):
        view = call(tmp_path, "reader-view", draft, recipient=who)
        assert view.returncode == 0, view.stderr
        assert ("introduces" in json.loads(view.stdout)["questions"]) == (who == A)
        assert "introduction" not in view.stdout  # the sender's statement stays private to the editor

    reading = checks["readings"][A]["reading"]
    reading.update(introduces={"answer": "A catalog extension for deliveries.", "quote": "Only in the sender's notes."},
                   benefit={"answer": "It assigns each delivery a gate.", "quote": "gives each delivery a pickup gate"},
                   names={"answer": "No name was new to me.", "defined": {}},
                   example={"answer": "The message gives no example.", "quote": None})
    unsupported = call(tmp_path, "checked-draft", draft, readings=checks)
    assert unsupported.returncode == 2 and not unsupported.stdout
    reading["introduces"]["quote"] = "Our catalog extension"
    checked = call(tmp_path, "checked-draft", draft, readings=checks)
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout)["body"] == draft["body"]


def test_new_history_changes_only_that_persons_view(tmp_path, draft):
    checks = ready(tmp_path, draft)
    draft["recipients"][B].append("Please arrive at the usual time.")
    refreshed = ready(tmp_path, draft)
    assert checks["draft_sha256"] == refreshed["draft_sha256"]
    assert checks["readings"][A] == refreshed["readings"][A]
    checks["readings"][B] = refreshed["readings"][B]
    assert call(tmp_path, "checked-draft", draft, readings=checks).returncode == 0


@pytest.mark.parametrize("changed", ["body", "recipient", "audience", "thread", "prior", "attachment", "subject"])
def test_saved_read_must_match_the_current_draft_and_audience(tmp_path, draft, changed):
    checks = ready(tmp_path, draft)
    if changed == "recipient":
        draft["recipients"]["pat@example.com"] = draft["recipients"].pop(A)
    elif changed == "audience":
        del draft["recipients"][B]
    elif changed == "prior":
        draft["recipients"][B].append("The route has changed.")
    elif changed == "attachment":
        draft["attachment_names"][0] = "second-map.pdf"
    else:
        draft[changed] += " "
    result = call(tmp_path, "checked-draft", draft, readings=checks)
    assert result.returncode != 0 and not result.stdout
    assert draft["body"] not in result.stderr


@pytest.mark.parametrize("problem", ["missing", "another_reader", "revise", "unsupported",
                                     "role_only", "unanswered", "extra_reader"])
def test_incomplete_or_failed_read_exposes_no_draft(tmp_path, draft, problem):
    checks = ready(tmp_path, draft)
    other = checks["readings"][B]
    if problem == "missing":
        del checks["readings"][B]
    elif problem == "another_reader":
        checks["readings"][B] = copy.deepcopy(checks["readings"][A])
    elif problem == "revise":
        other["verdict"] = "revise"
    elif problem == "unsupported":
        other["reading"]["trigger"]["quote"] = "from the sender's private notes"
    elif problem == "role_only":
        other["reading"]["recipient"]["quote"] = B
    elif problem == "unanswered":
        del other["reading"]["action"]
    else:
        checks["readings"]["extra@example.com"] = other
    result = call(tmp_path, "checked-draft", draft, readings=checks)
    assert result.returncode != 0 and not result.stdout
    assert draft["body"] not in result.stderr


def test_one_audiences_private_notes_are_never_part_of_another_view(tmp_path, draft):
    draft["sender_notes"] = "facts this reader did not receive"
    result = call(tmp_path, "reader-view", draft, recipient=B)
    assert result.returncode != 0 and not result.stdout
    assert draft["sender_notes"] not in result.stderr


def test_visible_prior_can_supply_the_context_for_a_one_line_reply(tmp_path, draft):
    draft["body"] = "Blue crate."
    checks = ready(tmp_path, draft)
    for recipient, record in checks["readings"].items():
        prior = draft["recipients"][recipient][0]
        record["reading"] = {
            "trigger": {"answer": "An earlier message.", "quote": prior},
            "recipient": {"answer": "A reply in their own thread.", "quote": prior},
            "action": {"answer": "No reply requested.", "quote": None},
            "event_status": {"answer": "The location is given.", "quote": "Blue crate."},
            "usable": NO_WORK,
        }
    result = call(tmp_path, "checked-draft", draft, readings=checks)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["body"] == "Blue crate."


ASKED = "Could the weekly export show each delivery's date?"
OPEN = "Your copy doesn't have it yet."


def test_a_reply_about_work_its_reader_cannot_use_yet_goes_back_unless_it_says_why_it_goes_first(tmp_path):
    """Someone asked for a change, and the reply told them that it had passed a test on another machine."""
    draft = {"body": "The export shows each date now. I tested it on my laptop. " + OPEN, "thread": "export-3", "recipients": {A: [ASKED]}}

    def read():
        view = call(tmp_path, "reader-view", draft, recipient=A)
        assert view.returncode == 0, view.stderr
        prepared = json.loads(view.stdout)
        assert "can you use it yourself now" in prepared["usable"]
        assert '"first"' not in view.stdout and "receipt" not in view.stdout  # the sender's reason stays with the sender
        reading = {"trigger": {"answer": "I asked for the dates.", "quote": ASKED},
                   "recipient": {"answer": "I use the export.", "quote": ASKED},
                   "action": {"answer": "Nothing is asked of me.", "quote": None},
                   "event_status": {"answer": "It passed a test.", "quote": "I tested it on my laptop."},
                   "usable": {"answer": "No, my export has no dates.", "quote": OPEN}}
        record = {"view_sha256": prepared["view_sha256"], "verdict": "waits", "reading": reading}
        return {"draft_sha256": prepared["draft_sha256"], "readings": {A: record}}

    waits = read()
    back = call(tmp_path, "checked-draft", draft, readings=waits)
    assert back.returncode == 2 and not back.stdout
    for words in ("Finish the work", "the release and that exact reply together", "outage, question, receipt, asked"):
        assert words in back.stderr
    for first in ({"why": "receipt", "open": "It goes live on Monday."}, {"why": "hurry", "open": OPEN}, {"why": "receipt"}):
        draft["first"] = first  # words the message doesn't hold, a reason of the sender's own, and no words at all
        refused = call(tmp_path, "checked-draft", draft, readings=waits)
        assert refused.returncode == 2 and not refused.stdout and "still open" in refused.stderr
    draft["first"] = {"why": "receipt", "open": OPEN}
    assert call(tmp_path, "checked-draft", draft, readings=waits).returncode == 2  # read before its reason was named
    passed = call(tmp_path, "checked-draft", draft, readings=read())
    assert passed.returncode == 0, passed.stderr
    assert json.loads(passed.stdout)["body"] == draft["body"]


# A first contact: a new top-level post to a team that has seen nothing of what it introduces. Every name is invented.
TEAM = "night-crew"
EXAMPLE = ("At 5:40 on Tuesday, Rosa's truck reached Dock 4 and the board already showed her name. She never called the "
           "desk. When the ferry ran late, Dockwren moved her slot to 6:10 and sent the change to her phone.")
SECONDARY = "Dockwren also prints a weekly summary for the yard office, with each dock's busiest hour."
FORWARDING = "Please keep this inside the team for now."
EXAMPLE_FIRST = "\n\n".join([EXAMPLE, SECONDARY, FORWARDING])
# The reading the earlier check accepted for that post: an event inside the example as the occasion, the forwarding
# line as the reason these readers received it, and the secondary feature as what the post concerns.
ACCEPTED_BEFORE = {"trigger": {"answer": "A driver reached the dock and her slot was ready.", "quote": "Rosa's truck reached Dock 4"},
            "recipient": {"answer": "The post is for this team.", "quote": FORWARDING},
            "context": {"answer": "A tool that prints a weekly summary.", "quote": SECONDARY},
            "action": {"answer": "No reply requested.", "quote": None},
            "event_status": {"answer": "The slot moved when the ferry ran late.", "quote": "moved her slot to 6:10"}}


def test_a_first_contact_post_that_opens_inside_an_example_is_never_ready(tmp_path):
    draft = {"body": EXAMPLE_FIRST, "channel": TEAM, "recipients": {TEAM: []}}
    view = call(tmp_path, "reader-view", draft, recipient=TEAM)
    handed = json.loads(view.stdout) if view.stdout else {"draft_sha256": None, "view_sha256": None, "questions": []}
    reading = {question: ACCEPTED_BEFORE[question] for question in handed["questions"] if question in ACCEPTED_BEFORE}
    evidence = {"draft_sha256": handed["draft_sha256"],
                "readings": {TEAM: {"view_sha256": handed["view_sha256"], "verdict": "ready", "reading": reading}}}
    checked = call(tmp_path, "checked-draft", draft, readings=evidence)
    assert checked.returncode == 2 and not checked.stdout, checked.stdout
    assert view.returncode == 2 and not view.stdout


INTRODUCTION = ("I'm introducing Dockwren, a dock-booking app our yard team built, to the night crew because the winter "
                "schedule starts on Monday and your shift books the most late-ferry slots. With it, a driver can book or "
                "move a loading slot from a phone instead of calling the desk.")
INVITATION = "If you would like a walkthrough before Monday, reply here; nothing is needed otherwise."
CORRECTED = "\n\n".join([INTRODUCTION, EXAMPLE, SECONDARY, INVITATION, FORWARDING])
# The sender's private statement of the words in the opening that answer each question, and of what defines each name.
SENDER = {"introduces": ["a dock-booking app"],
          "benefit": ["a driver can book or move a loading slot from a phone instead of calling the desk"],
          "trigger": ["the winter schedule starts on Monday"], "recipient": ["your shift books the most late-ferry slots"],
          "names": {"Dockwren": ["a dock-booking app"]}}
GOOD = {"introduces": {"answer": "An app for booking loading-dock slots.", "quote": "Dockwren, a dock-booking app our yard team built"},
        "benefit": {"answer": "Drivers book or move a slot by phone instead of calling the desk.",
                    "quote": "a driver can book or move a loading slot from a phone instead of calling the desk"},
        "trigger": {"answer": "The winter schedule starts on Monday.", "quote": "because the winter schedule starts on Monday"},
        "recipient": {"answer": "Our shift books the most late-ferry slots.", "quote": "your shift books the most late-ferry slots"},
        "names": {"answer": "Dockwren is the app; Rosa and Dock 4 belong to the example.",
                  "defined": {"Dockwren": "Dockwren, a dock-booking app"}},
        "example": {"answer": "A driver's morning at Dock 4.", "quote": "At 5:40 on Tuesday"},
        "action": {"answer": "Optional: reply for a walkthrough before Monday.", "quote": INVITATION},
        "event_status": {"answer": "The winter schedule is announced for Monday.", "quote": "the winter schedule starts on Monday"},
        "usable": {"answer": "Yes, from my phone.", "quote": "a driver can book or move a loading slot from a phone"}}
# The same example's words offered as every answer, by a reader who marks where the example starts.
FROM_EXAMPLE = {"introduces": ["moved her slot to 6:10"], "benefit": ["sent the change to her phone"],
                "trigger": ["When the ferry ran late"], "recipient": ["the board already showed her name"], "names": {}}


def from_example():
    reading = {key: {"answer": "Told by the example.", "quote": words[0]} for key, words in FROM_EXAMPLE.items() if words}
    return {**reading, "names": {"answer": "Dockwren is never explained.", "defined": {}},
            "example": {"answer": "Rosa's morning at Dock 4.", "quote": "At 5:40 on Tuesday"},
            "action": {"answer": "No reply requested.", "quote": None},
            "event_status": {"answer": "The slot moved.", "quote": "moved her slot to 6:10"}, "usable": NO_WORK}


def first_contact(tmp_path, body, sender=SENDER, reading=None, verdict="ready", **visible):
    draft = {"body": body, "channel": TEAM, "recipients": {TEAM: []}, "introduction": copy.deepcopy(sender), **visible}
    view = call(tmp_path, "reader-view", draft, recipient=TEAM)
    assert view.returncode == 0, view.stderr
    prepared = json.loads(view.stdout)
    assert prepared["questions"] == ["trigger", "recipient", "action", "event_status", "usable", "introduces", "benefit", "names",
                                     "example"] and "introduction" not in view.stdout
    record = {"view_sha256": prepared["view_sha256"], "verdict": verdict, "reading": reading or copy.deepcopy(GOOD)}
    evidence = {"draft_sha256": prepared["draft_sha256"], "readings": {TEAM: record}}
    return draft, evidence, call(tmp_path, "checked-draft", draft, readings=evidence)


@pytest.mark.parametrize("shape", ["example first", "introduced further down"])
def test_an_opening_that_is_a_worked_example_fails_and_its_corrected_form_passes(tmp_path, shape):
    """A reader who sees only a first paragraph that is an accurate worked example, and a later one on a secondary
    feature, can retell the example and still not know what the product is or why this group receives it."""
    body = EXAMPLE_FIRST if shape == "example first" else "\n\n".join([EXAMPLE, SECONDARY, INTRODUCTION, FORWARDING])
    draft = {"body": body, "channel": TEAM, "recipients": {TEAM: []}, "introduction": copy.deepcopy(SENDER)}
    unopened = call(tmp_path, "reader-view", draft, recipient=TEAM)  # words further down do not rescue the opening
    assert unopened.returncode == 2 and not unopened.stdout and "opening" in unopened.stderr
    _, _, retold = first_contact(tmp_path, body, FROM_EXAMPLE, from_example())
    assert retold.returncode == 2 and not retold.stdout and "before any example" in retold.stderr
    _, _, corrected = first_contact(tmp_path, CORRECTED)
    assert corrected.returncode == 0, corrected.stderr
    assert json.loads(corrected.stdout)["body"] == CORRECTED


def test_an_example_ahead_of_the_introduction_in_one_paragraph_fails(tmp_path):
    """Every answer is in the first paragraph, in the sender's words, and each comes after the example begins."""
    story = "Rosa never called the desk on Tuesday."
    reading = copy.deepcopy(GOOD)
    reading["example"]["quote"] = story
    _, _, result = first_contact(tmp_path, CORRECTED.replace(INTRODUCTION, story + " " + INTRODUCTION), reading=reading)
    assert result.returncode == 2 and not result.stdout and "before any example" in result.stderr
    _, _, moved = first_contact(tmp_path, CORRECTED.replace(INTRODUCTION, INTRODUCTION + " " + story), reading=reading)
    assert moved.returncode == 0, moved.stderr


INSIDE_FORWARDING = "\n\n".join([INTRODUCTION + " " + FORWARDING, EXAMPLE, SECONDARY, INVITATION])
INSIDE_EXAMPLE = "\n\n".join([INTRODUCTION + " " + EXAMPLE, SECONDARY, INVITATION, FORWARDING])
ELSEWHERE = {
    "a forwarding line as why these readers": ("recipient", FORWARDING, CORRECTED),
    "a forwarding line in the opening": ("recipient", "keep this inside the team", INSIDE_FORWARDING),
    "an event inside the example as the occasion": ("trigger", "When the ferry ran late", CORRECTED),
    "an example begun in the opening": ("trigger", "Rosa's truck reached Dock 4", INSIDE_EXAMPLE),
    "a secondary feature as the product": ("introduces", SECONDARY, CORRECTED),
    "a familiar name as the product": ("introduces", "Dockwren", CORRECTED),
    "the demonstration as the benefit": ("benefit", "sent the change to her phone", CORRECTED),
    "private notes as the benefit": ("benefit", "saves each driver ten minutes a night", CORRECTED),
}


@pytest.mark.parametrize("case", list(ELSEWHERE))
def test_evidence_that_answers_a_different_question_is_refused(tmp_path, case):
    question, quote, body = ELSEWHERE[case]
    _, _, control = first_contact(tmp_path, body)
    assert control.returncode == 0, control.stderr
    reading = copy.deepcopy(GOOD)
    reading[question] = {"answer": "A plausible reading.", "quote": quote}
    _, _, result = first_contact(tmp_path, body, reading=reading)
    assert result.returncode == 2 and not result.stdout and body not in result.stderr


@pytest.mark.parametrize("claim", ["a reason the message never gives", "the product's name alone", "an extra demand",
                                   "a product with no word on how it helps", "no reason for writing now"])
def test_an_introduction_the_opening_does_not_carry_is_refused_before_any_read(tmp_path, claim):
    sender = copy.deepcopy(SENDER)
    if claim == "a reason the message never gives":
        sender["recipient"] = ["your shift asked for this last month"]
    elif claim == "the product's name alone":
        sender["introduces"] = ["Dockwren"]
    elif claim == "a product with no word on how it helps":
        sender["benefit"] = []
    elif claim == "no reason for writing now":
        sender["trigger"] = []
    else:
        sender["action"] = ["reply here"]
    draft = {"body": CORRECTED, "channel": TEAM, "recipients": {TEAM: []}, "introduction": sender}
    result = call(tmp_path, "reader-view", draft, recipient=TEAM)
    assert result.returncode == 2 and not result.stdout


def test_a_rationale_with_no_words_behind_it_is_refused(tmp_path):
    for question in ("introduces", "benefit", "trigger", "recipient"):
        reading = copy.deepcopy(GOOD)
        reading[question]["quote"] = None
        _, _, result = first_contact(tmp_path, CORRECTED, reading=reading)
        assert result.returncode == 2 and not result.stdout, question


@pytest.mark.parametrize("invitation", ["optional", "none"])
def test_an_optional_invitation_stays_optional(tmp_path, invitation):
    """The review asks for no request, and an invitation the reader reads as optional is neither a failure nor a demand."""
    body = CORRECTED if invitation == "optional" else CORRECTED.replace("\n\n" + INVITATION, "")
    reading = copy.deepcopy(GOOD)
    if invitation == "none":
        reading["action"] = {"answer": "Nothing is asked of me.", "quote": None}
    _, _, result = first_contact(tmp_path, body, reading=reading)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["body"] == body and (INVITATION in body) == (invitation == "optional")


QUESTION_NAMES = ("trigger", "recipient", "action", "event_status", "usable")


def test_a_reply_in_a_shared_thread_passes_and_a_new_participant_needs_its_context(tmp_path):
    asked = "Which crate holds the brass hinges?"
    reply = {"body": "The short crate by the loading door.", "channel": TEAM, "thread": "dock-ops-12", "recipients": {A: [asked]}}
    known = {"trigger": {"answer": "My question about the hinges.", "quote": asked},
             "recipient": {"answer": "I asked it.", "quote": asked},
             "action": {"answer": "Fetch the crate.", "quote": None},
             "event_status": {"answer": "Where the crate is.", "quote": "The short crate by the loading door."}, "usable": NO_WORK}

    def read(*readers, verdict="ready", reading=None):
        records = {}
        for who in readers:
            prepared = json.loads(call(tmp_path, "reader-view", reply, recipient=who).stdout)
            records[who] = {"view_sha256": prepared["view_sha256"], "verdict": verdict, "reading": reading or known}
        return {"draft_sha256": prepared["draft_sha256"], "readings": records}

    view = call(tmp_path, "reader-view", reply, recipient=A)
    assert json.loads(view.stdout)["questions"] == list(QUESTION_NAMES)
    assert call(tmp_path, "checked-draft", reply, readings=read(A)).returncode == 0
    reply["recipients"][B] = []  # a new participant who never saw the question
    assert call(tmp_path, "reader-view", reply, recipient=B).returncode == 2
    evidence = read(A)
    evidence["readings"][B] = copy.deepcopy(evidence["readings"][A])
    assert call(tmp_path, "checked-draft", reply, readings=evidence).returncode == 2
    reply["introduction"] = {"introduces": ["brass hinges"], "benefit": ["brass hinges"], "trigger": ["brass hinges"],
                             "recipient": ["brass hinges"], "names": {}}
    assert call(tmp_path, "reader-view", reply, recipient=B).returncode == 2  # those words are only in A's thread
    reply["introduction"] = {key: ["The short crate"] for key in ("introduces", "benefit", "trigger", "recipient")}
    reply["introduction"]["names"] = {}
    honest = {key: {"answer": "I cannot tell.", "quote": "The short crate"} for key in QUESTION_NAMES + ("introduces", "benefit")}
    honest.update(names={"answer": "No names.", "defined": {}}, example={"answer": "None.", "quote": None})
    evidence = read(A)
    evidence["readings"].update(read(B, verdict="revise", reading=honest)["readings"])
    failed = call(tmp_path, "checked-draft", reply, readings=evidence)
    assert failed.returncode == 2 and not failed.stdout
    del reply["thread"], reply["recipients"][B], reply["introduction"]  # with no thread named, A's question counts for nothing
    assert call(tmp_path, "reader-view", reply, recipient=A).returncode == 2


def test_a_failed_read_returns_no_draft_and_every_edit_needs_a_new_read(tmp_path):
    draft, evidence, failed = first_contact(tmp_path, EXAMPLE_FIRST, FROM_EXAMPLE, from_example(), verdict="revise")
    assert failed.returncode == 2 and not failed.stdout
    draft.update(body=CORRECTED, introduction=copy.deepcopy(SENDER))  # corrected, but the read was of the old words
    evidence["readings"][TEAM].update(verdict="ready", reading=copy.deepcopy(GOOD))
    stale = call(tmp_path, "checked-draft", draft, readings=evidence)
    assert stale.returncode == 2 and not stale.stdout
    draft, fresh, passed = first_contact(tmp_path, CORRECTED)
    assert passed.returncode == 0, passed.stderr
    for edit in ("body", "introduction"):
        changed = copy.deepcopy(draft)
        if edit == "body":
            changed["body"] = CORRECTED.replace(FORWARDING, "Please keep this inside the team.")
        else:
            changed["introduction"]["recipient"] = ["your shift"]
        result = call(tmp_path, "checked-draft", changed, readings=fresh)
        assert result.returncode == 2 and not result.stdout, edit


def test_a_name_is_defined_in_the_paragraph_where_the_reader_first_meets_it(tmp_path):
    late = "\n\n".join([INTRODUCTION.replace("calling the desk", "calling Quayline"), EXAMPLE,
                        "Quayline is the yard's dispatch desk.", FORWARDING])
    sender = copy.deepcopy(SENDER)
    sender["benefit"] = ["a driver can book or move a loading slot from a phone instead of calling Quayline"]
    sender["names"]["Quayline"] = ["the yard's dispatch desk"]
    reading = copy.deepcopy(GOOD)
    reading["benefit"]["quote"] = sender["benefit"][0]
    reading["action"] = {"answer": "No reply requested.", "quote": None}
    spanning = late[late.find("calling Quayline"):late.find("dispatch desk") + len("dispatch desk")]
    for quote in (None, "Quayline is the yard's dispatch desk.", "calling Quayline", spanning):
        reading["names"]["defined"].pop("Quayline", None)
        if quote:
            reading["names"]["defined"]["Quayline"] = quote
        _, _, result = first_contact(tmp_path, late, sender, reading)
        assert result.returncode == 2 and not result.stdout, quote
    defined = INTRODUCTION.replace("calling the desk", "calling Quayline, the yard's dispatch desk")
    reading["names"]["defined"]["Quayline"] = "Quayline, the yard's dispatch desk"
    _, _, result = first_contact(tmp_path, "\n\n".join([defined, EXAMPLE, FORWARDING]), sender, reading)
    assert result.returncode == 0, result.stderr


# Ordinary first messages that introduce nothing: a request, a fact passed on, a thanks. Each says why its sender writes
# now and why to this reader, as a careful writer would, and its honest reader finds nothing introduced. All invented.
ASK = ("Hi Sam,\n\nAre you free Thursday at 2 for 30 minutes on the budget numbers? You own them, and the packet is due "
       "Friday.\n\nThanks,\nLee")
ANSWER = "Dock 2 opens first on Monday, at six.\nYou asked at Tuesday's huddle, and I said I'd find out."
THANKS = ("Hi Ana,\n\nThank you for covering my Saturday shift at short notice. It meant I could be at my brother's "
          "graduation.\n\nWith thanks,\nOmar")
ORDINARY = {  # the reader, what they see, why the sender writes now, why to them, and what is asked
    "a scheduling ask in a new email": ("sam@example.com", {"body": ASK, "subject": "Budget numbers, Thursday at 2?"},
                                        "the packet is due Friday", "You own them",
                                        "Are you free Thursday at 2 for 30 minutes on the budget numbers?"),
    "a fact asked for in person, in a new direct message": ("dana", {"body": ANSWER},
                                                            "You asked at Tuesday's huddle", "You asked", None),
    "a thank-you note": ("ana@example.com", {"body": THANKS, "subject": "Thank you"},
                         "Thank you for covering my Saturday shift", "for covering my Saturday shift", None),
}


def ordinary_read(tmp_path, reader, visible, now, why, ask):
    draft = {**visible, "recipients": {reader: []},
             "introduction": {"introduces": [], "benefit": [], "trigger": [now], "recipient": [why], "names": {}}}
    view = call(tmp_path, "reader-view", draft, recipient=reader)
    if view.returncode:
        return view
    prepared = json.loads(view.stdout)
    reading = {"introduces": {"answer": "Nothing I had not seen.", "quote": None},
               "benefit": {"answer": "It introduces nothing, so there is nothing to weigh.", "quote": None},
               "trigger": {"answer": "Why the sender writes now.", "quote": now},
               "recipient": {"answer": "Why it came to me.", "quote": why},
               "names": {"answer": "I can place every name.", "defined": {}},
               "example": {"answer": "There is none.", "quote": None},
               "action": {"answer": "Say whether Thursday works." if ask else "Nothing is asked.", "quote": ask},
               "event_status": {"answer": "Nothing is conditional.", "quote": None}, "usable": NO_WORK}
    evidence = {"draft_sha256": prepared["draft_sha256"],
                "readings": {reader: {"view_sha256": prepared["view_sha256"], "verdict": "ready", "reading": reading}}}
    return call(tmp_path, "checked-draft", draft, readings=evidence)


@pytest.mark.parametrize("case", list(ORDINARY))
def test_an_ordinary_first_message_that_introduces_nothing_passes_as_written(tmp_path, case):
    """Why now and why this reader are asked of every new reader; what a message introduces, and how that helps, only of
    one that introduces something. A short message is read whole, so a reason after the answer is still in its opening."""
    reader, visible, now, why, ask = ORDINARY[case]
    result = ordinary_read(tmp_path, reader, visible, now, why, ask)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["body"] == visible["body"]
    reasons = visible["body"].replace(" You own them, and the packet is due Friday.", "").replace(
        "\nYou asked at Tuesday's huddle, and I said I'd find out.", "").replace(" for covering my Saturday shift", "")
    unexplained = ordinary_read(tmp_path, reader, {**visible, "body": reasons}, now, why, ask)
    assert unexplained.returncode == 2 and not unexplained.stdout  # without its reasons, the same message is not ready


def test_a_sender_who_says_nothing_is_introduced_cannot_pass_a_post_that_introduces_a_product(tmp_path):
    sender = {**copy.deepcopy(SENDER), "introduces": [], "benefit": []}
    _, _, result = first_contact(tmp_path, CORRECTED, sender)  # the reader still finds the app it introduces
    assert result.returncode == 2 and not result.stdout and "introduces" in result.stderr
    short = "\n\n".join([EXAMPLE, FORWARDING])  # read whole, and still an example before any reason for writing
    sender = {"introduces": [], "benefit": [], "trigger": ["When the ferry ran late"], "recipient": [FORWARDING], "names": {}}
    reading = {**from_example(), "introduces": {"answer": "Nothing is explained.", "quote": None},
               "benefit": {"answer": "None given.", "quote": None},
               "recipient": {"answer": "It is for the team.", "quote": FORWARDING}}
    _, _, result = first_contact(tmp_path, short, sender, reading)
    assert result.returncode == 2 and not result.stdout and "before any example" in result.stderr


def test_an_email_greeting_subject_link_and_attachment_as_a_new_reader_sees_them(tmp_path):
    """The opening is the subject and the first paragraph after a greeting line; a link or an attachment's name is
    never what the message introduces."""
    paragraphs = ["Hi night crew,", INTRODUCTION, EXAMPLE, "The guide is at https://dockwren.example/start.", FORWARDING]
    visible = {"subject": "Dockwren for the night crew", "attachment_names": ["dock-map.pdf"]}
    reading = copy.deepcopy(GOOD)
    reading["action"] = {"answer": "No reply requested.", "quote": None}
    for body in ("\n\n".join(paragraphs), "".join(f"<p>{text}</p>" for text in paragraphs)):
        _, _, result = first_contact(tmp_path, body, reading=reading, **visible)
        assert result.returncode == 0, result.stderr
        for quote in ("dock-map.pdf", "https://dockwren.example/start", "Hi night crew,"):
            wrong = copy.deepcopy(reading)
            wrong["introduces"]["quote"] = quote
            _, _, result = first_contact(tmp_path, body, reading=wrong, **visible)
            assert result.returncode == 2 and not result.stdout, quote
        example_first = body.replace(INTRODUCTION, "").replace("<p></p>", "")
        draft = {"body": example_first, "channel": TEAM, "recipients": {TEAM: []}, "introduction": SENDER, **visible}
        assert call(tmp_path, "reader-view", draft, recipient=TEAM).returncode == 2
