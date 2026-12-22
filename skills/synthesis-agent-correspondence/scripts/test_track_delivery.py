"""The sender's durable workflow with invented Gmail and Slack captures. No provider or guard calls."""
import base64
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import test_gmail_observation as gmail
import test_slack_observation as slack
import verify_delivery as verify
from synthesis.recipient_review import Draft


SCRIPT = Path(__file__).with_name("track_delivery.py")
EMAIL = "reader@example.invalid"
HTML = '<p>Start here.</p><img src="cid:map" alt="Turn west"><p>End.</p>\n'


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def passage(current):
    return current["body"].split("<")[0].strip() or "Start here."


def introduced(current):
    """The sender's statement of the opening's words, for whichever body the case now holds."""
    opening = {key: [passage(current)] for key in ("introduces", "benefit", "trigger", "recipient")}
    return dict(current, introduction={**opening, "names": {}})


def readings(current):
    draft = Draft(current)
    evidence = {}
    for person in current["recipients"]:
        view = draft.reader_view(person)
        reading = {key: {"answer": "A route update.", "quote": passage(current)} for key in view["questions"]}
        reading["action"] = {"answer": "No reply needed.", "quote": None}
        if "names" in reading:
            reading.update(names={"answer": "No name is new.", "defined": {}}, example={"answer": "None.", "quote": None})
        evidence[person] = {"view_sha256": view["view_sha256"], "verdict": "ready", "reading": reading}
    return {"draft_sha256": draft.digest, "readings": evidence}


class Operation:
    def __init__(self, root, service, *, original_id=gmail.RFC_ID):
        self.root = root
        self.env = {"HOME": str(root), "SYNTHESIS_HOME": str(root / "runtime"), "PATH": os.environ["PATH"]}
        if service == "gmail":
            self.review, _, self.stage = gmail.draft_case(original_id)
            self.delivery = gmail.search_case([gmail.message("delivered")])[2]
            self.current = [{"body": body, "recipients": {EMAIL: []}, "subject": "Walking route",
                             "channel": "gmail", "thread": "thread-1", "account": gmail.ACCOUNT}
                            for body in ("The route turns west.\n", HTML)]
            self.ack = {"sent_id": "delivered"}
        else:
            self.review, _, self.stage = slack.staged_upload()
            self.delivery = slack.fixture(slack.PARENT)[2]
            self.delivery["allocations"][0].pop("upload_url")
            self.current = [{"body": self.review["text"], "recipients": {slack.ROOM: []},
                             "attachment_names": ["route.pdf"], "channel": slack.ROOM, "thread": slack.PARENT,
                             "account": slack.TEAM + "/" + slack.USER}]
            self.ack = {"ts": slack.POST}
        self.ack["review_sha256"] = verify.fingerprint(self.review)
        self.review_path = save(root / "review.json", self.review)
        self.stage_path = save(root / "stage.json", self.stage)
        self.readings = []
        self.files = []
        self.write_views()

    def write_views(self):
        self.readings.clear()
        self.files.clear()
        for i, current in enumerate(map(introduced, self.current)):
            self.readings.append((save(self.root / f"body{i}.json", current),
                                  save(self.root / f"readings{i}.json", readings(current))))
            filed = self.root / f"filed{i}.txt"
            filed.write_bytes(current["body"].encode())
            self.files.append(filed)

    def command(self, action, capture=None):
        command = [sys.executable, "-B", str(SCRIPT), action, str(self.review_path)]
        if capture is not None:
            command.append(str(save(self.root / "reply.json", capture)))
        elif action in ("check", "attempt"):
            command.append(str(self.stage_path))
        if action in ("start", "check", "attempt"):
            for current, evidence in self.readings:
                command.extend(["--reader", str(current), str(evidence)])
            for filed in self.files:
                command.extend(["--filed-body", str(filed)])
        return command

    def expect(self, action, status, capture=None):
        result = subprocess.run(self.command(action, capture), cwd=self.root, env=self.env,
                                text=True, capture_output=True, timeout=15)
        assert result.stderr == ""
        report = json.loads(result.stdout)
        assert set(report) == {"status", "reasons"} and report["status"] == status
        assert all(label.isidentifier() for label in report["reasons"])
        ok = status in {"BEFORE_DISPATCH", "STAGED_MATCH", "ATTEMPT_RECORDED", "RECEIPT_RECORDED", "DELIVERY_MATCHED"}
        assert result.returncode == (0 if ok else 1)
        return report["reasons"]


@pytest.fixture(params=["gmail", "slack"])
def operation(request, tmp_path):
    return Operation(tmp_path, request.param)


def test_read_failure_before_dispatch_and_a_lost_reply_after_it(operation):
    op = operation
    original = op.review_path.read_bytes()
    op.expect("attempt", "EVIDENCE_INCOMPLETE")  # absent store is never a pre-dispatch receipt
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("check", "EVIDENCE_INCOMPLETE", {})
    op.expect("status", "BEFORE_DISPATCH")
    op.expect("check", "STAGED_MATCH")
    op.expect("readback", "READBACK_REQUIRED", op.delivery)
    op.expect("attempt", "ATTEMPT_RECORDED")
    op.expect("status", "READBACK_REQUIRED")
    for action in ("start", "check", "attempt"):
        op.expect(action, "READBACK_REQUIRED")
    op.expect("readback", "EVIDENCE_INCOMPLETE" if op.review["service"] == "gmail" else "READBACK_REQUIRED", op.stage)
    op.expect("readback", "DELIVERY_MATCHED", op.delivery)
    op.expect("status", "DELIVERY_MATCHED")
    op.expect("attempt", "ALREADY_DELIVERED")
    assert op.review_path.read_bytes() == original
    stored = (op.root / ".delivery" / "attempts.sqlite3").read_bytes()
    for private in (gmail.ACCOUNT, EMAIL, "The route turns west.", "Here is the route.", "route.pdf",
                    "private-download", "upload_url", op.current[0]["body"], HTML):
        assert private.encode() not in stored
    assert not (op.root / "runtime").exists()


def test_only_one_sender_enters_dispatch_even_if_both_finished_the_read(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("check", "STAGED_MATCH")
    jobs = [subprocess.Popen(op.command("attempt"), cwd=op.root, env=op.env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
    outputs = [job.communicate(timeout=15) for job in jobs]
    assert sorted((job.returncode, json.loads(out)["status"], err) for job, (out, err) in zip(jobs, outputs)) == [
        (0, "ATTEMPT_RECORDED", ""), (1, "READBACK_REQUIRED", "")]
    op.review_path = save(op.root / "copy.json", op.review)
    op.expect("start", "READBACK_REQUIRED")
    op.expect("attempt", "READBACK_REQUIRED")


def test_acknowledgment_is_bound_to_the_exact_review_and_still_requires_readback(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("ack", "READBACK_REQUIRED", op.ack)
    op.expect("attempt", "ATTEMPT_RECORDED")
    op.expect("ack", "READBACK_REQUIRED", dict(op.ack, review_sha256="0" * 64))
    op.expect("ack", "RECEIPT_RECORDED", op.ack)
    op.expect("status", "READBACK_REQUIRED")
    if op.review["service"] == "gmail":
        other = dict(op.ack, sent_id="other")
        op.delivery = {"profile": gmail.profile(), "message": gmail.message_get(gmail.message("delivered"))}
        wrong = {"profile": gmail.profile(), "message": gmail.message_get(gmail.message("other"))}
        op.expect("readback", "EVIDENCE_INCOMPLETE", wrong)
    else:
        other = dict(op.ack, ts="1111.1")
        wrong = copy.deepcopy(op.delivery)
        wrong["pages"][0]["response"]["messages"][-1]["ts"] = other["ts"]
        op.expect("readback", "READBACK_REQUIRED", wrong)
    op.expect("ack", "READBACK_REQUIRED", other)
    op.expect("readback", "DELIVERY_MATCHED", op.delivery)


def test_missing_original_id_needs_the_gmail_acknowledgment(tmp_path):
    op = Operation(tmp_path, "gmail", original_id=None)
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("attempt", "ATTEMPT_RECORDED")
    result = {"profile": gmail.profile(), "message": gmail.message_get(gmail.message("delivered", rfc_id=None))}
    op.expect("readback", "READBACK_REQUIRED", result)
    op.expect("ack", "RECEIPT_RECORDED", op.ack)
    op.expect("readback", "DELIVERY_MATCHED", result)


def test_ambiguous_or_changed_delivery_cannot_close_or_rearm(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("attempt", "ATTEMPT_RECORDED")
    changed = copy.deepcopy(op.delivery)
    if op.review["service"] == "gmail":
        duplicate = gmail.search_case([gmail.message("delivered"), gmail.message("other")])[2]
        edited = changed["messages"][0]["response"]
        edit_mime(edited, b"west.", b"east.")
    else:
        duplicate = copy.deepcopy(op.delivery)
        posts = duplicate["pages"][0]["response"]["messages"]
        posts.append(dict(posts[-1], ts="1726060003.000012"))
        changed["files"][0]["download"]["content_base64"] = base64.b64encode(slack.DATA[:-1] + b"x").decode()
    op.expect("readback", "READBACK_REQUIRED", duplicate)
    op.expect("readback", "READBACK_REQUIRED", changed)
    op.expect("attempt", "READBACK_REQUIRED")
    op.expect("readback", "DELIVERY_MATCHED", op.delivery)


def edit_mime(row, original, changed):
    wire = base64.urlsafe_b64decode(row["raw"] + "===")
    assert original in wire
    row["raw"] = base64.urlsafe_b64encode(wire.replace(original, changed)).decode()


def test_gmail_pre_dispatch_check_binds_account_recipients_revision_and_both_body_parts(tmp_path):
    op = Operation(tmp_path, "gmail")
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("check", "STAGED_MATCH")
    for before, after in [(b"reader@", b"unexpected@"), (b"west.", b"east."),
                          (b"<p>Start here.</p><img", b"<img"), (b"c3ludGhldGlj", b"Y2hhbmdlZCAg")]:
        changed = copy.deepcopy(op.stage)
        edit_mime(changed["draft"]["response"]["message"], before, after)
        assert op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed) == ["message_bytes"]
    changed = copy.deepcopy(op.stage)
    changed["draft"]["response"]["message"]["id"] = "revision-2"
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed) == ["draft_revision"]
    changed["profile"]["response"]["emailAddress"] = "another@example.invalid"
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed) == ["account"]
    op.expect("status", "BEFORE_DISPATCH")


def test_slack_expired_upload_and_replacement_slot_do_not_pass_a_prior_check(tmp_path):
    op = Operation(tmp_path, "slack")
    op.expect("start", "BEFORE_DISPATCH")
    expired = copy.deepcopy(op.stage)
    expired["upload"]["status"] = 401
    op.expect("check", "EVIDENCE_INCOMPLETE", expired)
    op.expect("check", "STAGED_MATCH")
    for key in ("initial_comment", "channel_id", "thread_ts", "title"):
        changed = copy.deepcopy(op.stage)
        changed["prepared_completion"][key] += "x"
        op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed)
    changed = copy.deepcopy(op.stage)
    changed["upload"]["content_base64"] = base64.b64encode(slack.DATA[:-1] + b"x").decode()
    op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed)
    changed = copy.deepcopy(op.stage)
    changed["allocation"]["response"]["file_id"] = changed["prepared_completion"]["file_id"] = "FOTHER"
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED", changed) == ["staging_identity"]
    op.expect("status", "BEFORE_DISPATCH")


def test_review_substitution_cannot_borrow_the_operation(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    changed = copy.deepcopy(op.review)
    if changed["service"] == "gmail":
        changed["draft"]["message"]["id"] = "different"
    else:
        changed["channel"] = "GDIFFERENT"
    save(op.review_path, changed)
    op.expect("start", "FRESH_REVIEW_REQUIRED")
    op.expect("attempt", "FRESH_REVIEW_REQUIRED")
    save(op.review_path, op.review)
    op.expect("attempt", "ATTEMPT_RECORDED")
    save(op.review_path, changed)
    op.expect("attempt", "READBACK_REQUIRED")


def test_sender_rechecks_the_actual_filed_copy_and_each_first_reading(operation):
    op = operation
    current, evidence = op.readings[-1]
    body = op.files[-1]
    result = subprocess.run([sys.executable, "-B", "-m", "synthesis", "sends", "checked-draft", str(current),
                             "--readings", str(evidence), "--filed-body", str(body)],
                            cwd=SCRIPT.resolve().parents[3], env=op.env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0 and json.loads(result.stdout)["filed_body_bytes"] == len(body.read_bytes())
    op.expect("start", "BEFORE_DISPATCH")
    body.write_bytes(body.read_bytes() + b"\n")
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED") == ["recipient_read"]
    op.write_views()
    stale = json.loads(evidence.read_bytes())
    del next(iter(stale["readings"].values()))["reading"]["introduces"]
    save(evidence, stale)
    op.expect("attempt", "FRESH_REVIEW_REQUIRED")
    op.write_views()  # a new reader's answer must rest on the words the sender says the opening gives
    elsewhere = json.loads(evidence.read_bytes())
    next(iter(elsewhere["readings"].values()))["reading"]["recipient"]["quote"] = "route"
    save(evidence, elsewhere)
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED") == ["recipient_read"]
    op.write_views()
    op.files.clear()
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED") == ["recipient_view_or_filing"]
    op.expect("status", "BEFORE_DISPATCH")


def test_even_fresh_readings_of_different_content_or_audience_cannot_cover_the_sender(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    original = op.current[-1]
    for field, value in [("recipients", {"unintended@example.invalid": []}), ("thread", "different"),
                         ("body", "A different route."), ("account", "other"), ("attachment_names", ["other.pdf"])]:
        op.current[-1] = dict(original, **{field: value})
        op.write_views()
        assert op.expect("attempt", "FRESH_REVIEW_REQUIRED") == ["recipient_read"]
    op.current[-1] = dict(original, recipients={next(iter(original["recipients"])): ["A new reply."]})
    op.write_views()
    assert op.expect("attempt", "FRESH_REVIEW_REQUIRED") == ["recipient_view_or_filing"]
    op.expect("status", "BEFORE_DISPATCH")


def test_hidden_copy_and_omitted_html_must_also_be_reviewed(tmp_path):
    op = Operation(tmp_path, "gmail")
    op.readings.pop()
    op.files.pop()
    op.expect("start", "FRESH_REVIEW_REQUIRED")
    op.write_views()
    edit_mime(op.review["draft"]["message"], b"To: reader@", b"Bcc: private@example.invalid\nTo: reader@")
    save(op.review_path, op.review)
    op.expect("start", "FRESH_REVIEW_REQUIRED")
    for draft in op.current:
        draft["recipients"]["private@example.invalid"] = []
    op.write_views()
    op.expect("start", "BEFORE_DISPATCH")


def test_missing_or_corrupt_store_and_repeated_keys_cannot_produce_a_dispatch(tmp_path):
    op = Operation(tmp_path, "slack")
    op.expect("start", "BEFORE_DISPATCH")
    op.stage_path.write_text('{"phase":"delivered","phase":"staged"}')
    op.expect("attempt", "EVIDENCE_INCOMPLETE")
    op.expect("status", "BEFORE_DISPATCH")
    save(op.stage_path, op.stage)
    db = tmp_path / ".delivery" / "attempts.sqlite3"
    db.rename(db.with_suffix(".backup"))
    op.expect("attempt", "EVIDENCE_INCOMPLETE")
    op.expect("start", "EVIDENCE_INCOMPLETE")
    db.write_bytes(b"unreadable store")
    op.expect("start", "EVIDENCE_INCOMPLETE")
    op.expect("attempt", "EVIDENCE_INCOMPLETE")
    assert db.read_bytes() == b"unreadable store"


def test_a_second_review_cannot_redispatch_the_same_provider_object(operation):
    op = operation
    op.expect("start", "BEFORE_DISPATCH")
    op.expect("attempt", "ATTEMPT_RECORDED")
    if op.review["service"] == "gmail":
        op.review["draft"]["message"]["id"] = "later-revision"
        op.stage["draft"]["response"]["message"]["id"] = "later-revision"
    else:
        op.review["files"][0]["id"] = slack.FILE
    op.review_path = save(op.root / "new-review.json", op.review)
    save(op.stage_path, op.stage)
    op.expect("start", "BEFORE_DISPATCH")
    assert op.expect("check", "READBACK_REQUIRED") == ["previous_attempt"]
    assert op.expect("attempt", "READBACK_REQUIRED") == ["previous_attempt"]
