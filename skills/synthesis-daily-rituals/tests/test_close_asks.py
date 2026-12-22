"""A day's close lists the approval asks that still wait: how many, and each one's project, kind and age."""

import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ritual_state.py"
CODE = "3abcde"  # a digit below 5: the hook filed it


def record(tmp_path, direction="day-end"):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    (state / "config.json").write_text(json.dumps({"defaults": {"plans_dirs": []}, "workspaces": {}}), encoding="utf-8")
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path / "claude"), "CODEX_HOME": str(tmp_path / "codex")}
    done = subprocess.run([sys.executable, str(SCRIPT), "--state-dir", str(state), "record", "--direction", direction,
                           "--workspace", "alpha", "--date", date.today().isoformat()], capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout, (state / "history.jsonl").read_text(encoding="utf-8")


def ask(tmp_path, home, minutes=6):
    """An ask as the hook files it: sealed, and told in the asking chat's own record."""
    projects, now = tmp_path / "claude" / "projects", time.time()
    projects.mkdir(parents=True)
    chat = projects / "desk.jsonl"
    when = datetime.fromtimestamp(now - 60 * minutes, timezone.utc).isoformat()
    chat.write_text(json.dumps({"timestamp": when, "type": "assistant", "message": {
        "role": "assistant", "content": [{"type": "text", "text": f"Please type approve {CODE}."}]}}) + "\n", encoding="utf-8")
    for folder, name, data in (
            ("records", "desk", {"path": str(chat), "folders": {"claude-code": str(projects)}}),
            ("requests", CODE, {"kind": "send", "digest": "0" * 64, "summary": "a fixture message", "session": "desk",
                               "at": now - 60 * minutes - 5, "record_end": 0})):
        (home / "approvals" / folder).mkdir(parents=True, exist_ok=True)
        (home / "approvals" / folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


def test_a_close_with_nothing_waiting_says_so(tmp_path):
    assert "approval asks still waiting: none\n" in record(tmp_path)[0]


def test_a_close_lists_each_ask_by_project_kind_and_age_and_records_none_of_it(tmp_path, own_synthesis_home):
    ask(tmp_path, own_synthesis_home)
    assert "approval asks still waiting: 1\n  no project: send, asked 6 min ago\n" in record(tmp_path)[0]
    from synthesis import board
    board.touch("desk", project="fixture-app")
    said, kept = record(tmp_path)
    assert "approval asks still waiting: 1\n  fixture-app: send, asked 6 min ago\n" in said
    assert CODE not in said and "fixture message" not in said and "desk" not in said
    assert "ask" not in kept and CODE not in kept


def test_only_a_close_lists_them(tmp_path, own_synthesis_home):
    ask(tmp_path, own_synthesis_home)
    assert "still waiting" not in record(tmp_path, "midday")[0]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file")
def test_records_this_shell_cannot_read_are_said_never_taken_for_none(tmp_path, own_synthesis_home):
    ask(tmp_path, own_synthesis_home)
    sealed = own_synthesis_home / "approvals" / "requests" / f"{CODE}.json"
    sealed.chmod(0)
    try:
        said = record(tmp_path)[0]
    finally:
        sealed.chmod(0o600)
    assert "approval asks still waiting: not known, since this shell cannot read them" in said and "none" not in said.split("still waiting")[1].split("\n")[0]
