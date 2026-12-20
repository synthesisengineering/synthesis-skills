"""Compare a private review, the sender's attempt record and a fresh provider read. No network or send authority."""

import argparse
import base64
import hashlib
import json
import re
import sys
from email import policy
from email.errors import HeaderParseError
from email.parser import BytesHeaderParser, BytesParser
from pathlib import Path

sys.dont_write_bytecode = True  # Reading provider evidence must leave the installed plugin intact.
SLACK_REVIEW_FIELDS = {"service", "team", "actor", "channel", "thread_ts", "text", "files"}

def _text(row, key, *, empty=False):
    value = row[key]
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise ValueError(key)
    return value


def _raw(message):
    raw = _text(message, "raw")
    # Gmail uses the URL-safe alphabet and can omit padding.
    if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", raw):
        raise ValueError("raw")
    return base64.b64decode(raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True)


def _draft_fields(row):
    message = row["message"]
    labels = message["labelIds"]
    if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels) or "DRAFT" not in labels or "SENT" in labels:
        raise ValueError("draft labels")
    return _text(row, "id"), _text(message, "id"), _text(message, "threadId"), sorted(labels)


def _draft(row):
    return (*_draft_fields(row), hashlib.sha256(_raw(row["message"])).digest())


def _file(row):
    if not isinstance(row, dict) or set(row) - {"name", "title", "sha256", "size", "content_base64", "id"}:
        raise ValueError("unrecognized file data")
    digest, size = _text(row, "sha256"), row["size"]
    if not re.fullmatch("[0-9a-f]{64}", digest) or type(size) is not int or size < 0:
        raise ValueError("file content")
    content = base64.b64decode(_text(row, "content_base64", empty=True), validate=True)
    if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("file bytes differ from the recorded size or hash")
    return _text(row, "name"), _text(row, "title"), size, digest


def _slack(row):
    files = row["files"]
    if not isinstance(files, list) or not files:
        raise ValueError("files")
    if any("id" in file for file in files):
        if len({_text(file, "id") for file in files}) != len(files):
            raise ValueError("file IDs")
    return (_text(row, "team"), _text(row, "actor"), _text(row, "channel"), _text(row, "thread_ts", empty=True),
            _text(row, "text", empty=True), tuple(_file(file) for file in files))


def _header_ids(mail):
    identifiers = mail.get_all("Message-ID", [])
    if any(header.defects for header in identifiers):
        return None
    return [str(header) for header in identifiers]


def _readback_for_review(review):
    service = _text(review, "service")
    if service == "slack" and set(review) == SLACK_REVIEW_FIELDS:
        _slack(review)
        return "allocated_files_in_conversation"
    if service != "gmail" or set(review) != {"service", "account", "draft"}:
        raise ValueError("unsupported review")
    _text(review, "account")
    _draft_fields(review["draft"])
    mail = BytesHeaderParser(policy=policy.default).parsebytes(_raw(review["draft"]["message"]))
    if not any(address.username for field in ("To", "Cc", "Bcc")
               for header in mail.get_all(field, []) for address in header.addresses):
        raise ValueError("draft has no recipient")
    identifiers = _header_ids(mail)
    if identifiers and len(identifiers) == 1 and identifiers[0]:
        return "unique_original_message_id_in_sent"
    return "acknowledged_sent_id_required"


def _sent_mail_matches(reviewed, observation, receipt):
    original = reviewed["draft"]["message"]
    sent = observation["message"]
    labels = sent["labelIds"]
    if not isinstance(labels, list) or "SENT" not in labels or "DRAFT" in labels or _text(sent, "threadId") != original["threadId"]:
        return False
    before, after = (BytesParser(policy=policy.default).parsebytes(_raw(m)) for m in (original, sent))
    # Correlate a particular attempt. Identical copies can exist in the same thread.
    delivered_id = _text(sent, "id")
    if receipt:
        if delivered_id != receipt:
            return False
        for name in ("Message-ID", "Date"):
            if name not in before:
                del after[name]
    else:
        reviewed_ids = _header_ids(before)
        if (not reviewed_ids or len(reviewed_ids) != 1 or not reviewed_ids[0] or reviewed_ids != _header_ids(after)
                or observation.get("matching_sent_ids") != [delivered_id] or observation.get("search_complete") is not True):
            return False
    # Mail delivery can add these transport headers. Retain the complete remaining message, including MIME
    # structure, image placement, attachment bytes, recipient fields, references, links and alternative text.
    for mail in (before, after):
        for name in ("Received", "Return-Path", "Delivered-To", "Authentication-Results", "DKIM-Signature",
                     "ARC-Seal", "ARC-Message-Signature", "ARC-Authentication-Results", "X-Received"):
            del mail[name]
    return before.as_bytes() == after.as_bytes()


def fingerprint(review):
    return hashlib.sha256(json.dumps(review, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _differences(names, expected, observed):
    return [name for name, before, after in zip(names, expected, observed) if before != after]


def assess(review, attempt, observation):
    """Return a status and fixed reason names. Only the sender can attest whether it reached dispatch."""
    phase = observation.get("phase")
    if phase not in ("staged", "delivered"):
        return "READBACK_REQUIRED", ["provider_observation"]
    if attempt.get("review_sha256") != fingerprint(review):
        return "READBACK_REQUIRED", ["review_binding"]
    uncertain = phase == "delivered"
    if uncertain and attempt.get("phase") not in ("attempted", "uncertain"):
        return "READBACK_REQUIRED", ["dispatch_phase"]
    if not uncertain and attempt.get("phase") != "before-dispatch":
        return "READBACK_REQUIRED", ["dispatch_phase"]
    mismatch = "READBACK_REQUIRED" if uncertain else "FRESH_REVIEW_REQUIRED"
    service = _text(review, "service")
    if service != _text(observation, "service"):
        return mismatch, ["service"]
    reasons = []
    if service == "gmail":
        approved = _draft(review["draft"])
        if _text(review, "account") != _text(observation, "account"):
            return mismatch, ["account"]
        if uncertain:
            if not _sent_mail_matches(review, observation, attempt.get("sent_id")):
                reasons.append("sent_message_or_receipt")
        else:
            reasons = _differences(("draft", "draft_revision", "thread", "labels", "message_bytes"),
                                   approved, _draft(observation["draft"]))
    elif service == "slack":
        extras = {"phase", "ts", "matching_post_ids", "search_complete"} if uncertain else {"phase"}
        if set(review) != SLACK_REVIEW_FIELDS or set(observation) - (SLACK_REVIEW_FIELDS | extras):
            raise ValueError("unsupported Slack message features")
        reasons = _differences(("workspace", "sender", "channel", "thread", "text", "files"),
                               _slack(review), _slack(observation))
        if any("id" in file for file in review["files"]):
            if [f.get("id") for f in review["files"]] != [f.get("id") for f in observation["files"]]:
                reasons.append("reviewed_file_ids")
        if uncertain:
            # An authenticated slot ID for every file, plus its actual share in this channel and thread.
            slot_ids = attempt["allocated_file_ids"]
            read_ids = [_text(file, "id") for file in observation["files"]]
            ts = _text(observation, "ts")
            correlated = (attempt["ts"] == ts if attempt.get("ts") else
                          observation.get("matching_post_ids") == [ts] and observation.get("search_complete") is True)
            if not correlated:
                reasons.append("post_readback")
            if slot_ids != read_ids or len(set(read_ids)) != len(read_ids):
                reasons.append("allocated_file_ids")
    else:
        raise ValueError("provider")
    if reasons:
        return mismatch, reasons
    return ("DELIVERY_MATCHED" if uncertain else "STAGED_MATCH"), []


def compare(review, attempt, observation):
    return assess(review, attempt, observation)[0]


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("ambiguous fields")
    return result


def read_capture(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def provider_observation(review, attempt, capture):
    service = _text(review, "service")
    if service == "gmail":
        from gmail_observation import observe
    elif service == "slack":
        from slack_observation import observe
    else:
        raise ValueError("provider")
    return observe(review, attempt, capture)


def main(argv=None):
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("review", type=Path)
    args.add_argument("attempt", type=Path, nargs="?")
    args.add_argument("observation", type=Path, nargs="?")
    mode = args.add_mutually_exclusive_group()
    mode.add_argument("--fingerprint", action="store_true", help="check the review and print its SHA-256 for the sender's receipt")
    mode.add_argument("--provider-readback", action="store_true",
                      help="derive the observation from captured Gmail or Slack API responses")
    args.add_argument("--explain", action="store_true", help="include the readback method or comparison reasons in JSON")
    chosen = args.parse_args(argv)
    if (chosen.attempt is None or chosen.observation is None) and not chosen.fingerprint:
        args.error("comparison requires the review, attempt record and provider observation")
    if chosen.fingerprint and (chosen.attempt or chosen.observation):
        args.error("a fingerprint takes only the review")
    try:
        captures = [read_capture(p) for p in (chosen.review, chosen.attempt, chosen.observation) if p]
        if chosen.fingerprint:
            readback = _readback_for_review(captures[0])
            digest = fingerprint(captures[0])
            print(json.dumps({"status": "REVIEW_CAPTURED", "review_sha256": digest, "readback": readback})
                  if chosen.explain else digest)
            return 0
        review, attempt, observation = captures
        if chosen.provider_readback:
            observation = provider_observation(review, attempt, observation)
        outcome, reasons = assess(review, attempt, observation)
    except (AttributeError, HeaderParseError, IndexError, KeyError, OSError, TypeError, ValueError):
        outcome, reasons = "EVIDENCE_INCOMPLETE", ["incomplete_capture"]
    print(json.dumps({"status": outcome, "reasons": reasons}) if chosen.explain else outcome)
    return 0 if outcome in ("STAGED_MATCH", "DELIVERY_MATCHED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
