"""A shell line with loops is judged on one reading of each fact it rests on, however many commands its loops make
(BACKLOG A98).

2026-12-23: the hook held two lines that only read, one of them twice in a row, with "synthesis guard did not answer
within 4 seconds, so the call is held". One was a loop over nine checkouts with three reads of git in each; the other a
loop over runs and a loop over each run's attempts, with a read of GitHub in both. Each read put its errors aside with
`2>/dev/null`. The guard judges such a line once for each combination of its loops' values (guards.READINGS at most), and
it asked the coordination board who holds the file of each redirect in each of those readings: 54 and 60 times, every
time for /dev/null. Each time the whole board, a few thousand session files, was read from disk again and the path of
every claim on it was resolved again: 6.3 and 7.2 seconds, 95% of it there. A line now reads the board once and compares
each file with it once. The codes that wait, each file's hooks folder and the folder a test (`[`) runs in are read once
too, and each text is split into words once (guards._once).

The tests count what is read, since a count is the same on a busy machine as on an idle one. Beside the counts stand the
verdicts that one reading must not change: a claimed file is refused whichever loop value writes it.
"""

import collections
import json
import os
import subprocess
import sys
import time

import pytest

from synthesis import approvals, board, guards

ME, OTHER = "S-me", "S-other"
CHECKOUTS = ("W=ROOT; for d in orders/web orders/api billing/web billing/api search/web search/docs accounts/web accounts/docs "
             'reports/docs; do if [ -d "$W/$d" ]; then b=$(git -C "$W/$d" branch --show-current 2>/dev/null); '
             "n=$(git -C \"$W/$d\" status --short 2>/dev/null | wc -l | tr -d ' '); "
             "u=$(git -C \"$W/$d\" log --oneline HEAD --not --remotes 2>/dev/null | wc -l | tr -d ' '); "
             'echo "$d | branch=$b | changed=$n | commits no remote holds=$u"; else echo "$d | not there"; fi; done')
RUNS = ("W=ROOT/orders/web; for r in 101 102 103 104 105 106; do gh api \"repos/example/orders/actions/runs/$r\" "
        "--jq '\"\\(.id) attempts \\(.run_attempt) \\(.head_branch)\"' 2>/dev/null; done; "
        'for spec in "101 3" "102 3" "103 3" "104 4" "105 2"; do set -- ${=spec}; for a in $(seq 1 $2); do '
        'gh api "repos/example/orders/actions/runs/$1/attempts/$a/jobs?per_page=100" --jq ".jobs[] | '
        'select(.name | startswith(\\"tests\\")) | \\"$1 attempt $a \\(.name) \\(.conclusion) queued \\(.created_at)\\"" '
        "2>/dev/null; done; done | sort -u | cut -c1-170")
both_lines = pytest.mark.parametrize("line", [CHECKOUTS, RUNS], ids=["a loop over checkouts", "loops over runs and their attempts"])


def _judge(line: str, root, session: str = ME):
    return guards.check("Bash", {"command": line.replace("ROOT", str(root))}, {}, cwd=str(root), session={"session_id": session})


def _seat(name: str, claims=(), quiet: float = 0.0, **more) -> None:
    """A session on the board, last seen `quiet` seconds ago."""
    board.save(board.Session(name, claims=[str(c) for c in claims], seen=time.time() - quiet, **more))


def _asked(monkeypatch, module, name: str) -> collections.Counter:
    """How often `module.name` is asked each thing, its first argument; it answers as before."""
    asked, real = collections.Counter(), getattr(module, name)

    def counted(*args, **more):
        asked[str(args[0]) if args else ""] += 1
        return real(*args, **more)
    monkeypatch.setattr(module, name, counted)
    return asked


@both_lines
def test_a_line_with_loops_reads_the_board_once_and_resolves_each_path_on_it_once(tmp_path, monkeypatch, line):
    for n in range(5):
        _seat(f"S-{n}", [tmp_path / f"area-{n}-{k}" for k in range(3)])
    read, resolved = _asked(monkeypatch, board, "sessions"), _asked(monkeypatch, board, "normalize")
    assert _judge(line, tmp_path) is None
    assert sum(read.values()) == 1
    assert len(resolved) == 5 * 3 + 1 and set(resolved.values()) == {1}, resolved  # each claim, and /dev/null


def test_more_loop_values_loops_and_redirects_read_the_board_no_more_often(tmp_path, monkeypatch):
    _seat(OTHER, [tmp_path / "elsewhere"])
    read, counts = _asked(monkeypatch, board, "sessions"), {}
    for values, loops, redirects in ((1, 1, 1), (3, 1, 1), (12, 1, 1), (12, 1, 4), (5, 2, 1), (5, 2, 4), (40, 1, 4)):
        body = "; ".join([f"wc -l ROOT/{'-'.join(f'$n{k}' for k in range(loops))}.txt 2>/dev/null"] * redirects)
        for k in range(loops):
            body = f"for n{k} in {' '.join(map(str, range(values)))}; do {body}; done"
        read.clear()
        assert _judge(body, tmp_path) is None, body
        counts[values, loops, redirects] = sum(read.values())
    assert set(counts.values()) == {1}, counts


def test_a_line_with_no_loop_that_writes_several_files_reads_the_board_once(tmp_path, monkeypatch):
    """The board was read again for each file a line writes, so on the same evening a line that made two folders, copied two
    files and moved a third was held as well: 11 readings of the board."""
    for name in ("web", "api"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "notes.md").write_text("notes\n")
    _seat(OTHER, [tmp_path / "elsewhere"])
    read = _asked(monkeypatch, board, "sessions")
    assert _judge("mkdir -p ROOT/kept/web ROOT/kept/api; cp ROOT/web/notes.md ROOT/kept/web/ && cp ROOT/api/notes.md ROOT/kept/api/; "
                  "mv ROOT/web/draft.md ROOT/kept/draft.md; git -C ROOT/web status --short", tmp_path) is None
    assert sum(read.values()) == 1


def test_a_line_that_writes_nothing_reads_no_board(tmp_path, monkeypatch):
    read = _asked(monkeypatch, board, "sessions")
    assert _judge("ls -la && git status", tmp_path) is None
    assert _judge("for d in web api docs; do ls -la ROOT/$d && git -C ROOT/$d status; done", tmp_path) is None
    assert not read


def test_a_program_a_git_alias_names_is_judged_on_the_lines_own_reading_of_the_board(tmp_path, monkeypatch):
    """The guard judges a program git's configuration names as a call of its own, inside the line's."""
    held = tmp_path / "figures.txt"
    _seat(OTHER, [held], project="reports", goal="the quarter's figures")
    read = _asked(monkeypatch, board, "sessions")
    assert _judge("git -c alias.stamp='!date > /dev/null' stamp 2>/dev/null", tmp_path) is None
    assert sum(read.values()) == 1
    said = _judge(f"git -c alias.stamp='!date > {held}' stamp 2>/dev/null", tmp_path)
    assert said and "in alias.stamp" in said and f"{os.path.realpath(held)} is claimed by session {OTHER}" in said, said


@both_lines
def test_the_codes_that_wait_and_a_files_hooks_folder_are_read_once_a_line(tmp_path, monkeypatch, line):
    listed, looked = _asked(monkeypatch, approvals, "pending"), _asked(monkeypatch, guards, "_hook_folder")
    assert _judge(line, tmp_path) is None
    assert sum(listed.values()) == 1
    assert looked == {"/dev/null": 1}


def test_a_loop_with_a_test_in_it_lists_the_folder_it_runs_in_once(tmp_path, monkeypatch):
    """`[`, the test command, is spelled as a file pattern is, so the guard looks for a file it names in the folder the
    line runs in: 114 times for the line over checkouts it held, which takes 2.6 seconds in a folder of 60,000 files."""
    listed = _asked(monkeypatch, os, "listdir")
    assert _judge(CHECKOUTS, tmp_path) is None
    assert listed[str(tmp_path)] == 1


@both_lines
def test_each_text_is_split_into_words_once(tmp_path, monkeypatch, line):
    """Splitting a text ends with the bodies of its heredocs (`_bodies`), so that is counted. A text is split a second time
    only for the file patterns in it."""
    split = _asked(monkeypatch, guards, "_bodies")
    assert _judge(line, tmp_path) is None
    assert max(split.values()) <= 2, split.most_common(3)


def test_a_line_nested_deep_in_arithmetic_is_still_read(tmp_path):
    """What is kept of a text stands outside its splitting, which meets itself once for each level: kept between the levels,
    it would take four times as much of Python's stack, and a line 250 deep would be held as past the limit."""
    assert _judge("echo " + "$((" * 400 + "1" + "))" * 400, tmp_path) is None


def test_a_line_read_outside_a_judged_call_leaves_nothing_behind(tmp_path):
    """The session archive reads each shell line of a transcript with the guard's readers, in one process."""
    assert _judge("date > ROOT/a.txt", tmp_path) is None
    kept = dict(guards._CALL["once"])
    for n in range(3):
        assert guards._shell_writes(f"[ -d notes ] && date > {n}.txt", str(tmp_path)) == [str(tmp_path / f"{n}.txt")]
    assert guards._CALL["once"] == kept


def test_a_process_that_judged_no_call_reads_what_a_shell_line_writes(tmp_path):
    """The hourly copy of the transcripts judges nothing, and tags each session with the projects its lines wrote into."""
    lines = ["date > a.txt", "cp a.txt b.txt", "for n in 1 2; do date > $n.txt; done", "rm -rf old/*", "sed -i '' s/a/b/ a.txt"]
    read = ("import json, sys; sys.path.insert(0, sys.argv[1])\nfrom synthesis import guards\n"
            "print(json.dumps([guards._shell_writes(line, sys.argv[2], []) for line in json.loads(sys.argv[3])]))")
    done = subprocess.run([sys.executable, "-B", "-c", read, os.path.dirname(os.path.dirname(guards.__file__)), str(tmp_path), json.dumps(lines)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [guards._shell_writes(line, str(tmp_path), []) for line in lines]
    assert [os.path.basename(p) for p in json.loads(done.stdout)[0]] == ["a.txt"] and all(json.loads(done.stdout))


def test_a_claimed_file_that_one_combination_of_loop_values_writes_is_refused_by_name(tmp_path):
    held = tmp_path / "reports" / "3-b.txt"
    _seat(OTHER, [held], project="reports", goal="the quarter's figures")
    line = "for n in 1 2 3 4; do for part in a b c; do date 2>/dev/null > ROOT/reports/$n-$part.txt; done; done"
    assert _judge(line, tmp_path) == (
        f"Refused: {os.path.realpath(held)} is claimed by session {OTHER} (project reports: the quarter's figures). Ask it on the "
        "board (`synthesis msg`) or wait for its release.")
    assert _judge(line.replace("1 2 3 4", "1 2 4"), tmp_path) is None  # no value left that writes it


def test_the_first_claimed_file_the_line_writes_is_the_one_named(tmp_path):
    _seat("S-b", [tmp_path / "b.txt"])
    _seat("S-c", [tmp_path / "c.txt"])
    for order, first in (("a c b c", "c"), ("a b c b", "b")):
        said = _judge(f"for n in {order}; do date > ROOT/$n.txt; done", tmp_path)
        assert said and f"{os.path.realpath(tmp_path / first)}.txt is claimed by session S-{first} " in said, said


def test_a_loop_into_the_sessions_own_claim_or_a_stale_one_passes(tmp_path):
    _seat(ME, [tmp_path / "a.txt"])
    _seat("S-gone", [tmp_path / "b.txt"], quiet=board.STALE_SECONDS + 60)
    line = "for n in a b; do date > ROOT/$n.txt; done"
    assert _judge(line, tmp_path) is None
    assert f"claimed by session {ME} " in _judge(line, tmp_path, session=OTHER)


def test_a_claim_made_or_released_since_the_last_line_is_seen_by_the_next(tmp_path):
    line = "for n in a b; do date > ROOT/$n.txt; done"
    assert _judge(line, tmp_path) is None
    _seat(OTHER, [tmp_path / "b.txt"])
    assert f"claimed by session {OTHER} " in (_judge(line, tmp_path) or "")
    _seat(OTHER)
    assert _judge(line, tmp_path) is None


def test_a_code_filed_since_the_last_line_is_known_to_the_next(tmp_path):
    line = "for n in 1 2 3; do echo $n CODE; done"
    assert _judge(line, tmp_path) is None
    code = approvals.request("protected-read", {"command": "an invented call"}, "an invented call")
    assert "carries a pending approval code" in (_judge(line.replace("CODE", code), tmp_path) or "")


@both_lines
def test_a_line_with_loops_is_judged_well_inside_the_hooks_four_seconds_beside_a_full_board(tmp_path, pace, line):
    """A generous bound beside the counts: the two lines took 2.3 and 2.6 seconds here before A98, and a tenth of one since."""
    for n in range(40):
        _seat(f"S-{n}", [tmp_path / f"area-{n}" / f"note-{k}.md" for k in range(20)])

    def once() -> float:
        began = time.perf_counter()
        assert _judge(line, tmp_path) is None
        return time.perf_counter() - began
    assert min(once() for _ in range(3)) < 1.5 * pace
