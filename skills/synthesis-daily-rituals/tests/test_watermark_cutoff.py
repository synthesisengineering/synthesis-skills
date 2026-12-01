"""A close written after the day it closes is gated at that day's cutoff, each read recorded in this run.

On 2026-11-24 a seat closed the day before the next morning. It read every declared target through the logical day,
to 23:59:59, and recorded each read then. The gate, `status --since run`, held every read against the moment the run
began, the next morning, so every historical target read stale although each had just been read. A gate at the
historical cutoff beside a list of the receipts made that morning proved the coverage by hand. `begin --cutoff`
makes the logical cutoff part of the run: its windows end at the cutoff, and its gate asks of each target a read
through the cutoff, recorded in this run. A run begun without one is judged exactly as before. Committed before the
change to the script.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


def _load(name: str):
    path = Path(__file__).resolve().parents[1] / "scripts" / name
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


MAILBOXES = _load("mailboxes.py")
WATERMARKS = _load("sync_watermark.py")
SCRIPT = Path(WATERMARKS.__file__)

WS = "closespace"
TZ = timezone(timedelta(hours=-5))
CUTOFF = "2026-11-30T23:59:59-05:00"
MORNING = datetime(2026, 12, 1, 8, 0, tzinfo=TZ)          # the next morning, when the close is written


def at(hour: int, minute: int = 0, day: int = 1, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=TZ)


def test_a_close_written_the_next_morning_is_current_through_its_logical_day(tmp_path: Path) -> None:
    for target in ("C1", "D2"):
        WATERMARKS.advance(WS, "slack", "2026-11-30T17:00:00-05:00", (target,), now=at(17, 1, day=30, month=11), home=tmp_path)
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff="2026-11-30")
    for target in ("C1", "D2"):
        WATERMARKS.advance(WS, "slack", CUTOFF, (target,), now=at(8, 5), home=tmp_path)

    result = WATERMARKS.status(WS, ["slack"], {"slack": ["C1", "D2"]}, since="run", now=at(8, 10), home=tmp_path)

    assert result["blocking"] == [] and result["cutoff"] == CUTOFF
    assert result["since"] == "2026-12-01T08:00:00-05:00"


def test_without_a_cutoff_the_same_close_reads_stale_as_it_did(tmp_path: Path) -> None:
    """The defect itself, kept as the ordinary run's rule: a run begun without a cutoff judges every read by when
    the run began."""
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path)
    WATERMARKS.advance(WS, "slack", CUTOFF, ("C1",), now=at(8, 5), home=tmp_path)

    result = WATERMARKS.status(WS, ["slack"], {"slack": ["C1"]}, since="run", now=at(8, 10), home=tmp_path)

    assert result["blocking"] == ["slack:C1"] and result["cutoff"] is None
    assert "cutoff" not in WATERMARKS.load(WS, tmp_path)["run"]


def test_a_read_short_of_the_cutoff_or_made_before_the_run_is_not_coverage(tmp_path: Path) -> None:
    WATERMARKS.advance(WS, "slack", "2026-11-30T20:00:00-05:00", ("SHORT",), now=at(20, 1, day=30, month=11), home=tmp_path)
    WATERMARKS.advance(WS, "slack", "2026-12-01T07:00:00-05:00", ("EARLIER",), now=at(7, 1), home=tmp_path)
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff="2026-11-30")
    WATERMARKS.advance(WS, "slack", "2026-11-30T20:00:00-05:00", ("SHORT",), now=at(8, 5), home=tmp_path)  # read again, no further

    result = WATERMARKS.status(WS, ["slack"], {"slack": ["SHORT", "EARLIER"]}, since="run", now=at(8, 10), home=tmp_path)

    assert result["blocking"] == ["slack:SHORT", "slack:EARLIER"]   # short of the day; and past it, but not read in this run


def test_a_store_already_past_the_cutoff_takes_this_runs_read_as_its_receipt(tmp_path: Path) -> None:
    """A morning ritual may have read a target past the cutoff before the close is written. The close's read through
    the cutoff moves nothing, and is recorded as this run's read, so the gate can see it."""
    WATERMARKS.advance(WS, "email", "2026-12-01T07:00:00-05:00", ("a@example.com",), now=at(7, 1), home=tmp_path)
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff="2026-11-30")

    got = WATERMARKS.advance(WS, "email", CUTOFF, ("a@example.com",), now=at(8, 5), home=tmp_path)

    assert got["moved"] is False and got["recorded"] is True
    assert got["entries"][0]["through"] == "2026-12-01T07:00:00-05:00"        # never moved backwards
    result = WATERMARKS.status(WS, ["email"], {"email": ["a@example.com"]}, since="run", now=at(8, 10), home=tmp_path)
    assert result["blocking"] == []
    behind = WATERMARKS.advance(WS, "email", "2026-11-30T12:00:00-05:00", ("a@example.com",), now=at(8, 6), home=tmp_path)
    assert behind["recorded"] is False                                        # a read short of the cutoff is no receipt


def test_the_mailbox_report_counts_that_read_as_swept(tmp_path: Path) -> None:
    manifest = tmp_path / "mailboxes.yaml"
    manifest.write_text("workspace: closespace\naccounts:\n  - address: a@example.com\n    transport: gmail\n"
                        "    role: primary\n    sweep: every-ritual\n", encoding="utf-8")
    WATERMARKS.advance(WS, "email", "2026-12-01T07:00:00-05:00", ("a@example.com",), now=at(7, 1), home=tmp_path)
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff="2026-11-30")
    WATERMARKS.advance(WS, "email", CUTOFF, ("a@example.com",), now=at(8, 5), home=tmp_path)

    rows, ok = MAILBOXES.report_accounts(MAILBOXES.load_manifest(manifest), WS, at(8, 10), home=tmp_path)

    assert ok and [row["state"] for row in rows] == ["SWEPT"]


def test_the_windows_of_a_close_end_at_its_cutoff(tmp_path: Path) -> None:
    WATERMARKS.advance(WS, "slack", "2026-11-30T17:00:00-05:00", ("C1",), now=at(17, 1, day=30, month=11), home=tmp_path)
    WATERMARKS.advance(WS, "slack", "2026-12-01T07:00:00-05:00", ("D2",), now=at(7, 1), home=tmp_path)
    WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff="2026-11-30")

    got = WATERMARKS.window(WS, "slack", "C1", now=at(8, 5), home=tmp_path)
    past = WATERMARKS.window(WS, "slack", "D2", now=at(8, 5), home=tmp_path)

    end = int(datetime.fromisoformat(CUTOFF).timestamp())
    assert got["to"] == CUTOFF and got["latest"] == end and got["cutoff"] == CUTOFF and "cutoff" in got["human"]
    assert got["oldest"] == int(datetime(2026, 11, 30, 17, 0, tzinfo=TZ).timestamp())
    assert past["latest"] == end and "nothing of that day is left to read" in past["human"]


@pytest.mark.parametrize("cutoff", ["2026-12-01", "2026-12-01T09:00:00-05:00", "tomorrow"])
def test_a_cutoff_that_has_not_come_or_is_no_moment_is_refused(tmp_path: Path, cutoff: str) -> None:
    with pytest.raises(ValueError):
        WATERMARKS.begin(WS, "day-end", now=MORNING, home=tmp_path, cutoff=cutoff)
    assert WATERMARKS.load(WS, tmp_path)["run"] is None                     # nothing was begun


def run_cli(tmp_path: Path, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *argv], capture_output=True, text=True,
                          env={"SYNTHESIS_HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})


def test_the_command_line_begins_a_close_for_a_day_that_is_over(tmp_path: Path) -> None:
    begun = run_cli(tmp_path, "begin", "--workspace", WS, "--label", "day-end", "--cutoff", "2026-08-27")
    assert begun.returncode == 0, begun.stderr
    assert "for the logical day through" in begun.stdout and "2026-08-27 23:59:59" in begun.stdout
    window = run_cli(tmp_path, "window", "--workspace", WS, "--surface", "slack", "--target", "C1", "--json")
    latest = json.loads(window.stdout)["latest"]
    assert datetime.fromtimestamp(latest).strftime("%Y-%m-%d %H:%M:%S") == "2026-08-27 23:59:59"
    assert run_cli(tmp_path, "advance", "--workspace", WS, "--surface", "slack", "--target", "C1",
                   "--through", str(latest)).returncode == 0
    gate = run_cli(tmp_path, "status", "--workspace", WS, "--surface", "slack", "--target", "slack:C1", "--since", "run")
    assert gate.returncode == 0, gate.stdout + gate.stderr
    assert "logical day" in gate.stdout
    refused = run_cli(tmp_path, "begin", "--workspace", WS, "--cutoff", "2999-01-01")
    assert refused.returncode == 2 and "has not come" in refused.stderr
