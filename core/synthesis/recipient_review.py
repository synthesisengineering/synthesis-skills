"""Prepare a recipient's view and return a short draft only after its editorial reads pass."""

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from synthesis import sends


QUESTIONS = ("trigger", "recipient", "action", "event_status", "usable")
# Its words go out with each view, so a chat that learned the other questions before this one existed asks it the same way.
USABLE = ("Does this message tell you of something made, changed or fixed for you, or of a change you asked for that is still to "
          "come? If so, can you use it yourself now, in the place you would go for it? A test on someone else's machine, a "
          "ticket, a named owner or a date is nothing you can use yet. Quote the words that tell you, or give a null quote when "
          "it tells of no such work. If you can't use it yet and the words are otherwise right, the verdict is `waits`.")
# Why a message may go out before its reader can use the work it tells of: something is down, the work needs an answer
# from them, they need to know now that their message arrived, or the principal asked to share it early.
FIRST = ("outage", "question", "receipt", "asked")
# A reader new to the context also says what the message introduces and how it helps them, which names it defines where
# they first appear, and where any worked example starts. The opening says why now and why these readers before that
# example, and so does what it introduces and how that helps, when the message introduces something.
OPENING = ("introduces", "benefit", "trigger", "recipient")
FIRST_CONTACT = QUESTIONS + ("introduces", "benefit", "names", "example")
ROUTING = ("channel", "account", "thread")
PARAGRAPH = re.compile(r"\n|<br\s*/?>|</(?:p|div|li|h[1-6])>", re.I)  # the guard keeps each paragraph on one line
OPENING_WORDS = 60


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


def _opening(body):
    """What a reader takes in first: all of a message of sixty words or fewer, or else the first paragraph after a
    greeting line such as "Hi team,", to its sixtieth word."""
    if len(body.split()) <= OPENING_WORDS:
        return body
    parts = [part for part in PARAGRAPH.split(body) if part.strip()]
    if len(parts) > 1 and len(parts[0].split()) <= 8 and not parts[0].rstrip().endswith((".", "?")):
        parts.pop(0)
    return parts[0][:list(re.finditer(r"\S+", parts[0]))[:OPENING_WORDS][-1].end()]


def _beyond(phrase, names):
    """Words besides the names a new reader cannot place: the kind of thing, not only what it is called."""
    for name in names:
        phrase = phrase.replace(name, " ")
    return re.search(r"\w", phrase) is not None


class Draft:
    def __init__(self, capture):
        fields = {"body", "recipients", "subject", "attachment_names", "revision", "introduction", "first", *ROUTING}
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
        # The sender's private statement of the words in the opening that answer each question, and of what defines
        # each name new to these readers. A reader new to the context must point to the same words, or the read fails.
        self.opening = (capture.get("subject", ""), _opening(self.body))
        self.introduction = intro = capture.get("introduction")
        if intro is not None:
            new = intro.get("names") if isinstance(intro, dict) else None
            if (not isinstance(new, dict) or set(intro) != {*OPENING, "names"}
                    or not all(_list_of_text(intro[key]) and all(any(words in part for part in self.opening)
                                                                 for words in intro[key]) for key in OPENING)
                    or not (intro["trigger"] and intro["recipient"]) or bool(intro["introduces"]) != bool(intro["benefit"])
                    or not all(_text(name) and name in self.body and _list_of_text(words) and words
                               and all(defining in self.body for defining in words) for name, words in new.items())):
                raise ValueError("an introduction maps why now, why these readers and anything introduced with how it helps "
                                 "to exact words in the opening, and each new name to the words that define it")
            if intro["introduces"] and not any(_beyond(words, new) for words in intro["introduces"]):
                raise ValueError("say in plain words what kind of thing the message introduces, not only its name")
            basis["introduction"] = intro
        self.first = first = capture.get("first")
        if first is not None:
            if (not isinstance(first, dict) or set(first) != {"why", "open"} or first["why"] not in FIRST
                    or not _text(first["open"]) or first["open"] not in self.body):
                raise ValueError(f"a message that goes first says `why` ({', '.join(FIRST)}) and gives, as `open`, its own "
                                 "words that say what is still open")
            basis["first"] = first
        # A change to the audience requires a fresh read. One reader's new history invalidates only their own read.
        self.digest = sends.batch_digest(basis)

    def known(self, recipient):
        """Earlier messages give context only in a thread the draft names and this reader can see."""
        return bool(self.routing.get("thread") and self.recipients[recipient])

    def reader_view(self, recipient):
        if recipient not in self.recipients:
            raise ValueError("the requested reader must be one of the addressed recipients")
        if not self.known(recipient) and self.introduction is None:
            raise ValueError("a reader new to this conversation needs the sender's introduction of what the opening answers")
        view = {**self.visible, "recipient": recipient, "prior_visible_messages": self.recipients[recipient]}
        binding = sends.batch_digest({"draft_sha256": self.digest, "view": view})
        questions = QUESTIONS if self.known(recipient) else FIRST_CONTACT
        return {"draft_sha256": self.digest, "view_sha256": binding, "questions": questions, "usable": USABLE, "view": view}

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
            if record.get("verdict") == "waits" and self.first is None:
                raise ValueError("this message tells a reader of work they can't use yet. Finish the work, write the reply as it "
                                 "will read then, and bring the principal the release and that exact reply together; send it "
                                 "once the work is checked where the reader uses it. If the message can't wait, name `first` "
                                 f"in the private draft: `why` ({', '.join(FIRST)}) and, as `open`, its own words that say "
                                 "what is still open")
            if record.get("verdict") not in ("ready", "waits"):
                raise ValueError("an editorial read is unfinished or calls for a revision")
            reading = record.get("reading")
            if not isinstance(reading, dict) or set(reading) != set(prepared["questions"]):
                raise ValueError("before presenting the draft answer " + ", ".join(prepared["questions"]))
            # An address or attachment name alone cannot supply the reason for contacting someone.
            passages = [self.body, *(self.recipients[who] if self.known(who) else [])]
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
                if question == "names":
                    continue
                if not isinstance(answer, dict) or not _text(answer.get("answer")) or "quote" not in answer:
                    raise ValueError("each question needs a finding and its supporting quotation when applicable")
                quote = answer["quote"]
                if quote is None and question in ("action", "event_status", "usable", "example", "introduces", "benefit"):
                    continue
                if not _text(quote) or not any(quote in passage for passage in passages):
                    raise ValueError("support the finding with words this recipient can read")
            if not self.known(who):
                self._first_contact(reading)
        if filed_body is not None:
            return self._filed_body(filed_body)
        return {"body": self.body, "draft_sha256": self.digest, "recipients": sorted(self.recipients)}

    def _first_contact(self, reading):
        """Why now and why these readers, and what it introduces with how that helps when it introduces something, in
        the opening and before any example; each new name defined in the paragraph where the reader first meets it."""
        names, declared = reading["names"], self.introduction["names"]
        defined = names.get("defined") if isinstance(names, dict) else None
        if not isinstance(defined, dict) or not _text(names.get("answer")) or not set(declared) <= set(defined):
            raise ValueError("list each name this reader may not place, with the words that define it at its first use")
        for name, quote in defined.items():
            if not (_text(name) and _text(quote) and name in quote and quote in self.body and not PARAGRAPH.search(quote)
                    and self.body.find(quote) + quote.find(name) == self.body.find(name)
                    and any(words in quote for words in declared.get(name, [name]))):
                raise ValueError("define each name new to this reader where they first meet it")
        example = reading["example"]["quote"]
        start = len(self.body) if example is None else self.body.find(example)
        for question in OPENING:
            quote = reading[question]["quote"]
            if quote is None and not self.introduction[question]:
                continue  # a request, an answer or a thanks introduces nothing, as its sender and its reader both say
            if not (_text(quote) and (quote in self.opening[0] or quote in self.opening[1] and self.body.find(quote) + len(quote) <= start)
                    and any(words in quote for words in self.introduction[question])):
                raise ValueError(f"the opening must answer {question} before any example, in the words the sender relies on")
        if self.introduction["introduces"] and not _beyond(reading["introduces"]["quote"], [*defined, *declared]):
            raise ValueError("the opening must say what kind of thing it introduces, not only its name")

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
