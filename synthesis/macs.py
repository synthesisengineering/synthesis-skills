"""Chats on the person's other Macs: who works there, and messages to and from them.

Each Mac's board is its own, and a message to a chat on another Mac was carried by hand, in screenshots (2026-12-25). Once
setup has turned this on (`setup.py macs --name Travel`), `synthesis carry` looks once a minute, and at once when a chat
leaves a message. It carries through private Git repositories the person has already, by references outside every branch,
which no checkout shows or fetches:

    refs/synthesis/board/<mac>/<time>   a Mac's chats, and what became of each message that reached it
    refs/synthesis/mail/<mac>/<id>      a message to a chat on that Mac, until that Mac has it on its board

A chat is listed in the repository of the workspace it works in, and what it says goes through that one alone, so a
workspace's words stay where its conversations are kept. Nothing is lost on the way: a message lies in board/outgoing until
the push that carries it is through, then in the repository until the other Mac has it on its board, and this Mac keeps a
note of it until the other Mac's list says what became of it. A look that stops halfway does the same again: a message keeps
its id. What another Mac, or a chat's own shell, wrote is read as data, each part in its own shape.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from synthesis import board, paths

SCHEMA = 1
NAME = "[A-Za-z0-9][A-Za-z0-9-]{0,30}"  # a Mac's: `Home`, `mac-mini`. Compared, and written in a reference, in lower case
SESSION = "[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
REFERENCE = re.compile(rf"refs/synthesis/(board|mail)/([a-z0-9][a-z0-9-]{{0,30}})/([0-9]{{1,20}}|{board.MESSAGE_ID})")
ADDRESS = r"(?:https://(?:[\w.-]+@)?[\w.-]+(?::\d+)?/|ssh://(?:[\w.-]+@)?[\w.-]+(?::\d+)?/|[\w.-]+@[\w.-]+:|/)[^\s:]+"  # no password, no `ext::`
TEXT = 64 * 1024  # the most a message holds
BLOB = 16 * TEXT  # the most of a list or a message that is read
BEAT = 600  # a Mac's list is written anew this often though nothing changed: its age says when the Mac was last awake
QUIET = 2.5 * BEAT  # a Mac whose list is older is asleep or offline
KEPT = 14 * 24 * 3600  # how long a Mac says what became of a message
MOST = 50  # the messages one look takes in from a repository, and hands on


def _at(*parts: str) -> Path:
    """This module's own records, in `state/`, where no sandboxed shell writes."""
    return paths.state().joinpath("macs", *parts)


def _fits(pattern: str, value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(pattern, value))


def setting() -> dict:
    """What setup keeps for this Mac beside the installer's own records, sealed and never synced: its `name`, its `machine`,
    `through`, {workspace: a private repository's address}, and `first`, the workspace whose repository serves a chat of no
    workspace there. {} where nothing is carried."""
    kept = paths.read_json(paths.install_dir() / "macs.json")
    through = kept.get("through")
    sound = _fits(NAME, kept.get("name")) and isinstance(through, dict) and through and all(_fits(ADDRESS, url) for url in through.values())
    return {**kept, "first": kept["first"] if kept.get("first") in through else min(through)} if sound else {}


def machine() -> str:
    """This machine's own id, hashed; "" where it cannot be read. A setting copied to another Mac still names this one."""
    from synthesis import rituals
    found = rituals._machine()
    return hashlib.sha256(found.encode("utf-8")).hexdigest()[:12] if found else ""


# --- what another Mac wrote, or a chat's shell ----------------------------------------------------------------------------

class Newer(ValueError):
    """Written by a release this one cannot read: it stays where it is until this Mac is updated."""


def _word(value) -> str:
    """An id or a name, one word; "" for anything else."""
    return value if _fits("[A-Za-z0-9_.:-]{1,80}", value) else ""


def _said(value, most: int = 300) -> str:
    """A reason or an address as one line that nothing in a terminal obeys."""
    return "".join(c if c.isprintable() else "?" for c in " ".join(str(value or "").split()))[:most]


def _when(value) -> float:
    return float(value) if type(value) in (int, float) and 0 < value < time.time() + 86400 else 0.0


def _object(data: bytes) -> dict:
    try:
        found = json.loads(data.decode("utf-8"))
    except RecursionError:
        found = None
    if not isinstance(found, dict):
        raise ValueError("it is no object")
    if type(found.get("schema")) is int and found["schema"] > SCHEMA:
        raise Newer("a newer synthesis wrote it, and this Mac reads it once it is updated")
    return found


def _listed(data: bytes) -> dict:
    """Another Mac's list."""
    found = _object(data)
    chats, took = found.get("chats"), found.get("took")
    if not _fits(NAME, found.get("mac")) or not isinstance(chats, list) or not isinstance(took, dict):
        raise ValueError("it names no Mac, or no chats")
    return {"name": found["mac"], "machine": _word(found.get("machine")), "at": _when(found.get("at")), "version": _word(found.get("version")),
            "chats": [{"session": c["session"], "harness": _word(c.get("harness")), "project": _word(c.get("project")), "seen": _when(c.get("seen")),
                       "until": _when(c.get("until"))} for c in chats[:500] if isinstance(c, dict) and _fits(SESSION, c.get("session"))],
            "took": {i: {"at": _when(r.get("at")), "how": _said(r.get("how")), "failed": _said(r.get("failed"), 600)} for i, r in took.items()
                     if _fits(board.MESSAGE_ID, i) and isinstance(r, dict)}}


def _message(data: bytes) -> dict:
    """A message from another Mac, or one a chat of this Mac left in board/outgoing. `mac` is the Mac at its other end."""
    found = _object(data)
    to, text = found.get("to"), found.get("text")
    if not (_fits(f"(?:project:)?{SESSION}", to) and isinstance(text, str) and text.strip() and _fits(SESSION, found.get("from")) and _fits(NAME, found.get("mac"))):
        raise ValueError("it lacks an address, a sender, a Mac or its text")
    if len(text.encode("utf-8", "replace")) > TEXT:
        raise ValueError("it is larger than 64 KB")
    return {"schema": SCHEMA, "to": to, "said": _said(found.get("said")) or to, "text": text, "from": found["from"], "mac": found["mac"],
            "project": _word(found.get("project")), "harness": _word(found.get("harness")), "at": _when(found.get("at")),
            "durable": found.get("durable") is True and to.startswith("project:"), "through": str(found.get("through"))}


# --- what this Mac knows of the others, and where a message goes ----------------------------------------------------------

def others() -> list:
    """The other Macs by name: when each was last heard from, its release, its chats, each with the workspace whose
    repository lists it, and `through`, the workspaces whose repositories it reads."""
    found = []
    for key, lists in sorted(paths.read_json(_at("others.json")).items()):
        last, chats = max(lists.values(), key=lambda one: one["at"]), {}
        for workspace, one in sorted(lists.items()):
            chats.update({c["session"]: {**c, "short": board.short_name(c["session"]), "through": workspace} for c in one["chats"]})
        found.append({"key": key, "name": last["name"], "at": last["at"], "version": last["version"], "chats": list(chats.values()),
                      "through": sorted(lists)})
    return found


def ago(at: float) -> str:
    minutes = max(0, int((time.time() - at) / 60))
    return f"{minutes} min ago" if minutes < 120 else f"{minutes // 60} h ago" if minutes < 2880 else f"{minutes // 1440} days ago"


def _awake() -> float:
    """Seconds this machine has been awake since it started: the clock stands still while it sleeps."""
    return time.clock_gettime(getattr(time, "CLOCK_UPTIME_RAW", time.CLOCK_MONOTONIC))


def unlooked() -> float:
    """How long this Mac has been awake since its last look began. A Mac that slept through the night owes none for it."""
    now, then = _awake(), paths.read_json(_at("look.json")).get("awake")
    return now - then if type(then) in (int, float) and then <= now else now  # it started anew since


def here(address: str) -> str:
    """An address less this Mac's own name, which a chat may write though it need not."""
    plain, _, mac = address.strip().rpartition("@")
    return plain if plain and mac.lower() == setting().get("name", "").lower() else address.strip()


def _named(there: dict, address: str) -> list:
    """The chats of another Mac that an address names: a session id, a short name or project:<id>."""
    return [c for c in there["chats"] if address and address in (c["session"], c["short"], f"project:{c['project']}")]


def _choices(found: list) -> str:
    """The addresses of chats on other Macs, for a refusal: [(a Mac, a chat)]."""
    return "".join(f"\n  {c['short']}@{o['name']} (project {c['project'] or '-'}, {c['harness'] or 'harness ?'}, last seen {ago(c['seen'])})"
                   for o, c in found[:20])


def route(to: str, sender: str, text: str = "") -> tuple:
    """(the address, where it goes): None for this Mac's own board, else the other Mac as `others` gives it, with the chats
    the address names there. It may name the Mac (`kbzovv@Home`, `project:<id>@Home`). Without one a chat here comes first,
    then the one other Mac whose list names the session or, in the last eight hours, a chat on the project. An address that
    names chats on several, or a Mac nobody has heard from, is refused, never guessed."""
    own, to = setting(), here(to)
    address, _, mac = to.rpartition("@") if "@" in to else (to, "", "")
    whole = address.startswith("project:")
    if mac and not own:
        raise board.AddressError(f"this Mac carries no messages to {mac!r}, so nothing was sent: the principal turns it on with the "
                                 "onboarding skill's setup.py macs")
    if not own:
        return address, None
    known = others()
    if mac:
        there = next((o for o in known if o["key"] == mac.lower()), None)
        if not there:
            raise board.AddressError(f"no Mac named {mac!r} has been heard from; nothing was sent. " + (
                "Heard from: " + ", ".join(f"{o['name']} ({ago(o['at'])})" for o in known) if known else "No other Mac has been set up yet."))
        chats = _named(there, address)
        if not (chats or whole or _fits(f"[a-z2-7]{{6}}|(?=.{{20}}){SESSION}", address)):  # one its list leaves out, being quiet, is that Mac's to find
            raise board.AddressError(f"{address!r} names no chat on {there['name']}, as of {ago(there['at'])}; nothing was sent. Its chats:"
                                     + (_choices([(there, c) for c in there["chats"]]) or " none"))
    else:
        seats = [s for s in board.sessions() if s.session != sender]
        if whole:
            from synthesis import assignments
            if any(f"project:{s.project}" == address and s.awake for s in seats) or (
                    (paths.board() / "assignments").is_dir() and assignments.matches(sender, address, text)):
                return address, None  # a tracked assignment and its receipt stay on one board
            known = [o for o in known if time.time() - o["at"] < board.STALE_SECONDS]
        elif any(address in (s.session, s.short) for s in seats):
            return address, None
        found = [o for o in known if _named(o, address)]
        if len(found) > 1:
            raise board.AddressError(f"{address!r} names chats on several Macs; nothing was sent. Name one:"
                                     + _choices([(o, c) for o in found for c in _named(o, address)]))
        if not found:
            return address, None
        there, chats = found[0], _named(found[0], address)
    return address if whole or not chats else chats[0]["session"], {**there, "chats": chats, "said": address}


def elsewhere(address: str) -> str:
    """The line that gives the same address on each other Mac, for a sender whose message found no chat here; "" where there is none."""
    known = ", ".join(f"{address}@{o['name']}" for o in others()) if setting() and "@" not in address else ""
    return f"\nFor a chat on another Mac, name it: {known}" if known else ""


def _workspace(seat) -> str:
    """The workspace a chat works in: its project's, since Codex runs most chats in a folder of its own, else its folder's."""
    from synthesis import project, sessions
    folder = project.find(seat.project) if seat.project else None
    found = sessions.workspace_of(str(folder)) if folder else "other"
    return sessions.workspace_of(seat.cwd) if found == "other" and seat.cwd else found


def send(to: str, there: dict, sender: str, text: str, durable: bool = False) -> str:
    """Leave a message where `synthesis carry` takes it to the Mac `route` found; what will become of it, for the sender."""
    from synthesis import credentials
    own, mac, whole = setting(), there["name"], to.startswith("project:")
    me = board.load(sender) or board.Session(sender)
    kind = credentials.held("", text.encode("utf-8", "replace"))
    workspace, both = _workspace(me), [ws for ws in own["through"] if ws in there["through"]]
    why = ("a message must carry the sender's session id" if not _fits(SESSION, sender) else "the message is empty" if not text.strip()
           else "a message to another Mac holds at most 64 KB of text" if len(text.encode("utf-8", "replace")) > TEXT
           else "a durable message goes to project:<id>" if durable and not whole
           else f"the text holds what looks like a credential ({kind}), and it would lie in a repository" if kind
           else f"{mac} reads no repository of the workspace {workspace}, whose words go through no other" if workspace in own["through"] and workspace not in both
           else f"{mac} and this Mac read no repository in common" if not both else "")
    if why:
        raise board.AddressError(f"{why}; nothing was sent")
    if not whole:
        board.once(sender, f"{to}@{mac}", text)
    through = workspace if workspace in both else next((c["through"] for c in there["chats"] if c["through"] in both),
                                                      own["first"] if own["first"] in both else both[0])
    paths.write_json(paths.board() / "outgoing" / f"{time.time_ns()}-{os.getpid()}.json", {
        "schema": SCHEMA, "mac": mac, "to": to, "said": there["said"], "from": sender, "project": me.project, "harness": me.harness,
        "through": through, "durable": durable, "text": text, "at": time.time()})
    look, heard = paths.read_json(_at("look.json")), f"{mac} was last heard from {ago(there['at'])}"
    trouble = (look.get("failed") or {}).get("") or (look.get("failed") or {}).get(through) or (
        "" if unlooked() < QUIET else f"its last look at the repositories was {ago(look['at'])}" if _when(look.get("at")) else "it has not looked yet")
    how = f"this Mac cannot carry it now ({trouble}), so it waits here and is tried again every minute" if trouble else (
        f"{heard}, so it is asleep or offline: the message waits, and arrives when {mac} is back" if time.time() - there["at"] > QUIET
        else f"{heard}, and the message arrives within about two minutes")
    return how + ("" if there["chats"] else f". No chat was on it there: {mac} keeps it for the next one" if whole
                  else f". {mac}'s list leaves that chat out, so {mac} says whether it is there") + (
        ". This chat is told at its next prompt that it arrived, or at once why it could not")


def on_the_way() -> dict:
    """{a Mac's key: how many messages from this Mac are not known to have arrived there}."""
    counts: dict = {}
    for file in [*_at("sent").glob("*.json"), *(paths.board() / "outgoing").glob("*.json")]:
        key = str(paths.read_json(file).get("mac")).lower()
        counts[key] = counts.get(key, 0) + 1
    return counts


def rows() -> list:
    """`synthesis who`'s lines for the other Macs, in the columns of its own; none where nothing is carried."""
    own, now = setting(), time.time()
    known, going = (others(), on_the_way()) if own else ([], {})
    lines = [f"No other Mac has been heard from yet. This one is set up as {own['name']}."] if own and not known else []
    for o in known:
        lines.append(f"On {o['name']}, " + (f"as of {ago(o['at'])}" if now - o["at"] <= QUIET else f"asleep or offline, last heard from {ago(o['at'])}")
                     + (":" if o["chats"] else ": no chat is open.") + (f" {going[o['key']]} message(s) on the way to it." if going.get(o["key"]) else ""))
        lines += [f"{c['short']:<7} {c['session']}  {c['harness'] or '-':<11} {c['project'] or '-':<34} {max(0, int((now - c['seen']) / 60)):>4} min ago"
                  + (f"  waiting until {time.strftime('%H:%M', time.localtime(c['until']))}" if c["until"] > now else "")
                  for c in sorted(o["chats"], key=lambda c: -c["seen"])]
    return lines


def arrived(session_id: str) -> list:
    """What became of this chat's messages to other Macs since it was last told, each said once."""
    lines = []
    for file in sorted(_at("told", board._session_file(session_id).stem).glob("*.json"))[:5]:
        note = paths.read_json(file)
        with contextlib.suppress(OSError):
            paths.remove(file)
            lines.append(f"Your message to {note.get('to')} arrived at {time.strftime('%H:%M', time.localtime(_when(note.get('at'))))}: {note.get('how')}.")
    return lines


# --- the look -----------------------------------------------------------------------------------------------------------

class _Through:
    """One repository, for one look: the references it holds, what was fetched, what this look puts in and takes out, and why
    the repository could not be read or written."""

    def __init__(self, workspace: str, address: str, folder: Path, env: dict):
        self.workspace, self.address, self.folder, self.env = workspace, address, folder, env
        self.refs, self.fetched, self.adds, self.drops, self.done, self.failed = {}, set(), {}, set(), set(), ""

    def git(self, *args, given: bytes = b"", sure: bool = True) -> bytes:
        """What git prints; with `sure`, a git that fails leaves its reason in `failed`."""
        from synthesis import sessions
        try:
            done = subprocess.run(["git", *sessions.UNATTENDED, *args], cwd=self.folder if self.folder.is_dir() else os.sep, env=self.env, timeout=60,
                                  capture_output=True, input=given)
        except (OSError, subprocess.SubprocessError) as exc:
            self.failed = "git gave no answer in a minute" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
            return b""
        if done.returncode and sure:
            self.failed = sessions.git_said(done)
        return done.stdout

    def _keep(self, listing: bytes) -> list:
        """The references of synthesis's own in what git listed, a name last on each line, added to `refs`."""
        found = [m for line in listing.decode("utf-8", "replace").splitlines() for m in [REFERENCE.fullmatch(line.rpartition("\t")[2])] if m]
        self.refs.update({m.group(): m.groups() for m in found})
        return [m.group() for m in found]

    def _made(self) -> bool:
        if not self.failed and not self.folder.is_dir():
            self.git("init", "--bare", "--quiet", "--template=", str(self.folder))
        return not self.failed

    def read(self, me: str = "", known: dict | None = None) -> None:
        """List the references, then fetch what this Mac has not read: another Mac's list that changed, and its own mail. Each is
        asked for by pattern, since another Mac may replace its list between the two."""
        self._keep(self.git("ls-remote", self.address, "refs/synthesis/*"))
        news = {f"refs/synthesis/{kind}/{mac}/*" for ref, (kind, mac, _) in self.refs.items() if (mac == me if kind == "mail" else mac != me) and
                ref != (known or {}).get(mac, {}).get(self.workspace, {}).get("ref")}
        if news and self._made():
            self.git("fetch", "--quiet", "--no-write-fetch-head", "--no-tags", self.address, *(f"+{n}:{n}" for n in sorted(news)))
            self.fetched = set(self._keep(self.git("for-each-ref", "--format=%(refname)", "refs/synthesis")))

    def of(self, kind: str, mac: str) -> list:
        """The references of one kind and one Mac, the oldest first."""
        return sorted((r for r, (k, m, _) in self.refs.items() if (k, m) == (kind, mac)), key=lambda r: (len(self.refs[r][2]), self.refs[r][2]))

    def content(self, ref: str) -> bytes:
        """What a fetched reference holds; b"" for one that is no text, or too large."""
        size = self.git("cat-file", "-s", ref, sure=False)
        return self.git("cat-file", "blob", ref, sure=False) if size.strip().isdigit() and int(size) <= BLOB else b""

    def push(self) -> None:
        """Put in and take out what this look changed, in one push: each reference stands or falls alone, and git names each."""
        if not (self.adds or self.drops) or not self._made():
            return
        words = [f"{self.git('hash-object', '-w', '--stdin', given=data).decode().strip()}:{ref}" for ref, data in self.adds.items()]
        said = b"" if self.failed else self.git("push", "--porcelain", self.address, *words, *(f":{ref}" for ref in sorted(self.drops)))
        for flag, _, rest in (line.partition("\t") for line in said.decode("utf-8", "replace").splitlines()):
            if flag in ("*", "-", "=", " ", "+"):
                self.done.add(rest.partition("\t")[0].rpartition(":")[2])


def _public(address: str) -> bool:
    """Whether anyone can read the repository: git asks its https address with no sign-in at all."""
    from synthesis import gitrun
    found = re.fullmatch(r"(?:https://(?:[^@/]+@)?|ssh://(?:[^@/]+@)?|[\w.-]+@)([\w.-]+)(?::\d+)?[:/](.+)", address)
    try:
        return bool(found) and gitrun.run(os.sep, "ls-remote", "--heads", f"https://{found[1]}/{found[2]}", timeout=20).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _repositories(through: dict, folder: Path) -> list:
    from synthesis import sessions
    env = sessions.unattended()
    return [_Through(ws, url, folder / str(n), env) for n, (ws, url) in enumerate(sorted(through.items()))]


def _each(work, repositories: list) -> list:
    """One step for every repository at once; the repositories, when it is through with all."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(work, repositories))
    return repositories


def look() -> int:
    """`synthesis carry`: one look at every repository, unless one is under way. It prints a line where something was carried
    or began to fail, and none otherwise, so the log of a look a minute stays readable."""
    import fcntl
    own = setting()
    if not own:
        print("this Mac carries nothing to or from another: the onboarding skill's setup.py macs turns it on")
        return 1
    with paths.append(_at("look.lock")) as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        for line in _look(own):
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}", flush=True)
    return 0


def _look(own: dict) -> list:
    began, awake, was, me, folder, lines = time.time(), _awake(), paths.read_json(_at("look.json")), own["name"].lower(), _at("git"), []
    failed, noted, published = {}, {}, dict(was.get("published") or {})
    private = {ws: at for ws, at in (was.get("private") or {}).items() if began - at < 86400}
    if folder.is_dir():  # a look that was cut off left it
        paths.remove_tree(folder)
    if own.get("machine") and machine() not in ("", own["machine"]):  # a Mac brought up from this one's copy would answer for it
        failed[""] = f"this is not the Mac that was set up as {own['name']}: run the onboarding skill's setup.py macs here"
    else:
        repositories = _repositories(own["through"], folder)
        known = {key: {ws: one for ws, one in lists.items() if ws in own["through"]} for key, lists in paths.read_json(_at("others.json")).items()}

        def reading(one) -> None:
            one.read(me, known)
            if not one.failed and one.workspace not in private:
                if _public(one.address):
                    one.failed = "anyone can read this repository, so nothing goes through it"
                else:
                    private[one.workspace] = began
        try:
            _each(reading, repositories)
            _learn(repositories, known, me, noted)
            lines += _take(repositories, own, me, noted) + _hand_on(repositories, own)
            made = _publish(repositories, own, me, published, began)
            _each(_Through.push, repositories)
            lines += _sent(repositories)
            published.update({one.workspace: made[one.workspace] for one in repositories if made.get(one.workspace, {}).get("ref") in one.done})
        finally:
            if folder.is_dir():
                paths.remove_tree(folder)
        failed = {one.workspace: _said(one.failed) for one in repositories if one.failed}
    paths.write_json(_at("look.json"), {"at": began, "awake": awake, "failed": failed, "noted": noted, "published": published, "private": private,
                                        "missed": {ws: (was.get("missed") or {}).get(ws, 0) + 1 for ws in failed}})  # the looks in a row that failed there
    for place, age in ((paths.state() / "idle", 8 * 86400), (_at("took"), KEPT), (_at("sent"), 2 * KEPT), (_at("told"), 2 * KEPT)):
        for old in place.rglob("*.json"):
            with contextlib.suppress(OSError):  # read and removed meanwhile
                if began - old.stat().st_mtime > age:
                    paths.remove(old)
    before = {**(was.get("failed") or {}), **(was.get("noted") or {})}
    return lines + [f"{ws}: {why}".lstrip(": ") for ws, why in failed.items() if before.get(ws) != why] + [
        why for ref, why in noted.items() if before.get(ref) != why] + [f"{ws}: carried again" for ws in was.get("failed") or {} if ws and ws not in failed]


def _learn(repositories: list, known: dict, me: str, noted: dict) -> None:
    """Keep each other Mac's newest list, forget one that is gone, and tell each sender what became of its message."""
    queued = dict(_queued())
    for one in (r for r in repositories if not r.failed):
        there = {mac for kind, mac, _ in one.refs.values() if kind == "board"} - {me}
        for key in set(known) - there:
            known[key].pop(one.workspace, None)
        for ref in [one.of("board", key)[-1] for key in sorted(there)]:
            if ref not in one.fetched:
                continue  # read at an earlier look
            try:
                found = _listed(one.content(ref))
            except ValueError as exc:
                noted[ref] = f"{one.workspace}: a list of {one.refs[ref][1]}'s cannot be read ({exc})"
                continue
            for message_id, receipt in found.pop("took").items():
                _tell(message_id, receipt, found["name"], queued)
            known.setdefault(one.refs[ref][1], {})[one.workspace] = {**found, "ref": ref}
    kept = {key: lists for key, lists in known.items() if lists}
    if kept != paths.read_json(_at("others.json")):
        paths.write_json(_at("others.json"), kept)


def _tell(message_id: str, receipt: dict, mac: str, queued: dict) -> None:
    """What the sender of a message is told, once: at its next prompt that it arrived, or on the board, and at once, why not.
    One still in board/outgoing was pushed by a look that was cut off before it could note that."""
    from synthesis import wait
    note = _at("sent", f"{message_id}.json")
    sent = paths.read_json(note) or queued.get(message_id)
    if not sent:
        return
    to = f"{sent['said']}@{mac}"
    if receipt["failed"]:
        board.notify(sent["from"], to, f"Your message of {time.strftime('%H:%M', time.localtime(sent['at']))} was not delivered on {mac}: "
                     f"{receipt['failed']}. It began: {_said(sent['text'], 200)}")
        seat = board.load(sent["from"])
        if seat:
            wait.wake(seat, outside=True)
    else:
        paths.write_json(_at("told", board._session_file(sent["from"]).stem, f"{message_id}.json"), {"to": to, "at": receipt["at"], "how": receipt["how"]})
    paths.remove(note)
    paths.remove(paths.board() / "outgoing" / f"{message_id}.json")


def _take(repositories: list, own: dict, me: str, noted: dict) -> list:
    """Put each message for this Mac on its board and wake the chat that gets it; then the repository's copy may go."""
    lines = []
    for one in (r for r in repositories if not r.failed):
        for ref in one.of("mail", me):
            message_id = one.refs[ref][2]
            took = _at("took", f"{message_id}.json")
            if took.exists():  # at a look whose push did not come through
                one.drops.add(ref)
                continue
            if ref not in one.fetched or len(lines) >= MOST:
                continue
            try:
                result = _deliver(own, message_id, _message(one.content(ref)))
            except (Newer, OSError) as exc:
                noted[ref] = f"{one.workspace}: message {message_id} waits ({_said(exc)})"
                continue
            except ValueError as exc:
                result = {"failed": f"it could not be read there ({exc})"}
            paths.write_json(took, {"at": time.time(), "through": one.workspace, "how": "", "failed": "", **result})
            one.drops.add(ref)
            lines.append(f"{one.workspace}: message {message_id} " + (f"not delivered: {result['failed']}" if result.get("failed") else "delivered"))
    return lines


def _deliver(own: dict, message_id: str, message: dict) -> dict:
    """One message onto this Mac's board, under the id it was sent by: `how` says what brings it before the chat, `failed` why
    no chat gets it. The chat is found anew, on the board as it is now: one addressed by its id or its short name gets it
    however long this Mac slept."""
    from synthesis import project, wait
    sender, to = f"{message['from']}@{message['mac']}", message["to"]
    data = {"to": message["said"], "from": sender, "text": message["text"], "far": {k: message[k] for k in ("project", "harness", "at")}}
    seats, watched = [s for s in board.sessions() if not s.root], wait.live()
    if to.startswith("project:"):
        name = to[len("project:"):]
        live = [s for s in seats if s.project == name and s.reachable]
        if message["durable"] or not live:
            if not any(s.project == name for s in seats) and project.find(name) is None:
                return {"failed": f"no project named {name} is on {own['name']}"}
            board._post(to, {**data, "to": to, "durable": True}, message_id)
            return {"how": "; ".join(f"{s.short}: {_brought(s, sender, data, watched)}" for s in seats if s.project == name and s.awake) or
                    f"no chat is on {name} there now, so it is kept for the next one"}
        if len(live) > 1:
            return {"failed": f"{len(live)} chats there work on {name}. Address one: " + ", ".join(f"{s.short}@{own['name']}" for s in live[:20])}
        target = live[0]
    else:
        target = next((s for s in seats if to in (s.session, s.short)), None)
        if not target:
            return {"failed": f"no chat {to} is on {own['name']}'s board"}
    board._post(target.session, {**data, "session": target.session}, message_id)
    return {"how": _brought(target, sender, data, watched)}


def _brought(seat, sender: str, data: dict, watched: list) -> str:
    from synthesis import wait
    return wait.watching(seat.session, sender, watched, data["far"]) or wait.wake(seat, sender, outside=True)


def _queued() -> list:
    """(id, message) of each one this Mac's chats left for another, the oldest first. Any chat's shell writes in that folder:
    each file is opened by its own name, never through a link, and one that is no message is taken away."""
    folder, found = paths.board() / "outgoing", []
    with contextlib.suppress(OSError), paths.within(folder / "-", make=False) as held:
        for name in sorted(n for n in os.listdir(held) if n.endswith(".json"))[:MOST]:
            with contextlib.suppress(OSError):  # one that cannot be opened now is tried again
                with open(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=held), "rb") as file:
                    data = file.read(BLOB)
                try:
                    if not _fits(board.MESSAGE_ID + r"\.json", name):
                        raise ValueError("its name is no message's")
                    found.append((name[:-len(".json")], _message(data)))
                except ValueError:
                    paths.remove(folder / name)
    return found


def _hand_on(repositories: list, own: dict) -> list:
    """Put what the chats left into the repository each message goes through, where this look could read it."""
    from synthesis import credentials
    lines, by = [], {one.workspace: one for one in repositories}
    for message_id, message in _queued():
        one = by.get(message["through"]) or by[own["first"]]
        if credentials.held("", message["text"].encode("utf-8", "replace")):  # `send` refuses one: this was left by hand
            paths.remove(paths.board() / "outgoing" / f"{message_id}.json")
            lines.append(f"{one.workspace}: message {message_id} holds what looks like a credential, and was not carried")
        elif not one.failed:
            one.adds[f"refs/synthesis/mail/{message['mac'].lower()}/{message_id}"] = json.dumps(
                {**message, "mac": own["name"]}, ensure_ascii=False).encode("utf-8", "replace")
    return lines


def _publish(repositories: list, own: dict, me: str, published: dict, now: float) -> dict:
    """Put this Mac's list into each repository where it changed or the last one is old: its chats of that workspace that can
    be reached, and what became of the messages that came through there. {workspace: what was put in}. Every repository holds
    one, since that says this Mac reads there; only one whose workspace has a chat open is written anew though nothing
    changed, or the first where none has: a Mac that is awake says so in one place."""
    from synthesis import __version__, wait
    until: dict = {}
    for w in wait.live():
        until[w["session"]] = max(w["until"], until.get(w["session"], 0))
    chats: dict = {one.workspace: [] for one in repositories}
    for s in board.sessions():
        if s.root or s.harness in ("", "unknown") and not s.project or s.stale and s.session not in until or not _fits(SESSION, s.session):
            continue  # a thread an app or a chat began for itself is nobody's to write to
        chats.get(_workspace(s), []).append({"session": s.session, "harness": s.harness, "project": s.project, "seen": s.seen, "until": until.get(s.session, 0)})
    took: dict = {ws: {} for ws in chats}
    for file in sorted(_at("took").glob("*.json"))[-200:]:
        row = paths.read_json(file)
        took.get(row.get("through"), {})[file.stem] = {k: row.get(k) for k in ("at", "how", "failed")}
    beats, made = [ws for ws in chats if chats[ws]] or [own["first"]], {}
    for one in (r for r in repositories if not r.failed):
        ws, old = one.workspace, one.of("board", me)
        last = published.get(ws) or {}
        sign = hashlib.sha256(json.dumps([sorted([c["session"], c["harness"], c["project"], bool(c["until"])] for c in chats[ws]),
                                          sorted(took[ws])]).encode()).hexdigest()[:16]
        if last.get("ref") in old and last.get("sign") == sign and (now - last.get("at", 0) < BEAT or ws not in beats):
            one.drops |= set(old) - {last["ref"]}
            continue
        ref = f"refs/synthesis/board/{me}/{time.time_ns()}"
        one.adds[ref] = json.dumps({"schema": SCHEMA, "mac": own["name"], "machine": own.get("machine", ""), "at": time.time(), "version": __version__,
                                    "chats": chats[ws], "took": took[ws]}, ensure_ascii=False).encode("utf-8", "replace")
        one.drops |= set(old)
        made[ws] = {"ref": ref, "at": now, "sign": sign}
    return made


def _sent(repositories: list) -> list:
    """Of each message whose push came through, keep a note until the other Mac says what became of it; the chat's copy goes."""
    lines = []
    for one in repositories:
        for ref in [r for r in one.adds if r in one.done and r.startswith("refs/synthesis/mail/")]:
            message, (_, mac, message_id) = json.loads(one.adds[ref]), REFERENCE.fullmatch(ref).groups()
            paths.write_json(_at("sent", f"{message_id}.json"), {"mac": mac, **{k: message[k] for k in ("said", "from", "at", "text")}})
            paths.remove(paths.board() / "outgoing" / f"{message_id}.json")
            lines.append(f"{one.workspace}: message {message_id} is on its way to {mac}")
    return lines


# --- turning it on and off, for setup -------------------------------------------------------------------------------------

@contextlib.contextmanager
def _asked(through: dict):
    """The repositories with the references each holds now, for setup: their folder is a temporary one."""
    with tempfile.TemporaryDirectory(prefix="synthesis-macs-") as folder:
        yield _each(_Through.read, _repositories(through, Path(folder)))


def join(name: str, through: dict, first: str = "") -> dict:
    """Keep this Mac's name and what it carries through, once every repository answered, none is one anyone can read and no
    other Mac goes by the name; ValueError with the reason, and nothing kept, otherwise."""
    if not _fits(NAME, name):
        raise ValueError(f"{name!r} is no name for a Mac here: letters, digits and hyphens, at most 31, such as Home")
    wrong = [ws for ws, url in through.items() if not _fits(ADDRESS, url)]
    if wrong or not through:
        raise ValueError(f"the address given for {', '.join(wrong)} is none git can use here, or holds a password" if wrong else
                         "no private repository is named to carry through")
    mine, old = machine(), setting()
    with _asked(through) as repositories:
        for one in repositories:
            if one.failed or _public(one.address):
                raise ValueError(f"{one.workspace}: " + (f"git cannot read {one.address} ({one.failed})" if one.failed else
                                                         f"anyone can read {one.address}, so nothing goes through it"))
            for ref in one.of("board", name.lower())[-1:]:
                found = {}
                with contextlib.suppress(ValueError):
                    found = _listed(one.content(ref))
                if mine and found.get("machine", mine) != mine:
                    raise ValueError(f"another Mac goes by the name {found['name']}, last heard from {ago(found['at'])}: give this one a name of its own")
    left = {ws: url for ws, url in old.get("through", {}).items() if old["name"].lower() != name.lower() or url not in through.values()}
    if left:  # its lists there would say that it still reads there
        _withdraw(old["name"], left)
    kept = {"name": name, "machine": mine, "through": through, "first": first or next(iter(through))}
    paths.write_json(paths.install_dir() / "macs.json", kept)
    return kept


def _withdraw(name: str, through: dict) -> list:
    """Take this Mac's lists out of repositories; a line for each where one stays."""
    with _asked(through) as repositories:
        for one in repositories:
            one.drops |= set(one.of("board", name.lower()))
        return [f"{one.workspace}: this Mac's list stays in {one.address} ({one.failed})" for one in _each(_Through.push, repositories) if one.failed]


def leave() -> list:
    """Carry what is left to carry, then take away this Mac's lists, its setting and its records. A line for each thing that stays."""
    own = setting()
    if not own:
        return []
    look()
    left = _withdraw(own["name"], own["through"]) + [f"message {message_id} to {message['mac']} was never carried" for message_id, message in _queued()]
    paths.remove(paths.install_dir() / "macs.json")
    if _at().is_dir():
        paths.remove_tree(_at())
    return left
