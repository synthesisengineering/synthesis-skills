"""DeepSeek Harness (dsh): the record an approval made there rests on, and what setup and the doctor read of it (C9).

dsh keeps each session as an append-only log (dsh-session-persistence-jsonl, read at dsh-v0.3.0-rc.4): a header line,
then one event a line ({type, data, seq, time}), at <root>/--<project>--/<the id, escaped>/session.v<N>.jsonl, the
highest N current, and by default each append batch a checksummed Zstandard frame of its own (.jsonl.zstd). The
principal's typed prompt is a user/message whose source is `user` with an rpcId and no principal; injected, automated,
inherited and other people's text never is. Python reads Zstandard from 3.14 (compression.zstd); an interpreter without
it reads no compressed log, and an approval then counts for nothing in dsh, with that reason.

synthesis's adapter (.dsh-plugin/) runs in dsh's process and hands the hook no log path: the log is found by the
session's id, only inside the sessions root setup recorded in the sealed install folder. synthesis claims protection in
dsh only as far as the adapter's live run passed (RUN), and `protection` says whether that claim is in force here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from synthesis import approvals, paths

PACKAGE = "synthesis-skills-dsh"  # the bundle's npm name, and its row's id
PROFILES = ("desktop", "web")  # the profiles with a person at the composer: an approval counts only there
FLOOR, NEXT = "0.3.0-rc.4", "0.3.1"  # the line the adapter is written for, from the release the research read
ENGINES = f">={FLOOR} <{NEXT}-0"  # its engines.dsh, by which dsh admits the bundle
FORMATS = (4,)  # the log formats read here; another is refused until synthesis reads it
FULL = "danger-full-access"
MOVES = ("working-directory/change", "workspace-root/change")  # the events that move a session's folder, and its writes with it
RUN = {"release": "0.3.0-rc.4", "date": "2026-12-21", "profile": "desktop", "system": "macOS", "synthesis": "5.70.0",
       "adapter": "7ee7d61af9256a6205a1f10fe549618794bfca7604645b5c2777c57cd0df9c09"}  # the live run that passed; its adapter code's SHA-256
SYSTEM = {"darwin": "macOS", "linux": "Linux", "win32": "Windows"}.get(sys.platform, sys.platform)  # this one, in RUN's words
LOG = re.compile(r"session(?:\.v([1-9][0-9]*))?\.jsonl(\.zstd)?")
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?")
BEGIN, END = "# synthesis-setup:begin dsh-adapter", "# synthesis-setup:end dsh-adapter"
BLOCK = (f"{BEGIN}\n# synthesis's adapter for DeepSeek Harness, kept on here: this file outranks each profile's own patch,\n"
         f"# which dsh's plugin_manager tool writes. `setup.py dsh --remove` takes this block out.\n- id: {PACKAGE}\n"
         f"  disabled: false\n{END}\n")


def home() -> Path:
    """dsh's own folder: DSH_HOME where it is set, else ~/.dsh."""
    return Path(os.environ.get("DSH_HOME") or Path.home() / ".dsh")


def installed() -> dict:
    """What setup recorded of its dsh install in the sealed install folder: dsh's home and sessions root, the profiles,
    the bundle's version and the digest of its files; {} for none."""
    found = paths.read_json(paths.install_dir() / "registrations.json").get("dsh")
    return found if isinstance(found, dict) else {}


def encode(raw: str) -> str:
    """A session id as dsh writes it in a path (format.ts, encodeSegment): each UTF-16 unit that is a letter, a digit, `.`,
    `_` or `-` as it is, any other `~XXXX`, and `.` or `..` alone escaped whole."""
    if raw in (".", ".."):
        return "~002E" * len(raw)
    units = raw.encode("utf-16-le", "surrogatepass")
    codes = [int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2)]
    return "".join(chr(c) if c < 128 and re.fullmatch(r"[A-Za-z0-9._-]", chr(c)) else f"~{c:04X}" for c in codes)


def record(session_id: str) -> str:
    """The session's log: the newest generation in its folder under the sessions root setup recorded, found by its id
    alone; '' where there is none, two projects hold the id, the newest generation is kept in both encodings, or the file
    is a link or leads out of the root. A root the environment names is never read."""
    import glob
    root = str(installed().get("sessions") or "")
    if not session_id or not os.path.isabs(root):
        return ""
    folders = glob.glob(os.path.join(glob.escape(root), "*", glob.escape(encode(session_id))))
    try:
        names = os.listdir(folders[0]) if len(folders) == 1 else []
    except OSError:
        names = []
    found: dict = {}
    for name in names:
        match = LOG.fullmatch(name)
        found.setdefault(int(match[1] or 0) if match else -1, []).append(name)
    newest = found.get(max(found, default=-1), []) if max(found, default=-1) >= 0 else []
    path = os.path.join(folders[0], newest[0]) if len(newest) == 1 else ""
    return path if path and os.path.isfile(path) and not os.path.islink(path) and paths.inside(
        os.path.realpath(path), os.path.realpath(root)) else ""


def owns(path: str) -> bool:
    """Whether a record is a dsh log: it lies inside the sessions root setup recorded."""
    root = str(installed().get("sessions") or "")
    return bool(path) and os.path.isabs(root) and paths.inside(os.path.realpath(path), os.path.realpath(root))


def read(path: str) -> tuple:
    """(the header, [(each event's line, the event)]) of a log's committed part: a final line or frame dsh is still
    writing is left out, as dsh's own reader leaves it. Uncounted, saying why, where the log cannot be read whole."""
    with open(path, "rb") as handle:
        data = handle.read()
    text = _decoded(data, path) if path.endswith(".zstd") else data[:data.rfind(b"\n") + 1]
    rows = [line for line in text.split(b"\n") if line.strip()]
    try:
        parsed = [json.loads(line) for line in rows]
    except ValueError:
        raise approvals.Uncounted(f"dsh's log {path} holds a line that is no JSON, so it is not read") from None
    if not parsed or not isinstance(parsed[0], dict) or parsed[0].get("type") != "session":
        raise approvals.Uncounted(f"dsh's log {path} begins with no session header, so it is not read")
    if parsed[0].get("version") not in FORMATS or not all(isinstance(event, dict) for event in parsed[1:]):
        raise approvals.Uncounted(f"dsh's log {path} is in format {parsed[0].get('version')!r}, which synthesis does not read "
                                  f"yet (it reads {', '.join(map(str, FORMATS))})")
    return parsed[0], list(zip(rows[1:], parsed[1:]))


def _decoded(data: bytes, path: str) -> bytes:
    """A compressed log's committed lines: its complete frames, sized without decoding and then decoded in one call, the
    last left out while dsh is still writing it (a cut there can only hide a prompt, never add one). Uncounted where this
    Python has no compression.zstd, or a complete frame does not decode."""
    try:
        from compression import zstd
    except ImportError:
        raise approvals.Uncounted(
            f"dsh's log of this session is Zstandard-compressed, and Python {sys.version_info[0]}.{sys.version_info[1]}, which "
            "runs the hook, has no compression.zstd (3.14 and later have it), so it cannot be read") from None
    view, at = memoryview(data), 0
    while at < len(data):
        try:
            at += zstd.get_frame_size(view[at:])
        except zstd.ZstdError:
            break
    try:
        return zstd.decompress(data[:at]) if at else b""
    except zstd.ZstdError as exc:
        raise approvals.Uncounted(f"dsh's log {path} holds a frame that does not decode ({exc}), so it is not read") from None


def typed(source) -> bool:
    """Whether a message's source is the principal typing at the composer: `user` with the rpcId of the call that carried
    it and no principal, which dsh names for a LiveShare viewer or any caller but the owner. An SDK's or a headless task's
    prompt (`user` with no rpcId), a retry, a schedule, a goal's round and every injected context are not."""
    return (isinstance(source, dict) and source.get("kind") == "user" and isinstance(source.get("rpcId"), str)
            and bool(source["rpcId"]) and "principal" not in source)


def typed_text(messages) -> str:
    """What the principal typed among the messages dsh claimed for a step, as the adapter hands them to the prompt hook."""
    return "\n\n".join(str(m.get("text") or "") for m in (messages if isinstance(messages, list) else [])
                       if isinstance(m, dict) and typed(m.get("source")))


def _typed(header: dict, events: list) -> list:
    """(when, its texts, the SHA-256 of its line) for each prompt the principal typed in this session: after the cut a
    fork's log marks where its own history begins (the last `session/end-seed` that says it inherited)."""
    cut = max((i for i, (_, e) in enumerate(events) if e.get("type") == "session/end-seed" and isinstance(e.get("data"), dict)
               and e["data"].get("inherited") is True), default=-1)
    if header.get("isSeeded") is True and cut < 0:
        raise approvals.Uncounted("dsh's log of this session is a fork's and names no seed marker where its own history "
                                  "begins, so none of it counts")
    found = []
    for line, event in events[cut + 1:]:
        data, when = event.get("data") if isinstance(event.get("data"), dict) else {}, event.get("time")
        if event.get("type") == "user/message" and typed(data.get("source")) and type(when) in (int, float):
            texts = [b["text"] for b in (data.get("content") if isinstance(data.get("content"), list) else [])
                     if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]
            found.append((when / 1000, texts, hashlib.sha256(line).hexdigest()))
    return found


def prompts(path: str) -> list:
    """`_typed` of the log at `path`, which is read as `read` reads it."""
    return _typed(*read(path))


def _sealed() -> list:
    """The folders no shell of a session whose approvals count may write: the synthesis home, and dsh's home (its patches,
    its profiles and the adapter in them) and sessions root, as setup recorded them."""
    mine = installed()
    return [str(paths.home())] + [mine[key] for key in ("home", "sessions") if isinstance(mine.get(key), str) and mine[key]]


def _overlap(folder: str, sealed: list) -> str:
    """The sealed folder a writable folder holds or lies in, else ''."""
    real = paths.resolved(folder)
    for one in sealed:
        theirs = paths.resolved(one)
        if real == theirs or theirs.startswith(real.rstrip(os.sep) + os.sep) or real.startswith(theirs.rstrip(os.sep) + os.sep):
            return one
    return ""


def refusal(header: dict | None, events: list, session: dict | None) -> str:
    """Why no prompt in this session carries an approval ('' where one may): a profile with no person typing, a working
    folder, its first or one its log shows it moved to, that holds a sealed folder or lies in one, a log that shows full
    access, or, where the adapter hands the hook the sandbox dsh resolved for the call, one at full access, one with such
    a writable folder, or none it could say."""
    profile = os.environ.get("DSH_PROFILE", "")
    if profile not in PROFILES:
        return (f"this DeepSeek Harness session runs in the {profile or 'unnamed'} profile, where no prompt is the principal "
                f"typing: an approval counts only in the {' and '.join(PROFILES)} profiles")
    sealed, facts = _sealed(), (session or {}).get("dsh")
    sandbox = facts.get("sandbox") if isinstance(facts, dict) else {}
    given = sandbox if isinstance(sandbox, dict) else {}
    extra = given.get("additionalWritableRoots") if isinstance(given.get("additionalWritableRoots"), list) else []
    moved = [e["data"].get("cwd") if isinstance(e.get("data"), dict) else None for e in events if e.get("type") in MOVES]
    if (header is not None and not isinstance(header.get("cwd"), str)) or not all(isinstance(folder, str) for folder in moved):
        return "dsh's log of this session names no working folder, so where its shells may write is unknown"
    for folder, said in [(one, "working folder") for one in [(header or {}).get("cwd"), given.get("workspaceRoot")] + moved] + [
            (root, "writable folder") for root in extra]:
        held = _overlap(folder, sealed) if isinstance(folder, str) and folder else ""
        if held:
            return f"its {said} {folder} holds or lies in {held}, which dsh's sandbox then lets its shells write"
    if any(e.get("type") == "sandbox/mode" and isinstance(e.get("data"), dict) and e["data"].get("mode") == FULL for e in events):
        return f"dsh's log of this session shows a turn at full access ({FULL}), when its shells could write the sealed folders"
    if not isinstance(sandbox, dict):
        return "dsh did not say how this session's sandbox is set, so whether its shells can write the sealed folders is unknown"
    return f"dsh runs this call at full access ({FULL}), where its shells can write the sealed folders" if sandbox.get("mode") == FULL else ""


def uncounted(session: dict) -> str:
    """Why the prompt hook grants nothing in this dsh session ('' where it may): `refusal`, read with the session's log
    where there is one to read (a log not yet written leaves it to the check when the grant is spent)."""
    path = record(paths.session_id(session))
    try:
        header, events = read(path) if path else (None, [])
    except (approvals.Uncounted, OSError) as exc:
        return str(exc)
    return refusal(header, [event for _, event in events], session)


def showing(path: str, code: str, since: float, session: dict | None = None, *, until: float | None = None) -> tuple | None:
    """(when, the SHA-256 of its line) of the newest prompt in a dsh log that shows the principal typing approve <code>
    after `since`; None for none. Uncounted where the session's prompts carry no approval (`refusal`)."""
    header, events = read(path)
    why = refusal(header, [event for _, event in events], session)
    if why:
        raise approvals.Uncounted(why)
    first = None
    for when, texts, line in reversed(_typed(header, events)):
        if when > since and (until is None or when <= until) and any(code in approvals.typed_codes(text) for text in texts):
            if until is None:
                return when, line
            if first is None or when < first[0]:
                first = when, line
    return first


def _key(text: str):
    found = VERSION.fullmatch(text or "")
    return (tuple(int(n) for n in found.group(1, 2, 3)), found[4].split(".") if found[4] else None) if found else None


def _earlier(a: list, b: list) -> bool:
    """SemVer's order of two prereleases: numeric identifiers numerically and below alphanumeric ones, a shorter list of
    equal identifiers first."""
    for x, y in zip(a, b):
        if x != y:
            return int(x) < int(y) if x.isdigit() and y.isdigit() else x.isdigit() if x.isdigit() != y.isdigit() else x < y
    return len(a) < len(b)


def inside(version: str) -> bool:
    """Whether a dsh version is inside the line the adapter is written for (`ENGINES`): FLOOR, its later prereleases and
    its release, and nothing of the next patch line."""
    found, floor = _key(version), _key(FLOOR)
    return bool(found) and found[0] == floor[0] and (found[1] is None or not _earlier(found[1], floor[1]))


def version_of(binary: str) -> str:
    """What `<dsh> --version` prints, stdin closed and bounded in time; '' where that is no version."""
    try:
        said = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return said.strip() if _key(said.strip()) else ""


def protection(version: str, profiles, read: dict) -> tuple:
    """(status, sentence) of what synthesis claims in this dsh, given the version it says, the profiles the adapter is
    installed in and {line: status} of the doctor's `dsh plugin` and `dsh record` lines (one not read left out): "ok" only
    where the live run's step 1 holds (those two ok, and the run's release, inside the line, so `dsh version` is ok), on
    the run's system, with the adapter in the profile the run covered; else "warn" with the first reason it does not."""
    ran = (f"the adapter's live run passed on dsh {RUN['release']} on {RUN['date']}, in the {RUN['profile']} app on {RUN['system']} "
           f"with the adapter of synthesis {RUN['synthesis']} (docs/runtime-integration.md, What synthesis claims in DeepSeek Harness)")
    line = next((name for name in ("dsh plugin", "dsh record") if read.get(name) != "ok"), "")
    why = ("its adapter is not installed (setup.py dsh installs it, on the principal's code)" if not profiles else
           "no version was read from dsh" if not version else
           f"this is dsh {version}, and the run has not been made on that release" if version != RUN["release"] else
           f"this system is {SYSTEM}, and the run was made on {RUN['system']}" if SYSTEM != RUN["system"] else
           f"its adapter is installed only in the {' and '.join(profiles)} profile, which the run did not cover"
           if RUN["profile"] not in profiles else
           (f"the claim needs the doctor's dsh plugin, dsh version and dsh record lines ok, and its {line} line "
            + (f"is {read[line]}" if read.get(line) else "was not read")) if line else "")
    return (("warn", f"synthesis claims no protection in this DeepSeek Harness, since {why}; {ran}") if why else
            ("ok", f"synthesis claims protection in this DeepSeek Harness only for a session of the {RUN['profile']} app at "
                   "dsh's workspace-write default whose working folder and writable roots neither hold nor lie in synthesis's or "
                   f"dsh's own folders, within the other limits the contract names; {ran}"))


def package_files(folder) -> dict:
    """{path inside the package: its bytes} of every file in an installed package's folder; {} where there is none."""
    found = {}
    for top, dirs, names in os.walk(folder):
        dirs.sort()
        for name in sorted(names):
            spot = os.path.join(top, name)
            if os.path.isfile(spot):
                with open(spot, "rb") as handle:
                    found[os.path.relpath(spot, folder).replace(os.sep, "/")] = handle.read()
    return found


def digest(files: dict) -> str:
    """The SHA-256 of a package's files, each by its path and its length: what setup records and the doctor compares."""
    made = hashlib.sha256()
    for name in sorted(files):
        made.update(f"{name}\0{len(files[name])}\0".encode("utf-8") + files[name])
    return made.hexdigest()


def setting(text: str, row: str, key: str) -> str:
    """The value a patch file gives one key of a row, as written ('' where it gives none): `disabled` or another key of
    the row itself, or `config.<key>` of its config. Read line by line, for the doctor to report, never to act on."""
    lines, found = text.splitlines(), ""
    for at, line in enumerate(lines):
        head = re.match(rf"""(\s*)-\s+id:\s*['"]?{re.escape(row)}['"]?\s*(?:#.*)?$""", line)
        if not head:
            continue
        own, config = len(head[1]) + 2, False
        for later in lines[at + 1:]:
            depth, said = len(later) - len(later.lstrip()), re.match(r"""\s*([\w-]+):\s*(.*?)\s*(?:#.*)?$""", later)
            if later.strip() and not later.lstrip().startswith("#") and depth < own:
                break
            if said and depth == own:
                config, found = said[1] == "config", said[2] if said[1] == key else found
            elif said and config and depth > own and key == f"config.{said[1]}":
                found = said[2]
    return found.strip("'\"")
