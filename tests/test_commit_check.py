"""R2.1 and R3.3: the commit check refuses secrets, disclosures and other sessions' files."""

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from synthesis import board

CHECK = Path(__file__).resolve().parents[1] / "synthesis" / "commit_check.py"
# Two pieces: the commit check refuses any credential-shaped string and has no approval for one
# (Tier 0), yet the scanner's own tests must feed it one. The value is a fixture, never a real key.
FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
# Built from two pieces, as the AWS fixture is: Tier 0 has no approval path (Rajiv approved this fixture, 2026-10-13).
DOCS_IMAGE = "![](https://lh7-rt.googleusercontent.com/docsz/AD_4nXfixture?key=" + "Fixture_0123456789-abcd)"


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    hooks = root / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    hook = hooks / "pre-commit"
    hook.write_text(f"#!/bin/sh\nexec {sys.executable} -S {CHECK}\n")
    hook.chmod(0o755)
    return root


def _commit(repo, name, text, env_extra=None):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text)
    subprocess.run(["git", "-C", str(repo), "add", name], check=True)
    env = {**os.environ, **(env_extra or {})}
    return subprocess.run(["git", "-C", str(repo), "commit", "-qm", "test"], capture_output=True, text=True, env=env)


def test_a_commit_keeps_the_untracked_files_beside_it_recoverable(repo):
    """Plan item 13.5, part 1 (5.19.0): the snapshot every commit takes holds the files no commit has taken yet."""
    from synthesis import checkout
    assert _commit(repo, "first.md", "first\n").returncode == 0
    draft = repo / "drafts" / "draft.md"
    draft.parent.mkdir()
    draft.write_text("not committed yet\n")
    assert _commit(repo, "second.md", "second\n").returncode == 0
    rows = [r for r in checkout.journal(str(draft)) if r["reason"] == "commit"]
    assert rows and checkout.show(rows[0]["sha"], str(draft)) == b"not committed yet\n"


def test_a_commit_takes_one_snapshot_whatever_hooks_run(repo):
    """5.19.0's first review, M7: the snapshot ran at pre-commit and again at commit-msg, each with a full scan."""
    from synthesis import checkout
    hook = repo / ".git" / "hooks" / "commit-msg"
    hook.write_text(f'#!/bin/sh\nSYNTHESIS_GIT_HOOK=commit-msg exec {sys.executable} -S {CHECK} "$@"\n')
    hook.chmod(0o755)
    assert _commit(repo, "first.md", "first\n").returncode == 0
    (repo / "draft.md").write_text("draft\n")
    assert _commit(repo, "second.md", "second\n").returncode == 0
    assert [r["reason"] for r in checkout.journal()].count("commit") == 2  # one for each commit


def test_credentials_are_refused(repo):
    result = _commit(repo, "config.txt", f"key = {FAKE_AWS}\n")
    assert result.returncode != 0 and "looks like an AWS access key" in result.stderr


def test_a_docs_image_link_key_is_a_credential_and_its_redacted_form_passes(repo):
    result = _commit(repo, "meetings/standup.md", f"Notes\n{DOCS_IMAGE}\n")
    assert result.returncode != 0 and "Docs image link key" in result.stderr
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    redacted = DOCS_IMAGE.split("key=")[0] + "key=REDACTED)"
    assert _commit(repo, "meetings/standup.md", f"Notes\n{redacted}\n").returncode == 0


def test_a_docs_images_rt_link_key_is_refused_too(repo):
    """2026-10-20: Gemini notes link docs.google.com/docs-images-rt/ with the same kind of key, and 14 were
    committed past a pattern that knew only googleusercontent.com. The approved fixture's key, another host."""
    rt = DOCS_IMAGE.replace("lh7-rt.googleusercontent.com/docsz/AD_4nXfixture", "docs.google.com/docs-images-rt/AD_4nXfixture=s2048")
    result = _commit(repo, "meetings/review.md", f"Notes\n{rt}\n")
    assert result.returncode != 0 and "Docs image link key" in result.stderr


def test_ordinary_commit_passes(repo):
    assert _commit(repo, "notes.md", "nothing secret here\n").returncode == 0


def test_the_tests_of_a_project_with_an_end_may_not_outgrow_its_product(repo, tmp_path, write_config):
    """Projects went round writing tests and then repairing them, while nothing a person uses changed."""
    project = tmp_path / "kb" / "projects" / "alpha"
    project.mkdir(parents=True)
    write_config({"knowledge_roots": [str(tmp_path / "kb")]})
    (project.parent / "index.yaml").write_text("- id: alpha\n  status: active\n  bounded: true\n  title: alpha\n")
    (project / "CONTEXT.md").write_text("## Finish line\n\n**Outcome:** Notes.\n**Ships to:** /a/file\n"
                                        f"**Started:** {date.today()}\n**Due:** 2999-01-01\n\n- [ ] 1. Save\n")
    board.touch("S1", project="alpha")
    for name, lines, said in (
            ("conftest.py", 1, "could not be counted"),  # the first commit of all has nothing before it to count
            ("app/notes.py", 100, ""), ("tests/test_notes.py", 299, ""),  # 300 against 100: as far ahead as they may be
            ("NotesTests/Extra.swift", 1, "tests outgrow the product: 301 lines of tests against 100 lines of product code"),
            ("tests/test_notes.py", 290, ""), ("NotesTests/Extra.swift", 9, ""),  # tests taken out make room for others
            ("notes.config.ts", 900, ""), ("README.md", 900, ""), ("tests/fixtures/notes.json", 900, ""),
            ("src/a.test.ts", 1, "301 lines of tests against 100"), ("src/a.ts", 1, ""), ("src/a.test.ts", 1, "")):
        result = _commit(repo, name, "x = 1\n" * lines, {"SYNTHESIS_SESSION": "S1"})
        refused = "outgrow" in result.stderr or "against" in said
        assert (result.returncode != 0) == refused and said in result.stderr and (said or "count" not in result.stderr), (name, lines, result.stderr)
        subprocess.run(["git", "-C", str(repo), "reset", "-q", "--hard"], check=True)
    assert _commit(repo, "tests/test_more.py", "x = 1\n" * 900, {"SYNTHESIS_SESSION": "S2"}).returncode == 0  # a chat held to no finish line
    subprocess.run(["git", "-C", str(repo), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    assert _commit(repo, "tests/test_fix.py", "x = 1\n" * 50, {"SYNTHESIS_SESSION": "S1"}).returncode == 0  # a fix's test, whatever others added
    assert "51 lines of tests against 0 lines of product code on this branch" in _commit(repo, "tests/test_fix.py", "x = 1\n" * 51, {"SYNTHESIS_SESSION": "S1"}).stderr


def test_file_inside_another_sessions_claim_is_refused(repo):
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    result = _commit(repo, "projects/alpha/CONTEXT.md", "x\n", {"SYNTHESIS_SESSION": "ME"})
    assert result.returncode != 0 and "held by OTHER" in result.stderr
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    board.claim("ME", [f"{repo}/projects/beta/**"])
    assert _commit(repo, "projects/beta/CONTEXT.md", "x\n", {"SYNTHESIS_SESSION": "ME"}).returncode == 0


def test_a_commit_of_many_files_reads_the_board_once_for_their_claims(repo, monkeypatch):
    """The whole board was read again for each path the commit changes, as the guard read it again for each redirect of a
    loop (A98)."""
    from synthesis import commit_check
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    board.claim("ME", [f"{repo}/projects/beta/**"])
    read, sessions = [], board.sessions
    monkeypatch.setattr(board, "sessions", lambda **more: read.append(1) or sessions(**more))
    staged = [f"projects/beta/{n}.md" for n in range(40)] + ["projects/alpha/CONTEXT.md", "notes.md", "projects/alpha/a.md"]
    assert commit_check.claims(str(repo), "ME", staged) == (
        [f"projects/alpha/{name}: inside a claim held by OTHER (alpha: drafting)" for name in ("CONTEXT.md", "a.md")], "")
    assert len(read) == 1


def test_own_claim_does_not_block_own_commit(repo):
    board.claim("ME", [f"{repo}/projects/alpha/**"])
    assert _commit(repo, "projects/alpha/a.md", "x\n", {"SYNTHESIS_SESSION": "ME"}).returncode == 0


def test_direct_commit_checks_committed_writer_even_without_a_local_claim(repo):
    from synthesis import project
    owner = project.writer_id("owner")
    context = "projects/alpha/CONTEXT.md"
    assert _commit(repo, context, f"**Record writer:** {owner}\n", {"SYNTHESIS_SESSION": "owner"}).returncode == 0
    # The other computer's working copy has an unstaged handover. Only the committed writer counts.
    (repo / context).write_text("**Record writer:** released\n")
    blocked = _commit(repo, "projects/alpha/REFERENCE.md", "keep my work\n", {"SYNTHESIS_SESSION": "peer"})
    assert blocked.returncode != 0 and project.contribution("peer") in blocked.stderr
    assert (repo / "projects/alpha/REFERENCE.md").read_text() == "keep my work\n"
    assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).splitlines() == ["projects/alpha/REFERENCE.md"]


def test_direct_commit_allows_the_contribution_and_the_writers_staged_transfer(repo):
    from synthesis import project
    a, b = project.writer_id("A"), project.writer_id("B")
    context = "projects/alpha/CONTEXT.md"
    for session, path, text in [("A", context, f"**Record writer:** {a}"),
                                ("B", "projects/alpha/" + project.contribution("B"), "second result"),
                                ("A", context, f"**Record writer:** {b}"),
                                ("B", "projects/alpha/REFERENCE.md", "verified")]:
        result = _commit(repo, path, text + "\n", {"SYNTHESIS_SESSION": session})
        assert result.returncode == 0, result.stderr
    assert _commit(repo, "projects/alpha/plan.md", "obsolete\n", {"SYNTHESIS_SESSION": "A"}).returncode != 0


@pytest.mark.parametrize("established", [False, True])
def test_writer_preserves_a_contribution_that_predates_the_writer_assignment(repo, established):
    from synthesis import project
    ctx = "projects/alpha/CONTEXT.md"
    note = "projects/alpha/resources/artifacts/contributions/aa12bb.md"
    assert _commit(repo, note, "peer result\n", {"SYNTHESIS_SESSION": "B"}).returncode == 0
    key = f"**Record writer:** {project.writer_id('A')}\n"
    if established:
        assert _commit(repo, ctx, key, {"SYNTHESIS_SESSION": "A"}).returncode == 0
    (repo / ctx).write_text(key)
    subprocess.run(["git", "add", ctx], cwd=repo, check=True)
    result = _commit(repo, note, "wrong copy\n", {"SYNTHESIS_SESSION": "A"})
    assert result.returncode and "contribution" in result.stderr
    assert subprocess.check_output(["git", "show", "HEAD:" + note], cwd=repo, text=True) == "peer result\n"


def test_index_keeps_the_writer_even_if_the_working_copy_was_repaired(repo):
    from synthesis import project
    context = "projects/alpha/CONTEXT.md"
    env = {"SYNTHESIS_SESSION": "A"}
    text = f"**Record writer:** {project.writer_id('A')}\n"
    assert _commit(repo, context, text, env).returncode == 0
    (repo / context).write_text("accidentally erased\n")
    subprocess.run(["git", "add", context], cwd=repo, check=True)
    (repo / context).write_text(text)
    result = subprocess.run(["git", "commit", "-qm", "test"], cwd=repo, capture_output=True, text=True, env={**os.environ, **env})
    assert result.returncode and "Record writer" in result.stderr


def test_path_only_commit_leaves_the_staged_handover_and_unrelated_edits_intact(repo):
    from synthesis import project
    ctx = "projects/alpha/CONTEXT.md"
    first, second = [f"**Record writer:** {project.writer_id(s)}\n" for s in ("A", "B")]
    assert _commit(repo, ctx, first, {"SYNTHESIS_SESSION": "A"}).returncode == 0
    (repo / ctx).write_text(second)
    (repo / "other.md").write_text("in progress\n")
    subprocess.run(["git", "add", ctx, "other.md"], cwd=repo, check=True)

    def commit(session=""):
        env = {**os.environ, "SYNTHESIS_SESSION": session} if session else os.environ
        return subprocess.run(["git", "commit", "--only", "-qm", "test", "--", ctx], cwd=repo, capture_output=True, text=True,
                              env=env)

    anonymous = commit()
    assert anonymous.returncode and "record writer" in anonymous.stderr
    assert commit("B").returncode
    assert commit("A").returncode == 0
    assert subprocess.check_output(["git", "show", "HEAD:" + ctx], cwd=repo, text=True) == second
    assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True) == "other.md\n"


def test_disclosure_patterns_apply_only_where_outsiders_read(repo, tmp_path, write_config):
    policy = tmp_path / "policy.yaml"
    policy.write_text("config_version: 2\npersonal_remote_patterns:\n  - '[:/]example-person/'\n"
                      "tier_0_always:\n  keys:\n    - 'sk-ant-api[a-z0-9-]+'\n"
                      "tier_1_strict_only:\n  confidential_names:\n    - '\\bBluebird\\b'\n", encoding="utf-8")
    write_config({"commit_policy": str(policy)})
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "git@github.com:example-person/notes.git"], check=True)
    assert _commit(repo, "a.md", "Bluebird launch\n").returncode == 0
    subprocess.run(["git", "-C", str(repo), "remote", "set-url", "origin", "https://github.com/public-org/site.git"], check=True)
    result = _commit(repo, "b.md", "Bluebird again\n")
    assert result.returncode != 0 and "unapproved disclosure" in result.stderr


def test_no_board_on_the_machine_advises_and_an_unreadable_board_blocks(repo, isolated_home):
    result = _commit(repo, "a.md", "x\n")
    assert result.returncode == 0 and "claims were not checked" in result.stderr
    sessions = isolated_home / "board" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "broken.json").write_text("{not json", encoding="utf-8")
    result = _commit(repo, "b.md", "x\n")
    assert result.returncode != 0 and "coordination board can't be read" in result.stderr


def test_a_rename_out_of_another_sessions_claim_is_refused(repo):
    assert _commit(repo, "projects/alpha/notes.md", "x\n").returncode == 0
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    subprocess.run(["git", "-C", str(repo), "mv", "projects/alpha/notes.md", "elsewhere.md"], check=True)
    env = {**os.environ, "SYNTHESIS_SESSION": "ME"}
    result = subprocess.run(["git", "-C", str(repo), "commit", "-qm", "move"], capture_output=True, text=True, env=env)
    assert result.returncode != 0 and "projects/alpha/notes.md: inside a claim held by OTHER" in result.stderr


def test_a_committer_with_no_session_identity_is_told_how_to_identify(repo):
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    result = _commit(repo, "projects/alpha/a.md", "x\n")
    assert result.returncode != 0 and "SYNTHESIS_SESSION=<your session id>" in result.stderr
    subprocess.run(["git", "-C", str(repo), "reset", "-q"], check=True)
    assert _commit(repo, "projects/beta/a.md", "x\n").returncode == 0  # unclaimed paths need no identity


def test_an_unreadable_config_blocks_the_commit(repo, isolated_home):
    isolated_home.mkdir(parents=True, exist_ok=True)
    (isolated_home / "config.json").write_text("{broken", encoding="utf-8")
    result = _commit(repo, "a.md", "x\n")
    assert result.returncode != 0 and "commit blocked" in result.stderr


def test_a_rename_into_another_sessions_claim_is_refused(repo):
    assert _commit(repo, "notes.md", "x\n").returncode == 0
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    (repo / "projects" / "alpha").mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "mv", "notes.md", "projects/alpha/notes.md"], check=True)
    env = {**os.environ, "SYNTHESIS_SESSION": "ME"}
    result = subprocess.run(["git", "-C", str(repo), "commit", "-qm", "move"], capture_output=True, text=True, env=env)
    assert result.returncode != 0 and "projects/alpha/notes.md: inside a claim held by OTHER" in result.stderr


def test_a_deletion_inside_another_sessions_claim_is_refused(repo):
    assert _commit(repo, "projects/alpha/old.md", "x\n").returncode == 0
    board.claim("OTHER", [f"{repo}/projects/alpha/**"], project="alpha", goal="drafting")
    subprocess.run(["git", "-C", str(repo), "rm", "-q", "projects/alpha/old.md"], check=True)
    env = {**os.environ, "SYNTHESIS_SESSION": "ME"}
    result = subprocess.run(["git", "-C", str(repo), "commit", "-qm", "delete"], capture_output=True, text=True, env=env)
    assert result.returncode != 0 and "projects/alpha/old.md: inside a claim held by OTHER" in result.stderr
