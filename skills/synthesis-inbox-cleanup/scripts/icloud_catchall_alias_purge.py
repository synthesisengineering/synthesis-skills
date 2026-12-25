#!/usr/bin/env python3
"""Report unrecognized catch-all aliases, or move matching INBOX messages to Trash."""
import argparse
import base64
import collections
import email
import imaplib
import re
import socket
import sys
import unicodedata
from datetime import datetime, timezone
from email.errors import HeaderParseError
from email.header import decode_header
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


WORD = r"=\?[^?\s]+\?[bqBQ]\?(?:[^?\r\n]|\?(?!=)){0,998}\?="  # an encoded word, no longer than a line of mail may be


def decoded(value):
    """A header's text. Each run of encoded words is read by itself, and a byte its character set has no letter for shows as a mark, so
    one broken letter hides no kept word: the library's own reading gives up on the whole line."""
    def read(run):
        try:
            parts = decode_header(run)
        except HeaderParseError:  # one word of the run is no base64: the others are read without it
            words = re.findall(WORD, run)
            return "".join(map(read, words)) if len(words) > 1 else run
        out = ""
        for part, charset in parts:
            try:
                out += part if isinstance(part, str) else part.decode((charset or "latin-1").partition("*")[0], "replace")
            except (LookupError, ValueError):  # no such character set, or a name no codec reads mail with (`undefined`, `idna`)
                out += part.decode("latin-1")
        return out
    return re.sub(rf"(?:{WORD}\s*)+", lambda run: read(run[0]), value)


def addresses(line):
    """The addresses a header line sends to or from, read in one pass. email.utils refuses a whole line for one stray comma, or for an
    address that stands unquoted as a name."""
    line = re.sub(r'(?s)"(?:[^"\\]|\\.?)*(?:"|\Z)|\([^()]*(?:\)|\Z)', " ", line.lower())  # a quoted name or a note is no address
    parts = [part.rpartition("<")[2].partition(">")[0] for part in re.split("[,;:]", line)]
    return [word for part in parts for word in part.split() if "@" in word]


def plain(value):
    """A subject or a kept word to compare: one form of each letter, and one space for a fold, a hard space or several."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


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
        self.spare_words = [plain(s) for s in strings(config, "spare_subject_keywords")]
        self.review = list(dict.fromkeys(f for f in strings(config, "review_folders") if f.upper() != "INBOX"))

    def matches(self, headers):
        """(the catch-all address, the sender, the subject) of a message no rule keeps, else None. An address in use keeps a message
        wherever it stands on the To and Cc lines, in a name or a broken part too."""
        raw = re.sub(r"\r(?!\n)", " ", text(headers))  # a bare CR ends no line, and a blank before the colon ends no header's name
        message = email.message_from_string(re.sub(r"(?m)^([A-Za-z-]+)[ \t]+:", r"\1:", raw))
        lines = [decoded(h) for key in ("To", "Cc") for h in message.get_all(key, [])]
        subject = " ".join(decoded(h) for h in message.get_all("Subject", []))
        sent = [a for line in lines for a in addresses(line)]
        joined = re.sub(r'"?\s{0,9}@\s{0,9}', "@", " ".join(lines).lower())  # `"dana"@example.com` and `dana @example.com` are Dana's too
        written = [word.strip("'.") for word in re.split(r'[\s<>()"\[\],;:]+', joined)]
        here = [a for a in sent if a.rpartition("@")[2] in self.domains]
        if not here or any(a in self.allow or (self.pattern and a.rpartition("@")[2] in self.domains and self.pattern.match(a))
                           for a in sent + written) or any(word in plain(subject) for word in self.spare_words):
            return None
        return here[0], [*addresses(decoded(message.get("From", ""))), ""][0], subject


def checked(command, answer):
    status, rows = answer
    if status != "OK":
        raise CleanupError(f"IMAP {command} failed; this run stopped")
    return rows


def folder_argument(folder):
    """A folder's name as IMAP sends it: letters outside ASCII in its own form of UTF-7 (RFC 3501, 5.1.3), quoted where needed."""
    folder = re.sub(r"[^\x20-\x7e]+", lambda run: "&" + base64.b64encode(run[0].encode("utf-16-be")).decode("ascii").rstrip("=").replace(
        "/", ",") + "-", folder.replace("&", "&-"))
    if re.fullmatch(r"[A-Za-z0-9_.-]+", folder):
        return folder
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def scan(mailbox, folder, writable, rules):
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
            matched = rules.matches(row[1])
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
    parser.add_argument("--check", action="store_true", help="read the rules as this run would and stop, before any sign-in")
    args = parser.parse_args(argv)
    print(f"{datetime.now(timezone.utc).isoformat()} alias cleanup start", flush=True)
    mailbox = None
    result = 1
    try:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _lib import CONFIG, connect
        rules = AliasRules(CONFIG.get("catchall", {}))
        if args.apply and not (rules.allow or rules.pattern):
            raise CleanupError("catchall names no address in use, so --apply would take every message to the domain: "
                               "fill alias_allowlist or alias_allow_pattern from what a run without --apply lists")
        if not args.check:
            mailbox, _ = connect(select_inbox=False)
        for folder in [] if args.check else ["INBOX", *rules.review]:
            move = args.apply and folder == "INBOX"
            total, matches = scan(mailbox, folder, move, rules)
            if move:
                move_to_trash(mailbox, [uid for uid, *_ in matches])
            action = "moved to Trash" if move else "matched for review"
            print(f"{folder}: {len(matches)} {action} of {total} scanned", flush=True)
            if not args.apply:  # a scheduled run's log holds counts alone
                report(matches)
        result = 0
    except (socket.timeout, TimeoutError):
        print("IMAP timed out; this run stopped", file=sys.stderr)
    except (ValueError, re.error, imaplib.IMAP4.error, OSError, SystemExit) as exc:
        print(shown(str(exc), 300), file=sys.stderr)
    finally:
        if mailbox is not None:
            try:
                status, _ = mailbox.logout()
                if status not in ("BYE", "OK"):
                    raise CleanupError("IMAP LOGOUT failed")
            except (ValueError, imaplib.IMAP4.error, OSError, SystemExit):
                if result == 0:
                    print("IMAP LOGOUT did not complete", file=sys.stderr)
                result = 1
        print(f"{datetime.now(timezone.utc).isoformat()} alias cleanup end, exit {result}", flush=True)
    return result


if __name__ == "__main__":
    sys.exit(main())
