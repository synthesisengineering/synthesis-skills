"""Where v5 keeps its small amount of state and config, and where each harness keeps its sessions."""

from __future__ import annotations

import contextlib
import json
import os
import unicodedata
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5")


def account_home() -> Path:
    """This account's home as the system's user database names it, never HOME, which a command sets for itself (A9)."""
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


def state() -> Path:
    return home() / "state"


def board() -> Path:
    """Sessions, claims, messages and the snapshot journal: with the outbox, the v5 folders a sandboxed agent may
    write (Codex's writable roots), so nothing in it grants anything. Approvals and send windows are in approvals()."""
    return home() / "board"


def turn_moment(session: str) -> Path:
    """The file whose time is the moment a running turn has worked too long with nothing closed (`finish.running`). The hook
    before every tool call looks at that time alone, so where it is kept is here: nothing of finish's loads for it."""
    return board() / "finish" / "turns" / "".join(c if c.isalnum() or c in "-_." else "_" for c in session or "none")


def approvals() -> Path:
    """The sealed records every approval rests on (the guard's sandbox, the principal's rulings of 2026-11-15): grants,
    the hook's requests, the map of each session's record, the send window and ledger, deploys, desktop, browser and
    turn-end records, the approved commit lines. Only the hook writes here; each harness's sandbox keeps every shell out."""
    return home() / "approvals"


def install_dir() -> Path:
    """Sealed like approvals(): what only the installer writes (setup's record of the Codex hooks it declared)."""
    return home() / "install"


def plugin_copy() -> Path:
    """The release's files for the harnesses that load a plugin from a folder and have no command that updates one: OpenCode
    and Antigravity. Setup writes it, in the sealed folder, since what is in it runs in them as the person."""
    return install_dir() / "harness-plugins" / "synthesis-skills"


def requests() -> Path:
    """Requests a shell files: a request grants nothing until the principal types its code, so a shell may write it."""
    return state() / "requests"


# What a sandboxed agent writes in the synthesis home, by both harnesses' rules (sandbox.py); a name with a dot is one
# file. Nothing here grants anything. Whatever else a command writes in the home needs a run outside the sandbox.
WRITABLE = ("board", "outbox", "state/requests", "state/autopilot", "sync-watermarks", "rituals/history.jsonl", "rituals/lapse.lock",
            "teardown.jsonl", "audio/freebusy.json")
WRITABLE_BESIDE = ("chief-of-staff/holds",)  # and under ~/.synthesis: the calendar holds, which a session records itself


def places() -> list:
    """Each folder and file of synthesis's own that a sandboxed agent writes. Such a shell can put a link in the place of
    any of them, at any moment, so synthesis writes, marks and removes there by the functions below alone (`_folder`)."""
    return [home() / name for name in WRITABLE] + [Path.home() / ".synthesis" / name for name in WRITABLE_BESIDE]


def links() -> list:
    """The links that stand in one of those places, or in the place of one of the board's own folders and files: nothing is
    written through one, so what belongs there is not kept. A session's start and the doctor name them."""
    found = places()
    with contextlib.suppress(OSError):  # no board yet, or one that cannot be listed
        found += [] if board().is_symlink() else sorted(board().iterdir())
    return [p for p in found if os.path.islink(p)]


# Each sealed record's name in state/, where releases before the sandbox kept it, and its name in approvals/: the
# installer, at the switch, and the first hook that finds the old layout move it once, until `moved` (install.move_approvals).
MOVED = {"approvals": "grants", "approval-requests": "requests", "transcripts": "records", "approvals.lock": "lock", "sends": "sends",
         "deploys": "deploys", "desktop": "desktop", "typed": "typed", "imessage-sends": "imessage-sends", "stop": "stop",
         "browser.json": "browser.json", "browser-accounts.json": "browser-accounts.json",
         "browser-accounts.lock": "browser-accounts.lock", "release-grants": "release-grants"}


def moved(home_folder: Path | None = None) -> bool:
    """Whether the sealed records are in approvals(): the move's last write is the store of approved lines, so what an
    install writes there before its switch, such as the code it answered, never stops the move (review round 1 of 5.25.0,
    finding 3). After it, a file in an old place is a shell's and never moves in."""
    return os.path.lexists((home_folder or home()) / "approvals" / "line-allowances.json")


def old_approvals() -> list[str]:
    """Sealed records left in state() by a release before the sandbox, and approved lines the config placed elsewhere,
    until they are moved (one lstat on every hook call after the move)."""
    if moved():
        return []
    try:
        lines = old_line_allowances(config())
    except (OSError, ValueError):
        lines = None
    return [name for name in (*MOVED, "codex-user-hooks.json") if os.path.lexists(state() / name)] + [
        "line-allowances.json"] * bool(lines and lines.is_file()) + ["registrations.json"] * os.path.lexists(home() / "registrations.json")


def sessions() -> Path:
    """Agent session transcripts from every harness, in one form (sessions.py); only the exporter writes here."""
    return home() / "sessions"


def outbox() -> Path:
    """Where an agent stages a file before attaching it to a message: the one folder the workspace-mcp connector is
    started to read (its start.sh names it in ALLOWED_FILE_DIRS), so the send guard passes a file here."""
    return home() / "outbox"


BOARD_FILES = ("sessions", "messages", "sent", "read", "claims.jsonl", "claims.lock", "journal.jsonl")


def old_board() -> list[str]:
    """Board entries left in state(), where releases before 5.1.18 kept them: install.move_board merges them."""
    return [name for name in BOARD_FILES if os.path.lexists(state() / name)]


def config_file() -> Path:
    return home() / "config.json"


class Unreadable(ValueError):
    """The config file is there and holds no settings: it is not JSON, or it is JSON that is no object."""


def config() -> dict:
    """Merged config: public defaults, then the user's file. Missing file is fine; JSON that is no object is unreadable."""
    try:
        found = json.loads(config_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise Unreadable(str(exc)) from None
    if not isinstance(found, dict):
        raise Unreadable(f"{config_file()} is not a JSON object")
    return found


def line_allowances() -> Path:
    """The commit lines the principal approved, sealed: the hook adds a line once his code for it is read in his record."""
    return approvals() / "line-allowances.json"


def old_line_allowances(config: dict) -> Path | None:
    """Where releases before the sandbox kept the approved lines: `line_allowances`, else beside the commit policy. Read
    once, by the move into approvals()."""
    given = config.get("line_allowances") or (config.get("commit_policy") and Path(str(config["commit_policy"])).with_name("line-allowances.json"))
    return Path(os.path.expanduser(str(given))) if given else None


TRUSTED_KEPT = "trusted-files.json"  # in approvals(): the files the last config the hook read in full named for a guard to trust


def trusted_files(config: dict) -> dict:
    """{path: kind} of each file the config names that a guard reads where it stands, so that a write there waits for the
    principal's code (H9): the commit policy and the disclosure ledger the commit check reads (`commit_policy`, and
    `disclosure_ledger`, else the ledger the policy itself names, in the commit check's own order), the travel preferences
    the travel check reads (`in_person_travel.preferences`) and the keys the turn-end judge calls with
    (`judge.cloud.keys_file`). Only an absolute or `~/` path names one; a folder is none."""
    travel, judge = config.get("in_person_travel"), config.get("judge")
    cloud = judge.get("cloud") if isinstance(judge, dict) else None
    found = {}
    for value, kind in ((config.get("commit_policy"), "commit-policy"),
                        (config.get("disclosure_ledger") or _policy_ledger(config.get("commit_policy")), "disclosure-ledger"),
                        (travel.get("preferences") if isinstance(travel, dict) else None, "travel-preferences"),
                        (cloud.get("keys_file") if isinstance(cloud, dict) else None, "judge-keys")):
        path = os.path.normpath(os.path.expanduser(value.strip())) if isinstance(value, str) else ""
        if os.path.isabs(path) and not os.path.isdir(path):
            found[path] = kind
    return found


def _policy_ledger(policy) -> str | None:
    """The ledger a commit policy names itself (`disclosure_ledger`), read from its one line as the commit check's reader
    reads it; None where it names none or cannot be read, which the commit check refuses."""
    if not isinstance(policy, str) or not policy.strip():
        return None
    import re
    try:
        with open(os.path.expanduser(policy.strip()), encoding="utf-8") as handle:
            found = re.search(r"(?m)^disclosure_ledger\s*:.*$", handle.read())  # as the commit check reads it, the whole file (R13)
        if not found:
            return None
        from synthesis import yamlish
        value = yamlish.load_mapping(found[0], strict=True).get("disclosure_ledger")
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return value if isinstance(value, str) else None


def keep_trusted(config: dict) -> None:
    """The hook's record, in the sealed approvals folder, of the files a config it read in full names for a guard to trust
    (H9): what stays held while the config cannot be read. A record that cannot be written stays as it was."""
    try:
        found = trusted_files(config)
        if read_json(approvals() / TRUSTED_KEPT).get("files") != found:
            write_json(approvals() / TRUSTED_KEPT, {"files": found})
    except (ValueError, OSError):
        pass


def trusted_kept() -> dict:
    """The files the last config the hook read in full named for a guard to trust (`keep_trusted`), by their kinds."""
    listed = read_json(approvals() / TRUSTED_KEPT).get("files")
    return {p: k for p, k in listed.items() if os.path.isabs(p) and isinstance(k, str)} if isinstance(listed, dict) else {}


def read_json(path: Path) -> dict:
    """A small state file's object; {} when it is missing, unreadable or not an object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _folder(folder: Path, make: bool = True) -> int:
    """A folder of synthesis's own, open, and made where it is missing. From a place a sandboxed agent writes (`places`) on
    down, each folder is opened by its own name in the one above, never through a link: whoever writes there has only the
    sandbox's rights, and the hook, a commit or a person's own command, which has them all, would write, mark or remove
    wherever the link led, the approval records among them (2026-12-24, a review)."""
    place = next((p for p in places() if folder.parts[:len(p.parts)] == p.parts), None)
    where, below = (place.parent, folder.parts[len(place.parts) - 1:]) if place else (folder, ())
    if make:
        where.mkdir(parents=True, exist_ok=True)
    held = os.open(where, os.O_RDONLY | os.O_DIRECTORY)
    for name in below:
        above, where = held, where / name
        try:
            held = _into(name, above, make)
        except OSError as exc:
            raise _no_link(exc, where) from None
        finally:
            os.close(above)
    return held


def _into(name: str, above: int, make: bool) -> int:
    """A folder by its name in an open one, never through a link, made its owner's alone where it is missing."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        return os.open(name, flags, dir_fd=above)
    except FileNotFoundError:
        if not make:
            raise
        with contextlib.suppress(FileExistsError):  # another session made it meanwhile
            os.mkdir(name, 0o700, dir_fd=above)
        return os.open(name, flags, dir_fd=above)


def _no_link(exc: OSError, where: Path) -> OSError:
    """The refusal by the whole path, which a call in an open folder does not say; for a link, with what to do."""
    if not isinstance(exc, FileNotFoundError):  # every hook call meets a folder that no one has made yet
        import errno  # here alone: every hook call loads this module
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):  # what the system answers for a link that is not followed
            return OSError(exc.errno, "a link or a file is where synthesis keeps a folder or a file of its own, so nothing was "
                           "written: take it away", str(where))
    return OSError(exc.errno, exc.strerror, str(where)) if exc.errno else exc


@contextlib.contextmanager
def within(path: Path, make: bool = True):
    """The folder of a file of synthesis's own, open (`_folder`): what is done to the file there is done by its name."""
    folder = _folder(path.parent, make)
    try:
        yield folder
    except OSError as exc:
        raise _no_link(exc, path) from None
    finally:
        os.close(folder)


def write_json(path: Path, data: dict, *, compact: bool = False) -> None:
    """Replace a small state file atomically (`write_bytes`)."""
    write_bytes(path, json.dumps(data, sort_keys=True, **({"separators": (",", ":")} if compact else {"indent": 1})).encode())


def write_bytes(path: Path, data: bytes, mode: int = 0o666, new: bool = False) -> None:
    """Replace a small file atomically, so a reader never sees half of it; a write that fails leaves no temporary file
    beside it. Each call writes a temporary file of its own: named for the process alone, two threads of one process
    shared it, and a reader could find half a file (2026-11-13, a review). With `new` it takes no other file's place:
    FileExistsError where one is there."""
    mine = object()  # at an address no other call has while this one runs
    tmp = f".{path.name}.{os.getpid()}.{id(mine):x}.tmp"
    with within(path) as folder:
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode, dir_fd=folder), "wb") as made:
                made.write(data)
            if new:  # the name itself, never what a link in its place would lead to
                os.link(tmp, path.name, src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=False)
            else:
                os.replace(tmp, path.name, src_dir_fd=folder, dst_dir_fd=folder)
        finally:
            with contextlib.suppress(FileNotFoundError):  # gone already where the replace was made
                os.unlink(tmp, dir_fd=folder)


def append(path: Path, mode: int = 0o666):
    """A log or a lock of synthesis's own, open to read and add to, and made where it is missing: a regular file in its own
    place, never what a link there leads to nor a pipe that would keep its opener waiting."""
    with within(path) as folder:
        for left in (2, 1, 0):
            try:
                held = os.open(path.name, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, mode, dir_fd=folder)
                break
            except FileNotFoundError:  # macOS says so to one of two that make a file at once by its name in an open folder
                if not left:
                    raise
        if os.fstat(held).st_mode & 0o170000 != 0o100000:
            os.close(held)
            raise OSError(22, "this is no regular file, so nothing was written: take it away")  # EINVAL
        return open(held, "a+", encoding="utf-8")


def touch(path: Path, at: float | None = None) -> None:
    """Leave a mark: an empty file whose time is now, or `at`."""
    with append(path) as mark:
        os.utime(mark.fileno(), at and (at, at))


def remove(path: Path) -> bool:
    """Take away a file of synthesis's own, or a link in its place, never what the link leads to. Whether one was there."""
    try:
        with within(path, make=False) as folder:
            os.unlink(path.name, dir_fd=folder)
    except FileNotFoundError:
        return False
    return True


def remove_tree(path: Path) -> None:
    """Take away a folder of synthesis's own with all it holds, each entry by its name in its own open folder."""
    def empty(name: str, above: int) -> None:
        held = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=above)
        try:
            for entry in os.listdir(held):
                try:
                    os.unlink(entry, dir_fd=held)
                except (IsADirectoryError, PermissionError):  # a folder, as Linux and as macOS say it
                    empty(entry, held)
        finally:
            os.close(held)
        os.rmdir(name, dir_fd=above)
    with within(path, make=False) as folder:
        empty(path.name, folder)


WAITS = "harness-approvals.json"  # what was last seen of each harness's hook approval
HOOK_APPROVALS = {"codex hook trust": "codex", "muse hook approval": "muse"}  # the doctor's line: the harness it speaks of


def _waits(note: dict) -> dict:
    import time
    from synthesis import __version__
    seen, found, now = note.get("seen"), {}, time.time()
    for name, entry in seen.items() if isinstance(seen, dict) else ():
        entry = entry if isinstance(entry, dict) else {}
        at, waiting, struck, version = entry.get("at"), entry.get("waiting"), entry.get("struck"), str(entry.get("version") or "")
        try:  # a day old, it says nothing of today; seen under another release, it is news until this one looks
            sound = type(at) in (int, float) and 0 <= now - at and (now - at < 86400 or version != __version__)
        except OverflowError:  # a number no clock gives
            sound = False
        if name in HOOK_APPROVALS and sound and isinstance(waiting, list):
            found[name] = {"at": float(at), "version": version, "waiting": [e for e in waiting if isinstance(e, str)],
                           "struck": {k: v for k, v in (struck.items() if isinstance(struck, dict) else ()) if type(v) in (int, float)},
                           "said": str(entry.get("said") or ""), "untold": entry.get("untold") is True}
    return found


def waits(home_: Path | None = None) -> dict:
    """{the doctor's line: {"at", "version", "waiting", "struck", "said", "untold"}} for each harness whose hook
    approval the doctor has looked at: when it looked, under which release, the hook events that were not running
    then and have not run since, when a hook that ran struck each of its own, and the doctor's line in its own
    words. `untold` is true where that look could not tell: `waiting` is then every hook not seen to run since, and
    `said` is why. An entry of this release says nothing once it is a day old, and each has its own date, so a
    harness nothing looks at any more drops out; one seen under another release is kept, since nothing has looked
    since the release changed. Kept here, not in the doctor, so a hook reads it without loading the doctor."""
    return _waits(read_json((home_ or home()) / "state" / WAITS))


def note_wait(name: str, change, home_: Path | None = None, wait: bool = True) -> None:
    """Change one harness's entry from what the note holds at that moment, under the note's lock: `change` is given
    the entry as `waits` reads it (None where it says nothing) and answers the entry to write, None to leave the
    note as it is, or "drop" to take the entry out. What is written is this release's sight; the other harness's
    entry stays as it was. A hook and the doctor both write here, and neither writes back what it read earlier.
    `change` must not call `note_wait`: the lock belongs to this open of its file, and a second open waits for it,
    in the same process too. With `wait` false, a note that someone holds is left alone: `change` is not called and
    nothing is written (a hook must not wait on the note; its next call makes its strike)."""
    import fcntl
    from synthesis import __version__
    file = (home_ or home()) / "state" / WAITS
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file.with_suffix(".lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        note = read_json(file)
        new = change(_waits(note).get(name))
        if new is not None:
            seen = {k: v for k, v in (note["seen"].items() if isinstance(note.get("seen"), dict) else ()) if k != name}
            write_json(file, {"seen": seen if new == "drop" else {**seen, name: {**new, "version": __version__}}})


SPELLED: dict = {}  # each path as compared, kept: the guard compares the same few protected paths many times a call (22.26)


def spelled(path: str) -> str:
    """A path as a Mac's file system compares it: neither the case of a letter nor the form an accent is written in
    makes it another file (2026-11-11: a protected file named in capitals was written), nor a second spelling the kernel
    resolves to it (`firmlinked`)."""
    key = str(path)
    found = SPELLED.get(key)
    if found is None:
        if len(SPELLED) > 1 << 16:
            SPELLED.clear()
        found = SPELLED[key] = unicodedata.normalize("NFD", firmlinked(key)).casefold()
    return found


def firmlinked(path: str) -> str:
    """A path as the kernel names it, the rest as written: each second spelling it resolves taken off the front, as many as
    lead it (H6, 2026-12-01: a protected file written through one passed every protection). They are macOS's Data volume
    (/System/Volumes/Data/Users is /Users through its firmlink, as is each folder a person can write in there), the kernel's
    /.nofollow/<path> and /.resolve/<flags>/<path>, and a doubled slash. Their words decide, in any case and on any system,
    never this Mac's /usr/share/firmlinks: nothing the guard protects lies on the system volume, so a path this names wrongly
    is one only root can make or one the kernel refuses, held as the path it names. A path by inode (/.vol) names no path:
    the guard holds every write through it (`guards.BY_INODE`)."""
    fields = str(path).split(os.sep)
    while len(fields) > 1 and not fields[0]:
        lead = [unicodedata.normalize("NFD", field).casefold() for field in fields[1:4]]
        if lead[0] == ".nofollow" or (lead[0] == "" and len(fields) > 2):
            cut = 1
        elif lead[0] == ".resolve" and len(fields) > 2:
            cut = 2
        elif lead == ["system", "volumes", "data"]:
            cut = 3
        else:
            break
        fields = [""] + fields[1 + cut:]
    return os.sep.join(fields) or str(path)[:1]


def real(path) -> str:
    """Where a path really leads (os.path.realpath), `firmlinked`: the one spelling the guard keeps, compares and cuts. A
    NUL that ends a word (`read -d $'\\0'`) is dropped, as every shell drops it. One inside a word is an error, and the
    line is refused: bash drops it and reads on, and zsh ends the word there."""
    path = os.fspath(path).rstrip("\0")
    if "\0" in path:
        raise ValueError("a NUL inside a word")
    return firmlinked(os.path.realpath(path))


def inside(path: str, root: str) -> bool:
    path, root = spelled(path), spelled(root).rstrip(os.sep)
    return path == root or path.startswith(root + os.sep)


def temporary_roots() -> list:
    """System and account temporary directories, with filesystem aliases resolved."""
    standard = ("/tmp", "/private/tmp", "/var/tmp", "/var/folders", "/private/var/folders")
    configured = [os.environ.get(key, "") for key in ("TMPDIR", "TMP", "TEMP")]
    return list(dict.fromkeys(os.path.realpath(p) for p in (*standard, *configured) if os.path.isabs(p)))


def in_temporary_directory(path, roots=None) -> bool:
    """Whether the path resolves to a temporary directory or one of its descendants."""
    target = os.path.realpath(path).rstrip(os.sep) + os.sep
    if roots is None:
        roots = temporary_roots()
    return any(target.startswith(os.fspath(root).rstrip(os.sep) + os.sep) for root in roots)


def session_id(payload: dict | None = None) -> str:
    """The harness's own session id: from a hook payload, else the environment."""
    if payload and payload.get("session_id"):
        return str(payload["session_id"])
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "DSH_SESSION_ID", "OPENCODE_SESSION_ID",
                "ANTIGRAVITY_ROOT_CONVERSATION_ID", "ANTIGRAVITY_CONVERSATION_ID"):
        if os.environ.get(key):
            return os.environ[key]
    return ""


def root_session(thread: str) -> str:
    """The session a thread an agent spawned works in (R5, R11): a Codex rollout's first line names it (`session_id`,
    the id of the thread that began the session, beside the thread's own `id`). "" for a thread that is its own session,
    for one whose rollout is in neither of Codex's folders here, and for anything that is no thread's id. Codex hands
    its hooks the session's id and a thread's shell the thread's own (CODEX_THREAD_ID), so a seat records this to own
    its claims with its session's. OpenCode does the same (OPENCODE_SESSION_ID); its hook keeps the pair (synthesis/opencode.py)."""
    import glob
    import re
    if re.fullmatch(r"ses_\w{8,64}", thread or ""):
        return str(read_json(opencode_threads() / f"{thread}.json").get("root") or "")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", thread or ""):
        return ""
    for folder in (codex_home() / "sessions" / "*" / "*" / "*", codex_home() / "archived_sessions"):
        for found in sorted(glob.glob(str(folder / f"rollout-*-{thread}.jsonl"))):
            try:
                with open(found, encoding="utf-8") as handle:
                    meta = dict(json.loads(handle.readline()).get("payload") or {})
            except (OSError, ValueError, TypeError, AttributeError):  # a first line that names no thread names no session
                continue
            session = str(meta.get("session_id") or "")
            return session if meta.get("id") == thread and session != thread and re.fullmatch(r"[0-9a-f-]{36}", session) else ""
    return ""


# Where a harness's own command is found besides PATH, in each vendor's stable install locations (2026-10-30): the
# doctor and the release tool look there, and the guard holds an agent's write there for the principal's code (22.26).
PROGRAM_DIRS = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")
PROGRAM_PLACES = {"codex": tuple(f"/Applications/{app}.app/Contents/Resources/{p}" for p in ("codex-cli/bin/codex", "codex")
                                 for app in ("ChatGPT", "Codex")),
                  "claude": ("~/Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude",),
                  "dsh": ("/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh",),  # the desktop app's own CLI
                  "opencode": ("~/.opencode/bin/opencode", "/Applications/OpenCode.app/Contents/Resources/opencode-cli"),
                  "agy": ("/Applications/Antigravity.app/Contents/Resources/bin/language_server",)}  # the app alone: it brings no command


def codex_home() -> Path:
    """Codex's own folder: `CODEX_HOME` where it is set, else ~/.codex."""
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def opencode_dir(kind: str) -> Path:
    """OpenCode's own folder of one kind: its settings ("config"), its chats ("data") or its server's state ("state")."""
    variable, below = {"config": ("XDG_CONFIG_HOME", ".config"), "data": ("XDG_DATA_HOME", ".local/share"), "state": ("XDG_STATE_HOME", ".local/state")}[kind]
    own = os.environ.get("OPENCODE_CONFIG_DIR") if kind == "config" else ""
    return Path(own) if own else Path(os.environ.get(variable) or Path.home() / below) / "opencode"


def opencode_threads() -> Path:
    """Whose sub-agent each OpenCode session is, a file each, which its hook writes."""
    return state() / "opencode-threads"


def antigravity_config() -> Path:
    """The folder Google's Antigravity reads its hooks, plugins and MCP servers from, in the app and the command alike."""
    return Path.home() / ".gemini" / "config"


def codex_hooks_record() -> Path:
    """What setup declared in each Codex home's hooks.json, by the path Codex keys it by: setup keeps only its own in step
    and takes only its own out, and the doctor knows whose a declaration is (review round 1 of 5.21.0)."""
    return install_dir() / "codex-user-hooks.json"


# Each harness's own install locations: where the doctor finds its command line, and the only programs, beside its name
# on PATH, the judge runs for it (review round 1 of 21.3: a setting never chooses what the Stop hook runs).
PROGRAMS = {**{h: h for h in ("claude", "codex", "muse", "dsh", "opencode")}, "antigravity": "agy"}  # each harness's own command
INSTALLS = {h: tuple(f"{d}/{p}" for d in PROGRAM_DIRS) + PROGRAM_PLACES.get(p, ()) for h, p in PROGRAMS.items()}


def expand_install(candidate: str) -> list:
    """A location as it is, or a pattern's matches with the newest version folder first."""
    if "*" not in candidate:
        return [candidate]
    import glob
    import re

    def newest(path: str) -> tuple:
        return max((tuple(map(int, p.split("."))) for p in Path(path).parts if re.fullmatch(r"\d+(\.\d+)+", p)), default=())
    return sorted(glob.glob(os.path.expanduser(candidate)), key=newest, reverse=True)


def transcript_roots() -> dict:
    """Where each harness writes its record of every session, as the M5 sandbox found them."""
    env, user = os.environ, Path.home()
    return {"claude-code": Path(env.get("CLAUDE_CONFIG_DIR") or user / ".claude") / "projects",
            "codex": codex_home() / "sessions",
            "muse": Path(env.get("XDG_DATA_HOME") or user / ".local" / "share") / "muse" / "sessions",
            "dsh": Path(env.get("DSH_HOME") or user / ".dsh") / "sessions"}  # each session's log (synthesis/dsh.py)


TRANSLATED = ("opencode", "antigravity")  # each has a module here that puts its events in Claude Code's shape, and back

HOMES_KEPT = "claude-homes.json"  # in approvals(): the other Claude folders the last config the hook read in full named


def resolved(path) -> str:
    """A folder as two are compared: where it really leads, `~` read, spelled as a Mac's file system compares names, so
    a link to a folder, or its name in other capitals, is that folder (review round 1 of C2, N2)."""
    return spelled(os.path.realpath(os.path.expanduser(str(path))))


def _named_homes(config: dict, base: Path | None = None) -> tuple:
    """(the folders, why each other value names none, whether the config names any) of what the config gives as other
    Claude accounts' folders: each value of `claude_homes` and each `browser_routing` workspace's `claude_home`, each read
    on its own, `~/` read as `base` (default: this home) and a Data-volume spelling as its firmlink names it (H6), once
    each as `resolved` compares them."""
    listed, routing = config.get("claude_homes", []), config.get("browser_routing")
    spaces = routing.get("workspaces") if isinstance(routing, dict) else None
    values = (listed if isinstance(listed, list) else [listed]) + [
        m["claude_home"] for m in (spaces.values() if isinstance(spaces, dict) else ()) if isinstance(m, dict) and "claude_home" in m]
    found, problems, home = {}, [] if isinstance(listed, list) else ["claude_homes must be a list of folders"], str(base or Path.home())
    for value in values:
        text = value.strip() if isinstance(value, str) else ""
        folder = Path(firmlinked(os.path.normpath(home + text[1:] if text[:2] == "~/" else text))) if text.startswith(("/", "~/")) else None
        if folder is None:
            problems.append(f"it names {value!r}, which is no absolute or ~/ path")
        elif resolved(folder) == resolved(Path(home) / ".claude"):
            problems.append("it names ~/.claude, the default home, by that name, another spelling or a link: name only the "
                            "folders of other Claude accounts")
        else:
            found.setdefault(resolved(folder), folder)
    return list(found.values()), problems, "claude_homes" in config or bool(values)


def claude_homes(config: dict, base: Path | None = None) -> list:
    """The Claude Code configuration folders of other Claude accounts the config names, each one a seat runs from with
    `CLAUDE_CONFIG_DIR` set to it (C2, 2026-11-20): every folder in `claude_homes` and every one a `browser_routing`
    workspace binds with `claude_home`, once each (`_named_homes`). ValueError, saying why, for a list of another shape,
    a value that is no absolute or `~/` path, or ~/.claude, the default home, whose sessions share one extension pairing
    with every folder the config does not name."""
    found, problems, _ = _named_homes(config, base)
    if problems:
        raise ValueError(problems[0])
    return found


def claude_dirs(config: dict | None, strict: bool = False) -> list:
    """Every Claude Code configuration folder synthesis serves, once each as `resolved` compares them: the one this
    process's harness names (`CLAUDE_CONFIG_DIR`, else ~/.claude), then, where the config names any Claude home,
    ~/.claude and each folder named, in that order also when a seat's own process names one of them, so that what is
    built from the list (the sealed set setup stages) reads the same from any process. A value that names no folder
    drops none of the others, and the folders of the last config the hook read in full (`homes_kept`) are kept with
    them, so a config that cannot be read drops none either (review round 1 of C2, B1). With `strict`, the config's own
    folders alone, and ValueError says why a value names none."""
    own, (found, problems, named) = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"), _named_homes(config or {})
    if strict and problems:
        raise ValueError(problems[0])
    others, kept = found + ([] if strict else homes_kept()), {}
    for folder in [own] * (resolved(own) not in {resolved(o) for o in others}) + [Path.home() / ".claude"] * bool(named or others) + others:
        kept.setdefault(resolved(folder), folder)
    return list(kept.values())


def homes_kept() -> list:
    """The other Claude accounts' folders the last config the hook read in full named (`keep_homes`): what the guard keeps
    while the config cannot be read, or names a folder wrongly."""
    listed = read_json(approvals() / HOMES_KEPT).get("homes")
    return [Path(h) for h in listed if isinstance(h, str) and os.path.isabs(h)] if isinstance(listed, list) else []


def homes_unread() -> dict:
    """The config a call is judged under while the file cannot be read: one that names, beside the folders the last
    config read in full named (`homes_kept`, which `claude_dirs` adds), each ~/.claude* folder in the home, as another
    account's is named, so that no process falls back to its own folder alone (review round 1 of C2, B1). A folder that
    is a link, or whose `projects` leads anywhere but into it, is none: a command can make one whose records' memory
    notes would lie in the sealed folders (review round 2, R2-B1)."""
    home = os.path.realpath(Path.home())
    return {"claude_homes": [str(folder) for folder in Path.home().glob(".claude?*") if folder.is_dir() and os.path.realpath(folder) ==
                             os.path.join(home, folder.name) and os.path.realpath(folder / "projects") == os.path.join(home, folder.name, "projects")]}


def keep_homes(config: dict) -> None:
    """The hook's record, in the sealed approvals folder, of the other Claude folders a config it read in full names. A
    config with a value that names no folder leaves the record as it was, and so does a record that cannot be written."""
    try:
        listed = [str(home) for home in claude_homes(config)]
        if (read_json(approvals() / HOMES_KEPT).get("homes") or []) != listed:
            write_json(approvals() / HOMES_KEPT, {"homes": listed})
    except (ValueError, OSError):
        pass


def harness_settings(claude: tuple = ()) -> list:
    """Each harness's hook and sandbox settings, and the launch agents that run with full access: what an approval rests
    on as much as the runtime does, so a write there waits for the principal's code (the guard's sandbox, design 2.1).
    The plugin caches are not among them: the skills' scripts run from there, and the sandbox seals them for a shell.
    `claude`: the Claude Code folders whose settings these are (default: the one this process's harness names). Each one's
    state file holds the user's and each project's MCP servers, which Claude Code starts outside its sandbox: beside
    ~/.claude, inside any other folder and inside the one `CLAUDE_CONFIG_DIR` names, as the sandbox seals it (H14)."""
    env, user = os.environ, Path.home()
    claude, muse = [Path(c) for c in claude] or [Path(env.get("CLAUDE_CONFIG_DIR") or user / ".claude")], Path(env.get("XDG_CONFIG_HOME") or user / ".config") / "muse"
    dsh = Path(env.get("DSH_HOME") or user / ".dsh")  # its patches, its profiles with the adapter in them, its model keys
    opencode = opencode_dir("config")  # its settings, its plugins, and the environment and the password its server starts with
    named = env.get("CLAUDE_CONFIG_DIR")
    return [p for c in claude for p in (c / "settings.json", c / "settings.local.json", user / ".claude.json" if c == user / ".claude" and not (
        named and Path(named) == c) else c / ".claude.json")] + [
        codex_home() / "config.toml", codex_home() / "hooks.json", muse, user / "Library" / "LaunchAgents",
        dsh / "cordis.patch.yml", dsh / "profiles", dsh / ".credentials.yaml",
        *(opencode / name for name in ("opencode.json", "opencode.jsonc", "plugins", "plugin", "service.json")), opencode_dir("state") / "service.json",
        *(antigravity_config() / name for name in ("hooks.json", "plugins.json", "plugins", "config.json", "mcp_config.json")),
        user / ".gemini" / "antigravity-cli" / "settings.json"]


def desktop_dir() -> Path:
    """The Claude desktop app's data folder: `SYNTHESIS_CLAUDE_DESKTOP_DIR` where it is named (and the scheduled copy
    carries it, as it does each harness's folder), else the macOS one."""
    return Path(os.environ.get("SYNTHESIS_CLAUDE_DESKTOP_DIR") or Path.home() / "Library" / "Application Support" / "Claude")


def desktop_agent_roots(unread: list | None = None) -> list:
    """The `projects` folders of the Claude desktop app's local agent-mode sessions: each such session runs with a
    Claude Code configuration folder of its own (`<app>/local-agent-mode-sessions/<account>/<org>/local_<session>/
    .claude`), which `transcript_roots` never names (the audit of 2026-11-11, gap 14). They are read level by level;
    a folder on the way that cannot be listed goes into `unread` as (folder, why) and is never taken for an empty one
    (the review of 5.18.0: a glob passed such a folder over in silence, and the run stamped itself complete)."""
    found = []

    def listing(folder: Path) -> list:
        try:
            return sorted(p for p in folder.iterdir() if p.is_dir() and not p.is_symlink())
        except (FileNotFoundError, NotADirectoryError):  # a folder that is not there holds no session
            return []
        except OSError as exc:
            if unread is not None:
                unread.append((str(folder), exc.strerror or str(exc)))
            return []
    for account in listing(desktop_dir() / "local-agent-mode-sessions"):
        for org in listing(account):
            for session in (s for s in listing(org) if s.name.startswith("local_")):
                for config in (c for c in listing(session) if c.name == ".claude"):
                    found += [p for p in listing(config) if p.name == "projects"]
    return found


def harness(payload: dict | None = None, *, use_environment: bool = True) -> str:
    """The harness running this process: the one its own module names in the payload (hook.main), where its transcript
    lives, else its environment. Codex sets CODEX_THREAD_ID in its shell but not in hook processes, so a hook knows
    Codex by its rollout file."""
    named = next((name for name in TRANSLATED if isinstance((payload or {}).get(name), dict)), "")
    if named:
        return named
    where = str((payload or {}).get("transcript_path") or "")
    for name, root in transcript_roots().items():
        if where and (inside(where, str(root)) or (name == "codex" and os.path.basename(where).startswith("rollout-"))):
            return name
    if not use_environment:
        return "unknown"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "claude-code"
    if os.environ.get("CODEX_THREAD_ID"):
        return "codex"
    if os.environ.get("MUSE_SESSION_ID") or os.environ.get("MUSE_PLUGIN_ROOT"):
        return "muse"
    if os.environ.get("DSH_SESSION_ID") or os.environ.get("DSH_SHELL"):  # the adapter's hook, and dsh's shells
        return "dsh"
    if os.environ.get("OPENCODE_SESSION_ID"):
        return "opencode"
    if os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID"):
        return "antigravity"
    return "unknown"
