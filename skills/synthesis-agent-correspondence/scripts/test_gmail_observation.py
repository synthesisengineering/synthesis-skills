"""Gmail API-shaped responses from a single synthetic mailbox, through the delivery verifier."""

import base64
import copy
import json
import subprocess
import sys
from email.message import EmailMessage
from pathlib import Path

import pytest

from gmail_observation import observe
from verify_delivery import compare, fingerprint


ACCOUNT = "author@example.invalid"
RFC_ID = "<original@example.invalid>"


def exchange(method, response, **params):
    return {"method": "gmail.users." + method, "params": {"userId": "me", **params},
            "principal": "fixture-account", "status": 200, "response": response}


def message(identifier, label="SENT", rfc_id=RFC_ID, thread="thread-1"):
    email = EmailMessage()
    email["From"], email["To"], email["Subject"] = ACCOUNT, "reader@example.invalid", "Walking route"
    if rfc_id:
        email["Message-ID"] = rfc_id
    email.set_content("The route turns west.")
    email.add_alternative('<p>Start here.</p><img src="cid:map" alt="Turn west"><p>End.</p>', subtype="html")
    email.get_payload()[-1].add_related(b"synthetic image", maintype="image", subtype="png", cid="<map>")
    # Repeated independently created fixtures need identical MIME boundaries.
    email.set_boundary("fixture-alternatives")
    email.get_payload()[-1].set_boundary("fixture-related")
    return {"id": identifier, "threadId": thread, "labelIds": [label],
            "raw": base64.urlsafe_b64encode(email.as_bytes()).decode().rstrip("=")}


def profile():
    return exchange("getProfile", {"emailAddress": ACCOUNT, "historyId": "210", "messagesTotal": 5})


def draft_case(rfc_id=RFC_ID):
    draft = {"id": "stable-draft", "message": message("revision-1", "DRAFT", rfc_id)}
    review = {"service": "gmail", "account": ACCOUNT, "draft": draft}
    attempt = {"phase": "before-dispatch", "review_sha256": fingerprint(review)}
    capture = {"profile": profile(), "draft": exchange("drafts.get", copy.deepcopy(draft), id=draft["id"], format="raw")}
    return review, attempt, capture


def message_get(msg):
    return exchange("messages.get", msg, id=msg["id"], format="raw")


def search_case(rows):
    review, attempt, _ = draft_case()
    attempt["phase"] = "uncertain"
    pages = []
    for i, row in enumerate(rows):
        params = {"q": "rfc822msgid:" + RFC_ID, "includeSpamTrash": True, "labelIds": ["SENT"], "maxResults": 1}
        if i:
            params["pageToken"] = "page-" + str(i)
        response = {"resultSizeEstimate": 500, "messages": [{"id": row["id"], "threadId": row["threadId"]}]}
        if i + 1 < len(rows):
            response["nextPageToken"] = "page-" + str(i + 1)
        pages.append(exchange("messages.list", response, **params))
    return review, attempt, {"profile": profile(), "pages": pages, "messages": [message_get(row) for row in rows],
                              "profile_after": profile()}


def outcome(review, attempt, capture):
    return compare(review, attempt, observe(review, attempt, capture))


def test_saved_draft_uses_provider_mailbox_stable_id_revision_and_untouched_raw_mime():
    review, attempt, capture = draft_case()
    obs = observe(review, attempt, capture)
    assert obs["draft"]["message"]["raw"] == review["draft"]["message"]["raw"]
    assert compare(review, attempt, obs) == "STAGED_MATCH"
    capture["draft"]["response"]["message"]["id"] = "replacement-revision"
    assert outcome(review, attempt, capture) == "FRESH_REVIEW_REQUIRED"
    capture["draft"]["response"]["message"]["id"] = "revision-1"
    capture["draft"]["response"]["message"]["raw"] = message("revision-1", "DRAFT", "<different@example.invalid>")["raw"]
    assert outcome(review, attempt, capture) == "FRESH_REVIEW_REQUIRED"


def test_a_draft_still_in_the_mailbox_cannot_establish_that_the_sender_stopped_before_dispatch():
    review, attempt, capture = draft_case()
    for phase in ("uncertain", "attempted"):
        with pytest.raises(KeyError):
            observe(review, {**attempt, "phase": phase}, capture)
    assert outcome(review, {**attempt, "phase": "unknown"}, capture) == "READBACK_REQUIRED"


def test_other_account_or_other_credential_cannot_confirm_the_reviewed_draft():
    review, attempt, capture = draft_case()
    capture["profile"]["response"]["emailAddress"] = "different-account@example.invalid"
    assert outcome(review, attempt, capture) == "FRESH_REVIEW_REQUIRED"
    capture["draft"]["principal"] = "other-token-owner"
    with pytest.raises(ValueError):
        observe(review, attempt, capture)


def test_acknowledged_send_can_have_a_provider_generated_message_id_and_date():
    review, attempt, _ = draft_case(rfc_id=None)
    attempt.update(phase="attempted", sent_id="actual-sent-id")
    read = message("actual-sent-id", rfc_id=None)
    wire = base64.urlsafe_b64decode(read["raw"] + "===")
    read["raw"] = base64.urlsafe_b64encode(b"Message-ID: <generated@example.invalid>\nDate: Tue, 1 Dec 2026 15:00:00 +0000\n" + wire).decode()
    capture = {"profile": profile(), "message": message_get(read)}
    assert outcome(review, attempt, capture) == "DELIVERY_MATCHED"
    capture["message"]["response"]["id"] = "different-sent-id"
    with pytest.raises(ValueError):
        observe(review, attempt, capture)


def test_complete_pages_and_all_raw_gets_produce_the_unique_match_even_with_a_different_estimate():
    rows = [message("other", rfc_id="<other@example.invalid>"), message("wanted")]
    review, attempt, capture = search_case(rows)
    capture["messages"].reverse()
    observed = observe(review, attempt, capture)
    assert observed["matching_sent_ids"] == ["wanted"] and observed["search_complete"]
    assert compare(review, attempt, observed) == "DELIVERY_MATCHED"
    # A complete, unfiltered Sent walk covers the same search as well.
    for page in capture["pages"]:
        del page["params"]["q"]
    assert outcome(review, attempt, capture) == "DELIVERY_MATCHED"


def test_duplicate_message_id_in_another_thread_is_ambiguous_without_a_receipt():
    review, attempt, capture = search_case([message("m1"), message("m2", thread="thread-2")])
    observation = observe(review, attempt, capture)
    assert observation["matching_sent_ids"] == ["m1", "m2"]
    assert compare(review, attempt, observation) == "READBACK_REQUIRED"


def test_a_complete_empty_or_different_result_never_confirms_delivery_or_retry():
    review, attempt, capture = search_case([message("irrelevant", rfc_id="<other@example.invalid>")])
    assert outcome(review, attempt, capture) == "READBACK_REQUIRED"
    capture["pages"][0]["response"] = {"resultSizeEstimate": 0}
    capture["messages"] = []
    assert outcome(review, attempt, capture) == "READBACK_REQUIRED"
    no_identifier, attempt, _ = draft_case(rfc_id=None)
    attempt["phase"] = "uncertain"
    assert outcome(no_identifier, attempt, {"profile": profile()}) == "READBACK_REQUIRED"


def test_unique_message_id_without_the_approved_mime_content_remains_unconfirmed():
    review, attempt, capture = search_case([message("same-id")])
    obj = capture["messages"][0]["response"]
    wire = base64.urlsafe_b64decode(obj["raw"] + "===")
    obj["raw"] = base64.urlsafe_b64encode(wire.replace(b"The route turns west", b"The route turns east")).decode()
    assert outcome(review, attempt, capture) == "READBACK_REQUIRED"


@pytest.mark.parametrize("change", [
    lambda c: c["pages"].pop(),
    lambda c: c["messages"].pop(),
    lambda c: c["pages"][1]["params"].update(pageToken="incorrect"),
    lambda c: c["pages"][1]["response"].update(nextPageToken="page-1"),
    lambda c: c["pages"][0]["response"].pop("nextPageToken"),
    lambda c: c["pages"][0]["params"].update(fields="messages(id,threadId)"),
    lambda c: c["pages"][1]["params"].update(q="from:someone@example.invalid"),
    lambda c: c["pages"][0]["params"].update(q="rfc822msgid:<different@example.invalid>"),
    lambda c: c["pages"][0]["params"].update(labelIds=["SENT", "STARRED"]),
    lambda c: c["pages"][0]["params"].update(includeSpamTrash=False),
    lambda c: c["pages"][1].update(status=429),
    lambda c: c["messages"][0].update(method="gmail.users.drafts.get"),
    lambda c: c["messages"][1]["params"].update(format="metadata"),
    lambda c: c["messages"][1]["params"].update(userId="unexpected@example.invalid"),
    lambda c: c["messages"][0]["response"].update(threadId="elsewhere"),
    lambda c: c["messages"][0]["response"].update(labelIds=["DRAFT"]),
    lambda c: c["messages"].append(c["messages"][0]),
    lambda c: c["pages"][1]["response"]["messages"][0].update(id="first"),
    lambda c: c["profile_after"]["response"].update(historyId="211"),
    lambda c: c["profile_after"]["response"].update(emailAddress="other@example.invalid"),
    lambda c: c["profile_after"].update(principal="someone-else"),
])
def test_incomplete_or_unrelated_captures_cannot_close_a_send(change):
    review, attempt, capture = search_case([message("first"), message("second", rfc_id="<other@example.invalid>")])
    change(capture)
    with pytest.raises(ValueError):
        observe(review, attempt, capture)


def test_provider_readback_cli_consumes_real_response_shapes_and_only_prints_a_status(tmp_path):
    review, attempt, capture = search_case([message("matched")])
    files = [tmp_path / name for name in ("review.json", "attempt.json", "observations.json")]
    for p, data in zip(files, [review, attempt, capture]):
        p.write_text(json.dumps(data), encoding="utf-8")
    command = [sys.executable, str(Path(__file__).with_name("verify_delivery.py")), "--provider-readback", *map(str, files)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert (result.returncode, result.stdout.strip(), result.stderr) == (0, "DELIVERY_MATCHED", "")
    del capture["profile_after"]
    files[-1].write_text(json.dumps(capture), encoding="utf-8")
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert (result.returncode, result.stdout.strip(), result.stderr) == (1, "EVIDENCE_INCOMPLETE", "")
    review, attempt, capture = draft_case()
    capture["draft"]["response"]["message"]["id"] = "unpublished-revision"
    for path, data in zip(files, (review, attempt, capture)):
        path.write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run([*command, "--explain"], capture_output=True, text=True, check=False)
    assert (result.returncode, json.loads(result.stdout), result.stderr) == (
        1, {"status": "FRESH_REVIEW_REQUIRED", "reasons": ["draft_revision"]}, "")
