"""Read authenticated Gmail API exchanges captured by the sender. This module makes no requests.

Each exchange has method (Gmail discovery ID), params (all effective parameters), status,
principal (the transport's stable non-secret account reference) and response (original JSON).
The collector retains their order and full responses. JSON alone cannot authenticate a caller.
"""

import re
import sys
from email import policy
from email.parser import BytesHeaderParser

sys.dont_write_bytecode = True  # Keep the installed plugin's file inventory intact.
from verify_delivery import _raw, _text


def _read(exchange, method, principal, account):
    if (exchange["method"] != "gmail.users." + method or exchange["status"] != 200
            or exchange["principal"] != principal or not isinstance(exchange["response"], dict)
            or not isinstance(exchange["params"], dict)):
        raise ValueError("unexpected Gmail read")
    params = exchange["params"].copy()
    if params.pop("userId") not in ("me", account):
        raise ValueError("Gmail mailbox changed")
    return params, exchange["response"]


def _get(exchange, method, principal, account, params):
    actual, response = _read(exchange, method, principal, account)
    if actual != params:
        # A fields projection can hide information such as the end of a page.
        raise ValueError("unexpected Gmail read parameters")
    if "id" in params and response.get("id") != params["id"]:
        raise ValueError("Gmail resource ID changed")
    return response


def _message_ids(message):
    mail = BytesHeaderParser(policy=policy.default).parsebytes(_raw(message))
    identifiers = mail.get_all("Message-ID", [])
    if any(identifier.defects for identifier in identifiers):
        raise ValueError("malformed Gmail Message-ID header")
    return [str(value) for value in identifiers]


def _page_members(pages, principal, account, message_id):
    if not isinstance(pages, list) or not pages:
        raise ValueError("Gmail search has no pages")
    first_query = pages[0]["params"].get("q", "")
    # A full Sent listing also covers Message-IDs outside this common query syntax.
    if first_query and (not re.fullmatch(r"<[A-Za-z0-9._+@=-]+>", message_id)
                        or first_query not in ("rfc822msgid:" + message_id, "rfc822msgid:" + message_id[1:-1])):
        raise ValueError("Gmail search does not cover the reviewed Message-ID")
    members, seen_tokens = {}, set()
    token = ""
    for page in pages:
        params, response = _read(page, "messages.list", principal, account)
        limit = params.pop("maxResults", 100)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("Gmail page size")
        if (token is None or params.pop("pageToken", "") != token or params.pop("q", "") != first_query
                or params.pop("includeSpamTrash", None) is not True or params != {"labelIds": ["SENT"]}):
            raise ValueError("Gmail page does not continue the same complete Sent search")
        rows = response.get("messages", [])
        if not isinstance(rows, list):
            raise ValueError("Gmail page messages")
        for stub in rows:
            message = _text(stub, "id")
            if message in members:
                raise ValueError("repeated Gmail message in page sequence")
            members[message] = _text(stub, "threadId")
        token = response.get("nextPageToken", "")
        if not isinstance(token, str) or token in seen_tokens:
            raise ValueError("invalid or repeated Gmail page token")
        if token:
            seen_tokens.add(token)
        else:
            token = None
    if token is not None:
        raise ValueError("Gmail search ended before its last page")
    return members


def observe(review, attempt, capture):
    """Return the existing verifier's observation, preserving raw mail and refusing incomplete evidence.

    Capture profile plus draft before dispatch, or profile plus message for an acknowledged send.
    Without a sent_id, capture profile, pages, messages and profile_after in that order. List all
    pages with labelIds=["SENT"], includeSpamTrash=true, and optional exact rfc822msgid query.
    Read every listed message as raw, then confirm the mailbox history did not change.
    """
    profile = capture["profile"]
    account = _text(profile["response"], "emailAddress")
    principal = _text(profile, "principal")
    before = _get(profile, "getProfile", principal, account, {})
    observation = {"service": "gmail", "account": account}
    phase = attempt.get("phase")
    if phase == "before-dispatch":
        wanted = _text(review["draft"], "id")
        draft = _get(capture["draft"], "drafts.get", principal, account, {"id": wanted, "format": "raw"})
        return dict(observation, phase="staged", draft=draft)
    if phase not in ("attempted", "uncertain"):
        return dict(observation, phase="unconfirmed")
    if "sent_id" in attempt and attempt["sent_id"] is not None:
        receipt = _text(attempt, "sent_id")
        message = _get(capture["message"], "messages.get", principal, account, {"id": receipt, "format": "raw"})
        return dict(observation, phase="delivered", message=message)

    reviewed_ids = _message_ids(review["draft"]["message"])
    if len(reviewed_ids) != 1 or not reviewed_ids[0]:
        return dict(observation, phase="unconfirmed")
    wanted = reviewed_ids[0]
    members = _page_members(capture["pages"], principal, account, wanted)
    matches = []
    if not isinstance(capture["messages"], list):
        raise ValueError("Gmail message reads")
    for exchange in capture["messages"]:
        msgid = _text(exchange["params"], "id")
        message = _get(exchange, "messages.get", principal, account, {"id": msgid, "format": "raw"})
        if members.pop(msgid, None) != _text(message, "threadId"):
            raise ValueError("Gmail read is outside the listed messages or its thread changed")
        labels = message["labelIds"]
        if (not isinstance(labels, list) or not all(isinstance(label, str) for label in labels)
                or "SENT" not in labels or "DRAFT" in labels):
            raise ValueError("Gmail Sent labels changed")
        identifiers = _message_ids(message)
        if wanted in identifiers:
            if identifiers != [wanted]:
                raise ValueError("ambiguous Gmail Message-ID headers")
            matches.append(message)
    after = _get(capture["profile_after"], "getProfile", principal, account, {})
    history = _text(before, "historyId")
    if (members or not re.fullmatch("[0-9]+", history)
            or after.get("historyId") != history or after.get("emailAddress") != account):
        raise ValueError("incomplete Gmail reads or mailbox changed during search")
    observation.update(search_complete=True, matching_sent_ids=[m["id"] for m in matches])
    if len(matches) != 1:
        return dict(observation, phase="unconfirmed")
    return dict(observation, phase="delivered", message=matches[0])
