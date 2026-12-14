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
    draft = {"body": body, "recipients": {A: [EARLIER] + ([known] if case == "known-in-thread" else [])},
             "revision": {"original": RENAME + " Please try the import today.", "request": EDIT_REQUEST,
                          "retain": {RENAME: ["the same catalog under its new name", "renamed our Clearbox catalog to Linen Index"]}}}
    view = call(tmp_path, "reader-view", draft, recipient=A)
    assert view.returncode == 0, view.stderr
    result = json.loads(view.stdout)
    assert RENAME not in view.stdout and EDIT_REQUEST not in view.stdout
    reading = {"trigger": {"answer": "Check the import Monday.", "quote": "On Monday"},
               "recipient": {"answer": "I am setting up the catalog.", "quote": EARLIER},
               "action": {"answer": "Try the import.", "quote": "please try the import"},
               "event_status": {"answer": "The request is for Monday.", "quote": "No need to work this weekend."}}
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
    checks = ready(tmp_path, draft)
    missing = call(tmp_path, "checked-draft", draft, readings=checks)
    assert missing.returncode == 2 and not missing.stdout and "context" in missing.stderr
    for who in (A, B):
        view = call(tmp_path, "reader-view", draft, recipient=who)
        assert view.returncode == 0, view.stderr
        assert ("context" in json.loads(view.stdout)["questions"]) == (who == A)

    context = {"answer": "The extension assigns a gate to each delivery.", "quote": "Only in the sender's notes."}
    checks["readings"][A]["reading"]["context"] = context
    unsupported = call(tmp_path, "checked-draft", draft, readings=checks)
    assert unsupported.returncode == 2 and not unsupported.stdout
    context["quote"] = introduction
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
        }
    result = call(tmp_path, "checked-draft", draft, readings=checks)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["body"] == "Blue crate."
