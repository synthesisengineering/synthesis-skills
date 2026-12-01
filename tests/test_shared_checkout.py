"""Sessions that share one checkout publish and land without touching each other's work (R15).

2026-12-01: several sessions with disjoint claims shared one checkout of a records repository. The checkout's main and
the remote's main had both moved on. One session's tracked edits and untracked files, one of them at a path the remote
now tracked with other bytes, blocked another session's merge and push: `synthesis handoff` stopped at the divergence
and left the integration to be done by hand, in a checkout that held every session's work, and nothing kept each
session's work apart. Every repository here is a synthetic one in the test's own folder.
"""

import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from synthesis import board, cli

SEED = {
    "projects/alpha/CONTEXT.md": "# alpha\nstate: started\n",
    "projects/alpha/REFERENCE.md": "# alpha reference\n",
    "projects/beta/CONTEXT.md": "# beta\nstate: started\n",
    "projects/index.yaml": "- id: alpha\n  status: active\n- id: beta\n  status: active\n",
}
A_WORK = {"projects/alpha/CONTEXT.md": "# alpha\nstate: finished by A\n", "projects/alpha/decisions.md": "A decided\n"}
B_WIP = {"projects/beta/CONTEXT.md": "# beta\nstate: B is half way\n", "projects/beta/notes.md": "B's own notes\n",
         "projects/beta/staged.md": "staged by B\n"}
UPSTREAM = {"projects/beta/CONTEXT.md": "# beta\nstate: changed on another Mac\n",
            "projects/beta/notes.md": "notes from another Mac\n",
            "projects/alpha/REFERENCE.md": "# alpha reference\nadded on another Mac\n"}


def git(path, *args) -> str:
    done = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
    assert done.returncode == 0, f"git {' '.join(args)} in {path}: {done.stderr}"
    return done.stdout.strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def blob(repo, ref: str, rel: str):
    """A file's text at a ref, or None where the ref has no such file."""
    done = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{rel}"], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else None


@pytest.fixture
def world(tmp_path):
    """A records repository published to a bare remote, the one checkout of it that two sessions share, and a clone
    that stands in for another Mac."""
    root = Path(os.path.realpath(tmp_path))
    remote, records, elsewhere = root / "records.git", root / "records", root / "elsewhere"
    git(root, "init", "-q", "--bare", "-b", "main", str(remote))
    git(root, "clone", "-q", str(remote), str(records))
    for rel, text in SEED.items():
        write(records / rel, text)
    git(records, "add", "-A")
    git(records, "commit", "-q", "-m", "Start")
    git(records, "push", "-q", "origin", "main")
    git(root, "clone", "-q", str(remote), str(elsewhere))
    return SimpleNamespace(root=root, remote=remote, records=records, elsewhere=elsewhere)


def both_mains_move(w) -> str:
    """The checkout's state on 2026-12-01: another Mac has published, session B holds a commit here that no remote has
    and work in progress (a tracked edit where the remote changed the file, an untracked file at a path the remote now
    tracks with other bytes, a staged new file), and session A has finished its own work. Returns B's commit."""
    for rel, text in UPSTREAM.items():
        write(w.elsewhere / rel, text)
    git(w.elsewhere, "add", "-A")
    git(w.elsewhere, "commit", "-q", "-m", "Update project records")
    git(w.elsewhere, "push", "-q", "origin", "main")
    write(w.records / "projects/beta/plan.md", "beta plan\n")
    git(w.records, "add", "projects/beta/plan.md")
    git(w.records, "commit", "-q", "-m", "Update project records", "-o", "projects/beta/plan.md")  # by hand, never pushed
    mine = git(w.records, "rev-parse", "HEAD")
    for rel, text in B_WIP.items():
        write(w.records / rel, text)
    git(w.records, "add", "projects/beta/staged.md")
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    return mine


def assert_b_is_intact(w, b_commit: str) -> None:
    """Session B's uncommitted bytes, its staged file, its commit no remote holds and its claim, all as B left them:
    nothing stashed, moved or committed by another session."""
    for rel, text in B_WIP.items():
        assert (w.records / rel).read_text(encoding="utf-8") == text, rel
    assert git(w.records, "diff", "--cached", "--name-only") == "projects/beta/staged.md"
    assert git(w.records, "merge-base", "--is-ancestor", b_commit, "HEAD") == ""
    assert git(w.records, "stash", "list") == ""
    assert board.load("B").claims == [f"{w.records}/projects/beta/**"]


def test_handoff_publishes_only_its_own_work_from_a_shared_checkout_where_both_mains_moved(world, capsys):
    """The reproduction: session A hands off through the ordinary entry point while B's work waits in the same
    checkout. A's work reaches the remote, integrated with what the other Mac published, from a clean checkout of the
    remote; nothing of B's goes with it, nothing of B's is touched, and B is told what keeps the checkout behind."""
    w = world
    assert cli.main(["--session", "A", "claim", f"{w.records}/projects/alpha", "--project", "alpha", "--goal", "finish alpha"]) == 0
    assert cli.main(["--session", "B", "claim", f"{w.records}/projects/beta", "--project", "beta", "--goal", "work on beta"]) == 0
    before = git(w.remote, "rev-parse", "main")
    b_commit = both_mains_move(w)
    capsys.readouterr()

    code = cli.main(["--session", "A", "handoff", "-m", "Update project records"])
    report = capsys.readouterr().out.rstrip().splitlines()
    assert code == 0 and report[-1].startswith("READY"), report

    assert git(w.remote, "merge-base", "--is-ancestor", before, "main") == ""  # a fast-forward of the remote, never forced
    upstream = git(w.remote, "rev-parse", "main~1")
    published = git(w.remote, "diff", "--name-only", f"{upstream}", "main").splitlines()
    assert sorted(published) == sorted(A_WORK), report  # A's own work and nothing else
    for rel, text in {**A_WORK, **UPSTREAM}.items():
        assert blob(w.remote, "main", rel) == text, rel  # A's work beside everything the other Mac published
    assert blob(w.remote, "main", "projects/beta/plan.md") is None  # B's commit stays B's to publish
    assert blob(w.remote, "main", "projects/beta/staged.md") is None
    assert git(w.records, "status", "--porcelain", "--", "projects/alpha") == ""  # A's work is committed here too

    assert_b_is_intact(w, b_commit)
    told = " ".join(m["text"] for m in board.inbox("B"))
    assert "projects/beta/notes.md" in told and b_commit[:12] in told, told  # the owner hears what waits, once
    assert git(w.records, "worktree", "list", "--porcelain").count("worktree ") == 1  # no integration checkout left
