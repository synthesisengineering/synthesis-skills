"""The scheduled alias purge with the engine it runs on and Python's own imaplib, against a mail server of this test's own on a
local socket: what it moves, what it leaves, and what it says when the server fails. Every address and message is made up."""
import base64
import imaplib
import importlib.util
import re
import socket
import sys
import threading
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PURGE = "icloud_catchall_alias_purge.py"


class Server:
    """Enough of IMAP4rev1 with UIDPLUS and MOVE for the engine: folders of raw header blocks, kept by UID."""

    def __init__(self, folders, capabilities="IMAP4rev1 UIDPLUS MOVE", quirk=None):
        self.folders = {name: dict(mail) for name, mail in folders.items()}
        self.folders.setdefault("Trash", {})
        self.capabilities, self.quirk, self.log, self.next = capabilities, quirk or {}, [], 9000
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn, conn.makefile("rwb") as wire:
                try:
                    self.talk(wire)
                except (OSError, ValueError):
                    pass

    def talk(self, wire):
        folder, deleted = None, set()

        def say(text):
            wire.write(text if isinstance(text, bytes) else text.encode("utf-8"))
            wire.write(b"\r\n")
        say("* OK ready")
        wire.flush()
        for line in wire:
            tag, _, rest = line.decode("utf-8", "replace").rstrip("\r\n").partition(" ")
            self.log.append(re.sub(r"^LOGIN .*", "LOGIN ...", rest))
            words = rest.split(" ")
            verb = " ".join(words[:2]).upper() if words[0].upper() == "UID" else words[0].upper()
            quirk = self.quirk.get(verb)
            if quirk == "hang up":
                return
            if isinstance(quirk, str):
                say(f"{tag} {quirk}")
            elif verb == "CAPABILITY":
                say(f"* CAPABILITY {self.capabilities}")
                say(f"{tag} OK done")
            elif verb in ("SELECT", "EXAMINE"):
                name = rest.split(" ", 1)[1].strip('"')
                if name in self.folders:
                    folder = name
                    say(f"* {len(self.folders[name])} EXISTS")
                    say(f"{tag} OK [{'READ-ONLY' if verb == 'EXAMINE' else 'READ-WRITE'}] done")
                else:
                    say(f"{tag} NO no such folder")
            elif verb == "UID SEARCH":
                say("* SEARCH " + " ".join(self.folders[folder]))
                say(f"{tag} OK done")
            elif verb == "UID FETCH":
                for n, uid in enumerate(words[2].split(","), 1):
                    if uid in self.folders[folder]:
                        head = self.folders[folder][uid]
                        if callable(quirk) and quirk(uid, n, head, say):
                            continue
                        say(b"* %d FETCH (UID %s BODY[HEADER.FIELDS (FROM TO CC SUBJECT)] {%d}\r\n%s)" % (n, uid.encode(), len(head), head))
                say(f"{tag} OK done")
            elif verb in ("UID MOVE", "UID COPY"):
                into = words[3].strip('"')
                if into not in self.folders:
                    say(f"{tag} NO [TRYCREATE] no such folder")
                else:
                    for uid in words[2].split(","):
                        if uid in self.folders[folder]:
                            self.next += 1
                            self.folders[into][str(self.next)] = self.folders[folder][uid]
                            if verb == "UID MOVE":
                                del self.folders[folder][uid]
                    say(f"{tag} OK done")
            elif verb == "UID STORE":
                deleted |= set(words[2].split(","))
                say(f"{tag} OK done")
            elif verb == "UID EXPUNGE":
                for uid in words[2].split(","):
                    if uid in deleted:
                        self.folders[folder].pop(uid, None)
                say(f"{tag} OK done")
            elif verb == "LOGOUT":
                say("* BYE bye")
                say(f"{tag} OK done")
                wire.flush()
                return
            else:
                say(f"{tag} OK done")
            wire.flush()


def head(to, subject="Catalog", cc="", sender="Shop <offers@shop.example>"):
    """A header block as a server gives it: bytes as they came, in the order the message has them."""
    text = f"From: {sender}\r\nTo: {to}\r\n" + (f"Cc: {cc}\r\n" if cc else "")
    return text.encode("utf-8") + b"Subject: " + (subject if isinstance(subject, bytes) else subject.encode("utf-8")) + b"\r\n\r\n"


CONFIG = """imap:
  host: 127.0.0.1
  user_candidates: [reader@example.com, reader-two@example.com]
catchall:
  domains: [example.com]
  spare_recipients: [spare@example.com]
  alias_allowlist: [member@example.com]
  alias_allow_pattern: '^edition-[0-9]+@example\\.com$'
  spare_subject_keywords: [family-domain.com]
  review_folders: []
"""


@pytest.fixture
def run(tmp_path, monkeypatch, capfd):
    """run(folders, words, config, ...) -> (exit, stdout, stderr, the server): the program in this process, its one
    difference from a scheduled run a plain socket to the test's server."""
    def start(folders, words=("--apply",), config=CONFIG, capabilities="IMAP4rev1 UIDPLUS MOVE", quirk=None):
        server = Server(folders, capabilities, quirk)
        file = tmp_path / "config.yaml"
        file.write_text(config, encoding="utf-8")
        monkeypatch.setenv("SYNTHESIS_INBOX_CONFIG", str(file))
        monkeypatch.setenv("HOME", str(tmp_path))

        def loaded(name, script):
            spec = importlib.util.spec_from_file_location(name, SCRIPTS / script)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        engine = loaded("_lib", "_lib.py")

        class Plain(imaplib.IMAP4):
            def __init__(self, host, **options):
                super().__init__("127.0.0.1", server.port, timeout=10)
        monkeypatch.setattr(engine, "_Bounded", Plain)
        monkeypatch.setattr(engine, "_ssl_context", lambda: None)
        monkeypatch.setattr(engine, "get_password", lambda: "manufactured")
        monkeypatch.setitem(sys.modules, "_lib", engine)
        purge = loaded("purge", PURGE)
        capfd.readouterr()
        code = purge.main(list(words))
        said = capfd.readouterr()
        server.sock.close()
        return code, said.out, said.err, server
    return start


def b64(data):
    return "=?utf-8?B?" + base64.b64encode(data).decode() + "?="


KEPT = {  # each names an address or a word the rules keep
    "an allowed address": head("member@example.com"),
    "an allowed address among others": head("unused@example.com, Jane <member@example.com>"),
    "an allowed address in Cc": head("unused@example.com", cc="member@example.com"),
    "folded, the allowed one last": head(",\r\n ".join([f"unused{n}@example.com" for n in range(40)] + ["member@example.com"])),
    "an encoded name that holds a comma": head("=?utf-8?q?Doe=2C_J=C3=B6rg?= <member@example.com>, unused@example.com"),
    "a raw UTF-8 name": head("Jörg Doe <member@example.com>, unused@example.com"),
    "a group": head("Team: unused@example.com, member@example.com;"),
    "a second To header": head("unused@example.com\r\nTo: member@example.com"),
    "upper case": head("Member@Example.COM"),
    "the pattern": head("edition-12@example.com"),
    "a keyword": head("unused@example.com", "Renew FAMILY-domain.com now"),
    "an encoded keyword": head("unused@example.com", b64("Renew family-domain.com, café".encode())),
    "an encoded keyword in two words": head("unused@example.com", b64("Renew family-dom".encode()) + "\r\n " + b64("ain.com, café".encode())),
    "a folded keyword's line": head("unused@example.com", "A long subject that goes on\r\n and names family-domain.com at its end"),
    "no address of the domain": head("someone@elsewhere.example"),
    "no recipient at all": b"From: a@b.example\r\nSubject: x\r\n\r\n",
    "undisclosed": head("undisclosed-recipients:;"),
}


@pytest.mark.parametrize("name", list(KEPT))
def test_what_the_rules_keep_stays(run, name):
    code, out, err, server = run({"INBOX": {"1": KEPT[name], "2": head("unused@example.com")}})
    assert code == 0 and "1" in server.folders["INBOX"], out + err
    assert "2" not in server.folders["INBOX"] and len(server.folders["Trash"]) == 1


ACCENTED = CONFIG.replace("[family-domain.com]", "[façade]").replace("[member@example.com]", "[jörg@example.com]")
KEPT_ACCENTED = {
    "an encoded subject": head("unused@example.com", b64("Neue Façade".encode())),
    "a raw UTF-8 subject": head("unused@example.com", "Neue Façade"),
    "a raw Latin-1 subject": head("unused@example.com", "Neue Façade".encode("latin-1")),
    "a raw UTF-8 address": head("jörg@example.com"),
}


@pytest.mark.parametrize("name", list(KEPT_ACCENTED))
def test_what_a_rule_with_an_accent_keeps_stays(run, name):
    code, out, err, server = run({"INBOX": {"1": KEPT_ACCENTED[name]}}, config=ACCENTED)
    assert code == 0 and "1" in server.folders["INBOX"], out + err


BROKEN = {
    "one byte that is not UTF-8, in Q": head("unused@example.com", "=?utf-8?Q?Renew_family-domain.com=2C_caf=E9?="),
    "one byte that is not UTF-8, in B": head("unused@example.com", b64(b"Renew family-domain.com, caf\xe9")),
    "a character cut in half at the end, in B": head("unused@example.com", b64("Renew family-domain.com, café".encode()[:-1])),
    "a charset Python has no name for, in B": head("unused@example.com", b64(b"Renew family-domain.com").replace("utf-8", "x-unknown")),
    "Hebrew mail's usual charset": head("unused@example.com", b64("family-domain.com \u05d7\u05d9\u05d3\u05d5\u05e9".encode("iso-8859-8")).replace("utf-8", "iso-8859-8-i")),
    "Chinese mail marked gb2312 with one character of gbk": head("unused@example.com", b64("family-domain.com \u7eed\u8d39\u9555".encode("gbk")).replace("utf-8", "gb2312")),
}


@pytest.mark.parametrize("name", list(BROKEN))
def test_a_keyword_in_a_subject_that_does_not_decode_whole_keeps_it(run, name):
    code, out, err, server = run({"INBOX": {"1": BROKEN[name]}})
    assert code == 0 and "1" in server.folders["INBOX"], out + err


def test_a_spare_recipient_of_another_domain_keeps_a_message(run):
    config = CONFIG.replace("[spare@example.com]", "[reader@elsewhere.example]")
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com", cc="reader@elsewhere.example")}}, config=config)
    assert code == 0 and "1" in server.folders["INBOX"], out + err


def test_the_purge_goes_by_the_address_and_never_opens_the_sender_rules(run, tmp_path):
    """A sender on never_touch is not held here: the documents say so. The rules a session may write are not what a scheduled job goes by."""
    rules = tmp_path / ".synthesis" / "inbox-cleanup" / "rules.yaml"
    rules.parent.mkdir(parents=True)
    rules.write_text("never_touch: [this is no manifest\n", encoding="utf-8")  # one that cannot be read stops every reader of it
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com", sender="Bank <alerts@bank.example>"), "2": head("member@example.com")}})
    assert code == 0 and list(server.folders["INBOX"]) == ["2"], out + err
    said = (SCRIPTS.parent / "references" / "workflow.md").read_text(encoding="utf-8")
    assert "It opens no `rules.yaml`, so `never_touch` does not hold a message here" in said


@pytest.mark.parametrize("folder, sent", [("Überprüfen", '"&ANw-berpr&APw-fen"'), ("Review Shelf", '"Review Shelf"'), ("A & B", '"A &- B"')])
def test_a_review_folder_is_asked_for_by_the_name_imap_gives_it(run, folder, sent):
    config = CONFIG.replace("review_folders: []", f"review_folders: ['{folder}']")
    code, out, err, server = run({"INBOX": {}, sent.strip('"'): {"1": head("unused@example.com")}}, config=config)
    assert code == 0 and f"{folder}: 1 matched for review of 1 scanned" in out, out + err
    assert f"EXAMINE {sent}" in server.log and len(server.folders[sent.strip('"')]) == 1
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com")}}, config=config)  # none by that name
    assert code == 1 and len(err.strip().splitlines()) == 1 and "Traceback" not in err, err


FAILURES = {
    "SEARCH refused": ("UID SEARCH", "NO busy"), "FETCH refused": ("UID FETCH", "NO busy"), "MOVE refused": ("UID MOVE", "NO [TRYCREATE] none"),
    "MOVE is bad": ("UID MOVE", "BAD no"), "hang up at FETCH": ("UID FETCH", "hang up"), "hang up at MOVE": ("UID MOVE", "hang up"),
    "hang up at SEARCH": ("UID SEARCH", "hang up"), "hang up at LOGOUT": ("LOGOUT", "hang up"), "LOGIN refused": ("LOGIN", "NO [AUTHENTICATIONFAILED] no"),
}


@pytest.mark.parametrize("name", list(FAILURES))
def test_a_failure_is_never_reported_as_success(run, name):
    verb, answer = FAILURES[name]
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com"), "2": head("member@example.com")}}, quirk={verb: answer})
    assert code == 1 and err.strip() and "Traceback" not in err and "2" in server.folders["INBOX"], out + err
    assert "end, exit 1" in out


def test_no_trash_folder_loses_nothing(run):
    server_folders = {"INBOX": {"1": head("unused@example.com")}}
    code, out, err, server = run(server_folders, quirk={"UID MOVE": "NO [TRYCREATE] no such folder"})
    assert code == 1 and "1" in server.folders["INBOX"]
    code, out, err, server = run(server_folders, capabilities="IMAP4rev1 UIDPLUS", quirk={"UID COPY": "NO [TRYCREATE] no such folder"})
    assert code == 1 and "1" in server.folders["INBOX"] and not any(r.startswith(("UID STORE", "UID EXPUNGE")) for r in server.log)


@pytest.mark.parametrize("how", ["a quoted empty header", "NIL", "the UID after the text"])
def test_a_reply_of_another_shape_moves_nothing_it_could_not_read(run, how):
    said = {"a quoted empty header": b'* %d FETCH (UID %s BODY[HEADER.FIELDS (FROM TO CC SUBJECT)] "")',
            "NIL": b"* %d FETCH (UID %s BODY[HEADER.FIELDS (FROM TO CC SUBJECT)] NIL)"}

    def quirk(uid, n, text, say):
        if uid == "1":
            say(said[how] % (n, uid.encode()) if how in said else b"* %d FETCH (BODY[HEADER.FIELDS (FROM TO CC SUBJECT)] {%d}\r\n%s UID %s)" % (
                n, len(text), text, uid.encode()))
        return uid == "1"
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com"), "2": head("unused@example.com")}}, quirk={"UID FETCH": quirk})
    if how in said:  # a message with no such header at all: it is left where it is, and the count shows it was not read
        assert code == 0 and set(server.folders["INBOX"]) == {"1"} and "INBOX: 1 moved to Trash of 1 scanned" in out, out + err
    else:
        assert code == 1 and err.strip() and set(server.folders["INBOX"]) == {"1", "2"}, out + err


def test_an_error_names_no_address_and_prints_no_control_character(run):
    for quirk in ({"LOGIN": "NO [AUTHENTICATIONFAILED] no"}, {"UID MOVE": "BAD \x1b[2J gone"}):
        code, out, err, server = run({"INBOX": {"1": head("unused@example.com")}}, quirk=quirk)
        assert code == 1 and err.strip() and "@" not in out + err and "\x1b" not in out + err, err


def test_the_log_of_an_ordinary_run_holds_counts_alone(run):
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com")}})
    assert code == 0 and not err and "@" not in out and "shop" not in out.lower() and "INBOX: 1 moved to Trash of 1 scanned" in out


def test_a_preview_moves_nothing_and_prints_no_control_or_direction_character(run):
    text = b64("A\x1b[2J\x07 B\u202egnp.exe C\u200bD\u2028E \x9b31m Façade".encode())
    code, out, err, server = run({"INBOX": {"1": head("unused@example.com", text, sender=text + " <x@y.example>")}}, words=())
    assert code == 0 and "Façade" in out and all(c.isprintable() or c == "\n" for c in out)
    assert not [said for said in server.log if said.startswith(("UID MOVE", "UID STORE", "SELECT"))]
