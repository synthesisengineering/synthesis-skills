"""R5 and R11 (2026-11-25, 2026-11-29): the claims of a thread a Codex session delegated to are that session's own.

Codex gives each thread a session. A thread the principal starts is its own session; a thread an agent spawns, and any
it spawns in turn, works in the session of the thread that began it all, which its rollout's first line names
(`session_id`, beside the thread's own `id`). Codex hands its hooks the session's id and a thread's shell the thread's
own (`CODEX_THREAD_ID`). So a delegated thread's `synthesis claim` was filed under the thread's id, while the write check
and the commit hook judged by the session's, and took the thread's own claimed file for a peer's: a child and a grandchild
on 2026-11-25, then two children with disjoint paths on 2026-11-29, each refused until it released its claims and the
parent claimed them, and the parent alone could then commit. A delegated thread's seat now records the session it works
in, and every check of who owns a path counts a session's seats as one owner; a peer, a thread of another session, keeps
its claims to itself, both ways. The rollout lines below follow the format Codex 0.171 wrote, with every id made up.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import board, cli, hook, paths

CHECK = Path(__file__).resolve().parents[1] / "synthesis" / "commit_check.py"
ROOT = "01a22880-0000-7000-8000-000000000001"   # the session the principal started
A, B = "01a22881-0000-7000-8000-000000000002", "01a22882-0000-7000-8000-000000000003"  # two threads it spawned
G = "01a22883-0000-7000-8000-000000000004"      # a thread A spawned
PEER = "01a22884-0000-7000-8000-000000000005"   # another session


def _rollout(thread: str, session: str, parent: str = "", depth: int = 0) -> str:
    """A thread's rollout, its first line as Codex writes it: the thread's id, its session's, and for a spawned thread
    the thread that spawned it."""
    path = paths.codex_home() / "sessions" / "2026" / "11" / "29" / f"rollout-2026-11-29T13-20-0{depth}-{thread}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    spawned = {"subagent": {"thread_spawn": {"parent_thread_id": parent, "depth": depth, "agent_path": f"/root/worker_{thread[-1]}",
                                             "agent_nickname": "Worker", "agent_role": None}}}
    meta = {"id": thread, "session_id": session, "timestamp": "2026-11-29T18:20:00.000Z", "cwd": "/work",
            "originator": "Codex Desktop", "cli_version": "0.171.0", "source": spawned if parent else "vscode",
            "thread_source": "subagent" if parent else "user", **({"parent_thread_id": parent} if parent else {}),
            "base_instructions": {"text": "x" * 4096}}
    path.write_text(json.dumps({"timestamp": "2026-11-29T18:20:00.000Z", "type": "session_meta", "payload": meta}) + "\n"
                    + json.dumps({"timestamp": "2026-11-29T18:20:01.000Z", "type": "event_msg", "payload": {"type": "task_started"}})
                    + "\n", encoding="utf-8")
    return str(path)


@pytest.fixture
def threads():
    """The principal's session, two threads its agent spawned, one the first of them spawned, and a peer session."""
    return {ROOT: _rollout(ROOT, ROOT), A: _rollout(A, ROOT, ROOT, 1), B: _rollout(B, ROOT, ROOT, 1),
            G: _rollout(G, ROOT, A, 2), PEER: _rollout(PEER, PEER)}


@pytest.fixture
def repo(tmp_path):
    """A repository whose pre-commit hook is the commit check, as the global hooks run it."""
    root = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    hook_file = root / ".git" / "hooks" / "pre-commit"
    hook_file.parent.mkdir(exist_ok=True)
    hook_file.write_text(f"#!/bin/sh\nexec {sys.executable} -S {CHECK}\n")
    hook_file.chmod(0o755)
    return root


def _claim(monkeypatch, thread: str, *targets) -> int:
    """`synthesis claim` run in a thread's shell, which carries the thread's own id."""
    monkeypatch.setenv("CODEX_THREAD_ID", thread)
    try:
        return cli.main(["claim", *map(str, targets)])
    finally:
        monkeypatch.delenv("CODEX_THREAD_ID")


def _release(monkeypatch, thread: str, *targets) -> int:
    monkeypatch.setenv("CODEX_THREAD_ID", thread)
    try:
        return cli.main(["release", *map(str, targets)])
    finally:
        monkeypatch.delenv("CODEX_THREAD_ID")


def _write(threads, thread: str, target: Path, session: str = ROOT) -> str:
    """An apply_patch call from a thread, as Codex's hook hands it over: the session's id and the thread's rollout.
    What the hook printed: empty when it let the write through."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        hook.pre_tool_use({"session_id": session, "transcript_path": threads[thread], "cwd": str(target.parent),
                           "tool_name": "apply_patch",
                           "tool_input": {"command": f"*** Begin Patch\n*** Add File: {target}\n+a line\n*** End Patch\n"}})
    return out.getvalue()


def _commit(repo: Path, thread: str, *names: str) -> subprocess.CompletedProcess:
    """A commit made in a thread's shell: the commit check reads who commits from the thread's own id."""
    for name in names:
        (repo / name).write_text(f"{name} from {thread}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", *names], check=True)
    env = {**os.environ, "CODEX_THREAD_ID": thread}
    return subprocess.run(["git", "-C", str(repo), "commit", "-qm", "work"], capture_output=True, text=True, env=env)


def test_two_children_write_and_commit_the_disjoint_paths_they_claimed_under_one_parent(threads, repo, monkeypatch):
    """R11's own case: two children, each with its own exact path, write and commit it."""
    assert _claim(monkeypatch, A, repo / "a.md") == 0 and _claim(monkeypatch, B, repo / "b.md") == 0
    assert _write(threads, A, repo / "a.md") == "" and _write(threads, B, repo / "b.md") == ""
    assert _commit(repo, A, "a.md").returncode == 0
    assert _commit(repo, B, "b.md").returncode == 0
    assert board.load(A).root == ROOT and board.load(B).root == ROOT  # each seat records the session it works in


def test_a_grandchild_writes_what_it_claimed(threads, repo, monkeypatch):
    """R5's second reproduction: a thread a child spawned works in the same session."""
    assert _claim(monkeypatch, G, repo / "g.md") == 0
    assert _write(threads, G, repo / "g.md") == ""
    assert _commit(repo, G, "g.md").returncode == 0 and board.load(G).root == ROOT


def test_the_session_and_its_threads_are_one_owner_for_writes_commits_and_claims(threads, repo, monkeypatch):
    """R11's workaround left the parent holding the paths, and only the parent could commit: a thread writes and commits
    what its parent or a sibling claimed, and the parent commits its threads' work."""
    assert _claim(monkeypatch, ROOT, repo / "parent.md") == 0 and _claim(monkeypatch, A, repo / "a.md") == 0
    assert _write(threads, B, repo / "parent.md") == "" and _write(threads, G, repo / "a.md") == ""
    assert _commit(repo, B, "parent.md", "a.md").returncode == 0
    assert _commit(repo, ROOT, "a.md").returncode == 0
    assert _claim(monkeypatch, B, repo / "a.md") == 0  # a sibling's claim is no conflict: both hold it
    assert board.load(ROOT).root == ""  # a session's own thread works in no other


def test_a_peers_claim_still_refuses_every_thread_of_another_session_and_theirs_refuse_the_peer(threads, repo, monkeypatch, capsys):
    assert _claim(monkeypatch, PEER, repo / "peer.md") == 0 and _claim(monkeypatch, A, repo / "a.md") == 0
    capsys.readouterr()
    assert _claim(monkeypatch, A, repo / "peer.md") == 1 and f"held by {PEER}" in capsys.readouterr().err
    for thread in (A, G, ROOT):
        assert f"claimed by session {PEER}" in _write(threads, thread, repo / "peer.md")
    refused = _commit(repo, A, "peer.md")
    assert refused.returncode != 0 and f"inside a claim held by {PEER}" in refused.stderr
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    assert f"claimed by session {A}" in _write(threads, PEER, repo / "a.md", session=PEER)
    refused = _commit(repo, PEER, "a.md")
    assert refused.returncode != 0 and f"inside a claim held by {A}" in refused.stderr
    assert _claim(monkeypatch, PEER, repo / "a.md") == 1


def test_a_thread_releases_only_its_own_claims(threads, repo, monkeypatch):
    """Each thread keeps its own seat, so a release with no paths takes back what that thread claimed and nothing else."""
    for thread, name in ((ROOT, "parent.md"), (A, "a.md"), (B, "b.md")):
        assert _claim(monkeypatch, thread, repo / name) == 0
    assert _release(monkeypatch, A) == 0
    assert board.load(A).claims == [] and board.load(B).claims == [board.as_claim(str(repo / "b.md"))]
    assert board.load(ROOT).claims == [board.as_claim(str(repo / "parent.md"))]


def test_the_hook_trusts_the_session_its_harness_names_never_a_seats_word(threads, repo, monkeypatch):
    """A seat records its session from its own thread's rollout, which a peer's shell could point anywhere: a peer that
    claims to work in another session only lets that session into its own claims; the hook judges the peer's write by
    the session Codex names."""
    forged = "01a22885-0000-7000-8000-000000000006"
    threads[forged] = _rollout(forged, ROOT, ROOT, 1)  # a rollout that says it works in ROOT's session
    assert _claim(monkeypatch, ROOT, repo / "parent.md") == 0 and _claim(monkeypatch, forged, repo / "forged.md") == 0
    assert f"claimed by session {ROOT}" in _write(threads, forged, repo / "parent.md", session=forged)
    assert _write(threads, ROOT, repo / "forged.md") == ""


@pytest.mark.parametrize("thread, root", [(A, ROOT), (G, ROOT), (ROOT, ""), (PEER, ""),
                                          ("01a22886-0000-7000-8000-000000000007", ""),  # a thread with no rollout here
                                          ("../../etc", ""), ("", "")])
def test_the_session_a_thread_works_in_is_read_from_its_rollout(threads, thread, root):
    assert paths.root_session(thread) == root


def test_an_archived_rollout_names_the_session_too(threads):
    archived = paths.codex_home() / "archived_sessions" / Path(threads[A]).name
    archived.parent.mkdir(parents=True, exist_ok=True)
    os.replace(threads[A], archived)
    assert paths.root_session(A) == ROOT


@pytest.mark.parametrize("first", ["not json", "[1, 2]", '{"payload": [1, 2]}', '{"payload": "thread"}',
                                   '{"payload": {"id": "%s", "session_id": "../.."}}' % A])
def test_a_rollout_whose_first_line_names_no_session_gives_none(first):
    """What a thread's first line holds is read, never trusted to be well formed."""
    path = paths.codex_home() / "sessions" / "2026" / "11" / "29" / f"rollout-2026-11-29T13-20-09-{A}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(first + "\n", encoding="utf-8")
    assert paths.root_session(A) == ""


# --- every other check of who owns a path asks the same owner ------------------------------------------------------------

def _git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def test_who_names_the_session_a_threads_seat_works_in(threads, repo, monkeypatch, capsys):
    assert _claim(monkeypatch, ROOT, repo / "parent.md") == 0 and _claim(monkeypatch, A, repo / "a.md") == 0
    capsys.readouterr()
    assert cli.main(["who"]) == 0
    rows = {line.split()[1]: line for line in capsys.readouterr().out.splitlines() if not line.startswith(" ")}
    assert rows[A].endswith(f"in session {ROOT}") and "in session" not in rows[ROOT]


def test_a_thread_makes_and_retires_a_worktree_inside_its_sessions_claim_and_a_peer_cannot(threads, tmp_path, monkeypatch):
    """`synthesis worktree` claims the tree it makes, and refuses to retire one inside another owner's claim: a thread
    works under its session's claim, and a peer still cannot."""
    from synthesis import worktree
    root = os.path.realpath(str(tmp_path))
    remote, seed, main = f"{root}/remote.git", f"{root}/seed", f"{root}/main"
    _git(root, "init", "-q", "--bare", "-b", "main", remote)
    _git(root, "init", "-q", "-b", "main", seed)
    Path(seed, "README.md").write_text("hello\n", encoding="utf-8")
    _git(seed, "add", "README.md")
    _git(seed, "commit", "-q", "-m", "first")
    _git(seed, "push", "-q", remote, "main")
    _git(root, "clone", "-q", remote, main)
    assert _claim(monkeypatch, ROOT, f"{root}/trees/**") == 0
    monkeypatch.setenv("CODEX_THREAD_ID", A)
    assert "Created worktree" in worktree.create(main, f"{root}/trees/a", "feature-a", session_id=A)
    assert board.load(A).root == ROOT
    monkeypatch.setenv("CODEX_THREAD_ID", PEER)
    with pytest.raises(worktree.Refused, match=f"held by {ROOT}"):
        worktree.create(main, f"{root}/trees/peer", "feature-peer", session_id=PEER)
    Path(f"{root}/trees/a/a.txt").write_text("work\n", encoding="utf-8")
    _git(f"{root}/trees/a", "add", "a.txt")
    _git(f"{root}/trees/a", "commit", "-q", "-m", "work")
    _git(f"{root}/trees/a", "push", "-q", "-u", "origin", "feature-a")
    _git(f"{root}/trees/a", "push", "-q", "origin", "HEAD:main")
    with pytest.raises(worktree.Refused, match=f"inside a claim held by {ROOT}"):
        worktree.retire(f"{root}/trees/a", session_id=PEER)
    monkeypatch.setenv("CODEX_THREAD_ID", B)
    assert "Removed worktree" in worktree.retire(f"{root}/trees/a", session_id=B)


def test_a_thread_sets_the_project_index_its_session_claimed_and_a_peer_cannot(threads, tmp_path, write_config):
    from synthesis import checkout
    knowledge = tmp_path / "knowledge"
    (knowledge / "projects").mkdir(parents=True)
    index = knowledge / "projects" / "index.yaml"
    index.write_text('- id: alpha\n  name: Alpha\n  status: active\n  last_session: "2026-11-28"\n', encoding="utf-8")
    _git(knowledge, "init", "-q", "-b", "main")
    _git(knowledge, "add", ".")
    _git(knowledge, "commit", "-q", "-m", "init")
    write_config({"knowledge_roots": [str(knowledge)]})
    board.claim(ROOT, [str(index)])
    with pytest.raises(ValueError, match=f"claimed by {ROOT}"):
        checkout.index_set("alpha", "last_session", "2026-11-29", PEER)
    assert "committed" in checkout.index_set("alpha", "last_session", "2026-11-29", A)
