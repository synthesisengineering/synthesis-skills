"""A transport's staged, attempted and delivered states, using invented provider records."""

import base64
import copy
import hashlib
import importlib.util
import json
from email.message import EmailMessage
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("verify_delivery", Path(__file__).with_name("verify_delivery.py"))
delivery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(delivery)


def gmail():
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = "author@example.invalid", "reader@example.invalid", "Route"
    mail["Bcc"], mail["Message-ID"] = "copy@example.invalid", "<single-route@example.invalid>"
    mail.set_content("The shaded route goes west.")
    mail.add_alternative('<p>The shaded route goes west.</p><img src="cid:map" alt="West route"><p>End.</p>', subtype="html")
    mail.get_payload()[-1].add_related(b"sample-image", maintype="image", subtype="png", cid="<map>", filename="map.png")
    raw = base64.urlsafe_b64encode(mail.as_bytes()).decode()
    return {"service": "gmail", "account": "author@example.invalid", "draft": {"id": "d1",
            "message": {"id": "revision1", "threadId": "t1", "labelIds": ["DRAFT"], "raw": raw}}}


def slack():
    content = b"%PDF-1.4\nsource fixture\n%%EOF"
    return {"service": "slack", "team": "team-1", "actor": "agent-1", "channel": "room-1", "thread_ts": "10.1",
            "text": "Please read the attached map.", "files": [{"name": "map.pdf", "title": "Route map",
            "size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "content_base64": base64.b64encode(content).decode()}]}


def attempt(review, phase="before-dispatch", **receipt):
    return {"phase": phase, "review_sha256": delivery.fingerprint(review), **receipt}


@pytest.mark.parametrize("make", [gmail, slack])
def test_only_a_positive_pre_dispatch_receipt_and_exact_payload_match(make):
    review = make()
    read = {**copy.deepcopy(review), "phase": "staged"}
    assert delivery.compare(review, attempt(review), read) == "STAGED_MATCH"
    for phase in ("attempted", "uncertain", "expired", ""):
        assert delivery.compare(review, attempt(review, phase), read) == "READBACK_REQUIRED"
    assert delivery.compare(review, {"phase": "before-dispatch", "review_sha256": "stale"}, read) == "READBACK_REQUIRED"


@pytest.mark.parametrize("field", ["account", "id", "threadId", "revision", "raw", "label"])
def test_changed_gmail_draft_or_account_needs_fresh_review(field):
    review = gmail()
    read = {**copy.deepcopy(review), "phase": "staged"}
    draft, msg = read["draft"], read["draft"]["message"]
    if field == "account":
        read["account"] = "other@example.invalid"
    elif field == "id":
        draft["id"] = "d2"
    elif field == "raw":
        wire = base64.urlsafe_b64decode(msg["raw"]).replace(b"West route", b"East route")
        msg["raw"] = base64.urlsafe_b64encode(wire).decode()
    elif field == "label":
        msg["labelIds"].append("OTHER")
    else:
        msg["id" if field == "revision" else field] += "-changed"
    assert delivery.compare(review, attempt(review), read) == "FRESH_REVIEW_REQUIRED"


def test_gmail_readback_after_a_lost_response_requires_the_unique_matching_sent_message():
    review = gmail()
    sent = copy.deepcopy(review["draft"]["message"])
    sent.update(id="message-seen-in-sent", labelIds=["SENT"])
    raw = b"Received: by mail.example.invalid\n" + base64.urlsafe_b64decode(sent["raw"])
    sent["raw"] = base64.urlsafe_b64encode(raw).decode()
    read = {"service": "gmail", "account": review["account"], "message": sent, "phase": "delivered"}
    lost = attempt(review, "uncertain")
    assert delivery.compare(review, lost, read) == "READBACK_REQUIRED"
    read.update(search_complete=True, matching_sent_ids=[sent["id"]])
    assert delivery.compare(review, lost, read) == "DELIVERY_MATCHED"
    assert delivery.compare(review, lost, {**read, "matching_sent_ids": [sent["id"], "another"]}) == "READBACK_REQUIRED"
    assert delivery.compare(review, attempt(review, "attempted", sent_id="different-id"), read) == "READBACK_REQUIRED"
    sent["raw"] = base64.urlsafe_b64encode(raw.replace(b"copy@example.invalid", b"other@example.invalid")).decode()
    assert delivery.compare(review, lost, read) == "READBACK_REQUIRED"


@pytest.mark.parametrize("field", ["team", "actor", "channel", "thread_ts", "text", "name", "title", "bytes"])
def test_changed_slack_message_file_or_destination_needs_fresh_review(field):
    review = slack()
    read = {**copy.deepcopy(review), "phase": "staged"}
    record = read if field in read else read["files"][0]
    if field == "bytes":
        data = base64.b64decode(record["content_base64"]) + b"."
        record.update(size=len(data), sha256=hashlib.sha256(data).hexdigest(), content_base64=base64.b64encode(data).decode())
    else:
        record[field] += "-other"
    assert delivery.compare(review, attempt(review), read) == "FRESH_REVIEW_REQUIRED"


def test_slack_requires_an_actual_share_bound_to_the_allocated_file():
    review = slack()
    read = {**copy.deepcopy(review), "phase": "delivered", "ts": "10.9"}
    read["files"][0]["id"] = "F-read"
    known = attempt(review, "attempted", allocated_file_ids=["F-read"], ts="10.9")
    assert delivery.compare(review, known, read) == "DELIVERY_MATCHED"
    assert delivery.compare(review, {**known, "allocated_file_ids": ["F-other"]}, read) == "READBACK_REQUIRED"
    lost = attempt(review, "uncertain", allocated_file_ids=["F-read"])
    assert delivery.compare(review, lost, read) == "READBACK_REQUIRED"
    assert delivery.compare(review, lost, {**read, "search_complete": True, "matching_post_ids": ["10.9"]}) == "DELIVERY_MATCHED"
    assert delivery.compare(review, known, {**read, "channel": "different"}) == "READBACK_REQUIRED"


def test_a_slack_file_hash_supplied_without_the_matching_bytes_cannot_confirm_anything():
    review = slack()
    read = {**copy.deepcopy(review), "phase": "staged"}
    read["files"][0]["content_base64"] = "YQ=="
    with pytest.raises(ValueError, match="file bytes"):
        delivery.compare(review, attempt(review), read)


def test_cli_returns_only_the_evidence_status_and_refuses_incomplete_records(tmp_path, capsys):
    review = slack()
    files = [tmp_path / n for n in ("review.json", "attempt.json", "read.json")]
    for path, obj in zip(files, (review, attempt(review), {**review, "phase": "staged"})):
        path.write_text(json.dumps(obj), encoding="utf-8")
    assert delivery.main([str(files[0]), "--fingerprint"]) == 0
    assert capsys.readouterr().out.strip() == delivery.fingerprint(review)
    assert delivery.main([str(p) for p in files]) == 0
    assert capsys.readouterr().out.strip() == "STAGED_MATCH"
    files[2].write_text('{"phase":"delivered","phase":"staged"}', encoding="utf-8")
    assert delivery.main([str(p) for p in files]) == 1
    assert capsys.readouterr().out.strip() == "EVIDENCE_INCOMPLETE"


def _explain(tmp_path, capsys, review, receipt, observed):
    paths = [tmp_path / name for name in ("review.json", "attempt.json", "provider.json")]
    for path, data in zip(paths, (review, receipt, observed)):
        path.write_text(json.dumps(data), encoding="utf-8")
    code = delivery.main(["--explain", *map(str, paths)])
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, json.loads(captured.out)


def test_explanation_of_a_changed_draft_names_the_revision_and_bytes_without_disclosing_either(tmp_path, capsys):
    review = gmail()
    read = dict(copy.deepcopy(review), phase="staged")
    read["draft"]["message"].update(id="private-edited-revision", raw=base64.urlsafe_b64encode(b"private edit").decode())
    assert _explain(tmp_path, capsys, review, attempt(review), read) == (
        1, {"status": "FRESH_REVIEW_REQUIRED", "reasons": ["draft_revision", "message_bytes"]})


def test_slack_explanation_separates_a_changed_audience_from_a_changed_file(tmp_path, capsys):
    review = slack()
    read = dict(copy.deepcopy(review), phase="staged", channel="private-other-room")
    read["files"][0]["name"] = "private-other-file"
    assert _explain(tmp_path, capsys, review, attempt(review), read) == (
        1, {"status": "FRESH_REVIEW_REQUIRED", "reasons": ["channel", "files"]})


def test_explanation_after_a_send_keeps_an_uncertain_delivery_open(tmp_path, capsys):
    review = slack()
    read = dict(copy.deepcopy(review), phase="delivered", ts="12.1")
    read["files"][0]["id"] = "file-id"
    receipt = attempt(review, "uncertain", allocated_file_ids=["file-id"])
    assert _explain(tmp_path, capsys, review, receipt, read) == (
        1, {"status": "READBACK_REQUIRED", "reasons": ["post_readback"]})
    read.update(search_complete=True, matching_post_ids=["12.1"])
    assert _explain(tmp_path, capsys, review, receipt, read) == (
        0, {"status": "DELIVERY_MATCHED", "reasons": []})


def test_missing_capture_prints_no_private_exception_or_file_contents(tmp_path, capsys):
    review = slack()
    read = dict(copy.deepcopy(review), phase="staged")
    read["files"][0]["content_base64"] = "private-invalid-capture"
    assert _explain(tmp_path, capsys, review, attempt(review), read) == (
        1, {"status": "EVIDENCE_INCOMPLETE", "reasons": ["incomplete_capture"]})


def _stage(tmp_path, capsys, review, *options):
    source = tmp_path / "capture.json"
    source.write_text(json.dumps(review), encoding="utf-8")
    code = delivery.main([str(source), "--fingerprint", *options])
    output = capsys.readouterr()
    assert output.err == ""
    return code, json.loads(output.out) if "--explain" in options else output.out.strip()


@pytest.mark.parametrize("headers,route", [
    ("Message-ID: <one@example.invalid>\r\n", "unique_original_message_id_in_sent"),
    ("", "acknowledged_sent_id_required"),
    ("Message-ID: <one@example.invalid>\r\nMessage-ID: <two@example.invalid>\r\n", "acknowledged_sent_id_required"),
    ("Message-ID: not-an-id\r\n", "acknowledged_sent_id_required"),
])
def test_gmail_review_identifies_which_readback_the_original_draft_supports(tmp_path, capsys, headers, route):
    review = gmail()
    wire = ("Bcc: copy@example.invalid\r\n" + headers + "\r\nA personal message.").encode()
    review["draft"]["message"]["raw"] = base64.urlsafe_b64encode(wire).decode()
    expected = delivery.fingerprint(review)
    assert _stage(tmp_path, capsys, review) == (0, expected)
    assert _stage(tmp_path, capsys, review, "--explain") == (
        0, {"status": "REVIEW_CAPTURED", "review_sha256": expected, "readback": route})


def test_slack_review_checks_the_file_before_the_sender_requests_approval(tmp_path, capsys):
    review = slack()
    expected = delivery.fingerprint(review)
    assert _stage(tmp_path, capsys, review, "--explain") == (
        0, {"status": "REVIEW_CAPTURED", "review_sha256": expected, "readback": "allocated_files_in_conversation"})
    review["text"] += " Read the last page."
    assert _stage(tmp_path, capsys, review) == (0, delivery.fingerprint(review))
    assert delivery.fingerprint(review) != expected


def _incomplete_review(tmp_path, capsys, review):
    assert _stage(tmp_path, capsys, review) == (1, "EVIDENCE_INCOMPLETE")
    assert _stage(tmp_path, capsys, review, "--explain") == (
        1, {"status": "EVIDENCE_INCOMPLETE", "reasons": ["incomplete_capture"]})


@pytest.mark.parametrize("make,field,value", [
    (gmail, ("account",), None),
    (gmail, ("draft", "message", "raw"), None),
    (gmail, ("draft", "message", "raw"), base64.urlsafe_b64encode(b"Subject: Route\r\n\r\nContent").decode()),
    (gmail, ("draft", "message", "raw"), "invalid encoding"),
    (gmail, ("other_recipient",), "another@example.invalid"),
    (slack, ("files", 0, "content_base64"), base64.b64encode(b"other content").decode()),
    (slack, ("files", 0, "size"), True),
    (slack, ("blocks",), [{"type": "divider"}]),
    (slack, ("service",), "other"),
])
def test_incomplete_review_yields_no_receipt_or_private_details(tmp_path, capsys, make, field, value):
    review = make()
    target = review
    for key in field[:-1]:
        target = target[key]
    if value is None:
        del target[field[-1]]
    else:
        target[field[-1]] = value
    _incomplete_review(tmp_path, capsys, review)


@pytest.mark.parametrize("second", [{}, {"id": "file-one"}])
def test_preallocated_files_need_a_distinct_id_for_every_file(tmp_path, capsys, second):
    review = slack()
    another = dict(review["files"][0], **second)
    review["files"][0]["id"] = "file-one"
    review["files"].append(another)
    _incomplete_review(tmp_path, capsys, review)
    review["files"][1]["id"] = "file-two"
    assert _stage(tmp_path, capsys, review) == (0, delivery.fingerprint(review))


def test_invalid_original_mail_id_cannot_identify_a_sent_copy_without_a_receipt():
    review = gmail()
    original = review["draft"]["message"]
    raw = base64.urlsafe_b64decode(original["raw"]).replace(b"<single-route@example.invalid>", b"invalid-id")
    original["raw"] = base64.urlsafe_b64encode(raw).decode()
    sent = dict(original, id="sent-copy", labelIds=["SENT"])
    read = dict(service="gmail", account=review["account"], phase="delivered", message=sent,
                matching_sent_ids=["sent-copy"], search_complete=True)
    assert delivery.compare(review, attempt(review, "uncertain"), read) == "READBACK_REQUIRED"
    assert delivery.compare(review, attempt(review, "attempted", sent_id="sent-copy"), read) == "DELIVERY_MATCHED"
