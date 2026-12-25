#!/usr/bin/env python3
"""Report unrecognized catch-all aliases, or move matching INBOX messages to Trash."""
import argparse
import collections
import email
import imaplib
import re
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path


class CleanupError(ValueError):
    """An invalid rule or incomplete mailbox operation."""


def strings(config, key):
    values = config.get(key)
    if values is None:
        return []
    if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() or
                                           any(c.isascii() and not c.isprintable() for c in v) for v in values):
        raise CleanupError(f"catchall.{key} must contain a list of nonempty strings")
    return values


def text(raw):
    """Header bytes as text: UTF-8, and each byte that is none as Latin-1. A subject sent unencoded still shows its kept word."""
    return re.sub(r"[\udc80-\udcff]", lambda byte: chr(ord(byte[0]) - 0xDC00), raw.decode("utf-8", "surrogateescape"))


def decoded(value, decode):
    """A header's text, each run of encoded words read by itself: raw accented letters beside one make the library give up on both."""
    return "".join(map(decode, re.split(r"((?:=\?[^?\s]+\?[bq]\?[^?\s]*\?=\s*)+)", value, flags=re.IGNORECASE)))


def addresses(line):
    """The addresses a header line sends to or from, read in one pass. email.utils refuses a whole line for one stray comma, or for an
    address that stands unquoted as a name."""
    line = re.sub(r'(?s)"(?:[^"\\]|\\.?)*(?:"|\Z)|\([^()]*(?:\)|\Z)', " ", line.lower())  # a quoted name or a note is no address
    parts = [part.rpartition("<")[2].partition(">")[0] for part in re.split("[,;:]", line)]
    return [word for part in parts for word in part.split() if "@" in word]


class AliasRules:
    def __init__(self, config):
        if not isinstance(config, dict):
            raise CleanupError("catchall must be a configuration mapping")
        self.domains = {v.lower() for v in strings(config, "domains")}
        if not self.domains:
            raise CleanupError("catchall.domains is empty")
        self.allow = {v.lower() for key in ("alias_allowlist", "spare_recipients") for v in strings(config, key)}
        pattern = config.get("alias_allow_pattern")
        if pattern is not None and not isinstance(pattern, str):
            raise CleanupError("catchall.alias_allow_pattern must be a regular expression string")
        self.pattern = re.compile(pattern, re.IGNORECASE) if pattern else None
        self.spare_words = [s.casefold() for s in strings(config, "spare_subject_keywords")]
        self.review = list(dict.fromkeys(f for f in strings(config, "review_folders") if f.upper() != "INBOX"))

    def matches(self, headers, decode):
        """(the catch-all address, the sender, the subject) of a message no rule keeps, else None. An address in use keeps a message
        wherever it stands on the To and Cc lines, in a name or a broken part too."""
        message = email.message_from_string(text(headers))
        lines = [decoded(h, decode) for key in ("To", "Cc") for h in message.get_all(key, [])]
        subject = decoded(message.get("Subject", ""), decode)
        sent, written = ([a for a in found if a.rpartition("@")[2] in self.domains] for found in (
            [a for line in lines for a in addresses(line)], re.split(r'[\s<>()"\[\],;:]+', " ".join(lines).lower())))
        if not sent or any(a in self.allow or (self.pattern and self.pattern.match(a)) for a in sent + written) or any(
                word in subject.casefold() for word in self.spare_words):
            return None
        return sent[0], [*addresses(decoded(message.get("From", ""), decode)), ""][0], subject


def checked(command, answer):
    status, rows = answer
    if status != "OK":
        raise CleanupError(f"IMAP {command} failed; this run stopped")
    return rows


def folder_argument(folder):
    if re.fullmatch(r"[A-Za-z0-9_.-]+", folder):
        return folder
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def scan(mailbox, folder, writable, rules, decode):
    checked("SELECT", mailbox.select(folder_argument(folder), readonly=not writable))
    response = checked("SEARCH", mailbox.uid("SEARCH", None, "ALL"))
    if len(response) != 1 or not isinstance(response[0], bytes):
        raise CleanupError("IMAP SEARCH returned an unreadable list of UIDs")
    found = response[0].split()
    if any(not re.fullmatch(rb"[1-9][0-9]*", uid) for uid in found):
        raise CleanupError("IMAP SEARCH returned an invalid UID")
    uids = list(dict.fromkeys(uid.decode("ascii") for uid in found))
    scanned, matches = 0, []
    for start in range(0, len(uids), 400):
        batch = uids[start:start + 400]
        rows = checked("FETCH", mailbox.uid("FETCH", ",".join(batch), "(UID BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT)])"))
        seen = set()
        for row in rows:
            if not isinstance(row, tuple):
                continue  # imaplib also returns the closing parenthesis of each FETCH reply
            uid = re.search(rb"\bUID ([1-9][0-9]*)\b", row[0]) if isinstance(row[0], bytes) else None
            if not uid or len(row) != 2 or not isinstance(row[1], bytes):
                raise CleanupError("IMAP FETCH returned an unreadable header record")
            value = uid[1].decode("ascii")
            if value not in batch or value in seen:
                raise CleanupError("IMAP FETCH returned an unexpected or duplicate UID")
            seen.add(value)
            matched = rules.matches(row[1], decode)
            if matched:
                matches.append((value, *matched))
        scanned += len(seen)
    return scanned, matches


def move_to_trash(mailbox, uids):
    capabilities = {item.decode("ascii").upper() if isinstance(item, bytes) else item.upper() for item in mailbox.capabilities}
    if uids and not ({"MOVE", "UIDPLUS"} & capabilities):
        raise CleanupError("the server supports neither MOVE nor targeted UID EXPUNGE; mail was left in INBOX")
    for start in range(0, len(uids), 200):
        selected = ",".join(uids[start:start + 200])
        if "MOVE" in capabilities:
            checked("MOVE", mailbox.uid("MOVE", selected, "Trash"))
        else:
            checked("COPY", mailbox.uid("COPY", selected, "Trash"))
            checked("STORE", mailbox.uid("STORE", selected, "+FLAGS.SILENT", r"(\Deleted)"))
            checked("EXPUNGE", mailbox.uid("EXPUNGE", selected))


def shown(text, width):
    """A header as one short line: the sender's text is data to look at, so nothing in it moves the cursor or the reader."""
    return "".join(c if c.isprintable() else " " for c in text)[:width]


def report(matches):
    """What a preview prints of one folder: its messages by address, then the first 60 of them."""
    for alias, count in collections.Counter(alias for _, alias, _, _ in matches).most_common():
        print(f"  {count:5d}  {shown(alias, 60)}")
    for uid, alias, sender, subject in matches[:60]:
        print(f"    UID {uid}  to {shown(alias, 40)}  from {shown(sender, 40)}  {shown(subject, 60)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="move matched INBOX messages to Trash (default: report only)")
    args = parser.parse_args(argv)
    print(f"{datetime.now(timezone.utc).isoformat()} alias cleanup start", flush=True)
    mailbox = None
    result = 1
    try:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _lib import CONFIG, connect, dec
        rules = AliasRules(CONFIG.get("catchall", {}))
        mailbox, _ = connect(select_inbox=False)
        for folder in ["INBOX", *rules.review]:
            move = args.apply and folder == "INBOX"
            total, matches = scan(mailbox, folder, move, rules, dec)
            if move:
                move_to_trash(mailbox, [uid for uid, *_ in matches])
            action = "moved to Trash" if move else "matched for review"
            print(f"{folder}: {len(matches)} {action} of {total} scanned", flush=True)
            if not args.apply:  # a scheduled run's log holds counts alone
                report(matches)
        result = 0
    except (socket.timeout, TimeoutError):
        print("IMAP timed out; this run stopped", file=sys.stderr)
    except (CleanupError, re.error, imaplib.IMAP4.error, OSError, SystemExit) as exc:
        print(" ".join(str(exc).splitlines()), file=sys.stderr)
    finally:
        if mailbox is not None:
            try:
                status, _ = mailbox.logout()
                if status not in ("BYE", "OK"):
                    raise CleanupError("IMAP LOGOUT failed")
            except (CleanupError, imaplib.IMAP4.error, OSError, SystemExit):
                if result == 0:
                    print("IMAP LOGOUT did not complete", file=sys.stderr)
                result = 1
        print(f"{datetime.now(timezone.utc).isoformat()} alias cleanup end, exit {result}", flush=True)
    return result


if __name__ == "__main__":
    sys.exit(main())
