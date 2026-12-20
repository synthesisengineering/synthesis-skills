"""Track a sender's one reviewed operation across interruptions. No provider calls or approval authority."""
import argparse
import json
import os
import re
import sqlite3
import stat
import sys
from contextlib import closing
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
from pathlib import Path

sys.dont_write_bytecode = True
import verify_delivery as verify


def addresses_and_bodies(review):
    """Bind each checked text alternative to the actual envelope and decoded body, including line endings."""
    if review["service"] == "slack":
        if len(review["files"]) != 1:
            raise ValueError("one staged file required")
        channel = review["channel"]
        route = {"channel": channel, "account": review["team"] + "/" + review["actor"]}
        if review["thread_ts"]:
            route["thread"] = review["thread_ts"]
        return [channel], route, [{"body": review["text"], "attachment_names": [review["files"][0]["name"]]}]

    message = review["draft"]["message"]
    mail = BytesParser(policy=policy.default).parsebytes(verify._raw(message))
    route = {"channel": "gmail", "account": review["account"], "thread": message["threadId"]}
    recipients, names, bodies = [], [], []
    if any(name.lower().startswith("resent-") for name in mail):
        raise ValueError("unsupported recipient fields")
    for field in ("To", "Cc", "Bcc", "Subject"):
        headers = mail.get_all(field, [])
        if len(headers) > 1 or any(h.defects for h in headers):
            raise ValueError("ambiguous headers")
        if field != "Subject" and headers:
            for address in headers[0].addresses:
                if not address.username or not address.domain:
                    raise ValueError("incomplete recipient")
                recipients.append(address.addr_spec)
    for part in mail.walk():
        if part.defects or part.get_content_maintype() == "message":
            raise ValueError("unsupported MIME")
        if part.get_filename():
            names.append(part.get_filename())
        if part.is_attachment():
            if not part.get_filename() or part.is_multipart():
                raise ValueError("unidentified attachment")
        elif part.get_content_type() in {"text/plain", "text/html"}:
            body = {"body": part.get_content(errors="strict"), "attachment_names": names}
            if "Subject" in mail:
                body["subject"] = str(mail["Subject"])
            bodies.append(body)
        elif not part.is_multipart() and part.get_content_maintype() != "image":
            raise ValueError("unverified content")
    return sorted(recipients), route, bodies


def checked_context(args, review):
    home = Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5")
    for root in (Path(__file__).resolve().parents[3], home / "current"):
        if (root / "synthesis" / "recipient_review.py").is_file():
            sys.path.insert(0, str(root))
            break
    else:
        raise ValueError("missing correspondence runtime")
    try:
        from synthesis.recipient_review import Draft, load_capture
    except ImportError as exc:
        raise ValueError("incomplete correspondence runtime") from exc

    recipients, route, bodies = addresses_and_bodies(review)
    if not bodies or len(bodies) != len(args.reader) or (args.filed_body and len(args.filed_body) != len(bodies)):
        raise ValueError("one current reading per body")
    checked = []
    for index, ((current, evidence), body) in enumerate(zip(args.reader, bodies)):
        capture = load_capture(current)
        draft = Draft(capture)
        filed = args.filed_body[index].resolve(strict=True) if args.filed_body else None
        draft.checked(load_capture(evidence), filed_body=filed)
        if draft.visible != body or sorted(draft.recipients) != recipients or draft.routing != route:
            raise ValueError("wrong editorial basis")
        checked.append([capture, str(filed) if filed else None])
    return verify.fingerprint(checked)


def connect(directory, first):
    info = directory.lstat()
    path = directory / "attempts.sqlite3"
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
            or path.is_symlink() or (path.exists() and not path.is_file())):
        raise ValueError("private local store required")
    return sqlite3.connect(path.as_uri() + ("?mode=rwc" if first else "?mode=rw"), uri=True)


def transition(db, source, review, args):
    action, digest = args.action, verify.fingerprint(review)
    row = db.execute("SELECT * FROM attempts WHERE source=? OR review=?", (source, digest)).fetchall()
    if not row and action != "start":
        return "READBACK_REQUIRED", ["missing_attempt"]
    if row:
        if len(row) != 1 or row[0]["review"] != digest:
            return ("FRESH_REVIEW_REQUIRED" if all(r["phase"] == "before-dispatch" for r in row)
                    else "READBACK_REQUIRED"), ["review_binding"]
        record = row[0]
        if record["phase"] == "delivered":
            return ("DELIVERY_MATCHED" if action == "status" else "ALREADY_DELIVERED"), []
        if record["phase"] == "uncertain":
            if action not in ("ack", "readback"):
                return "READBACK_REQUIRED", ["dispatch_phase"]
            return reconcile(db, review, record, action, verify.read_capture(args.capture))
        if record["phase"] != "before-dispatch" or any(record[k] is not None for k in ("resource", "receipt", "proof")):
            raise ValueError("unknown state")
        if action in ("status", "start"):
            return ("BEFORE_DISPATCH" if action == "status" else "ALREADY_TRACKED"), []
        if action not in ("check", "attempt"):
            return "READBACK_REQUIRED", ["dispatch_phase"]

    try:
        verify._readback_for_review(review)
        context = checked_context(args, review)
    except (OSError, TypeError, ValueError, LookupError, MessageError):
        return "FRESH_REVIEW_REQUIRED", ["recipient_read"]
    if action == "start":
        db.execute("INSERT INTO attempts(source,review,context,phase) VALUES (?,?,?,'before-dispatch')",
                   (source, digest, context))
        return "BEFORE_DISPATCH", []
    if context != record["context"]:
        return "FRESH_REVIEW_REQUIRED", ["recipient_view_or_filing"]
    capture = verify.read_capture(args.capture)
    attempt = {"review_sha256": digest, "phase": "before-dispatch"}
    slot = None
    if review["service"] == "slack":
        slot = verify._text(capture["allocation"]["response"], "file_id")
        if not re.fullmatch("[A-Za-z0-9_-]+", slot):
            raise ValueError("invalid Slack file ID")
        attempt["allocated_file_ids"] = [slot]
        stage = verify.fingerprint([capture["allocation"], capture["prepared_completion"]])
        resource = [review["service"], review["team"], slot]
    else:
        if set(capture) != {"profile", "draft"}:
            raise ValueError("expected only a draft read")
        stage = verify.fingerprint(capture["profile"]["principal"])
        resource = [review["service"], review["account"], review["draft"]["id"]]
    result = verify.assess(review, attempt, verify.provider_observation(review, attempt, capture))
    if result[0] != "STAGED_MATCH":
        return result
    if record["stage"] is not None and record["stage"] != stage:
        return "FRESH_REVIEW_REQUIRED", ["staging_identity"]
    resource = verify.fingerprint(resource)
    if db.execute("SELECT 1 FROM attempts WHERE resource=?", (resource,)).fetchone():
        return "READBACK_REQUIRED", ["previous_attempt"]
    if action == "check":
        db.execute("UPDATE attempts SET stage=?, slot=? WHERE review=?", (stage, slot, digest))
        return result
    # The owner is about to enter dispatch. Commit uncertainty before it can act, even if this reply is lost.
    db.execute("UPDATE attempts SET phase='uncertain', stage=?, slot=?, resource=? WHERE review=?",
               (stage, slot, resource, digest))
    return "ATTEMPT_RECORDED", []


def reconcile(db, review, record, action, capture):
    digest, receipt = record["review"], record["receipt"]
    slack = review["service"] == "slack"
    key = "ts" if slack else "sent_id"
    pattern = r"[0-9]{1,16}(?:\.[0-9]{1,6})?" if slack else r"[A-Za-z0-9_-]+"
    if action == "ack":
        value = verify._text(capture, key)
        if (capture != {"review_sha256": digest, key: value} or not re.fullmatch(pattern, value)
                or (receipt is not None and receipt != value)):
            return "READBACK_REQUIRED", ["receipt_binding"]
        db.execute("UPDATE attempts SET receipt=? WHERE review=?", (value, digest))
        return "RECEIPT_RECORDED", []
    attempt = {"review_sha256": digest, "phase": "uncertain"}
    if receipt is not None:
        attempt[key] = receipt
    if slack:
        attempt["allocated_file_ids"] = [record["slot"]]
    elif verify.fingerprint(capture["profile"]["principal"]) != record["stage"]:
        return "READBACK_REQUIRED", ["account"]
    observation = verify.provider_observation(review, attempt, capture)
    result = verify.assess(review, attempt, observation)
    if result[0] == "DELIVERY_MATCHED":
        identifier = observation["ts"] if slack else observation["message"]["id"]
        if not re.fullmatch(pattern, identifier):
            raise ValueError("invalid provider identifier")
        db.execute("UPDATE attempts SET phase='delivered', receipt=?, proof=? WHERE review=?",
                   (identifier, verify.fingerprint(capture), digest))
    return result


def run(args):
    review = args.review.resolve(strict=True)
    source = verify.fingerprint(review.name)
    directory = review.parent / ".delivery"
    first = False
    if args.action == "start":
        try:
            directory.mkdir(mode=0o700)
            first = True
        except FileExistsError:
            pass  # An existing sender must never silently recreate lost or damaged state.
    with closing(connect(directory, first)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA fullfsync=ON")
        if first:
            db.execute("CREATE TABLE attempts (source TEXT PRIMARY KEY, review TEXT UNIQUE NOT NULL, "
                       "context TEXT NOT NULL, phase TEXT NOT NULL, stage TEXT, slot TEXT, resource TEXT UNIQUE, "
                       "receipt TEXT, proof TEXT)")
            db.commit()
        db.execute("BEGIN IMMEDIATE")
        return transition(db, source, verify.read_capture(review), args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=["start", "check", "attempt", "ack", "readback", "status"])
    parser.add_argument("review", type=Path, help="immutable review in the sender's persistent private folder")
    parser.add_argument("capture", nargs="?", type=Path, help="provider responses or the sender's acknowledgment")
    parser.add_argument("--reader", nargs=2, action="append", default=[], metavar=("CURRENT", "READINGS"),
                        help="checked-draft inputs, once per text body in wire order")
    parser.add_argument("--filed-body", type=Path, action="append", default=[], help="filed UTF-8 body in the same order")
    args = parser.parse_args(argv)
    if bool(args.capture) != (args.action in ("check", "attempt", "ack", "readback")):
        parser.error("check, attempt, ack and readback each require one private capture")
    if (args.reader or args.filed_body) and args.action not in ("start", "check", "attempt"):
        parser.error("only start, check and attempt take editorial inputs")
    try:
        status, reasons = run(args)
    except (AttributeError, ImportError, LookupError, MessageError, OSError, RuntimeError, sqlite3.Error, TypeError, ValueError):
        status, reasons = "EVIDENCE_INCOMPLETE", ["capture_or_attempt_store"]
    print(json.dumps({"status": status, "reasons": reasons}))
    return 0 if status in {"BEFORE_DISPATCH", "STAGED_MATCH", "ATTEMPT_RECORDED",
                           "RECEIPT_RECORDED", "DELIVERY_MATCHED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
