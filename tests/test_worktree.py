"""R2.7 worktrees: create under a claim, retire only what nothing would lose, land merged work."""

import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from synthesis import board, paths, worktree


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(path, name, text, message=None):
    target = os.path.join(str(path), name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(text)
    git(path, "add", name)
    git(path, "commit", "-q", "-m", message or f"add {name}")
    return git(path, "rev-parse", "HEAD")


def exists(path, ref):
    return subprocess.run(["git", "-C", str(path), "rev-parse", "--verify", "--quiet", ref],
                          capture_output=True).returncode == 0


@pytest.fixture
def repo(tmp_path):
    """A remote with one commit on main, the main checkout cloned from it, and a second clone
    that stands in for another machine or a merge made on the hosting service."""
    root = os.path.realpath(str(tmp_path))
    remote, seed = f"{root}/remote.git", f"{root}/seed"
    git(root, "init", "-q", "--bare", "-b", "main", remote)
    git(root, "init", "-q", "-b", "main", seed)
    commit(seed, "README.md", "hello\n")
    git(seed, "push", "-q", remote, "main")
    git(root, "clone", "-q", remote, f"{root}/main")
    git(root, "clone", "-q", remote, f"{root}/elsewhere")
    return SimpleNamespace(root=root, remote=remote, main=f"{root}/main", elsewhere=f"{root}/elsewhere",
                           wt=f"{root}/worktrees/feature")


def merged_feature(repo, session="S1"):
    """A worktree whose one commit is on the remote's main (a fast-forward merge) and its own branch."""
    worktree.create(repo.main, repo.wt, "feature", session_id=session)
    commit(repo.wt, "feature.txt", "work\n")
    git(repo.wt, "push", "-q", "-u", "origin", "feature")
    git(repo.wt, "push", "-q", "origin", "HEAD:main")
    return repo.wt


# create

@pytest.mark.parametrize("tracked,prepared", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("lock_held", [False, True])
def test_existing_repo_with_shared_git_settings(repo, tracked, prepared, lock_held):
    """Try the actual Git operation with a second config writer and unsaved work."""
    main, linked = Path(repo.main), Path(repo.wt)
    if tracked:
        commit(main, "apps/book/.mcp.json", "{}\n")
    readme = main / "README.md"
    readme.write_text("staged\n")
    git(main, "add", "README.md")
    readme.write_text("working\n")
    (main / "draft").write_text("untracked\n")

    def snapshot():
        return (git(main, "rev-parse", "HEAD"), git(main, "write-tree"),
                readme.read_bytes(), (main / "draft").read_bytes(), git(main, "status", "--porcelain"))

    state = snapshot()
    config = main / ".git/config"
    if prepared:
        git(main, "config", "--local", "extensions.worktreeConfig", "true")
    before = config.read_bytes()
    lock = main / ".git/config.lock"
    if lock_held:
        with lock.open("xb") as f:
            f.write(b"another writer\n")
    if tracked and lock_held and not prepared:
        with pytest.raises(worktree.Refused, match="sparse-checkout"):
            worktree.create(repo.main, repo.wt, "topic", session_id="S1")
        assert not linked.exists() and not exists(main, "refs/heads/topic")
        assert board.load("S1").claims == []
    else:
        worktree.create(repo.main, repo.wt, "topic", session_id="S1")
        assert (config.read_bytes() != before) == (tracked and not prepared)
        if tracked:
            assert git(main, "config", "--local", "--get", "extensions.worktreeConfig") == "true"
        assert git(linked, "status", "--porcelain") == ""
        assert (linked / "README.md").read_text() == "hello\n"
        assert not (linked / "apps/book/.mcp.json").exists()
        assert board.load("S1").claims == [repo.wt + "/**"]
    assert state == snapshot()
    if tracked:
        assert (main / "apps/book/.mcp.json").read_text() == "{}\n"
    if lock_held:
        assert lock.read_bytes() == b"another writer\n"
        assert config.read_bytes() == before


def test_linked_checkout_respects_filename_case_aliases(repo, monkeypatch):
    """An ordinary case-insensitive volume can open a tracked file under either spelling."""
    from synthesis import sandbox
    monkeypatch.setattr(sandbox, "PROJECT", ("chapter/notes.txt",))
    name, similar = "book/Chapter/Notes.txt", "book/Chapter/Notes.txt.example"
    commit(repo.main, name, "private notes\n")
    commit(repo.main, similar, "sample\n")
    message = worktree.create(repo.main, repo.wt, "topic", session_id="S1")
    assert name in message
    assert not (Path(repo.wt) / name).exists()
    assert (Path(repo.wt) / similar).read_text() == "sample\n"
    assert (Path(repo.main) / name).read_text() == "private notes\n"
    assert git(repo.wt, "status", "--porcelain") == ""


@pytest.mark.parametrize("name", [".claude/settings.json", "apps/book/.claude/settings.json",
                                  ".claude/settings.local.json", ".mcp.json", "apps/book/.mcp.json", None])
def test_worktree_skips_only_project_settings_and_lands_and_retires(repo, monkeypatch, name):
    main, linked = Path(repo.main), Path(repo.wt)
    neighbor = ".claude/notes.txt"
    git(main, "config", "core.excludesFile", os.devnull)
    commit(main, neighbor, "notes\n")
    if name:
        commit(main, name, "{}\n")
    git(main, "push", "-q", "origin", "main")
    git(repo.elsewhere, "pull", "-q", "--ff-only")
    git_call = worktree._git
    observed = []

    def observe(*args, **kwargs):
        result = git_call(*args, **kwargs)
        if linked.exists() and name:
            observed.append((linked / name).exists())
        return result

    monkeypatch.setattr(worktree, "_git", observe)
    message = worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert (linked / neighbor).read_text() == "notes\n"
    assert (linked / "README.md").read_text() == "hello\n"
    assert git(linked, "status", "--porcelain") == git(main, "status", "--porcelain") == ""
    if name:
        assert observed and not any(observed)
        assert name in message and "sandbox" in message.lower()
        assert (main / name).read_text() == "{}\n"
        assert git(linked, "ls-files", "-t", "--", name) == "S " + name
        commit(repo.elsewhere, name, "{ }\n")
    else:
        assert "sparse" not in git(linked, "config", "--list").lower()
    commit(repo.elsewhere, "new-chapter.md", "chapter\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    landed, why = worktree.land(repo.wt, session_id="S1")
    if name:
        assert not landed and "reserved" in why and name in why
        assert not (main / "new-chapter.md").exists()
        assert (main / name).read_text() == "{}\n"
    else:
        assert landed, why
    git(linked, "merge", "--ff-only", "origin/main")
    assert (linked / "new-chapter.md").read_text() == "chapter\n"
    if name:
        assert not (linked / name).exists()
    assert git(linked, "status", "--porcelain") == ""
    assert "Removed worktree" in worktree.retire(repo.wt, session_id="S1")
    assert not linked.exists() and not exists(repo.main, "refs/heads/feature")
    assert board.load("S1").claims == []
    if name:
        assert not (main / "new-chapter.md").exists() and (main / name).read_text() == "{}\n"


@pytest.mark.parametrize("existing", [True, False])
def test_worktree_uses_the_requested_commit_even_when_its_source_checkout_differs(repo, existing):
    path = "apps/elsewhere/.mcp.json"
    commit(repo.elsewhere, path, "{}\n")
    git(repo.elsewhere, "push", "-q", "origin", "HEAD:refs/heads/topic")
    git(repo.main, "fetch", "-q", "origin")
    if existing:
        git(repo.main, "branch", "--track", "feature", "origin/topic")
    worktree.create(repo.main, repo.wt, "feature", None if existing else "origin/topic", session_id="S1")
    assert not (Path(repo.wt) / path).exists()
    assert git(repo.wt, "rev-parse", "--abbrev-ref", "@{upstream}") == "origin/topic"
    assert git(repo.wt, "ls-files", "-t", "--", path) == "S " + path


@pytest.mark.parametrize("cone", [True, False], ids=["cone", "non-cone"])
def test_worktree_keeps_the_source_sparse_selection_and_excludes_settings(repo, cone):
    selected, unselected = "chapters/selected.txt", "drafts/unselected.txt"
    setting = "chapters/.mcp.json"
    for name in (selected, unselected, setting, "chapters/footnotes.txt"):
        commit(repo.main, name, "{}\n" if name == setting else "notes\n")
    args = ["--cone", "chapters"] if cone else ["--no-cone", "/chapters/", "!**/footnotes.txt"]
    git(repo.main, "sparse-checkout", "set", *args)
    rules = ("rev-parse", "--path-format=absolute", "--git-path", "info/sparse-checkout")
    if not cone:
        with open(git(repo.main, *rules), "ab") as source:
            source.write(b"/catalog-editions/\n")
    native = Path(repo.root) / "native"
    git(repo.main, "worktree", "add", "-b", "native", str(native), "main")
    assert (native / selected).is_file() and (native / setting).is_file() and not (native / unselected).exists()
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    linked = Path(repo.wt)
    for name in (selected, unselected, "README.md", "chapters/footnotes.txt"):
        assert (linked / name).exists() == (native / name).exists(), name
    assert not (linked / setting).exists() and (Path(repo.main) / setting).is_file()
    if not cone:
        assert b"/catalog-editions/\n" in Path(git(linked, *rules)).read_bytes()
    assert git(repo.main, "config", "--bool", "core.sparseCheckoutCone") == str(cone).lower()
    assert git(linked, "status", "--porcelain") == git(repo.main, "status", "--porcelain") == ""


@pytest.mark.parametrize("preexisting", [True, False])
def test_sparse_setup_failure_cleans_only_what_this_call_acquired(repo, monkeypatch, preexisting):
    head = commit(repo.main, ".mcp.json", "{}\n")
    git(repo.main, "push", "-q", "origin", "main")
    claim = repo.wt + "/**"
    if preexisting:
        git(repo.main, "branch", "feature")
        Path(repo.wt).mkdir(parents=True)
        board.claim("S1", [claim])
    git_call = worktree._git

    def fail_setting(repo_path, *args, **kwargs):
        if args[:2] == ("sparse-checkout", "set"):
            return subprocess.CompletedProcess(args, 1, "", "fixture sparse setup failed")
        return git_call(repo_path, *args, **kwargs)

    monkeypatch.setattr(worktree, "_git", fail_setting)
    with pytest.raises(worktree.Refused, match="fixture sparse setup failed"):
        worktree.create(repo.main, repo.wt, "feature", None if preexisting else "origin/main", session_id="S1")
    assert [e["path"] for e in worktree._worktrees(repo.main)] == [repo.main]
    assert exists(repo.main, "refs/heads/feature") == preexisting
    if preexisting:
        assert git(repo.main, "rev-parse", "feature") == head and list(Path(repo.wt).iterdir()) == []
    else:
        assert not Path(repo.wt).exists()
        assert "branch.feature." not in git(repo.main, "config", "--local", "--list")
    assert board.load("S1").claims == ([claim] if preexisting else [])


def test_failed_sparse_setup_preserves_concurrent_work_and_its_claim(repo, monkeypatch):
    commit(repo.main, ".mcp.json", "{}\n")
    git_call = worktree._git
    note = Path(repo.wt) / "concurrent-note.md"

    def concurrent(repo_path, *args, **kwargs):
        if args[:2] == ("sparse-checkout", "set"):
            note.write_text("keep this note\n")
            return subprocess.CompletedProcess(args, 1, "", "fixture setup interrupted")
        return git_call(repo_path, *args, **kwargs)

    monkeypatch.setattr(worktree, "_git", concurrent)
    with pytest.raises(worktree.Refused, match="fixture setup interrupted"):
        worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert note.read_text() == "keep this note\n"
    assert repo.wt in [entry["path"] for entry in worktree._worktrees(repo.main)]
    assert exists(repo.main, "refs/heads/feature") and board.load("S1").claims == [repo.wt + "/**"]


def test_git_reporting_an_interrupted_registration_keeps_the_claim(repo, monkeypatch):
    git_call = worktree._git

    def interrupted(repo_path, *args, **kwargs):
        result = git_call(repo_path, *args, **kwargs)
        if args[:2] == ("worktree", "add") and not result.returncode:
            return subprocess.CompletedProcess(args, 1, "", "fixture registration interrupted")
        return result

    monkeypatch.setattr(worktree, "_git", interrupted)
    with pytest.raises(worktree.Refused, match="fixture registration interrupted"):
        worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert (Path(repo.wt) / ".git").is_file() and board.load("S1").claims == [repo.wt + "/**"]


def test_a_worktree_of_a_large_repository_gets_the_time_its_files_take(repo, slow_disk):
    """2027-01-01: git was stopped after two minutes, while it wrote out a large repository's files on a busy Mac, and what
    it had written was left behind as a partial worktree."""
    for n in range(60):
        Path(repo.main, f"{n}.md").write_text(f"page {n}\n", encoding="utf-8")
    git(repo.main, "add", "-A")
    git(repo.main, "commit", "-q", "-m", "a library")
    assert "Created worktree" in worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert len(os.listdir(repo.wt)) == 62 and git(repo.wt, "status", "--porcelain") == ""  # README.md and .git beside them


@pytest.mark.parametrize("failure", ["read-tree", "hook"])
def test_a_failure_after_checkout_starts_retains_the_registration_branch_and_claim(repo, monkeypatch, failure):
    # Simulate the materialization and hook results. Neither command runs, and no index data is staged.
    git_call = worktree._git
    def simulate(repo_path, *args, **kwargs):
        if args and args[0] in ("read-tree", "hook"):
            return subprocess.CompletedProcess(args, int(args[0] == failure), "", "fixture checkout interruption")
        return git_call(repo_path, *args, **kwargs)

    monkeypatch.setattr(worktree, "_git", simulate)
    monkeypatch.setattr(worktree, "_remove_unpopulated", lambda *args: pytest.fail("cannot prove this was never populated"))
    with pytest.raises(worktree.Refused, match="fixture checkout interruption"):
        worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert (Path(repo.wt) / ".git").is_file()
    assert exists(repo.main, "refs/heads/feature") and board.load("S1").claims == [repo.wt + "/**"]


def test_create_claims_the_path_for_this_session_then_adds_the_worktree(repo, monkeypatch):
    monkeypatch.setenv("TMPDIR", repo.root)
    out = worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert board.load("S1").claims == [f"{repo.wt}/**"]
    assert git(repo.wt, "branch", "--show-current") == "feature"
    assert git(repo.wt, "rev-parse", "HEAD") == git(repo.main, "rev-parse", "HEAD")
    assert "Created worktree" in out and "temporary directory" in out


@pytest.mark.parametrize("variable", ["TMPDIR", "TMP", "TEMP"])
def test_storage_warning_recognizes_the_configured_temp_directory_and_its_children(monkeypatch, variable):
    root = "/example/runner/temporary"
    for key in ("TMPDIR", "TMP", "TEMP"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(variable, root + "/")
    assert paths.in_temporary_directory(root)
    assert paths.in_temporary_directory(root + "/feature")
    assert not paths.in_temporary_directory(root + "-saved/feature")
    monkeypatch.setenv(variable, "relative-temp")
    assert os.path.realpath("relative-temp") not in paths.temporary_roots()


def test_storage_warning_compares_directory_aliases_and_preserves_neighboring_names(tmp_path, monkeypatch):
    original, alias = tmp_path / "test-space", tmp_path / "alias"
    original.mkdir()
    alias.symlink_to(original, target_is_directory=True)
    monkeypatch.setenv("TMPDIR", str(alias))
    assert paths.temporary_roots().count(str(original.resolve())) == 1
    assert paths.in_temporary_directory(alias / "feature", [str(original.resolve())])
    assert not paths.in_temporary_directory(tmp_path / "test-space-saved", [str(original.resolve())])
    assert paths.in_temporary_directory("/var/tmp/feature")


def test_create_starts_a_new_branch_from_the_given_ref(repo):
    first = git(repo.main, "rev-parse", "HEAD")
    commit(repo.main, "later.txt", "later\n")
    worktree.create(repo.main, repo.wt, "feature", first, session_id="S1")
    assert git(repo.wt, "rev-parse", "HEAD") == first


def test_create_refuses_a_path_another_live_session_claims_and_changes_nothing(repo):
    board.claim("S2", [f"{repo.root}/worktrees/**"], project="beta", goal="sorting worktrees")
    with pytest.raises(worktree.Refused, match="held by S2 .*sorting worktrees"):
        worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert not os.path.exists(repo.wt)
    assert not exists(repo.main, "refs/heads/feature")
    assert board.load("S1") is None


def test_create_takes_over_a_stale_claim_only_when_asked_and_tells_the_holder(repo):
    board.claim("S2", [f"{repo.wt}/**"])
    old = board.load("S2")
    old.seen = time.time() - board.STALE_SECONDS - 1
    board.save(old)
    with pytest.raises(worktree.Refused, match="stale"):
        worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    worktree.create(repo.main, repo.wt, "feature", session_id="S1", take=True)
    assert board.load("S2").claims == [] and "Took over" in board.inbox("S2")[0]["text"]


def test_create_releases_its_claim_when_git_refuses(repo):
    with pytest.raises(worktree.Refused, match="claim was released"):
        worktree.create(repo.main, repo.wt, "main", session_id="S1")  # main is checked out in the main checkout
    assert board.load("S1").claims == []


def test_create_checks_out_an_existing_branch_only_without_a_start_point(repo):
    git(repo.main, "branch", "existing")
    with pytest.raises(worktree.Refused, match="already exists"):
        worktree.create(repo.main, repo.wt, "existing", "HEAD", session_id="S1")
    assert "existing branch existing" in worktree.create(repo.main, repo.wt, "existing", session_id="S1")


@pytest.mark.parametrize("problem", ["no session", "relative path", "occupied path", "not the repo top",
                                     "bad branch", "bad start"])
def test_create_refuses_unclear_requests(repo, problem):
    os.makedirs(f"{repo.main}/sub")
    args = {"repo": repo.main, "path": repo.wt, "branch": "feature", "ref": None, "session_id": "S1"}
    if problem == "no session":
        args["session_id"] = ""
    elif problem == "relative path":
        args["path"] = "worktrees/feature"
    elif problem == "occupied path":
        os.makedirs(repo.wt)
        open(f"{repo.wt}/keep.txt", "w").close()
    elif problem == "not the repo top":
        args["repo"] = f"{repo.main}/sub"
    elif problem == "bad branch":
        args["branch"] = "-x"
    else:
        args["ref"] = "no-such-commit"
    with pytest.raises(worktree.Refused):
        worktree.create(args.pop("repo"), args.pop("path"), args.pop("branch"), args.pop("ref"), **args)
    assert not exists(repo.main, "refs/heads/feature")
    assert board.load("S1") is None or board.load("S1").claims == []


# retire

def test_retire_removes_the_worktree_its_branch_and_only_this_sessions_claims_under_it(repo):
    merged_feature(repo)
    board.claim("S1", [f"{repo.wt}/notes.md", f"{repo.root}/elsewhere/**", f"{repo.root}/worktrees/**"])
    out = worktree.retire(repo.wt, session_id="S1")
    assert not os.path.exists(repo.wt)
    assert not exists(repo.main, "refs/heads/feature")
    assert exists(repo.main, "refs/remotes/origin/feature")  # the remote branch stays unless asked
    assert board.load("S1").claims == [f"{repo.root}/elsewhere/**", f"{repo.root}/worktrees/**"]
    assert "merged" in out and "Released" in out


def test_retire_refuses_tracked_changes_and_untracked_files_and_names_them(repo):
    merged_feature(repo)
    with open(f"{repo.wt}/feature.txt", "a") as handle:
        handle.write("more\n")
    open(f"{repo.wt}/scratch.txt", "w").close()
    with pytest.raises(worktree.Refused, match=r"(?s)not clean.*feature\.txt.*scratch\.txt"):
        worktree.retire(repo.wt, session_id="S1")
    assert os.path.exists(f"{repo.wt}/scratch.txt") and exists(repo.main, "refs/heads/feature")


def test_retire_refuses_ignored_files_removal_would_destroy_except_pycache(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, ".gitignore", "__pycache__/\n*.db\nbuild/\n")
    git(repo.wt, "push", "-q", "origin", "HEAD:main")
    os.makedirs(f"{repo.wt}/pkg/__pycache__")
    open(f"{repo.wt}/pkg/__pycache__/mod.cpython-39.pyc", "w").close()
    open(f"{repo.wt}/pkg/data.db", "w").close()
    with pytest.raises(worktree.Refused, match="pkg/data.db") as refusal:
        worktree.retire(repo.wt, session_id="S1")
    assert "__pycache__" not in str(refusal.value)
    os.remove(f"{repo.wt}/pkg/data.db")
    os.makedirs(f"{repo.wt}/build/__pycache__")  # an ignored folder is judged whole, even with a cache inside
    open(f"{repo.wt}/build/output.bin", "w").close()
    with pytest.raises(worktree.Refused, match="build/"):
        worktree.retire(repo.wt, session_id="S1")
    subprocess.run(["rm", "-r", f"{repo.wt}/build"], check=True)
    os.makedirs(f"{repo.wt}/.pytest_cache/v/cache")  # as pytest leaves it, with its own .gitignore (2026-10-20)
    with open(f"{repo.wt}/.pytest_cache/.gitignore", "w") as handle:
        handle.write("*\n")
    open(f"{repo.wt}/.pytest_cache/v/cache/lastfailed", "w").close()
    worktree.retire(repo.wt, session_id="S1")
    assert not os.path.exists(repo.wt)


def test_retire_refuses_work_that_is_not_on_the_remote_default_branch(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "feature.txt", "work\n")
    git(repo.wt, "push", "-q", "origin", "feature")  # pushed, but not merged
    with pytest.raises(worktree.Refused, match="not merged into origin/main"):
        worktree.retire(repo.wt, session_id="S1")
    git(repo.main, "merge", "-q", "--ff-only", "feature")  # merged only in the local checkout
    with pytest.raises(worktree.Refused, match="not merged into origin/main"):
        worktree.retire(repo.wt, session_id="S1")
    assert os.path.exists(repo.wt) and exists(repo.main, "refs/heads/feature")


def test_retire_fetches_first_so_a_merge_made_elsewhere_counts(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "feature.txt", "work\n")
    git(repo.wt, "push", "-q", "origin", "feature")
    git(repo.elsewhere, "fetch", "-q", "origin")
    git(repo.elsewhere, "merge", "-q", "--ff-only", "origin/feature")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    assert git(repo.main, "rev-parse", "origin/main") != git(repo.wt, "rev-parse", "HEAD")  # stale until fetched
    worktree.retire(repo.wt, session_id="S1")
    assert not os.path.exists(repo.wt)


def squash_merge_elsewhere(repo):
    git(repo.elsewhere, "fetch", "-q", "origin")
    git(repo.elsewhere, "merge", "-q", "--squash", "origin/feature")
    git(repo.elsewhere, "commit", "-q", "-m", "squash feature")
    git(repo.elsewhere, "push", "-q", "origin", "main")


def test_retire_accepts_a_squash_merge_by_identical_tree(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "a.txt", "a\n")
    commit(repo.wt, "b.txt", "b\n")
    git(repo.wt, "push", "-q", "origin", "feature")
    squash_merge_elsewhere(repo)
    out = worktree.retire(repo.wt, session_id="S1")
    assert "identical tree" in out and not exists(repo.main, "refs/heads/feature")


def test_retire_accepts_a_squash_merge_after_the_default_branch_moved_on(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "a.txt", "a\n")
    git(repo.wt, "push", "-q", "origin", "feature")
    squash_merge_elsewhere(repo)
    commit(repo.elsewhere, "other.txt", "another session's work\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    assert "content already in the default branch" in worktree.retire(repo.wt, session_id="S1")


def test_retire_accepts_a_squash_merge_whose_files_were_edited_since(repo):
    """2026-10-20: two merged pull requests' worktrees were refused because the team had since edited the
    same files on the default branch, so neither the tree nor a merge matched."""
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "a.txt", "a\n")
    commit(repo.wt, "b.txt", "b\n")
    git(repo.wt, "rm", "-q", "README.md")
    git(repo.wt, "commit", "-q", "-m", "remove the readme")
    git(repo.wt, "push", "-q", "origin", "feature")
    squash_merge_elsewhere(repo)
    commit(repo.elsewhere, "a.txt", "a, edited after the merge\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    assert "every changed file reached the default branch" in worktree.retire(repo.wt, session_id="S1")


def test_retire_refuses_a_squash_merge_that_left_part_of_the_work_out(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    commit(repo.wt, "a.txt", "a\n")
    git(repo.wt, "push", "-q", "origin", "feature")
    squash_merge_elsewhere(repo)
    commit(repo.wt, "b.txt", "written after the merge\n")
    with pytest.raises(worktree.Refused, match="not merged"):
        worktree.retire(repo.wt, session_id="S1")


def test_retire_refuses_the_main_checkout(repo):
    with pytest.raises(worktree.Refused, match="main checkout"):
        worktree.retire(repo.main, session_id="S1")


def test_retire_refuses_when_the_current_directory_is_inside_the_worktree(repo, monkeypatch):
    merged_feature(repo)
    os.makedirs(f"{repo.wt}/docs")
    monkeypatch.chdir(f"{repo.wt}/docs")
    with pytest.raises(worktree.Refused, match="current directory"):
        worktree.retire(repo.wt, session_id="S1")
    assert os.path.exists(repo.wt)


def test_retire_refuses_a_worktree_inside_another_live_sessions_claim(repo):
    merged_feature(repo, session="S2")
    board.touch("S2", goal="reviewing the feature")
    with pytest.raises(worktree.Refused, match="held by S2 .*reviewing the feature"):
        worktree.retire(repo.wt, session_id="S1")
    assert os.path.exists(repo.wt)
    stale = board.load("S2")
    stale.seen = time.time() - board.STALE_SECONDS - 1
    board.save(stale)
    out = worktree.retire(repo.wt, session_id="S1")  # a stale claim does not hold the tree
    assert not os.path.exists(repo.wt) and "stale claims of S2" in out
    assert board.load("S2").claims == [] and "Retired worktree" in board.inbox("S2")[0]["text"]
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")  # so the path is free again


def test_retire_refuses_a_locked_worktree(repo):
    merged_feature(repo)
    git(repo.main, "worktree", "lock", "--reason", "on a removable disk", repo.wt)
    with pytest.raises(worktree.Refused, match="locked .*removable disk"):
        worktree.retire(repo.wt, session_id="S1")


@pytest.mark.parametrize("path", ["", "relative/path", "missing", "subfolder", "plain folder"])
def test_retire_refuses_anything_that_is_not_a_worktree_top(repo, path, monkeypatch):
    merged_feature(repo)
    os.makedirs(f"{repo.wt}/sub")
    os.makedirs(f"{repo.root}/plain")
    monkeypatch.chdir(repo.main)  # an empty or relative path must never fall back to the current directory
    given = {"missing": f"{repo.root}/gone", "subfolder": f"{repo.wt}/sub",
             "plain folder": f"{repo.root}/plain"}.get(path, path)
    with pytest.raises(worktree.Refused):
        worktree.retire(given, session_id="S1")
    assert os.path.exists(repo.wt) and os.path.exists(repo.main)


def test_retire_with_a_detached_head_deletes_no_branch(repo):
    merged_feature(repo)
    git(repo.wt, "checkout", "-q", "--detach")
    out = worktree.retire(repo.wt, session_id="S1")
    assert "no branch to delete" in out and exists(repo.main, "refs/heads/feature")


def test_delete_remote_removes_the_remote_branch_at_the_verified_commit(repo):
    merged_feature(repo)
    out = worktree.retire(repo.wt, session_id="S1", delete_remote=True)
    assert "Deleted remote branch origin refs/heads/feature" in out
    assert not exists(repo.remote, "refs/heads/feature")


def test_delete_remote_keeps_a_remote_branch_that_moved_on(repo):
    merged_feature(repo)
    git(repo.elsewhere, "fetch", "-q", "origin")
    git(repo.elsewhere, "checkout", "-q", "-b", "feature", "origin/feature")
    moved = commit(repo.elsewhere, "late.txt", "pushed from another machine\n")
    git(repo.elsewhere, "push", "-q", "origin", "feature")
    out = worktree.retire(repo.wt, session_id="S1", delete_remote=True)
    assert "Kept remote branch" in out
    assert git(repo.remote, "rev-parse", "refs/heads/feature") == moved


def test_a_path_a_retirement_removed_can_be_created_again(repo):
    merged_feature(repo)
    worktree.retire(repo.wt, session_id="S1", delete_remote=True)
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    assert git(repo.wt, "branch", "--show-current") == "feature"
    assert board.load("S1").claims == [f"{repo.wt}/**"]
    commit(repo.wt, "second.txt", "second round\n")
    git(repo.wt, "push", "-q", "-u", "origin", "feature")
    git(repo.wt, "push", "-q", "origin", "HEAD:main")
    worktree.retire(repo.wt, session_id="S1")
    assert not os.path.exists(repo.wt) and board.load("S1").claims == []


def test_retire_lands_the_merged_work_in_a_clean_main_checkout(repo):
    merged_feature(repo)
    out = worktree.retire(repo.wt, session_id="S1")
    assert "Landed" in out
    assert os.path.exists(f"{repo.main}/feature.txt")


# land

def advance_remote_main(repo):
    commit(repo.elsewhere, "news.txt", "from another session\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    return git(repo.elsewhere, "rev-parse", "HEAD")


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_reserved_file_protected_by_the_os_allows_a_linked_checkout_but_holds_landing(repo, need_sandbox):
    """The same sandbox that refuses a direct edit must stay in force through both CLI operations."""
    main, linked = Path(repo.main), Path(repo.wt)
    name = "app/.mcp.json"
    before = commit(main, name, "{}\n")
    git(main, "push", "-q", "origin", "main")
    git(repo.elsewhere, "pull", "-q", "--ff-only")
    commit(repo.elsewhere, "next.md", "approved content\n")
    commit(repo.elsewhere, name, "{ }\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    denied = " ".join(f'(literal "{p / name}")' for p in (main, linked))
    prefix = ["/usr/bin/sandbox-exec", "-p", f"(version 1)(allow default)(deny file-write* {denied})"]
    control = subprocess.run([*prefix, "/usr/bin/touch", str(main / name)], capture_output=True, text=True, timeout=15)
    assert control.returncode and "Operation not permitted" in control.stderr, control.stderr
    cli = [*prefix, sys.executable, "-BS", "-m", "synthesis.cli", "--session", "S1", "worktree"]
    root = Path(__file__).resolve().parents[1]
    made = subprocess.run([*cli, "create", repo.main, repo.wt, "topic"], cwd=root, capture_output=True, text=True, timeout=60)
    assert made.returncode == 0 and name in made.stdout, (made.stdout, made.stderr)
    assert not (linked / name).exists() and (linked / "README.md").read_text() == "hello\n"
    held = subprocess.run([*cli, "land", repo.wt], cwd=root, capture_output=True, text=True, timeout=60)
    assert held.returncode == 1 and name in held.stdout and "reserved" in held.stdout, (held.stdout, held.stderr)
    assert git(main, "rev-parse", "HEAD") == before and not (main / "next.md").exists()
    assert (main / name).read_text() == "{}\n" and git(main, "status", "--porcelain") == ""


def test_land_fast_forwards_a_clean_main_checkout_that_is_behind(repo):
    head = advance_remote_main(repo)
    open(f"{repo.main}/untracked-note.md", "w").close()  # untracked files never block a fast-forward
    assert worktree.land(repo.main)[0]
    assert git(repo.main, "rev-parse", "HEAD") == head
    assert worktree.land(repo.main) == (True, f"Main checkout {repo.main} is already at origin/main ({head[:12]})")


def test_land_names_why_it_did_not_move_the_main_checkout(repo):
    before = git(repo.main, "rev-parse", "HEAD")
    commit(repo.elsewhere, "README.md", "hello, edited elsewhere\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    with open(f"{repo.main}/README.md", "a") as handle:
        handle.write("edit in progress\n")
    landed, why = worktree.land(repo.main)
    assert not landed and "uncommitted" in why and "README.md" in why
    git(repo.main, "checkout", "-q", "--", "README.md")
    commit(repo.main, "local.txt", "local only\n")
    landed, why = worktree.land(repo.main)
    assert not landed and "diverged" in why
    git(repo.main, "reset", "-q", "--hard", "origin/main")
    commit(repo.main, "ahead.txt", "not pushed\n")
    landed, why = worktree.land(repo.main)
    assert not landed and "ahead" in why
    git(repo.main, "checkout", "-q", "-b", "side", before)
    landed, why = worktree.land(repo.main)
    assert not landed and "is on side, not main" in why


def test_land_reports_a_fast_forward_that_would_overwrite_an_untracked_file(repo):
    advance_remote_main(repo)
    with open(f"{repo.main}/news.txt", "w") as handle:
        handle.write("my own notes\n")
    landed, why = worktree.land(repo.main)
    assert not landed and "fast-forward" in why and "news.txt" in why
    with open(f"{repo.main}/news.txt") as kept:
        assert kept.read() == "my own notes\n"


def test_land_passes_uncommitted_work_the_remote_does_not_touch(repo):
    """R15: another session's edit in a file the remote did not change never keeps the main checkout from landing."""
    head = advance_remote_main(repo)
    with open(f"{repo.main}/README.md", "a") as handle:
        handle.write("edit in progress\n")
    landed, why = worktree.land(repo.main)
    assert landed and git(repo.main, "rev-parse", "HEAD") == head, why
    with open(f"{repo.main}/README.md") as kept:
        assert kept.read() == "hello\nedit in progress\n"


def test_land_accepts_any_checkout_of_the_repository(repo):
    worktree.create(repo.main, repo.wt, "feature", session_id="S1")
    head = advance_remote_main(repo)
    assert worktree.land(repo.wt)[0] and git(repo.main, "rev-parse", "HEAD") == head


# command line

def test_main_uses_the_harness_session_and_reports_refusals(repo, monkeypatch, capsys):
    monkeypatch.setenv("SYNTHESIS_SESSION", "S7")
    assert worktree.main(["create", repo.main, repo.wt, "feature"]) == 0
    assert board.load("S7").claims == [f"{repo.wt}/**"]
    assert worktree.main(["--session", "S8", "create", repo.main, f"{repo.wt}/inner", "other"]) == 1
    assert "held by S7" in capsys.readouterr().err
    assert worktree.main(["retire", repo.wt]) == 0  # no commits of its own, so already on main
    assert board.load("S7").claims == []
    assert worktree.main(["land", repo.main]) == 0
    commit(repo.elsewhere, "README.md", "hello, edited elsewhere\n")
    git(repo.elsewhere, "push", "-q", "origin", "main")
    with open(f"{repo.main}/README.md", "a") as handle:
        handle.write("edit in progress\n")
    assert worktree.main(["land", repo.main]) == 1
    assert "uncommitted" in capsys.readouterr().out
