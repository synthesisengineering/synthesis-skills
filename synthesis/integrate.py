"""A session's own work published from a clean checkout of its upstream, and a checkout landed without touching
anyone's work (R15).

2026-12-01: sessions with disjoint claims shared one checkout of a records repository. Its main and the remote's had
both moved on, and one session's tracked and untracked files blocked another session's merge and push. So no session
integrates in a checkout that holds anyone else's work:

- `checkpoint` commits exactly the files it is given, with every hook (`git commit --only`), and records the commit
  as the session's in the board's commits log. A handoff and a close (`synthesis release`) make one.
- `publish` takes the session's own commits that the upstream lacks (`owned`), applies them oldest first on top of
  the freshly fetched upstream in a temporary worktree of it that holds only the files they change, commits each there
  with `git commit` so every hook judges it, and pushes a fast-forward. A conflict publishes nothing, and an upstream
  that moved meanwhile is fetched and tried again.
- `land` moves a checkout to its upstream only when every commit it holds is there already by content and no
  uncommitted file lies where the move writes. Where both hold the same files, the branch alone moves, and only from
  the commit that was inspected. Any other divergent move resets the whole index, so it also requires an empty
  staging area. Otherwise it names what waits and tells each owner once on the board.

Nothing here stashes, discards, resets over or commits another session's work.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import unicodedata

from synthesis import board, checkout, paths, worktree

LITERAL = {"GIT_LITERAL_PATHSPECS": "1"}
TRIES = 3  # an upstream that keeps moving while the work is published is read again, this many times in all
REGISTRY = "projects/index.yaml"  # the shared project index: `synthesis index set` commits it alone, pushes nothing
TOLD_SECONDS = 3600  # the same notice reaches its owner at most once an hour
READS = ".githooks/reads"  # where a repository names what its own hooks read from disk, beside the files of the commit
ASKED = 200  # the paths a status is asked about one by one: about 500 take as long as every file of a large repository
BEGUN = {"MERGE_HEAD": "a merge", "CHERRY_PICK_HEAD": "a cherry-pick", "REVERT_HEAD": "a revert", "rebase-merge": "a rebase",
         "rebase-apply": "a rebase or git am"}  # what git keeps while an operation someone began waits for them


def _git(repo, *args, env: dict | None = None, stdin: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def _out(repo, *args) -> str:
    done = _git(repo, *args)
    return done.stdout.strip() if done.returncode == 0 else ""


def _said(done: subprocess.CompletedProcess) -> str:
    return " / ".join((done.stderr or done.stdout).strip().splitlines()[-3:])


def _is_ancestor(repo, older: str, newer: str) -> bool:
    return _git(repo, "merge-base", "--is-ancestor", older, newer).returncode == 0


def _rides(commit: dict) -> bool:
    """Whether a commit changes the shared project index alone, as `synthesis index set` makes it."""
    return len(commit["files"]) == 1 and ("/" + commit["files"][0]).endswith("/" + REGISTRY)


def stopped(repo) -> str:
    """Why nothing may be committed in this checkout now, or "": an index.lock another git command holds (or one that
    crashed left), which is never deleted here, or a detached HEAD, whose commit no branch would hold."""
    lock = _out(repo, "rev-parse", "--git-path", "index.lock")
    if lock and os.path.exists(os.path.join(str(repo), lock)):
        return (f"{repo}: index.lock exists (another git command is running, or one crashed). Left alone and nothing "
                "committed; run it again once it is gone.")
    return "" if _out(repo, "symbolic-ref", "--quiet", "HEAD") else f"{repo}: detached HEAD, so nothing was committed; check out a branch first."


def operation(repo) -> str:
    """The unfinished Git operation a publisher or landing must leave to its owner."""
    done = _git(repo, "rev-parse", *(w for name in BEGUN for w in ("--git-path", name)))
    states = done.stdout.splitlines()
    if done.returncode or len(states) != len(BEGUN):
        return f"an unknown Git operation (inspection failed: {_said(done)})"
    return next((BEGUN[n] for n, path in zip(BEGUN, states) if os.path.exists(os.path.join(str(repo), path))), "")


def checkpoint(repo, files: list, message: str, session: str) -> tuple:
    """(the commit, "") or ("", why nothing was committed): `files`, paths in `repo`, committed as the working tree holds
    them and nothing anyone else staged beside them, every hook judging it as `session`'s, read back from git, never from
    a missing error line. It goes into the board's commits log as `session`'s, so its handoff publishes it, no other's."""
    why = stopped(repo) or checkout.commit_log_error()
    if why:
        return "", why
    before = _out(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    known = _git(repo, "ls-files", "-z", "--", *files, env=LITERAL).stdout.split("\0")
    new = [f for f in files if f not in known and os.path.lexists(os.path.join(str(repo), f))]  # not one `git rm` took
    if new:
        _git(repo, "add", "--intent-to-add", "--", *new, env=LITERAL)
    done = _git(repo, "commit", "--only", "-m", message, "--", *files, env={**LITERAL, "SYNTHESIS_SESSION": session})
    after = _out(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    left = [r for r in _git(repo, "status", "--porcelain", "-z", "--untracked-files=all", "--", *files, env=LITERAL).stdout.split("\0") if r]
    if after == before or left:
        if new and after == before:
            _git(repo, "reset", "--quiet", "--", *new, env=LITERAL)  # nothing is left half-added
        return "", (f"{repo}: NOT committed (git log still shows {before[:12] or 'no commit'}; {len(left)} of {len(files)} "
                    f"file(s) still changed). Git said: {_said(done)}")
    why = checkout.record_commit(repo, session, after)
    return ("", why) if why else (after, "")


def unpublished(repo) -> str:
    """What a close adds after the checkpoint it made on a branch with an upstream (2026-12-21): the commit is on this
    Mac alone, and until it is published no other session's publish from this checkout goes as a plain push."""
    branch = _out(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    remote, merge = _out(repo, "config", f"branch.{branch}.remote"), _out(repo, "config", f"branch.{branch}.merge")
    if not remote or remote == "." or not merge.startswith("refs/heads/"):
        return ""
    name = f"{remote}/{merge[len('refs/heads/'):]}"
    return (f". Not published: {name} does not hold it. This session's `synthesis handoff`, with a claim in this checkout, "
            f"publishes it. Until then each publish by another session here goes around it, and the checkout stays off {name}.")


def commits(repo, *spec) -> list | None:
    """What `git log <spec>` lists, oldest first, including each first parent. None when Git cannot list it."""
    done = _git(repo, "log", "--reverse", "--topo-order", "-z", "--no-renames", "--name-only", "--format=%x00%H %P%x1f%s", *spec)
    if done.returncode:
        return None
    found, fresh = [], True
    for token in done.stdout.split("\0"):  # each commit: "\0<sha> <parents>\x1f<subject>\0\n<file>\0<file>\0"
        if not token:
            fresh = True
        elif fresh:
            ids, _, subject = token.partition("\x1f")
            sha, *parents = ids.split()
            found.append({"sha": sha, "parent": parents[0] if parents else "", "merge": len(parents) > 1,
                          "subject": subject, "files": []})
            fresh = False
        else:
            found[-1]["files"].append(token[1:] if not found[-1]["files"] and token.startswith("\n") else token)
    return found


def _recorded() -> dict:
    """{commit: session} for every commit a checkpoint made, from the board's commits log."""
    return {row.get("sha"): row.get("session", "") for row in checkout._read("commits.jsonl")}


def owner(repo, files: list) -> str:
    """Who answers for these files of `repo`: the live session whose claims cover every one, else the session the
    claims log last names over the first, else ""."""
    full = [os.path.join(str(repo), f) for f in files]
    for seat in board.sessions():
        if not seat.stale and full and all(any(board.overlaps(c, f) for c in seat.claims) for f in full):
            return seat.session
    return checkout.last_claimant(full[0]).get("session", "") if full else ""


def owned(repo, found: list, session: str, claims: list, branch: str, base: str) -> list:
    """This session's commits among `found`. The commits log decides a commit it records: this session's is published,
    another live session's never is. Any other, made by hand or by a session no longer at work, is this session's when
    every file it changes lies inside its claims and no other local branch holds it: a branch made from this one holds
    commits that are not this session's. A merge is no one's to publish: what it brings arrives with what it merged."""
    recorded, mine = _recorded(), []
    own = set(_out(repo, "rev-list", "HEAD", "--not", *([base] if base else ["--remotes"]), f"--exclude={branch}", "--branches").split())
    # Resolve each claim once for this attempt. A retry must see the current paths and links.
    held = [board._parts(c) for c in claims]

    def claimed(relative: str) -> bool:
        path = board._parts(os.path.join(str(repo), relative))
        return any(board.split_overlap(c, path) for c in held)

    for c in (c for c in found if not c["merge"]):
        by = recorded.get(c["sha"], "")
        seat = board.load(by) if by and by != session else None
        if by == session or (c["sha"] in own and (seat is None or seat.stale)
                             and c["files"] and all(claimed(f) for f in c["files"])):
            mine.append(c)
    return mine


def _reads(repo, base: str, mine: list) -> str | None:
    """The files, as patterns, that programs other than synthesis's read as `mine` is committed on `base`: none where none runs;
    the tracked hooks (`commit_check.repository_hooks`) and what READS says they read; None, which is every file, where it says
    nothing, and for a merge driver or any other hook git runs."""
    from synthesis import install
    folder = _out(repo, "config", "--type=path", "core.hooksPath")
    shared = os.path.join(_out(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"), "hooks")
    names = install.GIT_HOOKS if folder else os.listdir(shared) if os.path.isdir(shared) else ()  # git runs those of one folder
    tree = _git(repo, "ls-tree", "--full-tree", "--name-only", base)
    tops = [f.split("/")[0] for f in (*tree.stdout.splitlines(), *(f for c in mine for f in c["files"]))]
    if (tree.returncode != 0 or bool(folder) and os.path.realpath(folder) != os.path.realpath(paths.home() / "git-hooks")
            or any(os.path.lexists(os.path.join(shared, n)) and not n.endswith(".sample") for n in names)
            or _git(repo, "config", "--name-only", "--get-regexp", r"^(hook|merge)\..+\.(command|driver)$").returncode != 1):
        return None
    if ".githooks" not in map(str.casefold, tops):
        return ""
    told = _git(repo, "show", f"{base}:{READS}")
    return None if told.returncode else f"/.githooks/\n{told.stdout}"


def _without_files(repo, temp: str, base: str, read: str) -> subprocess.CompletedProcess:
    """A worktree of `base` at `temp` with every file in its index and none in its folder but those that match `read` and each
    `.gitattributes`, which a merge reads from disk alone. A cherry-pick there writes out what it changes, and a commit changes
    nothing else. The patterns are this worktree's own, read by this one command: no setting another worktree reads is changed."""
    done = _git(repo, "worktree", "add", "--quiet", "--detach", "--no-checkout", temp, base)
    where = done if done.returncode else _git(temp, "rev-parse", "--path-format=absolute", "--git-path", "info/sparse-checkout")
    if where.returncode:
        return where
    patterns = where.stdout.rstrip("\n")
    os.makedirs(os.path.dirname(patterns), exist_ok=True)
    with open(patterns, "w", encoding="utf-8") as own:
        own.write(f".gitattributes\n{read}")
    return _git(temp, "-c", "core.sparseCheckout=true", "-c", "core.sparseCheckoutCone=false", "read-tree", "-m", "-u",
                "--no-recurse-submodules", "HEAD")


def _integrate(repo, base: str, mine: list, remote: str, target: str, *, session: str, records=(), expected="") -> tuple:
    """(how it went, what it says, commits applied): "pushed" with the commit pushed, "nothing" when every change is on
    `base` already, "refused" with why, or "push failed" with git's words. `mine` is applied oldest first on `base` in a
    temporary worktree of it, each change committed with `git commit -C` so every hook judges it, then pushed as a
    fast-forward of <remote>/<target>. Writing out every file of a large repository takes minutes, so the worktree holds
    only those `mine` changes and those a program there reads (`_reads`). It is this function's own and holds nothing else,
    so it is reset and removed freely."""
    temp = tempfile.mkdtemp(prefix=checkout.INTEGRATION)
    try:
        read = _reads(repo, base, mine)
        added = (_git(repo, "worktree", "add", "--quiet", "--detach", temp, base, timeout=worktree.COPY_SECONDS)
                 if read is None else _without_files(repo, temp, base, read))
        if added.returncode:
            return "refused", f"{repo}: no clean checkout of {remote}/{target} could be made ({_said(added)}); nothing pushed.", 0
        applied = 0
        for c in mine:
            if _git(temp, "cherry-pick", "--no-commit", c["sha"]).returncode:
                if records and _rides(c):  # it no longer applies there: it stays local, and the landing names it
                    _git(temp, "reset", "--quiet", "--hard", "HEAD")
                    continue
                clash = _out(temp, "diff", "--name-only", "--diff-filter=U").splitlines()
                return "refused", (f"{repo}: NOT published: this session's commit {c['sha'][:12]} ({c['subject']}) has a conflict "
                                   f"with {remote}/{target} in {', '.join(clash) or 'its files'}; nothing was pushed, and its work "
                                   f"stays committed here. Reconcile it with {remote}/{target}, then run handoff again."), 0
            if _git(temp, "diff", "--cached", "--quiet").returncode == 0:
                _git(temp, "reset", "--quiet", "--hard", "HEAD")  # its change is on the upstream already
                continue
            made = _git(temp, "commit", "--quiet", "-C", c["sha"])  # every hook runs, as for any commit
            if made.returncode:
                return "refused", (f"{repo}: NOT published: committing {c['sha'][:12]} on top of {remote}/{target} was refused; "
                                   f"nothing was pushed. Git said: {_said(made)}"), 0
            applied += 1
        if records and _git(temp, "diff", "--quiet", expected, "HEAD", "--", *records, env=LITERAL).returncode:
            return "refused", f"{repo}: the integrated records differ from the selected checkpoint; nothing pushed.", 0
        # A clean merge of independent lines can pair one Mac's decision with the other Mac's obsolete next action.
        if not records:
            touched = {path for c in mine for path in c["files"] if path.startswith("projects/")}
            if touched:
                changed = _git(temp, "diff", "--name-only", "--no-renames", "-z", expected, "HEAD", "--", "projects", env=LITERAL)
                conflicts = touched.intersection(changed.stdout.split("\0"))
                if changed.returncode or conflicts:
                    why = ", ".join(sorted(conflicts)[:10]) or "unable to compare project files"
                    return "refused", (f"{repo}: project record conflict with {remote}/{target} at {base[:12]}: {why}. "
                                       "Nothing pushed. Compare both checkpoints and reconcile with the context owner."), 0
        if not applied:
            return "nothing", "", 0
        if records:
            from synthesis import project
            problem = project.record_claim_problem(repo, records, session)
            if problem:
                return "refused", f"{problem} Nothing pushed.", 0
        pushed = _git(temp, "push", "--quiet", remote, f"HEAD:refs/heads/{target}")
        return ("pushed", _out(temp, "rev-parse", "HEAD"), applied) if pushed.returncode == 0 else ("push failed", _said(pushed), 0)
    finally:
        shutil.rmtree(temp, ignore_errors=True)  # first: it has no time limit, and every file of a large repository may be there
        _git(repo, "worktree", "remove", "--force", temp)


def _selected_start(repo, mine, base, records, after):
    """Find the newest selected-only suffix whose complete input is already on the remote."""
    choices = range(len(mine) - 1, after, -1)
    different = set()
    if len(choices) > 1:
        # Exclude known differences in one process, even for a long run of local checkpoints.
        pairs = "".join(f"{mine[i]['parent']} {base}\n" for i in choices if mine[i]["parent"])
        result = _git(repo, "diff-tree", "--stdin", "-r", "--no-renames", "--no-patch", "--format=%H",
                      "--", *records, env=LITERAL, stdin=pairs)
        if result.returncode == 0:
            different = set(result.stdout.splitlines())
    # A missing line never proves equality. Verify the parent directly, including file modes and deletions.
    for i in choices:
        if mine[i]["parent"] not in different:
            if _git(repo, "diff", "--quiet", mine[i]["sha"] + "^", base, "--", *records, env=LITERAL).returncode == 0:
                return i
    return 0


def _mixed_records_reason(repo, mixed, latest, upstream, base, records):
    """Explain a refused publication using the selected paths and the two immutable commits."""
    reason = f"{repo}: publication stopped. Local commit {mixed[:12]} includes files outside the selection."
    if latest == mixed:
        return f"{reason} There is no later checkpoint for the selected records."
    revisions = f"the parent of local checkpoint {latest[:12]} and {upstream} ({base[:12]})"
    try:
        diff = _git(repo, "diff", "--no-renames", "--name-only", "-z", latest + "^", base, "--", *records, env=LITERAL)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        diff = None
    if diff is None or diff.returncode:
        return f"{reason} Git could not compare {revisions}."
    changed = diff.stdout.count("\0")
    unit = "path" if len(records) == 1 else "paths"
    return (f"{reason} Comparing {revisions} found changes in {changed} of {len(records)} selected {unit}. "
            f"Review those changes in a clean checkout of {upstream}.")


def publish(repo, branch: str, remote: str, target: str, session: str, claims: list, *, records=(), expected="") -> tuple:
    """(this session's commits are on <remote>/<target>, how many were published now, whether they went as they are
    (else from a clean checkout), the problem). A branch that holds this session's commits alone, on top of the fetched
    upstream, is pushed as it is; else they are applied in a clean checkout of the upstream (`_integrate`). Only a
    fast-forward is pushed, and nothing is forced: an upstream that moved meanwhile is fetched and tried again, TRIES
    times in all. With `records`, only the commits that touch them go, and this session's own index commits with them."""
    def read(args):
        result = _git(repo, *args)
        return None if result.returncode else result.stdout

    tracking = f"refs/remotes/{remote}/{target}"
    head = expected or _out(repo, "rev-parse", "--verify", "HEAD")
    if not head:
        return False, 0, True, f"{repo}: no local checkpoint to verify; nothing pushed."
    for _ in range(TRIES):
        fetched = _git(repo, "fetch", "--quiet", remote)
        if fetched.returncode:
            return False, 0, True, f"{repo}: fetch from {remote} failed ({fetched.stderr.strip()[:200]}); commits are safe locally, nothing pushed."
        base = _out(repo, "rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}")
        if records and not base:
            return False, 0, True, f"{repo}: no fetched upstream for this checkpoint; nothing pushed."
        if records and expected and _git(repo, "diff", "--quiet", expected, base, "--", *records, env=LITERAL).returncode == 0:
            return True, 0, True, ""  # the caller still reads back the remote branch and every selected file
        found = commits(repo, *([f"{base}..{head}"] if base else [head, "--not", "--remotes"]))
        if found is None:
            return False, 0, True, f"{repo}: cannot compare {branch} with {remote}/{target}; nothing pushed."
        mine = owned(repo, found, session, claims, branch, base)
        if records:
            wanted = set(records)
            # This session's own index commits ride with its records (2026-12-22): one left behind kept every later
            # publish from the checkout going around it, and the checkout off its upstream.
            rides = {c["sha"] for c in mine if _rides(c)}
            mine = [c for c in mine if wanted.intersection(c["files"])]
            mixed = [i for i, commit in enumerate(mine) if not wanted.issuperset(commit["files"])]
            # A prior handoff from a clean checkout gave the published copies different commit IDs.
            if mixed or (len(mine) > 1 and not _is_ancestor(repo, base, head)):
                start = _selected_start(repo, mine, base, records, mixed[-1] if mixed else 0) if expected else 0
                if mixed and not start:
                    reason = _mixed_records_reason(repo, mine[mixed[-1]]["sha"], mine[-1]["sha"], f"{remote}/{target}", base, records)
                    return False, 0, True, reason
                mine = mine[start:]
            if rides:
                mine = [c for c in found if c["sha"] in rides or c in mine]
        if not mine:
            if records and _git(repo, "diff", "--quiet", head, base, "--", *records, env=LITERAL).returncode:
                return False, 0, True, f"{repo}: the upstream differs and no owned commit supplies these records."
            return True, 0, True, ""
        from synthesis import project
        problem = project.writer_conflict((p for c in mine for p in c["files"]), session, base, head, read)
        if problem:
            return False, 0, False, f"{repo}: {problem} Nothing pushed."
        alone = len(mine) == len(found) and (not base or _out(repo, "rev-list", "--count", f"{head}..{base}") == "0")
        if not alone and not base:
            return False, 0, True, (f"{repo}: {remote}/{target} does not exist yet, and {branch} holds commits that are not this "
                                    "session's; nothing pushed.")
        if alone:
            if records:
                problem = project.record_claim_problem(repo, records, session)
                if problem:
                    return False, 0, True, f"{problem} Nothing pushed."
            pushed = _git(repo, "push", "--quiet", remote, f"{head}:refs/heads/{target}")
            how, said, count = ("pushed", _out(repo, "rev-parse", head), len(mine)) if pushed.returncode == 0 else ("push failed", _said(pushed), 0)
        else:
            how, said, count = _integrate(repo, base, mine, remote, target, session=session, records=records, expected=head)
        if how in ("refused", "nothing"):
            return how == "nothing", 0, alone, said
        _git(repo, "fetch", "--quiet", remote)
        if how == "pushed" and _is_ancestor(repo, said, tracking):
            return True, count, alone, ""
        if _out(repo, "rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}") == base:
            return False, 0, alone, (f"{repo}: push to {remote}/{target} did not land ({said[:200]}); this session's commits are "
                                     "safe locally, and nothing was forced.")
    return False, 0, True, f"{repo}: {remote}/{target} kept moving while this session's work was published; nothing was forced. Run handoff again."


def _contained(repo, head: str, up: str) -> bool:
    """Whether `up` holds everything `head` does, by content: merging `head` into it changes nothing."""
    done = _git(repo, "merge-tree", "--write-tree", up, head)
    return done.returncode == 0 and done.stdout.split()[:1] == [_out(repo, "rev-parse", f"{up}^{{tree}}")]


def _blocking(repo, changed: set) -> list:
    """(path, what it is) for each uncommitted file, modified, staged, untracked or ignored, at a path the move from
    `head` to `up` writes or removes, in a folder above one, or below one (a file the move makes a folder of, or the
    reverse). git writes over an ignored file there without a word. A status git cannot read blocks everything."""
    folders = {path[:i] for path in changed for i, ch in enumerate(path) if ch == "/"}
    # A whole status reads every file of the checkout, so git is asked about these paths alone, and about a folder above one
    # only where something else is in its place (a staged file, a file, a link), or all it holds would be read. The whole is
    # read where that is no slower, and where git could miss a path: another repository is there, or its name is respelled.
    staged = _git(repo, "diff", "--cached", "--name-only", "-z", "--no-renames", "--ita-visible-in-index", "--ignore-submodules=none")
    held, at = set(staged.stdout.split("\0")), {f: os.path.join(str(repo), f) for f in folders}
    asked = [*sorted(changed), *(f for f in folders if f in held or os.path.islink(at[f]) or os.path.isfile(at[f]))]
    if (staged.returncode or len(asked) > ASKED or any(os.path.lexists(os.path.join(at[f], ".git")) for f in folders)
            or not all("\n" not in path and unicodedata.is_normalized("NFC", path) for path in asked)):
        asked = []
    done = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching", "--no-renames", "--", *asked, env=LITERAL)
    if done.returncode:
        return [(str(repo), f"its status could not be read: {_said(done)}")]
    found = []
    for row in (r for r in done.stdout.split("\0") if len(r) > 3):
        path, code = row[3:].rstrip("/"), row[:2]
        if path in changed or path in folders or any(path[:i] in changed for i, ch in enumerate(path) if ch == "/"):
            found.append((path, {"!!": "ignored", "??": "untracked"}.get(code, "staged" if code[0] != " " else "modified")))
    return found


def _tell(owner_id: str, sender: str, text: str) -> None:
    """A notice to the owner on the board, never the same one twice within TOLD_SECONDS."""
    mark = paths.board() / "told" / board._session_file(owner_id).stem / hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]
    if mark.exists() and time.time() - mark.stat().st_mtime < TOLD_SECONDS:
        return
    board.notify(owner_id, sender or "synthesis", text)
    paths.touch(mark)


def label(sid: str) -> str:
    """A session as the principal reads it: `id (project · harness)`."""
    seat = board.load(sid) if sid else None
    return f"{sid} ({seat.project or '-'} · {seat.harness or '?'})" if seat else sid


def reserved_setting(changed: set) -> str:
    """Git can move HEAD even if the sandbox refuses to write a project setting."""
    from synthesis.sandbox import PROJECT
    reserved = tuple("/" + p.casefold() for p in PROJECT)
    return next((p for p in sorted(changed) if ("/" + p.casefold()).endswith(reserved)), "")


def guarded_file(repo, changed: set) -> str:
    """The first of these paths that is a file a guard reads where it stands (H9), which waits for the principal's code
    whoever writes it: the retirement of a finished work copy moved a checkout past one that was held (2026-12-26)."""
    listed = paths.trusted_kept()
    try:
        listed.update(paths.trusted_files(paths.config()))
    except (OSError, ValueError):
        pass  # a config that cannot be read: what the hook last kept of it holds
    real, held = paths.real(repo), {paths.real(path) for path in listed}
    return next((path for path in sorted(changed) if os.path.join(real, path) in held), "")


def land(repo, target: str, name: str, where: str, session: str = "") -> tuple:
    """(at `target` now, one line): the checkout `where` at `repo` moves to `target` (named `name`) only when every commit
    it holds is there already by content: by a fast-forward, by moving the branch alone where both hold the same files,
    or else by `git reset --keep`. The old tip stays in the reflog. The move must spare all local work, including
    staging outside its paths. Otherwise it stays as it is, the line names what waits and whose it is, and each owner
    other than `session` is told once on the board."""
    head, up = (_out(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") for ref in ("HEAD", target))
    if not head or not up:
        return False, f"Not landed: {where} has no commit yet, or {name} is not fetched"
    if head == up:
        return True, f"{where[:1].upper()}{where[1:]} is already at {name} ({up[:12]})"
    branch = _out(repo, "symbolic-ref", "--quiet", "HEAD")
    if not branch:
        return False, f"Not landed: cannot verify the checked-out branch in {where}."
    begun = operation(repo)
    if begun:  # moving the checkout would end it for whoever began it (git refuses that only for a merge)
        return False, f"Not landed: {where} is in the middle of {begun} someone began; left as it is"
    forward = _is_ancestor(repo, head, up)
    kept = not forward and not _contained(repo, head, up)  # it holds work `up` does not
    listing = _git(repo, "diff", "--name-only", "-z", "--no-renames", head, up)
    if listing.returncode or (listing.stdout and not listing.stdout.endswith("\0")):
        return False, f"Not landed: could not verify changed paths in {where}: {_said(listing)}"
    changed = set(listing.stdout.split("\0")[:-1])
    blocked = _blocking(repo, changed) if changed else []
    if kept or blocked:
        state = (f"{'is ahead of' if _is_ancestor(repo, up, head) else 'diverged from'} {name}" if kept else
                 f"has uncommitted work where the {'fast-forward' if forward else 'move'} to {name} writes")
        held = (commits(repo, f"{up}..HEAD") or []) if kept else []
        return False, f"Not landed: {where} {state}; " + _waits(repo, where, name, kept, held, blocked, session, head, up)
    if changed:
        path = reserved_setting(changed)
        if path:
            return False, (f"Not landed: {name} changes reserved project settings at {path!r}. "
                           f"Review the change with the project owner. Left {where} at {head[:12]}.")
        path = guarded_file(repo, changed)
        if path:
            return False, (f"Not landed: {name} changes {path!r}, which a guard reads where it stands, so {where} moves on the "
                           f"principal's code alone. Left it at {head[:12]}. Prepare `git -C {repo} merge --ff-only {name}` and ask once.")
        real, root, files = paths.real(repo), paths.root_session(session), sorted(changed)
        try:
            for seat in board.sessions(strict=True):
                if seat.claims and not seat.stale and not board.mine(seat, session, root):
                    overlap = board.covered([board.split_claim(c) for c in seat.claims], real, files)
                    if overlap:
                        return False, f"Not landed: {label(seat.session)} holds {overlap[0]} where {name} would write."
        except (OSError, ValueError) as exc:
            return False, f"Not landed: could not verify claims for {where}: {exc}"
    if _out(repo, "symbolic-ref", "--quiet", "HEAD") != branch or _out(repo, "rev-parse", "--verify", "HEAD") != head:
        return False, f"Not landed: {where} changed during inspection."
    # Copies published from a clean checkout (2026-12-21) hold the upstream's files under other ids: no file or index
    # entry changes, so staged work stays, and `update-ref` moves the branch only from `head`, past no newer commit.
    tree = _out(repo, "rev-parse", f"{head}^{{tree}}")
    same = not forward and bool(tree) and tree == _out(repo, "rev-parse", f"{up}^{{tree}}")
    if not forward and not same:  # reset --keep replaces the index even for paths unchanged between these commits
        staged = _git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z", "--ita-visible-in-index",
                      "--ignore-submodules=none", head, "--")
        if staged.returncode or (staged.stdout and not staged.stdout.endswith("\0")):
            return False, f"Not landed: could not verify the index in {where}: {_said(staged)}"
        if staged.stdout:
            files = [(path, "staged") for path in staged.stdout[:-1].split("\0")]
            reason = _waits(repo, where, name, False, [], files, session, head, up)
            return False, f"Not landed: moving {where} to {name} would reset staged work. {reason}"
    moved = (_git(repo, "merge", "--ff-only", "--no-overwrite-ignore", "--quiet", up) if forward else
             _git(repo, "update-ref", "-m", f"synthesis: landed on {name}", branch, up, head) if same else
             _git(repo, "reset", "--quiet", "--keep", up))
    if moved.returncode or _out(repo, "rev-parse", "HEAD") != up:
        return False, f"Not landed: the {'fast-forward' if forward else 'move'} of {where} to {name} failed: {_said(moved)}"
    return True, (f"Landed: {where} fast-forwarded {head[:12]}..{up[:12]} to {name}" if forward else
                  f"Landed: {where} moved from {head[:12]} to {name} ({up[:12]}), which holds every commit it held")


def _waits(repo, where: str, name: str, kept: bool, held: list, blocked: list, session: str, head: str, up: str) -> str:
    """What keeps the checkout where it is, each piece under its owner, and each owner told. A commit whose change is
    on `name` already (a copy published from a clean checkout) is not named; when none is left to name, the commits
    git cannot match are counted, merges among them."""
    upstream = {line[2:] for line in _out(repo, "cherry", up, head).splitlines() if line.startswith("- ")}
    waiting = [c for c in held if not c["merge"] and c["sha"] not in upstream]
    recorded, by = _recorded(), {}
    for c in waiting:
        by.setdefault(recorded.get(c["sha"]) or owner(repo, c["files"]), ([], []))[0].append(c)
    for path, what in blocked:
        by.setdefault(owner(repo, [path]), ([], []))[1].append((path, what))
    parts = [f"{len(held) or 'its'} commit(s) not on {name}, whose changes it does not all hold"] if kept and not waiting else []
    for sid, (mine, files) in by.items():
        said = "; ".join(x for x in (
            f"{len(mine)} commit(s) not on {name} (" + ", ".join(f"{c['sha'][:12]} {c['subject']}" for c in mine[:5]) + ")" if mine else "",
            "uncommitted " + ", ".join(f"{p} ({w})" for p, w in files[:8]) + (f" and {len(files) - 8} more" if len(files) > 8 else "")
            if files else "") if x)
        parts.append(f"{said}, {'of ' + label(sid) if sid else 'under no recorded claim'}")
        if sid and sid != session:
            _tell(sid, session, f"Your work keeps {where} from landing {name}, which holds newer work: {said}. Nothing of it was "
                  "moved, stashed or committed. Publish completed work with `synthesis handoff`, which integrates from a clean "
                  "checkout of the remote, and keep work in progress in a worktree of your own (`synthesis worktree create "
                  f"<repo> <path> <branch> --from {name}`).")
    told = [s for s in by if s and s != session]
    return " | ".join(parts) + ". Left as it is" + (f"; told {', '.join(told)}." if told else ".")
