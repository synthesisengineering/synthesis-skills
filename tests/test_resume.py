"""R1.1 and R1.2: resuming a project from its files and local git alone, and the questions resume
asks instead of guessing (code evaluation, project state, section 3)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import board, gitrun, project

ROOT = Path(__file__).resolve().parents[1]

CONTEXT = """# Alpha

<!-- synthesis-current-state:start -->
**Phase:** M2 core
**Status:** active
**Last session:** 2026-10-04
**Plan:** [the plan](resources/plan.md)
<!-- synthesis-current-state:end -->

## What's Next

1. [x] Write the board
2. [ ] Write the guards
   and their tests
3. [ ] Wire the hook

Older notes.
"""


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _commit_all(repo, message):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)


@pytest.fixture
def kb(tmp_path, write_config):
    """A knowledge checkout with one project, published to a bare remote it tracks."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    root = tmp_path / "ai-knowledge-test"
    subprocess.run(["git", "clone", "-q", str(remote), str(root)], check=True, capture_output=True)
    proj = root / "projects" / "alpha"
    (proj / "sessions").mkdir(parents=True)
    (proj / "resources").mkdir()
    (proj / "resources" / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (proj / "PRIME-DIRECTIVE.md").write_text("# Prime directive\nShip the core first.\n", encoding="utf-8")
    (proj / "CONTEXT.md").write_text(CONTEXT, encoding="utf-8")
    (proj / "sessions" / "2026-10.md").write_text("# October\n\n### 2026-10-04: board\n\nDone.\n", encoding="utf-8")
    (root / "projects" / "alpha-site").mkdir()
    (root / "projects" / "alpha-site" / "CONTEXT.md").write_text("# Alpha site\n", encoding="utf-8")
    _commit_all(root, "start")
    _git(root, "push", "-q", "origin", "main")
    _git(root, "fetch", "-q", "origin")
    write_config({"knowledge_roots": [str(root)]})
    return root


def _other_machine(kb, tmp_path):
    other = tmp_path / "other-mac"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "remote.git"), str(other)], check=True, capture_output=True)
    return other


# --- R1.1: what a fresh session gets ------------------------------------------------------------

def test_supervised_resume_accounts_for_every_group_even_when_already_bound(kb):
    backlog = kb / "projects/alpha/BACKLOG.md"
    backlog.write_text("## API\n- [ ] K [ready: parser] Read\n- [ ] L [wait: CI] Release\n"
                       "## Docs\n- [ ] M [ready: guide] [unblocks] Explain\n- [ ] P [field: laptop] Check\n"
                       "## Parked\n- [ ] J Private example\n")
    for _ in range(2):
        out = project.resume("alpha", "S1")
        assert "4 open" in out and "2 across 2 groups" in out and "1 field" in out and "1 waiting" in out
        assert "unblocks M" in out and "Private example" not in out
    backlog.write_text("- [ ] X No classification\n- [ ] Y [ready: new] Ship")
    assert "1 unclassified" in project.resume("alpha", "S1")


def test_resume_never_reads_a_linked_backlog_or_treats_an_oversize_read_as_complete(kb, tmp_path):
    backlog = kb / "projects/alpha/BACKLOG.md"
    elsewhere = tmp_path / "other"
    elsewhere.write_text("- [ ] SECRET [ready: guide] [critical] Explain\n")
    backlog.symlink_to(elsewhere)
    assert "SECRET" not in project.resume("alpha", "S1")
    backlog.unlink()
    backlog.write_bytes(b" " * ((4 << 20) + 1))
    assert "Backlog unread" in project.resume("alpha", "S1")


def test_resume_uses_a_declared_local_software_plan_without_creating_a_second_list(kb):
    project_dir = kb / "projects/alpha"
    plan = project_dir / "resources/plan.md"
    plan.write_text("# Release\n## Work\n1. [ ] [ready: app] Fix\n2. [ ] [ready: help] Explain\n")
    assert "2 across 2 groups" in project.resume("alpha", "S1")
    assert not (project_dir / "BACKLOG.md").exists()
    plan.unlink()
    foreign = kb / "projects/alpha-site/plan.md"
    foreign.write_text("## Work\n- [ ] OTHER [field: test] [critical] Check")
    plan.symlink_to(foreign)
    assert "OTHER" not in project.resume("alpha", "S1")

def test_a_fresh_resume_states_the_directive_phase_and_next_action_from_the_files_alone(kb):
    out = project.resume("alpha", "S1")
    assert "Ship the core first." in out
    assert "Phase: M2 core" in out and "Status: active" in out
    assert "newest session entry: 2026-10-04 in sessions/2026-10.md" in out
    assert "Next: 2. [ ] Write the guards and their tests" in out
    assert "Write the board" not in out  # done items are not next actions
    assert "Plan: resources/plan.md" in out
    assert board.load("S1").project == "alpha"  # the session now works this project


def test_a_session_working_another_project_is_asked_before_switching(kb):
    board.touch("S1", project="beta")
    out = project.resume("alpha", "S1")
    assert "working project beta" in out and "resume alpha" in out and "Nothing was switched" in out
    assert board.load("S1").project == "beta"
    out = project.resume("alpha", "S1", switch=True)  # after the principal says yes
    assert "Ship the core first." in out and board.load("S1").project == "alpha"


def test_resuming_the_project_this_session_already_holds_confirms_in_one_line(kb):
    board.touch("S1", project="alpha")
    out = project.resume("alpha", "S1")
    assert out.count("\n") == 0 and "Already working alpha" in out


def test_refresh_shows_a_checkpoint_landed_after_the_same_chat_was_bound(kb, tmp_path, monkeypatch, capsys):
    from synthesis import cli
    monkeypatch.setenv("SYNTHESIS_SESSION", "S1")
    assert cli.main(["resume", "alpha"]) == 0
    assert "Phase: M2 core" in capsys.readouterr().out
    here = kb / "projects" / "alpha"
    board.claim("S1", [str(here / "CONTEXT.md")], project="alpha", cwd=str(tmp_path))
    board.notify("S1", "S2", "There is a separate decision to read.")
    seat, mail = board.load("S1"), board.inbox("S1")
    other = _other_machine(kb, tmp_path)
    record = other / "projects" / "alpha"
    (record / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "M3 verification"), encoding="utf-8")
    (record / "sessions" / "2026-12.md").write_text("### 2026-12-04: checkpoint\n", encoding="utf-8")
    _commit_all(other, "Update project records")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    assert cli.main(["resume", "alpha", "--refresh"]) == 0
    behind = capsys.readouterr().out
    assert "Phase: M2 core" in behind and "1 commit(s) behind its fetched origin/main" in behind
    _git(kb, "merge", "-q", "--ff-only", "@{upstream}")
    (kb / "peer-note").write_text("another session's staged note")
    _git(kb, "add", "peer-note")
    (kb / "peer-note").write_text("a later working edit")
    (kb / "peer-draft").write_text("untracked draft")
    staged = _git(kb, "diff", "--cached", "--binary")
    tip = _git(kb, "rev-parse", "HEAD")
    assert cli.main(["resume", "alpha", "--refresh"]) == 0
    landed = capsys.readouterr().out
    assert "Phase: M3 verification" in landed and "Phase: M2 core" not in landed
    assert "newest session entry: 2026-12-04 in sessions/2026-12.md" in landed
    assert board.load("S1") == seat
    assert board.inbox("S1") == mail and _git(kb, "rev-parse", "HEAD") == tip
    assert _git(kb, "diff", "--cached", "--binary") == staged
    assert (kb / "peer-note").read_text() == "a later working edit"
    assert (kb / "peer-draft").read_text() == "untracked draft"
    assert cli.main(["resume", "alpha"]) == 0 and "Already working alpha" in capsys.readouterr().out


def test_refresh_does_not_switch_the_bound_project(kb, monkeypatch, capsys):
    from synthesis import cli
    monkeypatch.setenv("SYNTHESIS_SESSION", "S1")
    board.touch("S1", project="alpha-site")
    assert cli.main(["resume", "alpha", "--refresh"]) == 0
    assert "Nothing was switched" in capsys.readouterr().out
    assert board.load("S1").project == "alpha-site"


def test_refresh_reads_the_checkpoint_outside_a_harness(kb, monkeypatch, capsys):
    from synthesis import cli, paths
    monkeypatch.setattr(paths, "session_id", lambda: "")
    assert cli.main(["resume", "alpha", "--refresh"]) == 0
    assert "Phase: M2 core" in capsys.readouterr().out
    assert not board.sessions()


def test_an_unknown_id_offers_to_start_a_project_and_never_picks_a_near_match(kb):
    out = project.resume("alph", "S1")
    assert "Start a new project named 'alph'" in out
    assert "alpha-site" not in out and "Ship the core" not in out
    assert board.load("S1") is None


def test_another_live_session_on_the_project_is_named_because_one_session_owns_context(kb):
    board.touch("S2", project="alpha", goal="write the guards")
    out = project.resume("alpha", "S1")
    assert "Live session S2" in out and "write the guards" in out and "one session owns CONTEXT.md" in out


# --- the board's write refused: the brief is shown and nothing is bound --------------------------

UNBOUND = "Nothing was bound: the board cannot be written from this chat ({}), so it still has this session {}. " \
          "The brief above is shown for reading only."


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_resume_where_a_sandbox_keeps_the_board_read_only_shows_the_brief_and_binds_nothing(kb, monkeypatch, need_sandbox):
    """2026-12-21, a live run: in a DeepSeek chat's shell (sandbox mode workspace-write, which keeps the synthesis home
    read-only) resume ended in a traceback at the board's write, and the brief it had read was lost. Under a sandbox that
    refuses every write there, the brief is printed, one line says nothing was bound and why, and the exit is 1."""
    monkeypatch.setenv("DSH_SHELL", "1")
    monkeypatch.setenv("DSH_SESSION_ID", "S-dsh")
    before = board.touch("S-dsh", harness="dsh")  # what the session-start hook, outside the sandbox, recorded
    home = os.path.realpath(os.environ["SYNTHESIS_HOME"])
    sealed = ["/usr/bin/sandbox-exec", "-p", f'(version 1)(allow default)(deny file-write* (subpath "{home}"))']
    control = subprocess.run([*sealed, "/usr/bin/touch", os.path.join(home, "probe")], capture_output=True, text=True, timeout=15)
    assert control.returncode and "Operation not permitted" in control.stderr, control.stderr
    done = subprocess.run([*sealed, sys.executable, "-BS", "-m", "synthesis.cli", "resume", "alpha"], cwd=ROOT,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 1 and "Traceback" not in done.stderr, (done.stdout, done.stderr)
    assert "Active project: alpha" in done.stdout and "Phase: M2 core" in done.stdout, done.stdout
    assert "Ship the core first." in done.stdout and "Write the guards and their tests" in done.stdout
    assert done.stderr == UNBOUND.format("its sandbox keeps it read-only", "bound to no project") + "\n"
    assert board.load("S-dsh") == before


@pytest.mark.parametrize("was", ["", "alpha-site"])
def test_resume_where_the_system_refuses_the_board_write_says_what_the_board_still_has(kb, monkeypatch, capsys, was):
    """The same refusal from the board folder's own mode, with the session bound to no project or switching from another:
    the brief, the system's own words in the one line, the board's record as it was, and exit 1."""
    if os.geteuid() == 0:
        pytest.skip("root writes a file whatever its mode")
    from synthesis import cli, paths
    monkeypatch.setenv("SYNTHESIS_SESSION", "S1")
    if was:
        board.touch("S1", project=was)
    folder = paths.board() / "sessions"
    folder.mkdir(parents=True, exist_ok=True)
    before = board.load("S1")
    folder.chmod(0o555)
    try:
        code = cli.main(["resume", "alpha", *["--switch"] * bool(was)])
    finally:
        folder.chmod(0o755)
    said = capsys.readouterr()
    assert code == 1 and "Active project: alpha" in said.out and "Phase: M2 core" in said.out, said
    assert said.err.startswith(UNBOUND.split("({}")[0] + "(the system refused the write: [Errno 13] Permission denied: ")
    assert said.err.rstrip("\n").endswith("), so it still has this session " + (f"working {was}" if was else "bound to no project")
                                          + ". The brief above is shown for reading only.")
    assert board.load("S1") == before


# --- R1.1: newer copies, from local git only ---------------------------------------------------

def test_a_checkout_behind_its_fetched_upstream_lists_the_changes_since(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    (other / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "M3 skills"), encoding="utf-8")
    _commit_all(other, "Move alpha to M3")
    _git(other, "push", "-q", "origin", "main")
    assert "commit(s) behind" not in project.resume("alpha", "S1")  # not fetched yet: resume never touches the network
    _git(kb, "fetch", "-q", "origin")
    out = project.resume("alpha", "S2")
    assert "1 commit(s) behind its fetched origin/main" in out and "Move alpha to M3" in out
    assert f"synthesis worktree land {kb}" in out  # it lands past commits already published and work it does not touch
    assert "Phase: M2 core" in out  # the local file is still what it says; the warning says it is old


def test_refresh_names_the_fetched_checkpoint_of_a_diverged_shared_checkout(kb, tmp_path):
    folder = kb / "projects" / "alpha"
    other = _other_machine(kb, tmp_path)
    remote_record = other / "projects" / "alpha" / "CONTEXT.md"
    remote_record.write_text(CONTEXT.replace("2026-10-04", "2026-12-04").replace(
        "**Plan:**", "**Latest checkpoint:** Reviewed across both machines.\n**Plan:**"), encoding="utf-8")
    _commit_all(other, "Save the published checkpoint")
    _git(other, "push", "-q", "origin", "main")
    (folder / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "Other writer's phase"), encoding="utf-8")
    _commit_all(kb, "Save the local checkpoint")
    tip = _git(kb, "rev-parse", "HEAD")
    (kb / "colleague").write_text("staged copy")
    _git(kb, "add", "colleague")
    (kb / "colleague").write_text("later working copy")
    before = _git(kb, "diff", "--cached", "--binary")
    board.touch("S1", project="alpha", briefed="alpha")
    seat = board.load("S1")
    assert "Reviewed across both machines." not in project.resume("alpha", "S1", refresh=True)
    _git(kb, "fetch", "-q", "origin")
    upstream = _git(kb, "rev-parse", "origin/main")
    out = project.resume("alpha", "S1", refresh=True)
    assert "Other writer's phase" in out and "CONFLICT" in out
    assert f"Fetched checkpoint origin/main @ {upstream[:12]}" in out
    assert "Last session 2026-12-04" in out and "Latest checkpoint Reviewed across both machines." in out
    assert _git(kb, "rev-parse", "HEAD") == tip and _git(kb, "diff", "--cached", "--binary") == before
    assert (kb / "colleague").read_text() == "later working copy" and board.load("S1") == seat


def test_fetched_checkpoint_reports_a_missing_context_without_reading_another_project(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    (other / "projects" / "alpha" / "CONTEXT.md").unlink()
    (other / "other-project").write_text("Private text from elsewhere.")
    _commit_all(other, "Update project records")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    out = project.resume("alpha", refresh=True)
    assert "Fetched checkpoint origin/main @" in out and "CONTEXT.md preview unavailable" in out
    assert "Private text from elsewhere." not in out and "Phase: M2 core" in out


def test_fetched_preview_selects_current_state_and_bounds_a_long_checkpoint(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    text = "**Latest checkpoint:** Superseded entry.\n" + CONTEXT.replace(
        "**Plan:**", "**Latest checkpoint:** Current " + "x" * 400 + "\n**Plan:**")
    (other / "projects" / "alpha" / "CONTEXT.md").write_text(text, encoding="utf-8")
    _commit_all(other, "Update project records")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    ordinary = project.resume("alpha", "S1")
    assert "Fetched checkpoint" not in ordinary and "behind its fetched" in ordinary
    out = project.resume("alpha", "S1", refresh=True)
    line = next(line for line in out.splitlines() if "Fetched checkpoint" in line)
    assert "Latest checkpoint Current " in line and line.endswith("...")
    assert len(line) < 320 and "Superseded entry." not in out


def test_local_uncommitted_changes_are_listed_and_never_pulled_over(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    (other / "projects" / "alpha" / "REFERENCE.md").write_text("# Ref\n", encoding="utf-8")
    _commit_all(other, "Add reference")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    (kb / "projects" / "alpha" / "notes.md").write_text("local\n", encoding="utf-8")
    out = project.resume("alpha", "S1")
    assert "do not pull over them" in out and "projects/alpha/notes.md" in out
    assert (kb / "projects" / "alpha" / "notes.md").read_text() == "local\n"


def test_an_unreachable_remote_or_no_upstream_is_said_once_and_resume_continues(kb):
    _git(kb, "remote", "set-url", "origin", "/nonexistent/remote.git")
    assert "Ship the core first." in project.resume("alpha", "S1")  # nothing reached for the remote
    _git(kb, "branch", "--unset-upstream")
    out = project.resume("alpha", "S2")
    assert out.count("No fetched upstream") == 1 and "Ship the core first." in out


def test_a_newer_copy_on_an_unmerged_worktree_branch_is_named_with_where(kb, tmp_path):
    worktree = tmp_path / "wt"
    _git(kb, "worktree", "add", "-q", "-b", "feature", str(worktree))
    (worktree / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "M2 done"), encoding="utf-8")
    _commit_all(worktree, "Finish M2 on the feature branch")
    out = project.resume("alpha", "S1")
    assert "newer copy on branch feature" in out and str(worktree) in out and "Finish M2" in out
    assert "Phase: M2 core" in out  # nothing was switched or merged
    assert _git(kb, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_two_diverged_copies_are_reported_as_a_conflict_and_neither_is_picked(kb):
    _git(kb, "branch", "side")
    _git(kb, "checkout", "-q", "side")
    (kb / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "side"), encoding="utf-8")
    _commit_all(kb, "side change")
    _git(kb, "checkout", "-q", "main")
    (kb / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "main"), encoding="utf-8")
    _commit_all(kb, "main change")
    out = project.resume("alpha", "S1")
    assert "CONFLICT: branch side and this checkout both changed these records" in out
    assert "newer copy" not in out


def test_a_branch_whose_records_this_checkout_already_moved_past_is_not_reported(kb):
    _git(kb, "branch", "old")
    (kb / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT.replace("M2 core", "later"), encoding="utf-8")
    _commit_all(kb, "later")
    assert "branch old" not in project.resume("alpha", "S1")


def test_uncommitted_edits_in_two_working_copies_are_a_conflict(kb, tmp_path):
    worktree = tmp_path / "wt"
    _git(kb, "worktree", "add", "-q", "-b", "feature", str(worktree))
    (worktree / "projects" / "alpha" / "CONTEXT.md").write_text("there\n", encoding="utf-8")
    assert "worktree " + str(worktree) + " has 1 uncommitted change(s)" in project.resume("alpha", "S1")
    (kb / "projects" / "alpha" / "CONTEXT.md").write_text(CONTEXT + "here\n", encoding="utf-8")
    assert "CONFLICT: worktree" in project.resume("alpha", "S2")


def test_the_newest_session_ignores_dates_in_entry_bodies_and_the_generated_index(kb):
    proj = kb / "projects" / "alpha"
    (proj / "sessions" / "2026-10.md").write_text(
        "# October\n\n### 2026-10-04: board\n\nDue 2099-01-01, per the vendor.\n", encoding="utf-8")
    (proj / "sessions" / "INDEX.md").write_text("## 2099-12-31\n", encoding="utf-8")
    assert project.newest_session(proj) == ("2026-10-04", "2026-10.md")


# --- R1.2: the plan named on re-injection --------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("**Plan:** none\n", "Plan: none"),
    ("**Controlling plan:** none.\n", "Plan: none"),
    ("Earlier we followed [the old plan](resources/plan.md).\n", "Plan: none declared"),
    ("```\n**Plan:** resources/plan.md\n```\n", "Plan: none declared"),
    ("**Controlling plan:** [plan](resources/plan.md)\n", "Plan: resources/plan.md"),
    ("**Plan:** resources/missing.md\n", "Plan: resources/missing.md (file not found)"),
])
def test_the_plan_comes_from_one_field_and_none_means_none(kb, text, expected):
    assert project.plan(kb / "projects" / "alpha", text)[1] == expected


def test_two_plan_declarations_are_ambiguous_and_neither_is_chosen(kb):
    target, line = project.plan(kb / "projects" / "alpha", "**Plan:** a.md\n**Controlling plan:** b.md\n")
    assert target is None and "ambiguous, 2 declarations" in line


def test_the_reinjected_brief_names_the_plan_or_says_there_is_none(kb):
    proj = kb / "projects" / "alpha"
    assert "Plan: resources/plan.md" in project.brief(proj)
    (proj / "CONTEXT.md").write_text(CONTEXT.replace("[the plan](resources/plan.md)", "none"), encoding="utf-8")
    assert "Plan: none" in project.brief(proj) and "resources/plan.md" not in project.brief(proj)


# --- ported helpers ------------------------------------------------------------------------------

def test_next_actions_reads_a_next_actions_field_when_there_is_no_whats_next_section():
    text = "**Next actions:**\n- [ ] land wave 2\n- [x] done already\n- wire the hook\n\n## Notes\n- not an action\n"
    assert project.next_actions(text) == ["land wave 2", "wire the hook"]
    assert project.next_actions("**Next:** write the guards") == ["write the guards"]
    assert project.next_actions("## What's Next\n\n" + "".join(f"- [ ] item {i}\n" for i in range(9)), 2) == [
        "- [ ] item 0", "- [ ] item 1"]


def test_record_freshness_compares_with_the_fetched_upstream_only(kb, tmp_path):
    proj = kb / "projects" / "alpha"
    assert project.record_freshness(proj) == (True, "record current with fetched origin/main")
    other = _other_machine(kb, tmp_path)
    (other / "projects" / "alpha" / "x.md").write_text("x\n", encoding="utf-8")
    _commit_all(other, "x")
    _git(other, "push", "-q", "origin", "main")
    assert project.record_freshness(proj)[0] is True  # unfetched: unknown here, and never fetched for you
    _git(kb, "fetch", "-q", "origin")
    fresh, detail = project.record_freshness(proj)
    assert not fresh and "1 commit(s) behind fetched origin/main" in detail


def test_project_tree_reads_keep_the_place_of_an_absent_project(kb):
    folder = kb / "projects/alpha"
    first = _git(kb, "rev-parse", "HEAD:projects/alpha")
    (folder / "draft.md").write_text("Next decision\n")
    _commit_all(kb, "Update project")
    last = _git(kb, "rev-parse", "HEAD:projects/alpha")
    assert first != last
    revs = ["HEAD~1", "absent", "HEAD"]
    assert project._project_trees(kb, revs, "projects/alpha") == [first, "", last]
    assert project._project_trees(folder, revs, "./") == [first, "", last]


@pytest.mark.parametrize("exit_code, rows", [(1, 2), (0, 1), (0, 3)])
def test_an_unreliable_tree_read_cannot_report_a_match(kb, monkeypatch, exit_code, rows):
    tree = _git(kb, "rev-parse", "HEAD:projects/alpha")

    def interrupted(where, *args, given, text, timeout):
        assert args == ("cat-file", "--batch-check=%(objectname)")
        assert given == "HEAD:projects/alpha\npeer:projects/alpha\n"
        return subprocess.CompletedProcess(args, exit_code, (tree + "\n") * rows)

    monkeypatch.setattr(gitrun, "run", interrupted)
    with pytest.raises(RuntimeError, match="could not read all project trees"):
        project._project_trees(kb, ["HEAD", "peer"], "projects/alpha")


def test_one_published_checkpoint_matches_separate_local_commits_without_hiding_other_work(kb, tmp_path):
    folder = kb / "projects/alpha"
    other = _other_machine(kb, tmp_path)
    for name, text in (("CONTEXT.md", CONTEXT.replace("M2 core", "M3")), ("REFERENCE.md", "Published\n")):
        (folder / name).write_text(text)
        _commit_all(kb, "One record")
        (other / "projects/alpha" / name).write_text(text)
    _commit_all(other, "Publish both records together")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    _git(kb, "branch", "published", "origin/main")
    saved = tmp_path / "saved"
    _git(kb, "worktree", "add", "-q", str(saved), "published")
    (saved / "projects/alpha/draft.md").write_text("Uncommitted note\n")
    for repo in (kb, other):
        (repo / "projects/alpha/REFERENCE.md").write_text("Later\n")
        _commit_all(repo, "Later checkpoint")
    (other / "projects/alpha-site/CONTEXT.md").write_text("Another project\n")
    _commit_all(other, "Separate project")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    peer = tmp_path / "peer"
    _git(kb, "worktree", "add", "-q", "-b", "unpublished", str(peer))
    (peer / "projects/alpha/CONTEXT.md").write_text("Independent decision\n")
    _commit_all(peer, "Independent decision")
    (folder / "local.md").write_text("Staged\n")
    _git(kb, "add", "projects/alpha/local.md")
    (folder / "local.md").write_text("Working copy\n")
    before = _git(kb, "rev-parse", "HEAD", "origin/main", ":projects/alpha/local.md")
    assert _git(kb, "rev-parse", "HEAD:projects/alpha") == _git(kb, "rev-parse", "origin/main:projects/alpha")
    out = project.resume("alpha", "S1", refresh=True)
    assert project.record_freshness(folder) == (True, "record current with fetched origin/main")
    assert "behind its fetched" not in out and "branch published" not in out and "worktree land" not in out
    assert "branch unpublished" in out and "projects/alpha/local.md" in out
    assert f"CONFLICT: worktree {saved}" in out
    assert before == _git(kb, "rev-parse", "HEAD", "origin/main", ":projects/alpha/local.md")
    assert (folder / "local.md").read_text() == "Working copy\n"
    assert (saved / "projects/alpha/draft.md").read_text() == "Uncommitted note\n"


def test_one_local_edit_after_a_combined_handoff_shows_the_actual_difference(kb, tmp_path):
    folder = kb / "projects/alpha"
    other = _other_machine(kb, tmp_path)
    for name, text in (("CONTEXT.md", CONTEXT.replace("M2 core", "M3")), ("REFERENCE.md", "Discussed\n")):
        (folder / name).write_text(text)
        _commit_all(kb, "Save a record")
        (other / "projects/alpha" / name).write_text(text)
    local = _git(kb, "rev-parse", "HEAD")
    _commit_all(other, "Publish both records")
    (other / "projects/alpha-site/CONTEXT.md").write_text("Unrelated work\n")
    _commit_all(other, "Save another project")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    (folder / "REFERENCE.md").write_text("Decision recorded\n")
    _commit_all(kb, "Record a decision")
    (folder / "draft.md").write_text("Staged\n")
    _git(kb, "add", "projects/alpha/draft.md")
    (folder / "draft.md").write_text("Working copy\n")
    before = _git(kb, "rev-parse", "HEAD", "origin/main", ":projects/alpha/draft.md")
    out = project.resume("alpha", "S1", refresh=True)
    assert f"matches local snapshot {local[:12]}" in out
    assert "1 differing path" in out and "REFERENCE.md" in out and "draft.md" in out
    assert "Fetched checkpoint origin/main" in out and "CONFLICT" in out
    assert "behind its fetched" not in out and "worktree land" not in out
    assert not project.record_freshness(folder)[0]
    assert _git(kb, "rev-parse", "HEAD", "origin/main", ":projects/alpha/draft.md") == before
    assert (folder / "draft.md").read_text() == "Working copy\n"

    # An incoming change to the writer supersedes the matching snapshot.
    (other / "projects/alpha/CONTEXT.md").write_text(CONTEXT + f"\n**Record writer:** {project.writer_id('S2')}\n")
    _commit_all(other, "Reassign the writer")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    out = project.resume("alpha", "S1", refresh=True)
    assert "matches local snapshot" not in out and "Fetched role: Contributor." in out and "CONFLICT" in out


def test_a_return_to_an_earlier_snapshot_cannot_authorize_a_local_writer(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    for repo in (kb, other):
        for writer in ("S2", "S1"):
            (repo / "projects/alpha/CONTEXT.md").write_text(CONTEXT + f"\n**Record writer:** {project.writer_id(writer)}\n")
            _commit_all(repo, "Local decision" if repo == kb else "Published decision")
    _git(other, "revert", "--no-edit", "HEAD")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    out = project.resume("alpha", "S1", refresh=True)
    assert "CONFLICT" in out and "Fetched role: Contributor." in out
    assert "worktree land" not in out and not project.record_freshness(kb / "projects/alpha")[0]


def test_fetched_writer_is_shown_as_a_separate_role_before_a_clean_update(kb, tmp_path):
    other = _other_machine(kb, tmp_path)
    remote = other / "projects/alpha/CONTEXT.md"
    remote.write_text(CONTEXT + f"\n**Record writer:** {project.writer_id('S2')}\n")
    _commit_all(other, "Assign the writer")
    _git(other, "push", "-q", "origin", "main")
    _git(kb, "fetch", "-q", "origin")
    out = project.resume("alpha", "S1", refresh=True)
    assert "behind its fetched origin/main" in out
    assert "Fetched role: Contributor." in out and project.contribution("S1") in out
    assert "Record writer" not in (kb / "projects/alpha/CONTEXT.md").read_text()
    assert "Fetched role: Record writer on this machine." in project.resume("alpha", "S2", refresh=True)
