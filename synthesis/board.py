"""Coordination board: who is working where, and messages between sessions (R2).

Each session is one small JSON file, so no hook ever re-reads a large shared
file. A claim is an absolute path or pattern covering everything beneath what it
names (held with a trailing "/**"), except a claim on an existing file; `*` inside
a segment matches within that segment only (it never crosses "/").
A message goes to exactly one live session, named by its id, its short name or
`project:<id>`; an address that names none or several is refused, never guessed.
"""

from __future__ import annotations

import base64
import fnmatch
import hashlib
import json
from contextlib import contextmanager, suppress
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from synthesis import paths

STALE_SECONDS = 8 * 3600
SCHEMA = 1  # a session file from a newer synthesis says so; a reader never rewrites it
NEWER: list[str] = []  # session files this reader met in a newer schema, for `synthesis who`
GLOB = set("*?[")
BROADCAST_SECONDS = 3600


def short_name(session_id: str) -> str:
    """Six letters and digits from a hash of the id: harness ids that share a
    prefix (UUIDv7 ids start with their creation time) still get distinct names."""
    return base64.b32encode(hashlib.sha256(session_id.encode("utf-8")).digest()).decode()[:6].lower()


@dataclass
class Session:
    session: str
    short: str = ""
    harness: str = ""
    project: str = ""
    goal: str = ""
    cwd: str = ""
    claims: list[str] = field(default_factory=list)
    ceded: list[str] = field(default_factory=list)  # claims another session took over while this one was stale
    briefed: str = ""  # the project whose brief this session was last given
    version: str = ""  # the runtime release this session last saw; a newer one earns a note once
    ended: float = 0.0  # when its last turn ended, for the next prompt's time-away note
    prompted: float = 0.0  # when its last turn began: one that ends after a wake and then idles shows the wake lost
    root: str = ""  # the Codex session a thread an agent spawned works in, whose claims are its own (R5, R11)
    started: float = 0.0
    seen: float = 0.0
    schema: int = SCHEMA

    def __post_init__(self):
        self.short = self.short or short_name(self.session)

    @property
    def stale(self) -> bool:
        """Quiet past the threshold. A session with no recorded time keeps blocking."""
        return bool(self.seen) and time.time() - self.seen > STALE_SECONDS

    @property
    def reachable(self) -> bool:
        """Not stale, or holding a live wait: mail reaches a waiting seat for its whole bound (2026-11-12: refused at nine hours)."""
        from synthesis import wait  # imported here: wait imports this module
        return not self.stale or bool(wait.live(self.session))

    @property
    def awake(self) -> bool:
        """Reachable, or wakes by its own watcher (2026-12-30: an open chat, quiet for nine hours, got no message and no wake)."""
        from synthesis import wait
        return self.reachable or wait.watched(self.session)


class ClaimConflict(Exception):
    pass


class AddressError(ValueError):
    pass


class NobodyHere(AddressError):
    """The address names nothing on this Mac: it may be meant for a chat on another (`macs.elsewhere`)."""


def _session_file(session_id: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in session_id)
    if not safe:
        raise ValueError("session id is empty")
    return paths.board() / "sessions" / f"{safe}.json"


def _session(data: dict) -> Session:
    session = Session(**{k: v for k, v in data.items() if k in Session.__dataclass_fields__})
    session.claims = [as_claim(c) for c in session.claims]  # a claim stored as a bare folder covers its files
    return session


def load(session_id: str) -> Session | None:
    data = paths.read_json(_session_file(session_id))
    return _session(data) if data else None


def save(session: Session) -> None:
    paths.write_json(_session_file(session.session), asdict(session))


def sessions(*, strict: bool = False) -> list[Session]:
    directory = paths.board() / "sessions"
    found = []
    if strict:  # A failed directory listing must not look like an unclaimed checkout.
        try:
            files = [p for p in directory.iterdir() if p.name.endswith(".json")]
        except FileNotFoundError:
            if directory.is_symlink():
                raise
            files = []
    else:
        files = directory.glob("*.json") if directory.is_dir() else []
    for file in sorted(files):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            claims = data.get("claims", [])
            if strict and (not isinstance(claims, list) or not all(isinstance(c, str) and c.strip() for c in claims)):
                raise ValueError("invalid claim list")
            if int(data.get("schema", 1)) > SCHEMA:
                if strict:
                    raise ValueError("newer session format")
                if file.name not in NEWER:
                    NEWER.append(file.name)
            found.append(_session(data))
        except (AttributeError, TypeError, ValueError) as exc:
            if strict:
                raise ValueError(f"cannot verify claims in {file.name}") from exc
            continue
    return found


def touch(session_id: str, **updates) -> Session:
    """Register or refresh a session; updates only the given fields, and never forgets a known harness."""
    session = touched(session_id, **updates)
    save(session)
    return session


def touched(session_id: str, **updates) -> Session:
    """`touch`'s record before it is kept."""
    now = time.time()
    session = load(session_id) or Session(session=session_id, started=now)
    for key, value in updates.items():
        if value is not None and not (key == "harness" and value == "unknown" and session.harness):
            setattr(session, key, value)
    session.seen = now
    return session


def normalize(claim: str) -> str:
    """One spelling per path: `~` expanded and the literal prefix resolved through symlinks and the Data volume's
    firmlinks (`paths.real`, H6). The part from the first glob segment on is kept as written (a pattern cannot be resolved)."""
    subtree = claim.endswith("/**")
    parts = Path(os.path.expanduser(claim[:-3] if subtree else claim)).parts
    i = next((k for k, part in enumerate(parts) if GLOB & set(part)), len(parts))
    prefix = paths.real(os.path.join(*parts[:i]) if i else ".")
    return os.path.join(prefix, *parts[i:]) + ("/**" if subtree else "")


def as_claim(claim: str) -> str:
    """A claim as held: normalized, and covering everything beneath what it names unless that is an existing
    file. 2026-10-22: two folders claimed by name covered none of their files; 2026-10-29: the pattern
    `meeting-preps/2026-11-02-*` covered none of the files inside the folders it matched. Each time handoff
    left claimed files uncommitted and printed READY. Paths being checked keep `normalize`: writing into a
    folder is not writing every file in it."""
    norm = normalize(claim)
    return norm if norm.endswith("/**") or os.path.isfile(norm) else norm + "/**"


def _parts(claim: str) -> tuple[tuple[str, ...], bool]:
    return split_claim(normalize(claim))


def split_claim(claim: str) -> tuple:
    """Split a claim already normalized when its session was read."""
    subtree = claim.endswith("/**")
    return Path(claim[:-3] if subtree else claim).parts, subtree


def _segment(x: str, y: str) -> bool:
    gx, gy = GLOB & set(x), GLOB & set(y)
    if gx and gy:
        return True  # two patterns may meet; refusing is the safe answer
    if gx or gy:
        return fnmatch.fnmatchcase(y, x) if gx else fnmatch.fnmatchcase(x, y)
    return x == y


def overlaps(a: str, b: str) -> bool:
    """Whether some path falls under both claims."""
    return split_overlap(_parts(a), _parts(b))


def split_overlap(a: tuple, b: tuple) -> bool:
    """`overlaps` for two claims split as `_parts` splits them: a caller comparing many splits each once."""
    (pa, sa), (pb, sb) = a, b
    if not all(_segment(x, y) for x, y in zip(pa, pb)):
        return False
    if len(pa) == len(pb):
        return True
    return (sa and len(pa) < len(pb)) or (sb and len(pb) < len(pa))


def covered(claims: list, real: str, files: list) -> list:
    """The paths of a repository at `real` these split claims cover, an untracked folder ("dir/") as all beneath it; with
    no path, [""] where one covers any part of it. A claim outside the repository is compared with none of its paths."""
    near = [c for c in claims if split_overlap(c, (Path(real).parts, True))]
    if not near or not files:
        return [""] if near else []
    return [f for f in files if any(split_overlap(c, (Path(real, f).parts, f.endswith("/"))) for c in near)]


def holders(path: str, *, exclude: str = "", root: str = "", among: list[Session] | None = None) -> list[Session]:
    """Live sessions whose claims cover or overlap `path`, other than those that own it with `exclude` (`mine`). A caller
    that asks about several paths reads the board once (`sessions`) and gives it as `among`. `path` is resolved once, and
    each claim was when its session was read (A98)."""
    at = _parts(path)
    return [s for s in (sessions() if among is None else among)
            if not mine(s, exclude, root) and not s.stale and any(split_overlap(split_claim(c), at) for c in s.claims)]


def mine(seat: Session, me: str, root: str = "") -> bool:
    """Whether a seat owns its claims with session `me` (R5, R11): it is `me`, or the Codex session `me` works in (`root`,
    which a check run from a thread's shell reads from the thread's rollout), or a seat recorded as working in either. A
    hook names only the session its harness gives it, so what a seat records never adds a session to its owner."""
    return bool({seat.session, seat.root} & ({me, root} - {""}))


@contextmanager
def _claim_lock(name: str = "claims.lock"):
    """One claim decision at a time, so two sessions can't both win the same path (with `wakes.lock`, a seat's one wake)."""
    import fcntl

    with paths.append(paths.board() / name) as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def claim(session_id: str, claims: list[str], *, take_stale: bool = False, **updates) -> Session:
    with _claim_lock():
        return _claim(session_id, claims, previous=None, take_stale=take_stale, **updates)


def _claim(session_id: str, claims: list[str], *, previous: Session | None, take_stale: bool = False, **updates) -> Session:
    normalized = [as_claim(c) for c in claims]
    ceding, root = [], updates.get("root") or getattr(load(session_id), "root", "")
    from synthesis import project
    project.check_claims(normalized, root or session_id)
    for other in sessions():  # decide everything before changing anything
        if mine(other, session_id, root):  # its own, its session's and its session's other threads' (R5, R11)
            continue
        hit = [o for o in other.claims if any(overlaps(c, o) for c in normalized)]
        # A plan takeover holds this lock and retains its silent owner's exact file until the plan is saved.
        if previous == other and len(hit) == 1 and hit == normalized and not GLOB.intersection(hit[0]):
            continue
        if not hit:
            continue
        wanted = next(c for c in normalized if any(overlaps(c, o) for o in hit))
        if not other.stale or not take_stale:
            raise ClaimConflict(
                f"{wanted} overlaps a claim held by {other.session} ({other.harness}, project "
                f"{other.project or '-'}: {other.goal or 'no goal'})"
                + ("; it is stale, retry with --take" if other.stale else ""))
        ceding.append((other, hit))
    for other, hit in ceding:  # stale claims move to `ceded`, kept on record, never silently dropped
        other.claims = [o for o in other.claims if o not in hit]
        other.ceded = sorted(set(other.ceded) | set(hit))
        save(other)
        notify(other.session, session_id, "Took over your stale claim(s): " + ", ".join(hit)
               + f". They are listed under `ceded` in your session file; ask {session_id} before working there again.")
    session = touch(session_id, **updates)
    session.claims = sorted(set(session.claims) | set(normalized))
    save(session)
    from synthesis import checkout  # the claims log names the last claimant of a path later (2026-10-20)
    checkout.log_claims(session_id, session.project, "claim", normalized)
    return session


def release(session_id: str, claims: list[str] | None = None) -> Session | None:
    session = load(session_id)
    if session is None:
        return None
    gone = None if claims is None else {normalize(c) for c in claims}
    kept = [] if gone is None else [c for c in session.claims if c not in gone and c.removesuffix("/**") not in gone]
    from synthesis import checkout
    checkout.log_claims(session_id, session.project, "release", [c for c in session.claims if c not in kept])
    session.claims = kept
    save(session)
    return session


def _describe(found: list[Session]) -> str:
    from synthesis import wait  # imported here: wait imports this module
    now = time.time()

    def mark(s: Session) -> str:  # as `who` marks a seat: until when it waits, or that nothing reaches it
        until = max((w["until"] for w in wait.live(s.session)), default=0)
        return time.strftime(", waiting until %H:%M", time.localtime(until)) if until else "" if s.awake else ", stale"
    return "".join(f"\n  {s.session} (short {s.short}, project {s.project or '-'}, {s.harness or 'harness ?'}, "
                   f"last seen {int((now - s.seen) / 60)} min ago{mark(s)})"
                   for s in found[:20]) + (f"\n  ... and {len(found) - 20} more" if len(found) > 20 else "")


def resolve(address: str, *, exclude: str = "") -> Session:
    """The one live session an address names: its session id, its short name, or
    `project:<id>`. Zero or several matches raise AddressError listing the candidates."""
    address = address.strip()
    pool = [s for s in sessions() if s.session != exclude]
    if address.startswith("project:"):
        matches = [s for s in pool if s.project and s.project == address[len("project:"):]]
    else:
        matches = [s for s in pool if address and address in (s.session, s.short)]
    alive = [s for s in matches if s.reachable] or [s for s in matches if s.awake]
    if len(alive) == 1:
        return alive[0]
    if alive:
        raise AddressError(f"{address!r} names {len(alive)} live sessions; nothing was sent. "
                           f"Address one of them by session id:{_describe(alive)}")
    if matches:
        raise AddressError(f"{address!r} names only stale sessions; nothing was sent:{_describe(matches)}")
    others = [s for s in pool if s.reachable]
    raise NobodyHere(f"{address!r} names no live session; nothing was sent. Addresses are a session id, "
                     "its short name or project:<id> (display names and titles are not addresses). "
                     + (f"Live sessions:{_describe(others)}" if others else "No other session is live."))


def _box(address: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_.:" else "_" for c in address).replace(":", "__")
    return paths.board() / "messages" / safe


def _post(box: str, data: dict, message_id: str = "") -> Path:
    """A message in a box, under an id of its own or the one it was sent by on another Mac (`macs`)."""
    path = _box(box) / f"{message_id or f'{time.time_ns()}-{os.getpid()}'}.json"
    paths.write_json(path, {**data, "at": time.time()})
    return path


def notify(session_id: str, sender: str, text: str) -> Path:
    """A notice to one exact session id, live or stale: used when taking over or releasing its claims."""
    return _post(session_id, {"to": session_id, "from": sender, "text": text})


def once(sender: str, target: str, text: str) -> None:
    """Refuse the same text to a second chat within the hour: that is a broadcast."""
    mark = paths.board() / "sent" / _session_file(sender).stem / hashlib.sha256(text.strip().encode("utf-8", "replace")).hexdigest()[:24]
    earlier = paths.read_json(mark)
    if earlier.get("to", target) != target and time.time() - earlier.get("at", 0) < BROADCAST_SECONDS:
        raise AddressError(f"the same text already went to {earlier['to']}; sending it to {target} "
                           "too is a broadcast. Address the project with a durable message instead.")
    paths.write_json(mark, {"to": target, "at": time.time()})


def message(to: str, sender: str, text: str, *, durable: bool = False) -> Path:
    """Deliver to the one live session `to` names; it sees the message at its next prompt.

    A durable message to `project:<id>` instead reaches every session that works on
    the project, now or later, once each. A project-addressed message that is not
    durable is never replayed to a session that joins the project afterwards.
    """
    if not sender:
        raise AddressError("a message must carry the sender's session id")
    if not text.strip():
        raise AddressError("the message is empty")
    tracked = False
    if (paths.board() / "assignments").is_dir():
        from synthesis import assignments
        tracked = assignments.matches(sender, to, text)
        if tracked and not durable:
            raise AddressError("use --durable to place this assignment in the addressed project's inbox")
    if durable:
        from synthesis import project  # imported here: project imports this module

        name = to[len("project:"):] if to.startswith("project:") else ""
        if not name:
            raise AddressError("a durable message goes to project:<id>")
        if project.find(name) is None and not any(s.project == name for s in sessions()):
            raise NobodyHere(f"no project named {name!r} is on the board or in the knowledge roots; nothing was sent")
        if tracked:
            return assignments.deliver(sender, to, text)
        return _post(to, {"to": to, "from": sender, "text": text, "durable": True})
    name = to.strip()[len("project:"):] if to.strip().startswith("project:") else ""
    if name and not any(s.project == name and s.reachable for s in sessions() if s.session != sender):
        return message(to.strip(), sender, text, durable=True)  # nobody is on it now: its next session reads it (2026-10-20)
    target = resolve(to, exclude=sender)
    acknowledgment = {}
    if text.startswith("Acknowledged assignment "):
        from synthesis import assignments
        acknowledgment = assignments.acknowledgment(sender, target.session, text)
    once(sender, target.session, text)
    return _post(target.session, {"to": to, "session": target.session, "from": sender, "text": text, **acknowledgment})


def delivery(file: Path, to: str, sender: str, text: str, *, durable: bool):
    """Check the actual inbox before reporting delivery or waking a recipient."""
    import re
    posted = paths.read_json(file)
    address = to.strip()
    reached = posted.get("session")
    if (posted.get("from") != sender or posted.get("to") != to or posted.get("text") != text
            or not re.fullmatch(MESSAGE_ID + r"\.json", file.name) or file.is_symlink()):
        raise AddressError("the stored message does not match the request")
    if posted.get("durable") is True:
        if not to.startswith("project:") or reached is not None or file.parent != _box(to):
            raise AddressError("the stored project address differs")
        return posted, None
    if (durable or "durable" in posted or not isinstance(reached, str) or not reached
            or reached == sender or file.parent != _box(reached)):
        raise AddressError("the stored session differs")
    target = load(reached)
    if (not target or target.session != reached or
            address not in (target.session, target.short, "project:" + target.project)):
        raise AddressError("the recipient no longer matches the address")
    return posted, target


def author(sender: str) -> str:
    """A sender by its short name, with its Mac where it is on another (`<session>@<Mac>`)."""
    session, _, mac = sender.partition("@")
    return short_name(session) + (f"@{mac}" if mac else "")


def message_heading(message: dict) -> str:
    """Give a receiving chat the same assignment ID in its prompt and inbox, and, of a chat on another Mac, what it works on,
    when it wrote and how to answer it."""
    receipt = f" (assignment receipt {message['id']})" if message.get("assignment") is True else ""
    far = message.get("far")
    if not isinstance(far, dict) or "@" not in message["from"]:
        return f"from {message['from']} to {message['to']}{receipt}"
    who, at = author(message["from"]), far.get("at")
    sent = time.strftime(", sent %b %d %H:%M", time.localtime(at)) if type(at) in (int, float) and 0 < at < time.time() + 86400 else ""
    return (f"from {who} (project {str(far.get('project') or '-')[:80]}, {str(far.get('harness') or 'harness ?')[:80]}, on another Mac{sent}) "
            f"to {message['to']}, answered with `synthesis msg {who} \"...\"`")


AUTOPILOT_WAKE = "Autopilot wake for the plan at "  # how a run's scheduled prompt begins (synthesis-autopilot's wake_prompt)
NUDGE = "A board message is waiting for this session. Run `synthesis inbox` to read it."  # a wake's text, fixed: nothing else
WAKE_GRACE = 60  # the seconds a harness has to deliver a wake once the turn it was queued behind has ended


def _wake(session_id: str) -> Path:
    return paths.board() / "wakes" / _session_file(session_id).name


def claim_wake(session_id: str) -> float:
    """The one wake a seat may hold (A91, 2026-12-21: three queued behind one long turn, each for mail read meanwhile,
    ran as three turns at its end): 0 when the caller is to queue it, recorded now; else when the pending one was queued,
    whose delivery shows every message that came before it. One its harness lost (a turn that ended after it, then
    WAKE_GRACE seconds with no turn begun) or older than STALE_SECONDS is not pending."""
    with _claim_lock("wakes.lock"):
        at, me, now = float(paths.read_json(_wake(session_id)).get("at", 0)), load(session_id), time.time()
        if at and now - at < STALE_SECONDS and not (me and me.ended > max(at, me.prompted) and now - me.ended > WAKE_GRACE):
            return at
        paths.write_json(_wake(session_id), {"at": now})
        return 0.0


def ask_wake(session_id: str, sender: str) -> None:
    """Leave a wake for the next hook to start (`hook._asked_wakes`): a mark whose name says whom to wake and for whom."""
    paths.touch(paths.board() / "asked-wakes" / f"{_session_file(session_id).stem}@{_session_file(sender).stem}")


def woken(session_id: str, prompt: str) -> bool:
    """Whether a prompt is a wake being delivered. Its record goes before the prompt hook reads the inbox, so a message
    that comes after that read is woken for anew, and one that came before it is in the read."""
    if prompt.strip() != NUDGE:
        return False
    with suppress(OSError):  # a record that cannot be taken away costs a later wake its nudge, never this prompt
        paths.remove(_wake(session_id))
    return True


def _held(session_id: str, box: str, read_too: bool = False):
    """The messages a box holds for a session: those it has not been shown, or with read_too every one. The inbox and
    the hint for a session bound to no project both read this, so they cannot disagree about what is delivered."""
    return (f for f in sorted(_box(box).glob("*.json")) if read_too or not _read_marker(session_id, f.name).exists())


def inbox(session_id: str, project: str = "", *, mark_read: bool = False, recent_hours: float = 0, others: list | None = None) -> list[dict]:
    """The session's unread messages, oldest first; with recent_hours, every message from that many hours
    back, read or not, so one that was cut or missed can be read again. Each carries its file name as `id`.
    mark_read marks exactly the messages returned. A file that holds no message, which any agent's shell can leave there,
    goes into `others`: it once ended the hook that reads a prompt, and with it each approval typed in that chat."""
    boxes = [session_id] + ([f"project:{project}"] if project else [])
    since = time.time() - recent_hours * 3600 if recent_hours else None
    found = []
    for box in boxes:
        for file in _held(session_id, box, since is not None):
            message = {**paths.read_json(file), "id": file.name}
            if type(message.get("at")) not in (int, float) or not all(isinstance(message.get(k), str) for k in ("from", "text")):
                if others is not None:
                    others.append(file)
            elif since is None or message["at"] >= since:
                found.append(message)
    found.sort(key=lambda m: m["at"])
    if mark_read:
        mark_read_messages(session_id, found)
    return found


def waiting(session_id: str) -> list[str]:
    """Projects whose mail this session's inbox would hold if it bound to one now, the newest mail first (2026-11-11:
    a session bound to no project polled for half an hour beside mail addressed to its project)."""
    names = sorted(box.name[len("project__"):] for box in (paths.board() / "messages").glob("project__*"))
    newest = {name: max((f.stat().st_mtime for f in _held(session_id, f"project:{name}")), default=None) for name in names}
    return sorted((name for name in names if newest[name] is not None), key=lambda name: -newest[name])


MESSAGE_ID = "[0-9]{1,20}-[0-9]{1,10}"  # a message's file name before .json: its time in nanoseconds and its writer's process
CARRIED_MAX = 64 * 1024  # a carried message larger than this is named, never read


def undelivered(project: str) -> list[dict]:
    """The durable messages to project:<project> that no session on this Mac other than its sender has been shown, and
    that this Mac has not carried before, each with its `id` (plan item 13.5, part 4: a handoff carries these). A
    sender shown its own message has delivered it to no one (5.20.0's first review, F3)."""
    import re
    readers: dict = {}
    for marker in (paths.board() / "read").glob("*/*"):
        readers.setdefault(marker.name, set()).add(marker.parent.name)
    found = []
    for file in sorted(_box(f"project:{project}").glob("*.json")):
        if not re.fullmatch(MESSAGE_ID, file.stem) or (paths.board() / "carried-out" / file.stem).exists():
            continue
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sender = _session_file(str(data.get("from", ""))).stem if isinstance(data, dict) and data.get("from") else ""
        if isinstance(data, dict) and data.get("durable") and not readers.get(file.name, set()) - {sender}:
            found.append({**data, "id": file.stem})
    return found


def carried_text(message: dict) -> str:
    """A message as a project's records carry it: `inbox/<id>.md`, a header and the words."""
    from datetime import datetime
    try:
        at = datetime.fromtimestamp(float(message.get("at", 0))).astimezone().isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        at = ""  # a board file's time out of range: the carried file gives none
    head = {"id": message["id"], "from": message.get("from", ""), "to": message.get("to", ""), "at": at}
    return ("---\n" + "".join(f"{k}: {' '.join(str(v).split())[:200]}\n" for k, v in head.items()) + "---\n\n"
            + str(message.get("text", "")).rstrip("\n") + "\n")


def carried(project: str, folder) -> tuple[list[dict], list[str]]:
    """The messages a project's records carry (`<folder>/inbox/<id>.md`, a handoff on another Mac wrote them) that this
    Mac has not shown and does not hold itself, oldest first, and the names of files named as messages that could not
    be read as one, each with a fixed reason. What such a file says is the file's own word: it is shown only on request,
    marked as carried, and never delivered as a session's message (5.20.0's first review, F1). Only a regular file,
    never a link, of at most CARRIED_MAX bytes is read."""
    import re
    import stat
    from datetime import datetime
    found, unreadable, shown = [], [], paths.board() / "carried-shown" / _session_file(project).stem
    if folder and os.path.islink(Path(folder, "inbox")):
        return [], ["inbox/ is a link, so nothing is read through it"]
    for file in sorted(Path(folder, "inbox").glob("*.md")) if folder else []:
        if not re.fullmatch(MESSAGE_ID, file.stem) or (shown / file.stem).exists() or (
                _box(f"project:{project}") / f"{file.stem}.json").exists():
            continue
        try:
            info = os.lstat(file)
            if not stat.S_ISREG(info.st_mode) or info.st_size > CARRIED_MAX:
                raise ValueError("not a regular file of at most 64 KB")
            head, _, body = file.read_bytes().decode("utf-8").partition("\n---\n")
            fields = dict(line.split(": ", 1) for line in head.splitlines()[1:] if ": " in line) if head.startswith("---\n") else {}
            if fields.get("id") != file.stem or fields.get("to") != f"project:{project}" or not fields.get("from"):
                raise ValueError("its header does not give its own id, a sender and this project")
        except (OSError, ValueError) as exc:  # a file's words are never quoted here, only the reason
            unreadable.append(f"inbox/{file.name} ({exc if isinstance(exc, ValueError) and not isinstance(exc, UnicodeDecodeError) else 'unreadable'})")
            continue
        try:
            at = datetime.fromisoformat(fields.get("at", "")).timestamp()
            at = at if 1577836800 <= at <= time.time() + 86400 else None  # from 2020 to tomorrow, or no time
        except (ValueError, OverflowError):
            at = None
        found.append({"id": file.stem, "file": f"inbox/{file.name}", "from": " ".join(fields["from"].split())[:120],
                      "at": at, "text": body[1:].rstrip("\n") if body.startswith("\n") else body.rstrip("\n")})
    return sorted(found, key=lambda m: (m["at"] is None, m["at"] or 0)), unreadable


def carried_ids(project: str, folder) -> list:
    """The ids of files in the project's inbox named as messages that this Mac has not shown and does not hold, by
    their names alone (nothing is read): cheap enough for every prompt."""
    import re
    inbox, shown = Path(folder, "inbox"), paths.board() / "carried-shown" / _session_file(project).stem
    if os.path.islink(inbox) or not inbox.is_dir():
        return []
    return sorted(f.stem for f in inbox.glob("*.md") if re.fullmatch(MESSAGE_ID, f.stem) and not (shown / f.stem).exists()
                  and not (_box(f"project:{project}") / f"{f.stem}.json").exists())


def mark_carried(project: str, ids) -> None:
    """These carried messages have been shown on this Mac: none is shown again here."""
    shown = paths.board() / "carried-shown" / _session_file(project).stem
    for message_id in ids:
        paths.touch(shown / message_id)


def _read_marker(session_id: str, name: str) -> Path:
    return paths.board() / "read" / _session_file(session_id).stem / name


def mark_read_messages(session_id: str, messages: list) -> None:
    """Mark only these messages read: a message is read once it has been shown, never before."""
    for m in messages:
        paths.touch(_read_marker(session_id, m["id"]))


def marking_refused(session_id: str, carried_for: str = ""):
    """The system's refusal where this process cannot leave the markers an inbox read leaves (the session's read markers
    and, with carried_for, that project's record of carried messages), else None: asked before a message is shown
    (2026-12-21: inside a harness's sandbox a read showed a message, failed at its marker, and the retry showed it again)."""
    folders = [_read_marker(session_id, "-").parent]
    folders += [paths.board() / "carried-shown" / _session_file(carried_for).stem] if carried_for else []
    try:
        for folder in folders:
            probe = folder / f".probe-{os.getpid()}"
            paths.touch(probe)
            paths.remove(probe)
    except OSError as exc:
        return exc
    return None
