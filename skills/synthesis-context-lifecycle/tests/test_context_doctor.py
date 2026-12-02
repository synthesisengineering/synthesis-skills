"""R1.5: the context records doctor. Every scenario from the v5 code evaluation (project state,
section 3, R1.5) is a test here, plus the header-lag check carried from the old context editor."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "context_doctor.py"
SPEC = importlib.util.spec_from_file_location("context_doctor", SCRIPT)
doctor = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = doctor
SPEC.loader.exec_module(doctor)

def today() -> date:
    """Today as the doctor reads it, taken when each test runs, so a suite that crosses midnight agrees with it."""
    return date.today()


def recent() -> str:
    return (today() - timedelta(days=2)).isoformat()


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "synthesis-home"))
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\temail = test@example.com\n\tname = test\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)


def context(status="Active", phase="Build", last=None, body=""):
    last = recent() if last is None else last  # taken at each call: a default is fixed when the module loads (A52)
    return f"# Project\n\n**Phase:** {phase}\n**Status:** {status}\n**Last session:** {last}\n\n## Current State\n\nWorking.\n{body}"


@pytest.fixture
def kb(tmp_path):
    """A knowledge root published to a remote, with one healthy active project."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    root = tmp_path / "ai-knowledge-test"
    subprocess.run(["git", "clone", "-q", str(remote), str(root)], check=True, capture_output=True)
    root.joinpath("projects").mkdir()
    write_index(root, [{"id": "alpha", "status": "active", "last_session": recent()}])
    add_project(root, "alpha", context())
    publish(root)
    return root


def write_index(root, entries):
    lines = ["# Projects Index", "projects:"]
    for entry in entries:
        lines.append(f"  - id: {entry['id']}")
        lines += [f"    {k}: {v}" for k, v in entry.items() if k != "id"]
        lines += ["    tags:", "      - nested", "    description: >", "      Folded text: not a field."]
    (root / "projects" / "index.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def add_project(root, pid, text, log=None):
    log = f"### {recent()}: work\n\nDone.\n" if log is None else log  # taken at each call (A52)
    project = root / "projects" / pid
    (project / "sessions").mkdir(parents=True, exist_ok=True)
    (project / "CONTEXT.md").write_text(text, encoding="utf-8")
    (project / "sessions" / f"{recent()[:7]}.md").write_text(f"# Log\n\n{log}", encoding="utf-8")
    return project


def publish(root, message="records"):
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    _git(root, "push", "-q", "origin", "main")


def run(*args, capsys):
    code = doctor.main(list(args))
    return code, capsys.readouterr().out


def findings(root, capsys, *extra):
    code, out = run("--root", str(root), "--json", *extra, capsys=capsys)
    data = json.loads(out)
    return code, {(f["project"], f["check"], f["severity"]) for f in data["findings"]}, data


def test_a_healthy_root_exits_zero(kb, capsys):
    code, found, _ = findings(kb, capsys)
    assert code == 0 and found == set()


def test_context_over_150_lines_active_or_80_completed_fails_and_reference_over_300_warns(kb, capsys):
    add_project(kb, "alpha", context(body="line\n" * 160))
    add_project(kb, "done", context(status="Completed", body="line\n" * 90))
    (kb / "projects" / "alpha" / "REFERENCE.md").write_text("fact\n" * 310, encoding="utf-8")
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "done", "status": "completed", "completed_date": recent()}])
    publish(kb)
    code, found, _ = findings(kb, capsys)
    assert code == 1
    assert {("alpha", "context-budget", "defect"), ("done", "context-budget", "defect"),
            ("alpha", "reference-budget", "warning")} <= found


def test_a_standing_project_over_its_reference_budget_is_told_to_shard(kb, capsys):
    (kb / "projects" / "alpha" / "REFERENCE.md").write_text("fact\n" * 310, encoding="utf-8")
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent(), "bounded": "false"}])
    publish(kb)
    _, _, data = findings(kb, capsys)
    assert "shard into reference/" in data["findings"][0]["remedy"]


@pytest.mark.parametrize("status_line, index_status, disagrees", [
    ("Active", "completed", True),
    ("Completed", "active", True),
    ("Active — Phase 4 is COMPLETE", "active", False),   # the leading clause decides
    ("Not complete; still building", "active", False),   # "not complete" is never completed
])
def test_index_and_context_status_must_agree(kb, capsys, status_line, index_status, disagrees):
    add_project(kb, "alpha", context(status=status_line))
    write_index(kb, [{"id": "alpha", "status": index_status, "last_session": recent(), "completed_date": recent()}])
    publish(kb)
    _, found, _ = findings(kb, capsys)
    assert (("alpha", "status-agreement", "defect") in found) is disagrees


def test_status_wins_over_phase_wording(kb, capsys):
    add_project(kb, "alpha", context(phase="Triage — inventory complete"))
    publish(kb)
    assert findings(kb, capsys)[0] == 0


def test_unknown_status_is_a_defect_and_a_retired_one_a_warning(kb, capsys):
    add_project(kb, "beta", context())
    write_index(kb, [{"id": "alpha", "status": "wip", "last_session": recent()},
                     {"id": "beta", "status": "ongoing", "last_session": recent()}])
    publish(kb)
    _, found, _ = findings(kb, capsys)
    assert ("alpha", "status-vocabulary", "defect") in found and ("beta", "status-vocabulary", "warning") in found


def test_last_session_behind_the_newest_log_entry_fails(kb, capsys):
    older = (today() - timedelta(days=9)).isoformat()
    add_project(kb, "alpha", context(last=older))
    publish(kb)
    _, found, data = findings(kb, capsys)
    assert ("alpha", "freshness", "defect") in found
    assert any("behind the newest dated entry" in f["message"] for f in data["findings"])


def test_same_day_staleness_is_caught_by_round_and_each_field_is_judged_alone(kb, capsys):
    log = f"### {recent()} (round 10): first\n\nx\n\n### {recent()} (round 11): second\n\ny\n"
    add_project(kb, "alpha", context(phase="Review (round 11)", last=f"{recent()} (round 10)"), log=log)
    publish(kb)
    _, _, data = findings(kb, capsys)
    stale = [f["message"] for f in data["findings"] if f["check"] == "header-currency"]
    assert stale == ["**Last session:** says round 10; the session log's newest entry is round 11"]


def test_the_first_ordinal_in_a_field_is_its_identity(kb, capsys):
    log = f"### {recent()} (round 11): second\n\ny\n"
    add_project(kb, "alpha", context(phase="Review (round 11 — round 10 refuted)",
                                     last=f"{recent()} (round 11, after round 9)"), log=log)
    publish(kb)
    _, found, _ = findings(kb, capsys)
    assert not any(check in ("header-currency", "header-lag") for _, check, _ in found)


def test_phase_moved_but_last_session_did_not(kb, capsys):
    log = f"### {recent()} (wave 3): x\n\ny\n"
    add_project(kb, "alpha", context(phase="Wave 4 started", last=f"{recent()} (wave 3)"), log=log)
    publish(kb)
    _, found, _ = findings(kb, capsys)
    assert ("alpha", "header-lag", "defect") in found


def test_a_bulk_commit_touching_many_projects_is_not_a_session(kb, capsys):
    for pid in ("beta", "gamma"):
        add_project(kb, pid, context())
    write_index(kb, [{"id": p, "status": "active", "last_session": recent()} for p in ("alpha", "beta", "gamma")])
    publish(kb)
    for pid in ("alpha", "beta", "gamma"):
        (kb / "projects" / pid / "notes.md").write_text("bulk reformat\n", encoding="utf-8")
    publish(kb, "Reformat every project")  # a commit today, but no session was recorded today
    assert findings(kb, capsys)[0] == 0


def test_a_stale_section_marker_fails(kb, capsys):
    add_project(kb, "alpha", context(body="\n*State as of: 2000-01-01*\n"))
    publish(kb)
    assert ("alpha", "body-currency", "defect") in findings(kb, capsys)[1]


def test_item_stamps(kb, capsys):
    old = (today() - timedelta(days=30)).isoformat()
    body = (f"\n## Open items\n\n- [ ] chase the reply (as of {old}, review 7d)\n"
            f"- [ ] fresh item (as of {recent()}, review 7d)\n- [x] closed item (as of {old})\n"
            "- [ ] no stamp at all\n- [ ] vague (as of yesterday)\n- [ ] impossible (as of 2026-02-30)\n"
            "\n## Narrative\n\n- a bullet of prose is not an obligation\n")
    add_project(kb, "alpha", context(body=body))
    publish(kb)
    _, _, data = findings(kb, capsys)
    messages = [f["message"] for f in data["findings"] if f["check"] == "item-currency"]
    assert any("chase the reply" in m and "past its stamp" in m for m in messages)
    assert any("does not parse as a stamp" in m and "vague" in m for m in messages)
    assert any("impossible stamp date 2026-02-30" in m for m in messages)
    assert any("'Open items' lists 1 live item(s) with no" in m for m in messages)
    assert not any("closed item" in m or "fresh item" in m or "Narrative" in m for m in messages)
    assert all(f["severity"] == "warning" for f in data["findings"])  # a new convention starts as a warning


def test_paused_and_completed_projects_stay_quiet_on_advice_but_not_on_work_after_completion(kb, capsys):
    old = (today() - timedelta(days=60)).isoformat()
    add_project(kb, "paused", context(status="Paused", last=old, body="\n## Next\n\n- [ ] someday\n"))
    (kb / "projects" / "paused" / "REFERENCE.md").write_text("fact\n" * 400, encoding="utf-8")
    add_project(kb, "done", context(status="Completed", last=old, body="\n## Open\n\n- [ ] still owed\n"))
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "paused", "status": "paused", "last_session": old},
                     {"id": "done", "status": "completed", "completed_date": old, "last_session": old}])
    publish(kb)
    _, found, data = findings(kb, capsys)
    assert not any(p == "paused" for p, _, _ in found)
    assert ("done", "terminal-project-active", "warning") in found  # its log has a session after completion
    assert ("done", "terminal-project-open-items", "warning") in found
    assert data["coverage"]["item-currency"]["skipped"] == 2


def test_a_post_close_review_silences_the_finding_until_a_new_commit_and_must_resolve(kb, capsys):
    old = (today() - timedelta(days=60)).isoformat()
    add_project(kb, "done", context(status="Completed", last=old))
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "done", "status": "completed", "completed_date": old}])
    publish(kb)
    head = _git(kb, "rev-parse", "HEAD")
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "done", "status": "completed", "completed_date": old, "post_close_reviewed_through": head}])
    publish(kb)
    assert not any(c == "terminal-project-active" for _, c, _ in findings(kb, capsys)[1])
    (kb / "projects" / "done" / "late.md").write_text("more\n", encoding="utf-8")
    publish(kb)
    assert ("done", "terminal-project-active", "warning") in findings(kb, capsys)[1]
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "done", "status": "completed", "completed_date": old, "post_close_reviewed_through": "0" * 40}])
    publish(kb)
    assert ("done", "post-close-review-unresolvable", "defect") in findings(kb, capsys)[1]


def test_unreadable_or_non_git_sources_cannot_be_called_healthy(tmp_path, capsys):
    loose = tmp_path / "loose"
    (loose / "projects" / "alpha").mkdir(parents=True)
    (loose / "projects" / "alpha" / "CONTEXT.md").write_text(context(), encoding="utf-8")
    assert run("--root", str(loose), capsys=capsys)[0] == 2
    assert run("--root", str(tmp_path / "missing"), capsys=capsys)[0] == 2


def test_an_index_the_yaml_reader_refuses_cannot_be_called_healthy(kb, capsys):
    """index.yaml is read by the plugin's YAML reader; one it refuses (here a duplicate key) is a
    source the doctor cannot judge, never a root with no projects in it."""
    index = kb / "projects" / "index.yaml"
    index.write_text(index.read_text(encoding="utf-8") + "    status: paused\n", encoding="utf-8")
    publish(kb)
    code, out = run("--root", str(kb), "--json", capsys=capsys)
    assert code == 2 and "duplicate key" in json.loads(out)["error"]


def test_nothing_to_audit_is_not_a_clean_result(tmp_path, capsys):
    root = tmp_path / "empty"
    (root / "projects").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    assert run("--root", str(root), capsys=capsys)[0] == 2


def test_projects_without_an_index_and_index_entries_without_a_folder_are_defects(kb, capsys):
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "ghost", "status": "active"}, {"id": "gone", "status": "archived"}])
    add_project(kb, "stray", context())
    publish(kb)
    _, found, _ = findings(kb, capsys)
    assert ("ghost", "context-present", "defect") in found and ("stray", "status-agreement", "defect") in found
    assert not any(p == "gone" for p, _, _ in found)
    (kb / "projects" / "index.yaml").unlink()
    publish(kb)
    assert ("(ai-knowledge-test)", "status-agreement", "defect") in findings(kb, capsys)[1]


def test_an_uncommitted_index_names_its_last_claimant_and_is_a_defect_after_a_day(kb, capsys):
    """A project session, 2026-10-20: the index sat uncommitted for days as an unnamed warning until another
    session's script emptied it."""
    import os
    import time
    from synthesis import board
    index = kb / "projects" / "index.yaml"
    board.claim("S-left-it", [str(index)], project="alpha")
    board.release("S-left-it")
    index.write_text(index.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    _, found, data = findings(kb, capsys)
    assert ("(ai-knowledge-test)", "uncommitted-context", "warning") in found
    assert any("last claimed by S-left-it (project alpha)" in f["message"] for f in data["findings"])
    old = time.time() - 30 * 3600
    os.utime(index, (old, old))
    assert ("(ai-knowledge-test)", "uncommitted-context", "defect") in findings(kb, capsys)[1]


def test_a_gitignored_context_is_a_defect_and_an_uncommitted_one_a_warning(kb, capsys):
    add_project(kb, "secret", context())
    (kb / ".gitignore").write_text("projects/secret/CONTEXT.md\n", encoding="utf-8")
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()},
                     {"id": "secret", "status": "active", "last_session": recent()}])
    publish(kb)
    (kb / "projects" / "alpha" / "CONTEXT.md").write_text(context(body="edited\n"), encoding="utf-8")
    _, found, _ = findings(kb, capsys)
    assert ("secret", "untracked-context", "defect") in found
    assert ("alpha", "uncommitted-context", "warning") in found


def test_durability_no_remote_is_a_defect_and_unpushed_a_warning(kb, capsys):
    (kb / "projects" / "alpha" / "more.md").write_text("x\n", encoding="utf-8")
    _git(kb, "add", "-A")
    _git(kb, "commit", "-qm", "local only")
    assert ("(ai-knowledge-test)", "unpushed-context", "warning") in findings(kb, capsys)[1]
    _git(kb, "remote", "remove", "origin")
    assert ("(ai-knowledge-test)", "unpushed-context", "defect") in findings(kb, capsys)[1]


def test_output_leads_with_the_active_project_and_counts_the_rest(kb, capsys, tmp_path, monkeypatch):
    for i in range(5):
        add_project(kb, f"p{i}", context(body="line\n" * 160))
    add_project(kb, "alpha", context(body="\n## Next\n\n- [ ] unstamped\n"))
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": recent()}] +
                [{"id": f"p{i}", "status": "active", "last_session": recent()} for i in range(5)])
    publish(kb)
    sessions = tmp_path / "synthesis-home" / "state" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "S1.json").write_text(json.dumps({"session": "S1", "project": "alpha"}), encoding="utf-8")
    monkeypatch.setenv("SYNTHESIS_SESSION", "S1")
    code, out = run("--root", str(kb), capsys=capsys)
    lines = out.splitlines()
    assert code == 1 and lines[2].startswith("alpha (") and "[item-currency]" in lines[3]
    assert "Other projects: 5 audited, 5 with defects" in out
    assert out.count("CONTEXT.md is 160 lines") == 0  # the rest are counted and named, not listed in full


def test_a_single_project_run_shows_its_full_list(kb, capsys):
    add_project(kb, "alpha", context(body="line\n" * 160))
    publish(kb)
    code, out = run("--project", str(kb / "projects" / "alpha"), capsys=capsys)
    assert code == 1 and "CONTEXT.md is 169 lines, over the active budget of 150" in out


def test_session_start_names_the_session_after_the_project():
    """2026-09-21: a session working a project titles itself with the project id where the client
    allows it, so the thread list reads as the work queue."""
    skill = SCRIPT.parents[1]
    assert "title the session after the project" in (skill / "SKILL.md").read_text(encoding="utf-8")
    protocol = (skill / "references" / "session-protocols.md").read_text(encoding="utf-8")
    assert "Name this session after the project" in protocol and "set_session_title" in protocol


def test_discovered_roots_without_projects_are_skipped_but_a_named_one_cannot_be_audited(kb, tmp_path, capsys):
    bare = tmp_path / "ai-knowledge-empty"
    bare.mkdir()
    (tmp_path / "synthesis-home").mkdir(exist_ok=True)
    (tmp_path / "synthesis-home" / "config.json").write_text(json.dumps({"knowledge_roots": [str(kb), str(bare)]}))
    assert run(capsys=capsys)[0] == 0  # the configured roots, one of them holding no projects
    assert run("--root", str(bare), capsys=capsys)[0] == 2


# --- session entries that cite a record ------------------------------------------------------------------------------
# An audit of 2026-11-11 found citations of session records rare in session logs and asked for a warning on each
# entry with none. Measured on 2026-11-13: 8 of 267 entries in thirty days cite one, so the warning would be 259
# lines in a report nobody reads at that length, and it would ask whether an entry cites anything where the day's
# prompt check asks whether each prompt is accounted for. So: one counted line for what was audited, and no finding.

HERE = "0a1b2c3d-1111-4222-8333-444455556666"
THERE = "01a18a2b-0000-7000-8000-000000000001"


def _archive(tmp_path, *sessions):
    """Sessions in this machine's archive, filed as the export files them."""
    for harness, session in sessions:
        folder = tmp_path / "synthesis-home" / "sessions" / "alpha" / "2026-11" / f"{harness}-{session}"
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps({"harness": harness, "session": session}), encoding="utf-8")


def _entries(kb):
    old = (today() - timedelta(days=30)).isoformat()
    log = (f"### {recent()}: work\n\nDecided after {HERE[:8]} #42, and again at #44.\n\n"
           f"### {recent()}: more work\n\nNo citation here: pull request #295 is none, and neither is step #3.\n\n"
           f"### {recent()}: by its whole id\n\nSettled at {THERE} #7.\n\n"
           f"### {recent()}: words that look like one\n\nNeither commit abc12345 #3, order 12345678 #2, build 20261113 #1\n"
           f"nor deadbeef\n#2 names a session, and {HERE[:7]} #9 is a character short.\n\n"
           f"### {old}: long ago\n\nCites {HERE[:8]} #7, outside the window.\n")
    add_project(kb, "alpha", context(), log=log)
    publish(kb)


def test_the_report_counts_the_session_entries_that_cite_a_record(kb, tmp_path, capsys):
    """A citation is what the day's prompt check takes for one: a session's id, or eight or more of its first
    characters, before `#<seq>`, where that names one session of the archive (review of 5.14.0, finding 9: any
    eight characters of hexadecimal before a number were counted, a commit and an order number among them)."""
    _entries(kb)
    _archive(tmp_path, ("claude-code", HERE), ("codex", THERE))
    code, out = run("--root", str(kb), capsys=capsys)
    assert code == 0
    assert "citations  ai-knowledge-test: 2 of 4 session entries dated in the last 14 days cite a session record" in out.splitlines()
    code, found, data = findings(kb, capsys)
    assert code == 0 and found == set() and data["citations"] == {"ai-knowledge-test": {"cited": 2, "entries": 4}}
    code, out = run("--project", str(kb / "projects" / "alpha"), capsys=capsys)
    assert "citations  alpha: 2 of 4 session entries dated in the last 14 days cite a session record" in out.splitlines()


def test_eight_characters_that_two_sessions_share_cite_neither(kb, tmp_path, capsys):
    _entries(kb)
    _archive(tmp_path, ("claude-code", HERE), ("claude-code", HERE[:8] + "-9999-4222-8333-444455556666"), ("codex", THERE))
    code, out = run("--root", str(kb), capsys=capsys)
    assert "citations  ai-knowledge-test: 1 of 4 session entries dated in the last 14 days cite a session record" in out.splitlines()


def test_a_machine_with_no_session_archive_says_it_cannot_tell_which_entries_cite(kb, capsys):
    _entries(kb)
    code, out = run("--root", str(kb), capsys=capsys)
    assert code == 0
    assert ("citations  ai-knowledge-test: cannot tell how many of 4 session entries dated in the last 14 days cite a session "
            "record: this machine has no session archive") in out.splitlines()
    assert findings(kb, capsys)[2]["citations"] == {"ai-knowledge-test": {"cited": None, "entries": 4}}


def test_folders_named_like_sessions_that_hold_none_are_no_archive_to_tell_by(kb, tmp_path, capsys):
    """The third review of 5.14.0, finding 10: folders named for sessions with no `meta.json` in them were taken for
    an archive, and the line said that none of the entries cites a record."""
    _entries(kb)
    (tmp_path / "synthesis-home" / "sessions" / "alpha" / "2026-11" / f"claude-code-{HERE}").mkdir(parents=True)
    code, out = run("--root", str(kb), capsys=capsys)
    assert code == 0 and "cannot tell how many of 4 session entries" in out
    assert findings(kb, capsys)[2]["citations"] == {"ai-knowledge-test": {"cited": None, "entries": 4}}


def test_a_config_that_cannot_be_read_costs_the_report_nothing(kb, tmp_path, capsys):
    """The second review, finding 1: the count asks where the sessions repos are, the config that says so was not
    JSON, and the whole report ended in a traceback. The archive on this machine is still there to count by."""
    _entries(kb)
    _archive(tmp_path, ("claude-code", HERE), ("codex", THERE))
    (tmp_path / "synthesis-home" / "config.json").write_text('{"knowledge_roots": [],}', encoding="utf-8")
    code, out = run("--root", str(kb), capsys=capsys)
    assert code == 0 and "citations  ai-knowledge-test: 2 of 4 session entries" in out


def test_a_folder_named_like_a_session_that_holds_no_session_is_none(kb, tmp_path, capsys):
    """The second review, finding 8: any folder of a sessions repo named `<harness>-<words>` was taken for a session."""
    add_project(kb, "alpha", context(), log=f"### {recent()}: work\n\nSee notes-2026 #3 and {HERE[:8]} #4.\n")
    publish(kb)
    _archive(tmp_path, ("claude-code", HERE))
    (tmp_path / "synthesis-home" / "sessions" / "alpha" / "docs" / "claude-code-notes-2026").mkdir(parents=True)
    code, out = run("--root", str(kb), capsys=capsys)
    assert "citations  ai-knowledge-test: 1 of 1 session entries" in out
    add_project(kb, "alpha", context(), log=f"### {recent()}: work\n\nSee notes-2026 #3.\n")
    publish(kb)
    assert "citations  ai-knowledge-test: 0 of 1 session entries" in run("--root", str(kb), capsys=capsys)[1]


def test_two_roots_of_one_name_each_get_their_own_line(kb, tmp_path, capsys):
    """Review of 5.14.0, finding 10: the lines were keyed by a root's folder name, so two roots of one name were
    counted as one."""
    _entries(kb)
    _archive(tmp_path, ("claude-code", HERE), ("codex", THERE))
    other = tmp_path / "elsewhere" / kb.name
    other.parent.mkdir()
    subprocess.run(["git", "clone", "-q", str(tmp_path / "remote.git"), str(other)], check=True, capture_output=True)
    code, out = run("--root", str(kb), "--root", str(other), capsys=capsys)
    lines = [line for line in out.splitlines() if line.startswith("citations  ")]
    assert len(lines) == 2 and all("2 of 4 session entries" in line for line in lines)
    assert {line.split(":")[0].split()[1] for line in lines} == {f"{kb.parent.name}/{kb.name}", f"elsewhere/{kb.name}"}


def test_a_root_with_no_entry_in_the_window_prints_no_citation_line(kb, capsys):
    old = (today() - timedelta(days=40)).isoformat()
    add_project(kb, "alpha", context(last=old), log=f"### {old}: work\n\nDone, {HERE[:8]} #42.\n")
    write_index(kb, [{"id": "alpha", "status": "active", "last_session": old}])
    publish(kb)
    code, out = run("--root", str(kb), capsys=capsys)
    assert "citations  " not in out


# R1-3 of 5.22.0's review: the core collection carries the runtime's YAML reader and none of the rest, so the doctor runs
# there; its two checks that read the runtime's own records ended in a traceback at the import.

def without(monkeypatch, module):
    """The runtime as a collection holds it: this module cannot be imported."""
    import synthesis
    monkeypatch.setitem(sys.modules, f"synthesis.{module}", None)
    monkeypatch.delattr(synthesis, module, raising=False)


def test_without_the_runtime_s_claims_log_an_uncommitted_index_is_found_and_its_claimant_not_guessed(kb, capsys, monkeypatch):
    without(monkeypatch, "checkout")
    index = kb / "projects" / "index.yaml"
    index.write_text(index.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    _, found, data = findings(kb, capsys)
    assert ("(ai-knowledge-test)", "uncommitted-context", "warning") in found
    assert any("who last claimed it cannot be told here: the claims log is the synthesis runtime's" in f["message"]
               for f in data["findings"])


def test_without_the_runtime_s_session_archive_the_citation_count_says_it_cannot_tell(kb, capsys, monkeypatch):
    _entries(kb)
    without(monkeypatch, "sessions")
    code, out = run("--root", str(kb), capsys=capsys)
    assert code == 0
    assert "citations  ai-knowledge-test: cannot tell how many of 4 session entries dated in the last 14 days cite a " \
           "session record: this machine has no session archive" in out.splitlines()


def test_the_helpers_take_their_dates_when_a_test_runs(tmp_path, monkeypatch):
    """A52 (2026-12-02): `context()` and `add_project()` took `recent()` as default arguments, fixed when this module
    loaded, so a suite collected before midnight and run past it failed 11 tests. Their dates come from the clock of
    each call, as `today()`'s already do."""
    later = date.today() + timedelta(days=1)
    monkeypatch.setitem(globals(), "today", lambda: later)
    stamp = (later - timedelta(days=2)).isoformat()
    assert f"**Last session:** {stamp}\n" in context()
    project = add_project(tmp_path, "later", context())
    assert f"### {stamp}: work" in (project / "sessions" / f"{stamp[:7]}.md").read_text(encoding="utf-8")
