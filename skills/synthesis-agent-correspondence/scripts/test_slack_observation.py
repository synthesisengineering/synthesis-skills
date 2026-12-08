"""Slack file shares read through the same authenticated transport. All records and PDF bytes are invented."""

import base64
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


slack = load_script("slack_observation")
delivery = load_script("verify_delivery")

POST = "1726060002.000121"
PARENT = "1726060000.000097"
ROOM = "G0123TEST"
USER = "U0123TEST"
TEAM = "T0123TEST"
FILE = "F0123TEST"
DATA = b"%PDF-1.4\nReviewed fixture\n%%EOF\n"


def fixture(thread="", acknowledged=False):
    url = "https://files.example.invalid/private-download/original.pdf"
    encoded = base64.b64encode(DATA).decode()
    review = {"service": "slack", "team": TEAM, "actor": USER, "channel": ROOM, "thread_ts": thread,
              "text": "Here is the route.", "files": [{"name": "route.pdf", "title": "Route",
              "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest(), "content_base64": encoded}]}
    attempt = {"review_sha256": delivery.fingerprint(review), "allocated_file_ids": [FILE],
               "phase": "attempted" if acknowledged else "uncertain"}
    if acknowledged:
        attempt["ts"] = POST
    message = {"type": "message", "subtype": "file_share", "ts": POST, "team": TEAM, "user": USER,
               "text": review["text"], "files": [{"id": FILE, "name": "route.pdf", "title": "Route"}],
               "blocks": [{"type": "rich_text", "block_id": "example", "elements": [{"type": "rich_text_section",
               "elements": [{"type": "text", "text": review["text"]}]}]}]}
    request = {"channel": ROOM, "limit": 15}
    entries = []
    if thread:
        request["ts"] = thread
        message["thread_ts"] = thread
        entries.append({"type": "message", "user": USER, "text": "Trip", "ts": thread, "thread_ts": thread})
    info = {"id": FILE, "created": 1726060001, "name": "route.pdf", "title": "Route", "mimetype": "application/pdf",
            "size": len(DATA), "mode": "hosted", "is_external": False, "user": USER, "url_private_download": url}
    capture = {"auth": {"ok": True, "team_id": TEAM, "user_id": USER, "url": "https://example.invalid/"},
               "allocations": [{"ok": True, "file_id": FILE, "upload_url": "https://upload.example.invalid/slot"}],
               "pages": [{"method": "conversations.replies" if thread else "conversations.history", "request": request,
                          "response": {"ok": True, "messages": entries + [message], "has_more": False}}],
               "files": [{"request": {"file": FILE}, "response": {"ok": True, "file": info},
                          "download": {"url": url, "status": 200, "content_base64": encoded}}]}
    return review, attempt, capture


def outcome(review, attempt, capture):
    return delivery.compare(review, attempt, slack.observe(review, attempt, capture))


def paginate(capture):
    first = capture["pages"][0]
    second = copy.deepcopy(first)
    second["request"]["cursor"] = "second-page"
    first["response"]["messages"].pop()
    first["response"].update(has_more=True, response_metadata={"next_cursor": "second-page"})
    second["response"]["messages"] = second["response"]["messages"][-1:]
    second["response"]["response_metadata"] = {"next_cursor": ""}
    capture["pages"].append(second)


def test_acknowledged_top_level_share_can_be_read_at_its_exact_ts():
    review, attempt, cap = fixture(acknowledged=True)
    page = cap["pages"][0]
    page["request"].update(oldest=POST, latest=POST, inclusive=True)
    observed = slack.observe(review, attempt, cap)
    assert observed["ts"] == POST and observed["files"][0]["id"] == FILE
    assert "example.invalid" not in str(observed) and "search_complete" not in observed
    assert delivery.compare(review, attempt, observed) == "DELIVERY_MATCHED"
    assert outcome(review, dict(attempt, ts="1726060012.000001"), cap) == "READBACK_REQUIRED"


def test_cli_reads_a_paged_reply_and_withholds_the_private_capture(tmp_path):
    review, attempt, capture = fixture(PARENT)
    paginate(capture)
    files = [tmp_path / name for name in ("review.json", "attempt.json", "observation.json")]
    for path, data in zip(files, (review, attempt, capture)):
        path.write_text(json.dumps(data), encoding="utf-8")
    command = [sys.executable, str(Path(__file__).with_name("verify_delivery.py")), "--provider-readback", *map(str, files)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert (result.returncode, result.stdout, result.stderr) == (0, "DELIVERY_MATCHED\n", "")
    capture["pages"].pop()
    files[-1].write_text(json.dumps(capture), encoding="utf-8")
    result = subprocess.run(command, capture_output=True, text=True)
    assert (result.returncode, result.stdout, result.stderr) == (1, "EVIDENCE_INCOMPLETE\n", "")
    explained = subprocess.run([*command, "--explain"], capture_output=True, text=True)
    assert (explained.returncode, json.loads(explained.stdout), explained.stderr) == (
        1, {"status": "EVIDENCE_INCOMPLETE", "reasons": ["incomplete_capture"]}, "")


@pytest.mark.parametrize("thread", ["", PARENT])
def test_lost_completion_follows_the_cursor_and_requires_one_share_of_the_allocated_file(thread):
    review, attempt, cap = fixture(thread)
    cap["pages"][0]["request"].update(oldest="1726060001", inclusive=True)
    paginate(cap)
    observed = slack.observe(review, attempt, cap)
    assert observed["thread_ts"] == thread and observed["matching_post_ids"] == [POST]
    assert observed["search_complete"] is True
    assert delivery.compare(review, attempt, observed) == "DELIVERY_MATCHED"
    duplicate = copy.deepcopy(cap["pages"][1]["response"]["messages"][0])
    duplicate["ts"] = "1726060004.000075"
    cap["pages"][1]["response"]["messages"].append(duplicate)
    assert outcome(review, attempt, cap) == "READBACK_REQUIRED"


@pytest.mark.parametrize("fault", ["missing_page", "wrong_cursor", "wrong_channel", "wrong_method", "changed_page_limit",
                                   "limited", "before_existing_files_excluded", "end_filter", "ambiguous_end", "missing_parent"])
def test_an_incomplete_search_never_establishes_delivery(fault):
    review, attempt, cap = fixture(PARENT)
    paginate(cap)
    last = cap["pages"][-1]
    if fault == "missing_page":
        cap["pages"].pop()
    elif fault == "wrong_cursor":
        last["request"]["cursor"] = "unrelated"
    elif fault == "wrong_channel":
        last["request"]["channel"] = "GOTHER"
    elif fault == "wrong_method":
        last["method"] = "conversations.history"
    elif fault == "changed_page_limit":
        last["request"]["limit"] = 1
    elif fault == "limited":
        last["response"]["is_limited"] = True
    elif fault == "before_existing_files_excluded":
        for page in cap["pages"]:
            page["request"]["oldest"] = "1726060001"
    elif fault == "end_filter":
        cap["pages"][0]["request"]["latest"] = POST
    elif fault == "ambiguous_end":
        del last["response"]["response_metadata"], last["response"]["has_more"]
    else:
        del last["response"]["messages"][0]["thread_ts"]
    with pytest.raises(ValueError):
        outcome(review, attempt, cap)


def staged_upload():
    review, attempt, delivered = fixture(PARENT)
    attempt["phase"] = "before-dispatch"
    slot_hash = hashlib.sha256(b"synthetic upload destination").hexdigest()
    capture = {
        "phase": "staged", "auth": delivered["auth"],
        "allocation": {"request": {"filename": "route.pdf", "content_length": len(DATA)},
                       "response": {"ok": True, "file_id": FILE, "upload_url_sha256": slot_hash}},
        "upload": {"url_sha256": slot_hash, "status": 200, "content_base64": base64.b64encode(DATA).decode()},
        "prepared_completion": {"file_id": FILE, "channel_id": ROOM, "thread_ts": PARENT,
                                "initial_comment": review["text"], "title": "Route"},
    }
    return review, attempt, capture


def test_cli_checks_the_uploaded_pdf_before_its_share(tmp_path):
    review, attempt, capture = staged_upload()
    paths = [tmp_path / f"{part}.json" for part in ("review", "attempt", "stage")]
    for path, contents in zip(paths, (review, attempt, capture)):
        path.write_text(json.dumps(contents), encoding="utf-8")
    result = subprocess.run([sys.executable, str(Path(__file__).with_name("verify_delivery.py")), "--provider-readback",
                             "--explain", *map(str, paths)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout
    assert json.loads(result.stdout) == {"status": "STAGED_MATCH", "reasons": []}
    assert not result.stderr


@pytest.mark.parametrize("field,value", [
    ("initial_comment", "Different note"), ("channel_id", "GOTHER"), ("thread_ts", ""), ("title", "Another title"),
])
def test_prepared_share_must_match_the_review(field, value):
    review, attempt, capture = staged_upload()
    capture["prepared_completion"][field] = value
    assert outcome(review, attempt, capture) == "FRESH_REVIEW_REQUIRED"


def test_uploaded_bytes_must_match_even_when_the_size_stays_the_same():
    review, attempt, capture = staged_upload()
    capture["upload"]["content_base64"] = base64.b64encode(DATA[:-1] + b"X").decode()
    assert outcome(review, attempt, capture) == "FRESH_REVIEW_REQUIRED"


def test_top_level_share_can_use_the_filename_and_omit_the_comment():
    review, attempt, capture = staged_upload()
    review["thread_ts"] = review["text"] = ""
    review["files"][0]["title"] = review["files"][0]["name"]
    attempt["review_sha256"] = delivery.fingerprint(review)
    for key in ("thread_ts", "initial_comment", "title"):
        del capture["prepared_completion"][key]
    assert outcome(review, attempt, capture) == "STAGED_MATCH"


def test_an_acknowledged_post_requires_its_delivery_readback():
    review, attempt, capture = staged_upload()
    attempt["ts"] = POST
    assert outcome(review, attempt, capture) == "READBACK_REQUIRED"


@pytest.mark.parametrize("phase", ["attempted", "uncertain"])
def test_completed_upload_cannot_answer_whether_sharing_happened(phase):
    review, attempt, capture = staged_upload()
    attempt["phase"] = phase
    assert outcome(review, attempt, capture) == "READBACK_REQUIRED"


@pytest.mark.parametrize("fault", ["refused_slot", "expired_upload", "wrong_url", "wrong_file", "wrong_size",
                                   "unrecorded_slot", "extra_argument", "raw_url"])
def test_incomplete_staging_evidence_cannot_confirm_a_share_is_ready(fault):
    review, attempt, capture = staged_upload()
    if fault == "refused_slot":
        capture["allocation"]["response"]["ok"] = False
    elif fault == "expired_upload":
        capture["upload"]["status"] = 401
    elif fault == "wrong_url":
        capture["upload"]["url_sha256"] = "a" * 64
    elif fault == "wrong_file":
        capture["prepared_completion"]["file_id"] = "FOTHER"
    elif fault == "wrong_size":
        capture["allocation"]["request"]["content_length"] += 1
    elif fault == "unrecorded_slot":
        attempt["allocated_file_ids"] = []
    elif fault == "raw_url":
        capture["allocation"]["response"]["upload_url"] = "https://upload.example.invalid/disposable"
    else:
        capture["prepared_completion"]["blocks"] = []
    with pytest.raises(ValueError):
        outcome(review, attempt, capture)


@pytest.mark.parametrize("changed", ["actor", "team", "text", "slot", "bytes", "title", "share_removed", "file_order"])
def test_readback_binds_the_captured_sender_message_and_files(changed):
    review, attempt, cap = fixture(acknowledged=True)
    msg = cap["pages"][0]["response"]["messages"][0]
    if changed == "actor":
        msg["user"] = "UOTHER"
    elif changed == "team":
        cap["auth"]["team_id"] = msg["team"] = "TOTHER"
    elif changed == "text":
        msg["text"] = msg["blocks"][0]["elements"][0]["elements"][0]["text"] = "Here is another route."
    elif changed == "slot":
        msg["files"][0]["id"] = "FOTHER"
    elif changed == "bytes":
        cap["files"][0]["download"]["content_base64"] = base64.b64encode(DATA.replace(b"e", b"x")).decode()
    elif changed == "title":
        msg["files"][0]["title"] = cap["files"][0]["response"]["file"]["title"] = "Other"
    elif changed == "share_removed":
        msg["files"] = []
        del msg["subtype"]
    else:
        msg["files"].append({"id": FILE})
    assert outcome(review, attempt, cap) == "READBACK_REQUIRED"


@pytest.mark.parametrize("fault", ["file_request", "unread_file", "download_url", "download_status", "missing_byte",
                                   "allocation", "metadata_changed", "rendered_link", "extra_attachment", "broadcast"])
def test_incomplete_provider_reads_or_additional_rendered_content_are_refused(fault):
    review, attempt, cap = fixture(thread=PARENT if fault == "broadcast" else "", acknowledged=True)
    call = cap["files"][0]
    msg = cap["pages"][0]["response"]["messages"][-1]
    if fault == "file_request":
        call["request"]["file"] = "FOTHER"
    elif fault == "unread_file":
        call["response"] = {"ok": False, "error": "file_not_found"}
    elif fault == "download_url":
        call["download"]["url"] += "/other"
    elif fault == "download_status":
        call["download"]["status"] = 403
    elif fault == "missing_byte":
        call["download"]["content_base64"] = base64.b64encode(DATA[:-1]).decode()
    elif fault == "allocation":
        cap["allocations"][0]["file_id"] = "FOTHER"
    elif fault == "metadata_changed":
        msg["files"][0]["title"] = "Earlier title"
    elif fault == "rendered_link":
        msg["blocks"][0]["elements"][0]["elements"] = [{"type": "link", "url": "https://example.invalid/other",
                                                       "text": msg["text"]}]
    elif fault == "broadcast":
        msg["reply_broadcast"] = True
    else:
        msg["attachments"] = [{"fallback": "Additional content"}]
    with pytest.raises(ValueError):
        outcome(review, attempt, cap)
