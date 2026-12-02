"""A run of the engine reads only what it needs, and never waits for ever on a dead mail connection (H1-F4).

2026-11-29: a catch-all purge that launchd runs every ten minutes opened its IMAP connection and then waited three days on
it. `_lib.connect` opened imaplib's TLS connection with no timeout, so a read on a connection that went silent never
returned, and launchd starts no run of a job while one still runs. The same run opened rules.yaml at import, though a
purge uses none of it, and took its fallback password from a fixed path under HOME rather than beside the config it
loaded.

Now each socket operation of a connection waits at most IMAP_TIMEOUT, and one that waits longer ends the run with one
line; rules.yaml is read on first use, and plan, apply, tail and the census read it before they connect, so a broken
manifest still stops them before any mail is read; the fallback password is read beside the loaded config. No test here
reaches a mail server: the connection tests talk to a local one, over a plain socket where TLS is not what they test.
"""

import errno
import importlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
SWEEPS = ("icloud_plan", "icloud_apply", "icloud_tail", "icloud_census")
CONFIG = ("imap:\n  host: imap.example.test\n  user_candidates:\n    - test@example.test\n"
          "catchall:\n  domains: [catchall.example]\n")
GOOD = "senders:\n  - {match: {domain: promo.example}, disposition: trash}\n"
BROKEN = {  # each way rules.yaml can be unusable: its text (None: no file), and the words of the one line it stops a run with
    "missing": (None, "not found at"),
    "unreadable": (GOOD, "cannot be read"),
    "malformed": ("senders: [unclosed\n", "is not readable YAML"),
    "not a mapping": ("- senders\n", "is not a mapping"),
}


def _folder(parent: Path, rules) -> Path:
    """The engine's private folder as the installer leaves it, with rules.yaml holding `rules` (a key of BROKEN, or
    GOOD), and the scope, impersonation and password files beside it, so that a read of any of them shows."""
    folder = parent / "inbox-cleanup"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(CONFIG)
    text = BROKEN[rules][0] if rules in BROKEN else rules
    if text is not None:
        (folder / "rules.yaml").write_text(text)
    if rules == "unreadable":
        if os.geteuid() == 0:
            pytest.skip("root reads a file whatever its mode")
        (folder / "rules.yaml").chmod(0)
    for name, body in (("scopes.yaml", "version: 1\n"), ("impersonation.yaml", "principal: {}\n"),
                       ("imap.secret", "not-a-real-password\n")):
        (folder / name).write_text(body)
    (folder / "imap.secret").chmod(0o600)
    return folder


def _engine(folder: Path, monkeypatch, *names):
    """The engine imported afresh with the folder's config and rules, and each script named."""
    monkeypatch.setenv("HOME", str(folder.parent))
    monkeypatch.setenv("SYNTHESIS_INBOX_CONFIG", str(folder / "config.yaml"))
    monkeypatch.setenv("SYNTHESIS_INBOX_RULES", str(folder / "rules.yaml"))
    monkeypatch.syspath_prepend(str(SCRIPTS))
    for name in ("_lib", "icloud_catchall_google_purge", *SWEEPS):
        sys.modules.pop(name, None)
    return importlib.import_module("_lib"), {name: importlib.import_module(name) for name in names}


# A fresh process, as launchd starts one, recording each file it opens (the `open` audit event: open, io.open, os.open).
PROBE = ("import json, os, sys\nopened = []\n"
         "sys.addaudithook(lambda event, args: opened.append(os.fsdecode(args[0])) if event == 'open' and "
         "isinstance(args[0], (str, bytes, os.PathLike)) else None)\n"
         "sys.path.insert(0, sys.argv[1])\nimport _lib, icloud_catchall_google_purge\n"
         "if sys.argv[2:]:\n    _lib.rules()\n"
         "print(json.dumps(opened))\n")


def _env(folder: Path) -> dict:
    """The environment of a process of its own, the engine's files in `folder`."""
    return {"HOME": str(folder.parent), "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "SYNTHESIS_INBOX_CONFIG": str(folder / "config.yaml"), "SYNTHESIS_INBOX_RULES": str(folder / "rules.yaml")}


def _opened(folder: Path, *then) -> list:
    """The name of each file in `folder` that a process opens as it imports the engine and the purge, run as launchd
    runs the purge (`-I -S -B`), with the rules then asked for where `then` says so."""
    done = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", PROBE, str(SCRIPTS), *then], env=_env(folder),
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-2000:]
    return [Path(p).name for p in json.loads(done.stdout) if Path(p).parent == folder]


@pytest.mark.parametrize("state", sorted(BROKEN))
def test_a_run_that_needs_only_the_config_opens_nothing_else_in_its_folder(tmp_path, state):
    """The engine and the purge import with rules.yaml missing, unreadable, malformed or no mapping, and open config.yaml
    alone in the folder. Asked for the rules, the engine opens rules.yaml as well: the record sees a read there."""
    assert _opened(_folder(tmp_path, state)) == ["config.yaml"]
    assert _opened(_folder(tmp_path / "good", GOOD), "rules") == ["config.yaml", "rules.yaml"]


class _EmptyInbox:
    """An IMAP connection to an INBOX with nothing in it."""
    capabilities = (b"IMAP4REV1", b"MOVE")

    def search(self, charset, *criteria):
        return "OK", [b""]

    def uid(self, command, *args):
        return "OK", [b""]

    def create(self, name):
        return "OK", [b""]

    def subscribe(self, name):
        return "OK", [b""]

    def logout(self):
        return "BYE", [b""]


@pytest.mark.parametrize("state", sorted(BROKEN))
def test_a_sweep_still_stops_on_a_broken_manifest_before_it_connects(tmp_path, monkeypatch, state):
    """`resolve()` stops with the manifest's one line, and plan, apply, tail and the census stop with that line before
    they ask the keychain or open a connection. With the manifest put right, each connects: the record would show it."""
    folder = _folder(tmp_path, state)
    lib, sweeps = _engine(folder, monkeypatch, *SWEEPS)
    asked = []
    monkeypatch.setattr(lib, "get_password", lambda: asked.append("password") or "not-a-real-password")

    def run(name):
        monkeypatch.setattr(sweeps[name], "connect", lambda readonly=True: asked.append(name) or (_EmptyInbox(), "t"))
        monkeypatch.setattr(sys, "argv", [f"{name}.py"] + (["all", "--apply"] if name == "icloud_apply" else []))
        sweeps[name].main()
    with pytest.raises(SystemExit) as stop:
        lib.resolve("Promo", "deals@promo.example", "promo.example", "Sale")
    said = str(stop.value.code)
    assert said.startswith("ERROR: rules manifest") and str(folder / "rules.yaml") in said and BROKEN[state][1] in said, said
    for name in sweeps:
        with pytest.raises(SystemExit) as stop:
            run(name)
        assert str(stop.value.code) == said, name
    assert asked == []
    if (folder / "rules.yaml").exists():
        (folder / "rules.yaml").chmod(0o600)
    (folder / "rules.yaml").write_text(GOOD)
    for name in sweeps:
        run(name)
    assert asked == list(sweeps)


class _Plain:
    """A TLS context that leaves the socket as it is: the tests below speak IMAP to a local server in the clear."""

    def wrap_socket(self, sock, server_hostname=None):
        return sock


class _Server:
    """A local IMAP server. It sends the greeting and answers CAPABILITY, LOGIN, SELECT, EXAMINE and LOGOUT with OK, and at
    any other command goes silent; told to, it is silent from the start. Silent, it holds the connection open and sends
    nothing more, which is how a connection that died without a reset looks from the client's end."""
    REPLIES = {"CAPABILITY": "* CAPABILITY IMAP4rev1 MOVE\r\n", "LOGIN": "", "SELECT": "* 0 EXISTS\r\n",
               "EXAMINE": "* 0 EXISTS\r\n", "LOGOUT": "* BYE done\r\n"}

    def __init__(self, silent_from_the_start):
        self.quiet, self.held = silent_from_the_start, []
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        try:
            conn, _ = self.listener.accept()
        except OSError:
            return
        self.held.append(conn)
        if self.quiet:
            return
        conn.sendall(b"* OK ready\r\n")
        for line in conn.makefile("rb"):
            tag, command = (line.decode().split() + ["", ""])[:2]
            if command.upper() not in self.REPLIES:
                return
            conn.sendall(f"{self.REPLIES[command.upper()]}{tag} OK done\r\n".encode())

    def close(self):
        for sock in self.held + [self.listener]:
            sock.close()


@pytest.fixture
def served(tmp_path, monkeypatch):
    """(engine, serve): serve(silent_from_the_start, tls) puts a local `_Server` where the config's host would be and
    returns the timeouts imaplib asked of each socket it opened. A socket asked for with no timeout is refused at once,
    since a read on it could wait for ever."""
    lib, _ = _engine(_folder(tmp_path, GOOD), monkeypatch)
    monkeypatch.setattr(lib, "get_password", lambda: "not-a-real-password")
    servers, real = [], socket.create_connection

    def serve(silent_from_the_start=False, tls=False):
        server, given = _Server(silent_from_the_start), []
        servers.append(server)

        def redirected(address, *args, **kwargs):
            given.append(args[0] if args else kwargs.get("timeout"))
            assert isinstance(given[-1], (int, float)) and given[-1] > 0, (
                f"a socket opened with no timeout ({given[-1]!r}): a read on a dead connection would never return")
            return real(server.listener.getsockname(), given[-1])
        monkeypatch.setattr(socket, "create_connection", redirected)
        if not tls:
            monkeypatch.setattr(lib, "_ssl_context", _Plain)
        return given
    yield lib, serve
    for server in servers:
        server.close()


def test_connect_hands_imaplib_a_timeout_that_every_socket_operation_keeps(served):
    """The timeout is the socket's own, set before it connects, so the connect, the handshake and every read and write
    of the connection keep it. It is positive, and under the ten minutes between the purge's runs."""
    lib, serve = served
    given = serve()
    conn, user = lib.connect(readonly=True)
    assert given == [lib.IMAP_TIMEOUT] and 0 < lib.IMAP_TIMEOUT < 600 and user == "test@example.test"
    assert conn.socket().gettimeout() == lib.IMAP_TIMEOUT
    conn.logout()


@pytest.mark.parametrize("where", ["the TLS handshake", "the greeting", "a command after SELECT"])
def test_a_connection_that_goes_silent_ends_the_run_with_one_line(served, monkeypatch, where):
    """The purge, run as launchd runs it, against a server that goes silent: before the TLS handshake ends (the engine's
    own verifying context), before its greeting, or at the first command after SELECT. The run ends within moments of
    IMAP_TIMEOUT, non-zero, with one line that names the host and the wait."""
    lib, serve = served
    serve(silent_from_the_start=where != "a command after SELECT", tls=where == "the TLS handshake")
    monkeypatch.setattr(lib, "IMAP_TIMEOUT", 0.5)
    purge = importlib.import_module("icloud_catchall_google_purge")
    monkeypatch.setattr(sys, "argv", ["icloud_catchall_google_purge.py", "--apply"])
    began = time.monotonic()
    with pytest.raises(SystemExit) as stop:
        purge.main()
    said = stop.value.code
    assert isinstance(said, str) and "\n" not in said and said.startswith("ERROR: no answer from imap.example.test in 0.5 s"), said
    assert time.monotonic() - began < 10


def test_a_connect_the_system_gives_up_on_ends_the_run_with_one_line(tmp_path, monkeypatch):
    """F4-1's review, R2: macOS gives up a connect at 75 s, before IMAP_TIMEOUT. Python 3.9 raises that as a TimeoutError
    that is not `socket.timeout`, so the run ended in a traceback there; later Pythons ended it in the line, which gave
    IMAP_TIMEOUT as the wait. Both now end in one line that says the system gave up."""
    lib, _ = _engine(_folder(tmp_path, GOOD), monkeypatch)
    monkeypatch.setattr(lib, "get_password", lambda: "not-a-real-password")

    def given_up(address, *args, **kwargs):
        assert (args[0] if args else kwargs.get("timeout")) == lib.IMAP_TIMEOUT
        raise TimeoutError(errno.ETIMEDOUT, os.strerror(errno.ETIMEDOUT))  # what socket.create_connection raises then
    monkeypatch.setattr(socket, "create_connection", given_up)
    with pytest.raises(SystemExit) as stop:
        lib.connect(readonly=True)
    said = stop.value.code
    assert isinstance(said, str) and "\n" not in said and said.startswith("ERROR: no answer from imap.example.test"), said
    assert "the system gave up" in said and f"in {lib.IMAP_TIMEOUT} s" not in said, said


def test_a_fallback_password_that_is_no_regular_file_stops_the_run_with_one_line(tmp_path):
    """F4-1's review, R4: with the keychain empty, a named pipe where imap.secret should be held the run for ever in
    open(), which waits for a writer. The file is now opened without waiting, and read only if it is a regular file."""
    folder = _folder(tmp_path, GOOD)
    (folder / "imap.secret").unlink()
    os.mkfifo(folder / "imap.secret", 0o600)
    probe = ("import subprocess, sys, types\nsys.path.insert(0, sys.argv[1])\nimport _lib\n"
             "_lib.subprocess = types.SimpleNamespace(run=lambda argv, **kwargs: subprocess.CompletedProcess(argv, 44, '', ''))\n"
             "_lib.get_password()\n")
    try:
        done = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", probe, str(SCRIPTS)], env=_env(folder),
                              capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        pytest.fail("the run still waited on the named pipe after 10 s")
    said = done.stderr.strip()
    assert done.returncode == 1 and said == f"ERROR: {folder / 'imap.secret'} is not a regular file, so no password is read from it", said


def test_the_fallback_password_is_read_beside_the_config_the_engine_loaded(tmp_path, monkeypatch):
    """The scheduled purge's config is named in its launch agent and sealed, with the password file beside it. With the
    keychain empty, the password comes from beside the loaded config, never from the default folder under HOME, a
    second place the environment chooses; with none beside the config, the run stops and says where it looked."""
    sealed = _folder(tmp_path / "sealed", GOOD)
    (sealed / "imap.secret").write_text("the-sealed-folders-password\n")
    lib, _ = _engine(sealed, monkeypatch)
    default = tmp_path / "home" / ".synthesis" / "inbox-cleanup"
    default.mkdir(parents=True)
    (default / "imap.secret").write_text("the-default-folders-password\n")
    (default / "imap.secret").chmod(0o600)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    asked = []

    def keychain(argv, **kwargs):  # the keychain holds no password
        asked.append(argv[:2])
        return subprocess.CompletedProcess(argv, 44, "", "")
    monkeypatch.setattr(lib, "subprocess", types.SimpleNamespace(run=keychain))
    assert lib.get_password() == "the-sealed-folders-password"
    (sealed / "imap.secret").unlink()
    with pytest.raises(SystemExit) as stop:
        lib.get_password()
    assert str(sealed / "imap.secret") in str(stop.value.code) and str(default) not in str(stop.value.code)
    assert asked == [["security", "find-generic-password"]] * 2
