"""release.py: while the release commit's own CI run has not ended, or where it failed only because GitHub gave some of its
jobs no machine, the run of the pull request whose merge it is stands for it, only where GitHub and a fresh clone show
that the run tested exactly the release commit's files."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "skills" / "synthesis-onboarding" / "scripts", Path(__file__).resolve().parents[1] / "scripts"):
    sys.path.insert(0, str(path))

import release  # noqa: E402
import setup  # noqa: E402

OWNER = release.CANONICAL.split("/")[0]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "home" / ".synthesis" / "v5"))
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\temail = t@example.com\n\tname = t\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, name, text, message):
    if text is None:
        git(repo, "rm", "-q", name)
    else:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def merged(tmp_path, monkeypatch):
    """Makes a repository whose main merged the branch `topic`, after main took each of `moves` (file, text; None
    drops the file) while the pull request was open, and has the release tool's fresh clone be that repository:
    (repository, the merge, the pull request's head, the commits main took, the clones made and removed)."""
    def make(*moves, squash=False):
        repo = tmp_path / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        commit(repo, "a.txt", "a\n", "start")
        git(repo, "switch", "-qc", "topic")
        head = commit(repo, "b.txt", "b\n", "the pull request's change")
        git(repo, "switch", "-q", "main")
        took = [commit(repo, name, text, f"main changes {name}") for name, text in moves]
        if squash:
            git(repo, "merge", "-q", "--squash", "topic")
            git(repo, "commit", "-qm", "the pull request, squashed")
        else:
            git(repo, "merge", "-q", "--no-ff", "topic", "-m", "Merge pull request #7")
        clones = {"made": [], "removed": []}
        monkeypatch.setattr(release, "fresh_clone", lambda sha: clones["made"].append(sha) or repo)
        monkeypatch.setattr(release, "remove_clone", clones["removed"].append)
        return repo, git(repo, "rev-parse", "HEAD"), head, took, clones
    return make


def answers(merge, head):
    """What GitHub says of a pull request merged into main whose own run passed every job, while the merge's waits."""
    return {
        "own": [{"status": "queued", "conclusion": "", "workflowName": "CI"}],
        "pulls": [{"number": 7, "merge_commit_sha": merge, "base": {"ref": "main"},
                   "head": {"sha": head, "ref": "topic", "repo": {"full_name": release.CANONICAL}}}],
        "moves": {"data": {"repository": {"pullRequest": {"timelineItems": {"nodes": []}}}}},
        "same": [{"number": 7, "base": {"ref": "main"}}],
        "runs": [{"databaseId": 11, "event": "pull_request", "headBranch": "topic", "status": "completed",
                  "conclusion": "success", "workflowName": "CI"}],
        "jobs": {"total_count": 2, "jobs": [{"conclusion": "success"}, {"conclusion": "success"}]},
    }


def github(merge, head, **changed):
    """A `run` that answers the tool's reads of GitHub; `changed` replaces an answer, and None is a read that fails."""
    said, asked = {**answers(merge, head), **changed}, []

    def run(argv, *args, **kwargs):
        line = " ".join(argv)
        key = ("own" if f"--commit {merge}" in line else "runs" if f"--commit {head}" in line
               else "pulls" if f"commits/{merge}/pulls" in line else "moves" if "api graphql" in line
               else "jobs" if "/actions/runs/11/jobs?filter=latest&per_page=100" in line
               else "own jobs" if "/actions/runs/21/jobs?filter=latest&per_page=100" in line
               else "same" if f"head={OWNER}:topic" in line and "state=all" in line else None)
        assert key, line
        asked.append(key)
        return subprocess.CompletedProcess(argv, 0 if said[key] is not None else 1, json.dumps(said[key]), "HTTP 404: Not Found")

    run.asked = asked
    return run


def test_the_pull_requests_run_stands_while_the_merges_own_has_not_ended(merged, capsys):
    repo, merge, head, _, clones = merged()
    gh = github(merge, head)
    passed, detail = release.ci_state(repo, merge, run=gh)
    assert passed and f"pull request #7's run on {head[:12]}" in detail and "every job" in detail
    assert gh.asked == ["own", "pulls", "moves", "same", "runs", "jobs"]
    assert clones == {"made": [merge], "removed": [repo]}  # GitHub's objects, read once and removed
    assert capsys.readouterr().out.strip() == detail  # the release's own output names the run it went by


def test_it_stands_when_main_took_what_the_head_already_held(merged):
    # Main merged another pull request while this one was open, and this one's head already held the same change.
    repo, merge, head, took, _ = merged(("b.txt", "b\n"))
    assert git(repo, "rev-parse", f"{merge}^{{tree}}") == git(repo, "rev-parse", f"{head}^{{tree}}")
    assert git(repo, "rev-list", f"{merge}^1", f"^{head}").split() == took
    assert release.ci_state(repo, merge, run=github(merge, head))[0] is True


def test_an_install_by_tag_is_served_with_no_checkout(merged):
    _, merge, head, _, clones = merged()
    version, sha, problems = release.install_preflight(
        "v9.9.9", ci=lambda repo, sha: release.ci_state(repo, sha, run=github(merge, head)),
        github=lambda version: {"tag": merge}, floor=lambda version: [])
    assert (version, sha, problems) == ("9.9.9", merge, []) and clones["made"] == [merge]


def test_a_run_of_the_merge_that_was_stopped_or_ran_out_of_time_is_never_stood_for(merged):
    repo, merge, head, _, clones = merged()
    for conclusion in ("cancelled", "timed_out", "startup_failure", "action_required", "stale", None):
        gh = github(merge, head, own=[{"databaseId": 21, "status": "completed", "conclusion": conclusion, "workflowName": "CI"}])
        passed, detail = release.ci_state(repo, merge, run=gh)
        assert not passed and detail.endswith("failed ['CI']") and gh.asked == ["own"] and not clones["made"]


def test_a_merge_that_changed_the_files_waits_for_its_own_run(merged):
    repo, merge, head, _, clones = merged(("c.txt", "c\n"))  # main took a file the pull request's head never held
    gh = github(merge, head)
    passed, detail = release.ci_state(repo, merge, run=gh)
    assert not passed and "running ['CI']" in detail
    assert f"{merge[:12]} is not a merge of {head[:12]} that left its files as they were" in detail
    assert gh.asked == ["own", "pulls", "moves"] and clones["removed"] == [repo]


def test_a_run_begun_against_an_earlier_main_may_have_tested_other_files(merged):
    # Main took a file and dropped it again. The merge has the head's files, yet a run begun in between tested the file.
    repo, merge, head, took, _ = merged(("c.txt", "c\n"), ("c.txt", None))
    assert git(repo, "rev-parse", f"{merge}^{{tree}}") == git(repo, "rev-parse", f"{head}^{{tree}}")
    passed, detail = release.ci_state(repo, merge, run=github(merge, head))
    assert not passed and f"may have begun when main stood at {took[0][:12]}" in detail


def test_main_may_hold_only_so_many_commits_the_head_does_not(merged, monkeypatch):
    repo, merge, head, _, _ = merged(("b.txt", "b\n"), ("d.txt", "d\n"), ("d.txt", None))
    monkeypatch.setattr(release, "BASES", 2)
    assert "main holds more than 2 commits" in release.ci_state(repo, merge, run=github(merge, head))[1]


def test_only_a_two_parent_merge_of_the_head_github_names_is_read_as_the_pull_requests(merged):
    repo, merge, head, _, _ = merged(squash=True)
    assert git(repo, "rev-parse", f"{merge}^{{tree}}") == git(repo, "rev-parse", f"{head}^{{tree}}")
    assert "is not a merge of" in release.ci_state(repo, merge, run=github(merge, head))[1]


def test_a_clone_that_cannot_be_made_leaves_the_release_waiting(merged, monkeypatch):
    repo, merge, head, _, clones = merged()

    def refuse(sha):
        raise setup.SetupError(f"cannot make a fresh clone of {release.CANONICAL} at {sha[:12]}: no network")
    monkeypatch.setattr(release, "fresh_clone", refuse)
    passed, detail = release.ci_state(repo, merge, run=github(merge, head))
    assert not passed and detail.endswith("no network") and clones["removed"] == []


@pytest.mark.parametrize("changed,said", [
    ({"pulls": None}, "GitHub names no pull request into main"),
    ({"pulls": []}, "GitHub names no pull request into main"),
    ({"pulls": "other merge"}, "GitHub names no pull request into main"),
    ({"pulls": "fork"}, "GitHub names no pull request into main"),
    ({"pulls": "other base"}, "GitHub names no pull request into main"),
    ({"pulls": "no number"}, "GitHub names no pull request into main"),
    ({"pulls": "two"}, "GitHub names no pull request into main"),
    ({"pulls": "other head"}, "is not a merge of"),
    ({"moves": None}, "base is not shown to have been main throughout"),
    ({"moves": {"data": {"repository": {"pullRequest": None}}}}, "base is not shown to have been main throughout"),
    ({"moves": "moved"}, "base is not shown to have been main throughout"),
    ({"same": None}, "not every pull request from the branch topic is shown to be into main"),
    ({"same": []}, "not every pull request from the branch topic is shown to be into main"),
    ({"same": [{"base": {"ref": "main"}}, {"base": {"ref": "next"}}]}, "may have tested another merge"),
    ({"same": [{"base": {"ref": "main"}}] * 100}, "not every pull request from the branch topic is shown"),
    ({"runs": None}, "not every run for"),
    ({"runs": "in progress"}, "not every run for"),
    ({"runs": "cancelled"}, "not every run for"),
    ({"runs": "another failed"}, "not every run for"),
    ({"runs": "fifty"}, "not every run for"),
    ({"runs": []}, "has no run of ['CI']"),
    ({"runs": "push"}, "has no run of ['CI']"),
    ({"runs": "other branch"}, "has no run of ['CI']"),
    ({"runs": "other workflow"}, "has no run of ['CI']"),
    ({"jobs": None}, "is not shown to have passed every job"),
    ({"jobs": {"total_count": 0, "jobs": []}}, "is not shown to have passed every job"),
    ({"jobs": {"total_count": 3, "jobs": [{"conclusion": "success"}] * 2}}, "is not shown to have passed every job"),
    ({"jobs": {"total_count": 2, "jobs": [{"conclusion": "success"}, {"conclusion": "skipped"}]}}, "every job"),
    ({"jobs": {"total_count": 2, "jobs": [{"conclusion": "success"}, {"conclusion": None}]}}, "every job"),
])
def test_what_github_does_not_show_is_not_assumed(merged, changed, said):
    repo, merge, head, _, _ = merged()
    good = answers(merge, head)
    pull, run = good["pulls"][0], good["runs"][0]
    named = {
        "other merge": [{**pull, "merge_commit_sha": head}],
        "fork": [{**pull, "head": {**pull["head"], "repo": {"full_name": "someone/synthesis-skills"}}}],
        "other base": [{**pull, "base": {"ref": "next"}}],
        "no number": [{**pull, "number": None}],
        "two": [pull, {**pull, "number": 8}],
        "other head": [{**pull, "head": {**pull["head"], "sha": git(repo, "rev-parse", f"{merge}^1")}}],
        "moved": {"data": {"repository": {"pullRequest": {"timelineItems": {"nodes": [{"__typename": "BaseRefChangedEvent"}]}}}}},
        "in progress": [{**run, "status": "in_progress", "conclusion": ""}],
        "cancelled": [{**run, "conclusion": "cancelled"}],
        "another failed": [run, {**run, "databaseId": 12, "event": "push", "conclusion": "failure"}],
        "fifty": [run] * 50,
        "push": [{**run, "event": "push"}],
        "other branch": [{**run, "headBranch": "elsewhere"}],
        "other workflow": [{**run, "workflowName": "Docs"}],
    }
    changed = {key: named[value] if isinstance(value, str) else value for key, value in changed.items()}
    passed, detail = release.ci_state(repo, merge, run=github(merge, head, **changed))
    assert not passed and "running ['CI']" in detail and "the pull request's run does not stand for it" in detail
    assert said in detail, detail


PASSED = {"name": "test (macos-latest, 3.15, tests/)", "conclusion": "success", "runner_name": "mac-1", "steps": [{"number": 1}]}
UNSERVED = {"name": "need-sandbox", "conclusion": "cancelled", "runner_name": "", "steps": []}
GATE = {"name": "ci", "conclusion": "failure", "runner_name": "GitHub Actions 5", "steps": [{"number": 1}]}


def its_own_run_failed(*jobs, conclusion="failure", total=None):
    """GitHub's answers for a run of the merge itself that ended without passing, with these jobs."""
    return {"own": [{"databaseId": 21, "status": "completed", "conclusion": conclusion, "workflowName": "CI"}],
            "own jobs": {"total_count": len(jobs) if total is None else total, "jobs": list(jobs)}}


def test_the_pull_requests_run_stands_when_github_gave_the_merges_own_no_machine(merged, capsys):
    """On 2026-12-23 an approved release, and then an approved install by tag, were each refused once: every test group
    of main's own run had passed, and GitHub had no Mac for its sandbox jobs, so the run read as failed."""
    repo, merge, head, _, _ = merged()
    gh = github(merge, head, **its_own_run_failed(PASSED, UNSERVED, GATE))
    passed, detail = release.ci_state(repo, merge, run=gh)
    assert passed and f"pull request #7's run on {head[:12]}" in detail and detail.endswith("GitHub gave its own run no machine for 1 job(s)")
    assert gh.asked == ["own", "own jobs", "pulls", "moves", "same", "runs", "jobs"] and detail in capsys.readouterr().out


@pytest.mark.parametrize("own", [
    its_own_run_failed(PASSED, UNSERVED, {**PASSED, "conclusion": "failure"}, GATE),  # a test group failed beside it
    its_own_run_failed(PASSED, UNSERVED, {**PASSED, "conclusion": "timed_out"}, GATE),
    its_own_run_failed(PASSED, UNSERVED, {**PASSED, "conclusion": None}, GATE),
    its_own_run_failed(PASSED, {**UNSERVED, "steps": [{"number": 1}]}, GATE),  # cancelled while it ran
    its_own_run_failed(PASSED, {**UNSERVED, "runner_name": "mac-2"}, GATE),  # a machine took it, and was lost
    its_own_run_failed(PASSED, GATE),  # every other job passed, so what failed the summary is not known
    its_own_run_failed(PASSED, UNSERVED, GATE, conclusion="cancelled"),  # someone stopped the run
    its_own_run_failed(PASSED, UNSERVED, GATE, total=4),  # a job GitHub did not list
    its_own_run_failed(PASSED, UNSERVED, "ci"),
    {**its_own_run_failed(), "own jobs": None},
    its_own_run_failed(),
])
def test_a_run_of_the_merge_that_failed_for_any_other_reason_still_refuses(merged, own):
    repo, merge, head, _, clones = merged()
    gh = github(merge, head, **own)
    assert release.ci_state(repo, merge, run=gh, sleep=lambda _: None) == (
        False, f"CI for {merge[:12]}: running none, failed ['CI']")
    assert set(gh.asked) <= {"own", "own jobs"} and not clones["made"]  # no pull request's run is newer evidence than that


def test_a_run_no_machine_took_and_no_pull_requests_run_to_stand_for_it_says_what_to_run_again(merged):
    repo, merge, head, _, _ = merged()
    gh = github(merge, head, **its_own_run_failed(PASSED, UNSERVED, UNSERVED, GATE), runs=[])
    passed, detail = release.ci_state(repo, merge, run=gh)
    assert not passed and "has no run of ['CI']" in detail
    assert "GitHub gave its own run no machine for 2 job(s): run its failed jobs again" in detail


def test_a_run_no_machine_took_beside_one_still_going_needs_both_in_the_pull_requests_runs(merged):
    repo, merge, head, _, _ = merged()
    said = its_own_run_failed(PASSED, UNSERVED, GATE)
    said["own"].append({"databaseId": 22, "status": "in_progress", "conclusion": "", "workflowName": "Pages"})
    passed, detail = release.ci_state(repo, merge, run=github(merge, head, **said))
    assert not passed and "has no run of ['CI', 'Pages']" in detail


def test_every_workflow_the_merge_runs_needs_its_own_pull_request_run(merged):
    repo, merge, head, _, _ = merged()
    own = [{"status": "queued", "conclusion": "", "workflowName": "CI"},
           {"status": "in_progress", "conclusion": "", "workflowName": "Pages"}]
    passed, detail = release.ci_state(repo, merge, run=github(merge, head, own=own))
    assert not passed and "has no run of ['CI', 'Pages']" in detail


def test_a_run_of_the_merge_that_passed_needs_no_stand_in(merged):
    repo, merge, head, _, clones = merged()
    gh = github(merge, head, own=[{"status": "completed", "conclusion": "success", "workflowName": "CI"}])
    assert release.ci_state(repo, merge, run=gh) == (True, f"CI passed for {merge[:12]} (1 run(s))")
    assert gh.asked == ["own"] and not clones["made"]


def test_the_workflow_tests_the_same_for_a_pull_request_as_for_a_push():
    """A pull request's run stands for main's own only because the workflow tests the same on both events. It reads the
    event in four places: one run at a time for a pull request, and three times whether the code comes from this
    repository, for where the Mac groups and the sandbox job run. A job or a step that ran on one event alone would
    make the release tool's rule wrong: change `pull_request_run` in the same pull request."""
    reads = [line.strip() for line in (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8").splitlines()
             if re.search(r"github\.(event|ref|base_ref|head_ref)", line) and not line.lstrip().startswith("#")]
    routing = "(github.event_name == 'push' || github.event.pull_request.head.repo.full_name == github.repository)"
    assert len(reads) == 4 and reads[0].startswith("group: ${{ github.event_name == 'pull_request' && format("), reads
    assert all(routing in line for line in reads[1:]), reads
