"""A saved assignment and its independently readable destination receipt (R1, R2, R4)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from synthesis import board, paths


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _file(sender: str) -> Path:
    return paths.board() / "assignments" / (_digest(sender) + ".sqlite")


@contextmanager
def _reader(sender: str):
    import sqlite3

    try:
        with closing(sqlite3.connect(_file(sender).as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            yield db
    except sqlite3.Error as exc:
        raise board.AddressError(f"cannot read assignment records ({exc})") from exc


@contextmanager
def _transaction(sender: str, *, create: bool = False):
    import sqlite3

    file = _file(sender)
    if create:
        file.parent.mkdir(parents=True, exist_ok=True)
    try:
        uri = file.as_uri() + ("?mode=rwc" if create else "?mode=rw")
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            if create:
                db.execute("CREATE TABLE IF NOT EXISTS assignments (target TEXT, digest TEXT, receipt TEXT UNIQUE, "
                           "stage TEXT, reason TEXT, PRIMARY KEY (target, digest))")
            yield db
    except sqlite3.Error as exc:
        raise board.AddressError(f"cannot record the assignment ({exc})") from exc


def _address(target: str, notice: str) -> None:
    if not re.fullmatch(r"project:[\w][\w.-]*", target) or not notice.strip():
        raise board.AddressError("name an exact project:<id> and the nonempty board notice for this assignment")


def expect(sender: str, target: str, notice: str) -> None:
    _address(target, notice)
    with _transaction(sender, create=True) as db:
        ident = f"{time.time_ns()}-{os.getpid()}.json"
        db.execute("INSERT INTO assignments VALUES (?, ?, ?, 'expected', '') ON CONFLICT(target, digest) DO NOTHING",
                   (target, _digest(notice), ident))


def hold(sender: str, target: str, notice: str, reason: str) -> None:
    if not reason.strip() or not _file(sender).is_file():
        raise board.AddressError("record an expected assignment and a concrete delivery blocker first")
    with _transaction(sender) as db:
        changed = db.execute("UPDATE assignments SET stage='unreported', reason=? WHERE target=? AND digest=? "
                             "AND stage!='delivered'", (reason.strip(), target, _digest(notice)))
        if not changed.rowcount:
            raise board.AddressError("no outstanding assignment matches this destination and notice")


def reported(sender: str, blockers: list) -> None:
    """Silence only a blocker included in the final reply or its second-stop warning."""
    with _transaction(sender) as db:
        db.executemany("UPDATE assignments SET stage='blocked' WHERE stage='unreported' "
                       "AND receipt=? AND reason=?", blockers)


def matches(sender: str, target: str, notice: str) -> bool:
    if not _file(sender).is_file():
        return False
    with _reader(sender) as db:
        rows = db.execute("SELECT target,stage FROM assignments WHERE digest=?", (_digest(notice),)).fetchall()
    if any(row["target"] == target for row in rows):
        return True
    if any(row["stage"] != "delivered" for row in rows):
        raise board.AddressError("this pending assignment names a different project. Check the intended destination.")
    return False


def _readback(sender: str, row):
    receipt = row["receipt"]
    if not re.fullmatch(board.MESSAGE_ID + r"\.json", receipt):
        raise board.AddressError("the assignment receipt identifier cannot be verified")
    file = board._box(row["target"]) / receipt
    try:
        message = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if row["stage"] == "delivered":
            raise board.AddressError("the previously delivered receipt is missing. Reconcile the inbox before retrying.")
        return file, False
    if (not isinstance(message, dict) or message.get("assignment") is not True
            or message.get("from") != sender or message.get("to") != row["target"]
            or message.get("durable") is not True or not isinstance(message.get("text"), str)
            or _digest(message["text"]) != row["digest"]):
        raise board.AddressError("the destination record differs from the expected assignment. Reconcile it before retrying.")
    return file, True


def _post_once(file: Path, message: dict) -> None:
    """Readers see a complete message. Even a different writer holding this name cannot be overwritten."""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=file.parent, prefix=".assignment-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stage:
            json.dump(message, stage, ensure_ascii=False)
        try:
            os.link(name, file)
        except FileExistsError:
            pass  # the caller validates the actual winner
    finally:
        Path(name).unlink(missing_ok=True)


def deliver(sender: str, target: str, notice: str) -> Path:
    """Only the ordinary, destination-validated durable board send calls this."""
    digest = _digest(notice)
    with _transaction(sender) as db:
        row = db.execute("SELECT * FROM assignments WHERE target=? AND digest=?", (target, digest)).fetchone()
        if row is None:
            raise board.AddressError("the expected assignment changed before delivery")
        file, present = _readback(sender, row)
        if not present:
            _post_once(file, {"from": sender, "to": target, "text": notice, "durable": True, "assignment": True, "at": time.time()})
            if not _readback(sender, row)[1]:
                raise board.AddressError("the addressed project has no readable receipt. Delivery is unverified.")
        db.execute("UPDATE assignments SET stage='delivered', reason='' WHERE target=? AND digest=?", (target, digest))
        return file


def acknowledgment(sender: str, recipient: str, text: str) -> dict:
    first = text.split("\n", 1)[0]
    match = re.fullmatch(r"Acknowledged assignment (" + board.MESSAGE_ID + r"\.json)", first)
    if not match:
        return {}
    seat = board.load(sender)
    if not seat or not seat.project or sender == recipient:
        raise board.AddressError("only the receiving project can acknowledge an assignment")
    target = "project:" + seat.project
    source = paths.read_json(board._box(target) / match[1])
    if (source.get("assignment") is not True or source.get("durable") is not True
            or source.get("from") != recipient or source.get("to") != target):
        raise board.AddressError("this assignment receipt does not connect your project to the addressed sender")
    return {"acknowledges": match[1], "from_project": seat.project}


def status(sender: str, target: str, notice: str) -> dict:
    _address(target, notice)
    if not _file(sender).is_file():
        raise board.AddressError("no assignment was recorded by this chat")
    with _reader(sender) as db:
        row = db.execute("SELECT * FROM assignments WHERE target=? AND digest=?", (target, _digest(notice))).fetchone()
    if row is None:
        raise board.AddressError("no assignment matches this chat, project and exact notice")
    file, present = _readback(sender, row)
    stage = "blocked" if row["stage"] == "unreported" else row["stage"]
    result = {"target": target, "stage": "delivered" if present else stage, "reason": "" if present else row["reason"],
              "receipt": file.name if present else None, "acknowledgment": None}
    if present:
        for reply in board._box(sender).glob("*.json"):
            message = paths.read_json(reply)
            if (message.get("acknowledges") == file.name and message.get("session") == sender and message.get("from")
                    and message.get("from_project") == target[len("project:"):] and message.get("from") != sender):
                result.update(stage="acknowledged", acknowledgment={"from": message["from"], "project": message["from_project"], "id": reply.name})
                break
    return result


def prepared_for(sender: str, reply: str) -> list[str]:
    """Named destinations are cues to check delivery. They never authorize a send."""
    from synthesis import project

    recipients = []
    for sentence in re.split(r"[!?;\n]|\.(?=\s|$)", reply):
        if not re.search(r"\b(?:saved|filed|prepared|wrote|recorded|drafted)\b", sentence, re.I):
            continue
        if re.search(r"\b(?:draft only|for your review|for you to review)\b", sentence, re.I):
            continue
        for phrase in re.split(r"\bfor[ \t]+", sentence, flags=re.I)[1:]:
            parts = re.split(r",\s*(?:and\s+)?|\s+(?:and|&)\s+", phrase, flags=re.I)
            for index, part in enumerate(parts):
                match = re.match(r"(?:the\s+)?`?project:([\w-]+(?:\.[\w-]+)*)\b", part, re.I)
                if match:
                    name = match[1].lower()
                else:
                    words = re.match(r"(?:the\s+)?([\w-]+(?:[ \t]+[\w-]+){0,7})", part, re.I)
                    if not words or index and not re.search(r"\b(?:project|team)\b", words[1], re.I):
                        continue
                    name = re.split(r"\s+(?:project|team|to|so|but)\b", words[1], maxsplit=1, flags=re.I)[0]
                    name = "-".join(name.lower().split())
                    if not project.locate(name):
                        continue
                recipients.append(name)
    if not recipients:
        return []
    seat = board.load(sender)
    return ["project:" + name for name in dict.fromkeys(recipients) if not seat or seat.project != name]


def turn_notice(sender: str, reply: str, remembered: dict, blockers: list) -> tuple[str, dict]:
    """Recheck each destination independently, even if a revised reply omits its name."""
    recipients = dict.fromkeys(prepared_for(sender, reply), 0)
    recipients.update(remembered.get("recipients", {}))
    cited = re.findall(r"(?<![\d-])(" + board.MESSAGE_ID + r"\.json)\b", reply)
    missing = []
    if sender and _file(sender).is_file():
        with _reader(sender) as db:
            for row in db.execute("SELECT * FROM assignments WHERE stage!='delivered'"):
                target = row["target"]
                if row["stage"] in ("unreported", "blocked"):
                    if row["stage"] == "unreported":
                        blockers.append((row["receipt"], row["reason"]))
                    elif target not in remembered.get("expected", ()) and target not in recipients:
                        continue
                    if row["reason"] in reply:
                        recipients.pop(target, None)
                        continue
                if not _readback(sender, row)[1]:
                    reason = row["reason"] or "The destination inbox has no verified delivery receipt."
                    missing.append((target, reason))
                    recipients.pop(target, None)  # tracked by exact notice in the ledger
            for receipt in cited if recipients else ():
                row = db.execute("SELECT * FROM assignments WHERE receipt=?", (receipt,)).fetchone()
                if (row and row["target"] in recipients and int(receipt.split("-", 1)[0]) >= recipients[row["target"]]
                        and _readback(sender, row)[1]):
                    del recipients[row["target"]]
    notes = [f"Unsent assignment to {target}. {reason}" for target, reason in dict.fromkeys(missing)]
    notes.extend(f"A brief was prepared for {target}. This chat has not verified a receipt for that handoff in the destination inbox."
                 for target in recipients)
    if not notes:
        return "", {}
    since = time.time_ns()
    return "\n".join(notes), {"expected": [target for target, _ in missing],
                             "recipients": {target: start or since for target, start in recipients.items()}}
