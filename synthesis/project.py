"""Project continuity (R1): find a project, brief a session on it, resume it, hand it off.

Resume reads local files and local git only; it never fetches. Handoff commits
only the paths this session changed inside its own claims, runs every hook,
publishes only this session's own commits (from a clean checkout of the upstream
when the branch holds anyone else's or fell behind: integrate.py), pushes only
as a fast-forward, and reads its result back from git.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from synthesis import board, gitrun, paths

BRIEF_LIMIT = 6000
STATE_BLOCK = re.compile(r"<!-- synthesis-current-state:start -->(.*?)<!-- synthesis-current-state:end -->", re.S)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
PLAN_LINE = re.compile(r"^[ \t]*(?:\*\*)?(?:Controlling plan|Plan):(?:\*\*)?[ \t]*(.*)$", re.M | re.I)
LINK = re.compile(r"\[[^\]\n]*\]\(<?([^()<>\n]+?)>?\)")
CHECKLIST = re.compile(r"^(?:[-*]|\d+\.)\s+\[([ xX])\]\s+")
SESSION_HEADING = re.compile(r"^#{2,3}\s+(\d{4}-\d{2}-\d{2})", re.M)
LITERAL = {"GIT_LITERAL_PATHSPECS": "1", "GIT_OPTIONAL_LOCKS": "0"}


def roots() -> list[Path]:
    configured = paths.config().get("knowledge_roots")
    if configured:
        return [Path(os.path.expanduser(r)) for r in configured]
    workspaces = Path.home() / "workspaces"
    return sorted(workspaces.glob("*/ai-knowledge-*")) if workspaces.is_dir() else []


def locate(project_id: str) -> list[Path]:
    """Every project folder with this exact id, or the folder itself when given its absolute path."""
    given = Path(os.path.expanduser(project_id))
    if given.is_absolute():
        return [given] if (given / "CONTEXT.md").is_file() else []
    return [r / "projects" / project_id for r in roots() if project_id and (r / "projects" / project_id).is_dir()]


def find(project_id: str) -> Path | None:
    matches = locate(project_id)
    return matches[0] if len(matches) == 1 else None


def _visible(text: str) -> str:
    """The text without fenced code blocks: an example is never a declaration."""
    kept, fence = [], None
    for line in text.splitlines():
        marker = FENCE.match(line)
        if fence:
            fence = None if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence) else fence
        elif marker:
            fence = marker.group(1)
        else:
            kept.append(line)
    return "\n".join(kept)


def field(text: str, name: str) -> str:
    match = re.search(rf"^\*\*{re.escape(name)}:\*\*[ \t]*(.+)$", _visible(text), re.M)
    return match.group(1).strip() if match else ""


def plan(project_dir: Path, text: str) -> tuple[str | None, str]:
    """(plan path, one line) from the one `Plan:` field (`Controlling plan:` is the same field). `none` means
    no plan; links elsewhere never count; two declarations are reported as ambiguous, never chosen between."""
    declared = [d.strip() for d in PLAN_LINE.findall(_visible(text))]
    if not declared:
        return None, "Plan: none declared"
    if len(declared) > 1:
        return None, f"Plan: ambiguous, {len(declared)} declarations ({' | '.join(declared)}); the record must name one"
    value = declared[0]
    if value.lower().strip("*_ .") in ("", "none", "no active plan"):
        return None, "Plan: none"
    link = LINK.search(value)
    target = (link.group(1) if link else value).strip("` ")
    found = (project_dir / target).is_file() or (project_dir.parent.parent / target).is_file()
    return target, f"Plan: {target}" + ("" if found else " (file not found)")


def next_actions(context: str, limit: int = 5) -> list[str]:
    """Pending `## What's Next` checklist items with their continuation lines, else a `**Next:**` field's items."""
    text = _visible(context)
    match = re.search(r"^## What's Next[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if match:
        items: list[tuple[bool, list[str]]] = []
        for line in (l.strip() for l in match.group(1).splitlines()):
            item = CHECKLIST.match(line)
            if item:
                items.append((item.group(1).lower() == "x", [line]))
            elif items and line:
                items[-1][1].append(line)
        return [" ".join(parts) for done, parts in items if not done][:limit]
    match = re.search(r"^\*\*Next(?: actions?)?:\*\*[ \t]*(.*)$((?:\n[ \t]*[-*][ \t].*)*)", text, re.M)
    if not match:
        return []
    found = [match.group(1).strip()] if match.group(1).strip() else []
    for line in match.group(2).split("\n")[1:]:
        line = line.strip()[1:].strip()
        if not re.match(r"\[[xX]\]", line):
            found.append(re.sub(r"^\[ \]\s*", "", line))
    return found[:limit]


def newest_session(project_dir: Path) -> tuple[str, str] | None:
    """(date, file) of the newest dated entry heading in sessions/. A date inside an entry's
    body and the generated sessions/INDEX.md never count."""
    found = [(d, log.name) for log in sorted((project_dir / "sessions").glob("*.md")) if log.name != "INDEX.md"
             for d in SESSION_HEADING.findall(log.read_text(encoding="utf-8", errors="replace"))]
    return max(found) if found else None


def writer_id(session_id: str) -> str:
    """A coordination key, never a credential. A roaming chat still has two independent working copies."""
    import hashlib
    from synthesis import rituals
    root = getattr(board.load(session_id), "root", "") or session_id
    machine = rituals._machine() or rituals.host()
    return hashlib.sha256(f"{machine}\0{root}".encode()).hexdigest()[:24]


def contribution(session_id: str) -> str:
    return f"resources/artifacts/contributions/{writer_id(session_id)}.md"


def _writer(text: str) -> str:
    if "record writer" not in text.lower():
        return ""
    rows = re.findall(r"^[ \t]*(?:\*\*)?record writer\b.*$", _visible(text), re.I | re.M)
    if not rows:
        return ""
    valid = re.fullmatch(r"\*\*Record writer:\*\*[ \t]+([a-f0-9]{24}|released)[ \t]*", rows[0])
    return valid[1] if len(rows) == 1 and valid else "invalid"


def _role(text: str, session_id: str) -> str:
    owner = _writer(text)
    if owner in ("", "released"):
        return ""
    if owner == "invalid":
        return "Invalid or duplicate Record writer field. Stop and reconcile the project checkpoint."
    if not session_id:
        return "This project has a record writer. Resume in a bound session to check your role."
    if owner == writer_id(session_id):
        return "Record writer on this machine. Reconcile contributions before publishing shared records."
    return f"Contributor. Keep shared records with their writer. Claim only your contribution at {contribution(session_id)}."


def _restricted(owner: str, names: set[str], session_id: str) -> str:
    if owner in ("", "released"):
        return ""
    if owner == "invalid":
        return "Invalid or duplicate Record writer field."
    if not session_id:
        return "A record writer is assigned. Commit from the session that owns the records or its contribution."
    note = contribution(session_id)
    if owner != Path(note).stem:
        return "" if names == {note} else f"Another session writes these records. Use your contribution at {note}."
    folder = Path(note).parent.as_posix()
    if any(n != note and (n == folder or n.startswith(folder + "/")) for n in names):
        return "Keep the other session's contribution intact. Record the result in the shared checkpoint."
    return ""


def check_claims(claims: list[str], session_id: str) -> None:
    """Local advice at claim time. Publication also checks the fresh upstream, including after a race."""
    projects = {}
    for name in claims:
        path = Path(name.removesuffix("/**"))
        for folder in (path, *path.parents):
            if folder.parent.name == "projects":
                projects.setdefault(folder, set()).add(str(path.relative_to(folder)))
    for folder, names in projects.items():
        context = folder / "CONTEXT.md"
        try:
            if context.is_symlink():
                raise board.ClaimConflict(f"{context}: cannot verify writer through a link.")
            if context.is_file():
                why = _restricted(_writer(context.read_text(encoding="utf-8")), names, session_id)
                if why:
                    raise board.ClaimConflict(f"{folder}: {why}")
        except (OSError, UnicodeError) as exc:
            raise board.ClaimConflict(f"Cannot check the writer of {folder}: {exc}") from exc


def _writer_at(read, revision, context: str) -> str:
    """Read one immutable blob. None means the commit's actual index, including git commit --only."""
    if revision == "":
        return ""
    source = ["ls-files", "-z", "--stage"] if revision is None else ["ls-tree", "-z", revision]
    row = read(["--literal-pathspecs", *source, "--", context])
    if row == "":
        return ""
    if not row or row.count("\0") != 1 or not row.startswith("100") or not row.endswith("\t" + context + "\0"):
        return "invalid"
    oid = row.split("\t", 1)[0].split()[1 if revision is None else 2]
    blob = read(["cat-file", "blob", oid])
    return "invalid" if blob is None else _writer(blob)


def writer_conflict(changed, session_id: str, base: str, head: str | None, read) -> str:
    projects = {}
    for path in changed:
        parts = path.split("/", 2)
        if len(parts) == 3 and parts[0] == "projects":
            projects.setdefault(parts[1], set()).add(parts[2])
    for name, files in projects.items():
        context = f"projects/{name}/CONTEXT.md"
        current = _writer_at(read, base, context)
        if "CONTEXT.md" in files:
            proposed = _writer_at(read, head, context)
            if proposed == "invalid" or (current and current != "released" and not proposed):
                return f"{name}: keep one valid Record writer field. Only the writer can explicitly mark it released."
            if current in ("", "released") and proposed not in ("", "released"):
                if not session_id or proposed != writer_id(session_id):
                    return f"{name}: the first writer must publish its own key."
                current = proposed
        why = _restricted(current, files, session_id)
        if why:
            return f"{name}: {why}"
    return ""


def brief(project_dir: Path, session_id: str = "") -> str:
    """What a session must have in context to continue: the finish line it is held to, the directive, then current state."""
    from synthesis import finish
    first, parts = finish.brief(project_dir, session_id), []
    directive = project_dir / "PRIME-DIRECTIVE.md"
    if directive.is_file():
        parts.append(directive.read_text(encoding="utf-8").strip())
    context = project_dir / "CONTEXT.md"
    if context.is_file():
        text = context.read_text(encoding="utf-8")
        role = _role(text, session_id)
        if role:
            parts.insert(0, role)
        block = STATE_BLOCK.search(text)
        parts.append("Current state (CONTEXT.md):\n" + (block.group(1).strip() if block else "\n".join(text.splitlines()[:60])))
        parts.append(plan(project_dir, text)[1])
    text = f"Active project: {project_dir.name} ({project_dir})\n\n" + "\n\n".join([first] * bool(first) + parts)
    return text if len(text) <= BRIEF_LIMIT else text[: BRIEF_LIMIT - 40] + "\n[... read the files for the rest]"


def check(project_dir: Path, *, max_context_lines: int = 150) -> list[str]:
    problems = []
    context = project_dir / "CONTEXT.md"
    if not context.is_file():
        problems.append("CONTEXT.md is missing")
    elif len(context.read_text(encoding="utf-8").splitlines()) > max_context_lines:
        problems.append(f"CONTEXT.md is over {max_context_lines} lines; move history to sessions/ or REFERENCE.md")
    return problems


def _git(repo: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def _out(repo: Path, *args: str) -> str:
    result = _git(repo, *args, env=LITERAL)
    return result.stdout.strip() if result.returncode == 0 else ""


def record_freshness(project_dir: Path) -> tuple[bool, str]:
    """Upstream commits touching the project that are absent locally, against the last fetch only:
    a checkout another machine left behind reports a stale phase, status and plan with full confidence."""
    return _record_state(project_dir)[:2]


def _project_trees(folder: Path, revs: list[str], rel: str) -> list[str]:
    """One tree ID per revision, preserving positions where the project is absent."""
    query = "".join(f"{rev}:{rel}\n" for rev in revs)
    result = gitrun.run(str(folder), "cat-file", "--batch-check=%(objectname)", given=query, text=True, timeout=60)
    ids = result.stdout.splitlines()
    if result.returncode or len(ids) != len(revs):
        raise RuntimeError("Git could not read all project trees")
    return ["" if entry.endswith(" missing") else entry for entry in ids]


def _prior_snapshot(folder: Path, tip: str, tree: str) -> str:
    """A squashed publication can match an earlier local checkpoint, including its file modes."""
    if not _out(folder, "rev-list", "-1", f"HEAD..{tip}", "--", "."):
        return ""
    local = _out(folder, "rev-list", "--first-parent", f"{tip}..HEAD", "--", ".").splitlines()
    ids = _project_trees(folder, local, "./") if local else []
    return local[ids.index(tree)] if tree in ids else ""


def _record_state(project_dir: Path) -> tuple[bool, str, str]:
    """Freshness, explanation and the fetched revision whose project tree we found locally."""
    inside = _git(project_dir, "rev-parse", "--show-toplevel")
    if inside.returncode != 0:
        return False, inside.stderr.strip() or "not inside a git repository", ""
    upstream = _out(project_dir, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if not upstream:
        return True, "no fetched upstream; freshness not comparable", ""
    tip = _out(project_dir, "rev-parse", "--verify", "@{upstream}^{commit}")
    # A handoff can publish many commits as one. Compare this directory, including file modes, before patch IDs.
    trees = _out(project_dir, "rev-parse", "HEAD:./", f"{tip}:./").splitlines() if tip else []
    if len(trees) == 2 and trees[0] == trees[1]:
        return True, f"record current with fetched {upstream}", tip
    if len(trees) == 2 and (match := _prior_snapshot(project_dir, tip, trees[1])):
        # A remote revert and a local edit can look identical. Report the difference without choosing a winner.
        paths = _out(project_dir, "diff", "--no-ext-diff", "--no-renames", "--name-only", "--relative",
                     tip, "HEAD", "--", ".").splitlines()
        if paths:
            detail = (f"CONFLICT: fetched {upstream} matches local snapshot {match[:12]}. "
                      f"Compare {len(paths)} differing path(s) before combining records: " + ", ".join(paths[:10]))
            return False, detail, tip
    # by content: a commit here whose copy a handoff published from a clean checkout (R15) is no commit behind or ahead
    behind = _git(project_dir, "rev-list", "--count", "--cherry-pick", "--left-only", f"{tip or upstream}...HEAD", "--", ".")
    if behind.returncode != 0:
        return False, behind.stderr.strip() or "freshness comparison failed", ""
    count = int(behind.stdout.strip() or "0")
    if not count:
        return True, f"record current with fetched {upstream}", ""
    return False, f"project record is {count} commit(s) behind fetched {upstream}; compare the records before trusting them", ""


def _changed(repo: Path, specs: list[str]) -> list[tuple[str, str]]:
    """(status, path) for every changed or untracked file under the pathspecs, one file per entry."""
    if not specs:
        return []
    result = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames", "--", *specs, env=LITERAL)
    if result.returncode != 0:
        raise RuntimeError(f"git status failed in {repo}: {result.stderr.strip()}")
    return [(r[:2], r[3:]) for r in result.stdout.split("\0") if len(r) > 3]


def _copies(repo: Path, rel: str, dirty_here: bool, published: str) -> list[str]:
    """Other local copies of the records: other worktrees' uncommitted edits and local branches
    whose committed records are newer than, or diverged from, this checkout. Ancestry, never dates."""
    notes, here = [], os.path.realpath(repo)
    worktrees, entry = {}, {}
    for line in _out(repo, "worktree", "list", "--porcelain").splitlines() + [""]:
        if line:
            key, _, value = line.partition(" ")
            entry[key] = value
            continue
        path = entry.get("worktree", "")
        if path and os.path.realpath(path) != here and os.path.isdir(path):
            worktrees[entry.get("branch", "")[len("refs/heads/"):]] = path
            try:
                dirty = len(_changed(Path(path), [rel]))
            except RuntimeError as exc:
                notes.append(f"worktree {path} could not be read: {exc}")
                dirty = 0
            if dirty and dirty_here:
                notes.append(f"CONFLICT: worktree {path} and this checkout both have uncommitted changes "
                             "to these records; reconcile by hand before writing either")
            elif dirty:
                notes.append(f"worktree {path} has {dirty} uncommitted change(s) to these records")
        entry = {}
    current = _out(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    # A branch already merged into the matching snapshot has no unpublished commits. Its working edits still count above.
    covered = [f"--no-merged={published}"] if published else []
    refs = _git(repo, "for-each-ref", "--format=%(refname:short)", *covered, "refs/heads", env=LITERAL)
    if refs.returncode:
        return notes + ["Could not check local branches for other copies of these records."]
    branches = [b for b in refs.stdout.splitlines() if b != current]
    head_tree, *trees = _project_trees(repo, ["HEAD", *branches], rel)
    for name, tree in zip(branches, trees):
        if not tree or tree == head_tree or _git(repo, "merge-base", "--is-ancestor", name, "HEAD").returncode == 0:
            continue
        base = _out(repo, "merge-base", "HEAD", name)
        at_base = _out(repo, "rev-parse", "--verify", "--quiet", f"{base}:{rel}") if base else ""
        if at_base == tree:
            continue  # the branch never changed the records since it split; this checkout's copy is newer
        where = f"branch {name}" + (f" (worktree {worktrees[name]})" if name in worktrees else "")
        commits = _out(repo, "rev-list", "--count", f"{base}..{name}" if base else name, "--", rel)
        if base and at_base != head_tree:
            notes.append(f"CONFLICT: {where} and this checkout both changed these records since they split "
                         f"({commits} commit(s) there); reconcile by hand, never by which is newer by date")
        else:
            last = _out(repo, "log", "-1", "--format=%ad %s", "--date=short", name, "--", rel)
            notes.append(f"newer copy on {where}: {commits} commit(s) not in this checkout, last {last}")
    return notes


def _fetched_checkpoint(repo: Path, rel: str, upstream: str, tip: str, session_id: str) -> str:
    """Preview this project's saved state from one fetched commit without moving the shared checkout."""
    label = f"Fetched checkpoint {upstream} @ {tip[:12]}"
    missing = f"{label} | CONTEXT.md preview unavailable"
    entry = _out(repo, "ls-tree", "-l", "-z", tip, "--", f"{rel}/CONTEXT.md").partition("\t")[0].split()
    if len(entry) != 4 or entry[0] not in ("100644", "100755") or entry[1] != "blob":
        return missing
    if not entry[3].isdigit() or int(entry[3]) > 1024 * 1024:
        return missing
    try:
        text = _out(repo, "cat-file", "blob", entry[2])
    except UnicodeError:
        return missing
    block = STATE_BLOCK.search(text)
    state = block.group(1) if block else "\n".join(text.splitlines()[:60])
    fields = []
    for key in ("Last session", "Phase", "Latest checkpoint"):
        value = field(state, key)
        if value:
            fields.append(f"{key} {value[:197] + '...' if len(value) > 200 else value}")
    preview = " | ".join([label, *fields]) if fields else missing
    role = _role(text, session_id)
    return preview + (f"\n  Fetched role: {role}" if role else "")


def _upstream(repo: Path, rel: str, dirty: list[tuple[str, str]], detail: str, session_id: str, *, show_checkpoint: bool) -> list[str]:
    """This checkout against its already-fetched upstream, for this project's records only."""
    upstream = _out(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    tip = _out(repo, "rev-parse", "--verify", f"{upstream}^{{commit}}") if upstream else ""
    if not tip:
        return [detail]
    behind = _out(repo, "log", "--format=%h %ad %s", "--date=short", "--cherry-pick", "--left-only", f"{tip}...HEAD",
                  "--", rel).splitlines()
    if not behind:
        return [detail]
    notes = [f"This checkout is {len(behind)} commit(s) behind its fetched {upstream} for these records "
             "(as of the last fetch):"] + [f"  {line}" for line in behind[:10]]
    if show_checkpoint:
        notes.append(_fetched_checkpoint(repo, rel, upstream, tip, session_id))
    ahead = _out(repo, "rev-list", "--count", "--cherry-pick", "--right-only", f"{tip}...HEAD", "--", rel)
    if ahead not in ("", "0"):
        notes.append(f"CONFLICT: this checkout also has {ahead} unpushed commit(s) to these records; reconcile by hand.")
    elif dirty:
        notes.append("Uncommitted changes here; do not pull over them: " + ", ".join(p for _, p in dirty[:10]))
    else:
        notes.append(f"Land it before working: synthesis worktree land {repo} (it moves the checkout only where no "
                     "uncommitted work lies, and names what waits)")
    return notes


def _backlog(project_dir: Path, context: str) -> str:
    """Explicit resume only. The latency-sensitive startup hook reads the compact project brief."""
    from synthesis.autopilot import candidate

    path = project_dir / "BACKLOG.md"
    if path.is_symlink():
        return "Backlog unread: check the linked file before selecting work."
    declared = not path.exists()
    if declared:
        target, _ = plan(project_dir, context)
        if not target or not target.endswith(".md") or Path(target).is_absolute() or ".." in Path(target).parts:
            return ""
        path = project_dir / target
        if path.is_symlink() or path.resolve().parent != project_dir.resolve().joinpath(Path(target).parent):
            return ""
    if not path.is_file():
        return ""
    result = candidate(path)
    if "error" in result:
        return "Backlog unread: " + result["error"]
    if not result["open"] or (declared and result["open"] == result["unclassified"]):
        return ""

    def count(group):
        return sum(map(len, result[group].values()))

    priority = [f"{kind} {', '.join(result[kind])}" for kind in ("critical", "unblocks") if result[kind]]
    return (f"Backlog: {result['open']} open. Review the whole list before a build. "
            f"Ready together: {count('ready')} across {len(result['ready'])} groups, {count('field')} field, "
            f"{count('separate')} separate, {count('wait')} waiting, {result['unclassified']} unclassified. "
            f"Build planning: {result['decision']}. " + " ".join(priority)[:180]).strip()


class Unbound(Exception):
    """A brief that was read for a session the board could not record as working the project, and what the board still
    has (2026-12-21: in a DeepSeek chat's shell, whose sandbox keeps the synthesis home read-only, resume ended in a
    traceback and the brief was lost)."""

    def __init__(self, brief: str, was: str, why: OSError):
        super().__init__(str(why))
        self.brief, self.was, self.why = brief, was, why


def resume(name: str, session_id: str = "", *, switch: bool = False, refresh: bool = False) -> str:
    """The text a session needs to pick up a project, or the question it must ask first. Unbound where the brief was read
    and the board refused the binding."""
    me = board.load(session_id) if session_id else None
    found = locate(name)
    if not found:
        known = roots()
        where = (", ".join(str(r) for r in known) if len(known) < 4 else f"{len(known)} knowledge roots") or "no knowledge root"
        return (f"No project with the id {name!r} in {where}. Start a new project named {name!r}? "
                "Nothing similar was picked: give the exact id to resume an existing project.")
    if len(found) > 1:
        return f"{name!r} exists in {len(found)} places; resume one by its path:\n" + "\n".join(f"  {p}" for p in found)
    project_dir = found[0]
    pid = project_dir.name
    if me and me.project and me.project != pid and not switch:
        return (f"This session is working project {me.project}; you asked to resume {pid}. Switch this session "
                f"to {pid}, or stay on {me.project}? Nothing was switched (after a yes: synthesis resume {pid} --switch).")
    text = (project_dir / "CONTEXT.md").read_text(encoding="utf-8") if (project_dir / "CONTEXT.md").is_file() else ""
    backlog = _backlog(project_dir, text)
    if me and me.project == pid and not (switch or refresh):
        peers = [f"- {w}" for w in _peers(pid, project_dir, session_id) + carried_note(pid, project_dir)]
        if backlog:
            peers.append(backlog)
        if role := _role(text, session_id):
            peers.insert(0, f"- {role}")
        return "\n".join([f"Already working {pid} in this session; continuing without reloading."] + ["", "Before working:"] * bool(peers) + peers)
    newest = newest_session(project_dir)
    lines = [brief(project_dir, session_id), "",
             " | ".join(f"{k}: {field(text, k) or 'not stated'}" for k in ("Phase", "Status", "Last session"))
             + (f" | newest session entry: {newest[0]} in sessions/{newest[1]}" if newest else " | no dated session entry")]
    if backlog:
        lines.append(backlog)
    lines += [f"Next: {a}" for a in next_actions(text, 3)] or ["Next: none listed in CONTEXT.md"]
    warnings = []
    top = _out(project_dir, "rev-parse", "--show-toplevel")
    if not top:
        warnings.append("not in a git repository, so newer copies elsewhere cannot be checked")
    else:
        repo = Path(top)
        rel = os.path.relpath(os.path.realpath(project_dir), os.path.realpath(repo))
        try:
            dirty = _changed(repo, [rel])
            fresh, detail, published = _record_state(project_dir)
            if not fresh and not published:
                warnings += _upstream(repo, rel, dirty, detail, session_id, show_checkpoint=refresh)
            elif not fresh:
                warnings.append(detail)
                if refresh:
                    upstream = _out(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
                    warnings.append(_fetched_checkpoint(repo, rel, upstream, published, session_id))
            elif not detail.startswith("record current"):
                warnings.append("No fetched upstream to compare with, so other machines' changes are unknown here; resuming from local files.")
            if dirty and (fresh or published):
                warnings.append("Local changes to these records: " + ", ".join(p for _, p in dirty[:10]))
            warnings += _copies(repo, rel, bool(dirty), published)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            warnings.append(f"could not compare these records with other copies: {exc}")
    warnings += _peers(pid, project_dir, session_id) + carried_note(pid, project_dir)
    if warnings:
        lines += ["", "Before working:"] + [f"- {w}" if not w.startswith("  ") else w for w in warnings]
    lines += _recent_conversation(pid, session_id)
    if session_id and not (refresh and me and me.project == pid and me.briefed == pid):
        try:
            board.touch(session_id, project=pid, harness=paths.harness(), briefed=pid)  # the brief is in this text
        except OSError as exc:
            raise Unbound("\n".join(lines), me.project if me else "", exc) from exc
    return "\n".join(lines)


def _peers(pid: str, project_dir: Path, session_id: str) -> list[str]:
    """Each other live seat that works this project; a seat in a live wait is named for the wait's whole bound, quiet
    or not, and marked as `who` marks it."""
    from synthesis import wait
    found = []
    for other in board.sessions():
        if other.session != session_id and other.reachable and (
                other.project == pid or any(board.overlaps(c, str(project_dir) + "/**") for c in other.claims)):
            until = max((w["until"] for w in wait.live(other.session)), default=0)
            found.append(f"Live session {other.session} ({other.harness or '?'}, project {other.project or '-'}: "
                         f"{other.goal or 'no goal'}) works here{time.strftime(', waiting until %H:%M', time.localtime(until)) * bool(until)}; "
                         f"one session owns CONTEXT.md, so read only where it holds claims and coordinate with synthesis msg {other.short}.")
    return found


def _recent_conversation(pid: str, session_id: str) -> list[str]:
    """The project's last prompts and replies in any harness on this Mac, so work moved between harnesses carries
    the conversation as well as the records (R1.3). Transcripts changed in the last two days are exported first."""
    from synthesis import sessions
    try:  # an archive this session cannot write (a sandbox) or that is busy (a rebuild) is read as it is, plus newer
        behind = any("not exported" in line for line in sessions.export(2, wait=False))
        turns = [r for r in sessions.recent(pid, turns=8, live=behind) if r.get("session") != session_id]
    except (OSError, ValueError) as exc:
        return ["", f"Recent conversation: not read ({exc})."]
    if not turns:
        return []
    known = sessions.catalog()
    return ["", "Recent conversation in this project (any harness; `synthesis sessions show <session>` has all of it):"] + [
        f"  [{r.get('harness')} {sessions.short(str(r.get('session')), known)}] {sessions.render(r, 400)}" for r in turns]


def _carried_match(repo: Path, tip: str, carried: dict) -> bool:
    """Compare the entire inbox batch at the named commit, including file type and exact bytes."""
    from synthesis import sessions
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", tip):
        return False
    algorithm = "sha1" if len(tip) == 40 else "sha256"
    result = _git(repo, "ls-tree", "-z", tip, "--", *carried, env=LITERAL)
    expected = {f"100644 blob {sessions._archive_blob(data, algorithm)}\t{path}" for path, data in carried.items()}
    return not result.returncode and result.stdout.endswith("\0") and set(result.stdout[:-1].split("\0")) == expected


def _handoff_repo(repo: Path, files: list[str], message: str, session, *, records=(), carried=None) -> tuple[bool, list[str]]:
    """One repository: the session's changed files in it committed (a checkpoint, every hook running), its own commits
    published (from a clean checkout of the upstream when the branch holds anyone else's or has fallen behind: R15),
    then the checkout landed on the upstream where nothing of anyone's would be touched; what waits is said."""
    from synthesis import integrate
    why = integrate.stopped(repo)
    if why:
        return False, [why]
    branch = _out(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    remote, merge = _out(repo, "config", f"branch.{branch}.remote"), _out(repo, "config", f"branch.{branch}.merge")
    if records and (not remote or remote == "." or not merge.startswith("refs/heads/")):
        return False, [f"{repo}: no upstream for this checkpoint; nothing committed."]
    if records and integrate.operation(repo):
        return False, [f"{repo}: a Git operation is in progress; nothing committed."]
    if carried and None in carried.values():
        return False, [f"{repo}: an inbox file could not be verified. Inspect it before retrying. Nothing committed."]
    done = ""
    if files:
        sha, why = integrate.checkpoint(repo, files, message, session.session)
        if why:
            return False, [why]
        done = f"{repo}: committed {len(files)} file(s) at {sha[:12]}"
    if not remote or remote == "." or not merge.startswith("refs/heads/"):
        return False, [done] * bool(done) + [f"{repo}: branch {branch} has no upstream, so nothing was pushed and no other machine can see it."]
    target = merge[len("refs/heads/"):]
    expected = _out(repo, "rev-parse", "--verify", "HEAD") if records or carried else ""
    if carried and not _carried_match(repo, expected, carried):
        return False, [done] * bool(done) + [f"{repo}: incomplete or changed inbox in the checkpoint. Nothing pushed."]
    ok, count, alone, why = integrate.publish(repo, branch, remote, target, session.session, session.claims,
                                              records=records, expected=expected)
    if not ok:
        return False, [done] * bool(done) + [why]
    if not count:
        line = done or f"{repo}: nothing changed in this session's claims; nothing of its waits for {remote}/{target}"
    elif alone:
        line = (f"{done} and pushed to {remote}/{target}" + f" with {count - 1} earlier commit(s)" * (count > 1) if done
                else f"{repo}: pushed {count} earlier commit(s) to {remote}/{target}")
    else:
        line = (f"{done} and" if done else f"{repo}:") + (f" published {count} commit(s) of this session from a clean checkout "
                                                          f"of {remote}/{target}, on top of what others pushed")
    if records or carried:
        observed = _out(repo, "ls-remote", "--exit-code", remote, merge).split()
        if len(observed) != 2 or observed[1] != merge:
            return False, [line, "The remote did not verify its branch. Read it back before retrying."]
        tip = observed[0]
        if carried and not _carried_match(repo, tip, carried):
            return False, [line, f"{remote}/{target}: could not verify the inbox at readback. The messages stay pending."]
    if records:
        if _git(repo, "diff", "--quiet", expected, tip, "--", *records, env=LITERAL).returncode or _changed(repo, list(records)):
            return False, [line, "The selected records differ at readback. Check the remote and working copy before retrying."]
        line = f"Published {len(records)} project record(s) at {remote}/{target} {tip}."
    # Records land too (2026-12-21): published from a clean checkout and never landed, each left a parallel commit here.
    try:  # the work is published and read back by now: a landing that fails is said under it, never in its place
        said = integrate.land(repo, f"refs/remotes/{remote}/{target}", f"{remote}/{target}", f"the checkout {repo}", session.session)[1]
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        said = f"Not landed: {exc}"
    return True, [line] + [said] * (not said.startswith("The checkout"))  # "already at" needs no line


def record_claim_problem(repo: Path, records, session_id: str) -> str:
    """Check the whole selection against one fresh board before saving and again before each push."""
    try:
        seats = board.sessions(strict=True)
        current = board.load(session_id)
        if not current or current.session != session_id or not current.reachable or Path(current.project).name != current.project:
            return "Cannot verify this session's project claims."
        if not any(s.session == session_id and s.project == current.project and s.claims == current.claims for s in seats):
            return "Cannot confirm this session's current claims in the board listing."
        folder = find(current.project)
        if not folder:
            return "Cannot verify claims without the bound project."
        directory = folder.resolve()
        selected = {}
        for name in records:
            path = Path(repo) / name
            if path.resolve() != path or directory not in path.parents:
                return "Cannot verify claims outside the current project."
            selected[name] = str(path.relative_to(directory))
        real, root = paths.real(repo), paths.root_session(session_id)
        own = set(board.covered([board.split_claim(c) for c in current.claims], real, records))
        held = set()
        for seat in seats:
            if seat.claims and not seat.stale and not board.mine(seat, session_id, root):
                held.update(board.covered([board.split_claim(c) for c in seat.claims], real, records))
        return "\n".join(f"Another session holds the claim on {name!r}." if path in held else
                         f"This session needs the active claim on {name!r}."
                         for path, name in selected.items() if path in held or path not in own)
    except (OSError, ValueError, TypeError) as exc:
        return f"Cannot verify project claims: {exc}"


def publish_records(session_id: str, names: list[str], message: str) -> tuple[bool, list[str]]:
    """Publish literal files of the bound project, from any workspace, keeping the chat, claims and inbox in place."""
    from synthesis import checkout
    session = board.load(session_id)
    project_dir = find(session.project) if session and session.reachable and session.project and Path(session.project).name == session.project else None
    if not project_dir or not names:
        return False, ["A checkpoint needs one bound, locatable project and its selected record names."]
    project_dir = project_dir.resolve()
    repo = checkout.repo_of(str(project_dir))
    if not repo:
        return False, ["The bound project has no Git checkout."]
    repo = Path(repo).resolve()
    records = []
    for name in dict.fromkeys(names):
        rel = Path(name)
        path = project_dir / rel
        if (rel.is_absolute() or not rel.parts or ".." in rel.parts or any(p.casefold() == ".git" for p in rel.parts) or path.resolve() != path or
                board.GLOB.intersection(name) or (path.exists() and not path.is_file()) or checkout.repo_of(str(path)) != str(repo)):
            return False, [f"Select a literal project-relative file in the canonical checkout: {name}"]
        records.append(str(path.relative_to(repo)))
    changed = [path for _, path in _changed(repo, records)]
    for path in set(records) - set(changed):
        if not _out(repo, "log", "-1", "--format=%H", "--", path) and _git(repo, "ls-files", "--error-unmatch", "--", path, env=LITERAL).returncode:
            return False, [f"{path} has no tracked or pending record to publish."]
    problem = record_claim_problem(repo, records, session_id)
    if problem:
        return False, [problem]
    return _handoff_repo(repo, changed, message, session, records=tuple(records))


def _carry_out(session) -> tuple:
    """Plan item 13.5, part 4: the durable messages to the session's projects that no other session here has read are
    written into each project's `inbox/`, where the handoff commits them, when the session's claims cover it. Returns
    the report's lines and the expected bytes per repository. Only a verified upstream copy counts as carried.
    A collision stays in place for inspection and stops publication from that repository."""
    names = {session.project} if session.project else set()
    for claim in session.claims:
        parts = Path(claim).parts
        names |= {parts[i + 1] for i, part in enumerate(parts[:-1]) if part == "projects"}
    lines, written = [], {}
    held = [board.split_claim(claim) for claim in session.claims]
    for name in sorted(n for n in names if not board.GLOB & set(n)):
        try:
            waiting, found = board.undelivered(name), locate(name)
            if not waiting or not found:
                continue
            if len(found) > 1:
                lines.append(f"project {name}: in more than one knowledge root, so its {len(waiting)} durable message(s) "
                             "no other session here has read are not carried")
                continue
            inbox = found[0].resolve() / "inbox"
            if os.path.islink(inbox):
                lines.append(f"project {name}: its inbox/ is a link, so nothing is written through it and its "
                             f"{len(waiting)} durable message(s) are not carried")
                continue
            texts = {m["id"]: board.carried_text(m) for m in waiting
                     if any(board.split_overlap(claim, ((inbox / (m["id"] + ".md")).parts, False)) for claim in held)}
            if len(texts) < len(waiting):
                lines.append(f"project {name}: {len(waiting) - len(texts)} durable message(s) not carried. "
                             f"Claim the remaining files in {inbox}/ and run handoff again to carry them.")
            if not texts:
                continue
            root = _out(inbox.parent, "rev-parse", "--show-toplevel")
            if not root:
                lines.append(f"project {name}: cannot identify the inbox repository. Messages not carried.")
                continue
            repo = os.path.realpath(root)
            long = [i for i, text in texts.items() if len(text.encode("utf-8")) > board.CARRIED_MAX]
            for message_id, text in texts.items():
                if message_id not in long:
                    inbox.mkdir(exist_ok=True)
                    path, data = inbox / f"{message_id}.md", text.encode("utf-8")
                    rel = str(path.relative_to(repo))
                    pending = written.setdefault(repo, {})
                    pending[rel] = None
                    try:
                        with path.open("xb") as file:
                            file.write(data)
                    except FileExistsError:
                        pass  # a retry may find the exact copy from the interrupted handoff
                    if path.is_symlink() or not path.is_file() or path.stat().st_size != len(data) or path.read_bytes() != data:
                        lines.append(f"project {name}: unexpected inbox file at {rel}. Left in place for inspection.")
                        continue
                    pending[rel] = data
            lines += [f"project {name}: {len(long)} durable message(s) too long to carry (over 64 KB, which no other Mac "
                      "reads); they stay on this Mac's board"] if long else []
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            lines.append(f"project {name}: its durable messages could not be carried ({exc}); the records are handed off")
    return lines, written


def _mark_carried_out(carried: dict) -> list[str]:
    """Record just the messages verified on this repository's upstream branch."""
    counts = {}
    for path in map(Path, carried):
        paths.touch(paths.board() / "carried-out" / path.stem)
        name = path.parent.parent.name
        counts[name] = counts.get(name, 0) + 1
    return [f"project {name}: carried {count} durable message(s) to the upstream inbox" for name, count in counts.items()]


def carried_note(pid: str, project_dir: Path) -> list[str]:
    """What a session binding this project is told of messages its records carry from another Mac: a count and where
    to read them, and the files that could not be read, by name alone (plan item 13.5, part 4)."""
    messages, unreadable = board.carried(pid, project_dir)
    lines = [f"{len(messages)} message(s) carried in this project's records that this Mac has not shown: `synthesis inbox` "
             "shows them, each as the file's own words"] if messages else []
    return lines + [f"{len(unreadable)} file(s) in its inbox/ could not be read as messages: " + ", ".join(unreadable[:5])] * bool(unreadable)


def handoff(session_id: str, message: str = "Update project records") -> list[str]:
    """Commit and push the changes inside this session's claims (R1.4). Claims are the attribution: a file outside
    them is never committed, whoever changed it, and no other session's commit is published (R15). The last line says
    READY or NOT READY."""
    session = board.load(session_id) if session_id else None
    if session is None or not session.claims:
        return ["NOT READY: this session holds no claims, so no change is attributable to it. "
                "Claim the records you changed (synthesis claim <paths>), then run handoff again."]
    from synthesis import checkout
    repos: set = set()
    (report, written), ok = _carry_out(session), True
    for claim in session.claims:
        pattern = claim[:-3] if claim.endswith("/**") else claim  # git is asked about the folder above any glob
        base = os.path.realpath(os.path.dirname(re.split(r"[*?[]", pattern, maxsplit=1)[0]) if board.GLOB & set(pattern) else pattern)
        probe = base if os.path.isdir(base) else os.path.dirname(base)
        top = _out(Path(probe), "rev-parse", "--show-toplevel") if os.path.isdir(probe) else ""
        if top:
            repos.add(os.path.realpath(top))
        else:
            report.append(f"{claim}: not inside a git checkout (or no longer exists); skipped")
    try:  # each repository's changed files under the claims, a repository inside a claimed folder among them
        changed = {os.path.realpath(r): files for r, files in checkout.dirty_by_repo(session.claims).items()}
    except checkout.Unreadable as exc:
        return report + [f"{exc}, so this session's changes cannot be told and nothing was committed",
                         "NOT READY: the problems above stop another machine from resuming these records; nothing was forced."]
    for repo in sorted(repos | set(changed) | set(written)):
        try:
            carried = written.get(repo)
            done, lines = _handoff_repo(Path(repo), changed.get(repo, []), message, session, carried=carried)
            if done and carried:
                lines += _mark_carried_out(carried)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            done, lines = False, [f"{repo}: {exc}"]
        ok, report = ok and done, report + lines
    # The receipt reads every file in the claims again, staged or not, never only the ones committed above
    # (2026-10-22: READY was printed over nine staged files in two claimed folders).
    try:
        left = checkout.dirty_by_repo(session.claims)
    except checkout.Unreadable as exc:
        left = {str(exc): ["(unreadable)"]}
    for repo, files in sorted(left.items()):
        ok, report = False, report + [f"{repo}: {len(files)} file(s) in this session's claims still differ from its last "
                                      "commit: " + ", ".join(files[:10])]
    from synthesis import sessions  # the conversations leave the Mac with the records (R10.2)
    try:
        synced = sessions.sync()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        synced = [f"FAILED sessions sync: {exc}"]
    ok, report = ok and not any(line.startswith("FAILED") for line in synced), report + synced
    report.append(("READY: every record this session changed" + (", and each workspace's conversations," if synced else "") +
                   " is committed and on its upstream.") if ok else
                  "NOT READY: the problems above stop another machine from resuming these records; nothing was forced.")
    return report
