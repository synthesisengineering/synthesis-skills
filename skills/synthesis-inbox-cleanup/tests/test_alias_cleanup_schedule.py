"""The scheduled recipient cleanup, exercised with manufactured messages and an offline mailbox."""
import base64
import importlib.util
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
PURGE = "icloud_catchall_alias_purge.py"
AGENT = "catchall_purge_agent.py"
LABEL = "com.synthesis.inbox-cleanup.catchall-purge"


def load(name):
    path = SCRIPTS / name
    assert path.is_file(), f"Missing {name}"
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def message(to, subject="Catalog", cc=""):
    return f"From: Shop <offers@shop.example>\r\nTo: {to}\r\nCc: {cc}\r\nSubject: {subject}\r\n\r\n".encode()


class Mailbox:
    def __init__(self):
        self.capabilities = (b"IMAP4rev1", b"MOVE", b"UIDPLUS")
        self.mail = {
            "INBOX": {
                "1": message("member@example.com"),
                "2": message("edition-7@example.com"),
                "3": message("unused@example.com", "Keep the Sample"),
                "4": message("external@elsewhere.example"),
                "5": message("unused@example.com", cc="spare@example.com"),
                "6": message("unused@example.com"),
            },
            "Review Shelf": {"12": message("alternate@example.com")},
        }
        self.calls = []
        self.fail = None

    def select(self, folder, readonly=False):
        self.folder = folder.strip('"')
        self.calls.append(("SELECT", self.folder, readonly))
        return ("NO", [b"unavailable"]) if self.fail == "SELECT" else ("OK", [b"1"])

    def uid(self, command, *args):
        self.calls.append((command, self.folder, *args))
        if command == self.fail:
            return "NO", [b"operation failed"]
        rows = self.mail[self.folder]
        if command == "SEARCH":
            return "OK", [" ".join(rows).encode()]
        if command == "FETCH":
            return "OK", [(f"1 (UID {key} BODY[HEADER]".encode(), rows[key]) for key in args[0].split(",")]
        assert command in ("MOVE", "COPY", "STORE", "EXPUNGE"), command
        return "OK", [b"done"]

    def logout(self):
        self.calls.append(("LOGOUT",))
        return "BYE", [b"done"]


@pytest.fixture
def mock_mail(monkeypatch):
    module = load(PURGE)
    box = Mailbox()
    policy = {"domains": ["example.com"], "spare_recipients": ["spare@example.com"],
              "alias_allowlist": ["member@example.com"], "alias_allow_pattern": r"^edition-\d+@example\.com$",
              "spare_subject_keywords": ["the sample"], "review_folders": ["Review Shelf"]}
    def connect(*, select_inbox):
        assert select_inbox is False
        return box, "reader@example.com"
    engine = SimpleNamespace(CONFIG={"catchall": policy}, connect=connect)
    monkeypatch.setitem(sys.modules, "_lib", engine)
    return module, box, engine


def modifications(box):
    return [row for row in box.calls if row[0] in ("MOVE", "COPY", "STORE", "EXPUNGE")]


def test_dry_run_reports_both_folders_and_selects_each_read_only(mock_mail, capsys):
    module, box, _ = mock_mail
    assert module.main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "start" in lines[0].lower() and "end" in lines[-1].lower()
    assert any("INBOX" in line and "1" in line for line in lines)
    assert any("Review Shelf" in line and "1" in line for line in lines)
    assert [row for row in box.calls if row[0] == "SELECT"] == [
        ("SELECT", "INBOX", True), ("SELECT", "Review Shelf", True)]
    assert not modifications(box)


def test_a_preview_lists_what_it_would_move_and_a_scheduled_run_logs_counts_alone(mock_mail, capsys):
    """The person allows or spares an address by what a preview shows. A subject is another person's text: one line of it."""
    module, box, _ = mock_mail
    box.mail["INBOX"]["7"] = message("unused@example.com", "Sale\x1b[2J ends " + "soon " * 40)
    assert module.main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    at = lines.index("INBOX: 2 matched for review of 7 scanned")
    assert lines[at + 1] == "      2  unused@example.com"
    assert lines[at + 2] == "    UID 6  to unused@example.com  from offers@shop.example  Catalog"
    assert lines[at + 3].startswith("    UID 7  to unused@example.com  from offers@shop.example  Sale [2J ends soon") and len(lines[at + 3]) < 140
    assert "alternate@example.com" in lines[at + 5]
    assert module.main(["--apply"]) == 0
    logged = capsys.readouterr().out
    assert "INBOX: 2 moved to Trash of 7 scanned" in logged and "unused@" not in logged and "shop.example" not in logged


def test_apply_moves_only_the_matching_inbox_uid_and_keeps_review_read_only(mock_mail):
    module, box, _ = mock_mail
    assert module.main(["--apply"]) == 0
    assert modifications(box) == [("MOVE", "INBOX", "6", "Trash")]
    assert ("SELECT", "Review Shelf", True) in box.calls
    assert box.calls[-1] == ("LOGOUT",)


def in_base64(text, charset="utf-8", said=None):
    return f"=?{said or charset}?B?{base64.b64encode(text if isinstance(text, bytes) else text.encode(charset)).decode()}?="


SENT = {
    "utf-8": "Passeport à renouveler".encode(), "latin-1": "Passeport à renouveler".encode("latin-1"),
    "cut inside a letter": "Zoë: passeport à renouveler avant le 3 févr".encode()[:-3],
    "beside encoded words": "Zoë: =?utf-8?q?Passe?= =?UTF-8?Q?port_=C3=A0_renouveler?=".encode("latin-1"),
    "encoded, a byte that is no letter": b"=?utf-8?Q?Passeport_=C3=A0_renouveler=2C_caf=E9?=",
    "encoded, cut inside a letter": in_base64("Passeport à renouveler, café".encode()[:-1]).encode(),
    "encoded, a question mark and a space left as they were": b"=?utf-8?Q?Vous? Passeport_=C3=A0 renouveler??=",
    "encoded, a language beside the character set": b"=?utf-8*fr?Q?Passeport_=C3=A0_renouveler?=",
    "encoded, one word of it broken": b"=?utf-8?B?abcde?= =?utf-8?Q?Passeport_=C3=A0_renouveler?=",
    "split inside a letter": f"{in_base64('Passeport à'.encode()[:-1])}\r\n {in_base64('à renouveler'.encode()[1:])}".encode(),
}


@pytest.mark.parametrize("sent", list(SENT))
def test_a_kept_word_with_an_accent_is_found_however_the_subject_was_sent(mock_mail, sent):
    module, box, engine = mock_mail
    engine.CONFIG["catchall"]["spare_subject_keywords"] = ["passeport à renouveler"]
    sent = SENT[sent]
    box.mail["INBOX"] = {"8": message("unused@example.com", "@").replace(b"@\r\n\r\n", sent + b"\r\n\r\n"),
                         "9": message("unused@example.com", "Zoë")}
    assert module.main(["--apply"]) == 0
    assert modifications(box) == [("MOVE", "INBOX", "9", "Trash")]


@pytest.mark.parametrize("subject", [
    in_base64(b"Ordering the sample", said="x-unknown"), in_base64("the sample \u05d7\u05d9", "iso-8859-8", "iso-8859-8-i"),
    in_base64("the sample \u7eed\u8d39\u9555", "gbk", "gb2312")], ids=["no such character set", "Hebrew mail's", "gbk sent as gb2312"])
def test_a_kept_word_shows_in_a_subject_whose_other_letters_do_not_decode(mock_mail, subject):
    module, box, _ = mock_mail
    box.mail["INBOX"] = {"8": message("unused@example.com", subject)}
    assert module.main(["--apply"]) == 0
    assert not modifications(box)


@pytest.mark.parametrize("line, moved", [
    ("Shop <unused@example.com>,", True), ("unused@example.com <unused@example.com>", True), ("Shop <unused@example.com> (note", True),
    ("<unused@example.com", True), ("Team: unused@example.com;", True), ("=?utf-8?q?Pant=2C_Dana?= <UNUSED@Example.com>", True),
    ("external@elsewhere.example,\r\n unused@example.com", True), ("external@elsewhere.example\r\nTo: unused@example.com", True),
    ('"unused@example.com" <external@elsewhere.example>', False), ("unused@example.com <external@elsewhere.example>", False),
    ("external@elsewhere.example (unused@example.com)", False), ("undisclosed-recipients:;", False), ("unused@sub.example.com", False),
    ("unused@example.com\r\nTo: member@example.com", False), ("unused@example.com, Dana (home <member@example.com>", False),
    ('unused@example.com, "Dana <member@example.com>, "x" <y@example.com>', False),
    ("unused@example.com, Dana <dana@elsewhere.example>", False)])
def test_an_address_line_is_read_as_it_was_written(mock_mail, line, moved):
    """A line one comma too long still tells whom it was sent to, and an address that is kept keeps the message wherever it stands,
    one of another domain too."""
    module, box, engine = mock_mail
    engine.CONFIG["catchall"]["spare_recipients"].append("Dana@elsewhere.example")
    box.mail["INBOX"] = {"8": message(line)}
    assert module.main(["--apply"]) == 0
    assert modifications(box) == ([("MOVE", "INBOX", "8", "Trash")] if moved else [])


KEPT = {
    "folded inside the kept word": message("unused@example.com", "This parcel of last week holds the\r\n sample"),
    "a hard space in it": message("unused@example.com", "Keep the\u00a0sample"),
    "two spaces in it": message("unused@example.com", "Keep the  sample"),
    "a letter in its other form": message("unused@example.com", "cafe\u0301 news"),
    "a bare CR": message("unused@example.com", "Keep\rthe sample"),
    "a blank before the colon": message("unused@example.com", "the sample").replace(b"Subject:", b"Subject :"),
    "a second subject": message("unused@example.com", "Catalog\r\nSubject: the sample"),
    "an address in use in quotes": message("'member@example.com', unused@example.com"),
    "its first part in quotes": message('unused@example.com, "member"@example.com'),
    "a blank at its @": message("unused@example.com, member @example.com"),
    "a dot after it": message("unused@example.com, member@example.com."),
}


@pytest.mark.parametrize("name", list(KEPT))
def test_mail_the_rules_keep_stays_however_it_was_written(mock_mail, name):
    module, box, engine = mock_mail
    engine.CONFIG["catchall"]["spare_subject_keywords"].append("Café news")
    box.mail["INBOX"] = {"8": KEPT[name], "9": message("unused@example.com", "Samples of the café's news")}
    assert module.main(["--apply"]) == 0
    assert modifications(box) == [("MOVE", "INBOX", "9", "Trash")]


@pytest.mark.parametrize("name", ["undefined", "idna", "punycode", "a\0b"])
def test_no_character_set_a_stranger_can_name_ends_a_run(mock_mail, name):
    module, box, _ = mock_mail
    box.mail["INBOX"] = {"8": message("unused@example.com", f"=?{name}?Q?Hello?=")}
    assert module.main(["--apply"]) == 0
    assert modifications(box) == [("MOVE", "INBOX", "8", "Trash")]


def test_no_header_a_stranger_can_write_holds_up_the_schedule():
    module, begun = load(PURGE), time.monotonic()
    for part in ('"\\"', '"', "(", "(\\(", "<", "< ", "a", "a@", " ", "=?", ",", "=?a?q?", "=?a?q??=", "=?a?b?abcde?= "):
        module.addresses(module.decoded(part * (200_000 // len(part))))
    assert time.monotonic() - begun < 20  # well under a second; a pattern that starts again at each character needs minutes


def test_scan_counts_only_headers_received_after_search(mock_mail, monkeypatch, capsys):
    module, box, _ = mock_mail
    uid = box.uid
    def missing_header(command, *args):
        status, rows = uid(command, *args)
        if command == "FETCH" and box.folder == "INBOX":
            rows = [row for row in rows if b"UID 2 " not in row[0]]
        return status, rows
    monkeypatch.setattr(box, "uid", missing_header)
    assert module.main([]) == 0
    assert "INBOX: 1 matched for review of 5 scanned" in capsys.readouterr().out


def test_uidplus_fallback_operates_only_on_the_selected_uids(mock_mail):
    module, box, _ = mock_mail
    box.capabilities = (b"UIDPLUS",)
    assert module.main(["--apply"]) == 0
    calls = modifications(box)
    assert [(r[0], r[1], r[2]) for r in calls] == [(c, "INBOX", "6") for c in ("COPY", "STORE", "EXPUNGE")]
    assert calls[0][-1] == "Trash" and r"\Deleted" in calls[1][-1]


@pytest.mark.parametrize("failed", ["SELECT", "SEARCH", "FETCH", "MOVE", "COPY", "STORE", "EXPUNGE"])
def test_failed_imap_status_stops_before_any_subsequent_mail_operation(mock_mail, failed, capsys):
    module, box, _ = mock_mail
    box.fail = failed
    if failed in ("COPY", "STORE", "EXPUNGE"):
        box.capabilities = (b"UIDPLUS",)
    assert module.main(["--apply"]) != 0
    failed_at = next(i for i, row in enumerate(box.calls) if row[0] == failed)
    assert all(row[0] == "LOGOUT" for row in box.calls[failed_at + 1:])
    assert failed.lower() in capsys.readouterr().err.lower()


def test_no_targeted_expunge_support_preserves_all_messages(mock_mail):
    module, box, _ = mock_mail
    box.capabilities = (b"IMAP4rev1",)
    assert module.main(["--apply"]) != 0
    assert not modifications(box)


def test_empty_domains_and_invalid_recipient_rules_stop_before_connect(mock_mail):
    module, box, engine = mock_mail
    engine.connect = lambda **kw: pytest.fail("must validate before connecting")
    for policy in ({"domains": []}, {"domains": ["example.com"], "alias_allow_pattern": "["},
                   {"domains": ["example.com"], "alias_allowlist": "some@example.com"}):
        engine.CONFIG["catchall"] = policy
        assert module.main(["--apply"]) != 0
    assert not box.calls


def test_a_run_that_keeps_no_address_moves_nothing_and_a_preview_of_it_still_lists_the_mail(mock_mail, capsys):
    """How an allowlist is begun: a run without --apply lists the addresses written to, and --apply waits until some are kept."""
    module, box, engine = mock_mail
    engine.CONFIG["catchall"] = {"domains": ["example.com"]}
    assert module.main(["--apply"]) == 1 and not box.calls
    assert "alias_allowlist" in capsys.readouterr().err
    assert module.main([]) == 0
    assert "member@example.com" in capsys.readouterr().out and not modifications(box)


def test_the_check_reads_the_rules_and_signs_in_nowhere(mock_mail):
    module, box, engine = mock_mail
    engine.connect = lambda **kw: pytest.fail("a check reads no mail")
    assert module.main(["--apply", "--check"]) == 0
    engine.CONFIG["catchall"]["domains"] = []
    assert module.main(["--apply", "--check"]) == 1


@pytest.mark.parametrize("name, sent", [("Überprüfen", '"&ANw-berpr&APw-fen"'), ("Kind & Kegel", '"Kind &- Kegel"'), ("受信", '"&U9dP4Q-"'),
                                        ('A "b" \\', '"A \\"b\\" \\\\"'), ("Newsletters", "Newsletters")])
def test_a_review_folder_is_named_as_the_server_names_it(mock_mail, name, sent):
    module, _, _ = mock_mail
    assert module.folder_argument(name) == sent


def test_an_error_is_one_line_of_plain_characters(mock_mail, capsys):
    module, _, engine = mock_mail
    def refused(**kwargs):
        raise SystemExit("ERROR: refused\x1b[2J\r\nsecond line \u202e")
    engine.connect = refused
    assert module.main(["--apply"]) == 1
    error = capsys.readouterr().err
    assert len(error.splitlines()) == 1 and all(c.isprintable() for c in error.rstrip("\n"))


def test_a_connection_timeout_has_one_error_and_a_flushed_start(mock_mail, capsys):
    module, box, engine = mock_mail
    def timeout(**kwargs):
        assert "start" in capsys.readouterr().out.lower()
        raise TimeoutError()
    engine.connect = timeout
    assert module.main([]) != 0
    result = capsys.readouterr()
    assert len(result.err.splitlines()) == 1 and "time" in result.err.lower()


def test_incomplete_runtime_reports_missing_schedule_dependency(tmp_path, monkeypatch):
    agent = load(AGENT)
    monkeypatch.setitem(sys.modules, "synthesis", SimpleNamespace())
    with pytest.raises(agent.AgentError, match="installed synthesis runtime could not load the scheduling checks"):
        agent.definition(tmp_path, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_isolated_cli_help_and_flat_runtime_layout(tmp_path):
    runtime = tmp_path / "runtime"
    folder = runtime / "skills" / SKILL.name / "scripts"
    folder.mkdir(parents=True)
    for name in (PURGE, AGENT, "_lib.py"):
        assert (SCRIPTS / name).is_file()
        shutil.copy2(SCRIPTS / name, folder / name)
    (runtime / "synthesis").mkdir()
    for name in ("__init__.py", "yamlish.py"):
        shutil.copy2(SKILL.parents[1] / "synthesis" / name, runtime / "synthesis" / name)
    config = tmp_path / "config.yaml"
    env = {"HOME": str(tmp_path), "PATH": str(tmp_path / "no-programs"), "SYNTHESIS_INBOX_CONFIG": str(config)}
    for name in (PURGE, AGENT):
        for flag in ("-h", "--help"):
            run = subprocess.run([sys.executable, "-I", "-S", "-B", str(folder / name), flag],
                                 env=env, capture_output=True, text=True, timeout=5)
            assert run.returncode == 0 and "usage:" in run.stdout and not run.stderr
    config.write_text("imap:\n  user_candidates: [reader@example.com]\ncatchall:\n  domains: []\n")
    def purge(*words):
        run = subprocess.run([sys.executable, "-I", "-S", "-B", str(folder / PURGE), *words], env=env,
                             capture_output=True, text=True, timeout=5)
        assert "Traceback" not in run.stderr
        return run.returncode, run.stderr
    assert purge()[0] == 1 and "domains" in purge()[1]
    config.write_text(config.read_text().replace("[]", "[example.com]"))
    assert purge("--apply", "--check")[0] == 1 and "alias_allowlist" in purge("--apply", "--check")[1]
    config.write_text(config.read_text() + "  alias_allowlist: [member@example.com]\n")
    assert purge("--apply", "--check") == (0, "")
    assert not list(runtime.rglob("*.pyc"))


@pytest.fixture
def local_agent(tmp_path, monkeypatch):
    from synthesis import install, paths, sandbox
    module = load(AGENT)
    home = tmp_path / "ordinary-home"
    runtime = home / ".synthesis" / "v5"
    release = runtime / "releases" / "ordinary-release"
    scripts = release / "skills" / SKILL.name / "scripts"
    scripts.mkdir(parents=True)
    (runtime / "current").symlink_to(release, target_is_directory=True)
    for name in (PURGE, AGENT, "_lib.py"):
        shutil.copy2(SCRIPTS / name, scripts / name)
    config = home / ".synthesis" / "inbox-cleanup" / "config.yaml"
    config.parent.mkdir()
    config.write_text("imap:\n  user_candidates: [reader@example.com]\n")
    pin = str(tmp_path / "pinned-python")
    Path(pin).write_text("test interpreter identity; never executed")
    logdir = home / "Library" / "Logs" / "synthesis-inbox-cleanup"
    plist = home / "Library" / "LaunchAgents" / (LABEL + ".plist")
    fake = SimpleNamespace(loaded=False, job=None, job_path=plist, calls=[], bad=None, unsure=None, pin=pin, failed="", config=config, plist=plist,
                           started=[], refused="",
                           home=home, runtime=runtime, logdir=logdir, program=runtime / "current" / "skills" / SKILL.name /
                           "scripts" / PURGE, module=module)
    def writable(file, *args, **kwargs):
        if Path(file) == fake.unsure:
            raise OSError("catalog unreadable")
        return Path(file) == fake.bad
    def launch(words):
        fake.calls.append(list(words))
        cmd = words[0]
        rc, output = 0, ""
        if cmd == fake.failed:
            rc = 1
        elif cmd == "print" and not fake.loaded:
            rc = 113
        elif cmd == "print":
            args = fake.job.get("ProgramArguments", [])
            program = fake.job["Program"] if "Program" in fake.job else args[0]
            output = f"{words[1]} = {{\n\tpath = {fake.job_path}\n\tprogram = {program}\n"
            if args:
                output += "\targuments = {\n" + "".join(f"\t\t{arg}\n" for arg in args) + "\t}\n"
            if "StartInterval" in fake.job:
                output += f"\trun interval = {fake.job['StartInterval']} seconds\n"
            output += "}\n"
        elif cmd == "bootstrap":
            fake.job_path = Path(words[2])
            fake.job = plistlib.loads(fake.job_path.read_bytes())
            fake.loaded = True
        elif cmd == "bootout":
            fake.loaded = False
        return subprocess.CompletedProcess(words, rc, output, "Could not find service" if rc == 113 else "")
    def program(words, environment):
        fake.started.append((words, environment))
        return subprocess.CompletedProcess(words, 1 if fake.refused else 0, "", fake.refused)
    monkeypatch.setattr(module, "_program", program)
    monkeypatch.setattr(module, "SETTLE", 1)
    monkeypatch.setattr(module, "__file__", str(scripts / AGENT))
    monkeypatch.setattr(module, "system", lambda: "Darwin")
    monkeypatch.setattr(module, "_launchctl", launch)
    monkeypatch.setattr(paths, "account_home", lambda: home)
    monkeypatch.setattr(install, "pinned", lambda selected: fake.pin)
    monkeypatch.setattr(install, "interpreter_problems", lambda value: ["rejected"] if value == "rejected" else [])
    monkeypatch.setattr(sandbox, "writable", writable)
    monkeypatch.delenv("SYNTHESIS_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "unrelated-environment-home"))
    return fake


def call(agent, *words):
    return agent.module.main([*words, "--home", str(agent.home)])


def prior_job(a, *, explicit_program=False):
    args = [a.pin, "previous edition"]
    spec = {"Label": LABEL, "ProgramArguments": args, "StartInterval": 900}
    if explicit_program:
        spec.update(Program=a.pin, ProgramArguments=["catalog-reader", "previous edition"])
    a.plist.parent.mkdir(parents=True, exist_ok=True)
    a.plist.write_bytes(plistlib.dumps(spec))
    a.job, a.loaded = spec, True
    return a.plist.read_bytes()


@pytest.mark.parametrize("reason", ["checkout", "program", "config", "logs", "unknown", "no-pin", "bad-pin",
                                    "control", "platform", "mismatched-home", "missing-config"])
def test_unverified_installs_change_nothing(local_agent, monkeypatch, reason):
    a = local_agent
    if reason == "checkout":
        monkeypatch.setattr(a.module, "__file__", str(SCRIPTS / AGENT))
    elif reason in ("program", "config", "logs"):
        a.bad = {"program": a.program, "config": a.config, "logs": a.logdir}[reason]
    elif reason == "unknown":
        a.unsure = a.program
    elif reason in ("no-pin", "bad-pin", "control"):
        a.pin = {"no-pin": "", "bad-pin": "rejected", "control": "/ordinary/python\ncopy"}[reason]
    elif reason == "platform":
        monkeypatch.setattr(a.module, "system", lambda: "Linux")
    elif reason == "mismatched-home":
        monkeypatch.setenv("SYNTHESIS_HOME", str(a.home / "different"))
    elif reason == "missing-config":
        a.config.unlink()
    assert call(a, "install", "--yes") != 0
    assert not a.plist.exists() and not a.logdir.exists() and not a.calls


def test_install_preview_and_missing_yes_never_register_or_write(local_agent, capsys):
    a = local_agent
    assert call(a, "install", "--dry-run") == 0
    assert LABEL in capsys.readouterr().out
    assert call(a, "install") != 0
    assert not a.plist.exists() and not a.logdir.exists() and not a.calls


def test_installed_schedule_and_check_use_the_exact_sealed_paths(local_agent, capsys):
    a = local_agent
    prior_job(a)
    assert call(a, "install", "--yes") == 0
    assert [row[0] for row in a.calls if row[0] != "print"] == ["bootout", "bootstrap"]
    contents = plistlib.loads(a.plist.read_bytes())
    logfile = str(a.logdir / "catchall-purge.log")
    assert contents == {
        "Label": LABEL, "ProgramArguments": [a.pin, "-I", "-S", "-B", str(a.program), "--apply"],
        "EnvironmentVariables": {"SYNTHESIS_HOME": str(a.runtime), "SYNTHESIS_INBOX_CONFIG": str(a.config),
                                 "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        "StandardOutPath": logfile, "StandardErrorPath": logfile, "RunAtLoad": True,
        "StartInterval": 600, "ProcessType": "Background",
    }
    assert a.logdir.stat().st_mode & 0o777 == 0o700
    assert call(a, "check") == 0
    contents["StartInterval"] = 240
    a.plist.write_bytes(plistlib.dumps(contents))
    assert call(a, "check") != 0
    assert "StartInterval" in (capsys.readouterr().out)


def test_uninstall_preserves_the_plist_in_trash(local_agent):
    a = local_agent
    assert call(a, "install", "--yes") == 0
    content = a.plist.read_bytes()
    assert call(a, "uninstall", "--yes") == 0
    assert not a.loaded and not a.plist.exists()
    assert [p.read_bytes() for p in (a.home / ".Trash").iterdir()] == [content]


def test_bootout_failure_preserves_the_previous_registration_and_plist(local_agent):
    a = local_agent
    assert call(a, "install", "--yes") == 0
    previous = a.plist.read_bytes()
    a.failed = "bootout"
    assert call(a, "install", "--yes") != 0
    assert a.loaded and a.plist.read_bytes() == previous
    assert [row[0] for row in a.calls[-2:]] == ["bootout", "print"]


def slow_removal(a, monkeypatch, answer, prints):
    """launchd ends a running job before it takes it out: `bootout` answers 36, or nothing in time, and the job stays listed a moment."""
    launch, left = a.module._launchctl, [None]
    def slow(words):
        if words[0] == "bootout":
            left[0] = prints
            if answer is None:
                raise subprocess.TimeoutExpired("bootout", 20)
            return subprocess.CompletedProcess(words, answer, "", "Boot-out failed: 36: Operation now in progress" if answer else "")
        if words[0] == "print" and left[0] is not None:
            left[0] -= 1
            if left[0] < 0:
                a.loaded, left[0] = False, None
        return launch(words)
    monkeypatch.setattr(a.module, "_launchctl", slow)


@pytest.mark.parametrize("answer", [0, 3, 36, 113, None])
@pytest.mark.parametrize("prints", [0, 2])
def test_a_removal_that_ends_a_moment_later_is_waited_for(local_agent, monkeypatch, answer, prints):
    a = local_agent
    prior_job(a)
    slow_removal(a, monkeypatch, answer, prints)
    assert call(a, "install", "--yes") == 0
    assert a.loaded and a.job == plistlib.loads(a.plist.read_bytes()) and a.job["StartInterval"] == 600
    assert [p.name for p in a.plist.parent.iterdir()] == [a.plist.name]
    slow_removal(a, monkeypatch, answer, prints)
    assert call(a, "uninstall", "--yes") == 0
    assert not a.loaded and not a.plist.exists()


def test_a_removal_that_does_not_end_keeps_the_previous_definition_and_says_so(local_agent, monkeypatch, capsys):
    a = local_agent
    previous = prior_job(a)
    slow_removal(a, monkeypatch, 36, 10_000)
    assert call(a, "install", "--yes") == 1
    assert a.plist.read_bytes() == previous and [p.name for p in a.plist.parent.iterdir()] == [a.plist.name]
    error = capsys.readouterr().err
    assert "may yet remove it" in error and "install again" in error


def test_an_unreadable_answer_after_the_removal_keeps_the_previous_definition(local_agent, monkeypatch, capsys):
    a = local_agent
    previous = prior_job(a)
    launch = a.module._launchctl
    def late(words):
        if words[0] == "print" and not a.loaded:
            return subprocess.CompletedProcess(words, 1, "", "fixture unavailable")
        return launch(words)
    monkeypatch.setattr(a.module, "_launchctl", late)
    assert call(a, "install", "--yes") == 1
    recovery = list(a.plist.parent.glob(a.plist.name + ".previous.*"))
    assert not a.loaded and a.plist.read_bytes() == previous and [p.read_bytes() for p in recovery] == [previous]
    assert str(recovery[0]) in capsys.readouterr().err


def test_a_first_install_whose_readback_cannot_be_read_leaves_no_job(local_agent, monkeypatch, capsys):
    """What `launchctl print` writes may change with any release of macOS (its manual says so)."""
    a = local_agent
    launch = a.module._launchctl
    def reworded(words):
        done = launch(words)
        return subprocess.CompletedProcess(words, done.returncode, done.stdout.replace("run interval = ", "interval = "), done.stderr)
    monkeypatch.setattr(a.module, "_launchctl", reworded)
    assert call(a, "install", "--yes") == 1
    assert not a.loaded and not a.plist.exists() and "StartInterval" in capsys.readouterr().err


def test_a_config_the_purge_cannot_use_is_never_scheduled(local_agent, capsys):
    a = local_agent
    a.refused = "catchall.domains is empty\n"
    for words in (("install", "--dry-run"), ("install", "--yes")):
        assert call(a, *words) == 1
        assert "catchall.domains is empty" in capsys.readouterr().err
    assert not a.plist.exists() and not a.logdir.exists() and not a.calls
    a.refused = ""
    assert call(a, "install", "--yes") == 0
    job = plistlib.loads(a.plist.read_bytes())
    assert a.started[-1] == ([*job["ProgramArguments"], "--check"], job["EnvironmentVariables"])
    a.refused = "catchall.domains is empty"
    assert call(a, "check") == 1


@pytest.mark.parametrize("through_a_script", [True, False])
def test_an_older_schedule_of_the_same_purge_is_named(local_agent, capsys, through_a_script):
    a = local_agent
    older, other = (a.plist.with_name(name) for name in ("com.example.mail.plist", "com.example.clock.plist"))
    older.parent.mkdir(parents=True)
    script = a.home / "nightly.sh"
    script.write_text(f"#!/bin/sh\nexec python3 /old/{PURGE} --apply\n")
    older.write_bytes(plistlib.dumps({"Label": "com.example.mail", "ProgramArguments": ["/bin/sh", str(script)] if through_a_script else [
        "/usr/bin/python3", f"/old/{PURGE}", "--apply"]}))
    other.write_bytes(plistlib.dumps({"Label": "com.example.clock", "Program": "/bin/date"}))
    a.plist.with_name("com.example.broken.plist").write_bytes(b"no plist")
    for words in (("install", "--yes"), ("check",)):
        assert call(a, *words) == 0
        said = capsys.readouterr().out
        assert f"note: {older} starts this purge too" in said and said.count("note:") == 1


@pytest.mark.parametrize("drift", ["program", "arguments"])
def test_check_compares_the_loaded_program_and_arguments(local_agent, drift, capsys):
    a = local_agent
    assert call(a, "install", "--yes") == 0
    if drift == "program":
        a.job["Program"] = str(a.home / "previous interpreter")
    else:
        a.job["ProgramArguments"] = [*a.job["ProgramArguments"], "previous edition"]
    assert call(a, "check") == 1
    assert drift in capsys.readouterr().err.lower()


@pytest.mark.parametrize("value", [900, None, "unknown"])
def test_check_reports_a_changed_or_unreadable_loaded_interval(local_agent, capsys, value):
    a = local_agent
    assert call(a, "install", "--yes") == 0
    if value is None:
        del a.job["StartInterval"]
    else:
        a.job["StartInterval"] = value
    assert call(a, "check") == 1
    error = capsys.readouterr().err
    assert "StartInterval" in error
    if value == 900:
        assert "900" in error and "600" in error
    else:
        assert "could not" in error


@pytest.mark.parametrize("state", ["missing", "malformed", "different arguments", "different path", "unavailable backup"])
def test_unrecoverable_previous_job_is_never_unloaded(local_agent, monkeypatch, state):
    a = local_agent
    prior_job(a)
    if state == "missing":
        a.plist.unlink()
    elif state == "malformed":
        a.plist.write_bytes(b"this is not a plist")
    elif state == "different arguments":
        a.job["ProgramArguments"] = [a.pin, "another edition"]
    elif state == "different path":
        a.job_path = a.plist.with_name("another-catalog.plist")
    else:
        def unavailable(*args, **kwargs):
            raise OSError("no space available for the previous definition")
        monkeypatch.setattr(a.module.tempfile, "NamedTemporaryFile", unavailable)
    before = a.plist.read_bytes() if a.plist.exists() else None
    assert call(a, "install", "--yes") == 1
    assert a.loaded and all(row[0] == "print" for row in a.calls)
    assert (a.plist.read_bytes() if a.plist.exists() else None) == before


@pytest.mark.parametrize(("section", "data"), [
    (".synthesis/v5/config.json", "{"), (".claude/settings.json", "{"), (".codex/config.toml", "[projects"),
])
def test_unreadable_policy_cannot_establish_writable_paths(local_agent, section, data, monkeypatch):
    a = local_agent
    for key in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(key, raising=False)
    policy = a.home / section
    policy.parent.mkdir(exist_ok=True)
    policy.write_text(data)
    assert call(a, "install", "--yes") == 1
    assert not a.calls and not a.plist.exists() and not a.logdir.exists()


def test_an_interrupted_reinstall_restores_the_previous_plist_and_registration(local_agent, monkeypatch):
    a = local_agent
    previous = prior_job(a, explicit_program=True)
    original = a.module._launchctl
    attempts = []
    def fail_first_bootstrap(words):
        if words[0] == "bootstrap":
            attempts.append(words)
            if len(attempts) == 1:
                return subprocess.CompletedProcess(words, 1, "", "test registration failed")
        return original(words)
    monkeypatch.setattr(a.module, "_launchctl", fail_first_bootstrap)
    assert call(a, "install", "--yes") == 1
    assert len(attempts) == 2 and a.loaded and a.plist.read_bytes() == previous
    assert a.job == plistlib.loads(previous) and a.calls[-1][0] == "print"


def test_rollback_reports_a_registration_that_does_not_match_its_restored_plist(local_agent, monkeypatch, capsys):
    a = local_agent
    previous = prior_job(a)
    launch = a.module._launchctl
    attempts = []
    def changed_registration(words):
        if words[0] == "bootstrap":
            attempts.append(words)
            if len(attempts) == 1:
                return subprocess.CompletedProcess(words, 1, "", "catalog load failed")
            result = launch(words)
            a.job["ProgramArguments"] = [a.pin, "other edition"]
            return result
        return launch(words)
    monkeypatch.setattr(a.module, "_launchctl", changed_registration)
    assert call(a, "install", "--yes") == 1
    assert len(attempts) == 2 and a.plist.read_bytes() == previous
    error = capsys.readouterr().err.lower()
    assert "previous" in error and "arguments" in error


@pytest.mark.parametrize("was_loaded", [True, False])
def test_bootstrap_timeout_after_loading_restores_the_prior_registration_state(local_agent, monkeypatch, was_loaded):
    a = local_agent
    previous = prior_job(a)
    a.loaded = was_loaded
    launch = a.module._launchctl
    bootstraps = []
    def late_response(words):
        result = launch(words)
        if words[0] == "bootstrap":
            bootstraps.append(words)
            if len(bootstraps) == 1:
                raise subprocess.TimeoutExpired("bootstrap", 20)
        return result
    monkeypatch.setattr(a.module, "_launchctl", late_response)
    assert call(a, "install", "--yes") == 1
    assert a.plist.read_bytes() == previous and a.loaded == was_loaded
    if was_loaded:
        assert a.job == plistlib.loads(previous)


def test_failed_initial_registration_leaves_no_plist(local_agent):
    a = local_agent
    a.failed = "bootstrap"
    assert call(a, "install", "--yes") == 1
    assert not a.plist.exists() and not a.loaded


@pytest.mark.parametrize("mode", ["default", "explicit", "select-no", "select-exception", "login-no"])
def test_engine_reports_login_and_initial_selection_separately(tmp_path, monkeypatch, mode):
    import imaplib
    config = tmp_path / "config.yaml"
    config.write_text("imap:\n  user_candidates: [reader@example.com]\n")
    monkeypatch.setenv("SYNTHESIS_INBOX_CONFIG", str(config))
    engine = load("_lib.py")
    calls = []
    def login(*args):
        calls.append("login")
        return ("NO" if mode == "login-no" else "OK"), []
    def select(folder, readonly):
        assert folder == "INBOX" and readonly
        calls.append("select")
        if mode == "select-exception":
            raise imaplib.IMAP4.error("selection unavailable")
        return ("NO" if mode == "select-no" else "OK"), []
    connection = SimpleNamespace(login=login, select=select, logout=lambda: calls.append("logout"))
    monkeypatch.setattr(engine, "_Bounded", lambda *args, **kw: connection)
    monkeypatch.setattr(engine, "_ssl_context", lambda: None)
    monkeypatch.setattr(engine, "get_password", lambda: "manufactured")
    if mode in ("default", "explicit"):
        args = {} if mode == "default" else {"select_inbox": False}
        assert engine.connect(**args) == (connection, "reader@example.com")
        assert calls == (["login", "select"] if mode == "default" else ["login"])
    else:
        with pytest.raises(SystemExit) as failure:
            engine.connect()
        if mode == "login-no":
            assert "login" in str(failure.value).lower() and "select" not in calls
        else:
            assert "select" in str(failure.value).lower() and "login failed" not in str(failure.value).lower()
            assert calls == ["login", "select", "logout"]


def test_isolated_launcher_completes_a_read_only_offline_run(tmp_path):
    folder = tmp_path / "runtime" / "skills" / SKILL.name / "scripts"
    folder.mkdir(parents=True)
    shutil.copy2(SCRIPTS / PURGE, folder / PURGE)
    # The runtime's private connection boundary is replaced by a mailbox with no messages.
    (folder / "_lib.py").write_text(
        'import sys\nassert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode\n'
        'CONFIG = {"catchall": {"domains": ["example.com"], "review_folders": ["Review Shelf"]}}\n'
        'def dec(value): return value\n'
        'class Mailbox:\n'
        '    def select(self, name, readonly):\n        assert readonly\n        return "OK", []\n'
        '    def uid(self, verb, *args):\n        assert verb == "SEARCH"\n        return "OK", [b""]\n'
        '    def logout(self): return "BYE", []\n'
        'def connect(*, select_inbox):\n    assert not select_inbox\n    return Mailbox(), "reader@example.com"\n')
    run = subprocess.run([sys.executable, "-I", "-S", "-B", str(folder / PURGE)], cwd=tmp_path,
                         env={"HOME": str(tmp_path), "PATH": str(tmp_path / "empty")}, capture_output=True, text=True, timeout=5)
    assert run.returncode == 0 and not run.stderr
    assert "INBOX: 0" in run.stdout and "Review Shelf: 0" in run.stdout and "end, exit 0" in run.stdout
    assert not list(tmp_path.rglob("*.pyc"))


def test_default_account_home_ignores_home_environment(local_agent, monkeypatch):
    import pwd
    a = local_agent
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: SimpleNamespace(pw_dir=str(a.home)))
    assert a.module.main(["install", "--dry-run"]) == 0
    assert not a.plist.exists() and not a.logdir.exists() and not a.calls
