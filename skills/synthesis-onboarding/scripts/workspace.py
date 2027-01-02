"""Bring a workspace onto this Mac, and enroll an organization's configuration.

A workspace is `~/workspaces/<name>/` with its knowledge repository
`ai-knowledge-<name>`, whose `.agents/repos.yaml` lists the workspace's repositories.
`bring_workspace` finds the knowledge repository (through `gh`, or by asking once),
clones it, then clones every listed repository with progress per repository.
Existing clean checkouts fast-forward; dirty, diverged or wrong-origin ones are
skipped by name, never repointed or overwritten. A rerun resumes.

An organization repository is data only: `.agents/onboarding.yaml` (schema 2, see
references/org-manifest.md) and one tracked instruction file. No code from it runs.
Called from setup.py; see its usage.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
import setup
try:
    from synthesis import yamlish  # the plugin's YAML reader; setup put the plugin root on sys.path
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

ARCHIVE_NOTE = "<!-- synthesis-instructions:generated -->"
BRIEF_BEGIN, BRIEF_END = "<!-- synthesis-setup:begin compact-instructions -->", "<!-- synthesis-setup:end compact-instructions -->"
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
LEGACY_KEYS = {"workspace_instructions", "migrations", "installer", "installer_args", "source_env",
               "status_args", "primary", "fallbacks", "superseded_remotes"}
WHERE_TO_FIND = ("Your knowledge repository is on GitHub under your account; it looks like "
                 "https://github.com/<you>/ai-knowledge-<name>.git")


def normalize(url: str) -> str:
    text = url.strip().rstrip("/")
    return text[:-4] if text.endswith(".git") else text


def workspace_from(remote: str) -> str:
    stem = normalize(remote).rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    return stem[len("ai-knowledge-"):] if stem.startswith("ai-knowledge-") and len(stem) > 13 else ""


def _git(args: list, cwd=None, env=None, timeout: float = 600):
    return setup.run(["git", *args], timeout, cwd=str(cwd) if cwd else None, env=env)


def _uses_installed_hooks(cwd, env):
    """Git can load different configuration once a new checkout has its own directory."""
    from synthesis import doctor, paths
    home = paths.home()
    if doctor.check_hook_script(home).status != "ok":
        return False
    for scope in (["--global"], []):
        hooks = _git(["config", *scope, "--path", "--get-all", "core.hooksPath"], cwd, env)
        if hooks.returncode or hooks.stderr or hooks.stdout.splitlines() != [str(home / "git-hooks")]:
            return False
    configured = _git(["config", "--get-all", "init.templateDir"], cwd, env)
    return configured.returncode == 1 and not configured.stderr


def _stock_template(cwd, env):
    """Only select the data files from Git's default template with the v5 commit checks in force."""
    from synthesis import sandbox
    if (sandbox.in_sandbox() is not True or "GIT_TEMPLATE_DIR" in env or "GIT_CONFIG" in env
            or not _uses_installed_hooks(cwd, env)):
        return None
    default = _git(["config", "--path", "--default=%(prefix)/share/git-core/templates",
                    "--get", "init.templateDir"], cwd, env)
    root = Path(default.stdout.rstrip("\n"))
    if default.returncode or default.stderr or not root.is_absolute() or root.is_symlink():
        return None
    try:
        if ({p.name for p in root.iterdir()} != {"description", "info", "hooks"}
                or any((root / name).is_symlink() for name in ("info", "hooks"))
                or list((root / "info").iterdir()) != [root / "info/exclude"]):
            return None
        samples = list((root / "hooks").iterdir())
        files = [root / "description", root / "info/exclude", *samples]
        if (samples and all(p.is_file() and not p.is_symlink() for p in files)
                and all(p.suffix == ".sample" for p in samples)):
            return root
    except OSError:
        return None
    return None


def _create_repository(args, cwd=None, env=None, options=()):
    """Git otherwise writes disabled hook examples even when the sandbox protects .git/hooks."""
    stock = _stock_template(cwd, os.environ if env is None else env)
    if stock is None:
        return _git([*options, *args], cwd=cwd, env=env)
    with tempfile.TemporaryDirectory(prefix="synthesis-template-") as folder:
        target = Path(folder)
        (target / "info").mkdir()
        for name in ("description", "info/exclude"):
            shutil.copy(stock / name, target / name)
        result = _git([*options, args[0], f"--template={target}", *args[1:]], cwd=cwd, env=env)
    repo = cwd if args[0] == "init" else args[-1]
    if not result.returncode and not _uses_installed_hooks(repo, env):
        raise setup.SetupError(f"{repo}: cannot verify the same Git hooks and template after creation. Inspect before retrying.")
    return result


def _verify_checkout(repo: Path, env=None) -> None:
    """An interrupted init can leave a .git folder while Git operates on an enclosing repository."""
    top = _git(["rev-parse", "--show-toplevel"], repo, env)
    if (top.returncode or not top.stdout.strip() or repo.is_symlink() or (repo / ".git").is_symlink()
            or Path(top.stdout.rstrip("\n")).resolve() != repo.resolve()):
        raise setup.SetupError(f"{repo}: cannot verify this directory as its own Git checkout. Inspect it before retrying.")


# ---- one repository: clone, or fast-forward when that is safe ---------------------

def _publish_clone(staging: Path, target: Path) -> None:
    """Move a complete clone into an absent path, even if another process just created an empty directory there."""
    if os.name == "nt":  # On Windows os.rename always refuses an existing destination.
        os.rename(staging, target)
        return
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    source, dest = os.fsencode(staging), os.fsencode(target)
    if sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        result = libc.renamex_np(source, dest, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        result = libc.renameat2(-100, source, -100, dest, 1)  # AT_FDCWD, RENAME_NOREPLACE
    else:
        raise OSError("this platform cannot publish a directory without replacing its destination")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)


def _tracking(repo: Path, branches, active: str, env, *, fresh=False) -> tuple:
    """Return a reason to stop and any missing branches. Never move an existing branch here."""
    listing = _git(["for-each-ref", "--format=%(refname)%00%(objectname)%00%(upstream)%00%(symref)%00%(HEAD)",
                    "refs/heads", "refs/remotes/origin"], repo, env)
    refs = {}
    for line in listing.stdout.splitlines():
        name, *fields = line.split("\0")
        if len(fields) != 4:
            return "incomplete branch listing", []
        refs[name] = fields
    if listing.returncode or refs.get(f"refs/heads/{active}", [None])[-1] != "*":
        return "cannot verify the active branch", []
    missing = []
    for name in branches:
        local, remote = f"refs/heads/{name}", f"refs/remotes/origin/{name}"
        if remote not in refs or refs[remote][2]:
            return f"cannot verify origin/{name}", []
        if local not in refs and name != active:
            missing.append(name)
        elif local not in refs or refs[local][1:3] != [remote, ""]:
            return f"{name} must track origin/{name}", []
        elif (fresh or name != active) and refs[local][0] != refs[remote][0]:
            return f"{name} differs from origin/{name}. Review it with the daily repository scan.", []
    return "", missing


def _restore_branches(repo: Path, branches, active: str, env, *, fresh=False, preview=False) -> list:
    issue, missing = _tracking(repo, branches, active, env, fresh=fresh)
    if issue:
        raise setup.SetupError(issue)
    if missing and not preview:
        for name in missing:
            made = _git(["branch", "--track", "--", name, f"refs/remotes/origin/{name}"], repo, env)
            if made.returncode:
                raise setup.SetupError(f"cannot track {name}: {setup._tail(made)}")
        issue, absent = _tracking(repo, branches, active, env, fresh=fresh)
        if issue or absent:
            raise setup.SetupError(issue or f"missing after restore: {', '.join(absent)}")
    return missing


class RestoreReport(list):
    """Keep the outcome alongside the printable lines. A preview can predict a skip without failing."""
    incomplete = would_skip = False


def clone_or_update(remote: str, target: Path, branches=(), extra_remotes=None, env=None, dry_run=False, *,
                    report: RestoreReport = None) -> str:
    """'cloned', 'updated', 'current' or 'skipped: <reason>' ('would ...' in a dry run). Raises on a wrong origin."""
    def skip(reason):
        if report is not None:
            if dry_run:
                report.would_skip = True
            else:
                report.incomplete = True
        return ("would skip: " if dry_run else "skipped: ") + reason

    if target.is_symlink():
        raise setup.SetupError(f"{target} is a symbolic link; refusing to update its destination")
    if (target / ".git").exists():
        _verify_checkout(target, env)
        origin = _git(["config", "--get", "remote.origin.url"], target, env).stdout.strip()
        if normalize(origin) != normalize(remote):
            raise setup.SetupError(f"{target}: origin is {origin or 'missing'}, not {remote}; "
                                   "refusing to repoint it (move it aside or fix its origin, then rerun)")
        status = _git(["--no-optional-locks", "status", "--porcelain", "--untracked-files=normal"], target, env)
        if status.returncode:
            return skip(f"cannot read checkout status: {setup._tail(status)}")
        if status.stdout.strip():
            return skip("uncommitted changes")
        branch = _git(["symbolic-ref", "--quiet", "HEAD"], target, env)
        active = branch.stdout.rstrip("\n").partition("refs/heads/")[2]
        if branch.returncode or not active:
            return skip("no upstream branch")
        if branches and active not in branches:
            return skip(f"unexpected checkout {active}")
        wanted = [f"refs/heads/{b}:refs/remotes/origin/{b}" for b in branches]
        if not dry_run:
            fetched = _git(["fetch", "--quiet", "origin", *wanted], target, env)
            if fetched.returncode:
                return skip(f"fetch failed: {setup._tail(fetched)}")
        try:
            missing = _restore_branches(target, branches, active, env, preview=True) if branches else []
        except setup.SetupError as exc:
            return skip(str(exc))
        if dry_run:  # fetches and writes nothing: judged against the upstream as last fetched
            ahead = _git(["rev-list", "--count", "@{upstream}..HEAD"], target, env)
            return (skip("no upstream branch") if ahead.returncode else skip("has unpushed commits")
                    if ahead.stdout.strip() != "0" else "would fetch, then fast-forward if behind"
                    + (f" and track {', '.join(missing)}" if missing else ""))
        tips = _git(["rev-parse", "HEAD", "@{upstream}"], target, env)
        if tips.returncode or len(tips.stdout.splitlines()) != 2:
            return skip("no upstream branch")
        head, upstream = tips.stdout.splitlines()
        counts = _git(["rev-list", "--left-right", "--count", f"{head}...{upstream}"], target, env)
        if counts.returncode or len(counts.stdout.split()) != 2:
            return skip("cannot verify upstream history")
        ahead, behind = map(int, counts.stdout.split())
        if ahead:
            return skip("diverged from its upstream" if behind else "has unpushed commits")
        if not behind and not missing:
            return "current"
        from synthesis.integrate import reserved_setting
        diff = _git(["diff", "--name-only", "-z", "--no-renames", head, upstream], target, env)
        if diff.returncode or (diff.stdout and not diff.stdout.endswith("\0")):
            return skip("cannot verify incoming paths")
        path = reserved_setting(set(diff.stdout.split("\0")[:-1]))
        if path:
            return skip(f"incoming update changes reserved project settings at {path!r}")
        if branches:
            try:
                _restore_branches(target, branches, active, env)
            except setup.SetupError as exc:
                return skip(str(exc))
        current = _git(["rev-parse", "HEAD", "@{upstream}"], target, env)
        selected = _git(["symbolic-ref", "--quiet", "HEAD"], target, env)
        if selected.returncode or selected.stdout != branch.stdout or current.returncode or current.stdout != tips.stdout:
            return skip("checkout or upstream changed during inspection")
        if not behind:
            return "updated"
        merged = _git(["merge", "--ff-only", "--no-overwrite-ignore", "--quiet", upstream], target, env)
        return "updated" if merged.returncode == 0 else skip(setup._tail(merged))
    if os.path.lexists(target):
        raise setup.SetupError(f"{target} exists and is not a git checkout; refusing to overwrite it")
    if dry_run:
        return "would clone" + (f" and track {', '.join(branches)}" if len(branches) > 1 else "")
    return _clone(remote, target, branches, extra_remotes, env)


def _clone(remote: str, target: Path, branches, extra_remotes=None, env=None) -> str:
    """A new knowledge clone (branches is None) supplies its own list of branches."""
    from synthesis import worktree
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{target.name}.partial-", dir=target.parent))
    proc = _create_repository(["clone", "--quiet", "--no-checkout", "--origin", "origin",
                               *(["--branch", branches[0]] if branches else []), "--", remote, str(staging)], env=env)
    if proc.returncode:
        raise setup.SetupError(f"{target.name}: clone failed in {staging}: {setup._tail(proc)}")
    _verify_checkout(staging, env)
    try:
        rev = _git(["rev-parse", "--verify", "HEAD^{commit}"], staging, env)
        if rev.returncode:
            raise setup.SetupError(f"cannot verify the initial commit: {setup._tail(rev)}")
        head = rev.stdout.strip()
        omitted = worktree.select_checkout_files(str(staging), head, env)
        worktree.first_checkout(str(staging), head, env)
        current = _git(["rev-parse", "--verify", "HEAD^{commit}"], staging, env)
        if current.returncode or current.stdout != rev.stdout or any(os.path.lexists(staging / p) for p in omitted):
            raise setup.SetupError("initial checkout changed the inspected commit or materialized reserved settings")
        if branches is None:
            entries, _ = workspace_entries(staging, target.parent, published=True)
            branches = next((names for _, path, names, _ in entries if path == target), [])
        if branches:
            _restore_branches(staging, branches, branches[0], env, fresh=True)
    except (setup.SetupError, worktree.Refused, OSError, subprocess.TimeoutExpired) as exc:
        raise setup.SetupError(f"clone retained at {staging}: {exc}") from exc
    for name, url in (extra_remotes or {}).items():
        added = _git(["remote", "add", name, url], staging, env)
        if added.returncode:
            raise setup.SetupError(f"{target.name}: could not add remote {name} in {staging}: {setup._tail(added)}")
    try:
        _publish_clone(staging, target)
    except OSError as exc:
        raise setup.SetupError(f"{target}: clone retained at {staging}: {exc}") from exc
    return "cloned" + (" without reserved project settings: " + ", ".join(map(repr, omitted)) if omitted else "")


def clone_all(entries: list, progress, lines: RestoreReport, env=None, auth_help: str = "", dry_run: bool = False):
    """entries: (remote, target, branches, extra remotes). One line per repository, as it lands."""
    for i, (remote, target, branches, extra) in enumerate(entries, 1):
        progress(f"[{i}/{len(entries)}] {target.name} ...")
        try:
            status = clone_or_update(remote, target, branches, extra, env, dry_run, report=lines)
        except (setup.SetupError, OSError, subprocess.TimeoutExpired) as exc:
            lines.incomplete = True
            status = f"needs action: {exc}" + (f"\n{auth_help.strip()}" if auth_help and "clone failed" in str(exc) else "")
        lines.append(f"{target.name}: {status}")
        progress(f"[{i}/{len(entries)}] {target.name}: {status}")


# ---- a workspace from its knowledge repository's repos.yaml ------------------------

def discover_kb(interactive: bool, sign_in: bool = True) -> str:
    """The knowledge repository: found through `gh` (signing in when needed, never in a dry run), else asked once."""
    found = setup.run(["gh", "repo", "list", "--json", "url", "--limit", "200"], 60)
    if found.returncode and interactive and sign_in and found.returncode != 127:  # 127: no gh at all
        print("GitHub sign-in is needed to find your knowledge repository; starting it now", flush=True)
        stream, opened = setup._terminal()
        try:
            signed_in = subprocess.run(["gh", "auth", "login"], stdin=stream).returncode == 0
        finally:
            if opened:
                stream.close()
        if signed_in:
            found = setup.run(["gh", "repo", "list", "--json", "url", "--limit", "200"], 60)
    urls = [r.get("url", "") for r in setup._json(found.stdout) or [] if "ai-knowledge-" in str(r.get("url", ""))] \
        if found.returncode == 0 else []
    if len(urls) == 1:
        return urls[0]
    if len(urls) > 1 and interactive:
        return setup.choose("Which knowledge repository holds this workspace?", urls, "--kb URL")
    if not interactive:
        raise setup.SetupError("cannot tell which knowledge repository to use; pass --kb URL")
    print(WHERE_TO_FIND, flush=True)
    return setup.ask("Knowledge repository URL or path", "--kb URL")


def workspace_entries(kb_dir: Path, ws_root: Path, *, published=False) -> tuple:
    """(clone entries, notes) from the knowledge repository's .agents/repos.yaml."""
    manifest = kb_dir / ".agents" / "repos.yaml"
    if published and (manifest.parent.is_symlink() or manifest.is_symlink()):
        raise setup.SetupError("the published repository list cannot be a symbolic link")
    entries, notes = [], RestoreReport()
    if not manifest.is_file():
        notes.incomplete = True
        notes.append(f"{manifest} not found: only the knowledge repository is available")
        return entries, notes
    repos = yamlish.load_mapping(manifest.read_text(encoding="utf-8"), str(manifest)).get("repos") or []
    for repo in repos:
        remotes = repo.get("remotes") or {}
        relative = str(repo.get("path") or repo.get("name") or "").rstrip("/")
        if str(repo.get("status", "")).lower() in ("dormant", "archived", "retired"):
            notes.append(f"{relative}: {repo['status']}; not cloned")
        elif not remotes.get("origin") or not Path(relative).parts or ".." in Path(relative).parts or Path(relative).anchor:
            notes.incomplete = True
            notes.append(f"{repo.get('name', '?')}: no origin or an unsafe path in repos.yaml; skipped")
        else:
            branches = repo.get("default_branches", [])
            if (not isinstance(branches, list) or any(not isinstance(b, str) or not b or b.startswith("-") or b == "HEAD"
                    or "\0" in b or _git(["check-ref-format", f"refs/heads/{b}"]).returncode for b in branches)
                    or len(set(branches)) != len(branches)):
                raise setup.SetupError(f"{relative}: default_branches must list unique Git branch names")
            entries.append((remotes["origin"], ws_root / relative, branches,
                            {k: v for k, v in remotes.items() if k != "origin"}))
    return entries, notes


def _published_config(url: str, dest: Path) -> None:
    """Read the default branch's configuration without checking out the knowledge archive."""
    cloned = _create_repository(["clone", "--quiet", "--no-local", "--depth=1", "--filter=blob:none",
                                 "--no-checkout", "--", url, str(dest)])
    if cloned.returncode:
        raise setup.SetupError(f"cannot read the published workspace: {setup._tail(cloned)}")
    agents = _git(["ls-tree", "HEAD", "--", ".agents"], dest)
    if agents.returncode or (agents.stdout and not agents.stdout.startswith("040000 tree ")):
        raise setup.SetupError("cannot verify the published .agents directory")
    if agents.stdout:
        from synthesis.integrate import reserved_setting
        entries = _git(["ls-tree", "-z", "HEAD:.agents"], dest)
        if entries.returncode or (entries.stdout and not entries.stdout.endswith("\0")):
            raise setup.SetupError("cannot read the published configuration paths")
        files = []
        for entry in entries.stdout.split("\0")[:-1]:
            mode, _, name = entry.partition("\t")
            if name == "repos.yaml" and not mode.startswith(("100644 blob ", "100755 blob ")):
                raise setup.SetupError("the published repository list must be a regular file, not a symbolic link")
            if (mode.startswith(("100644 blob ", "100755 blob ")) and not reserved_setting({name})
                    and (name == "workspace-AGENTS.md" or name.endswith((".yaml", ".json")))):
                files.append(":(literal).agents/" + name)
        if not files:
            return
        restored = _git(["restore", "--source=HEAD", "--worktree", "--", *files], dest)
        if restored.returncode:
            raise setup.SetupError(f"cannot read the published configuration: {setup._tail(restored)}")


def bring_workspace(kb: str, workspace: str, progress, adopt: bool = False, interactive: bool = False,
                    scratch: Path = None) -> list:
    """A URL selects the published list even if local commits prevent the knowledge checkout from advancing."""
    kb, dry = kb or discover_kb(interactive, sign_in=scratch is None), scratch is not None
    local = Path(os.path.expanduser(kb))
    is_remote = "://" in kb or kb.startswith("git@") or kb.rstrip("/").endswith(".git")
    if not is_remote:
        if not (local / ".git").exists():
            raise setup.SetupError(f"{kb} is neither a git checkout nor a repository URL")
        kb_dir = local.resolve()
        workspace = workspace or kb_dir.parent.name
        header = [f"{kb_dir.name}: using this checkout"]
        snapshot = False
    else:
        workspace = workspace or workspace_from(kb) or (interactive and setup.ask("Workspace name", "--workspace"))
        if not workspace or not SAFE_ID.fullmatch(workspace):
            raise setup.SetupError("cannot derive a safe workspace name from the repository; pass --workspace NAME")
        kb_dir = Path.home() / "workspaces" / workspace / normalize(kb).rsplit("/", 1)[-1]
        progress(f"{kb_dir.name} ...")  # a wrong origin or a failed clone stops here: nothing else to read
        snapshot = dry or os.path.lexists(kb_dir)  # Even a clean checkout may be on a different branch.
        header = []
        if not snapshot:
            status = _clone(kb, kb_dir, None)
    ws_root = kb_dir.parent
    with tempfile.TemporaryDirectory(dir=scratch) if snapshot else nullcontext() as folder:
        read = kb_dir
        if folder:
            read = Path(folder) / kb_dir.name
            _published_config(kb, read)
            header.append("Using the published repository list. Workspace links use the local knowledge checkout.")
        entries, lines = workspace_entries(read, ws_root, published=is_remote)
        lines[:0] = header
        if is_remote:
            if snapshot:
                own = next((names for _, path, names, _ in entries if path == kb_dir), [])
                status = clone_or_update(kb, kb_dir, own, dry_run=dry, report=lines)
            lines.insert(0, f"{kb_dir.name}: {status}")
        clone_all([e for e in entries if e[1] != kb_dir], progress, lines, dry_run=dry)
        if not lines.incomplete and not lines.would_skip:
            lines += link_workspace(ws_root, read if dry else kb_dir, adopt, dry)
        return lines


def new_workspace(name: str, remote: str = "", dry_run: bool = False) -> list:
    """Start ~/workspaces/<name>/ai-knowledge-<name>, the knowledge repository a person's project
    records live in, from assets/workspace/. A seed that exists is the person's and is never
    rewritten. Git identity is checked before anything is created, because the seeds are committed."""
    _safe_id(name, "workspace name")
    target = Path.home() / "workspaces" / name / f"ai-knowledge-{name}"
    if target.is_symlink() or target.parent.is_symlink():
        raise setup.SetupError(f"{target}: refusing to create a workspace through a symbolic link")
    if any(os.environ.get(key) for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")):
        raise setup.SetupError(f"{target}: Git is redirected. Start setup outside the redirected Git session.")
    fresh = not target.exists()
    initialize = fresh or (target.is_dir() and not any(target.iterdir()))
    if not initialize:
        _verify_checkout(target)
    elif not all(_git(["config", key]).stdout.strip() for key in ("user.name", "user.email")):
        raise setup.SetupError('git has no identity for the first commit: run git config --global user.name '
                               '"Your Name" and git config --global user.email you@example.com, then rerun')
    assets, written = Path(__file__).resolve().parents[1] / "assets" / "workspace", []
    seeds = {(".agents/" + r[7:] if r.startswith("agents/") else r): src.read_text(encoding="utf-8")
             for src in assets.rglob("*") if src.is_file() for r in [src.relative_to(assets).as_posix()]}
    seeds.update({"CLAUDE.md": "@AGENTS.md\n", ".gitignore": ".DS_Store\n",
                  ".agents/workspace-AGENTS.md": with_brief(seeds[".agents/workspace-AGENTS.md"]),
                  ".agents/sharing-policy.md": (assets.parents[2] / "synthesis-kb-edit" / "assets"  # the template, not a copy
                                                / "sharing-policy.template.md").read_text(encoding="utf-8")})
    existing = {rel for rel in seeds if os.path.lexists(target / rel)}
    origin = ""
    if not initialize:
        for rel in seeds:
            path = target / rel
            if path.is_symlink() or path.parent.resolve() != target.resolve() / Path(rel).parent:
                raise setup.SetupError(f"{path}: refusing a symbolic link inside the workspace")
        config = _git(["config", "--get", "remote.origin.url"], target)
        if config.returncode not in (0, 1):
            raise setup.SetupError(f"{target}: cannot read origin: {setup._tail(config)}")
        origin = config.stdout.strip()
        if origin and remote and normalize(origin) != normalize(remote):
            raise setup.SetupError(f"{target}: existing origin differs from the requested repository")
        indexed = _git(["ls-files", "-z", "--", *sorted(seeds)], target)
        if indexed.returncode or set(indexed.stdout.split("\0")[:-1]) != existing:
            raise setup.SetupError(f"{target}: starter files differ from the index. Review the checkout before retrying.")
        head = _git(["rev-parse", "--verify", "--quiet", "HEAD"], target)
        if existing or head.returncode != 1:
            saved = _git(["ls-tree", "-r", "--name-only", "-z", "HEAD", "--", *sorted(seeds)], target)
            if saved.returncode or set(saved.stdout.split("\0")[:-1]) != existing:
                raise setup.SetupError(f"{target}: starter files differ from the last commit. Review the checkout before retrying.")
    if dry_run:
        missing = len(seeds) - len(existing)
        return [f"{target.name}: would {f'write and commit {missing} files' if missing else 'leave its files as they are'}"
                + (f", add origin {remote}" if remote and not origin else "") + f", and link {target.parent} to it"]
    repo = target
    if fresh:
        target.parent.mkdir(parents=True, exist_ok=True)
        repo = Path(tempfile.mkdtemp(prefix=f"{target.name}.partial-", dir=target.parent))
    if initialize:
        init = _create_repository(["init", "-q", "-b", "main"], repo)
        if init.returncode:
            raise setup.SetupError(f"{repo}: git init failed: {setup._tail(init)}")
        _verify_checkout(repo)
    if remote and not origin:
        added = _git(["remote", "add", "origin", remote], repo)
        if added.returncode:
            raise setup.SetupError(f"{repo}: cannot add origin: {setup._tail(added)}")
    for rel, text in sorted(seeds.items()):
        if rel not in existing:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            with (repo / rel).open("x", encoding="utf-8") as output:
                output.write(text.replace("{workspace}", name).replace("{remote}", f'"{remote}"'))
            written.append(rel)
    if written:
        _verify_checkout(repo)
        staged = _git(["add", "--", *written], repo)
        if staged.returncode:
            raise setup.SetupError(f"{repo}: cannot stage the starter files: {setup._tail(staged)}")
        made = _git(["commit", "-q", "-m", "Set up the knowledge repository", "--", *written], repo)
        if made.returncode:  # git's own reason, never a guessed one
            raise setup.SetupError(f"{repo}: the first commit was refused: {setup._tail(made)}")
        saved = _git(["ls-tree", "-r", "--name-only", "-z", "HEAD", "--", *written], repo)
        if saved.returncode or set(saved.stdout.split("\0")[:-1]) != set(written):
            raise setup.SetupError(f"{repo}: cannot verify the committed starter files. Review the checkout before retrying.")
    if fresh:
        try:
            _publish_clone(repo, target)
        except OSError as exc:
            raise setup.SetupError(f"{target}: committed checkout retained at {repo}: {exc}") from exc
        repo = target
    lines = [f"{repo.name}: {'created ' + str(len(written)) + ' files' if written else 'already set up'}"]
    lines += [f"{repo.name}: .agents/sharing-policy.md is the sharing policy's template, not adopted, so edits ship as before;"
              " to adopt it, fill in its parts marked Yours and run synthesis-kb-edit's kb_config.py adopt-sharing-policy"
              " with a --phrase for each of your own phrases"] if ".agents/sharing-policy.md" in written else []
    return lines + link_workspace(repo.parent, repo, adopt=False)


def _archive(paths: list) -> Path:
    folder = setup.install._home() / "archive" / time.strftime("%Y%m%dT%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    for path in (p for p in paths if os.path.lexists(p)):
        shutil.move(str(path), str(folder / path.name))
    return folder


def _place_instructions(ws_root: Path, content, adopt: bool, generated_only: bool, dry_run: bool = False) -> list:
    """Write AGENTS.md (this text, or a link to this Path) and a CLAUDE.md that imports it, preserving
    files someone else wrote unless `adopt`, which archives the old pair first. A dry run says which."""
    agents, claude = ws_root / "AGENTS.md", ws_root / "CLAUDE.md"
    ours = not os.path.lexists(agents) or (generated_only and agents.is_file() and not agents.is_symlink()
                                            and agents.read_text(encoding="utf-8").startswith(ARCHIVE_NOTE))
    if not ours and not adopt:
        return [f"{agents}: kept as it is (not written by setup); pass --adopt-workspace-instructions to replace it"]
    imports = os.path.lexists(claude) and claude.read_text(encoding="utf-8", errors="replace").strip() == "@AGENTS.md"
    keep = ours and not adopt and os.path.lexists(claude) and not imports
    tail = f"; {claude} kept (not `@AGENTS.md`)" if keep else ", with CLAUDE.md importing it"
    if dry_run:
        same = ours and agents.is_file() and agents.read_text(encoding="utf-8") == content
        return [f"{agents}: would " + ("stay as it is (the generated text is unchanged)" if same else "write it" if ours
                                       else "archive the previous AGENTS.md and CLAUDE.md, then write it") + tail]
    lines = [] if ours else [f"archived the previous AGENTS.md and CLAUDE.md to {_archive([agents, claude])}"]
    agents.symlink_to(content) if isinstance(content, Path) else agents.write_text(content, encoding="utf-8")
    if not keep and not (ours and imports):  # absent, archived above, or replaced on adoption
        if os.path.lexists(claude):
            claude.unlink()
        claude.write_text("@AGENTS.md\n", encoding="utf-8")
    return lines + [f"{agents}: written{tail}"]


def link_workspace(ws_root: Path, kb_dir: Path, adopt: bool, dry_run: bool = False) -> list:
    """The workspace's instructions, and each config file in its knowledge repository's .agents/ (every *.yaml and *.json:
    repos.yaml, mailboxes.yaml, rituals.json and the rest), are links into that repository, so a new machine on any system
    reads them as the first one does (2026-11-19: only repos.yaml was linked here, the rest by the Mac-only mac-sync)."""
    from synthesis.integrate import reserved_setting
    lines, source = [], kb_dir / ".agents" / "workspace-AGENTS.md"
    for found in sorted((kb_dir / ".agents").glob("*")) if (kb_dir / ".agents").is_dir() else []:
        if reserved_setting({found.name}):
            lines.append(f"reserved project setting left unlinked: {found.name!r}")
            continue
        link = ws_root / ".agents" / found.name
        if found.suffix in (".yaml", ".json") and found.is_file() and not os.path.lexists(link):
            if not dry_run:
                link.parent.mkdir(exist_ok=True)
                link.symlink_to(Path("..") / kb_dir.name / ".agents" / found.name)
            lines.append(f"{'would link' if dry_run else 'linked'} {link}")
    if source.is_file():
        relative = Path(kb_dir.name) / ".agents" / "workspace-AGENTS.md"
        if (ws_root / "AGENTS.md").is_symlink() and os.readlink(ws_root / "AGENTS.md") == str(relative):
            return lines + [f"{ws_root / 'AGENTS.md'}: already links to {relative}"]
        lines += _place_instructions(ws_root, relative, adopt, False, dry_run)
    return lines


# ---- an organization's configuration repository -----------------------------------

def validate_repository_url(url) -> str:
    """Authenticated HTTPS or SSH only; no credentials, local paths, file: or git: transports."""
    if not isinstance(url, str) or not url:
        raise setup.SetupError("a repository URL is required")
    if re.fullmatch(r"[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[A-Za-z0-9._~/-]+", url):
        return url
    parsed = urlsplit(url)
    if parsed.scheme not in ("https", "ssh") or not parsed.hostname:
        raise setup.SetupError(f"{url}: repository transport must be HTTPS or SSH")
    if parsed.password is not None or (parsed.scheme == "https" and parsed.username is not None):
        raise setup.SetupError("repository URLs must not contain credentials")
    if parsed.query or parsed.fragment:
        raise setup.SetupError("a repository URL must not contain a query or fragment")
    return url


def _safe_id(value, label: str) -> str:
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise setup.SetupError(f"{label} must be a safe identifier")
    return value


def _mapping(value, label: str, allowed: set) -> dict:
    if not isinstance(value, dict):
        raise setup.SetupError(f"{label} must be a mapping")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise setup.SetupError(f"{label} has unknown keys: {', '.join(unknown)}")
    return value


def _keys(value) -> set:
    if isinstance(value, dict):
        return set(value).union(*(_keys(v) for v in value.values()))
    return set().union(*(_keys(v) for v in value)) if isinstance(value, list) else set()


def validate_org_manifest(data) -> dict:
    """Schema 2. It has no executable, argument, environment or status-command field: every action
    belongs to this public code. Unknown keys fail; schema-1 manifests are refused with the migration."""
    if isinstance(data, dict) and (data.get("version") == 1 or LEGACY_KEYS & _keys(data)):
        raise setup.SetupError("this is a schema-1 manifest; migrate it as described in "
                               "skills/synthesis-onboarding/references/org-manifest.md#migrating-from-schema-1")
    data = _mapping(data, "manifest", {"version", "org", "ecosystem", "skills_repos", "knowledge_bases",
                                       "instruction_sources", "acceptance", "auth_help", "welcome", "team_contract"})
    if data.get("version") != 2:
        raise setup.SetupError("manifest version must be 2")
    org = _mapping(data.get("org"), "org", {"id", "name", "workspace"})
    _safe_id(org.get("id"), "org.id")
    _safe_id(org.get("workspace"), "org.workspace")
    eco = _mapping(data.get("ecosystem") or {}, "ecosystem", {"plugin", "clients", "channel", "version_pin"})
    if not isinstance(eco.get("plugin", True), bool):
        raise setup.SetupError("ecosystem.plugin must be true or false")
    clients = eco.get("clients", ["claude", "codex"])
    if not isinstance(clients, list) or not clients or set(clients) - set(setup.doctor.HARNESSES):
        raise setup.SetupError(f"ecosystem.clients may name only {', '.join(setup.doctor.HARNESSES)}")
    if eco.get("channel", "stable") not in ("stable", "edge"):
        raise setup.SetupError("ecosystem.channel must be stable or edge")
    if eco.get("version_pin") is not None and not re.fullmatch(r"\d+\.\d+\.\d+", str(eco["version_pin"])):
        raise setup.SetupError("ecosystem.version_pin must be an exact X.Y.Z version")
    seen = set()
    for key, allowed in (("skills_repos", {"name", "repository", "capability", "entitlement"}),
                         ("knowledge_bases", {"name", "repository", "default_branch", "local_hooks", "entitlement"})):
        entries = data.get(key) or []
        if not isinstance(entries, list) or len(entries) > 4096:
            raise setup.SetupError(f"{key} must be a bounded list")
        for i, entry in enumerate(entries):
            entry = _mapping(entry, f"{key}[{i}]", allowed)
            if (key, _safe_id(entry.get("name"), f"{key}[{i}].name")) in seen:
                raise setup.SetupError(f"{key}[{i}] repeats the name {entry['name']}")
            seen.add((key, entry["name"]))
            validate_repository_url(entry.get("repository"))
            if key == "skills_repos" and entry.get("capability") != "skills-install":
                raise setup.SetupError(f"{key}[{i}].capability must be skills-install")
            branch = entry.get("default_branch", "main")
            if key == "knowledge_bases" and (not isinstance(branch, str) or ".." in branch
                                             or not re.fullmatch(r"[A-Za-z0-9._/-]+", branch)):
                raise setup.SetupError(f"{key}[{i}].default_branch is unsafe")
            if "entitlement" in entry and data.get("team_contract") is None:
                raise setup.SetupError("entitlement requires a team_contract")
    sources = data.get("instruction_sources") or []
    if not isinstance(sources, list) or len(sources) != 1:
        raise setup.SetupError("the manifest needs exactly one tracked instruction source")
    path = str(_mapping(sources[0], "instruction_sources[0]", {"path", "required"}).get("path") or "")
    if not path or path.startswith("/") or ".." in Path(path).parts:
        raise setup.SetupError("instruction_sources[0].path must be a relative path inside the repository")
    if data.get("acceptance"):
        _safe_id(_mapping(data["acceptance"], "acceptance", {"task"}).get("task"), "acceptance.task")
    if data.get("auth_help") is not None and not isinstance(data["auth_help"], str):
        raise setup.SetupError("auth_help must be text")
    welcome = _mapping(data.get("welcome") or {}, "welcome", {"title", "try_asking", "docs"})
    for key in ("try_asking", "docs"):
        if not isinstance(welcome.get(key, []), list) or not all(isinstance(v, str) for v in welcome.get(key, [])):
            raise setup.SetupError(f"welcome.{key} must be a list of text")
    return data


ORG_GIT = ["-c", "protocol.file.allow=never", "-c", "protocol.ext.allow=never"]


def org_git_env() -> dict:
    """The person's credentials stay usable; injected git config and transports beyond https and ssh do not."""
    env = {k: v for k, v in os.environ.items()
           if not (k in ("GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS") or re.fullmatch(r"GIT_CONFIG_(KEY|VALUE)_\d+", k))}
    return {**env, "GIT_ALLOW_PROTOCOL": "https:ssh", "GIT_PROTOCOL_FROM_USER": "0"}


def org_root(url: str) -> Path:
    """Two organizations with the same repository name never share a folder."""
    name = normalize(url).rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "synthesis" / "organizations"
    return data / f"{_safe_id(name, 'repository name')}-{hashlib.sha256(normalize(url).encode()).hexdigest()}"


def acquire_org(url: str, root: Path = None) -> tuple:
    """Clone, or refresh a clean clone of, the organization repository: (folder, commit). A dry run's root is in scratch."""
    from synthesis.integrate import reserved_setting
    validate_repository_url(url)
    root, env, git = root or org_root(url), org_git_env(), ORG_GIT
    fresh = not os.path.lexists(root)
    repo = root
    if fresh:
        root.parent.mkdir(parents=True, exist_ok=True)
        repo = Path(tempfile.mkdtemp(prefix=f"{root.name}.partial-", dir=root.parent))
        proc = _create_repository(["clone", "--quiet", "--no-checkout", "--", url, str(repo)], env=env, options=git)
        if proc.returncode:
            raise setup.SetupError(f"organization repository: clone failed in {repo}: {setup._tail(proc)}")
    elif repo.is_symlink() or not (repo / ".git").is_dir():
        raise setup.SetupError(f"{repo} is not a real git clone")
    _verify_checkout(repo, env)

    def checked(*args):
        proc = _git(git + list(args), repo, env)
        if proc.returncode:
            raise setup.SetupError(f"organization repository {repo}: {setup._tail(proc)}")
        return proc.stdout

    def clean_head():
        if checked("--no-optional-locks", "status", "--porcelain", "--untracked-files=normal"):
            raise setup.SetupError(f"{repo} has local changes; an organization clone is never edited by hand")
        return checked("rev-parse", "--verify", "HEAD").strip(), checked("rev-parse", "--symbolic-full-name", "HEAD")

    origin = checked("remote", "get-url", "origin").strip()
    if normalize(origin) != normalize(url):
        raise setup.SetupError(f"{repo} has origin {origin}, not {url}")
    if not fresh:
        before = clean_head()
        checked("fetch", "--prune", "--quiet", "origin")
    commit = checked("rev-parse", "--verify", "refs/remotes/origin/HEAD").strip()
    if not fresh and checked("merge-base", before[0], commit).strip() != before[0]:
        raise setup.SetupError(f"{repo} has unpublished or diverged commits")
    paths = (checked("ls-tree", "-r", "--name-only", "-z", commit) if fresh else
             checked("diff", "--name-only", "-z", "--no-renames", before[0], commit))
    if paths and not paths.endswith("\0"):
        raise setup.SetupError(f"{repo}: cannot verify incoming paths")
    path = reserved_setting(set(paths.split("\0")[:-1]))
    if path:
        raise setup.SetupError(f"{repo}: organization checkout would change reserved project settings at {path!r}")
    manifest = ".agents/onboarding.yaml"
    if not checked("ls-tree", commit, "--", manifest).startswith(("100644 blob ", "100755 blob ")):
        raise setup.SetupError(f"{repo} has no tracked, regular {manifest}")
    if not fresh and clean_head() != before:
        raise setup.SetupError(f"{repo}: checkout changed during inspection")
    if fresh or before[0] != commit:
        checked("checkout", "--quiet", "--no-overwrite-ignore", "--detach", commit)
    if clean_head()[0] != commit or (repo / manifest).is_symlink() or not (repo / manifest).is_file():
        raise setup.SetupError(f"{repo}: cannot verify organization checkout at {commit}")
    if fresh:
        try:
            _publish_clone(repo, root)
        except OSError as exc:
            raise setup.SetupError(f"{root}: organization clone retained at {repo}: {exc}") from exc
    return root, commit


def install_org_skills(repo: Path, dry_run: bool = False) -> list:
    """Install the repository's skills once, in the Agent Skills folder (~/.agents/skills, which Codex and Muse read;
    never ~/.codex/skills, which Codex owns), and make Claude Code's entry, ~/.claude/skills/<name>, the relative link
    ../../.agents/skills/<name>: Muse reads both folders and warns once for each skill it finds in both, and a link to
    one folder counts once. A copy someone edited since setup wrote it is kept, and so is a link of the person's. A
    second copy an earlier setup wrote in Claude Code's folder is moved aside, compared with its source (or with what
    setup or 4.x wrote there), and only then removed; one that differs is kept in a dated backup folder. A dry run
    writes nothing, and a second run changes nothing."""
    nested, flat = sorted(repo.glob("skills/*/SKILL.md")), sorted(repo.glob("*/SKILL.md"))
    if nested and flat:
        raise setup.SetupError(f"{repo.name} has skills both under skills/ and at its root; use one layout")
    ledger_path = setup.install._home() / "org-skills.json"
    try:
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ledger = {}
    before, lines = dict(ledger), []
    backup = setup.install._home() / "backups" / f"org-skills.{time.strftime('%Y%m%dT%H%M%S')}"
    for skill in [p.parent for p in nested or flat]:
        agents, claude = Path.home() / ".agents" / "skills" / skill.name, Path.home() / ".claude" / "skills" / skill.name
        recorded = ledger.get(str(claude))  # what an earlier setup wrote there, if it recorded it
        copy = _one_copy(skill, repo, agents, ledger, dry_run)
        lines.append(f"skill {skill.name}: {copy}; {_claude_entry(skill, repo, agents, claude, ledger, backup, dry_run)}")
        for left in sorted(claude.parent.glob(f".{skill.name}.aside-*")) if claude.parent.is_dir() else []:
            why = _matches(left, skill, repo, recorded) if _spare(left, agents) else ""  # kept unless it holds nothing
            if dry_run:
                said = f"would remove it (it matches {why})" if why else f"would keep it in a dated backup under {backup.parent}"
            elif why:
                _remove(left)
                said = f"removed (it matches {why})"
            else:
                said = f"kept in {_keep(left, backup)}"
            lines.append(f"{left}: left aside by an interrupted run; {said}")
    if not dry_run and ledger != before:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps(ledger, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return lines


def _one_copy(skill: Path, repo: Path, agents: Path, ledger: dict, dry_run: bool) -> str:
    """The skill's one real copy, in the Agent Skills folder: written where there is none, or where setup's own copy (or
    4.x's) no one edited is not the source's; kept where someone changed it or it is not setup's."""
    there = os.path.lexists(agents)
    if there and (agents.is_symlink() or not agents.is_dir() or (
            ledger.get(str(agents)) != _digest(agents) and _digest(agents) != _digest(skill) and not _from_4x(agents, repo, skill))):
        return (f"would keep {agents}" if dry_run else f"{agents} kept") + " (changed since setup wrote it, or not written by setup)"
    if there and _digest(agents) == _digest(skill):
        if not dry_run:
            ledger[str(agents)] = _digest(agents)  # the source's own bytes: setup's to replace when the source moves on
        return f"current in {agents}"
    if not dry_run:
        agents.parent.mkdir(parents=True, exist_ok=True)
        setup.export_tree(skill, agents)  # staging, then an atomic rename
        ledger[str(agents)] = _digest(agents)
    return (f"would update {agents}" if there else f"would install in {agents}") if dry_run else \
        f"{'updated' if there else 'installed'} in {agents}"


def _claude_entry(skill: Path, repo: Path, agents: Path, claude: Path, ledger: dict, backup: Path, dry_run: bool) -> str:
    """Claude Code's entry for the skill, as a relative link to its one copy worked out from where each folder really is,
    and checked before and after it changes. Entries that are one folder (either skills folder linked to the other, or one
    skill's entry linked to the other's) are one copy, and nothing changes; a link of the person's to elsewhere stays;
    setup's own link that leads elsewhere or nowhere is put right; a second copy is moved aside, compared, and removed or
    kept in `backup`. The only copy is never removed (review round 1 of C8, B1: through a linked folder it was)."""
    text = os.path.relpath(Path(os.path.realpath(agents.parent)) / agents.name, os.path.realpath(claude.parent))
    words, one = {f"../../.agents/skills/{skill.name}", text}, _same(claude, agents)
    if claude.is_symlink() and os.readlink(claude) in words and (one or dry_run and not os.path.lexists(agents)):
        if not dry_run:
            ledger.pop(str(claude), None)
        return f"{claude} links to it"
    if one:
        if not dry_run:
            ledger.pop(str(claude), None)  # one folder: the copy's own record stands for it
        return f"{claude} is the same folder as {agents}, so the skill has one copy"
    if claude.is_symlink():
        if os.readlink(claude) not in words:
            return (f"would keep {claude}" if dry_run else f"{claude} kept") + f" (a link to {os.readlink(claude)}, not setup's)"
        led = f"led to {os.path.realpath(claude)}, not the copy," if os.path.exists(claude) else "led nowhere"
        if dry_run:
            return f"would link {claude}, which {led.rstrip(',')}, to it"
        _link(claude, text, agents)
        ledger.pop(str(claude), None)
        return f"{claude} {led} and now links to it"
    if not os.path.lexists(claude):
        if dry_run:
            return f"would link {claude} to it"
        _link(claude, text, agents)
        return f"{claude} links to it"
    recorded = ledger.get(str(claude))  # what setup wrote there, if it recorded it
    if dry_run:
        why = _matches(claude, skill, repo, recorded)
        return f"would move the second copy at {claude} aside, " + (
            f"remove it (it matches {why})" if why else
            f"keep it in a dated backup under {backup.parent} (it differs from its source)") + f" and link {claude} to it"
    aside = claude.with_name(f".{claude.name}.aside-{os.getpid()}")
    os.rename(claude, aside)  # moved aside first: nothing is removed before it is compared
    try:
        _link(claude, text, agents)
    except (OSError, setup.SetupError):
        if claude.is_symlink():
            claude.unlink()
        os.rename(aside, claude)  # the second copy back where it was
        raise
    ledger.pop(str(claude), None)
    why = _matches(aside, skill, repo, recorded) if _spare(aside, agents) else ""  # never the only copy
    if why:
        _remove(aside)
        return f"{claude}, a second copy that matched {why}, was removed and now links to it"
    return f"{claude}, a second copy that differs from its source, was kept in {_keep(aside, backup)} and now links to it"


def _same(one: Path, other: Path) -> bool:
    """Whether two entries are there and are one folder, however either is reached: through a link of its own, or a
    folder above it that links to the other's."""
    return os.path.lexists(one) and os.path.lexists(other) and os.path.realpath(one) == os.path.realpath(other)


def _spare(copy: Path, agents: Path) -> bool:
    """Whether a copy set aside is a second copy: the skill's one copy is a folder of its own beside it, holding SKILL.md."""
    real = Path(os.path.realpath(agents))
    return real.is_dir() and (real / "SKILL.md").is_file() and str(real) != os.path.realpath(copy)


def _remove(copy: Path) -> None:
    """Remove a second copy `_matches` found the same as what it came from: a real folder, never what a link leads to."""
    if copy.is_symlink() or not copy.is_dir():
        raise setup.SetupError(f"{copy} is not a folder of its own, so it was not removed")
    shutil.rmtree(copy)


def _matches(copy: Path, skill: Path, repo: Path, recorded) -> str:
    """What a second copy is the same as, so that removing it loses nothing of anyone's: its source, what setup recorded
    writing there, or what 4.x installed from this repository; '' when it is none of them."""
    if copy.is_symlink() or not copy.is_dir():
        return ""
    digest = _digest(copy)
    return ("its source" if digest == _digest(skill) else "what setup wrote there" if recorded and digest == recorded
            else "what 4.x installed" if _from_4x(copy, repo, skill) else "")


def _keep(copy: Path, backup: Path) -> Path:
    """Move a copy into the dated backup folder, under its skill's name (a number added when that is taken)."""
    backup.mkdir(parents=True, exist_ok=True)
    name, number = copy.name.lstrip(".").split(".aside-")[0], 1
    dest = backup / name
    while os.path.lexists(dest):
        number += 1
        dest = backup / f"{name}.{number}"
    shutil.move(str(copy), str(dest))
    return dest


def _link(entry: Path, text: str, copy: Path) -> None:
    """Make `entry` the relative link `text`, beside it then renamed into place, and check that it reads as `copy`; one that
    does not is taken out again, never left behind. A link of setup's own left beside it by an interrupted run goes; it
    holds nothing."""
    entry.parent.mkdir(parents=True, exist_ok=True)
    for left in entry.parent.glob(f".{entry.name}.link-*"):
        if left.is_symlink():
            left.unlink()
    made = entry.with_name(f".{entry.name}.link-{os.getpid()}")
    try:
        os.symlink(text, made)
        os.replace(made, entry)
    finally:
        if os.path.lexists(made):
            made.unlink()
    if os.readlink(entry) != text or os.path.realpath(entry) != os.path.realpath(copy):
        entry.unlink()
        raise setup.SetupError(f"{entry} does not lead to {copy} once linked as {text}, so it was taken out again; check "
                               "both, then run this again")


def _from_4x(dest: Path, repo: Path, skill: Path) -> bool:
    """4.x wrote this copy from this repository and nobody edited it: its files equal those at the commit it recorded."""
    try:
        commit, prefix = json.loads((dest / ".source.json").read_text(encoding="utf-8"))["source_commit"], f"{skill.relative_to(repo)}/"
    except (OSError, ValueError, KeyError, TypeError):
        return False
    tree = _git(["ls-tree", "-r", str(commit), "--", prefix], repo)
    want = {line.split("\t", 1)[1][len(prefix):]: line.split()[2] for line in tree.stdout.splitlines()} if not tree.returncode else {}
    have = {str(f.relative_to(dest)): _git(["hash-object", str(f)], repo).stdout.strip()
            for f in dest.rglob("*") if f.is_file() and f.name not in (".source.json", ".DS_Store")}
    return bool(want) and want == have


def _digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(str(path.relative_to(folder)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def render_instructions(org_text: str, personal_text: str = "") -> str:
    kernel = (Path(__file__).resolve().parents[1] / "references" / "kernel.example.md").read_text(encoding="utf-8")
    parts = [ARCHIVE_NOTE, "# Workspace Instructions", "## Public", kernel.strip(), "## Organization", org_text.strip()]
    return with_brief("\n\n".join(parts + (["## Personal", personal_text.strip()] if personal_text.strip() else [])) + "\n")


# ---- the compaction brief in each workspace's instructions --------------------------
# Claude Code follows a "Compact Instructions" section in an AGENTS.md its CLAUDE.md imports (tested 2026-10-31), so
# the brief lives in the workspace instructions synthesis keeps: only synthesis workspaces carry it.

def with_brief(text: str) -> str:
    """The text with the compaction brief's marked block refreshed where it is, or added at the end."""
    brief = (Path(__file__).resolve().parents[1] / "references" / "compact-instructions.md").read_text(encoding="utf-8")
    block = f"{BRIEF_BEGIN}\n{brief.strip()}\n{BRIEF_END}\n"
    if BRIEF_BEGIN in text and BRIEF_END in text:
        head, rest = text.split(BRIEF_BEGIN, 1)
        return head + block + rest.split(BRIEF_END, 1)[1].lstrip("\n")
    return text.rstrip("\n") + "\n\n" + block


def add_brief(interactive: bool, yes: bool = False, dry_run: bool = False) -> list:
    """Keep the brief current in every synthesis workspace (a folder whose CLAUDE.md is `@AGENTS.md`): a block already
    there is refreshed; a file without one is the person's, so it gets one only with their yes or --compact-brief."""
    lines, seen = [], set()
    for pattern in setup.paths.config().get("workspace_roots") or ["~/workspaces/*"]:
        for root in sorted(Path(p) for p in glob.glob(os.path.expanduser(pattern))):
            claude, agents = root / "CLAUDE.md", root / "AGENTS.md"
            if not (claude.is_file() and agents.is_file()) or claude.read_text(errors="replace").strip() != "@AGENTS.md":
                continue
            path = agents.resolve()
            text = path.read_text(encoding="utf-8") if path not in seen else ""
            seen.add(path)
            if not text or with_brief(text) == text:
                continue
            ours = BRIEF_BEGIN in text
            if not (ours or yes or (interactive and not dry_run and setup.confirm(
                    f"Add the compaction brief (what a summary keeps) to {path}?", "--compact-brief", default=True))):
                lines.append(f"{path}: no compaction brief" + ("" if interactive else "; pass --compact-brief to add it"))
                continue
            if not dry_run:
                path.write_text(with_brief(text), encoding="utf-8")
            lines.append(f"{path}: {'would ' if dry_run else ''}{'refresh' if ours else 'add'}{'' if dry_run else 'ed'} "
                         "the compaction brief")
    return lines


def org_preferences(url: str, scratch: Path = None) -> tuple:
    """(clients, marketplace ref) the organization's manifest asks for. A dry run reads it through a clone in scratch."""
    root, _ = acquire_org(url, scratch and scratch / org_root(url).name)
    eco = validate_org_manifest(yamlish.load_mapping((root / ".agents" / "onboarding.yaml").read_text(
        encoding="utf-8"), ".agents/onboarding.yaml")).get("ecosystem") or {}
    ref = f"v{eco['version_pin']}" if eco.get("version_pin") else ("main" if eco.get("channel") == "edge" else "stable")
    return list(eco.get("clients") or ["claude", "codex"]), ref


def enroll(url: str, progress, personal_source: str = "", adopt: bool = False, scratch: Path = None) -> list:
    """A dry run passes `scratch`, its temporary folder: configuration and skills are read through clones there."""
    dry, env = scratch is not None, org_git_env()
    root, commit = acquire_org(url, scratch and scratch / org_root(url).name)
    manifest = validate_org_manifest(yamlish.load_mapping((root / ".agents" / "onboarding.yaml").read_text(
        encoding="utf-8"), ".agents/onboarding.yaml"))
    org, help_text = manifest["org"], manifest.get("auth_help") or ""
    ws_root = Path.home() / "workspaces" / org["workspace"]
    lines = RestoreReport([f"organization {org.get('name') or org['id']}: configuration at commit {commit[:12]}"])
    clone_all([(kb["repository"], ws_root / kb["name"], [kb["default_branch"]] if "default_branch" in kb else [], {})
               for kb in manifest.get("knowledge_bases") or []], progress, lines, env, help_text, dry)
    sources = []
    for entry in manifest.get("skills_repos") or []:
        kept = org_root(url).parent / "skills" / org_root(entry["repository"]).name
        target = scratch / "skills" / kept.name if dry else kept  # a dry run reads a fresh clone; the kept one is previewed
        if dry:
            scratch_result = RestoreReport()
            clone_all([(entry["repository"], target, [], {})], lambda _: None, scratch_result, env, help_text)
            if scratch_result.incomplete:
                lines.incomplete = True
                lines += scratch_result
                continue
        clone_all([(entry["repository"], kept, [], {})], progress, lines, env, help_text, dry)
        sources.append((entry["repository"], target))
    if lines.incomplete or lines.would_skip:
        return lines
    for remote, target in sources:
        tip = _git(ORG_GIT + ["ls-remote", "--exit-code", "--", remote, "HEAD"], env=env)
        head = _git(["rev-parse", "--verify", "HEAD^{commit}"], target, env)
        changes = _git(["--no-optional-locks", "status", "--porcelain", "--untracked-files=all", "--ignored=matching"],
                       target, env)
        if (tip.returncode or head.returncode or tip.stdout.split() != [head.stdout.strip(), "HEAD"]
                or changes.returncode or changes.stdout):
            lines.incomplete = True
            lines.append(f"{target.name}: needs action: cannot verify a clean skills checkout at the published default commit")
    if lines.incomplete:
        return lines
    source = root / manifest["instruction_sources"][0]["path"]
    tracked = _git(["ls-files", "--error-unmatch", "--", manifest["instruction_sources"][0]["path"]], root)
    if source.is_symlink() or not source.is_file() or tracked.returncode:
        raise setup.SetupError(f"{source.name} is not a tracked, regular file in the organization repository")
    records_path = setup.install._home() / "organizations.json"
    try:
        records = json.loads(records_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        records = {}
    if not personal_source:  # a rerun keeps the personal layer chosen before; "none" clears it
        personal_source = (records.get(normalize(url)) or {}).get("personal_source", "")
    personal_source = "" if personal_source == "none" else personal_source
    personal = Path(os.path.expanduser(personal_source)) if personal_source else None
    if personal and (personal.is_symlink() or not personal.is_file()):
        raise setup.SetupError(f"{personal_source} is not a regular file")
    records[normalize(url)] = {"workspace": org["workspace"], "commit": commit, "personal_source": personal_source}
    layers = source.read_text(encoding="utf-8"), personal.read_text(encoding="utf-8") if personal else ""
    for _, target in sources:
        lines += install_org_skills(target, dry)
    if not dry:
        records_path.parent.mkdir(parents=True, exist_ok=True)
        records_path.write_text(json.dumps(records, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        ws_root.mkdir(parents=True, exist_ok=True)
    lines += _place_instructions(ws_root, render_instructions(*layers), adopt, True, dry)
    from synthesis import cli
    known = cli.parser()._subparsers._group_actions[0].choices  # the commands v5 has, from its own parser
    named = set(re.findall(r"`synthesis ([a-z][\w-]*)", "\n".join(layers)))
    unknown = sorted(named - set(known))
    if unknown:  # an organization's text written for 4.x: the public baseline above it says what to run
        lines.append("note: the organization or personal instructions name " + ", ".join(f"`synthesis {c}`" for c in unknown)
                     + ", which synthesis v5 does not have; the Public section of AGENTS.md gives the commands to use")
    if "update" in named:  # 4.x's command of that name updated the workspace; v5's finds a newer release (A88)
        lines.append("note: the organization or personal instructions name `synthesis update`, which in synthesis v5 finds a "
                     "newer release and does not update this workspace; the Public section of AGENTS.md gives the commands to use")
    welcome = manifest.get("welcome") or {}
    if welcome and not dry:
        lines += [welcome.get("title", "Your workspace is ready")] + [f"  try: {q}" for q in welcome.get("try_asking", [])]
    return lines


if __name__ == "__main__":  # check an organization manifest: python3 workspace.py check <onboarding.yaml>
    import sys
    if len(sys.argv) != 3 or sys.argv[1] != "check":
        sys.exit("usage: python3 workspace.py check <path to .agents/onboarding.yaml>")
    try:
        manifest = validate_org_manifest(yamlish.load_mapping(Path(sys.argv[2]).read_text(encoding="utf-8"), sys.argv[2]))
    except (OSError, ValueError, setup.SetupError) as exc:
        print(f"invalid: {exc}")
        sys.exit(2)
    print(f"valid schema-2 manifest for {manifest['org']['id']} (workspace {manifest['org']['workspace']})")
