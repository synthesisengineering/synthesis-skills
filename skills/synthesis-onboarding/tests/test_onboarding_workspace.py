"""workspace.py: a new Mac's workspace from repos.yaml, and an organization's data-only configuration."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

import setup
import workspace


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def remote(tmp_path, name, files=None):
    """A bare repository with one commit, standing in for a hosted remote."""
    work = tmp_path / "src" / name
    work.mkdir(parents=True)
    for rel, text in (files or {"README.md": name}).items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    git("init", "-q", str(work))
    git("-C", str(work), "add", ".")
    git("-C", str(work), "commit", "-qm", "init")
    bare = tmp_path / "remotes" / f"{name}.git"
    git("clone", "-q", "--bare", str(work), str(bare))
    return str(bare), work


def push_change(work, bare, text="more"):
    (work / "CHANGE.md").write_text(text)
    git("-C", str(work), "add", ".")
    git("-C", str(work), "commit", "-qm", "change")
    git("-C", str(work), "push", "-q", bare, "HEAD:main")


def knowledge_repo(tmp_path, repos_yaml):
    return remote(tmp_path, "ai-knowledge-demo", {".agents/repos.yaml": repos_yaml,
                                                  ".agents/workspace-AGENTS.md": "# Demo workspace\n"})


# ---- one repository -----------------------------------------------------------

def test_clone_then_fast_forward_then_skip_by_name(tmp_path):
    bare, work = remote(tmp_path, "tool")
    target = tmp_path / "ws" / "tool"
    assert workspace.clone_or_update(bare, target) == "cloned"
    assert workspace.clone_or_update(bare, target) == "current"
    push_change(work, bare)
    assert workspace.clone_or_update(bare, target) == "updated" and (target / "CHANGE.md").is_file()
    (target / "README.md").write_text("local edit")
    assert workspace.clone_or_update(bare, target) == "skipped: uncommitted changes"
    git("-C", str(target), "commit", "-qam", "local")
    push_change(work, bare, "upstream")
    assert workspace.clone_or_update(bare, target) == "skipped: diverged from its upstream"


def test_a_checkout_with_another_origin_is_refused_and_not_repointed(tmp_path):
    bare, _ = remote(tmp_path, "tool")
    other, _ = remote(tmp_path, "other")
    target = tmp_path / "ws" / "tool"
    workspace.clone_or_update(other, target)
    with pytest.raises(setup.SetupError, match="refusing to repoint"):
        workspace.clone_or_update(bare, target)
    assert git("-C", str(target), "remote", "get-url", "origin") == other


def test_first_restore_keeps_reserved_settings_in_git_and_reports_each_omission(tmp_path):
    settings = [".mcp.json", "book/.claude/settings.json", "unit/.CLAUDE/SETTINGS.LOCAL.json"]
    ordinary = {"book/.claude/notes": "keep", "unit/settings.json": "ordinary", ".mcp.json.example": "example"}
    url, source = remote(tmp_path, "sample", {**dict.fromkeys(settings, "{}\n"), **ordinary})
    git("push", "-q", url, "HEAD:refs/heads/release/next", cwd=source)
    target = tmp_path / "restored"
    names = ["main", "release/next"]
    status = workspace.clone_or_update(url, target, names)
    for name in settings:
        assert not os.path.lexists(target / name), (name, status)
        assert name in status and git("ls-files", "-t", "--", name, cwd=target) == "S " + name
        assert git("show", "HEAD:" + name, cwd=target) == "{}"
    for path, text in ordinary.items():
        assert (target / path).read_text() == text
    assert git("status", "--porcelain", cwd=target) == ""
    assert git("rev-parse", "release/next@{upstream}", cwd=target) == git("rev-parse", "HEAD", cwd=source)
    assert workspace.clone_or_update(url, target, names) == "current"
    push_change(source, url)
    assert workspace.clone_or_update(url, target, names) == "updated"
    assert (target / "CHANGE.md").is_file() and not any(os.path.lexists(target / name) for name in settings)
    before = git("rev-parse", "HEAD", cwd=target)
    (source / settings[0]).write_text("{ }\n")
    git("commit", "-qam", "new settings", cwd=source)
    git("push", "-q", url, "main", cwd=source)
    assert "reserved" in workspace.clone_or_update(url, target, names)
    assert git("rev-parse", "HEAD", cwd=target) == before


@pytest.mark.parametrize("code", [0, 1])
def test_first_restore_runs_the_configured_checkout_hook_once_in_its_own_environment(tmp_path, code):
    url, source = remote(tmp_path, "sample", {"chapter": "text", "app/.mcp.json": "{}"})
    head = git("rev-parse", "HEAD", cwd=source)
    log = tmp_path / "observed"
    hook = tmp_path / "fixture" / "post-checkout"
    hook.parent.mkdir()
    hook.write_text('#!/bin/sh\ntest -f chapter && test ! -e app/.mcp.json || exit 2\n'
                    'echo "$@" >> "$OBSERVED"\nexit ' + str(code) + '\n')
    hook.chmod(0o700)
    config = tmp_path / "fixture.gitconfig"
    git("config", "--file", str(config), "core.hooksPath", str(hook.parent))
    env = {**os.environ, "GIT_CONFIG_GLOBAL": str(config), "OBSERVED": str(log)}
    target = tmp_path / "restored"
    if code:
        with pytest.raises(setup.SetupError, match="post-checkout") as error:
            workspace.clone_or_update(url, target, env=env)
        partial, = tmp_path.glob("restored.partial-*")
        assert str(partial) in str(error.value) and not target.exists()
        assert (partial / "chapter").read_text() == "text"
    else:
        assert "app/.mcp.json" in workspace.clone_or_update(url, target, env=env)
        assert workspace.clone_or_update(url, target, env=env) == "current"
    assert log.read_text().splitlines() == [f"{'0' * len(head)} {head} 1"]


def test_first_restore_never_links_a_local_reserved_file_into_the_workspace(tmp_path):
    root = tmp_path / "ws"
    repo = root / "knowledge"
    config = repo / ".agents"
    config.mkdir(parents=True)
    (config / ".mcp.json").write_text("local\n")
    (config / "rituals.json").write_text("{}\n")
    lines = workspace.link_workspace(root, repo, False)
    assert not os.path.lexists(root / ".agents/.mcp.json")
    assert any(".mcp.json" in line and "unlinked" in line for line in lines)
    assert (config / ".mcp.json").read_text() == "local\n"
    assert (root / ".agents/rituals.json").is_symlink()


def test_first_restore_and_published_preview_select_the_same_configuration(tmp_path):
    kb, _ = remote(tmp_path, "ai-knowledge-demo", {".agents/repos.yaml": "repos: []\n", ".agents/rituals.json": "{}\n",
                    ".agents/.mcp.json": "{}\n", ".agents/sub/.claude/settings.json": "{}\n"})
    preview = tmp_path / "preview"
    workspace._published_config(kb, preview)
    assert (preview / ".agents/rituals.json").is_file()
    assert not (preview / ".agents/.mcp.json").exists() and not (preview / ".agents/sub").exists()
    root = Path.home() / "workspaces" / "demo"
    for attempt in range(2):
        rows = workspace.bring_workspace(kb, "demo", lambda line: None)
        if not attempt:
            assert any(".agents/.mcp.json" in line for line in rows)
        assert not os.path.lexists(root / ".agents/.mcp.json")
        assert (root / ".agents/rituals.json").is_symlink()


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_first_restore_under_a_real_setting_write_restriction(tmp_path):
    name = "book/.mcp.json"
    url, source = remote(tmp_path, "sample", {name: "{}\n", "chapter": "text"})
    kb, _ = knowledge_repo(tmp_path, f"repos:\n  - name: sample\n    remotes:\n      origin: {url}\n")
    prefix = ["/usr/bin/sandbox-exec", "-p", r'(version 1)(allow default)(deny file-write* (regex #"/book/[.]mcp[.]json$"))']
    control = subprocess.run([*prefix, "/usr/bin/touch", str(source / name)], capture_output=True, text=True, timeout=15)
    if "sandbox_apply" in control.stderr:
        pytest.skip("this run is already inside a sandbox")
    assert control.returncode and "Operation not permitted" in control.stderr, control.stderr
    result = subprocess.run([*prefix, sys.executable, "-BS", setup.__file__, "workspace", "--kb", kb,
                             "--workspace", "demo", "--no-input"], capture_output=True, text=True, timeout=60)
    target = Path.home() / "workspaces" / "demo" / "sample"
    assert result.returncode == 0 and target.is_dir() and name in result.stdout, (result.stdout, result.stderr)
    assert not (target / name).exists() and (target / "chapter").read_text() == "text"
    assert git("rev-parse", "HEAD", cwd=target) == git("rev-parse", "HEAD", cwd=source)
    assert git("status", "--porcelain", cwd=target) == ""


def test_a_new_clone_preserves_existing_partial_checkouts(tmp_path):
    bare, _ = remote(tmp_path, "tool")
    target = tmp_path / "ws" / "tool"
    leftover = target.with_name("tool.partial-99999")
    leftover.mkdir(parents=True)
    (leftover / "half").write_text("x")
    assert workspace.clone_or_update(bare, target) == "cloned"
    assert (leftover / "half").read_text() == "x"
    assert (target / "README.md").is_file()
    assert list(target.parent.glob("tool.partial-*")) == [leftover]


def test_a_directory_created_during_clone_keeps_its_identity(tmp_path, monkeypatch):
    bare, _ = remote(tmp_path, "tool")
    target = tmp_path / "ws" / "tool"
    original = workspace._git
    occupied = []

    def create_destination_after_clone(args, *a, **kw):
        result = original(args, *a, **kw)
        if args[0] == "clone":
            target.mkdir()
            occupied.append(target.stat().st_ino)
        return result

    monkeypatch.setattr(workspace, "_git", create_destination_after_clone)
    with pytest.raises(setup.SetupError, match="clone retained at"):
        workspace.clone_or_update(bare, target)
    assert [target.stat().st_ino] == occupied and list(target.iterdir()) == []
    retained, = target.parent.glob("tool.partial-*")
    assert (retained / "README.md").read_text() == "tool"
    assert git("rev-parse", "HEAD", cwd=retained) == git("rev-parse", "HEAD", cwd=bare)


@pytest.mark.parametrize("collision", ["note", "folder/note", "folder"])
def test_fast_forward_preserves_ignored_files_and_other_local_state(tmp_path, collision):
    bare, source = remote(tmp_path, "tool", {"README.md": "tool", ".gitignore": "local/\n"})
    target = tmp_path / "ws" / "tool"
    assert workspace.clone_or_update(bare, target) == "cloned"
    start = git("rev-parse", "HEAD", cwd=target)
    (target / "README.md").write_text("stashed")
    git("stash", "push", "-qm", "fixture", cwd=target)
    git("branch", "retained", cwd=target)
    linked = tmp_path / "linked"
    git("worktree", "add", "-q", str(linked), "retained", cwd=target)
    (linked / "README.md").write_text("other worktree")
    stash = git("rev-parse", "refs/stash", cwd=target)
    local = target / "local" / ("folder/note" if collision == "folder" else collision)
    local.parent.mkdir(parents=True)
    local.write_bytes(b"local only")
    incoming = source / "local" / collision
    incoming.parent.mkdir(parents=True)
    incoming.write_text("upstream")
    git("add", "-f", str(incoming), cwd=source)
    git("commit", "-qm", "update", cwd=source)
    git("push", "-q", bare, "HEAD:main", cwd=source)
    assert git("status", "--porcelain", cwd=target) == ""
    assert workspace.clone_or_update(bare, target).startswith("skipped:")
    assert local.read_bytes() == b"local only"
    assert git("rev-parse", "HEAD", cwd=target) == start
    assert git("diff", "--cached", "--name-only", cwd=target) == ""
    assert git("rev-parse", "refs/stash", cwd=target) == stash
    assert git("rev-parse", "retained", cwd=target) == start
    assert (linked / "README.md").read_text() == "other worktree"


def test_unrelated_ignored_file_survives_an_ordinary_update(tmp_path):
    bare, source = remote(tmp_path, "tool", {".gitignore": "private-note\n"})
    target = tmp_path / "tool"
    workspace.clone_or_update(bare, target)
    (target / "private-note").write_text("only here")
    push_change(source, bare)
    assert workspace.clone_or_update(bare, target) == "updated"
    assert (target / "private-note").read_text() == "only here"


def test_restore_holds_an_incoming_project_setting_before_any_move(tmp_path, monkeypatch):
    bare, source = remote(tmp_path, "sample")
    target = tmp_path / "restored"
    assert workspace.clone_or_update(bare, target) == "cloned"
    old = git("rev-parse", "HEAD", cwd=target)
    original, moves = workspace._git, []

    def observe(args, *a, **kw):
        if args[0] == "merge":
            moves.append(args)
        return original(args, *a, **kw)

    monkeypatch.setattr(workspace, "_git", observe)
    folder = source / "book"
    folder.mkdir()
    (folder / ".mcp.json").write_text("{}\n")
    git("add", "book", cwd=source)
    push_change(source, bare)
    result = workspace.clone_or_update(bare, target)
    assert git("rev-parse", "origin/main", cwd=target) == git("rev-parse", "HEAD", cwd=source)
    assert git("rev-parse", "HEAD", cwd=target) == old, (result, moves)
    assert not moves and "skipped" in result and "book/.mcp.json" in result
    assert not (target / "CHANGE.md").exists() and not (target / "book").exists()


@pytest.mark.parametrize("change", ["incomplete", "branch", "upstream"])
def test_restore_requires_one_complete_inspection_of_the_same_branch_and_commit(tmp_path, monkeypatch, change):
    bare, source = remote(tmp_path, "sample")
    target = tmp_path / "restored"
    workspace.clone_or_update(bare, target)
    head = git("rev-parse", "HEAD", cwd=target)
    git("branch", "--track", "peer", "origin/main", cwd=target)
    push_change(source, bare)
    original, moves = workspace._git, []

    def concurrent(args, *a, **kw):
        result = original(args, *a, **kw)
        if args[0] == "diff":
            if change == "branch":
                git("switch", "-q", "peer", cwd=target)
            elif change == "upstream":
                push_change(source, bare, "later")
                git("fetch", "-q", "origin", cwd=target)
            else:
                assert result.stdout.endswith("\0")
                result.stdout = result.stdout[:-1]
        if args[0] == "merge":
            moves.append(args)
        return result

    monkeypatch.setattr(workspace, "_git", concurrent)
    result = workspace.clone_or_update(bare, target)
    assert result.startswith("skipped:") and not moves
    assert git("rev-parse", "HEAD", cwd=target) == head
    assert git("branch", "--show-current", cwd=target) == ("peer" if change == "branch" else "main")
    assert not (target / "CHANGE.md").exists()


def test_restore_refuses_a_link_to_another_checkout(tmp_path):
    bare, source = remote(tmp_path, "tool")
    other = tmp_path / "existing"
    workspace.clone_or_update(bare, other)
    initial = git("rev-parse", "HEAD", cwd=other)
    link = tmp_path / "tool"
    link.symlink_to(other, target_is_directory=True)
    push_change(source, bare)
    with pytest.raises(setup.SetupError, match="symbolic link"):
        workspace.clone_or_update(bare, link)
    assert link.is_symlink() and git("rev-parse", "HEAD", cwd=other) == initial


def test_a_plain_folder_in_the_way_is_never_overwritten(tmp_path):
    bare, _ = remote(tmp_path, "tool")
    target = tmp_path / "ws" / "tool"
    target.mkdir(parents=True)
    with pytest.raises(setup.SetupError, match="not a git checkout"):
        workspace.clone_or_update(bare, target)


# ---- a workspace from repos.yaml -------------------------------------------------

def two_branch_workspace(tmp_path, branches="[main, release/next]"):
    url, source = remote(tmp_path, "tool")
    git("switch", "-qc", "release/next", cwd=source)
    (source / "second").write_text("on the other branch\n")
    git("add", "second", cwd=source)
    git("commit", "-qm", "update", cwd=source)
    git("push", "-q", url, "HEAD:refs/heads/release/next", cwd=source)
    kb, _ = knowledge_repo(tmp_path, f"""repos:
  - name: tool
    remotes:
      origin: {url}
    default_branches: {branches}
    ritual_sync: yes
""")
    return kb, url, Path.home() / "workspaces" / "demo" / "tool"


def test_restore_all_declared_branches_and_check_the_daily_scanner(tmp_path, capsys):
    kb, url, target = two_branch_workspace(tmp_path)
    before = snapshot(Path.home())
    preview = dry_run(["workspace", "--kb", kb, "--workspace", "demo"], capsys)
    assert snapshot(Path.home()) == before
    assert setup.main(["workspace", "--kb", kb, "--workspace", "demo", "--no-input"]) == 0
    again = workspace.bring_workspace(kb, "demo", lambda line: None)
    scanner = Path(workspace.__file__).parents[2] / "synthesis-daily-rituals" / "scripts" / "repo_state.py"
    scan = subprocess.run([sys.executable, "-B", str(scanner), "--workspace-root", str(target.parent), "--fetch",
                           "--json"], capture_output=True, text=True)
    record, = json.loads(scan.stdout)["repositories"]
    assert scan.returncode == 0 and record["state"] == "CURRENT", (again, record, scan.stderr)
    assert [item["branch"] for item in record["branches"]] == ["main", "release/next"]
    assert "tool: current" in again and any("release/next" in line for line in conditional(preview))
    assert git("branch", "--show-current", cwd=target) == "main" and not (target / "second").exists()
    for name in ("main", "release/next"):
        assert git("rev-parse", f"refs/heads/{name}", cwd=target) == git("rev-parse", f"refs/heads/{name}", cwd=url)
        assert git("rev-parse", "--symbolic-full-name", name + "@{upstream}", cwd=target) == f"refs/remotes/origin/{name}"


def test_restore_adds_a_missing_branch_only_to_a_clean_checkout(tmp_path, capsys):
    kb, url, target = two_branch_workspace(tmp_path)
    target.parent.mkdir(parents=True)
    git("clone", "-q", url, str(target))
    first = git("rev-parse", "HEAD", cwd=target)
    before = snapshot(target)
    preview = dry_run(["workspace", "--kb", kb, "--workspace", "demo"], capsys)
    assert snapshot(target) == before and any("release/next" in s for s in conditional(preview))
    (target / "local").write_text("in progress")
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert "tool: skipped: uncommitted changes" in lines and git("branch", "--list", "release/next", cwd=target) == ""
    (target / "local").rename(tmp_path / "kept")
    assert "tool: updated" in workspace.bring_workspace(kb, "demo", lambda line: None)
    assert git("rev-parse", "HEAD", cwd=target) == first
    assert git("branch", "--show-current", cwd=target) == "main"
    assert git("rev-parse", "release/next", cwd=target) == git("rev-parse", "release/next", cwd=url)
    assert "tool: current" in workspace.bring_workspace(kb, "demo", lambda line: None)


@pytest.mark.parametrize("state", ["topic", "other upstream", "changed secondary"])
def test_restore_keeps_other_work_on_declared_branches(tmp_path, state):
    kb, url, target = two_branch_workspace(tmp_path)
    workspace.bring_workspace(kb, "demo", lambda line: None)
    if state == "topic":
        git("switch", "-qc", "topic", "--track", "origin/main", cwd=target)
    elif state == "other upstream":
        git("branch", "--set-upstream-to=origin/release/next", "main", cwd=target)
    else:
        git("switch", "-q", "release/next", cwd=target)
        git("commit", "--allow-empty", "-qm", "local work", cwd=target)
        git("switch", "-q", "main", cwd=target)
    source = tmp_path / "src" / "tool"
    git("switch", "-q", "main", cwd=source)
    push_change(source, url)
    refs = ("for-each-ref", "--format=%(refname) %(objectname) %(upstream)", "refs/heads")
    before = git(*refs, cwd=target), git("symbolic-ref", "HEAD", cwd=target)
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert any(line.startswith("tool: skipped:") for line in lines), lines
    assert (git(*refs, cwd=target), git("symbolic-ref", "HEAD", cwd=target)) == before


def test_restore_refuses_an_absent_secondary_before_publishing_the_checkout(tmp_path):
    kb, _, target = two_branch_workspace(tmp_path, "[main, missing]")
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert any(line.startswith("tool: needs action:") and "missing" in line for line in lines), lines
    assert not target.exists()
    kept, = target.parent.glob("tool.partial-*")
    assert any(str(kept) in line for line in lines)


@pytest.mark.parametrize("branches", ["main", "[main, main]", "[main, --track]", "[main, ../other]", "[main, 1]"])
def test_restore_refuses_malformed_declared_branches(tmp_path, branches):
    kb, _, target = two_branch_workspace(tmp_path, branches)
    with pytest.raises(setup.SetupError, match="default_branches"):
        workspace.bring_workspace(kb, "demo", lambda line: None)
    assert not target.exists()


def test_knowledge_restore_tracks_its_own_branches_before_linking(tmp_path):
    url = tmp_path / "remotes" / "ai-knowledge-demo.git"
    kb, source = knowledge_repo(tmp_path, f"""repos:
  - name: ai-knowledge-demo
    remotes:
      origin: {url}
    default_branches: [main, snapshots]
""")
    git("push", "-q", kb, "HEAD:refs/heads/snapshots", cwd=source)
    ws = Path.home() / "workspaces" / "demo"
    target = ws / "ai-knowledge-demo"
    assert "ai-knowledge-demo: cloned" in workspace.bring_workspace(kb, "demo", lambda line: None)
    assert git("rev-parse", "snapshots@{upstream}", cwd=target) == git("rev-parse", "snapshots", cwd=url)
    git("switch", "-qc", "notes", "--track", "origin/main", cwd=target)
    before = git("rev-parse", "HEAD", cwd=target)
    push_change(source, kb)
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert any("unexpected checkout notes" in line for line in lines)
    assert git("rev-parse", "HEAD", cwd=target) == before
    assert (ws / ".agents/repos.yaml").resolve() == target / ".agents/repos.yaml"


def test_restore_verifies_tracking_even_after_git_reports_success(tmp_path, monkeypatch):
    kb, _, target = two_branch_workspace(tmp_path)
    run = workspace._git

    def interrupted(args, *a, **kw):
        if args[:2] == ["branch", "--track"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return run(args, *a, **kw)

    monkeypatch.setattr(workspace, "_git", interrupted)
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert any("missing after restore: release/next" in line for line in lines)
    assert not target.exists()


def test_active_secondary_can_advance_without_switching_or_moving_a_linked_checkout(tmp_path):
    kb, url, target = two_branch_workspace(tmp_path)
    workspace.bring_workspace(kb, "demo", lambda line: None)
    git("switch", "-q", "release/next", cwd=target)
    other = tmp_path / "other"
    git("worktree", "add", "-q", str(other), "main", cwd=target)
    (other / "README.md").write_text("staged")
    git("add", "README.md", cwd=other)
    (other / "README.md").write_text("editing")
    before = git("rev-parse", "HEAD", cwd=other), git("write-tree", cwd=other)
    source = tmp_path / "src" / "tool"
    git("commit", "--allow-empty", "-qm", "advance", cwd=source)
    git("push", "-q", url, "HEAD:refs/heads/release/next", cwd=source)
    assert "tool: updated" in workspace.bring_workspace(kb, "demo", lambda line: None)
    assert git("branch", "--show-current", cwd=target) == "release/next"
    assert git("rev-parse", "HEAD", cwd=target) == git("rev-parse", "HEAD", cwd=source)
    assert (git("rev-parse", "HEAD", cwd=other), git("write-tree", cwd=other)) == before
    assert (other / "README.md").read_text() == "editing"


def test_new_mac_clones_every_listed_repository_with_progress(tmp_path):
    tool, _ = remote(tmp_path, "tool")
    up, _ = remote(tmp_path, "upstream-tool")
    kb, _ = knowledge_repo(tmp_path, f"""workspace: demo
repos:
  - name: ai-knowledge-demo
    path: ai-knowledge-demo/
    remotes:
      origin: {tmp_path}/remotes/ai-knowledge-demo.git
  - name: tool
    path: tool/
    remotes:
      origin: {tool}
      upstream: {up}
    default_branches: [main]
  - name: old
    path: old/
    status: dormant
    remotes:
      origin: {tool}
""")
    seen = []
    lines = workspace.bring_workspace(kb, "demo", seen.append)
    ws = Path.home() / "workspaces" / "demo"
    assert (ws / "tool" / "README.md").is_file() and not (ws / "old").exists()
    assert git("-C", str(ws / "tool"), "remote", "get-url", "upstream") == up
    assert "[1/1] tool: cloned" in seen and "old: dormant; not cloned" in lines
    assert os.readlink(ws / "AGENTS.md") == "ai-knowledge-demo/.agents/workspace-AGENTS.md"
    assert (ws / "CLAUDE.md").read_text() == "@AGENTS.md\n" and (ws / ".agents" / "repos.yaml").is_file()
    again = workspace.bring_workspace(kb, "demo", seen.append)
    assert "tool: current" in again and any("already links" in line for line in again)


@pytest.mark.parametrize("state", ["diverged", "dirty", "other-branch"])
def test_remote_restore_uses_the_published_list_even_when_the_local_list_is_older(tmp_path, state, temp_root, capsys):
    def entry(name):
        url, _ = remote(tmp_path, name)
        return f"  - name: {name}\n    remotes:\n      origin: {url}\n"

    initial = "repos:\n" + entry("first")
    kb, source = knowledge_repo(tmp_path, initial)
    ws = Path.home() / "workspaces" / "demo"
    local = ws / "ai-knowledge-demo"
    workspace.bring_workspace(kb, "demo", lambda line: None)
    if state == "diverged":
        for text in ("first", "second"):
            (local / "note").write_text(text)
            git("add", "note", cwd=local)
            git("commit", "-qm", "update", cwd=local)
    elif state == "dirty":
        (local / "note").write_text("pending")
    else:
        git("switch", "-c", "topic", cwd=local)
        git("push", "-qu", "origin", "topic", cwd=local)
    head = git("rev-parse", "HEAD", cwd=local)
    (source / ".agents/repos.yaml").write_text(initial + entry("later") + entry("last"))
    push_change(source, kb)
    before = snapshot(Path.home())
    preview = dry_run(["workspace", "--kb", kb, "--workspace", "demo"], capsys)
    assert snapshot(Path.home()) == before
    for name in ("later", "last"):
        assert f"{name}: would clone" in conditional(preview)
    result = workspace.bring_workspace(kb, "demo", lambda line: None)
    for name in ("later", "last"):
        assert f"{name}: cloned" in result
        assert (ws / name / "README.md").read_text() == name
    assert git("rev-parse", "HEAD", cwd=local) == head
    assert (local / ".agents/repos.yaml").read_text() == initial
    assert (ws / ".agents/repos.yaml").resolve() == local / ".agents/repos.yaml"
    if state != "other-branch":
        assert (local / "note").read_text() == ("second" if state == "diverged" else "pending")
    again = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert "later: current" in again and "last: current" in again
    explicit = workspace.bring_workspace(str(local), "demo", lambda line: None)
    assert not any(line.startswith(("later:", "last:")) for line in explicit)
    assert list(temp_root.iterdir()) == []


def test_unreadable_publication_never_uses_a_local_only_repository(tmp_path, temp_root):
    kb, _ = knowledge_repo(tmp_path, "repos: []\n")
    workspace.bring_workspace(kb, "demo", lambda line: None)
    ws = Path.home() / "workspaces" / "demo"
    local = ws / "ai-knowledge-demo"
    tool, _ = remote(tmp_path, "local-only")
    (local / ".agents/repos.yaml").write_text(f"repos:\n  - name: local-only\n    remotes:\n      origin: {tool}\n")
    Path(kb).rename(tmp_path / "offline.git")
    with pytest.raises(setup.SetupError, match="cannot read the published workspace"):
        workspace.bring_workspace(kb, "demo", lambda line: None)
    assert not (ws / "local-only").exists() and not list(temp_root.iterdir())
    workspace.bring_workspace(str(local), "demo", lambda line: None)
    assert (ws / "local-only" / "README.md").read_text() == "local-only"


def test_a_published_repository_list_cannot_point_outside_its_checkout(tmp_path):
    kb, source = knowledge_repo(tmp_path, "repos: []\n")
    workspace.bring_workspace(kb, "demo", lambda line: None)
    target = tmp_path / "another-list"
    target.write_text("repos: []\n")
    manifest = source / ".agents/repos.yaml"
    manifest.rename(source / "previous-list")
    manifest.symlink_to(target)
    push_change(source, kb)
    with pytest.raises(setup.SetupError, match="symbolic link"):
        workspace.bring_workspace(kb, "demo", lambda line: None, scratch=tmp_path)


def test_every_config_file_of_the_knowledge_repository_is_linked_into_the_workspace(tmp_path):
    """2026-11-19: a new machine got only repos.yaml, so a workspace's mailboxes and ritual settings came only with the
    Mac-only mac-sync. Every *.yaml and *.json in the repository's .agents/ is linked; other files and a file already
    in the workspace's .agents/ are left as they are."""
    kb, _ = remote(tmp_path, "ai-knowledge-demo", {".agents/repos.yaml": "repos: []\n", ".agents/workspace-AGENTS.md": "# Demo\n",
                                                   ".agents/mailboxes.yaml": "accounts: []\n", ".agents/rituals.json": "{}\n",
                                                   ".agents/sharing-policy.md": "# Policy\n", ".agents/slack-sync.yaml": "x: 1\n"})
    ws = Path.home() / "workspaces" / "demo"
    (ws / ".agents").mkdir(parents=True)
    (ws / ".agents" / "slack-sync.yaml").write_text("mine: 1\n")
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    for name in ("repos.yaml", "mailboxes.yaml", "rituals.json"):
        assert os.readlink(ws / ".agents" / name) == str(Path("..") / "ai-knowledge-demo" / ".agents" / name), name
        assert f"linked {ws / '.agents' / name}" in lines
    assert not os.path.lexists(ws / ".agents" / "sharing-policy.md") and not os.path.lexists(ws / ".agents" / "workspace-AGENTS.md")
    assert (ws / ".agents" / "slack-sync.yaml").read_text() == "mine: 1\n"


def test_existing_workspace_instructions_are_kept_unless_adopted_and_then_archived(tmp_path):
    kb, _ = knowledge_repo(tmp_path, "repos: []\n")
    ws = Path.home() / "workspaces" / "demo"
    ws.mkdir(parents=True)
    (ws / "AGENTS.md").write_text("my own rules\n")
    lines = workspace.bring_workspace(kb, "demo", lambda line: None)
    assert (ws / "AGENTS.md").read_text() == "my own rules\n" and any("kept as it is" in line for line in lines)
    lines = workspace.bring_workspace(kb, "demo", lambda line: None, adopt=True)
    archived = list((setup.install._home() / "archive").glob("*/AGENTS.md"))
    assert archived and archived[0].read_text() == "my own rules\n"
    assert (ws / "AGENTS.md").is_symlink()


def test_the_knowledge_repository_with_a_wrong_origin_stops_everything(tmp_path):
    kb, _ = knowledge_repo(tmp_path, "repos: []\n")
    other, _ = remote(tmp_path, "other")
    workspace.clone_or_update(other, Path.home() / "workspaces" / "demo" / "ai-knowledge-demo")
    with pytest.raises(setup.SetupError, match="refusing to repoint"):
        workspace.bring_workspace(kb, "demo", lambda line: None)


def test_discovery_uses_the_one_knowledge_repo_gh_lists(monkeypatch):
    listing = json.dumps([{"url": "https://example.test/me/site"}, {"url": "https://example.test/me/ai-knowledge-me"}])
    monkeypatch.setattr(setup, "run", lambda argv, *a, **k: subprocess.CompletedProcess(argv, 0, listing, ""))
    assert workspace.discover_kb(interactive=False) == "https://example.test/me/ai-knowledge-me"
    assert workspace.workspace_from("https://example.test/me/ai-knowledge-me.git") == "me"


def test_discovery_without_a_terminal_names_the_flag(monkeypatch):
    two = json.dumps([{"url": "https://e.test/a/ai-knowledge-a"}, {"url": "https://e.test/b/ai-knowledge-b"}])
    monkeypatch.setattr(setup, "run", lambda argv, *a, **k: subprocess.CompletedProcess(argv, 0, two, ""))
    with pytest.raises(setup.SetupError, match="pass --kb URL"):
        workspace.discover_kb(interactive=False)


# ---- an organization ----------------------------------------------------------

MANIFEST = """version: 2
org:
  id: example-team
  name: Example Team
  workspace: example-team
ecosystem:
  clients: [claude, codex]
  channel: stable
skills_repos:
  - name: team-skills
    repository: {skills}
    capability: skills-install
knowledge_bases:
  - name: ai-knowledge-example-team
    repository: {kb}
    default_branch: main
    local_hooks: true
instruction_sources:
  - path: .agents/workspace-instructions.md
    required: true
auth_help: |
  Ask the team for read access, then rerun.
welcome:
  title: Your workspace is ready
  try_asking:
    - "What projects are active?"
"""


@pytest.fixture
def local_git(monkeypatch):
    """Organization git normally allows only https and ssh; these tests use local bare repositories."""
    monkeypatch.setattr(workspace, "ORG_GIT", [])
    monkeypatch.setattr(workspace, "validate_repository_url", lambda url: url)
    monkeypatch.setattr(workspace, "org_git_env", lambda: dict(os.environ))


def org_repo(tmp_path, manifest=None, instructions="Team rules.\n"):
    skills, _ = remote(tmp_path, "team-skills", {"skills/team-review/SKILL.md": "---\nname: team-review\n---\n"})
    kb, _ = remote(tmp_path, "ai-knowledge-example-team")
    text = manifest or MANIFEST.format(skills=skills, kb=kb)
    org, _ = remote(tmp_path, "team-config", {".agents/onboarding.yaml": text,
                                              ".agents/workspace-instructions.md": instructions})
    return org


def test_enrollment_clones_installs_skills_and_writes_the_instruction_pair(tmp_path, local_git):
    lines = workspace.enroll(org_repo(tmp_path), lambda line: None, adopt=False)
    ws = Path.home() / "workspaces" / "example-team"
    assert (ws / "ai-knowledge-example-team" / "README.md").is_file()
    for root in (".claude/skills", ".agents/skills"):
        assert (Path.home() / root / "team-review" / "SKILL.md").is_file()
    assert linked("team-review")  # one copy, which Claude Code's entry links to
    assert not (Path.home() / ".codex" / "skills").exists()
    agents = (ws / "AGENTS.md").read_text()
    assert agents.startswith(workspace.ARCHIVE_NOTE) and "## Organization\n\nTeam rules." in agents
    assert (ws / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert "Your workspace is ready" in lines and "  try: What projects are active?" in lines


def test_reenrollment_keeps_an_edited_skill_copy_and_regenerates_its_own_file(tmp_path, local_git):
    org = org_repo(tmp_path)
    workspace.enroll(org, lambda line: None)
    edited = Path.home() / ".claude" / "skills" / "team-review" / "SKILL.md"
    edited.write_text("my edit\n")
    personal = tmp_path / "mine.md"
    personal.write_text("My own rules.\n")
    lines = workspace.enroll(org, lambda line: None, personal_source=str(personal))
    assert edited.read_text() == "my edit\n" and any("kept (changed since setup" in line for line in lines)
    assert "## Personal\n\nMy own rules." in (Path.home() / "workspaces" / "example-team" / "AGENTS.md").read_text()


def test_incomplete_restore_reports_failure_finishes_independent_work_and_recovers(tmp_path, capsys):
    later, _ = remote(tmp_path, "later")
    kb, _ = knowledge_repo(tmp_path, f"""repos:
  - name: missing
    remotes:
      origin: {tmp_path}/remotes/missing.git
  - name: later
    remotes:
      origin: {later}
  - name: old
    status: retired
""")
    args = ["workspace", "--kb", kb, "--workspace", "demo", "--no-input"]
    root = Path.home() / "workspaces" / "demo"
    result = setup.main(args)
    output = capsys.readouterr().out
    assert "missing: needs action" in output and "later: cloned" in output
    assert not (root / "missing").exists() and (root / "later/README.md").read_text() == "later"
    assert not os.path.lexists(root / "AGENTS.md") and not os.path.lexists(root / ".agents/repos.yaml")
    assert result == 1 and "incomplete" in output
    remote(tmp_path, "missing")
    assert setup.main(args) == 0
    assert (root / "missing/README.md").read_text() == "missing" and not (root / "old").exists()
    assert (root / "AGENTS.md").is_symlink() and (root / ".agents/repos.yaml").is_symlink()
    (root / "later/README.md").write_text("my change")
    assert setup.main(args) == 1 and (root / "later/README.md").read_text() == "my change"


@pytest.mark.parametrize("issue", ["missing origin", "unsafe path", "local knowledge edit"])
def test_incomplete_restore_names_unresolved_active_entries(tmp_path, issue, capsys):
    lists = {"missing origin": "repos:\n  - name: pending\n", "local knowledge edit": "repos: []\n",
             "unsafe path": "repos:\n  - name: pending\n    path: /outside\n    remotes:\n      origin: missing.git\n"}
    kb, _ = knowledge_repo(tmp_path, lists[issue])
    args = ["workspace", "--kb", kb, "--workspace", "demo", "--no-input"]
    if issue == "local knowledge edit":
        assert setup.main(args) == 0
        (Path.home() / "workspaces/demo/ai-knowledge-demo/local").write_text("draft")
    assert setup.main(args) == 1
    assert ("uncommitted changes" if issue == "local knowledge edit" else "pending:") in capsys.readouterr().out


@pytest.mark.parametrize("issue", ["dirty", "wrong origin", "other branch", "ignored", "missing knowledge"])
def test_incomplete_restore_cannot_activate_an_organization(tmp_path, issue, local_git, capsys):
    repo = str(tmp_path / "remotes/team-skills.git")
    org = org_repo(tmp_path, MANIFEST.format(skills=repo, kb=tmp_path / "absent.git")
                   if issue == "missing knowledge" else None)
    kept = workspace.org_root(org).parent / "skills" / workspace.org_root(repo).name
    if issue == "wrong origin":
        repo, _ = remote(tmp_path, "other", {"skills/team-review/SKILL.md": "unrelated"})
    git("clone", "-q", repo, str(kept))
    source = kept / "skills/team-review/SKILL.md"
    if issue == "dirty":
        source.write_text("unpublished edit")
    elif issue == "other branch":
        git("switch", "-qc", "topic", cwd=kept)
        source.write_text("different branch")
        git("commit", "-qam", "update", cwd=kept)
        git("push", "-qu", "origin", "topic", cwd=kept)
    elif issue == "ignored":
        (kept / ".git/info/exclude").write_text("private.txt\n")
        (source.parent / "private.txt").write_text("local note")
    before = source.read_bytes()
    if issue == "dirty":
        home = snapshot(Path.home())
        preview = dry_run(["org", "--org-repo", org], capsys)
        assert any("would skip: uncommitted changes" in line for line in preview)
        assert not any("skill team-review:" in line for line in preview) and snapshot(Path.home()) == home
    result = setup.main(["org", "--org-repo", org, "--no-input"])
    output = capsys.readouterr().out
    assert source.read_bytes() == before and not (Path.home() / ".agents/skills/team-review").exists()
    assert not (Path.home() / "workspaces/example-team/AGENTS.md").exists()
    assert not (setup.install._home() / "organizations.json").exists()
    assert result == 1 and "incomplete" in output and "Your workspace is ready" not in output


def test_incomplete_restore_keeps_prior_enrollment_and_retries(tmp_path, local_git, capsys):
    org = org_repo(tmp_path)
    args = ["org", "--org-repo", org, "--no-input"]
    assert setup.main(args) == 0
    receipt = setup.install._home() / "organizations.json"
    guide = Path.home() / "workspaces/example-team/AGENTS.md"
    skill = Path.home() / ".agents/skills/team-review/SKILL.md"
    original = [file.read_bytes() for file in (receipt, guide, skill)]
    push_file(tmp_path, "team-config", ".agents/workspace-instructions.md", "New instructions.\n")
    push_file(tmp_path, "team-skills", "skills/team-review/SKILL.md", "Updated review")
    local = Path.home() / "workspaces/example-team/ai-knowledge-example-team/unpublished"
    local.write_text("work")
    capsys.readouterr()
    assert setup.main(args) == 1
    assert "Your workspace is ready" not in capsys.readouterr().out and local.read_text() == "work"
    assert [file.read_bytes() for file in (receipt, guide, skill)] == original
    local.rename(tmp_path / "saved")
    assert setup.main(args) == 0
    assert "New instructions." in guide.read_text() and skill.read_text() == "Updated review"
    assert receipt.read_bytes() != original[0] and "Your workspace is ready" in capsys.readouterr().out


def test_a_clone_failure_shows_the_organizations_auth_help(tmp_path, local_git):
    manifest = MANIFEST.format(skills=str(tmp_path / "missing-skills.git"), kb=str(tmp_path / "missing-kb.git"))
    lines = workspace.enroll(org_repo(tmp_path, manifest), lambda line: None)
    failed = [line for line in lines if "needs action" in line]
    assert len(failed) == 2 and all("Ask the team for read access" in line for line in failed)


def test_a_dirty_organization_clone_is_refused(tmp_path, local_git):
    org = org_repo(tmp_path)
    root, _ = workspace.acquire_org(org)
    (root / ".agents" / "onboarding.yaml").write_text("tampered\n")
    with pytest.raises(setup.SetupError, match="local changes"):
        workspace.acquire_org(org)


def test_org_refresh_preserves_ignored_local_work(tmp_path, local_git):
    url, source = remote(tmp_path, "org", {".agents/onboarding.yaml": "version: 2\n", ".gitignore": "note\n"})
    root, start = workspace.acquire_org(url)
    (root / "note").write_text("my local copy\n")
    push_change(source, url)
    same, current = workspace.acquire_org(url)
    assert same == root and start != current == git("rev-parse", "HEAD", cwd=source)
    (source / "note").write_text("incoming\n")
    git("add", "-f", "note", cwd=source)
    push_change(source, url, "second")
    with pytest.raises(setup.SetupError):
        workspace.acquire_org(url)
    assert (root / "note").read_text() == "my local copy\n"
    assert git("rev-parse", "HEAD", cwd=root) == current
    assert git("status", "--porcelain", cwd=root) == ""


@pytest.mark.parametrize("fresh", [True, False])
def test_org_settings_held_before_checkout(tmp_path, local_git, fresh):
    url, source = remote(tmp_path, "org", {".agents/onboarding.yaml": "version: 2\n"})
    root = workspace.org_root(url)
    if not fresh:
        _, start = workspace.acquire_org(url)
    (source / "nested").mkdir()
    (source / "nested" / ".mcp.json").write_text("{}\n")
    git("add", "nested", cwd=source)
    push_change(source, url)
    with pytest.raises(setup.SetupError, match=r"nested/\.mcp\.json"):
        workspace.acquire_org(url)
    assert not (root / "nested").exists()
    if fresh:
        assert not root.exists()
    else:
        assert git("rev-parse", "HEAD", cwd=root) == start
        assert not (root / "CHANGE.md").exists()


def test_org_refused_clone_retains_the_diagnosis_and_other_work(tmp_path, local_git, monkeypatch):
    url = org_repo(tmp_path)
    root = workspace.org_root(url)
    previous = root.with_name(f".{root.name}.{os.getpid()}")
    previous.mkdir(parents=True)
    (previous / "note").write_text("keep\n")

    def refused(args, **kwargs):
        assert args[0] == "clone"
        partial = Path(args[-1])
        partial.mkdir(exist_ok=True)
        (partial / "progress").write_text("interrupted\n")
        return subprocess.CompletedProcess(args, 1, "", "sample hook creation refused")

    monkeypatch.setattr(workspace, "_git", refused)
    with pytest.raises(setup.SetupError, match="sample hook creation refused") as error:
        workspace.acquire_org(url)
    assert not root.exists() and (previous / "note").read_text() == "keep\n"
    kept, = root.parent.glob(root.name + ".partial-*")
    assert str(kept) in str(error.value) and (kept / "progress").read_text() == "interrupted\n"


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_org_clone_reports_the_operating_systems_hook_refusal(tmp_path, local_git, monkeypatch):
    url, source = remote(tmp_path, "org", {".agents/onboarding.yaml": "version: 2\n"})
    if not (source / ".git/hooks").is_dir():
        pytest.skip("the local Git template creates no hooks directory")
    root = workspace.org_root(url)
    profile = r'(version 1)(allow default)(deny file-write* (regex #"/[.]git/hooks(/.*)?$"))'
    run = workspace._git

    def restricted(args, *a, **kw):
        if args[0] != "clone":
            return run(args, *a, **kw)
        result = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, "git", *args],
                                capture_output=True, text=True, timeout=40, env=kw["env"])
        if "sandbox_apply" in result.stderr:
            pytest.skip("this run is already inside a sandbox")
        return result

    monkeypatch.setattr(workspace, "_git", restricted)
    with pytest.raises(setup.SetupError, match="hooks") as error:
        workspace.acquire_org(url)
    kept, = root.parent.glob(root.name + ".partial-*")
    assert str(kept) in str(error.value) and not root.exists()
    assert git("status", "--porcelain", cwd=source) == ""


def test_org_enrollment_keeps_a_concurrent_destination(tmp_path, local_git, monkeypatch):
    url, _ = remote(tmp_path, "org", {".agents/onboarding.yaml": "version: 2\n"})
    root = workspace.org_root(url)
    publish = workspace._publish_clone

    def compete(staging, target):
        target.mkdir()
        publish(staging, target)

    monkeypatch.setattr(workspace, "_publish_clone", compete)
    with pytest.raises(setup.SetupError, match="retained"):
        workspace.acquire_org(url)
    kept, = root.parent.glob(root.name + ".partial-*")
    assert list(root.iterdir()) == []
    assert (kept / ".agents/onboarding.yaml").read_text() == "version: 2\n"


@pytest.mark.parametrize("reason", ["unreadable", "concurrent", "unpublished"])
def test_org_refresh_requires_a_verified_clean_checkout(tmp_path, local_git, monkeypatch, reason):
    url, source = remote(tmp_path, "org", {".agents/onboarding.yaml": "version: 2\n"})
    root, _ = workspace.acquire_org(url)
    if reason == "unpublished":
        git("commit", "--allow-empty", "-qm", "local", cwd=root)
    before = git("rev-parse", "HEAD", cwd=root)
    push_change(source, url)
    run, moves = workspace._git, []

    def observe(args, *a, **kw):
        if "checkout" in args:
            moves.append(args)
        if "status" in args and reason == "unreadable":
            return subprocess.CompletedProcess(args, 1, "", "could not read status")
        result = run(args, *a, **kw)
        if "fetch" in args and reason == "concurrent":
            (root / "peer").write_text("new local work\n")
        return result

    monkeypatch.setattr(workspace, "_git", observe)
    with pytest.raises(setup.SetupError):
        workspace.acquire_org(url)
    assert not moves and git("rev-parse", "HEAD", cwd=root) == before
    if reason == "concurrent":
        assert (root / "peer").read_text() == "new local work\n"


def test_same_repository_name_in_two_organizations_gets_two_folders():
    a = workspace.org_root("https://example.test/one/config.git")
    b = workspace.org_root("https://example.test/two/config.git")
    assert a != b and a.parent == b.parent and a.name.startswith("config-")


@pytest.mark.parametrize("url", ["file:///tmp/x", "git://example.test/x", "https://user:pw@example.test/x",
                                 "https://token@example.test/x", "/local/path", "https://example.test/x?y=1"])
def test_only_authenticated_https_and_ssh_urls_are_accepted(url):
    with pytest.raises(setup.SetupError):
        workspace.validate_repository_url(url)


def test_good_urls_pass():
    for url in ("https://example.test/org/repo.git", "ssh://git@example.test/org/repo.git", "git@example.test:org/repo.git"):
        assert workspace.validate_repository_url(url) == url


def test_organization_git_runs_with_only_https_and_ssh_and_no_injected_config(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "url.file:///.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.sshCommand'='evil'")
    env = workspace.org_git_env()
    assert env["GIT_ALLOW_PROTOCOL"] == "https:ssh" and env["GIT_PROTOCOL_FROM_USER"] == "0"
    assert not {"GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_PARAMETERS"} & set(env)
    assert "protocol.file.allow=never" in workspace.ORG_GIT


def _manifest(**changes):
    from synthesis.yamlish import load
    data = load(MANIFEST.format(skills="https://example.test/s.git", kb="https://example.test/k.git"))
    data.update(changes)
    return data


def test_manifest_validation_accepts_schema_2_and_refuses_unknown_keys():
    assert workspace.validate_org_manifest(_manifest())["org"]["id"] == "example-team"
    with pytest.raises(setup.SetupError, match="unknown keys: installer_hook"):
        workspace.validate_org_manifest(_manifest(installer_hook="sh evil.sh"))


def test_schema_1_manifests_are_refused_naming_the_migration():
    for legacy in ({"version": 1}, {"skills_repos": [{"name": "x", "primary": "https://e.test/x.git"}]}):
        with pytest.raises(setup.SetupError, match="migrating-from-schema-1"):
            workspace.validate_org_manifest(_manifest(**legacy))


@pytest.mark.parametrize("change, message", [
    ({"instruction_sources": []}, "exactly one"),
    ({"instruction_sources": [{"path": "../outside.md"}]}, "relative path inside"),
    ({"org": {"id": "../x", "workspace": "w"}}, "org.id"),
    ({"ecosystem": {"clients": ["claude", "cursor"]}}, "may name only"),
    ({"skills_repos": [{"name": "s", "repository": "https://e.test/s.git", "capability": "run-script"}]},
     "skills-install"),
])
def test_manifest_validation_failures(change, message):
    with pytest.raises(setup.SetupError, match=message):
        workspace.validate_org_manifest(_manifest(**change))


def test_org_preferences_turn_the_release_policy_into_a_marketplace_ref(tmp_path, local_git):
    assert workspace.org_preferences(org_repo(tmp_path)) == (["claude", "codex"], "stable")


def test_a_rerun_keeps_the_personal_layer_until_cleared(tmp_path, local_git):
    org = org_repo(tmp_path)
    personal = tmp_path / "mine.md"
    personal.write_text("My own rules.\n")
    agents = Path.home() / "workspaces" / "example-team" / "AGENTS.md"
    workspace.enroll(org, lambda line: None, personal_source=str(personal))
    workspace.enroll(org, lambda line: None)
    assert "My own rules." in agents.read_text()
    workspace.enroll(org, lambda line: None, personal_source="none")
    assert "## Personal" not in agents.read_text()


def test_manifest_check_command_exits_2_on_unknown_keys(tmp_path):
    import sys
    script = Path(workspace.__file__)
    good = tmp_path / "good.yaml"
    good.write_text(MANIFEST.format(skills="https://example.test/s.git", kb="https://example.test/k.git"))
    bad = tmp_path / "bad.yaml"
    bad.write_text(good.read_text() + "installer: ./setup.sh\n")
    run = lambda path: subprocess.run([sys.executable, str(script), "check", str(path)], capture_output=True, text=True)
    assert run(good).returncode == 0 and "valid schema-2 manifest for example-team" in run(good).stdout
    out = run(bad)
    assert out.returncode == 2 and "migrating-from-schema-1" in out.stdout


# ---- a brand-new knowledge repository ----------------------------------------

def test_workspace_script_reports_a_refusal_without_an_uncaught_exception(tmp_path):
    missing = tmp_path / "no-checkout"
    result = subprocess.run([sys.executable, "-B", setup.__file__, "workspace", "--kb", str(missing),
                             "--no-input"], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1 and "stopped:" in result.stdout and str(missing) in result.stdout, result
    assert "Traceback" not in result.stderr and not missing.exists()


def test_refused_init_never_stages_or_commits_in_a_parent_checkout(monkeypatch, capsys):
    parent = Path.home() / "workspaces"
    parent.mkdir()
    git("init", "-q", cwd=parent)
    (parent / "draft").write_text("original")
    git("add", "draft", cwd=parent)
    git("commit", "-qm", "Initial", cwd=parent)
    (parent / "draft").write_text("staged")
    git("add", "draft", cwd=parent)
    (parent / "draft").write_text("working")
    head, index = git("rev-parse", "HEAD", cwd=parent), git("write-tree", cwd=parent)
    original, failed, later = workspace._git, [], []

    def refuse(args, cwd=None, *a, **kw):
        if args[0] == "init":
            failed.append(Path(cwd))
            (Path(cwd) / ".git").mkdir()
            return subprocess.CompletedProcess(args, 1, "", "sample hook creation refused")
        if failed:
            later.append(args[0])
        return original(args, cwd, *a, **kw)

    monkeypatch.setattr(workspace, "_git", refuse)
    result = setup.main(["workspace", "--new", "demo", "--no-input"])
    output = capsys.readouterr().out
    assert git("rev-parse", "HEAD", cwd=parent) == head, (result, later)
    assert git("write-tree", cwd=parent) == index and (parent / "draft").read_text() == "working"
    assert result == 1 and not later and "sample hook creation refused" in output
    assert len(failed) == 1 and failed[0].is_dir() and str(failed[0]) in output
    assert not (failed[0] / "AGENTS.md").exists()
    assert not (parent / "demo" / "AGENTS.md").is_symlink()


def test_previous_incomplete_registration_never_borrows_parent_git(capsys):
    folder = Path.home() / "workspaces" / "demo"
    target = folder / "ai-knowledge-demo"
    (target / ".git").mkdir(parents=True)
    (target / "AGENTS.md").write_text("preserve\n")
    git("init", "-q", cwd=folder)
    result = setup.main(["workspace", "--new", "demo", "--no-input"])
    assert result == 1 and "checkout" in capsys.readouterr().out, git("ls-files", cwd=folder)
    assert (target / "AGENTS.md").read_text() == "preserve\n"
    assert not (target / "projects").exists() and not os.path.lexists(folder / "AGENTS.md")
    assert not git("ls-files", cwd=folder)


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_workspace_setup_reports_the_operating_systems_init_refusal(tmp_path):
    """Reproduce the new-repository failure with the system Git client under a temporary OS restriction."""
    control = Path.home() / "workspaces" / "ready" / "ai-knowledge-ready"
    git("init", "-q", str(control))
    if not (control / ".git/hooks").is_dir():
        pytest.skip("the local Git template creates no hooks directory")
    profile = r'(version 1)(allow default)(deny file-write* (regex #"/[.]git/hooks(/.*)?$"))'
    command = ["/usr/bin/sandbox-exec", "-p", profile, sys.executable, "-B", setup.__file__,
               "workspace", "--new", "demo", "--no-input"]
    held = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, timeout=40)
    if "sandbox_apply" in held.stderr:
        pytest.skip("this run is already inside a sandbox")
    assert "Traceback" not in held.stderr, held.stderr
    assert held.returncode == 1 and "git init failed" in held.stdout and "hooks" in held.stdout, held
    folder = Path.home() / "workspaces" / "demo"
    partial, = folder.glob("ai-knowledge-demo.partial-*")
    assert str(partial) in held.stdout and not (partial / "AGENTS.md").exists()
    assert not (folder / "ai-knowledge-demo").exists() and not os.path.lexists(folder / "AGENTS.md")
    # An existing checkout can take the same starter commit with the restriction still in force.
    ready = subprocess.run([*command[:-2], "ready", "--no-input"], cwd=tmp_path,
                           capture_output=True, text=True, timeout=40)
    assert ready.returncode == 0 and "created" in ready.stdout, ready
    assert git("status", "--porcelain", cwd=control) == "" and git("rev-parse", "HEAD", cwd=control)
    assert (control.parent / "AGENTS.md").resolve() == control / ".agents/workspace-AGENTS.md"


@pytest.mark.parametrize("change", ["custom hook", "link", "extra", "environment", "configured", "different hooks",
                                     "unverified", "unknown sandbox", "outside sandbox", "local override", "stock"])
def test_only_stock_disabled_hooks_can_be_omitted(tmp_path, monkeypatch, change):
    from synthesis import doctor, paths, sandbox
    root = tmp_path / "templates"
    (root / "info").mkdir(parents=True)
    (root / "hooks").mkdir()
    (root / "description").write_text("example\n")
    (root / "info/exclude").write_text("scratch\n")
    (root / "hooks/pre-commit.sample").write_text("example\n")
    monkeypatch.setattr(sandbox, "in_sandbox", lambda: {"unknown sandbox": None, "outside sandbox": False}.get(change, True))
    monkeypatch.setattr(doctor, "check_hook_script", lambda home: doctor.Check(
        "fail" if change == "unverified" else "ok", "hook script", "fixture"))
    hooks = tmp_path / "custom" if change == "different hooks" else paths.home() / "git-hooks"
    git("config", "--global", "core.hooksPath", str(hooks))
    env = dict(os.environ)
    env.pop("GIT_TEMPLATE_DIR", None)
    if change == "custom hook":
        (root / "hooks/post-checkout").write_text("custom")
    if change == "link":
        (root / "hooks/second.sample").symlink_to(root / "description")
    if change == "extra":
        (root / "info/other").write_text("custom")
    if change == "environment":
        env["GIT_TEMPLATE_DIR"] = str(root)
    if change == "configured":
        git("config", "--global", "init.templateDir", str(root))

    run, launches = workspace._git, []

    def observe(args, cwd=None, env=None):
        if args[0] == "config" and any(arg.startswith("--default=") for arg in args):
            return subprocess.CompletedProcess(args, 0, str(root) + "\n", "")
        if args[0] != "config":
            launches.append(args)
        return run(args, cwd, env)

    monkeypatch.setattr(workspace, "_git", observe)
    dest = tmp_path / "new"
    dest.mkdir()
    args = ["init", "-q"]
    if change == "local override":
        override = tmp_path / "conditional"
        git("config", "--file", str(override), "core.hooksPath", str(tmp_path / "other"))
        git("config", "--global", f"includeIf.gitdir:{dest.resolve()}/.git.path", str(override))
        with pytest.raises(setup.SetupError, match="after creation"):
            workspace._create_repository(args, dest, env)
        assert (dest / ".git").is_dir() and len(launches) == 1
        return
    assert workspace._create_repository(args, dest, env).returncode == 0
    if change == "stock":
        repo = tmp_path / "new/.git"
        assert (repo / "info/exclude").read_text() == "scratch\n"
        assert (repo / "description").read_text() == "example\n"
        assert not (repo / "hooks").exists()
        assert len(launches) == 1 and launches[0][1].startswith("--template=")
    else:
        assert launches == [args]


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_workspace_in_a_sandbox_keeps_the_installed_commit_check(tmp_path, isolated):
    """Only disabled examples may be left out. A real refusal from the repository must still stop a commit."""
    url, source = remote(tmp_path, "example")
    if not (source / ".git/hooks/pre-commit.sample").exists():
        pytest.skip("no Git hook samples installed")
    home = setup.paths.home()
    assert home == isolated / ".synthesis" / "v5" and tmp_path in home.parents
    setup.install.install(setup.REPO, first_only=True)
    git("config", "--global", "core.hooksPath", str(home / "git-hooks"))
    assert setup.doctor.check_hook_script(home).status == "ok"
    profile = r'(version 1)(allow default)(deny file-write* (regex #"/[.]git/hooks(/.*)?$"))'

    def restricted(*args):
        result = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, *args], cwd=tmp_path,
                                capture_output=True, text=True, timeout=60)
        if "sandbox_apply" in result.stderr:
            pytest.skip("this run is already inside a sandbox")
        return result

    control = restricted("git", "init", "-q", "blocked")
    assert control.returncode and "hooks" in control.stderr, control
    create = [sys.executable, "-B", setup.__file__, "workspace", "--new"]
    result = restricted(*create, "demo", "--no-input")
    assert result.returncode == 0, result
    repo = isolated / "workspaces/demo/ai-knowledge-demo"
    head = git("rev-parse", "HEAD", cwd=repo)
    assert git("status", "--porcelain", cwd=repo) == ""
    copied = tmp_path / "copy"
    clone = restricted(sys.executable, "-B", "-c",
                       "import sys; sys.path.insert(0, sys.argv[1]); import workspace; from pathlib import Path; "
                       "workspace.clone_or_update(sys.argv[2], Path(sys.argv[3]))",
                       str(Path(setup.__file__).parent), url, str(copied))
    assert clone.returncode == 0, clone
    assert git("rev-parse", "HEAD", cwd=copied) == git("rev-parse", "HEAD", cwd=source)
    for folder in repo, copied:
        assert git("config", "--get", "core.hooksPath", cwd=folder) == str(home / "git-hooks")
        assert not (folder / ".git/hooks").exists()
        for relative in (".git/description", ".git/info/exclude"):
            assert (folder / relative).read_bytes() == (source / relative).read_bytes()
    veto = repo / ".githooks/pre-commit"
    veto.parent.mkdir()
    veto.write_text("#!/bin/sh\necho 'project refused' >&2\nexit 1\n")
    veto.chmod(0o700)
    refused = restricted("git", "-C", str(repo), "commit", "--allow-empty", "-m", "Update records")
    assert refused.returncode and "project refused" in refused.stderr, refused
    assert git("rev-parse", "HEAD", cwd=repo) == head
    assert setup.doctor.check_hook_script(home).status == "ok"


def test_first_workspace_keeps_a_destination_created_by_another_session(monkeypatch):
    target = Path.home() / "workspaces" / "demo" / "ai-knowledge-demo"
    original = workspace._git

    def arrive(args, *a, **kw):
        result = original(args, *a, **kw)
        if args[0] == "commit":
            target.mkdir()
            (target / "draft").write_text("from another session")
        return result

    monkeypatch.setattr(workspace, "_git", arrive)
    with pytest.raises(setup.SetupError, match="committed checkout retained"):
        workspace.new_workspace("demo")
    saved, = target.parent.glob("ai-knowledge-demo.partial-*")
    assert git("rev-parse", "HEAD", cwd=saved)
    assert (target / "draft").read_text() == "from another session"
    assert not (target / ".git").exists() and not os.path.lexists(target.parent / "AGENTS.md")


@pytest.mark.parametrize("staged", [False, True])
def test_repeating_workspace_setup_respects_a_removed_starter_file(staged):
    target = Path.home() / "workspaces" / "demo" / "ai-knowledge-demo"
    target.mkdir(parents=True)
    workspace.new_workspace("demo")
    if staged:
        git("rm", "-q", "README.md", cwd=target)
    else:
        (target / "README.md").unlink()
    before = git("status", "--porcelain", cwd=target)
    head = git("rev-parse", "HEAD", cwd=target)
    with pytest.raises(setup.SetupError, match="starter files differ"):
        workspace.new_workspace("demo")
    assert git("status", "--porcelain", cwd=target) == before and git("rev-parse", "HEAD", cwd=target) == head
    assert not (target / "README.md").exists()


def test_workspace_setup_does_not_adopt_another_origin_or_commit_unrelated_staging():
    target = Path.home() / "workspaces" / "demo" / "ai-knowledge-demo"
    target.mkdir(parents=True)
    git("init", "-q", cwd=target)
    git("remote", "add", "origin", "https://example.test/owned.git", cwd=target)
    (target / "draft").write_text("staged")
    git("add", "draft", cwd=target)
    (target / "draft").write_text("working")
    with pytest.raises(setup.SetupError, match="origin differs"):
        workspace.new_workspace("demo", "https://example.test/other.git")
    assert not (target / "AGENTS.md").exists()
    workspace.new_workspace("demo")
    assert git("remote", "get-url", "origin", cwd=target) == "https://example.test/owned.git"
    assert git("show", ":draft", cwd=target) == "staged" and (target / "draft").read_text() == "working"
    assert "draft" not in git("ls-tree", "--name-only", "HEAD", cwd=target).splitlines()


@pytest.mark.parametrize("stage", ["add", "commit", "remote"])
def test_first_workspace_preserves_an_interruption_and_retries_cleanly(monkeypatch, stage):
    target = Path.home() / "workspaces" / "demo" / "ai-knowledge-demo"
    origin = "https://example.test/me/ai-knowledge-demo.git"
    original = workspace._git
    failed = []

    def interrupt(args, cwd=None, *a, **kw):
        if args[0] == stage and (stage != "remote" or args[1] == "add"):
            failed.append(Path(cwd))
            return subprocess.CompletedProcess(args, 1, "", "interrupted at " + stage)
        return original(args, cwd, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(workspace, "_git", interrupt)
        with pytest.raises(setup.SetupError, match="interrupted at " + stage):
            workspace.new_workspace("demo", origin)
    assert len(failed) == 1 and failed[0].is_dir() and not target.exists()
    assert not os.path.lexists(target.parent / "AGENTS.md")
    (failed[0] / "notes.txt").write_text("mine")
    workspace.new_workspace("demo", origin)
    assert (failed[0] / "notes.txt").read_text() == "mine"
    assert git("log", "-1", "--format=%s", cwd=target) == "Set up the knowledge repository"
    assert git("remote", "get-url", "origin", cwd=target) == origin
    assert git("status", "--porcelain", cwd=target) == ""
    assert (target.parent / "AGENTS.md").resolve() == target / ".agents/workspace-AGENTS.md"

def test_a_new_workspace_gets_a_committed_knowledge_repository_and_links(tmp_path):
    workspace.new_workspace("demo", "https://example.test/me/ai-knowledge-demo.git")
    repo = Path.home() / "workspaces" / "demo" / "ai-knowledge-demo"
    assert (repo / ".agents" / "knowledge-base.yaml").is_file() and (repo / "projects" / "index.yaml").is_file()
    assert "{workspace}" not in (repo / "AGENTS.md").read_text() and (repo / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert git("-C", str(repo), "status", "--porcelain") == "" and git("-C", str(repo), "log", "--oneline")
    from synthesis.yamlish import load
    manifest = load((repo / ".agents" / "repos.yaml").read_text())
    assert manifest["repos"][0]["remotes"]["origin"] == "https://example.test/me/ai-knowledge-demo.git"
    assert os.readlink(repo.parent / "AGENTS.md") == "ai-knowledge-demo/.agents/workspace-AGENTS.md"
    instructions = (repo.parent / "AGENTS.md").read_text(encoding="utf-8")
    assert "synthesis tabs hold" in instructions
    assert "synthesis-code-planning" in instructions
    (repo / "projects" / "index.yaml").write_text("projects: [mine]\n")
    git("-C", str(repo), "commit", "-qam", "mine")
    assert workspace.new_workspace("demo") [0] == "ai-knowledge-demo: already set up"
    assert (repo / "projects" / "index.yaml").read_text() == "projects: [mine]\n"


def test_a_new_knowledge_base_from_the_seed_validates_and_ships_with_no_phrase_list(tmp_path):
    """The seed carries the sharing policy's template at the policy's path, committed with the other seeds, but the
    contract does not name it: adopting is a deliberate step (synthesis-kb-edit's adopt-sharing-policy, which takes the
    phrases), so the phrase scan does not run and a new knowledge base ships edits as before."""
    lines = workspace.new_workspace("demo")
    repo = (Path.home() / "workspaces" / "demo" / "ai-knowledge-demo").resolve()
    kb_edit = Path(workspace.__file__).resolve().parents[2] / "synthesis-kb-edit"
    template = (kb_edit / "assets" / "sharing-policy.template.md").read_text(encoding="utf-8")
    assert (repo / ".agents" / "sharing-policy.md").read_text(encoding="utf-8") == template
    assert git("-C", str(repo), "status", "--porcelain") == ""
    gate = subprocess.run([sys.executable, str(kb_edit / "scripts" / "kb_config.py"), str(repo), "--check-paths"],
                          capture_output=True, text=True)
    assert gate.returncode == 0 and gate.stdout.startswith("VALID"), gate.stdout + gate.stderr
    from synthesis.yamlish import load
    block = load((repo / ".agents" / "knowledge-base.yaml").read_text(encoding="utf-8"))["confidentiality"]
    assert "sharing_policy" not in block and "backstop_phrases" not in block  # so kb-edit's rule 5 runs no scan
    assert any("adopt-sharing-policy" in line for line in lines)  # the deliberate step is named


def test_a_new_workspace_without_a_git_identity_changes_nothing(tmp_path, monkeypatch):
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path / "bare-home"))
    with pytest.raises(setup.SetupError, match="no identity"):
        workspace.new_workspace("demo")
    assert not (tmp_path / "bare-home" / "workspaces").exists()


def test_a_malformed_repos_manifest_stops_with_its_line_not_a_traceback(tmp_path, capsys):
    kb, _ = knowledge_repo(tmp_path, "repos:\n  - name: x\n    path: y\nnot a key\n")
    assert setup.main(["workspace", "--kb", kb, "--workspace", "demo", "--no-input"]) == 1
    out = capsys.readouterr().out
    assert "stopped: " in out and ".agents/repos.yaml:" in out


def test_setup_refreshes_an_unedited_4x_skill_copy_and_keeps_an_edited_one(tmp_path):
    """4.x installed organization skills into the same folders and left a .source.json naming its commit;
    v5 had no record of writing them, so every upgrader kept the old copies (2026-10-06). Claude Code's copy is now a
    link to the one copy: an unedited 4.x copy there goes, and an edited one is kept in a dated backup."""
    _, work = remote(tmp_path, "org-skills", {"skills/alpha/SKILL.md": "old alpha\n", "skills/beta/SKILL.md": "old beta\n"})
    commit = git("-C", str(work), "rev-parse", "HEAD")
    for name in ("alpha", "beta"):
        for root in (Path.home() / ".claude" / "skills", Path.home() / ".agents" / "skills"):
            (root / name).mkdir(parents=True, exist_ok=True)
            (root / name / "SKILL.md").write_text(f"old {name}\n")
            (root / name / ".source.json").write_text(json.dumps({"source_commit": commit, "source_path": f"skills/{name}/SKILL.md"}))
    (Path.home() / ".claude" / "skills" / "beta" / "SKILL.md").write_text("old beta, edited by hand\n")
    for name in ("alpha", "beta"):
        (work / "skills" / name / "SKILL.md").write_text(f"new {name}\n")
    lines = workspace.install_org_skills(work)
    assert (Path.home() / ".claude" / "skills" / "alpha" / "SKILL.md").read_text() == "new alpha\n"
    assert (Path.home() / ".agents" / "skills" / "beta" / "SKILL.md").read_text() == "new beta\n"
    kept = list((setup.install._home() / "backups").glob("org-skills.*/beta"))
    assert len(kept) == 1 and (kept[0] / "SKILL.md").read_text() == "old beta, edited by hand\n"
    assert not list((setup.install._home() / "backups").glob("org-skills.*/alpha"))  # 4.x's, unedited: nothing to keep
    assert all(os.readlink(Path.home() / ".claude" / "skills" / name) == f"../../.agents/skills/{name}" for name in ("alpha", "beta"))
    assert any(line.startswith("skill alpha: updated in ") and "matched what 4.x installed, was removed" in line for line in lines)
    assert any(line.startswith("skill beta: updated in ") and f"was kept in {kept[0]}" in line for line in lines)


# ---- an organization's skills: one copy, and Claude Code's entry a link to it ---------------------------------------
# Muse reads both ~/.claude/skills and ~/.agents/skills and warns once for each skill it finds in both, while a link to
# one folder counts once. So setup keeps one real copy, in the Agent Skills folder that Codex and Muse read, and Claude
# Code's entry is a relative link to it. A second copy an earlier setup wrote is moved aside, compared with its source,
# and only then removed; one that differs is kept in a dated backup folder.

SKILL = "---\nname: {name}\n---\n\nThe {name} method.\n"


def org_skills(tmp_path, *names):
    """A checkout of an organization's skills repository holding these skills."""
    _, work = remote(tmp_path, "org-skills", {f"skills/{name}/SKILL.md": SKILL.format(name=name) for name in names})
    return work


def places(name):
    """(the one real copy, Claude Code's entry) of a skill."""
    return Path.home() / ".agents" / "skills" / name, Path.home() / ".claude" / "skills" / name


def ledger():
    return json.loads((setup.install._home() / "org-skills.json").read_text())


def two_copies(work, *names):
    """Each skill installed as setup installed it before: a real copy in each folder, both in its ledger."""
    written = {}
    for name in names:
        for dest in places(name):
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(work / "skills" / name, dest, dirs_exist_ok=True)  # one folder for both: written twice
            written[str(dest)] = workspace._digest(dest)
    (setup.install._home() / "org-skills.json").parent.mkdir(parents=True, exist_ok=True)
    (setup.install._home() / "org-skills.json").write_text(json.dumps(written))


def linked(name) -> bool:
    """Claude Code's entry is the relative link to the one copy, and reads as it: checked after every run."""
    agents, claude = places(name)
    return (claude.is_symlink() and os.readlink(claude) == f"../../.agents/skills/{name}" and agents.is_dir()
            and not agents.is_symlink() and claude.resolve() == agents.resolve())


def test_a_fresh_install_writes_one_copy_and_links_claude_codes_entry_to_it(tmp_path):
    work = org_skills(tmp_path, "review")
    lines = workspace.install_org_skills(work)
    agents, claude = places("review")
    assert linked("review") and (claude / "SKILL.md").read_text() == SKILL.format(name="review")
    assert list(ledger()) == [str(agents)]  # one copy, one record
    assert lines == [f"skill review: installed in {agents}; {claude} links to it"]
    assert not (Path.home() / ".codex" / "skills").exists()  # Codex's own folder stays Codex's


def test_two_copies_an_earlier_setup_wrote_become_one_copy_and_a_link(tmp_path):
    work = org_skills(tmp_path, "review", "audit")
    two_copies(work, "review", "audit")
    (work / "skills" / "audit" / "SKILL.md").write_text("---\nname: audit\n---\n\nRevised.\n")  # the source moved on since
    lines = workspace.install_org_skills(work)
    assert linked("review") and linked("audit")
    assert (places("audit")[1] / "SKILL.md").read_text() == "---\nname: audit\n---\n\nRevised.\n"
    assert not (setup.install._home() / "backups").exists()  # neither second copy held anything of the person's
    assert sorted(p.name for p in (Path.home() / ".claude" / "skills").iterdir()) == ["audit", "review"]  # nothing left aside
    assert sorted(ledger()) == sorted(str(places(name)[0]) for name in ("audit", "review"))
    agents, claude = places("review")
    assert f"skill review: current in {agents}; {claude}, a second copy that matched its source, was removed and now links to it" in lines
    agents, claude = places("audit")
    assert (f"skill audit: updated in {agents}; {claude}, a second copy that matched what setup wrote there, was removed and "
            "now links to it") in lines


def test_a_second_copy_someone_edited_is_kept_in_a_dated_backup_and_its_place_links_to_the_one_copy(tmp_path):
    work = org_skills(tmp_path, "review")
    two_copies(work, "review")
    agents, claude = places("review")
    (claude / "SKILL.md").write_text(SKILL.format(name="review") + "My own step.\n")
    (claude / "notes.md").write_text("mine\n")
    lines = workspace.install_org_skills(work)
    kept = list((setup.install._home() / "backups").glob("org-skills.*/review"))
    assert len(kept) == 1 and re.fullmatch(r"org-skills\.\d{8}T\d{6}", kept[0].parent.name)
    assert (kept[0] / "SKILL.md").read_text().endswith("My own step.\n") and (kept[0] / "notes.md").read_text() == "mine\n"
    assert linked("review") and (agents / "SKILL.md").read_text() == SKILL.format(name="review")
    assert lines == [f"skill review: current in {agents}; {claude}, a second copy that differs from its source, was kept in "
                     f"{kept[0]} and now links to it"]


def test_a_second_run_changes_nothing(tmp_path):
    work = org_skills(tmp_path, "review", "audit")
    two_copies(work, "review", "audit")
    workspace.install_org_skills(work)
    before = snapshot(Path.home())
    lines = workspace.install_org_skills(work)
    assert snapshot(Path.home()) == before  # no copy, link or ledger written again
    assert lines == [f"skill {name}: current in {places(name)[0]}; {places(name)[1]} links to it" for name in ("audit", "review")]


def test_a_copy_left_aside_by_an_interrupted_run_is_compared_and_kept_or_removed(tmp_path):
    work = org_skills(tmp_path, "review", "audit")
    workspace.install_org_skills(work)
    root = Path.home() / ".claude" / "skills"
    shutil.copytree(work / "skills" / "review", root / ".review.aside-41")  # the source's own bytes: nothing to keep
    shutil.copytree(work / "skills" / "audit", root / ".audit.aside-41")
    (root / ".audit.aside-41" / "SKILL.md").write_text("edited before the run stopped\n")
    workspace.install_org_skills(work)
    assert sorted(p.name for p in root.iterdir()) == ["audit", "review"] and linked("audit") and linked("review")
    kept = list((setup.install._home() / "backups").glob("org-skills.*/*"))
    assert [p.name for p in kept] == ["audit"] and (kept[0] / "SKILL.md").read_text() == "edited before the run stopped\n"


def test_a_link_the_person_made_to_another_folder_is_theirs_and_kept(tmp_path):
    work = org_skills(tmp_path, "review")
    mine = tmp_path / "my-review"
    shutil.copytree(work / "skills" / "review", mine)
    places("review")[1].parent.mkdir(parents=True)
    places("review")[1].symlink_to(mine)
    lines = workspace.install_org_skills(work)
    agents, claude = places("review")
    assert os.readlink(claude) == str(mine) and agents.is_dir()
    assert lines == [f"skill review: installed in {agents}; {claude} kept (a link to {mine}, not setup's)"]


# Review round 1 of C8, B1: where both entries were one folder (either skills folder linked to the other), the
# conversion moved the only copy aside through the link and removed it, leaving a link that pointed at itself; with
# ~/.claude linked elsewhere it left a link leading nowhere, which later runs called fine.

def readable(name) -> bool:
    """The skill reads, through either harness's entry, as its source."""
    return all((place / "SKILL.md").read_text() == SKILL.format(name=name) for place in places(name))


@pytest.mark.parametrize("linked", ["claude", "agents"])
@pytest.mark.parametrize("before", ["two copies recorded", "nothing"])
def test_one_folder_for_both_entries_is_one_copy_and_nothing_of_it_is_removed(tmp_path, linked, before):
    work = org_skills(tmp_path, "review")
    agents_root, claude_root = Path.home() / ".agents" / "skills", Path.home() / ".claude" / "skills"
    real, alias = (agents_root, claude_root) if linked == "claude" else (claude_root, agents_root)
    real.mkdir(parents=True)
    alias.parent.mkdir(parents=True)
    alias.symlink_to(real)  # one folder for both harnesses: a person's own way out of the duplicate warning
    if before == "two copies recorded":
        two_copies(work, "review")  # an earlier setup wrote the one folder twice and recorded both
    for _ in range(2):
        lines = workspace.install_org_skills(work)
        assert readable("review") and (real / "review").is_dir() and not (real / "review").is_symlink()
        assert not (setup.install._home() / "backups").exists() and not list(real.glob(".review.*"))
        agents, claude = places("review")
        assert lines[0].endswith(f"{claude} is the same folder as {agents}, so the skill has one copy"), lines


def test_a_claude_folder_linked_elsewhere_gets_a_link_that_leads_to_the_copy(tmp_path):
    work = org_skills(tmp_path, "review")
    elsewhere = Path.home() / "dotfiles" / "claude"
    (elsewhere / "skills").mkdir(parents=True)
    (Path.home() / ".claude").symlink_to(elsewhere)  # a dotfiles manager keeps Claude Code's folder elsewhere
    workspace.install_org_skills(work)
    agents, claude = places("review")
    assert claude.is_symlink() and os.readlink(claude) == os.path.relpath(agents, elsewhere / "skills") and readable("review")
    before = snapshot(Path.home() / "dotfiles")
    assert workspace.install_org_skills(work) == [f"skill review: current in {agents}; {claude} links to it"]
    assert snapshot(Path.home() / "dotfiles") == before


def test_a_link_in_setups_words_that_leads_nowhere_is_put_right_never_called_fine(tmp_path):
    work = org_skills(tmp_path, "review")
    elsewhere = Path.home() / "dotfiles" / "claude"
    (elsewhere / "skills").mkdir(parents=True)
    (Path.home() / ".claude").symlink_to(elsewhere)
    workspace.install_org_skills(work)
    agents, claude = places("review")
    claude.unlink()
    claude.symlink_to("../../.agents/skills/review")  # setup's words, which lead nowhere from where the folder really is
    assert not claude.exists()
    lines = workspace.install_org_skills(work)
    assert readable("review") and lines == [f"skill review: current in {agents}; {claude} led nowhere and now links to it"]


def test_a_per_skill_link_of_the_persons_from_one_entry_to_the_other_is_one_copy(tmp_path):
    work = org_skills(tmp_path, "review")
    agents, claude = places("review")
    shutil.copytree(work / "skills" / "review", claude)
    agents.parent.mkdir(parents=True)
    agents.symlink_to(claude)  # the person's own link, so the two folders hold the skill once
    for _ in range(2):
        lines = workspace.install_org_skills(work)
        assert readable("review") and claude.is_dir() and not claude.is_symlink() and os.readlink(agents) == str(claude)
        assert lines[0].endswith(f"{claude} is the same folder as {agents}, so the skill has one copy"), lines


def test_a_link_that_fails_its_check_is_taken_out_and_never_left_behind(tmp_path):
    copy, entry = tmp_path / "copy", tmp_path / "skills" / "review"
    copy.mkdir()
    with pytest.raises(setup.SetupError, match="does not lead to"):
        workspace._link(entry, "../nowhere/review", copy)
    assert not os.path.lexists(entry) and not list(entry.parent.iterdir())


def test_a_dry_run_says_how_it_would_join_two_copies_and_writes_nothing(tmp_path):
    work = org_skills(tmp_path, "review", "audit")
    two_copies(work, "review", "audit")
    (places("audit")[1] / "SKILL.md").write_text("edited\n")
    before = snapshot(Path.home())
    lines = workspace.install_org_skills(work, dry_run=True)
    assert snapshot(Path.home()) == before
    backups = setup.install._home() / "backups"
    agents, claude = places("audit")
    assert lines == [
        f"skill audit: current in {agents}; would move the second copy at {claude} aside, keep it in a dated backup under "
        f"{backups} (it differs from its source) and link {claude} to it",
        f"skill review: current in {places('review')[0]}; would move the second copy at {places('review')[1]} aside, remove "
        f"it (it matches its source) and link {places('review')[1]} to it"]


# ---- a dry run writes nothing (reported 2026-10-20) -----------------------------

PAST = re.compile(r"\b(installed|written|cloned|updated|archived|linked|kept)\b")


def snapshot(root: Path) -> dict:
    """Every path under root: a folder, a link's target or a file's bytes, each with its modification time."""
    found = {}
    for path in sorted(root.rglob("*")):
        kind = (os.readlink(path) if path.is_symlink() else
                hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "folder")
        found[str(path.relative_to(root))] = (kind, path.lstat().st_mtime_ns)
    return found


@pytest.fixture
def temp_root(tmp_path, monkeypatch):
    """Temporary folders land here, so a test sees that a dry run removed its own."""
    root = tmp_path / "temp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


def dry_run(argv, capsys) -> list:
    assert setup.main(argv + ["--no-input", "--dry-run"]) == 0
    return capsys.readouterr().out.splitlines()


def conditional(lines) -> list:
    """A dry run's report: every outcome in conditional wording, then the line saying nothing changed."""
    assert [line for line in lines if PAST.search(line) and "would" not in line] == []
    assert lines[-1] == "Dry run: nothing was changed."
    return lines


def push_file(tmp_path, name, rel, text):
    work, bare = tmp_path / "src" / name, tmp_path / "remotes" / f"{name}.git"
    (work / rel).write_text(text)
    git("-C", str(work), "commit", "-qam", "change")
    git("-C", str(work), "push", "-q", str(bare), "HEAD:main")


def test_org_dry_run_writes_nothing_and_says_what_it_would_do(tmp_path, local_git, temp_root, capsys):
    """2026-10-20: `setup.py org ... --no-input --dry-run` cloned the skills repository, reinstalled the
    organization's skills, wrote org-skills.json and rewrote AGENTS.md, and reported it in the past tense."""
    org = org_repo(tmp_path)
    personal = tmp_path / "mine.md"
    personal.write_text("My own rules.\n")
    workspace.enroll(org, lambda line: None, personal_source=str(personal))  # a member enrolled earlier
    ws, before = Path.home() / "workspaces" / "example-team", snapshot(Path.home())
    lines = dry_run(["org", "--org-repo", org], capsys)
    assert snapshot(Path.home()) == before and list(temp_root.iterdir()) == []
    same = f"{ws / 'AGENTS.md'}: would stay as it is (the generated text is unchanged), with CLAUDE.md importing it"
    assert same in conditional(lines)
    push_file(tmp_path, "team-config", ".agents/workspace-instructions.md", "Team rules, revised.\n")
    push_file(tmp_path, "team-skills", "skills/team-review/SKILL.md", "---\nname: team-review\nrevised: true\n---\n")
    before = snapshot(Path.home())  # a push touches objects that local clones share with their remote by hard link
    lines = dry_run(["org", "--org-repo", org], capsys)
    assert snapshot(Path.home()) == before and list(temp_root.iterdir()) == []
    assert "ai-knowledge-example-team: would fetch, then fast-forward if behind" in conditional(lines)
    agents, claude = (Path.home() / root / "skills" / "team-review" for root in (".agents", ".claude"))
    assert f"skill team-review: would update {agents}; {claude} links to it" in lines
    assert f"{ws / 'AGENTS.md'}: would write it, with CLAUDE.md importing it" in lines
    assert "Your workspace is ready" not in lines
    workspace.enroll(org, lambda line: None)  # the run itself then does what the dry run described
    assert "Team rules, revised." in (ws / "AGENTS.md").read_text() and "My own rules." in (ws / "AGENTS.md").read_text()
    assert "revised: true" in (Path.home() / ".claude" / "skills" / "team-review" / "SKILL.md").read_text()


def test_a_first_org_dry_run_leaves_the_home_folder_as_it_was(tmp_path, local_git, temp_root, capsys, monkeypatch):
    org = org_repo(tmp_path)
    claude = tmp_path / "claude"  # a harness with nothing installed yet: setup stops when there is none at all
    claude.write_text("#!/bin/sh\necho '[]'\n")
    claude.chmod(0o755)
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: str(claude) if name == "claude" else None)
    before = snapshot(Path.home())
    lines = dry_run(["org", "--org-repo", org], capsys)
    lines += dry_run(["--org-repo", org, "--clients", "claude"], capsys)  # the whole install, clients from the manifest
    assert snapshot(Path.home()) == before and list(temp_root.iterdir()) == []
    skills = workspace.org_root(str(tmp_path / "remotes" / "team-skills.git")).name
    assert conditional(lines).count("ai-knowledge-example-team: would clone") == 2 and f"{skills}: would clone" in lines
    assert any(line.startswith("runtime: would install it from ") for line in lines)


def test_workspace_dry_runs_write_nothing(tmp_path, temp_root, capsys):
    tool, _ = remote(tmp_path, "tool")
    kb, _ = knowledge_repo(tmp_path, f"repos:\n  - name: tool\n    path: tool/\n    remotes:\n      origin: {tool}\n")
    ws, before = Path.home() / "workspaces" / "demo", snapshot(Path.home())
    lines = dry_run(["workspace", "--kb", kb, "--workspace", "demo"], capsys)
    lines += dry_run(["workspace", "--new", "fresh", "--kb", "https://example.test/me/ai-knowledge-fresh.git"], capsys)
    assert snapshot(Path.home()) == before and list(temp_root.iterdir()) == []
    assert "ai-knowledge-demo: would clone" in conditional(lines) and "tool: would clone" in lines
    assert f"would link {ws / '.agents' / 'repos.yaml'}" in lines
    assert f"{ws / 'AGENTS.md'}: would write it, with CLAUDE.md importing it" in lines
    assert any(re.fullmatch(r"ai-knowledge-fresh: would write and commit \d+ files, add origin \S+, and link .+ to it", line)
               for line in lines)
    workspace.bring_workspace(kb, "demo", lambda line: None)
    (ws / "tool" / "README.md").write_text("local edit")
    before = snapshot(Path.home())
    lines = dry_run(["workspace", "--kb", kb, "--workspace", "demo"], capsys)
    assert snapshot(Path.home()) == before
    assert "tool: would skip: uncommitted changes" in conditional(lines)
    assert "ai-knowledge-demo: would fetch, then fast-forward if behind" in lines


# ---- what the generated instructions tell agents to run (reported 2026-10-20) ---------

def test_generated_instructions_say_how_to_update_and_check_health_with_real_commands():
    """An organization's instructions told agents to run `synthesis update`, which v5 did not have then and which now
    finds a newer release and leaves the workspace as it is (A88). The public baseline written first into every
    organization workspace names the commands that update it."""
    from synthesis import cli
    commands = set(next(a for a in cli.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices)
    public = workspace.render_instructions("Team rules.\n").split("## Organization")[0]
    named = set(re.findall(r"`synthesis ([a-z][\w-]*)", public))
    assert {"doctor", "claim", "who", "msg"} <= named <= commands
    assert "update" in commands and "it does not update this workspace" in public
    for phrase in ("onboard.sh | sh -s -- --org-repo URL", "setup.py org --org-repo URL", "HTTPS or SSH URL",
                   "a local path is refused", "--dry-run", "`synthesis doctor --latest`"):
        assert phrase in public


def test_enrollment_notes_commands_the_organizations_text_names_that_v5_lacks(tmp_path, local_git):
    text = "Run `synthesis repair` after it merges; `synthesis doctor` checks health.\n"
    lines = workspace.enroll(org_repo(tmp_path, instructions=text), lambda line: None)
    notes = [line for line in lines if line.startswith("note:")]
    assert len(notes) == 1 and "`synthesis repair`" in notes[0] and "doctor" not in notes[0]
    assert not [line for line in workspace.enroll(org_repo(tmp_path / "plain"), lambda line: None) if line.startswith("note:")]


def test_enrollment_notes_an_organizations_text_that_names_the_update_command_4x_had(tmp_path, local_git):
    """4.x's `synthesis update` updated the workspace; v5's finds a newer release and leaves the workspace as it is
    (A88). A source that still names it gets a note that says so, and no note that the command is missing."""
    text = "Run `synthesis update` after it merges; `synthesis doctor` checks health.\n"
    lines = workspace.enroll(org_repo(tmp_path, instructions=text), lambda line: None)
    notes = [line for line in lines if line.startswith("note:")]
    assert len(notes) == 1 and "`synthesis update`, which in synthesis v5 finds a newer release" in notes[0]
    assert "does not have" not in notes[0]


# ---- the compaction brief -------------------------------------------------------

def _workspace(home, name, agents_text, adapter="@AGENTS.md\n"):
    root = home / "workspaces" / name
    root.mkdir(parents=True)
    (root / "AGENTS.md").write_text(agents_text, encoding="utf-8")
    if adapter is not None:
        (root / "CLAUDE.md").write_text(adapter, encoding="utf-8")
    return root


def test_the_brief_is_one_marked_block_refreshed_in_place():
    text = workspace.with_brief("# Rules\n\nKeep it short.\n")
    assert text.startswith("# Rules\n\nKeep it short.\n\n" + workspace.BRIEF_BEGIN)
    assert "## Compact Instructions" in text and text.endswith(workspace.BRIEF_END + "\n")
    assert "a background task or watcher (its id and what it waits for)" in text  # what to check after a pause
    assert workspace.with_brief(text) == text
    stale = text.replace("Drop tool output", "Drop everything") + "\n## After\n"
    refreshed = workspace.with_brief(stale)
    assert refreshed.count(workspace.BRIEF_BEGIN) == 1 and "Drop tool output" in refreshed and refreshed.endswith("## After\n")


def test_new_and_organization_workspaces_get_the_brief(tmp_path, local_git):
    assert workspace.BRIEF_BEGIN in workspace.render_instructions("Team rules.")
    workspace.new_workspace("fresh")
    source = Path.home() / "workspaces" / "fresh" / "ai-knowledge-fresh" / ".agents" / "workspace-AGENTS.md"
    assert workspace.BRIEF_BEGIN in source.read_text() and "{workspace}" not in source.read_text()


def test_existing_workspaces_get_the_brief_only_with_a_yes_and_keep_it_current(monkeypatch, isolated):
    """2026-10-31: the brief reaches workspaces made before it existed, but a file the person wrote changes only with
    their yes; a block already there is setup's own and is refreshed silently."""
    kb = isolated / "workspaces" / "mine" / "ai-knowledge-mine" / ".agents"
    kb.mkdir(parents=True)
    (kb / "workspace-AGENTS.md").write_text("# Mine\n", encoding="utf-8")
    (isolated / "workspaces" / "mine" / "AGENTS.md").symlink_to(Path("ai-knowledge-mine") / ".agents" / "workspace-AGENTS.md")
    (isolated / "workspaces" / "mine" / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
    _workspace(isolated, "plain", "# Plain\n")
    _workspace(isolated, "notsynthesis", "# Other\n", adapter="# my own Claude notes\n")
    assert workspace.add_brief(False, dry_run=True) == [
        f"{kb / 'workspace-AGENTS.md'}: no compaction brief; pass --compact-brief to add it",
        f"{isolated / 'workspaces' / 'plain' / 'AGENTS.md'}: no compaction brief; pass --compact-brief to add it"]
    answers = iter(["n", "y"])
    monkeypatch.setattr(setup, "confirm", lambda question, flag, default=True: next(answers) == "y")
    lines = workspace.add_brief(True)
    assert lines == [f"{kb / 'workspace-AGENTS.md'}: no compaction brief",
                     f"{isolated / 'workspaces' / 'plain' / 'AGENTS.md'}: added the compaction brief"]
    assert workspace.BRIEF_BEGIN not in (kb / "workspace-AGENTS.md").read_text()
    assert "## Compact Instructions" not in (isolated / "workspaces" / "notsynthesis" / "AGENTS.md").read_text()
    assert workspace.add_brief(False, yes=True) == [f"{kb / 'workspace-AGENTS.md'}: added the compaction brief"]
    assert workspace.add_brief(False) == []  # current everywhere: nothing to say
    plain = isolated / "workspaces" / "plain" / "AGENTS.md"
    plain.write_text(plain.read_text().replace("Drop tool output", "Drop all"), encoding="utf-8")
    assert workspace.add_brief(False) == [f"{plain}: refreshed the compaction brief"]
