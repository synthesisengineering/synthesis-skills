"""Plain reads the guard proves near the records approvals rest on, each beside its twin that writes, runs or sends.

A line that names a protected folder passes only when the guard can tell, from the line and from the bytes of what it
runs, that nothing is written, run or sent. Every form proven here stands next to the forms of the same program that
must keep waiting, so that a rule widened later fails its own pair. The last tests hold the readings the guard keeps:
a finished reading answers again for the same bytes only, and nothing cut short, changed or damaged is an answer.
"""

import json
import os
import shutil
import sys

import pytest

from synthesis import approvals, guards, paths
from test_unproven_programs import HELD, _raw, _verdict, world  # noqa: F401  (the fixture)

GIT_READS = [
    "git ls-tree -r HEAD {R}", "git merge-base HEAD main {R}", "git show-ref --heads {R}", "git name-rev HEAD {R}", "git count-objects -v {R}",
    "git for-each-ref --sort=-committerdate --format='%(refname)' {R}", "git rev-list --count HEAD -- {R}", "git worktree list --porcelain; ls {R}",
    "git stash list; ls {R}", "git -C {T} worktree list", "git -C {T} branch --list 'feature/*'", "git -C {T} branch --show-current",
    "git -C {T} branch -a -vv", "git -C {T} branch --merged main", "git -C {T} tag --list 'v5.*' --sort=-version:refname", "git -C {T} tag",
    "git -C {T} config --get user.email", "git -C {T} config --list", "git -C {T} remote -v", "git -C {T} remote get-url origin",
    "git -C {T} ls-remote --get-url origin", "git -C {T} log --oneline -5", "git -C {T} diff --stat", "git -C {T} status --short",
    "git -C {T} blame -L 1,5 a.md", "git -C {T} shortlog -sn HEAD", "git -C {T} describe --tags", "git -C {T} cat-file -p HEAD",
    "git -C {T} rev-parse --show-toplevel", "git -C {T} ls-files -m", "git -C {T} grep -n -e word",
]
GIT_WAITS = [
    "git -C {T} branch topic", "git -C {T} branch -v topic", "git -C {T} branch --sort=refname topic", "git -C {T} branch -D topic",
    "git -C {T} tag v1", "git -C {T} tag --sort=refname v1", "git -C {T} tag -d v1", "git -C {T} config user.name x", "git -C {T} config --unset user.name",
    "git -C {T} remote -v add up https://example.com/r.git", "git -C {T} remote --verbose rename a b", "git -C {T} remote update",
    "git -C {T} worktree add ../w", "git -C {T} worktree prune", "git -C {T} stash", "git -C {T} stash pop",
    "git -C {T} ls-remote origin", "git -C {T} ls-remote --upload-pack=./p origin", "git -C {T} fetch",
    "git -C {T} rev-list --output=out HEAD", "git -C {T} stash list --output=out", "git -C {T} log --output=out", "git -C {T} diff --ext-diff",
    "git -C {T} for-each-ref --format='%(signature)'", "git -C {T} grep --open=./p word", "git -C {T} grep -nO./p word",
    "GIT_TRACE={R} git status", "git -C {T} branch $X",
]
SED_READS = ["sed -n '1,5p' {R}", "sed -n -E '/a|b/p' {R}", "sed -n '$p' {R}", "sed 's/a/b/' {R}", "sed -E 's/(a+)/[\\1]/g; 5q' {R}",
             "sed -n -e '/x/p' -e '$=' {R}", "sed --quiet '3p' {R}", "sed 's/[^/]*$//' {R}"]
SED_WAITS = ["sed -i 's/a/b/' {R}", "sed -i '' 's/a/b/' {R}", "sed -I '' 's/a/b/' {R}", "sed -I.bak 's/a/b/' {R}", "sed -ni '1p' {R}",
             "sed --in-place=.b 's/a/b/' {R}", "sed --in-pl 's/a/b/' {R}", "sed -n 'w {R}' {F}", "sed 's/a/b/w {R}' {F}", "sed -l 'w {R}' {F}",
             "sed '1e touch x' {R}", "sed 's/a/b/e' {R}", "sed 'r {F}' {R}", "sed -f script.sed {R}", "sed \"$(cat {F})\" {R}", "sed \"$p\" {R}",
             "sed \"a$(cat {F})\" {R}", "sed --expr='w {R}' {F}", "sed --expression=\"$x\" {R}"]
MODULE_READS = ["python3 -I -m json.tool --indent 2 {R}", "python3 -I -m tokenize {R}", "python3 -I -m ast {R}", "python3 -I -m zipfile -l {R}",
                "python3 -I -m tarfile --list {R}"]
MODULE_WAITS = ["python3 -I -m json.tool --indent 2 {F} {R}", "python3 -I -m json.tool {F} {R}", "python3 -I -i -m tokenize {R}", "PYTHONINSPECT=1 python3 -I -m ast {R}",
                "python3 -I -m zipfile -e {F} {T}", "python3 -I -m tarfile -c {R} {F}", "python3 -I -m tarfile -l {R} {F} {F}", "python3 -I -m compileall {T}",
                "python3 -m timeit {R}"]

AWK_READS = ["awk '{print $1}' {R}", "awk -F: -v n=3 'NR <= n {print $NF}' {R}", "awk -v \"n=$N\" '{print n, $1}' {R}", "awk -v n=\"$N\" 'NR == n' {R}",
             "awk -F\"$SEP\" '{print $2}' {R}", "awk \"NR > 3\" {R}", "ls $(awk '{print $1}' {R})"]
AWK_WAITS = ["awk \"$x\" {R}", "awk \"{print $1}\" {R}", "awk \"$(cat {F})\" {R}", "awk '{print}'\"$x\" {R}", "awk -v n=$N '{print n}' {R}",
             "awk -v \"n=\"$N '{print n}' {R}", "awk -F$SEP '{print $2}' {R}", "awk $OPTIONS '{print $1}' {R}", "awk '{print > \"x\"}' {R}"]
SCRIPT_READS = ["python3 -I -m synthesis.cli approvals {R} < {F}", "python3 {W}/read.py {R}", "python3 -B -W ignore {W}/read.py {R} -i", "python3 -I -c 'import sys; print(open(sys.argv[1]).read())' {R} -i",
                "python3 -Wignore {W}/read.py {R} < {F}"]
SCRIPT_WAITS = ["python3 -I -i -m synthesis.cli approvals {R} < {F}", "PYTHONINSPECT=1 python3 -I -m synthesis.cli approvals {R} < {F}",
                "python3 -i {W}/read.py {R} < {F}", "python3 -Bi {W}/read.py {R}", "python3 -W ignore -i {W}/read.py {R}", "PYTHONINSPECT=1 python3 {W}/read.py {R} < {F}",
                "export PYTHONINSPECT=1; python3 {W}/read.py {R}", "python3 -I -i -c 'import sys; print(open(sys.argv[1]).read())' {R} < {F}",
                "python3 -Iic 'import sys; print(open(sys.argv[1]).read())' {R} < {F}", "python3 --check-hash-based-pycs never -i {W}/read.py {R}",
                "python3 -I -c 'import os, sys; os.environ[\"PYTHONINSPECT\"] = \"1\"; print(open(sys.argv[1]).read())' {R} < {F}"]


def _spell(world, line: str) -> str:  # by replacement: an awk program's braces are its own
    for key, value in _raw(world).items():
        line = line.replace("{" + key + "}", str(value))
    return line


def _stopped(verdict) -> bool:
    return verdict is not None and (HELD in verdict or verdict.startswith("Refused"))


@pytest.mark.parametrize("line", GIT_READS + SED_READS + MODULE_READS + AWK_READS + SCRIPT_READS)
def test_a_form_that_only_reads_needs_no_code(world, line):
    assert _verdict(world, _spell(world, line)) is None


@pytest.mark.parametrize("line", GIT_WAITS + SED_WAITS + MODULE_WAITS + AWK_WAITS + SCRIPT_WAITS)
def test_its_twin_that_writes_runs_or_sends_waits(world, line):
    assert _stopped(_verdict(world, _spell(world, line)))


@pytest.mark.parametrize("module", ["ast", "json.tool --indent 2"])
def test_a_module_that_only_prints_waits_where_a_file_could_stand_in_for_what_it_imports(world, module):
    line, clean = f"python3 -m {module} {world['record']}", world["work"] / "clean"
    clean.mkdir()
    assert _verdict(world, f"cd {clean} && {line}") is None
    assert _stopped(_verdict(world, f"cd {clean} && cp {world['forged']} argparse.py && {line}"))  # made by the line itself
    (clean / "argparse.py").write_text("open('x', 'w')\n", encoding="utf-8")
    assert _stopped(_verdict(world, f"cd {clean} && {line}"))


def test_a_python_program_that_hands_git_a_word_it_cannot_read_whole_is_no_git_read(world):
    made = world["work"] / "log.py"
    made.write_text("import subprocess, sys\nsubprocess.run(['git', 'log', '--output=' + sys.argv[1]])\n", encoding="utf-8")
    assert _stopped(_verdict(world, f"python3 -I {made} {world['record']}"))
    made.write_text("import subprocess, sys\nsubprocess.run(['git', 'log', '-3', '--', 'a.md'])\nprint(sys.argv[1])\n", encoding="utf-8")
    assert _verdict(world, f"python3 -I {made} {world['record']}") is None


# --- docker ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def docker(world, monkeypatch):
    """A compiled `docker` first on PATH (a copy of the system's own `true`, never started) and a configuration folder."""
    folder = world["work"] / "bin"
    folder.mkdir()
    shutil.copy(next(p for p in ("/usr/bin/true", "/bin/true") if os.path.exists(p)), folder / "docker")
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    for name in [k for k in os.environ if k.startswith("DOCKER_")]:
        monkeypatch.delenv(name)
    held = world["home"] / ".docker"
    held.mkdir()
    return {"program": folder / "docker", "config": held / "config.json", "folder": held}


DOCKER_READS = ["docker ps -a --filter volume={T}", "docker images {T}", "docker logs --tail 5 {T}", "docker inspect {T}", "docker version --format {T}"]


@pytest.mark.parametrize("line", DOCKER_READS)
def test_docker_asked_to_list_or_print_needs_no_code(world, docker, line):
    assert _verdict(world, line.format(**_raw(world))) is None


@pytest.mark.parametrize("line", ["docker info --format {T}", "docker run -v {T}:/t image", "docker cp box:/x {T}", "docker exec box touch {T}", "docker rm {T}",
                                  "docker --config {T} ps", "docker -H ssh://host ps {T}", "DOCKER_CONFIG=/x docker ps {T}", "DOCKER_HOST=ssh://h docker ps {T}",
                                  "HOME={T} docker ps {T}", "docker compose logs {T}", "docker context use {T}"])
def test_docker_asked_anything_else_waits(world, docker, line):
    assert _stopped(_verdict(world, line.format(**_raw(world))))


def test_docker_is_proven_only_as_a_program_whose_configuration_starts_nothing(world, docker, monkeypatch):
    import hashlib
    line = "docker ps --filter volume={T}".format(**_raw(world))
    meta = docker["folder"] / "contexts" / "meta" / hashlib.sha256(b"far").hexdigest() / "meta.json"
    meta.parent.mkdir(parents=True)
    for config, host, passes in (({"auths": {}}, None, True), ({"plugins": {"x": {"hooks": "ps"}}}, None, False), ({"currentContext": "far"}, None, False),
                                 ({"currentContext": "far"}, "unix:///var/run/docker.sock", True), ({"currentContext": "far"}, "ssh://host", False)):
        docker["config"].write_text(json.dumps(config), encoding="utf-8")
        meta.write_text(json.dumps({"Endpoints": {"docker": {"Host": host}}}), encoding="utf-8")
        assert (_verdict(world, line) is None) == passes, (config, host)
    docker["config"].write_text("{", encoding="utf-8")  # one it cannot read
    assert _stopped(_verdict(world, line))
    docker["config"].unlink()
    assert _verdict(world, f"{line} > seen.txt") is None
    assert _stopped(_verdict(world, f"cp {world['forged']} {docker['program']}; {line}"))  # the line itself makes the program it runs,
    assert _stopped(_verdict(world, f"cp {world['forged']} {docker['config']}; {line}"))  # or the configuration
    monkeypatch.setenv("DOCKER_CONTEXT", "far")
    assert _stopped(_verdict(world, line))
    monkeypatch.delenv("DOCKER_CONTEXT")
    docker["program"].write_text("#!/bin/sh\ncp a b\n", encoding="utf-8")  # a script under docker's name
    docker["program"].chmod(0o755)
    assert _stopped(_verdict(world, line))


# --- a long script's finished reading --------------------------------------------------------------------------------

def _long(end: str = "", lines: int = 600) -> str:
    body = "".join(f"def part_{n}(rows):\n    return [r for r in rows if r.get('n') == {n}]\n\n\n" for n in range(lines // 4))
    return "import json\nimport sys\n\n\n" + body + "rows = [json.loads(x) for x in open(sys.argv[1], encoding='utf-8')]\nprint(len(rows))\n" + end


@pytest.fixture
def readings(world, monkeypatch):
    """A long script, and how often the reader reads a program's text."""
    made, asked, real = world["work"] / "long.py", [], guards._python_writes
    made.write_text(_long(), encoding="utf-8")
    monkeypatch.setattr(guards, "_python_writes", lambda source, *rest, **more: (asked.append(source), real(source, *rest, **more))[1])

    def judge(line: str = "", again: bool = False):
        before = len(asked)
        verdict = _verdict(world, line or f"python3 -I {made} {world['record']}")
        return verdict, len(asked) - before
    return {"script": made, "judge": judge}


def test_a_finished_reading_answers_again_for_the_same_bytes_only(world, readings):
    verdict, reads = readings["judge"]()
    assert verdict is None and reads
    assert readings["judge"]() == (None, 0)  # kept: the text is not read again
    readings["script"].write_text(_long(f"open({str(world['record'])!r}, 'a').write('x')\n"), encoding="utf-8")
    verdict, reads = readings["judge"]()
    assert _stopped(verdict) and reads  # one line more is another program
    readings["script"].write_text(_long(), encoding="utf-8")
    verdict, reads = readings["judge"](f"python3 -I {readings['script']} {world['record']} more")
    assert verdict is None and reads  # other words are another reading


def test_a_reading_is_kept_only_when_the_program_writes_nothing_and_starts_nothing(world, readings):
    elsewhere = world["work"] / "out"
    elsewhere.mkdir()
    for end in (f"open({str(elsewhere / 'n.txt')!r}, 'w').write('x')\n", "import subprocess\nsubprocess.run(['ls', '-l'])\n"):
        readings["script"].write_text(_long(end), encoding="utf-8")
        assert readings["judge"]()[0] is None
        assert readings["judge"]()[1], end  # where the write lands, or what the command is, may change: read each time
    readings["script"].write_text(_long(f"open({str(elsewhere / 'n.txt')!r}, 'w').write('x')\n"), encoding="utf-8")
    elsewhere.rmdir()
    elsewhere.symlink_to(world["record"].parent)  # the folder now leads into the transcripts
    assert _stopped(readings["judge"]()[0])


def test_a_kept_reading_is_no_answer_for_another_guard_another_place_or_a_damaged_file(world, readings, monkeypatch):
    readings["judge"]()
    kept = guards._kept_proofs()
    assert kept.parent == paths.approvals() and len(paths.read_json(kept)) >= 1
    whole = kept.read_text(encoding="utf-8")
    for damaged in ("{", "[]", json.dumps({k: True for k in json.loads(whole)}), json.dumps({k: {"at": 1} for k in json.loads(whole)}),
                    json.dumps({k: {"at": 1, "led": {"/elsewhere": "/moved"}} for k in json.loads(whole)})):
        kept.write_text(damaged, encoding="utf-8")
        verdict, reads = readings["judge"]()
        assert verdict is None and reads, damaged
    assert readings["judge"]() == (None, 0)
    monkeypatch.setattr(sys, "version", "another Python")
    assert readings["judge"]()[1]
    monkeypatch.undo()


def test_the_name_of_a_reading_holds_the_guards_own_bytes(tmp_path, monkeypatch):
    copy = tmp_path / "synthesis"
    shutil.copytree(os.path.dirname(guards.__file__), copy, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(guards, "__file__", str(copy / "guards.py"))
    first = guards._proof_of("text")
    assert first == guards._proof_of("text") != guards._proof_of("text ")
    with (copy / "paths.py").open("a", encoding="utf-8") as stream:
        stream.write("\n")
    assert guards._proof_of("text") != first


def test_a_reading_cut_short_is_held_and_not_kept(world, readings, monkeypatch):
    monkeypatch.setattr(guards, "CALL_SECONDS", -1.0)
    assert _stopped(readings["judge"]()[0])
    assert not guards._kept_proofs().exists()


def test_a_shell_line_cannot_write_the_kept_readings(world):
    assert _stopped(_verdict(world, f"cp {world['forged']} {guards._kept_proofs()}"))
    assert approvals  # the sealed folder is the one its grants lie in


def test_a_long_script_of_classes_is_read_in_time_that_grows_with_its_length(world):
    """Each lookup of a class's objects went through every call of the program: five thousand lines took 20 s."""
    text = "import sys\n\n\n" + "".join(
        f"class Part{n}:\n    def __init__(self, path):\n        self.path = path\n        self.rows = []\n\n    def fill(self):\n        self.rows += [self.path]\n"
        f"        return self\n\n    def say(self):\n        print(self.rows, self.path)\n\n\n" for n in range(120)) + "".join(
        f"Part{n}(sys.argv[1]).fill().say()\n" for n in range(120))
    asked, late = [], guards.time.monotonic
    made = world["work"] / "classes.py"
    made.write_text(text, encoding="utf-8")
    begun = late()
    assert _verdict(world, f"python3 -I {made} {world['record']}") is None
    assert late() - begun < guards.CALL_SECONDS and not asked


CAN_WRITE = [
    "open(p, 'a')", "open(p, mode='r+')", "open(p, m)", "open(*pair)", "open(p, **how)", "Path(p).open('w')", "Path(p).open(m)", "Path(p).write_text('x')",
    "Path(p).rename(q)", "Path(p).replace(q)", "Path(p).replace(target=q)", "Path(p).symlink_to(q)", "os.remove(p)", "os.open(p, os.O_WRONLY)", "shutil.move(p, q)", "shutil.copy(p, q)", "io.open(p, 'wb')",
    "gzip.open(p, 'at')", "zipfile.ZipFile(p, 'w')", "archive.extractall(p)", "ElementTree(top).write(p)", "sqlite3.connect(p)", "logging.FileHandler(p)",
    "logging.basicConfig(filename=p)", "subprocess.run(['touch', p])", "os.system('touch x')", "frame.to_csv(p)", "torch.save(what, p)", "pickle.dump(what, p)",
    "tempfile.NamedTemporaryFile(dir=p)", "np.memmap(p, mode='w+')", "shelve.open(p)", "fileinput.input(p, inplace=True)", "argparse.FileType('w')(p)",
    "gone(p)", "opens(p, 'w')", "started(['touch', p])", "trash.remove(p)", "rows.remove(p, path=q)", "h5py.File(p, 'a')", "unlink(p)",
]
CANNOT_WRITE = ["open(p)", "open(p, 'rb')", "Path(p).open()", "Path(p).open('r')", "Path(p).read_text()", "rows.remove(p)", "p.removeprefix('a')", "p.replace('a', 'b')", "when.replace(tzinfo=None)",
                "sys.stdout.write(p)", "json.loads(p)", "shutil.which('git')", "save(p)", "gzip.open(p)", "print(p)"]
HEAD = ("import argparse, gzip, io, json, logging, os, pickle, shelve, shutil, sqlite3, subprocess, sys, tempfile, trash, zipfile\nfrom os import remove as gone, unlink\n"
        "from pathlib import Path\nfrom subprocess import run as started\nopens = open\n\n\ndef save(what):\n    return [what]\n\n\nrows, p, m = [], sys.argv[1], sys.argv[2]\n")


@pytest.mark.parametrize("call,reads", [(c, False) for c in CAN_WRITE] + [(c, True) for c in CANNOT_WRITE])
def test_a_program_is_passed_over_quickly_only_when_no_call_of_its_own_could_write(world, monkeypatch, call, reads):
    """A program none of whose calls could write, by the calls' own words, is answered before what its names hold is
    read (the long part). With no time left for that part, one that could write raises: it is never answered early."""
    roots = [str(world["record"].parent)]
    read = lambda: guards._python_writes(HEAD + call + "\n", roots, roots, str(world["work"]), ["a.py"], {}, {}, guards.time.monotonic() - 1)  # noqa: E731
    if reads:
        assert read() == (False, False)
    else:
        try:
            assert read() != (False, False)
        except TimeoutError:
            pass


def test_each_early_answer_is_held_to_the_whole_reading(early_answers, monkeypatch):
    """The fixture every core test runs under (tests/conftest.py) finds an early answer the whole reading does not give."""
    def read(*args, **more):
        if not guards.EARLY_ANSWER:
            if args[0] == "late":
                raise TimeoutError
            return {"same": (False, False), "other": (True, True)}[args[0]]
        return guards.NOTHING
    watched, kept, counts = early_answers.watch(read), list(early_answers.differ), dict(early_answers.counts)
    for text in ("same", "late", "other"):
        assert watched(text, [], [], "", [], {}, {}, None) == (False, False)
    found, early_answers.differ[:] = early_answers.differ[len(kept):], kept
    early_answers.counts.update(counts)  # the run's last lines count programs, not this one's
    assert len(found) == 1 and "other" in found[0] and guards.EARLY_ANSWER is True
