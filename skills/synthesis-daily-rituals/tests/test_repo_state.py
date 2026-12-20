"""Every declared repository lands in exactly one state, and nothing is pulled over
uncommitted work. Real git repositories in a scratch directory, no network."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "repo_state.py"


def tips(root, *extra):
    result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--local-tips", str(root), *extra],
                            text=True, capture_output=True)
    assert "secret" not in result.stdout + result.stderr and str(root) not in result.stdout + result.stderr
    return result.returncode, json.loads(result.stdout)


def test_tip_comparison_includes_manual_and_secondary_branches_without_touching_a_clone(tmp_path):
    import hashlib
    origin, clone = origin_and_clone(tmp_path, "secret")
    manifest(tmp_path, "status: active\nrepos:\n  - name: secret\n    ritual_sync: no\n"
                       "    default_branches: [main, develop]\n  - name: old\n    status: archived\n")
    dormant = tmp_path / "idle" / ".agents"
    dormant.mkdir(parents=True)
    (dormant / "repos.yaml").write_text("status: dormant\nrepos:\n  - name: ignored\n")
    key = lambda branch: hashlib.sha256(("ws/secret:" + branch).encode()).hexdigest()[:16]
    code, report = tips(tmp_path)
    assert code == 0 and report["workspaces"] == report["repositories"] == 1
    assert report["tips"] == sorted([[key(b), git(clone, "rev-parse", b), "clean",
                                      "checked-out" if b == "main" else "other"] for b in ("main", "develop")])
    other = tmp_path / "other.json"
    other.write_text(json.dumps(report))
    code, same = tips(tmp_path, "--compare-tips", str(other))
    assert code == 0 and same["comparison"]["matching"] == 2
    git(clone, "switch", "-q", "develop")
    commit(clone, "pending")
    commit(origin, "remote")
    (clone / "untracked-secret").write_text("private")
    index = clone / ".git" / "index"
    before = index.read_bytes(), git(clone, "show-ref")
    code, result = tips(tmp_path, "--compare-tips", str(other))
    assert code == 1 and result["comparison"]["different"] == [key("develop")]
    assert result["comparison"]["worktree_differences"] == sorted([key("main"), key("develop")])
    assert result["comparison"]["matching"] == 1 and result["dirty_repositories"] == 1
    assert all(t[2] == "dirty" for t in result["tips"])
    assert (index.read_bytes(), git(clone, "show-ref")) == before
    assert git(clone, "rev-parse", "origin/main") != git(origin, "rev-parse", "main")
    report["tips"].pop()
    other.write_text(json.dumps(report))
    assert tips(tmp_path, "--compare-tips", str(other))[1]["comparison"]["only_local"]
    report["tips"] *= 2
    other.write_text(json.dumps(report))
    assert tips(tmp_path, "--compare-tips", str(other))[0] == 2
    for option in ("--fetch", "--ff", "--skip=secret"):
        assert tips(tmp_path, option)[0] == 2
    assert (index.read_bytes(), git(clone, "show-ref")) == before


def test_local_tip_inventory_detects_missing_branches_and_rejects_ambiguous_paths(tmp_path):
    _, clone = origin_and_clone(tmp_path, "secret")
    git(clone, "switch", "-q", "-c", "feature")
    listing = "status: active\nrepos:\n  - name: secret\n    default_branches: [main, absent]\n"
    root = manifest(tmp_path, listing)
    code, result = tips(tmp_path)
    assert code == 2 and result["other_checkouts"] == 1
    assert len(result["tips"]) == 2 and sum(t[1] is None for t in result["tips"]) == 1
    (root / "alias").symlink_to(clone)
    for bad in ("alias", "../origins/secret", "secret/../secret"):
        manifest(tmp_path, listing.replace("name: secret", "name: secret\n    path: " + bad))
        assert tips(tmp_path)[0] == 2
    manifest(tmp_path, listing.replace("main, absent", "main, main"))
    assert tips(tmp_path)[0] == 2
    manifest(tmp_path, listing.replace("active", "dormant"))
    assert tips(tmp_path)[0] == 2


@pytest.fixture(autouse=True)
def git_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "local-state"))
    config = tmp_path / "gitconfig"
    config.write_text("[user]\n\temail = test@example.com\n\tname = test\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(path: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(path: Path, name: str) -> None:
    (path / name).write_text(name, encoding="utf-8")
    git(path, "add", name)
    git(path, "commit", "-qm", name)


def origin_and_clone(tmp_path: Path, name: str) -> tuple[Path, Path]:
    origin = tmp_path / "origins" / name
    origin.mkdir(parents=True)
    git(origin, "init", "-q")
    commit(origin, "first")
    git(origin, "branch", "develop")
    clone = tmp_path / "ws" / name
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    git(clone, "branch", "--track", "develop", "origin/develop")
    return origin, clone


def run(*args: str) -> tuple[int, dict]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args, "--json"], capture_output=True, text=True,
                          env={**os.environ})
    assert done.stdout, done.stderr
    report = json.loads(done.stdout)
    return done.returncode, {r["name"]: r for r in report["repositories"]}


def manifest(tmp_path: Path, body: str) -> Path:
    (tmp_path / "ws" / ".agents").mkdir(parents=True, exist_ok=True)
    (tmp_path / "ws" / ".agents" / "repos.yaml").write_text(body, encoding="utf-8")
    return tmp_path / "ws"


def test_every_declared_repo_has_exactly_one_state(tmp_path: Path) -> None:
    origin, _ = origin_and_clone(tmp_path, "behind")
    commit(origin, "second")
    _, current = origin_and_clone(tmp_path, "current")
    git(current, "branch", "--unset-upstream")
    root = manifest(tmp_path, "workspace: demo\nrepos:\n"
                              "  - name: behind\n    ritual_sync: yes\n    default_branches: [main, develop]\n"
                              "  - name: current\n    ritual_sync: yes\n"
                              "  - name: absent\n    ritual_sync: yes\n"
                              "  - name: skipped\n    ritual_sync: no\n")
    code, repos = run("--workspace-root", str(root), "--fetch")
    assert {n: r["state"] for n, r in repos.items()} == {
        "behind": "BEHIND", "current": "BLIND", "absent": "UNREACHABLE", "skipped": "EXCLUDED"}
    assert code == 2  # BLIND and UNREACHABLE are never a clean run


def test_without_fetch_a_level_branch_is_cached_not_current(tmp_path: Path) -> None:
    origin_and_clone(tmp_path, "one")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n")
    assert run("--workspace-root", str(root))[1]["one"]["state"] == "CACHED"
    assert run("--workspace-root", str(root), "--fetch")[1]["one"]["state"] == "CURRENT"


def test_a_dormant_workspace_syncs_nothing(tmp_path: Path) -> None:
    origin_and_clone(tmp_path, "one")
    root = manifest(tmp_path, "status: dormant\nrepos:\n  - name: one\n    ritual_sync: yes\n")
    assert run("--workspace-root", str(root))[1]["one"]["state"] == "EXCLUDED"


def test_duplicate_or_missing_names_are_refused(tmp_path: Path) -> None:
    root = manifest(tmp_path, "repos:\n  - name: one\n  - name: one\n")
    done = subprocess.run([sys.executable, str(SCRIPT), "--workspace-root", str(root)], capture_output=True, text=True)
    assert done.returncode == 2 and "unique names" in done.stderr


@pytest.mark.parametrize("bad_record", [False, True])
def test_sync_checks_claims_at_the_update_even_when_no_skip_was_supplied(tmp_path, bad_record):
    origin, clone = origin_and_clone(tmp_path, "reserved")
    other, free = origin_and_clone(tmp_path, "free")
    commit(origin, "incoming")
    git(origin, "switch", "-q", "develop")
    commit(origin, "second")
    commit(other, "incoming")
    root = manifest(tmp_path, "repos:\n  - name: reserved\n    ritual_sync: yes\n    default_branches: [main, develop]\n"
                              "  - name: free\n    ritual_sync: yes\n    default_branches: [main]\n")
    folder = Path(os.environ["SYNTHESIS_HOME"]) / "board" / "sessions"
    folder.mkdir(parents=True)
    record = folder / "worker.json"
    record.write_text("{" if bad_record else json.dumps(
        {"session": "worker", "claims": [str(clone / "incoming")]}))
    before = git(clone, "rev-parse", "main", "develop")
    status, report = run("--workspace-root", str(root), "--fetch", "--ff")
    assert status == 1 and report["reserved"]["state"] == "DECISION"
    assert all("claim" in b["reason"] and "forwarded" not in b for b in report["reserved"]["branches"])
    assert git(clone, "rev-parse", "main", "develop") == before and not (clone / "incoming").exists()
    assert (free / "incoming").exists() == (not bad_record)
    record.write_text(json.dumps({"session": "worker", "claims": []}))
    status, report = run("--workspace-root", str(root), "--fetch", "--ff")
    assert status == 0 and git(clone, "rev-parse", "main", "develop") == git(origin, "rev-parse", "main", "develop")
    assert (clone / "incoming").read_text() == "incoming" and (free / "incoming").exists()


def test_split_install_can_read_alone_and_needs_a_claim_reader_to_advance(tmp_path):
    import shutil

    origin, clone = origin_and_clone(tmp_path, "one")
    commit(origin, "incoming")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n    default_branches: [main]\n")
    script = tmp_path / "collection" / "skills" / "daily" / "scripts" / SCRIPT.name
    script.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, script)
    package = tmp_path / "collection" / "synthesis"
    package.mkdir()
    for name in ("__init__.py", "yamlish.py"):
        shutil.copyfile(SCRIPT.parents[3] / "synthesis" / name, package / name)

    def check(*actions):
        result = subprocess.run([sys.executable, "-I", "-B", str(script), "--workspace-root", str(root),
                                 "--fetch", "--json", *actions], capture_output=True, text=True)
        assert "Traceback" not in result.stderr
        return json.loads(result.stdout)["repositories"][0]["state"]

    assert check() == "BEHIND"
    assert check("--ff") == "DECISION" and not (clone / "incoming").exists()
    runtime = Path(os.environ["SYNTHESIS_HOME"]) / "current"
    runtime.parent.mkdir(exist_ok=True)
    runtime.symlink_to(SCRIPT.parents[3], target_is_directory=True)
    assert check("--ff") == "CURRENT" and (clone / "incoming").is_file()


def test_secondary_branch_stays_put_in_a_repository_with_uncommitted_work(tmp_path):
    origin, clone = origin_and_clone(tmp_path, "local")
    git(origin, "switch", "-q", "develop")
    commit(origin, "second")
    root = manifest(tmp_path, "repos:\n  - name: local\n    ritual_sync: yes\n    default_branches: [main, develop]\n")
    (clone / "first").write_text("staged version")
    git(clone, "add", "first")
    (clone / "first").write_text("current version")
    tip = git(clone, "rev-parse", "develop")
    code, report = run("--workspace-root", str(root), "--fetch", "--ff")
    assert code == 1 and report["local"]["state"] == "DIRTY"
    assert git(clone, "rev-parse", "develop") == tip
    assert git(clone, "show", ":first") == "staged version" and (clone / "first").read_text() == "current version"


def test_ff_forwards_clean_branches_checked_out_or_not(tmp_path: Path) -> None:
    origin, clone = origin_and_clone(tmp_path, "one")
    commit(origin, "second")
    git(origin, "checkout", "-q", "develop")
    commit(origin, "dev-two")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n    default_branches: [main, develop]\n")
    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    assert repos["one"]["state"] == "CURRENT" and code == 0
    assert git(clone, "rev-parse", "main") == git(origin, "rev-parse", "main")
    assert git(clone, "rev-parse", "develop") == git(origin, "rev-parse", "develop")
    assert (clone / "second").is_file()


def test_uncommitted_changes_are_listed_and_never_pulled_over(tmp_path: Path) -> None:
    """FLEET-AC-10: arriving on a Mac with local edits refuses the pull and lists them."""
    origin, clone = origin_and_clone(tmp_path, "one")
    commit(origin, "second")
    (clone / "first").write_text("local edit", encoding="utf-8")
    before = git(clone, "rev-parse", "HEAD")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n")
    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    assert repos["one"]["state"] == "DIRTY" and code == 1
    assert repos["one"]["dirty"] == [" M first"]
    assert git(clone, "rev-parse", "HEAD") == before
    assert (clone / "first").read_text(encoding="utf-8") == "local edit"


@pytest.mark.parametrize("collision", [True, False])
def test_an_ignored_local_file_survives_the_fast_forward(tmp_path: Path, collision: bool) -> None:
    origin, clone = origin_and_clone(tmp_path, "one")
    local = clone / "notes.txt"
    with (clone / ".git/info/exclude").open("a", encoding="utf-8") as stream:
        stream.write("\n/notes.txt\n")
    local.write_bytes(b"notes saved only here\n")
    assert git(clone, "status", "--porcelain") == ""
    commit(origin, local.name if collision else "other")
    head = git(clone, "rev-parse", "HEAD")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n")

    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    assert local.read_bytes() == b"notes saved only here\n"
    branch, = repos["one"]["branches"]
    if collision:
        assert code == 1 and branch["state"] == repos["one"]["state"] == "DECISION"
        assert local.name in branch["reason"] and "forwarded" not in branch
        assert git(clone, "rev-parse", "HEAD") == head
        text = subprocess.run([sys.executable, str(SCRIPT), "--workspace-root", str(root), "--ff"],
                              capture_output=True, text=True)
        assert text.returncode == 1 and local.name in text.stdout
    else:
        assert code == 0 and branch["forwarded"] == 1
        assert git(clone, "rev-parse", "HEAD") == git(origin, "rev-parse", "HEAD")


def test_sync_preserves_the_index_and_edits_of_another_worktree(tmp_path: Path) -> None:
    origin, clone = origin_and_clone(tmp_path, "one")
    linked = tmp_path / "second checkout"
    git(clone, "worktree", "add", "-q", str(linked), "develop")
    head = git(linked, "rev-parse", "HEAD")
    (linked / "first").write_bytes(b"staged here\n")
    git(linked, "add", "first")
    (linked / "first").write_bytes(b"also edited after staging\n")
    staged = git(linked, "diff", "--cached", "--binary")
    assert staged
    git(origin, "checkout", "-q", "develop")
    commit(origin, "incoming")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n    default_branches: [main, develop]\n")

    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    main, develop = repos["one"]["branches"]
    assert code == 1 and repos["one"]["state"] == develop["state"] == "DECISION"
    assert main["state"] == "CURRENT" and "forwarded" not in develop
    assert "develop" in develop["reason"]
    assert git(linked, "rev-parse", "HEAD") == head
    assert git(linked, "diff", "--cached", "--binary") == staged
    assert (linked / "first").read_bytes() == b"also edited after staging\n"
    assert not (linked / "incoming").exists()


def test_ahead_or_diverged_is_a_decision_and_skip_leaves_a_repo_alone(tmp_path: Path) -> None:
    origin, clone = origin_and_clone(tmp_path, "one")
    commit(clone, "local-only")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n")
    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    assert repos["one"]["state"] == "DECISION" and repos["one"]["branches"][0]["ahead"] == 1 and code == 1
    commit(origin, "remote-only")
    _, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    branch = repos["one"]["branches"][0]
    assert repos["one"]["state"] == "DECISION" and (branch["ahead"], branch["behind"]) == (1, 1)
    held_origin, held = origin_and_clone(tmp_path, "held")
    commit(held_origin, "second")
    root = manifest(tmp_path, "repos:\n  - name: held\n    ritual_sync: yes\n")
    _, repos = run("--workspace-root", str(root), "--fetch", "--ff", "--skip", "held")
    assert repos["held"]["state"] == "BEHIND" and not (held / "second").exists()


def test_a_commit_whose_change_the_upstream_holds_as_a_copy_is_no_decision_and_never_forced(tmp_path: Path) -> None:
    """A handoff publishes a session's commit from a clean checkout of the upstream (R15). A checkout that could not
    land holds that commit by its own id: by content it is only behind, it says how many such copies it holds, and
    `--ff` leaves it to `synthesis worktree land`, since no fast-forward reaches the upstream from there."""
    origin, clone = origin_and_clone(tmp_path, "one")
    commit(clone, "shared")  # here, and as a copy on the origin with other words, then one more there
    (origin / "shared").write_text("shared", encoding="utf-8")
    git(origin, "add", "shared")
    git(origin, "commit", "-qm", "the same change, published from a clean checkout")
    commit(origin, "later")
    before = git(clone, "rev-parse", "HEAD")
    root = manifest(tmp_path, "repos:\n  - name: one\n    ritual_sync: yes\n")
    code, repos = run("--workspace-root", str(root), "--fetch", "--ff")
    branch = repos["one"]["branches"][0]
    assert repos["one"]["state"] == "BEHIND" and code == 0, repos
    assert (branch["ahead"], branch["behind"], branch["published"]) == (0, 1, 1)
    assert git(clone, "rev-parse", "HEAD") == before


def test_discover_finds_every_repo_and_reports_a_detached_head(tmp_path: Path) -> None:
    _, one = origin_and_clone(tmp_path, "one")
    _, two = origin_and_clone(tmp_path, "two")
    git(two, "checkout", "-q", "--detach")
    nested = tmp_path / "ws" / "group" / "three"
    nested.mkdir(parents=True)
    git(nested, "init", "-q")
    git(one, "worktree", "add", "-q", str(tmp_path / "ws" / "group" / "linked"), "-b", "side")
    code, repos = run("--discover", str(tmp_path / "ws"))
    assert set(repos) == {"one", "two", "group/three"}  # a linked worktree is its repo's, not a second repo
    assert repos["two"]["state"] == "BLIND" and repos["group/three"]["state"] == "BLIND"
    assert code == 2
