"""Work in a shared checkout: uncommitted changes found, kept recoverable, and the project index edited safely.

2026-10-20: a session's script emptied a shared projects/index.yaml (it opened the file for writing before
reading it). Another session's uncommitted edit in that file, covered by no claim, was lost, and nothing
could restore it. A snapshot here is a commit of the uncommitted changes written through a temporary index, so
the files, the index and the stash list are untouched, kept reachable by a ref under refs/synthesis/journal/ for
KEEP_DAYS. Since 5.19.0 (the audit of 2026-11-11, §3.2) a claim's, a release's and a commit's snapshot keep
untracked files too, and none keeps a credential. Since H1-F8 (the guard git audit of 2026-12-02) git reads the
checkout only through a git directory of synthesis's own, by the judging path's one way of starting git (gitrun.py), so
no configuration, attributes file, hook or promisor of the checkout's or the user's starts a program, and a snapshot's
commit and its ref are kept in a store of synthesis's own that borrows the checkout's objects, never in the checkout.
The claims log records who claimed what, so a warning can name the last claimant.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time

from synthesis import paths

KEEP_DAYS = 14
GLOB = set("*?[")
UNTRACKED_MAX = 2 * 1024 * 1024  # an untracked file larger than this is named in the journal, not kept;
UNTRACKED_ALL = 20 * 1024 * 1024  # so is one past this many bytes in all, or past this many files, so a build
UNTRACKED_FILES = 1000  # folder nobody ignored is never copied whole at every claim
LEFT_NAMED = 50  # the journal names this many of the other files it did not keep, every one under the claim, and counts them all
JUNK = re.compile(r"(?:^|/)(?:\.DS_Store|\._[^/]*|Icon\r)$")  # what Finder writes beside a record is not one
INTEGRATION = "synthesis-integrate-"  # a temporary checkout a handoff publishes from (integrate.py): it holds no one's work
SETTINGS = (r"^(core\.(ignorecase|precomposeunicode|filemode|symlinks|trustctime|checkstat|autocrlf|eol|safecrlf|excludesfile|attributesfile)"
            r"|extensions\.objectformat)$")  # how a checkout's files are named, read and converted, and which it ignores: values
# only, which a git directory of synthesis's own copies so that its git reads the files as the checkout's own git does
DAY = re.compile(r"\d{8}")  # a store's name: the day it was begun


class Unreadable(ValueError):
    """git could not read a checkout's status: nothing about its work can be said, so nothing passes on it."""


def _ask(repo: str, *args: str) -> tuple[int, str]:
    """A read of the checkout itself (its top, its git folders and HEAD, a setting), started the judging path's one way
    (gitrun): no program its configuration names starts."""
    from synthesis import gitrun
    try:
        done = gitrun.run(repo, *args, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return done.returncode, done.stdout.decode("utf-8", "surrogateescape")


def _run(own: dict, *args: str, env: dict | None = None, data: bytes | None = None) -> subprocess.CompletedProcess:
    """git in the checkout through a git directory of synthesis's own (`_own`)."""
    from synthesis import gitrun
    try:
        return gitrun.run(own["tree"], *args, timeout=30, own=own["dir"], env={**own["env"], **(env or {})}, given=data)
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(args, 1, b"", str(exc).encode())


def _git(own: dict, *args: str, env: dict | None = None) -> tuple[int, str]:
    """git's status and output, decoded with no newline translation, so a name holding a carriage return survives."""
    done = _run(own, *args, env=env)
    return done.returncode, done.stdout.decode("utf-8", "surrogateescape")


def _plain(repo: str, *args: str, env: dict | None = None, text_in: str | None = None, timeout: float | None = 30) -> tuple:
    """(status, output, what git said) of git in the checkout as a command's own git runs, its configuration and commit
    hooks as they are: `synthesis index set`'s commit, the removal of the refs earlier releases kept there, and the
    doctor's reads of a claimed checkout's own commits. Never on the hook's path, whose git starts no program a
    configuration names (H1-F8; the source lint names it)."""
    try:
        done = subprocess.run(["git", "-C", repo, *args], capture_output=True, timeout=timeout, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", **(env or {})},
                              input=None if text_in is None else text_in.encode("utf-8", "surrogateescape"))
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)
    return done.returncode, done.stdout.decode("utf-8", "surrogateescape"), done.stderr.decode("utf-8", "surrogateescape")


def repo_of(path: str) -> str:
    """The working tree holding path, or "" when it is in none."""
    d = path if os.path.isdir(path) else os.path.dirname(path) or "."
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    code, out = _ask(d or ".", "rev-parse", "--show-toplevel")
    return out.strip() if code == 0 else ""


def _journals() -> list:
    """Where snapshot stores lie: in the state, which no agent's shell writes, and in the board, for the claim, release or
    commit of an agent whose sandbox keeps the state from it."""
    return [paths.state() / "journal", paths.board() / "journal"]


def _look() -> str:
    """A new folder for one look, in the state wherever this process may write there, so that git reads nothing in it that an
    agent's shell could have put there; else in the board, by a process that has no more rights than that shell."""
    for base in _journals():
        try:
            os.makedirs(base, exist_ok=True)
            return tempfile.mkdtemp(prefix=".look-", dir=base)
        except OSError:
            if base == _journals()[-1]:
                raise


def _age(day: str) -> float:
    """Seconds since the day a store was begun; a name that is no day is as old as can be."""
    try:
        return time.time() - time.mktime(time.strptime(day, "%Y%m%d"))
    except (ValueError, OverflowError):
        return float("inf")


def _store(base: str, common: str, objects: str = "") -> str:
    """The bare repository of synthesis's own in `base`, where the look is, that keeps a checkout's snapshots now, by the
    checkout's git directory `common`, borrowing its objects. One is begun anew once the newest is KEEP_DAYS old, so each
    holds KEEP_DAYS of snapshots at most; one more than twice that old goes, in every checkout's stores, so every snapshot
    is kept KEEP_DAYS at least, and so does what a stopped look left. `objects` is the checkout's object format where it is
    not git's first (sha256), which a reader of the store needs."""
    root = os.path.join(base, hashlib.sha256(os.fsencode(common)).hexdigest()[:16])
    made = sorted(n for n in (os.listdir(root) if os.path.isdir(root) else ()) if DAY.fullmatch(n))
    if made and _age(made[-1]) <= KEEP_DAYS * 86400:
        return os.path.join(root, made[-1])
    store = os.path.join(root, time.strftime("%Y%m%d"))
    for part in (("refs", "synthesis", "journal"), ("objects", "info")):
        os.makedirs(os.path.join(store, *part), exist_ok=True)
    config = f"[core]\n\trepositoryformatversion = {int(bool(objects))}\n\tbare = true\n" + (f"[extensions]\n\tobjectformat = {objects}\n" * bool(objects))
    for name, text in (("HEAD", "ref: refs/heads/journal\n"), ("config", config), ("objects/info/alternates", os.path.join(common, "objects") + "\n")):
        with open(os.path.join(store, name), "w", encoding="utf-8", errors="surrogateescape") as handle:
            handle.write(text)
    from synthesis import approvals
    for here in [p for j in _journals()[:1 if approvals.IN_HOOK else 2] if j.is_dir() for p in list(j.iterdir())]:  # a new
        with contextlib.suppress(OSError, RecursionError):  # store begun: what has run out goes, in every checkout's (the board's, which
            if here.name.startswith(".look-") and time.time() - here.stat().st_mtime > 86400:  # can take seconds, by a command)
                paths.remove_tree(here)
            elif not here.name.startswith(".") and here.is_dir():  # another process's, gone or begun meanwhile, is its own
                for day in [d for d in os.listdir(here) if DAY.fullmatch(d) and _age(d) > 2 * KEEP_DAYS * 86400]:
                    paths.remove_tree(here / day)
                with paths.within(here, make=False) as above:
                    os.rmdir(here.name, dir_fd=above)  # refused where one is left
    return store


def _stores() -> list:
    """The objects of every snapshot store."""
    import glob
    return [p for base in _journals() for p in sorted(glob.glob(os.path.join(str(base), "*", "[0-9]" * 8, "objects")))]


def _quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


@contextlib.contextmanager
def _own(repo: str, every: bool = False):
    """A git directory of synthesis's own for one look at the checkout `repo` (F3 of the guard git audit): its own config,
    holding only the checkout's settings for how its files are named and read (SETTINGS), an empty hooks folder, the
    checkout's HEAD, and copies of its index and its excludes. Its objects are the checkout's, and with `every` every
    snapshot store's too. Through it, git reads no configuration, attributes file, hook or promisor of the checkout's or
    the user's; a snapshot sends what git writes to the checkout's store (`_store`). Gone after. Yields None where git
    cannot tell what the checkout is."""
    code, out = _ask(repo, "rev-parse", "--absolute-git-dir", "--git-common-dir", "--git-path", "index", "--verify", "-q", "HEAD")
    found = out.split("\n")
    if len(found) < 3 or not found[0]:
        yield None
        return
    common = os.path.realpath(os.path.join(repo, found[1]))
    head, index = (found[3].strip() if code == 0 and len(found) > 3 else ""), os.path.join(repo, found[2])
    said = _ask(repo, "config", "--type=path", "--get-regexp", SETTINGS)[1]
    settings = {key.lower(): value for key, _, value in (line.partition(" ") for line in said.splitlines()) if key}
    objects = settings.pop("extensions.objectformat", "")
    folder = _look()
    try:
        for part in ("refs", "hooks", "info", os.path.join("objects", "info")):
            os.makedirs(os.path.join(folder, part))
        config = (f"[core]\n\trepositoryformatversion = {int(bool(objects))}\n\tbare = false\n" + "".join(
            f"\t{key[5:]} = {_quoted(value)}\n" for key, value in sorted(settings.items())) + (f"[extensions]\n\tobjectformat = {_quoted(objects)}\n" * bool(objects)))
        alternates = [os.path.join(common, "objects")] + (_stores() if every else [])
        for name, text in (("config", config), ("HEAD", (head or "ref: refs/heads/unborn") + "\n"),
                           ("objects/info/alternates", "".join(a + "\n" for a in alternates))):
            with open(os.path.join(folder, name), "w", encoding="utf-8", errors="surrogateescape") as handle:
                handle.write(text)
        for source, name in ((index, "index"), (os.path.join(common, "info", "exclude"), os.path.join("info", "exclude"))):
            with contextlib.suppress(FileNotFoundError, IsADirectoryError, NotADirectoryError):  # its times too: git reads an
                shutil.copy2(source, os.path.join(folder, name))  # entry as clean by its stat alone only once the index is newer
        with contextlib.suppress(OSError):  # a split index's other half, which the index names in the checkout's git folder
            for name in [n for n in os.listdir(found[0]) if n.startswith("sharedindex.")]:
                os.symlink(os.path.join(found[0], name), os.path.join(folder, name))
        yield {"dir": folder, "tree": repo, "head": head, "common": common, "objects": objects, "store": "", "env": {"GIT_WORK_TREE": repo}}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _literal(claim: str) -> str:
    """The part of a claim before any glob segment: the folder or file git can be asked about."""
    parts = claim[:-3].split(os.sep) if claim.endswith("/**") else claim.split(os.sep)
    keep = []
    for part in parts:
        if GLOB & set(part):
            break
        keep.append(part)
    return os.sep.join(keep) or os.sep


def _status(own: dict | None, untracked: bool, *spec: str) -> list[str] | None:
    """`git status` rows ("XY path") through a look of synthesis's own (`_own`), or None when git cannot read the
    checkout. Untracked files .gitignore does not exclude are among them when asked, never what Finder writes; a folder
    git lists as untracked ends in "/": a repository inside this one, whose own status holds its work, as a submodule's
    does (git reads none of a submodule's own configuration)."""
    code, out = _git(own, "status", "--porcelain=v1", "-z", f"--untracked-files={'all' if untracked else 'no'}", "--no-renames",
                     "--ignore-submodules=all", *spec) if own else (1, "")
    return None if code else [r for r in out.split("\0") if len(r) > 3 and not (r.startswith("??") and JUNK.search(r[3:]))]


def _changes(repo: str, untracked: bool, *spec: str) -> list[str] | None:
    """`_status` of the checkout `repo`, in a look of its own."""
    with _own(repo) as own:
        return _status(own, untracked, *spec)


def dirty_by_repo(claims: list[str]) -> dict:
    """{repository: [its files with uncommitted changes that fall under any of these claims]}: untracked files among
    them, and the work of a repository inside a claimed folder, under that repository. Raises Unreadable when git
    cannot read a checkout, so nothing passes on it."""
    from synthesis import board
    found: dict = {}
    for claim in claims:
        base = _literal(board.normalize(claim))
        repo = repo_of(base)
        rows = _changes(repo, True, "--", os.path.relpath(base, repo)) if repo else []
        if rows is None:
            raise Unreadable(f"git could not read the status of {repo}")
        for rel in (r[3:] for r in rows):
            full = os.path.join(repo, rel)
            if full.rstrip("/") == base or board.overlaps(claim, full.rstrip("/")):
                for inner, files in (dirty_by_repo([full.rstrip("/") + "/**"]) if rel.endswith("/") else {repo: [rel]}).items():
                    found.setdefault(inner, set()).update(files)
    return {repo: sorted(files) for repo, files in found.items()}


def dirty_under(claims: list[str]) -> list[str]:
    """The files `dirty_by_repo` finds, each by its full path."""
    return sorted(os.path.join(repo, rel) for repo, files in dirty_by_repo(claims).items() for rel in files)


def _stamp() -> dict:
    """A snapshot is no one's commit, made now: a fixed identity, as `git stash create` falls back to, so it never needs
    one set, and the present time whatever the environment says."""
    when = f"@{int(time.time())} +0000"
    return {"GIT_AUTHOR_NAME": "synthesis journal", "GIT_AUTHOR_EMAIL": "journal@synthesis", "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_NAME": "synthesis journal", "GIT_COMMITTER_EMAIL": "journal@synthesis", "GIT_COMMITTER_DATE": when}


def _commit(own: dict, tree: str, parents: list, reason: str) -> str:
    code, sha = _git(own, "commit-tree", "--no-gpg-sign", tree, *[a for p in parents for a in ("-p", p)], "-m",
                     f"synthesis journal: {reason}", env=_stamp())
    return sha.strip() if code == 0 else ""


def _staged_commit(own: dict, head: str) -> str:
    """What the index holds, as a commit on HEAD, read from the look's copy so the index itself is never written: the
    state `git stash create` kept as its second parent. "" when nothing can be written: a merge in progress, or a staged
    change holding a credential (the commit check's built-in patterns), which a snapshot never keeps."""
    from synthesis import credentials
    diff = _run(own, "diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv", "-U0")
    if diff.returncode or any(credentials.held("", line[1:]) for line in diff.stdout.splitlines() if line.startswith(b"+")):
        return ""
    code, tree = _git(own, "write-tree")
    return _commit(own, tree.strip(), [head] if head else [], "the index") if code == 0 and tree.strip() else ""


def _tree_commit(own: dict, files: list[str], reason: str, staged: bool, left: list) -> str:
    """A commit of HEAD with these files as the working tree holds them, written through an index of the look's own,
    with the index's own state as its last parent when something is staged. A file git refuses to read is moved to
    `left` and the rest kept. A checkout with no commit yet gets a snapshot with no parent."""
    head, env = own["head"], {"GIT_INDEX_FILE": os.path.join(own["dir"], "snapshot")}
    extra = [s for s in [_staged_commit(own, head)] if s] if staged else []
    if _git(own, "read-tree", head or "--empty", env=env)[0]:
        return ""
    for _ in range(len(files) + 1):
        done = _run(own, "update-index", "--add", "--remove", "-z", "--stdin", env=env,
                    data="".join(f + "\0" for f in files).encode("utf-8", "surrogateescape"))
        if done.returncode == 0:
            break
        said = done.stderr.decode("utf-8", "surrogateescape")  # git names the file it could not read: leave it out
        refused = [f for f in files if f"fatal: {f}:" in said or f"path {f}" in said or f"open(\"{f}\")" in said]
        if not refused:
            return ""
        files = [f for f in files if f not in refused]
        left += refused
    code, tree = _git(own, "write-tree", env=env)
    return _commit(own, tree.strip(), ([head] if head else []) + extra, reason) if code == 0 and tree.strip() else ""


def _holds(repo: str, rel: str) -> bool:
    """Whether a file holds a credential by the commit check's built-in patterns, read up to UNTRACKED_MAX bytes;
    a name alone where there is nothing to read."""
    from synthesis import credentials
    full = os.path.join(repo, rel)
    try:
        data = b"" if os.path.islink(full) or not os.path.isfile(full) else open(full, "rb").read(UNTRACKED_MAX)
    except OSError:
        data = b""
    return bool(credentials.held(rel, data))


def snapshot(repo: str, reason: str, session: str = "", untracked: bool = True, first: tuple = ()) -> str:
    """Keep the checkout's uncommitted changes recoverable; returns the snapshot's commit, or "".

    The snapshot is a commit of the working tree, written through a temporary index: the tracked changes and, with
    untracked (a claim, a release, a commit), the untracked files .gitignore does not exclude, within the limits
    above. Those under the claims in `first` are kept before any other, and every one of them not kept is named. A
    file past a limit, one git cannot read and one holding a credential are named in the journal and not kept (a
    tracked one is kept as HEAD has it). When something is staged, the index's own state is the snapshot's last
    parent. The session start, inside the hook's budget, keeps tracked changes alone, and its journal line says so.
    The checkout is read through a look of synthesis's own, and the commit and its ref are kept in the checkout's store
    (`_own`, `_store`): the checkout's index, refs, objects, working tree and stash list are untouched."""
    from synthesis import approvals
    if not repo or os.path.basename(repo).startswith(INTEGRATION):
        return ""
    if not approvals.IN_HOOK:
        _forget_old(repo)
    with _own(repo) as own:
        return _kept(own, repo, reason, session, untracked, first)


def _forget_old(repo: str) -> None:
    """The snapshot refs earlier releases kept in the checkout itself, removed once KEEP_DAYS old, as those releases
    removed them: by a command's own git in its own process (a claim's, a release's or a commit's snapshot), never the
    hook's."""
    code, refs, _ = _plain(repo, "for-each-ref", "--format=%(refname)", "refs/synthesis/journal/")
    for name in refs.splitlines() if code == 0 else []:  # by the time their name gives: a commit's own date can be set
        try:
            made = time.mktime(time.strptime(name.rsplit("/", 1)[-1].split("-")[0], "%Y%m%dT%H%M%S"))
        except ValueError:
            continue
        if made < time.time() - KEEP_DAYS * 86400:
            _plain(repo, "update-ref", "-d", name)


def _kept(own: dict | None, repo: str, reason: str, session: str, untracked: bool, first: tuple) -> str:
    """`snapshot`'s work in a look of its own: the commit, its ref in the store and its journal line."""
    from synthesis import board
    rows = _status(own, untracked)
    if not rows:
        return ""
    files = list(dict.fromkeys(r[3:] for r in rows if not r.startswith("??")))

    def claimed(rel: str) -> bool:
        return any(board.overlaps(c, os.path.join(repo, rel.rstrip("/"))) for c in first)
    kept, left, size = [], [], 0
    for rel in sorted((r[3:] for r in rows if r.startswith("??") and r[3:] not in files), key=lambda r: (not claimed(r), r)):
        full = os.path.join(repo, rel)
        try:
            info = os.lstat(full)
        except OSError:
            continue  # gone since git listed it
        readable = stat.S_ISLNK(info.st_mode) or (stat.S_ISREG(info.st_mode) and os.access(full, os.R_OK))
        if (readable and info.st_size <= UNTRACKED_MAX and size + info.st_size <= UNTRACKED_ALL and len(kept) < UNTRACKED_FILES
                and not _holds(repo, rel)):
            kept.append(rel)
            size += info.st_size
        else:  # a repository inside this one ("dir/") lands here too: named, its own snapshots keep its work
            left.append(rel)
    for rel in [f for f in files if _holds(repo, f)]:
        files.remove(rel)
        left.append(rel)
    if files or kept:  # what git writes now goes to the checkout's store, never into the checkout
        own["store"] = _store(os.path.dirname(own["dir"]), own["common"], own["objects"])
        own["env"]["GIT_OBJECT_DIRECTORY"] = os.path.join(own["store"], "objects")
    sha = _tree_commit(own, files + kept, reason, any(r[0] not in " ?" for r in rows), left) if files or kept else ""
    if not sha:  # git wrote nothing: every file it would have kept is named
        left += [f for f in files + kept if f not in left]
    named = [f for f in left if claimed(f)] + [f for f in left if not claimed(f)][:LEFT_NAMED]
    entry = {"repo": repo, "reason": reason, "session": session, **({} if untracked else {"tracked_only": True}),
             **({"left": named, "left_count": len(left)} if left else {})}
    if not sha:
        if left:  # nothing could be kept, and the journal says what was not
            _append("journal.jsonl", {**entry, "sha": "", "files": []})
        return ""
    with open(os.path.join(own["store"], "refs", "synthesis", "journal", f"{time.strftime('%Y%m%dT%H%M%S')}-{sha[:10]}"), "w",
              encoding="utf-8") as ref:  # the snapshot's ref in its store, where `git for-each-ref` lists it
        ref.write(sha + "\n")
    _append("journal.jsonl", {**entry, "sha": sha, "files": [f for f in files + kept if f not in left]})
    return sha


def snapshot_paths(targets: list[str], reason: str, session: str = "") -> list[str]:
    """A snapshot of each checkout these claims fall in, their own files kept first."""
    from synthesis import board
    first = tuple(board.as_claim(t) for t in targets)  # a folder named bare covers what is under it
    return [s for s in (snapshot(r, reason, session, first=first) for r in sorted({repo_of(t) for t in targets} - {""})) if s]


def commit_log_error() -> str:
    """Try the same open as the receipt writer before Git changes the branch or index."""
    try:
        with paths.append(paths.board() / "commits.jsonl"):
            return ""
    except OSError as exc:
        return f"Cannot open the commit ownership log. No Git commit was attempted ({exc})."


def record_commit(repo, session: str, sha: str) -> str:
    """Check current access again when recording the actual commit. Report its ID if recording fails."""
    try:
        _append("commits.jsonl", {"session": session, "repo": str(repo), "sha": sha})
    except (OSError, ValueError) as exc:
        return f"Git saved local commit {sha} in {repo}. Its owner could not be recorded ({exc}). Check it before retrying."
    return ""


def _append(name: str, entry: dict) -> None:
    """One line, under a lock; the journal drops the lines of snapshots older than KEEP_DAYS, whose refs are gone, and
    the commits log (integrate.py) the lines of commits as old."""
    with paths.append(paths.board() / name) as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        if name in ("journal.jsonl", "commits.jsonl") and json.loads(handle.readline() or "{}").get("at", time.time()) < time.time() - KEEP_DAYS * 86400:
            handle.seek(0)
            recent = [line for line in handle.readlines() if json.loads(line).get("at", 0) >= time.time() - KEEP_DAYS * 86400]
            handle.seek(0)
            handle.truncate()
            handle.writelines(recent)
        handle.write(json.dumps({"at": time.time(), **entry}) + "\n")


def _read(name: str) -> list[dict]:
    log = paths.board() / name
    rows = []
    for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def journal(path: str = "") -> list[dict]:
    """Snapshots, newest first; with a path, only those that hold a change to it or name it as not kept."""
    real = os.path.realpath(path) if path else ""
    rows = [r for r in _read("journal.jsonl") if not real or any(
        os.path.realpath(os.path.join(r["repo"], f)) == real for f in r.get("files", []) + r.get("left", []))]
    return sorted(rows, key=lambda r: -r.get("at", 0))


def show(sha: str, path: str) -> bytes:
    """The file as a snapshot kept it, byte for byte: a binary file, or one with CRLF line ends, comes back as kept. Read
    in a look of its own from every snapshot store (a checkout moved since keeps its snapshots under its old place's)
    and the checkout's own objects."""
    repo, done = repo_of(path), None
    if repo:
        with _own(repo, every=True) as own:
            done = _run(own, "show", f"{sha}:{os.path.relpath(os.path.realpath(path), repo)}") if own else None
    if done is None or done.returncode:
        raise ValueError(f"no snapshot {sha} of {path}")
    return done.stdout


def log_claims(session: str, project: str, action: str, claims: list[str]) -> None:
    _append("claims.jsonl", {"session": session, "project": project, "action": action, "claims": claims})


def last_claimant(path: str, exclude: str = "") -> dict:
    """The session that last claimed something covering path, from the claims log: {session, project, at}."""
    from synthesis import board
    for row in reversed(_read("claims.jsonl")):
        if row.get("action") == "claim" and row.get("session") != exclude and any(
                board.overlaps(c, path) for c in row.get("claims", [])):
            return row
    return {}


# --- the project index ---------------------------------------------------------------------------------------

EDITABLE = {"status", "last_session", "bounded", "wake_when", "blocked_by", "completed_date", "superseded_by",
            "started_date", "initiative", "name"}
STATUSES = {"active", "paused", "completed", "archived"}


def _edit(text: str, project: str, field: str, value: str) -> str:
    """The index with one scalar field of one project set; refuses a project or field it cannot find safely."""
    lines = text.split("\n")
    start = next((i for i, line in enumerate(lines) if line.rstrip() == f"- id: {project}"), None)
    if start is None:
        raise ValueError(f"no project {project!r} in the index")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("- ") or re.match(r"\S", lines[i])), len(lines))
    shown = value if re.fullmatch(r"[a-z][a-z-]*|true|false", value) else json.dumps(value)
    for i in range(start + 1, end):
        if lines[i].startswith(f"  {field}:"):
            if lines[i].rstrip().endswith((">", "|", ">-", "|-")):
                raise ValueError(f"{field} is a multi-line field; edit it by hand under a claim")
            lines[i] = f"  {field}: {shown}"
            return "\n".join(lines)
    after = next((i for i in range(start + 1, end) if lines[i].startswith("  status:")), start)
    lines.insert(after + 1, f"  {field}: {shown}")
    return "\n".join(lines)


def index_set(project: str, field: str, value: str, session: str = "") -> str:
    """Set one field of one project in the shared index: atomic in the working tree, committed alone, so other
    sessions' uncommitted edits in the file are kept and never committed under this change."""
    from synthesis import board, project as projects
    if field not in EDITABLE:
        raise ValueError(f"{field!r} is not a field this command sets; it sets {', '.join(sorted(EDITABLE))}")
    if field == "status" and value not in STATUSES:
        raise ValueError(f"status is one of {', '.join(sorted(STATUSES))}")
    index = next((r / "projects" / "index.yaml" for r in projects.roots() if (r / "projects" / "index.yaml").is_file()
                  and f"- id: {project}\n" in (r / "projects" / "index.yaml").read_text(encoding="utf-8")), None)
    if index is None:
        raise ValueError(f"no index in the knowledge roots lists {project!r}")
    held = board.holders(str(index), exclude=session, root=paths.root_session(session))
    if held:
        raise ValueError(f"{index} is claimed by {held[0].session} (project {held[0].project or '-'}); ask them first")
    repo = repo_of(str(index))
    rel = os.path.relpath(os.path.realpath(index), repo)
    snapshot(repo, f"index set {project} {field}", session)
    before = index.read_text(encoding="utf-8")
    after = _edit(before, project, field, value)
    code, head, _ = _plain(repo, "show", f"HEAD:{rel}")
    committed = ""
    if code == 0 and f"- id: {project}\n" in head:  # commit this change alone, against HEAD, through the commit hooks
        why = commit_log_error()
        if why:
            raise ValueError(why)
        new_head = _edit(head, project, field, value)
        blob, old_blob, staged = (_plain(repo, *args, text_in=given)[1] for args, given in (
            (("hash-object", "-w", "--stdin"), new_head), (("rev-parse", f"HEAD:{rel}"), None), (("ls-files", "-s", "--", rel), None)))
        with tempfile.TemporaryDirectory() as folder:
            env = {"GIT_INDEX_FILE": os.path.join(folder, "index")}
            _plain(repo, "read-tree", "HEAD", env=env)
            _plain(repo, "update-index", "--cacheinfo", f"100644,{blob.strip()},{rel}", env=env)
            # a commit message names neither the project nor the field: the principal's commit-message rule (2026-10-27)
            code, out, said = _plain(repo, "commit", "-q", "-m", "Update docs", env=env, timeout=None)
        if code:
            raise ValueError("the commit was refused: " + (said or out).strip()[-400:])
        if old_blob.strip() and old_blob.strip() in staged:  # the real index held HEAD's version: move it along
            _plain(repo, "update-index", "--cacheinfo", f"100644,{blob.strip()},{rel}")
        why = record_commit(repo, session, _plain(repo, "rev-parse", "HEAD")[1].strip())
        if why:
            raise ValueError(why)
        committed = _plain(repo, "rev-parse", "--short", "HEAD")[1].strip()
    if index.read_text(encoding="utf-8") != before:
        raise ValueError(f"{index} changed while this command ran; nothing in the working tree was written")
    handle, temp = tempfile.mkstemp(dir=str(index.parent), prefix=".index.", suffix=".yaml")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(after)
    os.replace(temp, index)
    return f"set {project} {field} in {index}" + (f"; committed {committed}" if committed else "; not in HEAD yet, so not committed")
