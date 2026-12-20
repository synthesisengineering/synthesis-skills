#!/usr/bin/env python3
"""Fetch and count every declared repository, so no repo goes unreported.

    repo_state.py --workspace-root W [--fetch] [--ff] [--skip NAME] [--json]   # .agents/repos.yaml
    repo_state.py --discover ROOT    [--fetch] [--ff] [--skip NAME] [--json]   # every repo under ROOT
    repo_state.py --local-tips ROOT [--compare-tips PEER_JSON]   # read-only across active workspaces

Declared mode reads `W/.agents/repos.yaml` (the declared list is the complete
decision; no judgment about which repos feel active) and checks each declared
default branch. Discover mode finds every git repository under ROOT (depth 3)
and checks the checked-out branch: the leave-a-Mac and day-end strand scan.
Every repository lands in exactly one state, worst first:

  UNREACHABLE  no clone, or the fetch failed (the world's problem)
  BLIND        a branch with no upstream, or a detached HEAD (our defect; it once
               hid seven repos and 39 commits for weeks)
  DIRTY        uncommitted changes (listed; never pulled over)
  DECISION     ahead, diverged, claimed or a refused fast-forward. The branch records why.
  BEHIND       behind only: `--ff` preserves ignored files and branches in other worktrees. Counted
               by content: a commit whose copy a handoff published from a clean checkout is
               `published`, never ahead, and `synthesis worktree land` lands such a branch
  CURRENT      level with an upstream fetched this run (CACHED without --fetch)
  EXCLUDED     dormant workspace or repo, or `ritual_sync: no`

It never merges, rebases, pushes or force-anything. Exit 2 when any repo is
UNREACHABLE or BLIND, 1 when any is DIRTY or DECISION, else 0.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
runtime = Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5") / "current"
if not (root / "synthesis" / "board.py").is_file() and (runtime / "synthesis" / "board.py").is_file():
    sys.path.insert(0, str(runtime))  # A collection ships its YAML reader, but claims live in the installed core.
try:
    from synthesis.yamlish import load  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

ORDER = ("UNREACHABLE", "BLIND", "DIRTY", "DECISION", "BEHIND", "CURRENT", "CACHED", "EXCLUDED")


def git(repo: Path, *args: str, timeout: int = 60) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,  # status never
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})  # rewrites an index
    if done.returncode:
        lines = (done.stderr or done.stdout).strip().splitlines()
        if args[0] == "merge" and lines:  # Git ends a file collision with just "Aborting"; include the affected paths.
            raise RuntimeError(" ".join(line.strip() for line in lines[:8]))
        raise RuntimeError(lines[-1] if lines else f"git {args[0]} failed")
    return done.stdout.rstrip("\n")


def declared(root: Path, *, inventory=False) -> list[dict]:
    data = load((root / ".agents" / "repos.yaml").read_text(encoding="utf-8")) or {}
    if inventory and data.get("status") == "dormant":
        return []
    if inventory and data.get("status") != "active":
        raise ValueError("workspace status required")
    rows = data.get("repos") or []
    rows = [{"name": k, **(v or {})} for k, v in rows.items()] if isinstance(rows, dict) else rows
    names = [r.get("name") for r in rows]
    if not rows or len(set(names)) != len(names) or not all(names):
        raise ValueError(f"{root}/.agents/repos.yaml: repos must be a non-empty list with unique names")
    for row in rows:
        excluded = "dormant" in (data.get("status"), row.get("status")) or row.get("ritual_sync") is not True
        path = Path(str(row.get("path") or row["name"])).expanduser()
        row.update(path=path if path.is_absolute() else root / path, excluded=excluded,
                   branches=row.get("default_branches") or None)
    return [row for row in rows if row.get("status") not in ("archived", "dormant")] if inventory else rows


def local_tips(root, peer):
    """Compare declared local refs only. Never emit names, Git diagnostics, remotes or untracked paths."""
    import hashlib
    import re
    from datetime import datetime, timezone
    root = root.expanduser().resolve(strict=True)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def inventory():
        rows = {}
        for workspace in sorted(root.iterdir()):
            if not workspace.is_dir():
                continue
            manifest = workspace / ".agents" / "repos.yaml"
            try:
                manifest.lstat()
            except FileNotFoundError:
                continue
            if not manifest.resolve(strict=True).is_relative_to(workspace):
                raise ValueError("ambiguous workspace")
            for row in declared(workspace, inventory=True):
                repo, names = row["path"], row["branches"]
                if (repo.parent != workspace or repo.resolve() != repo or repo in rows or
                        not isinstance(names, list) or not names or len(set(names)) != len(names) or
                        any(not isinstance(b, str) or not b for b in names)):
                    raise ValueError("ambiguous inventory")
                rows[repo] = names
        return rows

    entries = inventory()
    if not entries:
        raise ValueError("empty inventory")
    tips, dirty, other = [], 0, 0
    for repo, names in entries.items():
        def read(*args):
            return git(repo, "--no-lazy-fetch", *args)
        def snapshot():
            heads = read("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
            return read("branch", "--show-current"), dict(line.split(" ", 1) for line in heads.splitlines())
        try:
            if not (repo / ".git").exists() or Path(read("rev-parse", "--show-toplevel")).resolve() != repo:
                raise ValueError("no checkout")
            current, refs = snapshot()
            changed = bool(read("status", "--porcelain=v1", "--untracked-files=normal"))
            if (current, refs) != snapshot():
                raise ValueError("concurrent checkout change")
            state = "dirty" if changed else "clean"
            dirty += changed
            other += current not in names
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
            current, refs, state = None, {}, "unknown"
        for name in names:
            key = hashlib.sha256(f"{repo.relative_to(root)}:{name}".encode()).hexdigest()[:16]
            tips.append([key, refs.get("refs/heads/" + name), state, "checked-out" if current == name else "other"])
    if entries != inventory():
        raise ValueError("inventory changed while reading")
    result = dict(started=started, finished=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  workspaces=len({p.parent for p in entries}), repositories=len(entries),
                  dirty_repositories=dirty, other_checkouts=other, tips=sorted(tips))

    def indexed(rows):
        values = {}
        for key, sha, state, position in rows:
            if (not re.fullmatch("[0-9a-f]{16}", key) or key in values or
                    sha is not None and not re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", sha) or
                    state not in ("clean", "dirty", "unknown") or position not in ("checked-out", "other")):
                raise ValueError("invalid comparison")
            values[key] = sha if state != "unknown" else None
        if not values:
            raise ValueError("empty comparison")
        return values

    ours = indexed(tips)
    status = int(bool(dirty or other))
    if peer:
        if not peer.is_file() or peer.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("peer report required")
        remote = json.loads(peer.read_text(encoding="utf-8"))["tips"]
        theirs = indexed(remote)
        shared = {k for k in ours.keys() & theirs.keys() if ours[k] and theirs[k]}
        different = sorted(k for k in shared if ours[k] != theirs[k])
        positions = {key: (state, checkout) for key, _, state, checkout in tips}
        changed = sorted(k for k, _, s, c in remote if k in shared and positions[k] != (s, c))
        result["comparison"] = dict(matching=len(shared) - len(different), different=different,
                                    worktree_differences=changed,
                                    only_local=sorted(ours.keys() - theirs.keys()), only_peer=sorted(theirs.keys() - ours.keys()),
                                    unavailable=sorted((ours.keys() & theirs.keys()) - shared))
        status |= int(bool(different or changed or ours.keys() != theirs.keys()))
        if None in theirs.values():
            status = 2
    return result, 2 if None in ours.values() else status


def discovered(root: Path) -> list[dict]:
    found = sorted({p.parent for depth in ("*", "*/*") for p in root.glob(depth + "/.git") if p.is_dir()})
    return [{"name": str(p.relative_to(root)), "path": p, "excluded": False, "branches": None} for p in found]


def forward(repo, branch, current, local, upstream, remote):
    """A peer can claim a clean checkout while the fetch is running. Serialize the local move with claims."""
    try:
        from synthesis import board, paths
        with board._claim_lock():
            root = paths.real(repo)
            for seat in board.sessions(strict=True):
                if not seat.stale and board.covered([board.split_claim(c) for c in seat.claims], root, []):
                    raise RuntimeError(f"active claim by {board.short_name(seat.session)}. Coordinate before updating")
            ref = f"refs/heads/{branch}"
            if (git(repo, "branch", "--show-current") != current or
                    git(repo, "rev-parse", ref, f"{upstream}^{{commit}}").split() != [local, remote] or
                    git(repo, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none")):
                raise RuntimeError("checkout or branch changed during the scan")
            if branch == current:
                git(repo, "merge", "--ff-only", "--no-overwrite-ignore", "--quiet", remote)
            else:  # Git refuses a non-fast-forward or a branch checked out in another worktree.
                git(repo, "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head", ".", f"{remote}:{ref}")
            if git(repo, "rev-parse", ref) != remote:
                raise RuntimeError("cannot confirm updated branch. Inspect it before retrying")
    except (ImportError, OSError, ValueError, TypeError, AttributeError) as exc:
        raise RuntimeError("cannot verify checkout and claims") from exc


def check(row: dict, fetch: bool, ff: bool) -> dict:
    out = {"name": row["name"], "path": str(row["path"]), "branches": []}
    if row["excluded"]:
        return {**out, "state": "EXCLUDED"}
    try:
        if not (row["path"] / ".git").exists():
            raise RuntimeError("no clone at this path")
        if fetch:
            git(row["path"], "fetch", "--all", "--prune", "--no-recurse-submodules", timeout=120)
        current = git(row["path"], "branch", "--show-current")
        dirty = git(row["path"], "status", "--porcelain").splitlines()
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        return {**out, "state": "UNREACHABLE", "reason": str(exc)}
    states = ["BLIND"] if not current else []
    for branch in row["branches"] or ([current] if current else []):
        item = {"branch": branch}
        try:
            upstream = git(row["path"], "rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}")
            local, remote = git(row["path"], "rev-parse", f"refs/heads/{branch}", f"{upstream}^{{commit}}").split()
            ahead, behind = map(int, git(row["path"], "rev-list", "--left-right", "--count", "--cherry-pick",
                                         f"{local}...{remote}").split())  # by content: a copy on the upstream is no commit ahead
            published = int(git(row["path"], "rev-list", "--count", f"{remote}..{local}")) - ahead  # such copies (R15)
            item.update(upstream=upstream, ahead=ahead, behind=behind, **({"published": published} if published else {}),
                        state="DECISION" if ahead else "BEHIND" if behind else ("CURRENT" if fetch else "CACHED"))
            if ff and item["state"] == "BEHIND" and not published and not dirty:
                try:
                    forward(row["path"], branch, current, local, upstream, remote)
                except RuntimeError as exc:
                    item.update(state="DECISION", reason=f"fast-forward refused: {exc}")
                else:
                    item.update(state="CURRENT", forwarded=behind)
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            item.update(state="BLIND", reason=f"no upstream or unreadable: {exc}")
        out["branches"].append(item)
        states.append(item["state"])
    if dirty:
        states.append("DIRTY")
        out["dirty"] = dirty[:20] + ([f"... {len(dirty) - 20} more"] if len(dirty) > 20 else [])
    return {**out, "state": min(states or ["CACHED"], key=ORDER.index)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--workspace-root", type=Path)
    source.add_argument("--discover", type=Path)
    source.add_argument("--local-tips", type=Path)
    parser.add_argument("--compare-tips", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--ff", action="store_true", help="fast-forward BEHIND branches whose tree is clean")
    parser.add_argument("--skip", action="append", default=[], help="repo name to leave untouched (a live claim)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.local_tips or args.compare_tips:
        try:
            if not args.local_tips or args.fetch or args.ff or args.skip:
                raise ValueError("incompatible options")
            report, status = local_tips(args.local_tips, args.compare_tips)
        except (OSError, ValueError, AttributeError, KeyError, TypeError, RuntimeError):
            report, status = {"error": "Check the active manifests, local paths, peer inventory and read-only options."}, 2
        print(json.dumps(report))
        return status
    try:
        rows = declared(args.workspace_root.expanduser()) if args.workspace_root else discovered(args.discover.expanduser())
    except (OSError, ValueError) as exc:
        print(f"repo_state: refused: {exc}", file=sys.stderr)
        return 2
    report = [check(r, args.fetch, args.ff and r["name"] not in args.skip) for r in rows]
    counts = {s: sum(r["state"] == s for r in report) for s in ORDER}
    if args.json:
        print(json.dumps({"fetched": args.fetch, "counts": counts, "repositories": report}, indent=2))
    else:
        for r in sorted(report, key=lambda r: ORDER.index(r["state"])):
            detail = ", ".join(f"{b['branch']} {b['state'].lower()}" + (f" +{b['ahead']}/-{b['behind']}" if "ahead" in b else "")
                               + (f" (forwarded {b['forwarded']})" if "forwarded" in b else "")
                               + (f" ({b['reason']})" if "reason" in b else "") for b in r["branches"])
            print(f"  {r['state']:11} {r['name']:36} {detail}{'  ' + r['reason'] if 'reason' in r else ''}")
            for line in r.get("dirty", []):
                print(f"      {line}")
        print(f"{counts['CURRENT'] + counts['CACHED']} of {len(report)} current"
              f"{'' if args.fetch else ' (cached: not fetched this run)'}, {counts['BEHIND']} behind, "
              f"{counts['DECISION']} decisions, {counts['DIRTY']} dirty, {counts['BLIND']} blind, "
              f"{counts['UNREACHABLE']} unreachable, {counts['EXCLUDED']} excluded")
    return 2 if counts["UNREACHABLE"] or counts["BLIND"] else 1 if counts["DIRTY"] or counts["DECISION"] else 0


if __name__ == "__main__":
    sys.exit(main())
