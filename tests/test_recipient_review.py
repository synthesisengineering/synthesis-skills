"""Exercise the same two local commands used for new and saved correspondence."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
A = "sam@example.com"
B = "lee@example.com"


def call(tmp_path, action, draft, *, recipient=None, readings=None):
    current = tmp_path / "current.json"
    current.write_text(json.dumps(draft), encoding="utf-8")
    command = [sys.executable, "-B", "-m", "synthesis", "sends", action, str(current)]
    if recipient is not None:
        command += ["--reader", recipient]
    if readings is not None:
        saved = tmp_path / "readings.json"
        saved.write_text(json.dumps(readings), encoding="utf-8")
        command += ["--readings", str(saved)]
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


def test_checked_draft_reopens_verbatim_without_an_approval(tmp_path, draft):
    draft["body"] += "\n"
    checks = ready(tmp_path, draft)
    for _ in range(2):
        result = call(tmp_path, "checked-draft", draft, readings=checks)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["body"] == draft["body"]


def test_same_members_and_empty_attachment_list_reuse_the_existing_reads(tmp_path, draft):
    del draft["attachment_names"]
    checks = ready(tmp_path, draft)
    draft["attachment_names"] = []
    draft["recipients"] = dict(reversed(list(draft["recipients"].items())))
    assert call(tmp_path, "checked-draft", draft, readings=checks).returncode == 0


def test_a_missing_check_returns_no_preview(tmp_path, draft):
    result = call(tmp_path, "checked-draft", draft)
    assert result.returncode != 0 and not result.stdout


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
