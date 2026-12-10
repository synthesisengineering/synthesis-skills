"""Prepare a recipient's view and return a short draft only after its editorial reads pass."""

import hashlib
import json
import os
import stat
from pathlib import Path

from synthesis import sends


QUESTIONS = ("trigger", "recipient", "action", "event_status")
ROUTING = ("channel", "account", "thread")


def load_capture(path):
    """Read private evidence without silently accepting duplicate names or an incomplete capture."""
    if not path:
        raise ValueError("a current draft and its requested input are required")
    with Path(path).open("rb") as handle:
        raw = handle.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("the correspondence capture exceeds 1 MiB")
    try:
        return json.loads(raw, object_pairs_hook=sends._unique, parse_constant=sends._no_number)
    except (ValueError, RecursionError) as exc:
        raise ValueError("the correspondence capture must contain unambiguous JSON") from exc


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _list_of_text(values):
    return isinstance(values, list) and all(_text(value) for value in values)


class Draft:
    def __init__(self, capture):
        fields = {"body", "recipients", "subject", "attachment_names", "revision", *ROUTING}
        if not isinstance(capture, dict) or set(capture) - fields or not _text(capture.get("body")):
            raise ValueError("supply the exact body, recipients and only the documented visible or routing fields")
        recipients = capture.get("recipients")
        if not isinstance(recipients, dict) or not recipients:
            raise ValueError("supply each addressed recipient and their own visible earlier messages")
        if not all(_text(who) and _list_of_text(prior) for who, prior in recipients.items()):
            raise ValueError("each recipient needs an identifier and a list of visible earlier messages")
        if not all(_text(capture[k]) for k in ("subject", *ROUTING) if k in capture):
            raise ValueError("the optional subject and routing identifiers must be nonempty text")
        if not _list_of_text(capture.get("attachment_names", [])):
            raise ValueError("identify unopened attachments by their visible names")
        self.body = capture["body"]
        self.recipients = recipients
        self.visible = {"body": self.body, "attachment_names": capture.get("attachment_names", [])}
        if "subject" in capture:
            self.visible["subject"] = capture["subject"]
        self.routing = {k: capture[k] for k in ROUTING if k in capture}
        basis = {**self.routing, **self.visible, "recipients": sorted(recipients)}
        self.retained = {}
        if "revision" in capture:
            revision = capture["revision"]
            if (not isinstance(revision, dict) or set(revision) != {"original", "request", "retain"}
                    or not _text(revision["original"]) or not _text(revision["request"])):
                raise ValueError("a revision needs its original draft, requested change and facts to preserve")
            retained = revision["retain"]
            if (not isinstance(retained, dict) or not retained
                    or not all(_text(passage) and passage in revision["original"] and _list_of_text(support)
                               for passage, support in retained.items())):
                raise ValueError("map each exact original passage to the visible phrases that support its meaning")
            self.retained = retained
            basis["revision"] = revision
        # A change to the audience requires a fresh read. One reader's new history invalidates only their own read.
        self.digest = sends.batch_digest(basis)

    def reader_view(self, recipient):
        if recipient not in self.recipients:
            raise ValueError("the requested reader must be one of the addressed recipients")
        view = {**self.visible, "recipient": recipient, "prior_visible_messages": self.recipients[recipient]}
        binding = sends.batch_digest({"draft_sha256": self.digest, "view": view})
        questions = QUESTIONS if self.recipients[recipient] else QUESTIONS + ("context",)
        return {"draft_sha256": self.digest, "view_sha256": binding, "questions": questions, "view": view}

    def checked(self, evidence, *, filed_body=None):
        if not isinstance(evidence, dict) or evidence.get("draft_sha256") != self.digest:
            raise ValueError("a current editorial read of this draft and its audience is required")
        readings = evidence.get("readings")
        if not isinstance(readings, dict) or readings.keys() != self.recipients.keys():
            raise ValueError("every addressed recipient needs their own editorial read")
        for who, record in readings.items():
            prepared = self.reader_view(who)
            if not isinstance(record, dict) or record.get("view_sha256") != prepared["view_sha256"]:
                raise ValueError("a recipient's editorial read does not match their current view")
            if record.get("verdict") != "ready":
                raise ValueError("an editorial read is unfinished or calls for a revision")
            reading = record.get("reading")
            if not isinstance(reading, dict) or set(reading) != set(prepared["questions"]):
                raise ValueError("before presenting the draft answer " + ", ".join(prepared["questions"]))
            # An address or attachment name alone cannot supply the reason for contacting someone.
            passages = [self.body, *self.recipients[who]]
            if "subject" in self.visible:
                passages.append(self.visible["subject"])
            if self.retained:
                retained = record.get("retained_facts")
                if not isinstance(retained, dict) or set(retained) != set(self.retained):
                    raise ValueError("compare the recipient's independent reading with every fact the revision must keep")
                for fact, finding in retained.items():
                    if not isinstance(finding, dict) or not _text(finding.get("answer")):
                        raise ValueError("record what the recipient understood about the retained fact")
                    quote = finding.get("quote")
                    if not _text(quote) or not any(quote in passage for passage in passages):
                        raise ValueError("a fact retained from the original needs evidence visible to this recipient")
                    if not any(support in quote for support in self.retained[fact]):
                        raise ValueError("the recipient's quotation does not identify the evidence for this retained fact")
            for question, answer in reading.items():
                if not isinstance(answer, dict) or not _text(answer.get("answer")) or "quote" not in answer:
                    raise ValueError("each question needs a finding and its supporting quotation when applicable")
                quote = answer["quote"]
                if quote is None and question in ("action", "event_status"):
                    continue
                if not _text(quote) or not any(quote in passage for passage in passages):
                    raise ValueError("support the finding with words this recipient can read")
        if filed_body is not None:
            return self._filed_body(filed_body)
        return {"body": self.body, "draft_sha256": self.digest, "recipients": sorted(self.recipients)}

    def _filed_body(self, path):
        """Read back a saved plain-text body and return a receipt for this review."""
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise ValueError("the filed body must be a regular text file")
        expected = self.body.encode("utf-8")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), "rb") as saved:
            before = os.fstat(saved.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("the filed body must be a regular text file")
            if before.st_size != len(expected) or saved.read(len(expected) + 1) != expected:
                raise ValueError("the filed body differs from the reviewed text")
            after = os.stat(path)
            if (not os.path.samestat(before, after) or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
                raise ValueError("the filed body changed during verification")
        return {"draft_sha256": self.digest, "filed_body_sha256": hashlib.sha256(expected).hexdigest(),
                "filed_body_bytes": len(expected)}
