"""Worktrees (R2.7): create one under a board claim, retire it only when nothing
would be lost, and land merged work in the main checkout.

Every command takes its paths explicitly and never picks a repository from the
current directory. Nothing here forces: a worktree is removed only when clean,
a branch is deleted only at the commit that was verified, and a remote branch
only by a lease bound to that commit.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

from synthesis import board, paths

COPY_SECONDS = 1800  # for a git command that writes out every file of a large repository, where any other gets 120


class Refused(Exception):
    pass


def _git(repo: str, *args: str, timeout: int = 120, raw: bool = False,
         data: bytes | None = None, env=None) -> subprocess.CompletedProcess:
    env = {**(os.environ if env is None else env), "LC_ALL": "C", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True, text=not raw,
                          errors=None if raw else "surrogateescape", env=env, timeout=timeout)


def _out(repo: str, *args: str, env=None, timeout: int = 120) -> str:
    result = _git(repo, *args, env=env, timeout=timeout)
    if result.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed in {repo}: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def _real(path: str) -> str:
    return os.path.realpath(os.path.expanduser(path))


def _absolute(path: str) -> str:
    """Paths are given explicitly: a relative path would depend on the current directory."""
    if not os.path.isabs(os.path.expanduser(path)):
        raise Refused(f"give {path!r} as an absolute path")
    return os.path.expanduser(path)


def _toplevel(path: str) -> str:
    """The real top of the git worktree at `path`; `path` must be that top, not a folder inside it."""
    real = _real(path)
    if not os.path.isdir(real):
        raise Refused(f"no directory at {path}")
    top = _git(real, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or _real(top.stdout.strip()) != real:
        raise Refused(f"{path} is not the top of a git worktree")
    return real


def _worktrees(repo: str) -> list[dict]:
    """`git worktree list --porcelain` as dicts; the first entry is the main checkout."""
    entries, current = [], {}
    for line in _out(repo, "worktree", "list", "--porcelain").splitlines() + [""]:
        if not line:
            if current:
                current["path"] = _real(current["worktree"])
                entries.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    return entries


def _remote_default(repo: str, *, fetch: bool) -> tuple[str, str, str]:
    """(remote, default branch, its commit), after a fresh fetch so "merged" means merged on the remote."""
    remotes = _out(repo, "remote").split()
    remote = "origin" if "origin" in remotes else (remotes[0] if len(remotes) == 1 else "")
    if not remote:
        raise Refused(f"{repo} has no origin remote" + (f" (remotes: {', '.join(remotes)})" if remotes else ""))
    if fetch:
        fetched = _git(repo, "fetch", "--quiet", "--prune", remote)
        if fetched.returncode != 0:
            raise Refused(f"fetch from {remote} failed, so nothing can be shown merged: {fetched.stderr.strip()}")
    def commit(name: str) -> str:
        oid = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{name}^{{commit}}")
        return oid.stdout.strip() if name and oid.returncode == 0 else ""

    symbolic = _git(repo, "symbolic-ref", "--quiet", f"refs/remotes/{remote}/HEAD")
    name = symbolic.stdout.strip()[len(f"refs/remotes/{remote}/"):] if symbolic.returncode == 0 else ""
    if not commit(name):  # never set, or left dangling by a renamed default branch: ask the remote
        name = ""
        for line in _git(repo, "ls-remote", "--symref", remote, "HEAD").stdout.splitlines():
            if line.startswith("ref: refs/heads/") and line.endswith("\tHEAD"):
                name = line[len("ref: refs/heads/"):-len("\tHEAD")]
    for candidate in [name] if name else ["main", "master"]:
        if commit(candidate):
            return remote, candidate, commit(candidate)
    raise Refused(f"cannot find {remote}'s default branch" + (f" ({name} is not fetched)" if name else ""))


def _merged(repo: str, head: str, base: str) -> str:
    """How `head`'s content is known to be in `base`, or "" when it is not."""
    if _git(repo, "merge-base", "--is-ancestor", head, base).returncode == 0:
        return "merged"
    if _git(repo, "diff", "--quiet", head, base, "--").returncode == 0:
        return "identical tree (squash merge)"
    # A squash merge after the default branch moved on: merging head changes nothing in base.
    merge = _git(repo, "merge-tree", "--write-tree", base, head)
    if merge.returncode == 0 and merge.stdout.split()[:1] == [_out(repo, "rev-parse", f"{base}^{{tree}}")]:
        return "content already in the default branch (squash merge)"
    # A squash merge the team edited further: each file head changed reached base in head's exact version (or
    # its deletion) at some commit since they diverged (two merged pull requests' worktrees, 2026-10-20).
    fork = _out(repo, "merge-base", head, base)
    changed = [row.split("\t") for row in _out(repo, "diff", "--name-status", "--no-renames", fork, head).splitlines()]
    landed = [_out(repo, "log", "--format=%H", f"{fork}..{base}", *(["--diff-filter=D"] if status == "D" else
                   [f"--find-object={_out(repo, 'rev-parse', f'{head}:{name}')}"]), "--", name) for status, name in changed]
    return "every changed file reached the default branch as written here (squash merge, edited since)" \
        if changed and all(landed) else ""


def _status(path: str) -> list[str]:
    """Every entry removal would lose: modified, untracked and ignored, except the ignored caches
    `__pycache__` and `.pytest_cache` (pytest writes its own `.gitignore` there)."""
    status = _git(path, "status", "--porcelain", "-z", "--ignored=matching", "--untracked-files=all")
    if status.returncode != 0:
        raise Refused(f"git status failed in {path}: {status.stderr.strip()}")
    lost, skip = [], False
    for entry in status.stdout.split("\0"):
        if skip or not entry:
            skip = False
            continue
        skip = "R" in entry[:2] or "C" in entry[:2]  # a rename or copy is followed by its source path
        if entry.startswith("!! ") and {"__pycache__", ".pytest_cache"} & set(entry[3:].rstrip("/").split("/")):
            continue
        lost.append(entry)
    return lost


def _exclude_settings(target: str, names: tuple, env=None) -> None:
    """Keep exactly the checkout selection Git copied from the source, then remove the reserved files."""
    enabled = _git(target, "config", "--bool", "--get", "core.sparseCheckout", env=env)
    if enabled.returncode not in (0, 1):
        raise Refused(f"cannot read this worktree's sparse checkout configuration: {enabled.stderr.strip()}")
    patterns = b"/*\n"
    if enabled.stdout.strip() == "true":
        filename = _out(target, "rev-parse", "--path-format=absolute", "--git-path", "info/sparse-checkout", env=env)
        with open(filename, "rb") as source:
            patterns = source.read()
    if patterns and not patterns.endswith(b"\n"):
        patterns += b"\n"
    # Match the fixed ASCII names even when Git and the mount disagree about case.
    for name in names:
        folded = re.sub(rb"[a-z]", lambda m: b"[" + m[0] + m[0].upper() + b"]", name.lower())
        patterns += b"!**/" + folded + b"\n"
    done = _git(target, "sparse-checkout", "set", "--no-cone", "--stdin", raw=True, data=patterns, env=env)
    if done.returncode:
        raise Refused(f"git sparse-checkout set failed in {target}: {os.fsdecode(done.stderr).strip()}")


def select_checkout_files(target: str, head: str, env=None) -> list:
    """Read Git's exact commit paths and configure any exclusions before populating the index."""
    from synthesis.sandbox import PROJECT
    listing = _git(target, "ls-tree", "--full-tree", "-r", "-z", head, raw=True, env=env)
    if listing.returncode:
        raise Refused(f"git ls-tree failed in {target}: {os.fsdecode(listing.stderr).strip()}")
    names = tuple(os.fsencode(name) for name in PROJECT)
    tails = tuple(b"/" + name.lower() for name in names)
    omitted = []
    for entry in listing.stdout.split(b"\0"):
        mode, _, name = entry.partition(b"\t")
        if (b"/" + name.lower()).endswith(tails) and mode.split()[1] == b"blob":
            omitted.append(os.fsdecode(name))
    if omitted:
        _exclude_settings(target, names, env)
    return omitted


def first_checkout(target: str, head: str, env=None) -> None:
    """Populate a new clone or linked worktree and run the post-checkout hook that --no-checkout postponed."""
    _out(target, "read-tree", "-m", "-u", "--no-recurse-submodules", head, env=env, timeout=COPY_SECONDS)
    _out(target, "hook", "run", "--ignore-missing", "post-checkout", "--", "0" * len(head), head, "1", env=env)


def _remove_unpopulated(repo: str, target: str, had_directory: bool) -> bool:
    """Before checkout begins, require both an empty directory and an absent index under Git's lock."""
    marker = os.path.join(target, ".git")
    if os.path.islink(target) or os.path.islink(marker) or not os.path.isfile(marker) or os.listdir(target) != [".git"]:
        return False
    if any(os.environ.get(key) for key in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")):
        return False  # a caller redirected Git's state; keep the registration for inspection
    try:
        admin = _out(target, "rev-parse", "--absolute-git-dir")
        index = os.path.join(admin, "index")
        with open(index + ".lock", "xb") as lock:
            try:
                try:
                    os.lstat(index)
                except FileNotFoundError:
                    return _unregister_empty(repo, target, marker, had_directory)
                return False  # any index can own staged content, including deletions absent from disk
            finally:
                try:
                    if os.path.samestat(os.fstat(lock.fileno()), os.lstat(lock.name)):
                        os.unlink(lock.name)
                except FileNotFoundError:
                    pass  # Git removed this worktree's private metadata
    except (OSError, Refused, subprocess.TimeoutExpired):
        return False


def _unregister_empty(repo: str, target: str, marker: str, had_directory: bool) -> bool:
    """The checkout never started; the caller holds the index lock while the empty registration is removed."""
    with tempfile.TemporaryDirectory(dir=os.path.dirname(target), prefix=".synthesis-worktree-") as scratch:
        saved = os.path.join(scratch, "gitfile")
        os.rename(marker, saved)
        try:
            os.rmdir(target)  # fails if another file arrived; never recursively remove a partial checkout
            _out(repo, "worktree", "remove", target)  # Git unregisters the now absent, private worktree
        except (OSError, Refused, subprocess.TimeoutExpired):
            os.makedirs(target, exist_ok=True)
            if not os.path.lexists(marker):
                os.link(saved, marker)
            return False
    if had_directory:
        os.makedirs(target, exist_ok=True)
    return True


def _branch_settings(repo: str, branch: str) -> dict:
    """The local branch section: Git may set up tracking when it creates this branch."""
    query = _git(repo, "config", "--local", "-z", "--get-regexp",
                 r"^branch\." + re.escape(branch) + r"\.(remote|merge|rebase)$")
    if query.returncode not in (0, 1):
        raise Refused(f"cannot read settings for branch {branch}: {query.stderr.strip()}")
    settings = {}
    for entry in query.stdout.split("\0"):
        if entry:
            key, _, value = entry.partition("\n")
            settings.setdefault(key, []).append(value)
    return settings


def _undo_new_branch(repo: str, branch: str, head: str, prior: dict, installed: dict) -> None:
    # A collaborator may have advanced the branch or updated its tracking. Undo only this creation.
    _out(repo, "update-ref", "-d", f"refs/heads/{branch}", head)
    if prior != installed:
        current = _branch_settings(repo, branch)
        for key, values in installed.items():
            if current.get(key) == values and prior.get(key) != values:
                _out(repo, "config", "--local", "--unset-all", key)
                for original in prior.get(key, []):
                    _out(repo, "config", "--local", "--add", key, original)


def create(repo: str, path: str, branch: str, ref: str | None = None, *, session_id: str, take: bool = False) -> str:
    """Claim `path` for this session, then add a worktree there on `branch`.

    A new branch starts at `ref` (default: the repository's HEAD). An existing
    branch is checked out as it is, so `ref` must not be given for one.
    """
    if not session_id:
        raise Refused("no session id: pass --session or run inside a harness session")
    repo = _toplevel(_absolute(repo))
    target = _real(_absolute(path))
    had_directory = os.path.lexists(target)
    if had_directory and not (os.path.isdir(target) and not os.listdir(target)):
        raise Refused(f"{target} already exists and is not an empty directory")
    if branch.startswith("-") or _git(repo, "check-ref-format", "--branch", branch).returncode != 0:
        raise Refused(f"{branch!r} is not a valid branch name")
    exists = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0
    if exists and ref:
        raise Refused(f"branch {branch} already exists; omit --from to check it out, or choose a new branch name")
    start = ref or "HEAD"
    if not exists and (start.startswith("-") or _git(repo, "rev-parse", "--verify", "--quiet", f"{start}^{{commit}}").returncode):
        raise Refused(f"{start!r} is not a commit in {repo}")

    prior_settings = {} if exists else _branch_settings(repo, branch)
    claim = target + "/**"
    before = board.load(session_id)
    already_held = before is not None and claim in before.claims
    try:
        board.claim(session_id, [claim], take_stale=take, harness=paths.harness(), root=paths.root_session(session_id))
    except board.ClaimConflict as exc:
        raise Refused(f"{exc}; no worktree was created") from None
    add = [target, branch] if exists else ["-b", branch, target, start]
    registered, checkout_started, head, new_settings = False, False, "", prior_settings
    try:
        _out(repo, "worktree", "add", "--no-checkout", *add)
        registered = True
        head = _out(target, "rev-parse", "--verify", "HEAD^{commit}")
        short = _out(target, "rev-parse", "--short", head)
        if not exists:
            new_settings = _branch_settings(repo, branch)
        omitted = select_checkout_files(target, head)
        # --no-checkout skips Git's initial checkout and its hook. From here either can leave
        # user work in Git's private index even when no files appear in the working directory.
        checkout_started = True
        first_checkout(target, head)
    except (OSError, Refused, subprocess.TimeoutExpired) as exc:
        if registered:
            try:
                removed = not checkout_started and _remove_unpopulated(repo, target, had_directory)
            except OSError:
                removed = False
            if not removed:
                raise Refused(f"{exc}\nKept the partial worktree at {target}, its branch and its claim. Inspect its index and files.") from None
            if not exists and head:
                try:
                    _undo_new_branch(repo, branch, head, prior_settings, new_settings)
                except (OSError, Refused, subprocess.TimeoutExpired) as cleanup:
                    exc = Refused(f"{exc}\nInspect branch {branch} and its tracking settings: {cleanup}")
        elif os.path.lexists(os.path.join(target, ".git")):
            raise Refused(f"{exc}\nKept the claim on {target}; inspect the interrupted Git registration.") from None
        if not already_held:
            board.release(session_id, [claim])
        raise Refused(f"{exc}\nThe claim was {'kept' if already_held else 'released'}.") from None
    lines = [f"Created worktree {target} on {'existing ' if exists else 'new '}branch {branch} at {short}"
             + ("" if exists else f" (from {start})"), f"Claimed {claim} for session {session_id}"]
    if omitted:
        lines.append("The sandbox reserves these project settings. This worktree leaves them out:\n  " +
                     "\n  ".join(repr(name) for name in omitted))
    if paths.in_temporary_directory(target):
        lines.append("Warning: this is under a temporary directory, which the system may clear; "
                     "keep long-lived work somewhere durable.")
    return "\n".join(lines)


def retire(path: str, *, session_id: str = "", delete_remote: bool = False) -> str:
    """Remove a worktree whose work is safely on the remote default branch, then its branches."""
    given = os.path.normpath(_absolute(path))
    if os.path.islink(given):
        raise Refused(f"{path} is a symbolic link; give the worktree's real path")
    target = _toplevel(given)
    entries = _worktrees(target)
    main = entries[0]
    if main["path"] == target:
        raise Refused(f"{target} is the repository's main checkout; only linked worktrees are retired")
    entry = next((e for e in entries if e["path"] == target), None)
    if entry is None:
        raise Refused(f"{target} is not a registered worktree of {main['path']}")
    if "locked" in entry:
        raise Refused(f"{target} is locked ({entry['locked'] or 'no reason given'}); unlock it first")
    try:
        cwd = _real(os.getcwd())
    except FileNotFoundError:
        cwd = ""
    if cwd and paths.inside(cwd, target):
        raise Refused(f"the current directory {cwd} is inside {target}; leave it first")
    holders = board.holders(target + "/**", exclude=session_id, root=paths.root_session(session_id))
    if holders:
        h = holders[0]
        raise Refused(f"{target} is inside a claim held by {h.session} ({h.project or '-'}: {h.goal or 'no goal'})")
    lost = _status(target)
    if lost:
        raise Refused(f"{target} is not clean; removal would lose these (commit, move or delete them first):\n  "
                      + "\n  ".join(lost))

    head = entry["HEAD"]
    branch = entry.get("branch", "")[len("refs/heads/"):] if entry.get("branch", "").startswith("refs/heads/") else ""
    remote, default, base = _remote_default(target, fetch=True)
    how = _merged(target, head, base)
    if not how:
        raise Refused(f"{target} HEAD {head[:12]} is not merged into {remote}/{default} ({base[:12]}) "
                      "and its content differs; push it and merge it first")
    # The remote branch to delete: the upstream when it is on this remote, else the same name there.
    remote_ref = f"refs/heads/{branch}"
    if branch and _git(target, "config", f"branch.{branch}.remote").stdout.strip() == remote:
        remote_ref = _git(target, "config", f"branch.{branch}.merge").stdout.strip() or remote_ref

    removed = _git(main["path"], "worktree", "remove", target)
    if removed.returncode != 0:
        raise Refused(f"git worktree remove failed: {removed.stderr.strip()}")
    lines = [f"Verified {head[:12]} against {remote}/{default} at {base[:12]}: {how}", f"Removed worktree {target}"]

    if not branch:
        lines.append("Detached HEAD: no branch to delete")
    elif branch == default:
        lines.append(f"Kept local branch {branch}: it is the default branch")
    else:
        current = _git(main["path"], "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").stdout.strip()
        if current != head:
            lines.append(f"Kept local branch {branch}: it moved to {current[:12] or 'nothing'} after verification")
        else:
            deleted = _git(main["path"], "branch", "-D", "--", branch)
            lines.append(f"Deleted local branch {branch}" if deleted.returncode == 0
                         else f"Kept local branch {branch}: {deleted.stderr.strip()}")
    if delete_remote and branch:
        lines.append(_delete_remote_branch(main["path"], remote, remote_ref, default, head))

    # Claims under a removed tree name nothing; drop this session's and any stale holder's (R2.4: told).
    for holder in board.sessions():
        if holder.session != session_id and not holder.stale:
            continue  # a live holder overlapping the tree was refused above
        under = [c for c in holder.claims if paths.inside(_real(c[:-3] if c.endswith("/**") else c), target)]
        if not under:
            continue
        board.release(holder.session, under)
        if holder.session == session_id:
            lines.append(f"Released this session's claims under it: {', '.join(under)}")
        else:
            board.notify(holder.session, session_id or "synthesis worktree retire",
                         f"Retired worktree {target}; its work is on {remote}/{default}. "
                         f"Released your stale claims under it: {', '.join(under)}")
            lines.append(f"Released stale claims of {holder.session} under it and told that session")
    if "bare" not in main:
        try:
            lines.append(land(main["path"], fetch=False, session_id=session_id)[1])
        except Refused as exc:
            lines.append(f"Not landed: {exc}")
    return "\n".join(lines)


def _delete_remote_branch(repo: str, remote: str, ref: str, default: str, head: str) -> str:
    """Delete `ref` on `remote` only while it still points at the verified `head`."""
    if ref == f"refs/heads/{default}" or not ref.startswith("refs/heads/"):
        return f"Kept {remote} {ref}: it is the default branch or not a branch"
    listed = _git(repo, "ls-remote", remote, ref)
    if listed.returncode != 0:
        return f"Kept the remote branch: cannot read {remote} ({listed.stderr.strip()})"
    oids = [line.split("\t")[0] for line in listed.stdout.splitlines() if line.endswith("\t" + ref)]
    if not oids:
        return f"Remote branch {remote} {ref} is already gone"
    if oids != [head]:
        return f"Kept remote branch {remote} {ref}: it is at {oids[0][:12]}, not the verified {head[:12]}"
    pushed = _git(repo, "push", "--quiet", f"--force-with-lease={ref}:{head}", remote, f":{ref}")
    if pushed.returncode != 0:
        return f"Kept remote branch {remote} {ref}: the lease on {head[:12]} failed ({pushed.stderr.strip()})"
    return f"Deleted remote branch {remote} {ref} at {head[:12]}"


def land(path: str, *, fetch: bool = True, session_id: str = "") -> tuple[bool, str]:
    """Move the main checkout's default branch to the remote's when it is on it and every commit it holds is on the
    remote already, by content, and no local work lies where the move writes. A divergent move that changes a file
    also needs a clean index, even for other projects (R15). Otherwise it is left as it is, with what waits and whose
    it is named, and each owner told on the board (integrate.land).

    Returns (landed or already current, what happened and why).
    """
    from synthesis import integrate
    entries = _worktrees(_toplevel(_absolute(path)))
    main = entries[0]
    if "bare" in main:
        return False, f"{main['path']} is a bare repository; there is no main checkout to land"
    where = main["path"]
    remote, default, base = _remote_default(where, fetch=fetch)
    if main.get("branch") != f"refs/heads/{default}":
        on = main.get("branch", "")[len("refs/heads/"):] or "a detached HEAD"
        return False, f"Not landed: main checkout {where} is on {on}, not {default}; left as it is"
    return integrate.land(where, base, f"{remote}/{default}", f"main checkout {where}", session_id or paths.session_id())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="synthesis worktree", description=__doc__.split("\n\n")[0])
    parser.add_argument("--session", default="", help="session id (default: the harness's own)")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("create", help="claim a path for this session, then add a worktree there")
    p.add_argument("repo", help="the repository (any of its checkouts), given explicitly")
    p.add_argument("path", help="absolute path of the new worktree")
    p.add_argument("branch", help="new branch, or an existing one to check out")
    p.add_argument("--from", dest="ref", default=None, help="start point for a new branch (default: HEAD)")
    p.add_argument("--take", action="store_true", help="take over an overlapping stale claim")
    p = sub.add_parser("retire", help="remove a merged, clean worktree and its branch")
    p.add_argument("path")
    p.add_argument("--delete-remote", action="store_true", help="also delete the remote branch, by lease")
    p = sub.add_parser("land", help="move the main checkout's default branch to the remote's, past no one's uncommitted work")
    p.add_argument("path", help="any checkout of the repository")
    args = parser.parse_args(argv)
    session_id = args.session or paths.session_id()
    try:
        if args.action == "create":
            print(create(args.repo, args.path, args.branch, args.ref, session_id=session_id, take=args.take))
            return 0
        if args.action == "retire":
            print(retire(args.path, session_id=session_id, delete_remote=args.delete_remote))
            return 0
        landed, note = land(args.path, session_id=session_id)
        print(note)
        return 0 if landed else 1
    except (Refused, subprocess.TimeoutExpired) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
