"""Filing records at commit time (1.13.0): `fetch-meeting.py --covers` and `--staged-filings` read the git index of a
real temporary repository, and the reference's two hook snippets run, exactly as written, as its pre-commit hook.
Invented names and words only; nothing reaches a server."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
FETCHER = SKILL / "optional-workspace-mcp" / "fetch-meeting.py"
REFERENCE = SKILL / "references" / "transcript-primary-and-commit-gate.md"
ACCOUNT, DOC = "filer@example.com", "doc-Alpha_1"
NAME = "garden-sync-2026-03-02.md"
MEETING = f"transcripts/meetings/{NAME}"
LOCK = "transcripts/source-filings/google-drive/.filing.lock"
SUMMARY = "transcripts/meetings/garden-sync-2026-03-09.md"
SUMMARY_TEXT = ("# Garden Sync — Monday, March 9, 2026\n\n## Summary\n\n"
                "- 10:15 Ana Ruiz asked where the herbs go.\n- 10:20 Ben Ode said by the fence.\n")

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="no git on this machine")


def meeting_text(doc=DOC, words="The tulips go in first."):
    """A short meeting that is whole: two time markers and three speaker lines under the importer's header."""
    return (f"# Garden Sync — Monday, March 2, 2026\n\n"
            "**Source:** Gemini meeting notes + full transcript\n"
            f"**Google Doc:** https://docs.google.com/document/d/{doc}/edit\n"
            f"**Source ID:** google-drive:{doc}\n"
            f"**Source snapshot:** google-drive:{doc} sha256:{'a' * 64}\n"
            "**Transcript tab ID:** t.k2\n"
            f"**Fetched via:** workspace-mcp ({ACCOUNT}) — 2026-03-02\n\n---\n\n"
            "## Tool notes — lossy derivative\n\nPlans for the spring beds.\n\n"
            f"## Verbatim transcript\n\n00:00:00\n**Ana Ruiz:** {words}\n**Ben Ode:** Agreed.\n"
            "00:00:30\n**Ana Ruiz:** Then the herbs.\n").encode("utf-8")


def record_path(key=None):
    key = key or hashlib.sha256(json.dumps([ACCOUNT, DOC]).encode()).hexdigest()
    return f"transcripts/source-filings/google-drive/{key}.json"


def record(files, **changes):
    """A filing record as the importer writes one, for these meeting file names and bytes."""
    note = {"account": ACCOUNT, "source": DOC, "snapshot": "b" * 64, "coverage": "full-v1", "text": "c" * 64,
            "image_links": [], "source_ranges": {},
            "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    note.update(changes)
    return (json.dumps(note, sort_keys=True, indent=2) + "\n").encode("utf-8")


class Repo:
    def __init__(self, root: Path, env: dict):
        self.root, self.env = root, env

    def git(self, *args, check=True):
        done = subprocess.run(["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True)
        assert done.returncode == 0 or not check, done.stderr[-800:]
        return done

    def write(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))

    def stage(self, rel, data):
        self.write(rel, data)
        self.git("add", "-f", "--", rel)

    def fetcher(self, *args, cwd=None, env=None):
        return subprocess.run([sys.executable, "-B", "-s", str(FETCHER), *args], cwd=cwd or self.root,
                              env=env or self.env, capture_output=True, text=True)

    def commit(self, *args):
        done = self.git("commit", "-q", "-m", "a meeting", *args, check=False)
        return done.returncode, done.stdout + done.stderr


@pytest.fixture
def repo(tmp_path):
    """A repository no machine-wide config, hook or identity reaches."""
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_SYSTEM=str(empty), GIT_CEILING_DIRECTORIES=str(tmp_path),
               PYTHONDONTWRITEBYTECODE="1")
    made = Repo(tmp_path / "transcripts-repo", env)
    made.root.mkdir()
    made.git("init", "-q")
    for key, value in (("user.name", "Test Filer"), ("user.email", "filer@example.com"), ("core.hooksPath", ".githooks")):
        made.git("config", "--local", key, value)
    made.stage("README.md", "Meetings.\n")
    made.git("commit", "-q", "-m", "start")
    return made


def short_meeting(repo, data=None, files=None, **changes):
    data = data or meeting_text()
    repo.stage(MEETING, data)
    repo.stage(record_path(), record(files or {NAME: data}, **changes))
    return data


# --- --covers -------------------------------------------------------------------------------------


def test_covers_passes_a_short_whole_meeting_with_its_staged_record_and_writes_nothing(repo):
    short_meeting(repo)
    files = lambda: sorted((p.relative_to(repo.root), p.read_bytes() if p.is_file() else None) for p in repo.root.rglob("*"))
    before = files()
    done = repo.fetcher("--covers", MEETING)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
    assert files() == before


@pytest.mark.parametrize("case, reason", [
    ("one byte differs", "is not the file the record lists"),
    ("record name", "the record's name is not the digest of its account and source"),
    ("coverage", "the coverage is not full-v1"),
    ("not in the index", "the index holds no such regular file"),
    ("header lacks the document", "does not name the record's document"),
    ("lists only another file", "no filing record in the index lists this file"),
    ("malformed JSON", "is not a filing record's JSON object"),
])
def test_covers_refuses_with_one_plain_line(repo, case, reason):
    data = meeting_text()
    if case == "one byte differs":
        repo.stage(MEETING, data.replace(b"first", b"First"))
        repo.stage(record_path(), record({NAME: data}))
    elif case == "record name":
        repo.stage(MEETING, data)
        repo.stage(record_path("0" * 64), record({NAME: data}))
    elif case == "coverage":
        short_meeting(repo, coverage="full-v0")
    elif case == "not in the index":
        repo.write(MEETING, data)  # in the working tree alone
        repo.stage(record_path(), record({NAME: data}))
    elif case == "header lacks the document":
        short_meeting(repo, meeting_text(doc="doc-Other_2"))
    elif case == "lists only another file":
        other = "garden-sync-2026-03-16.md"
        repo.stage(f"transcripts/meetings/{other}", data)
        short_meeting(repo, data, files={other: data})
    else:
        repo.stage(MEETING, data)
        repo.stage(record_path(), b'{"account": "filer@example.com", "files": {')
    done = repo.fetcher("--covers", MEETING)
    assert done.returncode == 1 and done.stdout == ""
    assert done.stderr.startswith(f"FILING-RECORD: {MEETING}: ") and done.stderr.count("\n") == 1, done.stderr
    assert reason in done.stderr
    assert "tulips" not in done.stderr and "Ana Ruiz" not in done.stderr  # no reason quotes a file


def test_every_record_that_lists_the_file_must_be_valid(repo):
    """A second document's record that lists the same file with other bytes keeps it blocked."""
    data = short_meeting(repo)
    second = hashlib.sha256(json.dumps([ACCOUNT, "doc-Beta_2"]).encode()).hexdigest()
    repo.stage(record_path(second), record({NAME: data.replace(b"first", b"First")}, source="doc-Beta_2"))
    done = repo.fetcher("--covers", MEETING)
    assert done.returncode == 1 and record_path(second) in done.stderr


def test_covers_reads_the_index_and_never_the_working_tree(repo):
    data = short_meeting(repo)
    (repo.root / MEETING).write_bytes(data.replace(b"first", b"First"))  # the working tree differs; the index does not
    (repo.root / record_path()).unlink()
    assert repo.fetcher("--covers", MEETING).returncode == 0
    repo.stage(MEETING, data.replace(b"first", b"First"))  # now the index differs
    (repo.root / MEETING).write_bytes(data)  # and the working tree matches the record again
    done = repo.fetcher("--covers", MEETING)
    assert done.returncode == 1 and "is not the file the record lists" in done.stderr


def test_the_modes_fail_closed_without_a_repository_or_git_and_take_no_other_option(repo, tmp_path):
    outside, bare = tmp_path / "plain-folder", tmp_path / "no-git-bin"
    outside.mkdir()
    bare.mkdir()
    for args in (["--covers", MEETING], ["--staged-filings"]):
        for where, env in ((outside, repo.env), (repo.root, {**repo.env, "PATH": str(bare)})):
            done = repo.fetcher(*args, cwd=where, env=env)
            assert done.returncode == 1 and "the git index could not be read" in done.stderr, (args, where, done.stderr)
    assert repo.fetcher("--covers", MEETING, "--date", "2026-03-02").returncode == 2
    assert repo.fetcher("--covers", MEETING, "--staged-filings").returncode == 2


# --- --staged-filings ------------------------------------------------------------------------------


@pytest.mark.parametrize("stray, reason", [
    (LOCK, "the importer's lock or temporary file is never committed"),
    ("transcripts/source-filings/google-drive/.filing-x.tmp", "the importer's lock or temporary file is never committed"),
    ("transcripts/source-filings/notes.txt", "not a filing record"),
])
def test_staged_filings_refuses_the_lock_the_temporary_file_and_a_stray(repo, stray, reason):
    short_meeting(repo)  # a valid record beside it is not refused
    repo.stage(stray, b"")
    done = repo.fetcher("--staged-filings")
    lines = done.stdout.splitlines()
    assert done.returncode == 1 and len(lines) == 1, done.stdout
    assert lines[0].startswith(f"FILING-RECORD: {stray}: ") and reason in lines[0]


def test_staged_filings_passes_a_valid_record_and_refuses_an_invalid_one(repo):
    short_meeting(repo)
    done = repo.fetcher("--staged-filings")
    assert (done.returncode, done.stdout) == (0, "")
    repo.stage(record_path(), record({NAME: meeting_text()}, snapshot="B" * 64))
    done = repo.fetcher("--staged-filings")
    assert done.returncode == 1 and done.stdout == (f"FILING-RECORD: {record_path()}: the snapshot is not 64 lowercase "
                                                    "hexadecimal digits\n")


def test_staged_filings_returns_0_with_nothing_staged_there(repo):
    assert repo.fetcher("--staged-filings").returncode == 0  # nothing staged at all
    repo.stage(SUMMARY, SUMMARY_TEXT)
    done = repo.fetcher("--staged-filings")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


# --- The reference's hook snippets, run by git as the pre-commit hook --------------------------------------


def snippets():
    """The reference's two bash blocks, the gate and the filing check, and its .gitignore lines, exactly as written."""
    text = REFERENCE.read_text(encoding="utf-8")
    bash = re.findall(r"^```bash\n(.*?)^```$", text, re.M | re.S)
    ignore = re.findall(r"^```gitignore\n(.*?)^```$", text, re.M | re.S)
    gate = [block for block in bash if "TRANSCRIPT-INCOMPLETE" in block]
    filing = [block for block in bash if "--staged-filings" in block]
    assert len(bash) == 2 and len(gate) == len(filing) == len(ignore) == 1, "the reference's hook snippets were not found"
    return gate[0], filing[0], ignore[0]


def install(repo, *blocks):
    hook = repo.root / ".githooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/usr/bin/env bash\n" + "\n".join(blocks), encoding="utf-8")
    hook.chmod(0o755)


@pytest.fixture
def hooked(repo, tmp_path):
    """The repository with the gate and the filing check as its hook, and a synthesis home whose runtime skill folder is
    this checkout's, run by the interpreter running these tests."""
    if not shutil.which("bash"):
        pytest.skip("no bash on this machine")
    skills = tmp_path / "synthesis-home" / "current" / "skills"
    skills.mkdir(parents=True)
    (skills / SKILL.name).symlink_to(SKILL, target_is_directory=True)
    shim = tmp_path / "interpreter"
    shim.mkdir()
    (shim / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    (shim / "python3").chmod(0o755)
    repo.env.update(SYNTHESIS_HOME=str(tmp_path / "synthesis-home"), PATH=f"{shim}{os.pathsep}{repo.env.get('PATH', '')}")
    gate, filing, ignore = snippets()
    install(repo, gate, filing)
    repo.stage(".gitignore", ignore)
    return repo


def test_the_gate_blocks_a_summary_and_passes_it_with_the_no_source_marker(hooked):
    hooked.stage(SUMMARY, SUMMARY_TEXT)
    code, out = hooked.commit()
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {SUMMARY} — 2 timestamp marker(s)" in out
    assert "passes when its filing record is staged with it" in out
    hooked.stage(SUMMARY, SUMMARY_TEXT + "\n<!-- VERIFIER: no-source-transcript --> the document has no transcript tab\n")
    assert hooked.commit() == (0, "")


def test_a_short_whole_meeting_passes_with_its_staged_record(hooked):
    short_meeting(hooked)
    assert hooked.commit() == (0, "")
    assert hooked.git("ls-files", "--", MEETING, record_path()).stdout.split() == sorted([MEETING, record_path()])


def test_git_commit_only_checks_the_paths_it_commits(hooked):
    """`git commit -o` runs the hook on a temporary index of HEAD and the named paths as the working tree holds them. The
    gate and the importer's own git calls both read it, so the summary and the invalid record staged in the usual index
    are not what they check."""
    hooked.stage(SUMMARY, SUMMARY_TEXT)
    data = short_meeting(hooked, coverage="full-v0")  # the usual index holds a record that is not valid
    hooked.write(record_path(), record({NAME: data}))  # and the working tree the valid one
    assert hooked.commit("-o", MEETING, record_path()) == (0, "")
    assert hooked.git("show", f"HEAD:{record_path()}").stdout.encode("utf-8") == record({NAME: data})
    assert SUMMARY not in hooked.git("show", "--name-only", "--format=", "HEAD").stdout
    code, out = hooked.commit()
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {SUMMARY}" in out


def test_one_changed_byte_after_filing_is_blocked(hooked):
    data = short_meeting(hooked)
    assert hooked.commit() == (0, "")
    hooked.stage(MEETING, data.replace(b"first", b"First"))
    code, out = hooked.commit()
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {MEETING}" in out
    code, out = hooked.commit("-o", MEETING)
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {MEETING}" in out


def test_without_the_importer_a_short_meeting_stays_blocked(hooked, tmp_path):
    hooked.env["SYNTHESIS_HOME"] = str(tmp_path / "no-synthesis-here")
    short_meeting(hooked)
    code, out = hooked.commit()
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {MEETING}" in out


def test_the_filing_check_blocks_a_staged_lock_file_and_the_ignore_lines_keep_both_out(hooked):
    for path in (LOCK, "transcripts/source-filings/google-drive/.filing-k3j2.tmp"):
        hooked.write(path, b"")
        assert hooked.git("check-ignore", "-q", "--", path, check=False).returncode == 0, path
    hooked.git("add", "-f", "--", LOCK)
    code, out = hooked.commit()
    assert code != 0 and f"FILING-RECORD: {LOCK}: " in out


def test_the_gate_alone_reads_the_staged_file_and_renames_and_passes_a_clean_commit(hooked):
    gate, _, _ = snippets()
    install(hooked, gate)
    assert hooked.commit() == (0, "")  # the .gitignore alone: the gate's last line leaves the hook passing
    hooked.stage(SUMMARY, SUMMARY_TEXT)
    hooked.write(SUMMARY, SUMMARY_TEXT + "".join(f"00:0{m}:00 more\n" for m in range(5)))  # unstaged markers
    code, out = hooked.commit()
    assert code != 0 and f"TRANSCRIPT-INCOMPLETE: {SUMMARY}" in out
    hooked.git("rm", "-q", "-f", "--cached", "--", SUMMARY)  # out of the index; the working tree keeps it
    full = "# Garden Sync\n\n" + "".join(f"00:0{m}:00\n**Ana Ruiz:** step {m} of the planting plan.\n" for m in range(5))
    hooked.stage("transcripts/meetings/garden-full.md", full)
    assert hooked.commit() == (0, "")
    hooked.git("mv", "transcripts/meetings/garden-full.md", "transcripts/meetings/garden-renamed.md")
    hooked.stage("transcripts/meetings/garden-renamed.md", full.replace("00:04:00\n", ""))
    code, out = hooked.commit()
    assert code != 0 and "TRANSCRIPT-INCOMPLETE: transcripts/meetings/garden-renamed.md — 4 timestamp" in out
