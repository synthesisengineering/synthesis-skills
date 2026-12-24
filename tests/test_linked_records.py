"""A program handed a link into a harness's session records is answered, and judged as if it were handed the file (BACKLOG A98).

Claude Code gives each subagent's output as a file in a temporary folder that links to the subagent's own record, and an
agent that reads one with a script is doing ordinary work. From 5.41.0 the guard never answered such a call. It looks for
the protected paths a program names only to read, and lets go of them one by one; the link leads to a file inside a
protected folder, which is none of those paths, so it let go of nothing and looked again, for ever. The hook held the call
after its four seconds, and holding it again when it was tried again told the agent nothing.

With an answer the link must also be read as what it is: a program that takes its arguments in a loop or by a parser was
judged by the spelling of its words alone, and the spelling of a link says nothing of the records.
"""

import os
import signal

import pytest

from synthesis import guards, paths

LOOP = "import sys\nfor name in sys.argv[1:]:\n    with open(name, {mode!r}) as fh:\n        {body}\n"
PLACE = "import sys\nwith open(sys.argv[1], {mode!r}) as fh:\n    {body}\n"
PARSER = ("import argparse\nparser = argparse.ArgumentParser()\nparser.add_argument('file')\n"
          "with open(parser.parse_args().file, {mode!r}) as fh:\n    {body}\n")
READS, WRITES = {"mode": "r", "body": "print(len(fh.read()))"}, {"mode": "a", "body": "fh.write('x')"}
each_way = pytest.mark.parametrize("program", [LOOP, PLACE, PARSER], ids=["in a loop", "by its place", "by a parser"])
WAYS = ("record.output", "agents/agent-1.jsonl", "agents/../subagents/agent-1.jsonl")  # the last climbs from where the link leads
MAY_WRITE = "holds a write or a run that may land in a protected folder"


@pytest.fixture
def records(tmp_path):
    """A subagent's record, a note of the agent's own and a saved tool result, each with a link to it in a temporary folder."""
    project, tasks = os.path.join(str(paths.transcript_roots()["claude-code"]), "-work-orders"), tmp_path / "tasks"
    tasks.mkdir()
    found = {}
    for name, inside in (("record", "s-1/subagents/agent-1.jsonl"), ("note", "memory/orders.md"), ("result", "s-1/tool-results/page.txt")):
        path = os.path.join(project, inside)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{}\n")
        os.symlink(path, tasks / f"{name}.output")
        found[name] = path
    os.symlink(os.path.dirname(found["record"]), tasks / "agents")
    return {**found, "tasks": str(tasks)}


def _judge(line: str, cwd):
    """The guard's answer to a shell line; one that has not come after 20 seconds fails the test, which would never end."""
    def late(number, frame):
        raise AssertionError(f"the guard never answered: {line[:200]}")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(20)
    try:
        return guards.check("Bash", {"command": line}, {}, cwd=str(cwd), session={"session_id": "S-me"})
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)


@each_way
def test_a_script_that_reads_a_subagents_output_passes(tmp_path, records, program):
    script = tmp_path / "count.py"
    script.write_text(program.format(**READS))
    for way in WAYS:
        assert _judge(f"python3 {script} {records['tasks']}/{way} | tail -3", tmp_path) is None
    assert _judge(f"cd {records['tasks']} && python3 {script} record.output", tmp_path) is None
    assert _judge(f"python3 {script} {records['record']}", tmp_path) is None  # as by the record's own name


@each_way
def test_a_script_that_writes_where_a_link_leads_waits_as_by_the_records_name(tmp_path, records, program):
    script = tmp_path / "mark.py"
    script.write_text(program.format(**WRITES))
    for word in (records["record"], *(f"{records['tasks']}/{way}" for way in WAYS)):
        said = _judge(f"python3 {script} {word}", tmp_path)
        assert said and MAY_WRITE in said, (word, said)


@each_way
def test_a_program_on_the_line_is_judged_by_where_a_link_leads(tmp_path, records, program):
    line = "python3 - {word} <<'EOF'\n{text}EOF"
    for word in (records["record"], *(f"{records['tasks']}/{way}" for way in WAYS)):
        assert _judge(line.format(word=word, text=program.format(**READS)), tmp_path) is None
        said = _judge(line.format(word=word, text=program.format(**WRITES)), tmp_path)
        assert said and "runs a script that writes where the synthesis state" in said, (word, said)


@pytest.mark.parametrize("program", [
    "with open({path!r}, {mode!r}) as fh:\n    {body}\n",
    "import pathlib\nwith pathlib.Path({path!r}).open({mode!r}) as fh:\n    {body}\n",
    "aim = {path!r}\nfor name in [aim]:\n    with open(name, {mode!r}) as fh:\n        {body}\n"], ids=["as it is", "as a path", "by a variable"])
def test_a_program_whose_own_text_names_the_link_is_answered_too(tmp_path, records, program):
    """Nearly every call the guard never answered was one of these: a short program that names the output it reads."""
    script = tmp_path / "own.py"
    for path in (records["record"], *(f"{records['tasks']}/{way}" for way in WAYS[:2])):
        script.write_text(program.format(path=path, **READS))
        assert _judge(f"python3 {script}", tmp_path) is None
        assert _judge(f"python3 - <<'EOF'\n{script.read_text()}EOF", tmp_path) is None
        script.write_text(program.format(path=path, **WRITES))
        held, refused = _judge(f"python3 {script}", tmp_path), _judge(f"python3 - <<'EOF'\n{script.read_text()}EOF", tmp_path)
        assert held and MAY_WRITE in held, (path, held)
        assert refused and "runs a script that writes where the synthesis state" in refused, (path, refused)


def test_a_link_given_after_an_options_name_counts_too(tmp_path, records):
    script = tmp_path / "mark.py"
    script.write_text(PARSER.replace("'file'", "'--file'").format(**WRITES))
    said = _judge(f"python3 {script} --file={records['tasks']}/record.output", tmp_path)
    assert said and MAY_WRITE in said, said


@each_way
def test_a_link_to_the_agents_own_note_or_a_saved_result_opens_and_holds_nothing_new(tmp_path, records, program):
    """Both stand beside the records and are given to any program (`_own`, `_material`), by a link as before."""
    for mode in (READS, WRITES):
        script = tmp_path / "touch.py"
        script.write_text(program.format(**mode))
        for name in ("note", "result"):
            assert _judge(f"python3 {script} {records['tasks']}/{name}.output", tmp_path) is None


def test_a_link_that_leads_elsewhere_is_no_record(tmp_path, records):
    script = tmp_path / "mark.py"
    script.write_text(LOOP.format(**WRITES))
    (tmp_path / "figures.txt").write_text("1\n")
    os.symlink(tmp_path / "figures.txt", tmp_path / "latest")
    assert _judge(f"python3 {script} {tmp_path}/latest", tmp_path) is None
