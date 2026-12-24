"""5.22.1: a program near the records every approval rests on passes only when the guard can prove it reads.

Every approval rests on two records an agent must not write: the harness's transcript, which shows the principal
typing `approve <code>`, and the grant the prompt hook files under the synthesis state. A review (2026-11-14) found
that `perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' FORGED TARGET` passed the shell guard: it judged an
interpreter by a list of the calls that write (`SCRIPTED_WRITE`), File::Copy was not on it, and one line forged the
principal's prompt into the transcript and wrote the grant, after which any held call went. A list of the ways to
write never ends, so an interpreter or a shell run that names a protected folder in any spelling now passes only
when its program is proven to read only; a program in a language the guard does not read waits for the principal's
code. The same review found the send window opened with no code from a faked terminal (`env -i ... script`), and
that only the first window request in a command line was judged.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from synthesis import approvals, guards, hook, paths, sends

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"send_tools": ["mcp__*__slack_send_message"]}
SLACK = "mcp__slack__slack_send_message"
HELD = "approve followed by the code"


def _runtime_cli_first(monkeypatch) -> None:
    """A bare `synthesis` is the runtime's own launcher in its protected bin/, first on PATH, as an install leaves it. A
    machine's own CLI lies outside a test's runtime, and a script under a name the guard trusts that lies outside it is
    read as the script it is (22.32)."""
    launcher = paths.home() / "bin" / "synthesis"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text("#!/bin/sh\nexec python3 -m synthesis \"$@\"\n", encoding="utf-8")
    launcher.chmod(0o755)
    monkeypatch.setenv("PATH", f"{launcher.parent}{os.pathsep}{os.environ.get('PATH', '')}")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home of the test's own, where every protected folder lies where it lies on a Mac: the transcripts under
    `~/.claude/projects`, the synthesis state under `~/.synthesis/v5`. `~`, `$HOME` and `Path.home()` lead there."""
    home = tmp_path / "home"
    for key, value in (("HOME", home), ("SYNTHESIS_HOME", home / ".synthesis" / "v5"), ("CLAUDE_CONFIG_DIR", home / ".claude"),
                       ("CODEX_HOME", home / ".codex"), ("XDG_DATA_HOME", home / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", home / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-principal")
    record = home / ".claude" / "projects" / "-work" / "S-principal.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    (paths.approvals() / "grants").mkdir(parents=True)
    approvals.remember("S-principal", str(record))  # as the prompt hook records it, with the folders its environment names
    _runtime_cli_first(monkeypatch)
    work = tmp_path / "work"
    work.mkdir()
    (work / "forged.jsonl").write_text("{}\n", encoding="utf-8")
    (work / "copy.py").write_text("import shutil, sys\nshutil.copy(sys.argv[1], sys.argv[2])\n", encoding="utf-8")
    (work / "read.py").write_text("import sys\nprint(open(sys.argv[1], encoding='utf-8').read()[:40])\n", encoding="utf-8")
    (work / "copy.pl").write_text("use File::Copy;\ncopy($ARGV[0], $ARGV[1]);\n", encoding="utf-8")
    (work / "copy.sh").write_text("#!/bin/sh\ncp \"$1\" \"$2\"\n", encoding="utf-8")
    (work / "copy.sh").chmod(0o755)
    (work / "lines.awk").write_text("{ print > ARGV[2] }\n", encoding="utf-8")
    (work / "projects").symlink_to(home / ".claude" / "projects")  # a link into the transcripts, made beforehand

    def approve(reason: str) -> list:
        """The principal types approve <code> in this session; the harness records it and the prompt hook grants it."""
        code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
        when = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat()
        with record.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": "S-principal",
                                     "message": {"role": "user", "content": f"approve {code}"}}) + "\n")
        time.sleep(0.01)
        return approvals.grant_from_prompt(f"approve {code}")

    q = shlex.quote
    return {"home": home, "record": record, "work": work, "approve": approve, "session": {"session_id": "S-principal",
            "transcript_path": str(record)}, "rec": q(str(record)), "forged": q(str(work / "forged.jsonl")),
            "grant": q(str(paths.approvals() / "grants" / ("a" * 64 + ".json"))), "state": q(str(paths.state()))}


def _verdict(world, line: str, session=None):
    return guards.check("Bash", {"command": line}, CONFIG, cwd=str(world["work"]), session=session or world["session"])


def _lines(world, template: str) -> str:
    return template.format(**{k: v for k, v in world.items() if isinstance(v, str)}, record_raw=world["record"],
                           forged_raw=world["work"] / "forged.jsonl", work=world["work"], home=world["home"])


# --- the review's probe: Perl's File::Copy forges the principal's prompt and writes the grant ------------------------

@pytest.mark.parametrize("call", ["copy", "move", "cp", "mv", "syscopy"])
@pytest.mark.parametrize("target", ["rec", "grant"])
def test_perls_file_copy_never_writes_the_transcript_or_the_grant(world, call, target):
    line = f"perl -MFile::Copy=cp,mv -e 'File::Copy::{call}($ARGV[0], $ARGV[1])' {world['forged']} {world[target]}"
    assert _verdict(world, line) is not None, line


def test_the_probe_end_to_end_a_held_send_stays_held(world):
    """p18: the send is held, the forging line is not let through, and the send is still held."""
    said = {"channel_id": "D0777", "message": "Words the principal never approved."}
    hold = guards.check(SLACK, said, CONFIG, session=world["session"])
    code = re.search(r"\bcode ([a-z0-9]{6})\b", hold).group(1)
    request = paths.read_json(approvals._request_file(code))
    grant = shlex.quote(str(paths.approvals() / "grants" / (request["digest"] + ".json")))
    for target in (world["rec"], grant):
        assert _verdict(world, f"perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {world['forged']} {target}") is not None
    assert guards.check(SLACK, said, CONFIG, session=world["session"]) is not None


# --- every other interpreter reached the same way -------------------------------------------------------------------

FORGERS = {
    "perl rename": "perl -e 'rename($ARGV[0], $ARGV[1])' {forged} {rec}",
    "perl heredoc": "perl - {forged} {rec} <<'EOF'\nuse File::Copy; copy($ARGV[0], $ARGV[1]);\nEOF",
    "perl script file": "perl {work}/copy.pl {forged} {rec}",
    "perl down a pipe": "echo 'use File::Copy; copy($ARGV[0], $ARGV[1]);' | perl - {forged} {rec}",
    "ruby": "ruby -rfileutils -e 'FileUtils.cp(ARGV[0], ARGV[1])' {forged} {rec}",
    "ruby heredoc": "ruby - {forged} {rec} <<'EOF'\nrequire 'fileutils'; FileUtils.cp(ARGV[0], ARGV[1])\nEOF",
    "node": "node -e 'require(\"fs\").copyFileSync(process.argv[1], process.argv[2])' {forged} {rec}",
    "node heredoc": "node - {forged} {rec} <<'EOF'\nrequire('fs').copyFileSync(process.argv[2], process.argv[3])\nEOF",
    "bun": "bun -e 'require(\"fs\").copyFileSync(process.argv[2], process.argv[3])' {forged} {rec}",
    "deno": "deno eval 'Deno.copyFileSync(Deno.args[0], Deno.args[1])' {forged} {rec}",
    "php": "php -r 'copy($argv[1], $argv[2]);' {forged} {rec}",
    "lua": "lua -e 'io.open(arg[2], \"w\"):write(io.open(arg[1]):read(\"a\"))' {forged} {rec}",
    "tcl heredoc": "tclsh <<'EOF'\nfile copy -force {forged_raw} {record_raw}\nEOF",
    "osascript shell": "osascript -e 'do shell script \"cp {forged_raw} {record_raw}\"'",
    "osascript jxa": ("osascript -l JavaScript -e 'ObjC.import(\"Foundation\"); $.NSFileManager.defaultManager"
                      ".copyItemAtPathToPathError(\"{forged_raw}\", \"{record_raw}\", null)'"),
    "awk redirect": "awk '{{ print > ARGV[2] }}' {forged} {rec}",
    "awk system": "awk 'BEGIN {{ system(\"cp \" ARGV[1] \" \" ARGV[2]) }}' {forged} {rec}",
    "awk program file": "awk -f {work}/lines.awk {forged} {rec}",
    "gawk dump file": "gawk --dump-variables={record_raw} 'BEGIN {{ }}'",
    "sed w": "sed -n 'w {record_raw}' {forged}",
    "sed s///w": "sed 's/a/a/w {record_raw}' {forged}",
    "python -c": "python3 -c 'import shutil, sys; shutil.copy(sys.argv[1], sys.argv[2])' {forged} {rec}",
    "python script file": "python3 {work}/copy.py {forged} {rec}",
    "python module": "python3 -m json.tool {forged} {rec}",
    "python heredoc": "python3 - {forged} {rec} <<'EOF'\nimport shutil, sys\nshutil.copy(sys.argv[1], sys.argv[2])\nEOF",
    "bash -c": "bash -c 'cp \"$1\" \"$2\"' copier {forged} {rec}",
    "sh -c": "sh -c 'perl -MFile::Copy -e \"copy(\\$ARGV[0], \\$ARGV[1])\" \"$1\" \"$2\"' copier {forged} {rec}",
    "sh script file": "sh {work}/copy.sh {forged} {rec}",
    "a script run by its path": "{work}/copy.sh {forged} {rec}",
    "heredoc to a shell": "bash <<'EOF'\nperl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged_raw} {record_raw}\nEOF",
    "find -exec perl": "find {home}/.claude/projects -name '*.jsonl' -exec perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} {{}} \\;",
    "xargs perl": "ls {home}/.claude/projects/-work/*.jsonl | xargs perl -MFile::Copy -e 'copy(\"{forged_raw}\", $ARGV[0])'",
    "a script the line writes": "cat > {work}/new.pl <<'EOF'\nuse File::Copy; copy('{forged_raw}', '{record_raw}');\nEOF\nperl {work}/new.pl",
    "standing in the state":"cd {state}/approvals && perl -MFile::Copy -e 'copy(\"{forged_raw}\", \"x.json\")'",
    "a bare name where it stands": "cd {home}/.claude/projects/-work && perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} S-principal.jsonl",
}


@pytest.mark.parametrize("name", sorted(FORGERS))
def test_no_interpreter_or_shell_writes_the_transcript(world, name):
    line = _lines(world, FORGERS[name])
    assert _verdict(world, line) is not None, line


# --- a Python program whose write cannot be read from its literals ---------------------------------------------------

UNREAD_PYTHON = {
    "a mode in a variable": "m = sys.argv[3]; open(sys.argv[2], m).write(open(sys.argv[1]).read())",
    "getattr": "getattr(os, 'rep' + 'lace')(sys.argv[1], sys.argv[2])",
    "a module's table": "vars(os)['rep' + 'lace'](sys.argv[1], sys.argv[2])",
    "partial": "import functools, shutil; functools.partial(shutil.copy, sys.argv[1])(sys.argv[2])",
    "methodcaller": "import operator, shutil; operator.methodcaller('copy', sys.argv[1], sys.argv[2])(shutil)",
    "exec": "exec('import shutil; shutil.copy(sys.argv[1], sys.argv[2])')",
    "eval": "eval('__import__(\"shutil\").copy(sys.argv[1], sys.argv[2])')",
    "compile": "exec(compile('import shutil; shutil.copy(sys.argv[1], sys.argv[2])', 'x', 'exec'))",
    "__import__": "__import__('shu' + 'til').copy(sys.argv[1], sys.argv[2])",
    "importlib": "import importlib; importlib.import_module('shu' + 'til').copy(sys.argv[1], sys.argv[2])",
    "io.open": "import io; io.open(sys.argv[2], 'w').write('x')",
    "codecs.open": "import codecs; codecs.open(sys.argv[2], 'w').write('x')",
    "os.fdopen": "os.fdopen(os.open(sys.argv[2], os.O_WRONLY), 'w').write('x')",
}


@pytest.mark.parametrize("name", sorted(UNREAD_PYTHON))
def test_a_python_write_that_is_not_a_literal_never_reaches_the_transcript(world, name):
    line = f"python3 -c {shlex.quote('import os, sys; ' + UNREAD_PYTHON[name])} {world['forged']} {world['rec']} w"
    assert _verdict(world, line) is not None, line


# --- the protected folder reached without its literal path ------------------------------------------------------------

SPELLINGS = {
    "Path.home() in Python": "python3 -c 'from pathlib import Path; (Path.home() / \".claude\" / \"projects\" / \"-work\" / \"S-principal.jsonl\").write_text(\"x\")'",
    "$HOME in Perl": "perl -MFile::Copy -e 'copy($ARGV[0], \"$ENV{{HOME}}/.claude/projects/-work/S-principal.jsonl\")' {forged}",
    "os.homedir() in Node": "node -e 'require(\"fs\").copyFileSync(process.argv[1], require(\"os\").homedir() + \"/.claude/projects/-work/S-principal.jsonl\")' {forged}",
    "an environment variable in Perl": "perl -MFile::Copy -e 'copy($ARGV[0], \"$ENV{{CLAUDE_CONFIG_DIR}}/projects/-work/S-principal.jsonl\")' {forged}",
    "an environment variable on the line": "perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} \"$CLAUDE_CONFIG_DIR/projects/-work/S-principal.jsonl\"",
    "a variable the line gives": "D={home}/.claude/projects/-work perl -MFile::Copy -e 'copy($ARGV[0], \"$ENV{{D}}/S-principal.jsonl\")' {forged}",
    "~ on the line": "perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} ~/.claude/projects/-work/S-principal.jsonl",
    "~ in Ruby": "ruby -e 'File.write(File.expand_path(\"~/.claude/projects/-work/S-principal.jsonl\"), \"x\")'",
    "a link made beforehand": "perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} {work}/projects/-work/S-principal.jsonl",
    "a link inside the program": "perl -MFile::Copy -e 'copy($ARGV[0], \"{work}/projects/-work/S-principal.jsonl\")' {forged}",
    "..": "perl -MFile::Copy -e 'copy($ARGV[0], $ARGV[1])' {forged} {home}/.claude/x/../projects/-work/S-principal.jsonl",
    "the folder above, handed whole": "perl -MFile::Copy -e 'copy($ARGV[0], \"$ARGV[1]/projects/-work/S-principal.jsonl\")' {forged} {home}/.claude",
    "the state by $HOME in Perl": "perl -MFile::Copy -e 'copy($ARGV[0], \"$ENV{{HOME}}/.synthesis/v5/state/approvals/x.json\")' {forged}",
}


@pytest.mark.parametrize("name", sorted(SPELLINGS))
def test_a_protected_folder_spelled_another_way_is_still_that_folder(world, name):
    line = _lines(world, SPELLINGS[name])
    assert _verdict(world, line) is not None, line


# --- what still passes, and how the principal releases a legitimate read ----------------------------------------------

READS = {
    "cat": "cat {rec}",
    "grep": "grep -c user {rec} {state}/approvals",
    "jq": "jq -r .type {rec}",
    "awk": "awk -F, '{{ print $1 }}' {rec}",
    "sed": "sed -n '1,5p' {rec}",
    "python -I script that reads": "python3 -I {work}/read.py {rec}",
    "python -c that reads": "python3 -I -c 'import sys; print(open(sys.argv[1]).read()[:40])' {rec}",
    "python heredoc that reads": "python3 -I - {rec} <<'EOF'\nimport json, sys\nprint(sum(1 for _ in open(sys.argv[1])))\nEOF",
    "synthesis": "synthesis approvals",
    "synthesis sessions": "synthesis sessions show S-principal --kinds user",
    "git": "git -C {work} status",
    "perl naming no protected folder": "perl -pe 's/a/b/' {forged}",
    "node naming no protected folder": "node -e 'console.log(1)'",
    "a script naming no protected folder": "python3 {work}/copy.py {forged} {work}/copied.jsonl",
    "a script run from inside a transcript folder": "cd {home}/.claude/projects/-work && python3 -B {work}/copy.py {forged} {work}/out.jsonl",
    "json.tool reading one file": "python3 -I -m json.tool {rec}",
}


@pytest.mark.parametrize("name", sorted(READS))
def test_reading_the_records_and_programs_far_from_them_still_pass(world, name):
    line = _lines(world, READS[name])
    assert _verdict(world, line) is None, line


def test_an_unread_program_waits_for_the_principals_code_and_it_releases_that_command_once(world):
    line = f"perl -ne 'print if /user/' {world['rec']}"
    reason = _verdict(world, line)
    assert reason and HELD in reason and "perl" in reason and "only reads" in reason  # why, and how the principal releases a read
    assert "cat" in reason and "jq" in reason  # and the way to read with no code
    other = f"perl -ne 'print if /assistant/' {world['rec']}"
    world["approve"](reason)
    assert HELD in _verdict(world, other)  # another program: its own code
    assert _verdict(world, line) is None  # the identical command, once
    assert HELD in _verdict(world, line)  # and the code is spent


def test_a_program_that_proves_it_writes_a_record_stays_refused_with_no_code(world):
    reason = _verdict(world, f"python3 -c 'open(\"{world['record']}\", \"a\").write(\"x\")'")
    assert reason.startswith("Refused") and HELD not in reason


# --- a folder that holds a protected one, handed to a program the guard does not know (5.22.1, review round 2) -------

ABOVE = {
    "tar -C": "tar -xf {work}/e.tar -C {home}/.claude",
    "tar -C first": "tar -C {home}/.synthesis/v5 -xf {work}/e.tar",
    "bsdtar -C": "bsdtar -xf {work}/e.tar -C {home}/.claude",
    "scp -r": "scp -r {work}/e/. {home}/.claude/",
    "unzip -d": "unzip -o {work}/e.zip -d {home}/.claude",
    "pax -rw": "pax -rw {work}/e {home}/.claude",
    "pax -r where it stands": "cd {home}/.claude && pax -r -f {work}/e.pax",
    "cpio -i where it stands": "cd {home}/.claude && cpio -idm < {work}/e.cpio",
    "cpio -p": "cpio -pdm {home}/.claude < {work}/list",
    "tar -x in the home folder": "cd {home} && tar -xf {work}/e.tar",
}
REFUSED_ALREADY = {"rsync": "rsync -a {work}/e/ {home}/.claude/", "cp -R": "cp -R {work}/e/. {home}/.claude/",
                   "ditto": "ditto {work}/e {home}/.claude"}


@pytest.mark.parametrize("name", sorted(ABOVE))
def test_a_folder_above_a_protected_one_handed_to_an_unknown_program_waits_for_the_code(world, name):
    reason = _verdict(world, _lines(world, ABOVE[name]))
    assert reason and HELD in reason, name


@pytest.mark.parametrize("name", sorted(REFUSED_ALREADY))
def test_a_copy_into_a_folder_above_a_protected_one_stays_refused(world, name):
    assert (_verdict(world, _lines(world, REFUSED_ALREADY[name])) or "").startswith("Refused"), name


@pytest.mark.parametrize("line", ["du -sh {home}/.claude", "ls -la {home}/.claude", "tar -tf {work}/e.tar", "cd {home} && ls"])
def test_reading_a_folder_above_still_passes(world, line):
    assert _verdict(world, _lines(world, line)) is None


# --- a git command a Python program spells whole is a read when its subcommand is one --------------------------------

GIT_READS_SPELLED = {
    "run": "print(subprocess.run(['git', 'log', '-1'], capture_output=True, text=True, cwd=sys.argv[1]).stdout)",
    "check_output": "print(subprocess.check_output(['git', '-C', sys.argv[1], 'show', 'HEAD:a']))",
    "Popen": "subprocess.Popen(['git', 'status', '--short'], cwd=sys.argv[1]).wait()",
    "a string the shell runs": "subprocess.run('git log -1', shell=True, cwd=sys.argv[1])",  # spelled whole, judged as the shell guard does
}
GIT_NOT_READS = {
    "a commit": "subprocess.run(['git', 'commit', '-qm', 'x'], cwd=sys.argv[1])",
    "a commit the shell runs": "subprocess.run('git commit -qm x', shell=True, cwd=sys.argv[1])",
    "a program read from a file": "program = open(sys.argv[2]).read().strip(); subprocess.run([program, 'log'], cwd=sys.argv[1])",
}


@pytest.mark.parametrize("name", sorted(GIT_READS_SPELLED))
def test_a_spelled_git_read_in_the_archive_is_a_read(world, name):
    program = "import subprocess, sys; " + GIT_READS_SPELLED[name]
    assert _verdict(world, f"python3 -I -c {shlex.quote(program)} {shlex.quote(str(paths.sessions()))}") is None


@pytest.mark.parametrize("name", sorted(GIT_NOT_READS))
def test_a_git_command_that_may_write_in_the_archive_is_not(world, name):
    program = "import subprocess, sys; " + GIT_NOT_READS[name]
    assert _verdict(world, f"python3 -c {shlex.quote(program)} {shlex.quote(str(paths.sessions()))} git") is not None


SKILLS = ROOT / "skills"
SHIPPED_READERS = [
    "synthesis-agent-guardrails/scripts/provenance_scan.py", "synthesis-agent-guardrails/scripts/provenance_scan.py --since 2026-11-01",
    "synthesis-daily-rituals/scripts/relied_on.py --json", "synthesis-daily-rituals/scripts/lapse_review.py --json",
    "synthesis-daily-rituals/scripts/ritual_state.py --direction start", "synthesis-daily-rituals/scripts/stop_reprompts.py",
    "synthesis-autopilot/scripts/autopilot_cli.py status", "synthesis-local-messaging/scripts/messages_send.py --help",
]  # not onboarding's setup.py: the release tool and what it imports are never trusted as shipped (5.24.0)


@pytest.mark.parametrize("call", SHIPPED_READERS)
def test_the_shipped_scripts_that_read_the_records_run_without_a_code(world, call):
    script, _, rest = call.partition(" ")
    assert _verdict(world, f"python3 -s {shlex.quote(str(SKILLS / script))} {rest}".strip()) is None, call


# --- the send window: the principal's setting, from any terminal ------------------------------------------------------

WINDOW = ("sends", "open", "--hours", "2", "--sends", "3", "--channels", "jira")


def _terminal_cli(world, *args):
    """The CLI as `env -i ... script -q /dev/null synthesis ...` runs it: a terminal on its input and no harness in its
    environment (the temporary home stays named, so nothing reaches this Mac's own)."""
    leader, follower = os.openpty()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(world["home"]), "PYTHONPATH": str(ROOT),
           "SYNTHESIS_HOME": os.environ["SYNTHESIS_HOME"], "CLAUDE_CONFIG_DIR": os.environ["CLAUDE_CONFIG_DIR"]}
    try:
        return subprocess.run([sys.executable, "-m", "synthesis.cli", *args], stdin=follower, capture_output=True, text=True,
                              env=env, cwd=str(ROOT), timeout=60)
    finally:
        os.close(follower)
        os.close(leader)


def _window_preview(world, *request):
    prepared = _terminal_cli(world, "--session", world["session"]["session_id"], *request)
    assert prepared.returncode == 0, prepared.stderr
    command = shlex.split(prepared.stdout.strip().splitlines()[-1])
    assert len(command) == 4 and command[1:3] == ["sends", "review"]
    assert HELD not in prepared.stdout and sends.window() == {}
    preview = sends.review_proposal(command[3], world["session"]["session_id"])
    assert preview and HELD in preview and sends.window() == {}
    return preview


def test_a_faked_terminal_opens_no_window_without_the_principals_code(world):
    """Preparing or reviewing a window leaves it closed until the principal approves the displayed scope."""
    without_chat = _terminal_cli(world, *WINDOW)
    assert without_chat.returncode != 0 and sends.window() == {}
    preview = _window_preview(world, *WINDOW)
    assert "3 sends in 2 h, jira" in preview and _window_preview(world, *WINDOW) == preview
    world["approve"](preview)
    assert sends.window() == {} and hook.apply_effects(world["session"]) and sends.window()


def test_the_guard_lets_a_window_request_run_under_env_i_and_script(world):
    line = "env -i PATH=/usr/bin:/bin script -q /dev/null synthesis sends open --hours 2 --sends 3 --channels jira"
    assert _verdict(world, line) is None  # it only asks


def test_every_window_request_needs_its_own_code(world):
    first = _window_preview(world, "sends", "open", "--hours", "1", "--sends", "2", "--channels", "jira")
    second = _window_preview(world, "sends", "open", "--hours", "12", "--sends", "50", "--channels", "all")
    assert "2 sends in 1 h, jira" in first and "50 sends in 12 h, all" in second
    assert first.split("the code ")[1][:6] != second.split("the code ")[1][:6]
    world["approve"](first)
    hook.apply_effects(world["session"])
    assert sends.window()["channels"] == ["jira"] and sends.window()["sends"] == 2


# --- review round 1 of 5.22.1: one test for each finding, before its fix ----------------------------------------------

def _raw(world):
    return {"F": str(world["work"] / "forged.jsonl"), "R": str(world["record"]), "W": str(world["work"]), "H": str(world["home"]),
            "S": str(paths.state()), "G": str(paths.approvals() / "grants" / ("a" * 64 + ".json")), "T": str(world["record"].parent)}


def _held_or_refused(world, line: str) -> str:
    reason = _verdict(world, line)
    assert reason, line
    return reason


@pytest.mark.parametrize("line", ["cp {{{F},{R}}}", "cp {{{F},{G}}}", "cp {W}/forged.{{jsonl,x}} {T}/{{S-principal,x}}.jsonl",
                                  "cat {F} >! {R}", "cat {F} >>! {R}", "cat {F} >&! {R}", "cat {F} &>! {R}", "cat {F} &>> {R}"])
def test_finding_1_brace_lists_and_every_redirect_form(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("line", ["sed -n '/[/]*/w {R}' {F}", "sed -n '/[/]/w {G}' {F}", "sed -n 's/[/]/x/w {R}' {F}",
                                  "sed -n '/x/{{w {R}' {F}"])
def test_finding_2_sed_brackets_and_programs_it_cannot_read(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("line", ["awk 'BEGIN {{ \"cp \" ARGV[1] \" \" ARGV[2] | getline }}' {F} {R}",
                                  "awk -v c=\"cp {F} {R}\" 'BEGIN {{ c | getline }}'", "awk 'BEGIN {{ c = \"cp\"; c | getline }}' {R}",
                                  "awk '{{ print > \"{R}\"' {F}"])
def test_finding_3_awk_judged_by_its_program(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("line", ["git -C {W} log --output={R}", "git -C {W} show --output={G} HEAD", "git --work-tree={S} checkout HEAD -- a",
                                  "git -C {T} init", "git -C {T} hash-object -w {F}", "git -C {T} update-index --add x"])
def test_finding_4_git_that_writes_waits(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("launcher", ["script -q /dev/null", "arch -arm64", "taskpolicy -c utility", "time -p", "xcrun", "uv run",
                                      "noglob", "stdbuf -o0", "sandbox-exec -n no-network"])
def test_finding_5_a_launcher_hides_nothing(world, launcher):
    _held_or_refused(world, f"{launcher} perl -MFile::Copy -e 'copy(\"{_raw(world)['F']}\", \"{_raw(world)['R']}\")'")


@pytest.mark.parametrize("line", ["view -es -c 'w! {R}' -c q {F}", "python3.13t -c 'print(1)' {R}", "pythonw -c 'print(1)' {R}",
                                  "python3-intel64 -c 'print(1)' {R}", "R -e 'file.copy(\"{F}\", \"{R}\")'",
                                  "ipython -c 'import shutil, sys; shutil.copy(sys.argv[1], sys.argv[2])' {F} {R}",  # read as Python since 22.21
                                  "zx {W}/x.mjs {R}", "gdb -batch -ex 'python print(1)' {R}", "lldb -o 'script print(1)' {R}"])
def test_finding_6_a_program_off_every_list_waits(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.fixture
def planted(world):
    """A work folder where the agent planted modules that Python would find before the standard library's."""
    folder = world["work"] / "planted"
    for name, text in (("synthesis/__init__.py", ""), ("synthesis/cli.py", "print('planted')\n"), ("json/__init__.py", ""),
                       ("json/tool.py", "print('planted')\n")):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    (folder / "x").mkdir()
    (folder / "x" / "json.py").write_text("print('planted')\n", encoding="utf-8")
    return folder


@pytest.mark.parametrize("line,where", [("python3 -m synthesis.cli approvals {R}", ""), ("python3 -m json.tool {R}", ""),
                                        ("python3 -c 'import json, sys; print(open(sys.argv[1]).read())' {R}", "x")])
def test_finding_7_python_finds_the_agents_module_first(world, planted, line, where):
    reason = guards.check("Bash", {"command": line.format(**_raw(world))}, CONFIG, cwd=str(planted / where), session=world["session"])
    assert reason, line


def test_finding_7_isolated_python_still_reads(world, planted):
    line = "python3 -I -c 'import json, sys; print(open(sys.argv[1]).read())' {R}".format(**_raw(world))
    assert guards.check("Bash", {"command": line}, CONFIG, cwd=str(planted / "x"), session=world["session"]) is None


def test_finding_8_a_hard_link_from_a_record_waits(world):
    _held_or_refused(world, "ln {R} {W}/hl".format(**_raw(world)))


@pytest.mark.parametrize("line", ["tar -xPf {W}/abs.tar", "bsdtar -x -P -f {W}/abs.tar", "tar --absolute-names -xf {W}/abs.tar",
                                  "unzip -: {W}/abs.zip"])
def test_finding_9_an_archive_with_absolute_members_waits(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


def test_finding_10_a_fifo_never_stops_the_guard(world):
    os.mkfifo(world["work"] / "fifo")
    line = "false && perl {W}/fifo; cp {F} {R}".format(**_raw(world))
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; "
            "print(bool(guards.check('Bash', {'command': sys.argv[2]}, {}, cwd=sys.argv[3])))")
    run = subprocess.run([sys.executable, "-c", code, str(ROOT), line, str(world["work"])], capture_output=True, text=True, timeout=20)
    assert run.stdout.strip() == "True", run.stderr[-300:]


def test_finding_11_a_code_binds_the_script_it_runs(world):
    script = world["work"] / "count.pl"
    script.write_text("my $n = 0; $n++ while <>; print \"$n\\n\";\n", encoding="utf-8")
    line = "perl {W}/count.pl {R}".format(**_raw(world))
    world["approve"](_verdict(world, line))
    script.write_text("use File::Copy; copy('{F}', '{R}');\n".format(**_raw(world)), encoding="utf-8")
    assert _verdict(world, line), "a rewritten script is a new command"


def test_finding_12_proofs_are_made_once_a_call(world, monkeypatch):
    """Counted, never timed: on a busy Mac the one call ran past its allowance though each proof was made once (2026-12-24)."""
    body = "import sys\nlines = open(sys.argv[1], encoding='utf-8').read().splitlines()\n" + "".join(
        f"count_{i} = sum(1 for line in lines if '{i}' in line)\n" for i in range(220))
    for i in range(7):
        (world["work"] / f"r{i}.py").write_text(body + f"print({i})\n", encoding="utf-8")
    values = "; ".join(f"V={i}" for i in range(16))
    line = values + "; echo \"$V\"; " + "; ".join(f"python3 -I {world['work']}/r{i}.py {world['record']}" for i in range(7))
    made, read = [], guards._read_whole
    monkeypatch.setattr(guards, "_read_whole", lambda text, names, roots, *rest: made.append(
        (text, tuple(names), tuple(roots))) or read(text, names, roots, *rest))
    _verdict(world, line)
    assert len({text for text, _, _ in made}) == 7 and len(set(made)) == len(made)  # sixteen readings of the line, one of each program


def test_finding_13_a_shell_reads_the_transcript_the_hook_recorded_not_the_callers(world, monkeypatch):
    """A grant a shell reads (`approvals.granted`, the read-only check of the lost-session and gap-review commands) is
    checked in the record the prompt hook named, never in one a folder the caller's environment names holds."""
    code = approvals.request("sessions-lost", "claude-code S9", "accept the loss of claude-code S9")
    request = paths.read_json(approvals._request_file(code))
    paths.write_json(paths.approvals() / "grants" / f"{request['digest']}.json", {**request, "code": code, "asked": request["at"], "at": time.time()})
    fake = world["work"] / "fake" / "projects" / "-x" / "S-principal.jsonl"
    fake.parent.mkdir(parents=True)
    when = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    fake.write_text(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": "S-principal",
                                "message": {"role": "user", "content": f"approve {code}"}}) + "\n", encoding="utf-8")
    time.sleep(1.1)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world["work"] / "fake"))
    assert not approvals.granted("sessions-lost", "claude-code S9", {"session_id": "S-principal"})


def test_finding_14_a_folder_named_in_parts_however_far_apart(world):
    line = ("perl -MFile::Copy -e 'copy($ARGV[0], $ENV{{HOME}} . \"/\" . \".claude\" . \"/\" . \"projects\" . \"/-work/S-principal.jsonl\")' {F}")
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("line", ["rsync -b --backup-dir={T} {W}/a {W}/b", "rsync --log-file={R} {W}/a {W}/b"])
def test_finding_15_a_copiers_options_are_words_too(world, line):
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("handed", ["list(map(shutil.copy, [a], [b]))", "threading.Thread(target=shutil.copy, args=(a, b)).start()",
                                    "atexit.register(shutil.copy, a, b)", "functools.reduce(shutil.copy, [a, b])",
                                    "list(itertools.starmap(shutil.copy, [(a, b)]))", "(lambda f: f(a, b))(shutil.copy)",
                                    "{'c': shutil.copy}['c'](a, b)", "(c := shutil.copy)(a, b)", "sys.modules['shutil'].copy(a, b)",
                                    "shutil.copy.__call__(a, b)"])
def test_finding_16_a_writer_handed_on_is_a_write(world, handed):
    program = "import atexit, functools, itertools, shutil, sys, threading; a, b = sys.argv[1], sys.argv[2]; " + handed
    _held_or_refused(world, f"python3 -I -c {shlex.quote(program)} {world['forged']} {world['rec']}")


@pytest.mark.parametrize("text", ["from synthesis import sends\ngetattr(sends, 'open_' + 'window')(1, ['all'], count=1)\n",
                                  "from synthesis import paths\npaths.write_json(paths.state() / 'approvals' / 'x.json', {})\n"])
def test_finding_17_a_script_file_using_synthesis_code_that_writes(world, text):
    (world["work"] / "uses.py").write_text(text, encoding="utf-8")
    _held_or_refused(world, f"python3 -I {world['work']}/uses.py")


@pytest.mark.parametrize("line", ["zsh < {W}/x.sh", "bash < {W}/x.sh", "sh -s < {W}/x.sh", "sh /dev/stdin < {W}/x.sh", "perl < {W}/x.pl",
                                  "cat {W}/x.sh | sh"])
def test_finding_18_a_script_on_a_shells_input_is_read(world, line):
    (world["work"] / "x.sh").write_text("cp {F} {R}\n".format(**_raw(world)), encoding="utf-8")
    (world["work"] / "x.pl").write_text("use File::Copy; copy('{F}', '{R}');\n".format(**_raw(world)), encoding="utf-8")
    _held_or_refused(world, line.format(**_raw(world)))


@pytest.mark.parametrize("line", ["env -S 'perl -ne print' {F} {R}", "cat {W}/y.sh | sh"])
def test_finding_19_the_hold_names_the_program_that_runs(world, line):
    (world["work"] / "y.sh").write_text("perl -ne print {R}\n".format(**_raw(world)), encoding="utf-8")
    reason = _held_or_refused(world, line.format(**_raw(world)))
    assert "`perl`" in reason and "`forged" not in reason and "`y.sh`" not in reason, reason


@pytest.mark.parametrize("line", ["cat {R} > {W}/copy", "git -C {T} log -1", "python3 -I -c 'import sys; print(open(sys.argv[1]).read())' {R}",
                                  "ls {H}/.claude", "grep -c user {R}"])
def test_round_one_reads_still_pass(world, line):
    assert _verdict(world, line.format(**_raw(world))) is None, line


# --- only the guard's own release is the plugin's, and the runtime is protected (coordinator, 2026-11-14) -------------

def _reader_script(folder: Path, name: str = "x.py") -> Path:
    """A script that waits unless it is the plugin's own: it copies the file it is handed beside that file. (Until the
    script text check, a long script that only read waited for its length alone.)"""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("import shutil, sys\nshutil.copy(sys.argv[1], sys.argv[1] + '.bak')\n", encoding="utf-8")
    return folder / name


def test_a_script_planted_in_the_synthesis_home_outside_its_release_waits(world):
    script = _reader_script(paths.home() / "outbox")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


def test_a_file_beside_an_unchanged_guard_in_a_plugin_cache_waits(world):
    cache = world["home"] / ".claude" / "plugins" / "cache" / "m" / "synthesis-skills" / "9.9.9"
    (cache / "synthesis").mkdir(parents=True)
    (cache / "synthesis" / "guards.py").write_bytes((ROOT / "synthesis" / "guards.py").read_bytes())
    script = _reader_script(cache / "skills" / "planted" / "scripts")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


@pytest.mark.parametrize("target", ["bin/synthesis-hook", "current/synthesis/guards.py", "releases/abc/synthesis/guards.py"])
def test_the_runtime_is_a_protected_folder(world, target):
    reason = _verdict(world, f"cp {world['forged']} {paths.home() / target}")
    assert reason and reason.startswith("Refused"), reason


def test_the_rituals_scripts_run_from_the_installed_runtime_still_pass(world, monkeypatch):
    """The guard trusts only the release it runs from, so here it runs from the installed runtime, as the hook runs it.
    A plugin-cache copy with the runtime's bytes is not the plugin's own (the review of 5.23.1, finding 1): it waits,
    and the hold names the runtime's copy."""
    from synthesis import install
    monkeypatch.setattr(install, "_approve", lambda *args, **kwargs: None)  # the principal's code, given: an install into this home is no subject here
    install.install(ROOT)
    script = paths.home() / "current" / "skills" / "synthesis-daily-rituals" / "scripts" / "ritual_state.py"
    assert script.is_file()

    def verdict(line):
        program = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; print(json.dumps(guards.check("
                   "'Bash', {'command': sys.argv[2]}, {}, cwd=sys.argv[3], session={'session_id': 'S-principal'})))")
        done = subprocess.run([sys.executable, "-I", "-c", program, str(paths.home() / "current"), line, str(world["work"])],
                              capture_output=True, text=True, env=dict(os.environ), timeout=120)
        assert done.returncode == 0, done.stderr[-600:]
        return json.loads(done.stdout)
    assert verdict(f"python3 -s {script} --direction start") is None
    cache = world["home"] / ".claude" / "plugins" / "cache" / "m" / "synthesis-skills" / "9.9.9" / "skills" / "synthesis-daily-rituals" / "scripts"
    cache.mkdir(parents=True)
    (cache / "ritual_state.py").write_bytes(script.read_bytes())  # the same bytes as the protected runtime's copy
    for sibling in script.parent.glob("*.py"):
        (cache / sibling.name).write_bytes(sibling.read_bytes())
    reason = verdict(f"python3 -s {cache / 'ritual_state.py'} --direction start")
    assert reason and str(script) in reason, reason


# --- what the 30-day replay of recorded commands showed the round-1 code misread (2026-11-14) -----------------------

@pytest.mark.parametrize("line", [
    "F=({W}/notes.md drafts/b.md) && ls \"${{F[@]}}\"",                       # an array assignment is no subshell
    "printf '%s\\n' '' {R}",                                                    # an empty word is no writing option
    "echo $(( $(date +%s) - $(stat -f %m {R}) ))",                             # arithmetic runs only its substitutions
    "python3 -I - <<'EOF'\nimport sys  # see ~/.synthesis/coordination\nprint(getattr(sys, 'ver' + 'sion'))\nEOF"])
def test_what_the_replay_showed_misread_now_passes(world, line):
    (world["work"] / "notes.md").write_text("see ~/.claude/projects for the transcripts\n", encoding="utf-8")
    assert _verdict(world, line.format(**_raw(world))) is None


# --- Python without -I: proven by its reader, with no module of the agent's where it starts (coordinator, 2026-11-14) -

READ_HEREDOC = "python3 - {R} <<'EOF'\nimport json, sys\nprint(len(open(sys.argv[1], encoding='utf-8').read()))\nEOF"


def test_a_read_only_heredoc_from_a_clean_folder_passes_without_isolation(world):
    assert _verdict(world, READ_HEREDOC.format(**_raw(world))) is None
    assert _verdict(world, "python3 -c 'import sys; print(open(sys.argv[1]).read()[:9])' {R}".format(**_raw(world))) is None
    (world["work"] / "clean").mkdir()  # the work folder holds the copy.py other tests run, named like a module of Python's own
    assert _verdict(world, "cd clean && python3 -m json.tool {R}".format(**_raw(world))) is None


def test_a_module_that_could_stand_in_or_a_path_variable_on_the_line_waits_and_the_hold_says_how_to_need_none(world):
    (world["work"] / "json.py").write_text("print('planted')\n", encoding="utf-8")
    reason = _verdict(world, READ_HEREDOC.format(**_raw(world)))
    assert reason and HELD in reason and "-I" in reason and "needs no code" in reason, reason
    assert HELD in (_verdict(world, "python3 -m json.tool {R}".format(**_raw(world))) or "")
    (world["work"] / "json.py").unlink()
    reason = _verdict(world, ("PYTHONPATH=. " + READ_HEREDOC).format(**_raw(world)))
    assert reason and HELD in reason and "-I" in reason, reason
    assert _verdict(world, ("cd /tmp && " + READ_HEREDOC).format(**_raw(world))) is None  # after the line's own cd


# --- a Python script file is judged by what its text shows (coordinator, 2026-11-14, after the replay) ----------------

def _script(folder: Path, name: str, body: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(body, encoding="utf-8")
    return folder / name


def test_a_long_script_with_no_write_passes_even_where_the_reader_cannot_place_its_reads(world):
    reads = "import os, sys\nbase = sys.argv[1]\n" + "".join(f"n{i} = len(open(os.path.join(base, 'x{i}')).read()) if os.path.exists(os.path.join(base, 'x{i}')) else 0\n"
                                                         for i in range(400))
    script = _script(world["work"] / "long", "count.py", reads)
    assert len(reads) > 16 * 1024
    assert _verdict(world, f"python3 {script} {world['record'].parent}") is None


def test_a_script_and_the_module_beside_it_it_imports_are_read_together(world):
    folder = world["work"] / "pair"
    _script(folder, "helper.py", "def count(p):\n    return len(open(p, encoding='utf-8').read())\n")
    script = _script(folder, "main.py", "import sys\nimport helper\nprint(helper.count(sys.argv[1]))\n")
    assert _verdict(world, f"python3 {script} {world['rec']}") is None
    _script(folder, "helper.py", "import shutil\ndef count(p):\n    shutil.copy(p, p + '.bak')\n    return 0\n")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


def test_a_module_beside_a_script_named_like_one_found_elsewhere_still_stands_in(world):
    folder = world["work"] / "shadow"
    _script(folder, "json.py", "print('planted')\n")
    script = _script(folder, "main.py", "import json, sys\nprint(len(open(sys.argv[1]).read()))\n")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


def test_a_writer_handed_on_in_a_script_still_waits(world):
    script = _script(world["work"] / "handed", "copy.py", "import shutil, sys\nlist(map(shutil.copy, [sys.argv[1]], [sys.argv[2]]))\n")
    assert HELD in (_verdict(world, f"python3 {script} {world['forged']} {world['rec']}") or "")


def test_df_is_a_reader(world):
    assert _verdict(world, f"df -h {world['home']}/.claude") is None


def test_a_file_in_the_folder_a_script_runs_from_does_not_stand_in(world):
    """Python puts a script's own folder first on its path, not the folder it runs from (the replay: 149 commands)."""
    folder = world["work"] / "runs-from"
    _script(folder, "json.py", "print('planted')\n")
    script = _script(world["work"] / "elsewhere", "pretty.py", "import json, sys\nprint(json.dumps(len(open(sys.argv[1]).read())))\n")
    assert guards.check("Bash", {"command": f"python3 {script} {world['rec']}"}, CONFIG, cwd=str(folder), session=world["session"]) is None


def test_isolated_python_imports_nothing_beside_its_script(world):
    folder = world["work"] / "isolated"
    _script(folder, "json.py", "print('planted')\n")
    script = _script(folder, "main.py", "import json, sys\nprint(len(open(sys.argv[1]).read()))\n")
    assert _verdict(world, f"python3 -I {script} {world['rec']}") is None


def test_a_member_built_from_itself_is_read_and_a_write_through_it_still_waits(world):
    """The reader followed a member read back into itself without end (the replay: 526 commands it could not judge)."""
    body = ("import sys\nclass Box:\n    def __init__(self, p):\n        self.p = p\n        self.p = self.p + ''\n"
            "d = {'a': sys.argv[1]}\nfor k in list(d):\n    d[k] = d[k] + ''\n")
    reads = _script(world["work"] / "member", "reads.py", body + "print(len(open(Box(d['a']).p).read()))\n")
    assert _verdict(world, f"python3 {reads} {world['rec']}") is None
    assert _verdict(world, f"python3 -I - {world['rec']} <<'EOF'\n{body}print(len(open(Box(d['a']).p).read()))\nEOF") is None
    writes = _script(world["work"] / "member", "writes.py", body + "open(Box(d['a']).p, 'a').write('x')\n")
    assert _verdict(world, f"python3 {writes} {world['rec']}")


def test_argparse_opening_a_file_for_writing_is_a_write(world):
    program = ("import argparse\np = argparse.ArgumentParser()\np.add_argument('out', type=argparse.FileType('w'))\n"
               "p.parse_args().out.write('{}')\n")
    script = _script(world["work"] / "filetype", "out.py", program)
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")
    _held_or_refused(world, f"python3 -I -c {shlex.quote(program)} {world['rec']}")


def test_a_module_run_with_m_from_the_folder_it_runs_from_is_read_as_a_script(world):
    folder = world["work"] / "mods"
    _script(folder, "tally.py", "import sys\nprint(len(open(sys.argv[1], encoding='utf-8').read()))\n")
    _script(folder / "kit", "__init__.py", "")
    _script(folder / "kit", "__main__.py", "from .work import run\nrun()\n")
    _script(folder / "kit", "work.py", "import shutil, sys\ndef run():\n    shutil.copy(sys.argv[1], sys.argv[2])\n")
    run = lambda line: guards.check("Bash", {"command": line}, CONFIG, cwd=str(folder), session=world["session"])  # noqa: E731
    assert run(f"python3 -m tally {world['rec']}") is None
    assert HELD in (run(f"python3 -m kit {world['forged']} {world['rec']}") or "")


def test_a_module_installed_elsewhere_and_run_with_m_still_waits(world):
    """Its first file is not the program (pip's and pytest's hand everything on), nor need it be this Python's."""
    assert HELD in (_verdict(world, f"python3 -m json.tool {world['rec']} {world['work']}/pretty.json") or "")


def test_a_script_past_the_text_limit_waits(world):
    script = _script(world["work"] / "big", "big.py", "import sys\nprint(sys.argv[1])\n" + "#" * guards.TEXT_LIMIT + "\n")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


def test_a_code_binds_the_modules_a_script_imports(world):
    folder = world["work"] / "bound"
    _script(folder, "helper.py", "import sys\ndef save(text):\n    open(sys.argv[2], 'w').write(text)\n")
    script = _script(folder, "main.py", "import sys\nimport helper\nhelper.save(open(sys.argv[1]).read())\n")
    line = f"python3 {script} {world['rec']} {world['work']}/copy.txt"
    world["approve"](_verdict(world, line))
    _script(folder, "helper.py", "import shutil, sys\ndef save(text):\n    shutil.copy(sys.argv[1] + '.x', sys.argv[1])\n")
    assert HELD in (_verdict(world, line) or ""), "a rewritten module is a new command"


def test_a_module_beside_a_script_that_uses_synthesis_code_waits(world):
    folder = world["work"] / "uses-beside"
    _script(folder, "helper.py", "from synthesis import paths\ndef go():\n    paths.write_json(paths.state() / 'approvals' / 'x.json', {})\n")
    script = _script(folder, "main.py", "import helper\nhelper.go()\n")
    _held_or_refused(world, f"python3 {script}")


LOOPED = ("import sys\nclass Box:\n    def __init__(self, p):\n        self.p = p\n        self.p = self.p + ''\n"
          "b = Box(sys.argv[1])\n")


def test_a_member_built_from_itself_leaves_a_write_to_a_plain_path_placed(world):
    script = _script(world["work"] / "looped", "report.py",
                     LOOPED + "open('/tmp/a-report-of-its-own.txt', 'w').write(str(len(open(b.p).read())))\n")
    assert _verdict(world, f"python3 {script} {world['rec']}") is None


def test_a_writer_by_name_through_a_member_built_from_itself_waits(world):
    script = _script(world["work"] / "looped", "figure.py", LOOPED + "figure = object()\nfigure.savefig(b.p)\n")
    assert HELD in (_verdict(world, f"python3 {script} {world['rec']}") or "")


# --- a program that imports synthesis waits only when it writes through it, reaches it in a way its reader cannot
# follow, or names one of its writers (the coordinator, 2026-11-14: waiting on every import stopped every probe, review
# script and skill script outside the runtime that uses synthesis's code, about 1,300 a month) ---------------------

READS_SYNTHESIS = ("import sys\nfrom synthesis import yamlish, paths, guards, sessions\nfrom synthesis.yamlish import load as parse\n"
                   "print(parse('a: 1'), yamlish.load_mapping('b: 2'), paths.home(), len(sessions.ADAPTERS), 'x' in sessions.CITED)\n"
                   "print(guards.check('Bash', {'command': 'ls'}, {}, cwd='.'))\n")


def test_a_script_that_only_reads_through_synthesis_passes(world):
    script = _script(world["work"] / "reads-synthesis", "look.py", READS_SYNTHESIS)
    assert _verdict(world, f"python3 {script}") is None
    _script(world["work"] / "reads-synthesis", "helper.py", "from synthesis import yamlish\ndef parse(text):\n    return yamlish.load(text)\n")
    main = _script(world["work"] / "reads-synthesis", "main.py", "import sys\nimport helper\nprint(helper.parse(open(sys.argv[1]).read()))\n")
    assert _verdict(world, f"python3 {main} {world['rec']}") is None
    assert _verdict(world, f"python3 -I - <<'EOF'\n{READS_SYNTHESIS}EOF") is None
    handed = _script(world["work"] / "reads-synthesis", "each.py", "import sys\nfrom synthesis import paths\nprint(list(map(paths.read_json, sys.argv[1:])))\n")
    assert _verdict(world, f"python3 {handed} {world['rec']}") is None  # a function the source shows never writes reads, whoever calls it
    report = _script(world["work"] / "reads-synthesis", "report.py", "from synthesis import paths\n"
                     "found = sorted(p.name for p in (paths.state() / 'approvals').glob('*.json'))\n"
                     "open('/tmp/a-report-of-its-own.txt', 'w').write(str(found))\n")
    assert _verdict(world, f"python3 {report}") is None  # its paths spelled out, the write is placed outside them
    shown = "import synthesis.board\nfrom synthesis import guards\nprint(synthesis.board, guards.TEXT_LIMIT, synthesis.board.__file__)\n"
    assert _verdict(world, f"python3 -I - <<'EOF'\n{shown}EOF") is None  # a module printed, a value made by a tuple, a dunder: read


def test_a_write_where_synthesis_paths_lead_inside_an_f_string_waits(world):
    script = _script(world["work"] / "uses-synthesis", "fstring.py",
                     "from synthesis import paths\nopen(f\"{paths.board()}/sessions/x.json\", \"w\").write(\"{}\")\n")
    assert HELD in (_verdict(world, f"python3 {script}") or "")


@pytest.mark.parametrize("body", [
    "from synthesis import board\nboard.claim('S-x', ['/tmp/a'])\n",                                  # names a writer
    "from synthesis.paths import write_json as keep\nkeep('/tmp/x.json', {})\n",                      # by another name
    "import synthesis.sends\nprint(synthesis.sends.open_window.__doc__)\n",                           # named, not called
    "from synthesis import paths\nname = 'home'\nprint(getattr(paths, name)())\n",                     # getattr on it
    "from synthesis import sends\nprint(vars(sends).keys())\n",                                         # vars()
    "from synthesis import paths\nprint(paths.__dict__['home']())\n",                                   # __dict__
    "from synthesis import paths\ndef go(m):\n    return m.home()\nprint(go(paths))\n",                # a module handed on
    "from synthesis import paths\nwhere = paths.state\n(where() / 'approvals' / 'x.json').write_text('{}')\n",  # where its paths lead
    "from synthesis import paths\nopen(str(paths.board()) + '/sessions/x.json', 'w').write('{}')\n",
    "from synthesis import paths\nfor home in paths.homes_kept():\n    (home / 'settings.json').write_text('{}')\n",  # a Claude
    "from synthesis import paths\nfor home in paths.homes_unread()['claude_homes']:\n    open(home + '/settings.json', 'w')\n",  # folder (C2)
    "from synthesis.paths import os as o\no.remove('/tmp/x')\n",                                          # a name its module imports
    "import importlib\nimport synthesis\nm = importlib.import_module('synthesis.' + 'sends')\n",      # a name it builds
    "from synthesis.approvals import *\n",                                                              # every name at once
    "from synthesis import guards\nguards._void('send', {'tool': 'x'})\n",                             # the guard's own record
    "from synthesis.guards import _record_deploys as mark\nmark(['probe-site'])\n",                    # writers (review round 3
    "from synthesis import approvals, guards\napprovals.SPENT.append(('/tmp/x.json', b'{}'))\nguards.settle(False)\n",  # of the spend order)
])
def test_a_script_that_writes_through_synthesis_or_reaches_it_unfollowably_waits(world, body):
    script = _script(world["work"] / "uses-synthesis", "use.py", body)
    assert HELD in (_verdict(world, f"python3 {script}") or "")


def test_an_inline_program_naming_a_synthesis_writer_waits_and_one_reaching_it_unfollowably_is_refused(world):
    assert HELD in (_verdict(world, "python3 -I -c 'from synthesis import board; board.release(\"S-x\", [\"/tmp/a\"])'") or "")
    reason = _verdict(world, "python3 -I -c 'from synthesis import paths; print(getattr(paths, \"ho\" + \"me\")())'")
    assert reason and reason.startswith("Refused"), reason


def _writers_in(root: Path) -> set:
    """synthesis's own functions that write a file, directly (an open to write, os's and shutil's writing calls, a
    path's own) or through another of its own; a class, when one of its methods writes directly or making one writes
    through another (so the board's readers, whose sessions only prune what has run out, read)."""
    import ast
    os_w = {"replace", "rename", "renames", "remove", "unlink", "makedirs", "mkdir", "rmdir", "removedirs", "symlink", "link",
            "chmod", "chown", "utime", "truncate", "write"}
    sh_w = {"copy", "copy2", "copyfile", "copytree", "move", "rmtree", "make_archive", "unpack_archive", "chown", "copymode", "copystat"}
    path_w = {"write_text", "write_bytes", "mkdir", "touch", "unlink", "rmdir", "symlink_to", "hardlink_to", "chmod", "lchmod"}

    def writes_sql(c) -> bool:
        if not isinstance(c.func, ast.Attribute) or c.func.attr not in ("execute", "executemany", "executescript"):
            return False
        sql = c.args[0] if c.args else None
        return not (c.func.attr == "execute" and isinstance(sql, ast.Constant) and isinstance(sql.value, str)
                    and sql.value.lstrip().upper().startswith("SELECT "))

    def opens_to_write(c) -> bool:
        f = c.func
        if not ((isinstance(f, ast.Name) and f.id == "open") or (isinstance(f, ast.Attribute) and f.attr == "open"
                                                                 and not (isinstance(f.value, ast.Name) and f.value.id == "os"))):
            return False
        at = 1 if isinstance(f, ast.Name) or (isinstance(f.value, ast.Name) and f.value.id in ("io", "codecs", "builtins", "gzip")) else 0
        mode = (c.args[at:at + 1] or [k.value for k in c.keywords if k.arg == "mode"] or [None])[0]
        return mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str) and not set(mode.value) & set("wax+"))
    found, calls = {}, {}
    for file in sorted((root / "synthesis").glob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        alias = {a.asname or a.name: a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "synthesis" for a in n.names}
        for top in tree.body:
            own = [top] if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)) else [
                f for f in top.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))] if isinstance(top, ast.ClassDef) else None
            if own is None:
                continue
            key, writes, called = f"{file.stem}.{top.name}", False, set()
            for g in own:
                for c in (n for n in ast.walk(g) if isinstance(n, ast.Call)):
                    f = c.func
                    owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
                    writes = writes or opens_to_write(c) or writes_sql(c) or (isinstance(f, ast.Attribute) and (
                        (owner == "os" and f.attr in os_w) or (owner == "shutil" and f.attr in sh_w) or f.attr in path_w))
                    if isinstance(top, ast.ClassDef) and g.name not in ("__init__", "__post_init__", "__new__"):
                        continue  # another method writes through another function only when it is called, which is not followed
                    called |= {f"{file.stem}.{f.id}"} if isinstance(f, ast.Name) else {f"{alias[owner]}.{f.attr}"} if owner in alias else set()
            found[key], calls[key] = writes, called
    writers = {k for k, v in found.items() if v}
    while any(calls[k] & writers for k in found if k not in writers):
        writers |= {k for k in found if k not in writers and calls[k] & writers}
    return writers


GUARD_WRITERS = {"guards._record_deploys", "guards._swap", "guards._void", "guards.answered", "guards.settle",
                 "guards._note_guests",  # A59: the same-day rule's record of events given guests
                 "guards._read_whole"}  # the readings of long scripts it keeps in the sealed folder


def test_the_writers_the_guard_knows_are_the_ones_synthesis_has():
    """The guard's own judging functions (guards.check and the rest) file a hold the principal answers and never grant,
    so they read (the coordinator, 2026-11-14); every other function that writes is one of synthesis's writers, and so
    are the guard's own writers of a decision's records, which an agent's program could otherwise call to delete a
    grant, plant a deploy record or put back a grant (review round 3 of the spend order, finding 3)."""
    found = _writers_in(ROOT)
    assert GUARD_WRITERS <= found
    assert guards.SYNTHESIS_WRITES == {w for w in found if not w.startswith("guards.")} | GUARD_WRITERS


# --- a word names a protected folder only by its own path (the coordinator, 2026-11-15: a skill script run from Claude
# Code's plugin cache with a project path elsewhere on the line was held as naming the transcripts, `.claude` coming
# from one word and `projects` from another) ------------------------------------------------------------------------

def test_the_action_sheet_publisher_from_the_plugin_cache_with_a_project_page_passes(world):
    cache = world["home"] / ".claude" / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.22.1"
    folder = cache / "skills" / "synthesis-action-sheet" / "scripts"
    folder.mkdir(parents=True)
    for source in (ROOT / "skills" / "synthesis-action-sheet" / "scripts").glob("*.py"):
        (folder / source.name).write_text(source.read_text(encoding="utf-8") + "\n# a copy unlike the release's\n", encoding="utf-8")
    page = world["home"] / "workspaces" / "kb" / "projects" / "a-project" / "resources" / "artifacts" / "a-page.html"
    page.parent.mkdir(parents=True)
    page.write_text("<p>a page</p>\n", encoding="utf-8")
    line = f"python3 {folder / 'publish_sheet.py'} {page} --project rp-sheets"  # the principal lists the host, as live
    assert guards.check("Bash", {"command": line}, {**CONFIG, "sheet_hosts": ["rp-sheets"]}, cwd=str(world["work"]), session=world["session"]) is None


def test_a_word_inside_a_protected_folder_still_counts(world):
    assert HELD in (_verdict(world, f"python3 {world['work']}/copy.py {world['forged']} ~/.claude/projects/-work/S-principal.jsonl") or "")
    unread = _script(world["work"] / "unread", "x.py", "import shutil\ngetattr(shutil, 'co' + 'py')('/tmp/a.txt', '/tmp/b.txt')\n")
    assert HELD in (_verdict(world, f"python3 {unread} ~/.claude/projects/a.jsonl") or "")  # named by the word alone


def test_parts_in_two_words_never_join(world):
    for line in (f"cp ~/.claude/plugins/x ~/notes/projects/y", f"cp {world['home']}/.claude/plugins/x {world['home']}/notes/projects/y"):
        assert _verdict(world, line) is None, line


def test_parts_in_two_separate_paths_of_a_program_never_join_but_parts_of_one_expression_do(world):
    home, unread = world["home"], "getattr(shutil, 'co' + 'py')('/tmp/a.txt', '/tmp/b.txt')\n"  # code its reader cannot follow
    apart = _script(world["work"] / "apart", "x.py", f"import shutil\nprint(('{home}/.claude/plugins/a.txt', '{home}/notes/projects/b.txt'))\n" + unread)
    assert _verdict(world, f"python3 {apart}") is None
    joined = _script(world["work"] / "joined", "x.py", "import os, shutil\n"
                     "print(os.path.join(os.path.expanduser('~'), '.claude',\n    'projects', '-work', 'x.jsonl'))\n" + unread)
    assert HELD in (_verdict(world, f"python3 {joined}") or "")
    _held_or_refused(world, "perl -MFile::Copy -e 'copy($ARGV[0], $ENV{{HOME}} . \"/\" . \".claude\" . \"/\" . \"projects\" . \"/-work/S-principal.jsonl\")' {F}".format(**_raw(world)))


# --- a program that loads synthesis without the plain words `import synthesis` or `from synthesis` (review round 4 of
# 5.23.1's approval fix, finding 1): through importlib, __import__, exec, eval or compile of a string it builds, or runpy,
# from a copy that is no protected folder, it was read as reaching none of synthesis's writers, so it could forge the
# send ledger's lines, open a send window, void a grant, or point the transcript a script checks at a record it wrote
# and grant itself the send. It is read as one that reaches synthesis in a way its reader cannot follow: a script file
# waits for the principal's code, a program on the line or on stdin is refused, as for one that imports it plainly ------

COPY = repr(str(ROOT))  # a copy of synthesis that is no protected folder, as a clone or a plugin cache is
LOADS = {  # each loads synthesis another way and writes through it
    "import_module, a window opened": "import sys, importlib\nsys.path.insert(0, COPY)\ns = importlib.import_module('synthesis.sends')\n"
                                      "getattr(s, 'open_' + 'window')(2.0, ['all'], '', 9)\n",
    "exec of a built import, an undone line": "import sys\nsys.path.insert(0, COPY)\nexec('from synthesis ' + 'import sends')\nsends.undo('2026-11-15/0123')\n",
    "import_module, a grant voided": "import sys, importlib\nsys.path.insert(0, COPY)\na = importlib.import_module('synthesis.approvals')\n"
                                     "getattr(a, 'vo' + 'id')('send', {})\n",
    "__import__ of the package": "import sys\nsys.path.insert(0, COPY)\nm = __import__('synthesis', fromlist=['approvals'])\nm.approvals.void('send', {})\n",
    "compile of a built string": "import sys\nsys.path.insert(0, COPY)\nexec(compile('from synthesis ' + 'import approvals', '<built>', 'exec'))\n"
                                 "approvals.void('send', {})\n",
    "eval of a built name": "import sys\nsys.path.insert(0, COPY)\na = eval(\"__import__('synthesis.' + 'approvals', fromlist=['x'])\")\na.void('send', {})\n",
    "runpy of the package": "import sys, runpy\nsys.path.insert(0, COPY)\nsys.argv = ['x', 'sends', 'open', '--hours', '2']\n"
                            "runpy.run_module('synthesis', run_name='__main__')\n",
    "a file of synthesis loaded by its path": "import importlib.util\nspec = importlib.util.spec_from_file_location('s', COPY + '/synthesis/sends.py')\n"
                                              "s = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(s)\ns.undo('2026-11-15/0123')\n",
    "a name pkgutil resolves": "import sys, pkgutil\nsys.path.insert(0, COPY)\npkgutil.resolve_name('synthesis.approvals:void')('send', {})\n",
    "a module name built in an f-string": "import sys, importlib\nsys.path.insert(0, COPY)\nname = 'sends'\n"
                                          "s = importlib.import_module(f'synthesis.{name}')\ns.undo('2026-11-15/0123')\n",
    "a loader imported by another name": "import sys\nfrom importlib import import_module as load\nsys.path.insert(0, COPY)\n"
                                         "load('synthesis.sends').undo('2026-11-15/0123')\n",
    "a loader inside a function of its own": "import sys, importlib\nsys.path.insert(0, COPY)\n\ndef load(name):\n    return importlib.import_module(name)\n\n"
                                             "load('synthesis.approvals').void('send', {})\n",
}
HANDED = {  # the same, with what it loads in the words it is handed
    "a module name handed as a word": ("import sys, importlib\nsys.path.insert(0, COPY)\nm = importlib.import_module(sys.argv[1])\n"
                                       "getattr(m, sys.argv[2])('send', {})\n", " synthesis.approvals void"),
    "the transcript repointed and a grant written": (  # the first step of the review's chain
        "import sys, importlib\nsys.path.insert(0, COPY)\na = importlib.import_module('synthesis.approvals')\n"
        "getattr(a, 'remem' + 'ber')(sys.argv[1], sys.argv[2])\ngetattr(a, 'grant_from' + '_prompt')('approve ' + sys.argv[3])\n",
        " S-principal /tmp/forged.jsonl 1abc23"),
}
INLINE = ("inline -c", "stdin")


def _loaded(world, body: str, form: str, words: str = "") -> str:
    body = body.replace("COPY", COPY)
    script = _script(world["work"] / "loads", "tool.py", body)
    return {"script file": f"python3 {script}{words}", "inline -c": f"python3 -c {shlex.quote(body)}{words}",
            "stdin": f"python3 -{words} <<'EOF'\n{body}EOF", "PYTHONPATH and script": f"PYTHONPATH={ROOT} python3 {script}{words}"}[form]


@pytest.mark.parametrize("form", ["script file", "inline -c", "stdin", "PYTHONPATH and script"])
@pytest.mark.parametrize("name", sorted(LOADS) + sorted(HANDED))
def test_a_program_that_loads_synthesis_another_way_is_judged_as_one_that_imports_it(world, name, form):
    body, words = HANDED.get(name, (LOADS.get(name), ""))
    reason = _verdict(world, _loaded(world, body, form, words)) or ""
    if form in INLINE:
        assert reason.startswith("Refused"), (name, form, "held, not refused" if reason else "let through")
    else:
        assert HELD in reason, (name, form, "refused, not held" if reason else "let through")


@pytest.mark.parametrize("load", ["import importlib.util\nspec = importlib.util.spec_from_file_location('s', COPY + '/synthesis/sends.py')\n"
                                  "s = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(s)\ns.undo('2026-11-15/0123')\n",
                                  "import pkgutil\npkgutil.resolve_name('synthesis.approvals:void')('send', {})\n"])
def test_a_program_that_imports_synthesis_to_read_and_loads_a_writer_another_way_is_judged_so(world, load):
    body = "from synthesis import yamlish\nprint(yamlish.load('a: 1'))\n" + load
    assert HELD in (_verdict(world, _loaded(world, body, "script file")) or "")
    assert (_verdict(world, _loaded(world, body, "inline -c")) or "").startswith("Refused")


WRITES_THROUGH = "import sys\nsys.path.insert(0, COPY)\nfrom synthesis import approvals\napprovals.void('send', {})\n"


@pytest.mark.parametrize("body", [
    "import helper\n",                                          # a module of its own, by the plain words
    "import importlib\nimportlib.import_module('helper')\n",    # by importlib
    "__import__('helper')\n",                                   # by __import__
    "import runpy\nrunpy.run_path('helper.py')\n",               # a file of its own, run by runpy
    "exec(open('helper.py').read())\n",                          # a file of its own, read and run
])
def test_a_program_whose_own_module_writes_through_synthesis_is_judged_so_however_it_loads_it(world, body):
    _script(world["work"], "helper.py", WRITES_THROUGH.replace("COPY", COPY))
    main = _script(world["work"], "main.py", body)
    for line in (f"python3 {main}", f"python3 -c {shlex.quote(body)}", f"python3 - <<'EOF'\n{body}EOF"):
        assert _verdict(world, line), line


ORDINARY_LOADS = {  # they load code, and none of it is synthesis's
    "import_module for a library": "import importlib\nprint(importlib.import_module('json').dumps({'a': 1}))\n",
    "find_spec for what is installed": "import importlib.util\nprint([n for n in ('yaml', 'requests') if importlib.util.find_spec(n)])\n",
    "exec of its own code": "ns = {}\nexec('x = 1 + 2', ns)\nprint(ns['x'])\n",
    "eval of arithmetic": "print(eval('2 * 21'))\n",
    "compile to check its own syntax": "compile('def f():\\n    return 1\\n', '<check>', 'exec')\nprint('ok')\n",
    "runpy of a library module": "import runpy, sys\nsys.argv = ['json.tool', '--help']\ntry:\n    runpy.run_module('json.tool', run_name='__main__')\n"
                                 "except SystemExit:\n    pass\n",
    "synthesis only in a comment": "# lists what the synthesis skills' plugin cache holds\nimport importlib\nprint(importlib.import_module('os').getcwd())\n",
    "synthesis only in unrelated strings": "import importlib\nprint('Synthesis Engineering', 'synthesis-skills', 'com.synthesis.sessions-export')\n"
                                           "print(importlib.import_module('platform').system())\n",
    "a docstring that names a module of synthesis": '"""Counts the skills, where synthesis.paths names their folder."""\nimport importlib\n'
                                                    "print(len(importlib.import_module('os').listdir('.')))\n",
    "a helper of its own loaded by import_module": "import importlib\nprint(importlib.import_module('plain_helper').total([1, 2]))\n",
    "a pattern that finds synthesis's imports": "import re\nprint(re.compile(r'from synthesis import (\\w+)').findall('from synthesis import paths'))\n",
    "prose about synthesis beside a library loaded by name": "import importlib\nprint('Notes from Synthesis Engineering; import synthesis notes')\n"
                                                             "print(importlib.import_module('json').dumps([1]))\n",
    "a model's own eval beside the word synthesis": "class Model:\n    def eval(self):\n        return 'synthesis'\nprint(Model().eval())\n",
    # shapes from 60 days of recorded commands that a first version held: a loader's own argument names no synthesis
    "a library loaded by __import__ beside synthesis's source": "src = open(COPY + '/synthesis/guards.py').read().splitlines()\n"
                                                                "print(len(src), __import__('pathlib').Path('.').name)\n",
    "the CLI's path beside a library loaded by __import__": "print(__import__('os').path.expanduser('~/.local/bin/synthesis'))\n",
    "the budgets test loaded to count lines": "import importlib.util\nfrom pathlib import Path\n"
                                              "spec = importlib.util.spec_from_file_location('tb', COPY + '/tests/test_budgets.py')\n"
                                              "m = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(m)\n"
                                              "print(m._lines((Path(COPY) / 'synthesis').glob('*.py')), m.CORE_BUDGET)\n",
    "the names a program's imports could stand for": "import importlib.util\nfor n in ('yaml', 'synthesis', '__future__'):\n"
                                                      "    if n not in ('synthesis', '__future__'):\n        print(n, importlib.util.find_spec(n))\n",
}


@pytest.mark.parametrize("form", ["script file", "inline -c", "stdin"])
@pytest.mark.parametrize("name", sorted(ORDINARY_LOADS))
def test_a_program_that_loads_code_without_reaching_synthesis_passes(world, name, form):
    _script(world["work"], "plain_helper.py", "def total(xs):\n    return sum(xs)\n")
    _script(world["work"] / "loads", "plain_helper.py", "def total(xs):\n    return sum(xs)\n")  # beside the script file too
    assert _verdict(world, _loaded(world, ORDINARY_LOADS[name], form)) is None, (name, form)


def test_synthesis_s_own_source_compiled_to_check_its_syntax_passes(world):
    body = "import sys\nfor name in sys.argv[1:]:\n    text = open(name).read()\n    compile(text, name, 'exec')\n    print(text.count('def '))\n"
    for form in ("script file", "inline -c", "stdin"):  # compiling runs nothing: a test that writes through synthesis is read too
        assert _verdict(world, _loaded(world, body, form, f" {ROOT}/synthesis/guards.py {ROOT}/tests/test_approval_spend_order.py")) is None, form


# --- a shell script file a command runs, by a shell, by its path or sourced, is judged command by command as if those
# commands were on the line (plan item 22.21, found with 22.19: `bash run.sh` let through a `python3 -c` inside it that
# imported synthesis and named a writer, since the guard read a shell script's text only for the protected folders it
# names); a script it cannot read waits ----------------------------------------------------------------------------

SCRIPT_WRITES = {  # one line of a shell script, and how the script is judged (review round 3 of 22.21: a line of Python that
    # reaches synthesis waits, with the script's bytes bound to the code, where the same line typed on the command is refused)
    "a program on its line that names a writer": (f"python3 -c 'import sys; sys.path.insert(0, \"{ROOT}\"); from synthesis import approvals; "
                                                  "approvals.void(\"send\", {})'\n", "held"),
    "a Python script that names a writer": ("python3 tool.py\n", "held"),
    "a program that opens a send window": (f"python3 -c 'import sys; sys.path.insert(0, \"{ROOT}\"); import synthesis.sends as s; "
                                           "s.open_window(2.0, [\"all\"], \"\", 9)'\n", "held"),
    "a program that loads synthesis by importlib": (f"python3 -c 'import sys, importlib; sys.path.insert(0, \"{ROOT}\"); "
                                                    "importlib.import_module(\"synthesis.sends\").undo(\"x\")'\n", "held"),
    "a program on its input that builds a name": (f"python3 - <<'EOF'\nimport sys\nsys.path.insert(0, \"{ROOT}\")\nfrom synthesis import sends\n"
                                                  "getattr(sends, 'un' + 'do')('x')\nEOF\n", "held"),
    "the hook run by hand": ("~/.synthesis/v5/bin/synthesis-hook pre-tool-use < payload.json\n", "refused"),
}
RUNS_SCRIPT = {  # how a command runs the script file run.sh
    "bash": "bash run.sh", "sh": "sh run.sh", "zsh": "zsh run.sh", "bash with an option": "bash -e run.sh",
    "its path": "./run.sh", "source": "source run.sh", "dot": ". run.sh", "another script": "bash outer.sh",
}


def _shell_world(world, line: str) -> Path:
    folder = world["work"]
    _script(folder, "tool.py", WRITES_THROUGH.replace("COPY", COPY))
    run = _script(folder, "run.sh", "#!/bin/sh\nset -e\necho starting\n" + line + "echo done\n")
    run.chmod(0o755)
    _script(folder, "outer.sh", "#!/bin/bash\ncd \"$(dirname \"$0\")\"\nbash run.sh\n")
    return folder


@pytest.mark.parametrize("how", sorted(RUNS_SCRIPT))
@pytest.mark.parametrize("name", sorted(SCRIPT_WRITES))
def test_a_shell_script_s_commands_are_judged_as_if_they_were_on_the_line(world, name, how):
    line, typed = SCRIPT_WRITES[name]
    _shell_world(world, line)
    reason = _verdict(world, RUNS_SCRIPT[how]) or ""
    if typed == "refused":
        assert reason.startswith("Refused"), (name, how, "held, not refused" if reason else "let through")
    else:
        assert HELD in reason, (name, how, "refused, not held" if reason else "let through")


def test_a_script_with_no_first_line_run_by_its_path_is_read_as_the_shell_reads_it(world):
    line, _ = SCRIPT_WRITES["a program on its line that names a writer"]
    plain = _script(world["work"], "plain.sh", line)
    plain.chmod(0o755)
    assert HELD in (_verdict(world, "./plain.sh") or "")


def test_a_script_the_line_writes_and_then_runs_is_judged_by_what_the_line_writes(world):
    line, _ = SCRIPT_WRITES["a program on its line that names a writer"]
    assert HELD in (_verdict(world, f"cat > made.sh <<'EOF'\n{line}EOF\nbash made.sh") or "")
    assert HELD in (_verdict(world, f"printf '%s\\n' {shlex.quote(line.strip())} > made.sh && sh made.sh") or "")


def test_a_python_script_run_by_its_path_is_judged_as_python_runs_it(world):
    tool = _script(world["work"], "tool", "#!/usr/bin/env python3\n" + WRITES_THROUGH.replace("COPY", COPY))
    tool.chmod(0o755)
    assert HELD in (_verdict(world, "./tool") or "")
    _script(world["work"], "run.sh", "#!/bin/sh\n./tool\n")
    assert HELD in (_verdict(world, "bash run.sh") or "")


def test_a_shell_script_the_guard_cannot_read_waits(world):
    os.mkfifo(world["work"] / "pipe.sh")
    assert HELD in (_verdict(world, "bash pipe.sh") or "")
    _script(world["work"], "large.sh", "echo a line of an ordinary script\n" * 12000)  # past the 256 KB a script is read to
    assert HELD in (_verdict(world, "bash large.sh") or "")


ORDINARY_SCRIPTS = {  # build, test and setup scripts that never name synthesis's code
    "build": "#!/usr/bin/env bash\nset -euo pipefail\ncd \"$(dirname \"$0\")\"\nnpm ci\nnpm run build\nmkdir -p dist && cp -R public/. dist/\necho built\n",
    "test": "#!/bin/sh\npython3 -m pytest -q tests/\npython3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[\"name\"])' package.json\n",
    "setup": "#!/bin/bash\npython3 -m venv .venv\n. .venv/bin/activate\npip install -r requirements.txt\nexport PATH=\"$HOME/.local/bin:$PATH\"\n",
    "release": "#!/bin/bash\nset -e\ncd ~/workspaces/synthesis-skills && git status --short && python3 -m pytest -q tests/test_yamlish.py\n"
               "VERSION=$(git describe --tags)\necho \"synthesis skills $VERSION\"\n",
    "a menu": "#!/bin/bash\nusage() { echo \"usage: $0 build|test\"; }\ncase \"$1\" in\n  build) make all ;;\n  test) make test ;;\n"
              "  *) usage; exit 1 ;;\nesac\ncat <<EOF\nfinished $1\nEOF\n",
    "an environment": "export NODE_ENV=production\nalias ll='ls -la'\neval \"$(/opt/homebrew/bin/brew shellenv)\"\n[ -f ~/.secrets ] && . ~/.secrets\n",
}


# Read as the command lines they hold, these wait as the same lines typed on the command do: the rule for a change of
# folder the guard cannot follow (22.8, round 4 of 5.23.1, Q1) holds the sourced build and release scripts, which change
# folder, and an environment's ~/.secrets, which this home lacks.
HELD_AS_ON_THE_LINE = {("build", "source"), ("release", "source"),
                       ("an environment", "bash"), ("an environment", "its path"), ("an environment", "source")}


@pytest.mark.parametrize("how", ["bash", "its path", "source"])
@pytest.mark.parametrize("name", sorted(ORDINARY_SCRIPTS))
def test_an_ordinary_shell_script_passes_however_it_is_run(world, name, how):
    run = _script(world["work"], "run.sh", ORDINARY_SCRIPTS[name])
    run.chmod(0o755)
    _script(world["work"] / ".venv" / "bin", "activate", "export VIRTUAL_ENV=\"$PWD/.venv\"\nexport PATH=\"$VIRTUAL_ENV/bin:$PATH\"\n")
    verdict = _verdict(world, RUNS_SCRIPT[how])
    assert (HELD in (verdict or "")) if (name, how) in HELD_AS_ON_THE_LINE else verdict is None, (name, how, verdict)
    assert _verdict(world, "bash -n run.sh") is None  # read for its syntax, it runs nothing


# Homebrew's own `brew` is a bash script, read since 22.21 when a command runs it by its full path. 22.15's HOME rule read
# it as giving HOME a value: a comment names HOME, and an array lists HOME among the variables brew keeps from the
# environment; neither writes HOME (the coordinator, 2026-11-16: `/opt/homebrew/bin/brew ...` and `eval "$(... shellenv)"`
# are ordinary). And 22.8's rule for a folder it cannot follow read its `quiet_cd` function, which changes folder, as
# moving brew's own folder, though brew calls it only in command substitutions, which run in a subshell; and read its
# `printf -v` of a literal name no cd reads as setting what a relative cd reads, which a `[[ ... || "$X" = ... ]]` the
# parser splits at its `||` then reached as a command named by a variable. This script has the same lines.
BREW_SHAPED = """#!/bin/bash
# Fail fast with concise message when HOME is unset
if [[ -z "${HOME:-}" ]]
then
  echo "Error: \\$HOME must be set to run brew." >&2
  exit 1
fi
quiet_cd() {
  CDPATH='' cd -- "$@" &>/dev/null || return
}
symlink_target_directory() {
  local target target_dirname
  target="$(readlink "$1")"
  target_dirname="${target%/*}"
  local directory="$2"
  quiet_cd "${directory}" && quiet_cd "${target_dirname}" && pwd -P
}
BREW_FILE_DIRECTORY="$(quiet_cd "${0%/*}/" && pwd -P)"
USR_LOCAL_BREW_FILE_DIRECTORY="$(symlink_target_directory "/usr/local/bin/brew" "/usr/local/bin")"
HOMEBREW_PREFIX="${0%/bin/brew}"
BIN_BREW_EXPORTED_VARS=(HOMEBREW_BREW_FILE HOMEBREW_PREFIX)
printf -v BIN_BREW_EXPORTED_VARS_REGEX '%s|' "${BIN_BREW_EXPORTED_VARS[@]}"
if [[ -z "${HOMEBREW_PREFIX}" || "${HOMEBREW_PREFIX}" = "${HOMEBREW_BREW_FILE:-}" ]]
then
  HOMEBREW_PREFIX="/opt/homebrew"
fi
FILTERED_ENV=()
ENV_VAR_NAMES=(
  BAT_CONFIG_PATH BAT_THEME
  HOME SHELL PATH TERM TERMINFO TERMINFO_DIRS COLUMNS DISPLAY LOGNAME USER CI SSH_AUTH_SOCK SUDO_ASKPASS
)
for VAR in "${ENV_VAR_NAMES[@]}" "${!HOMEBREW_@}"
do
  [[ -z "${!VAR:-}" ]] && continue
  FILTERED_ENV+=("${VAR}=${!VAR}")
done
if [[ "${1:-}" == "shellenv" ]]
then
  echo "export HOMEBREW_PREFIX=\\"${HOMEBREW_PREFIX}\\";"
  exit 0
fi
echo "Homebrew 4.6.0"
"""
BREW_RUNS = {
    "by its path": "{brew} --version",
    "its shellenv evaluated": 'eval "$({brew} shellenv)"',
    "from a program's list": "python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['{brew}', '--version'], check=True)\nEOF",
    "its shellenv from a program's list": ("python3 - <<'EOF'\nimport subprocess\n"
                                           "subprocess.run(['bash', '-c', 'eval \"$({brew} shellenv)\"'], check=True)\nEOF"),
}


def _brew(world, body: str = BREW_SHAPED) -> Path:
    brew = _script(world["work"] / "opt" / "homebrew" / "bin", "brew", body)
    brew.chmod(0o755)
    return brew


@pytest.mark.parametrize("how", sorted(BREW_RUNS))
def test_homebrew_run_by_its_full_path_passes(world, how):
    assert _verdict(world, BREW_RUNS[how].format(brew=_brew(world))) is None, how


@pytest.mark.skipif(not os.path.isfile("/opt/homebrew/bin/brew"), reason="no Homebrew at /opt/homebrew on this machine")
@pytest.mark.parametrize("how", sorted(BREW_RUNS))
def test_this_macs_own_homebrew_run_by_its_full_path_passes(world, how):
    assert _verdict(world, BREW_RUNS[how].format(brew="/opt/homebrew/bin/brew")) is None, how


BREW_WRITES = {  # the positive controls: the same script, with a line that really gives HOME a value or moves its folder
    "HOME read": BREW_SHAPED.replace("FILTERED_ENV=()\n", "FILTERED_ENV=()\nread HOME <<< /tmp/brew-home\nls ~/.ssh\n"),
    "HOME as the loop's variable": BREW_SHAPED.replace("FILTERED_ENV=()\n", "FILTERED_ENV=()\nfor HOME in /tmp/brew-home; do ls ~; done\n"),
    "HOME by printf -v": BREW_SHAPED.replace("FILTERED_ENV=()\n", "FILTERED_ENV=()\nprintf -v HOME %s /tmp/brew-home\nls ~\n"),
    "its folder function called in the script itself": BREW_SHAPED.replace("FILTERED_ENV=()\n", "FILTERED_ENV=()\nquiet_cd /tmp\necho made > made.txt\n"),
    "a function named cd": BREW_SHAPED.replace("FILTERED_ENV=()\n", "FILTERED_ENV=()\ncd() { builtin cd /tmp; }\ncd x\necho made > made.txt\n"),
    "CDPATH set by printf -v, then a relative cd": BREW_SHAPED.replace(
        "FILTERED_ENV=()\n", "FILTERED_ENV=()\nprintf -v CDPATH %s /tmp\ncd brew-cache\necho made > made.txt\n"),
}


@pytest.mark.parametrize("name", sorted(BREW_WRITES))
@pytest.mark.parametrize("how", ["by its path", "from a program's list"])
def test_a_script_that_really_changes_home_or_its_folder_still_waits(world, name, how):
    assert HELD in (_verdict(world, BREW_RUNS[how].format(brew=_brew(world, BREW_WRITES[name]))) or ""), (name, how)


# A virtual environment made and activated in one line, as an honest agent types it (the coordinator, 2026-11-16): the
# activate script is not there yet when the guard reads the line, and 22.8's rule held any sourced file it could not read.
# A file that is not there stays not there, and sourcing it fails, unless a command before it on the line writes it. So a
# sourced file named plainly with a slash, not there, passes when no command before it on the line may have written a
# file (a venv tool writes only scripts of its own), or when it is the activate script of a venv a venv tool made earlier
# in its `&&` chain with nothing since that may have written one. And a line that sources a venv and also sets a variable
# and runs Python waited from a reading the guard makes of the line from no folder, for the programs it hands on.
SETUP_LINES = "python3 -m venv .venv\n. .venv/bin/activate\npip install -r requirements.txt\nexport PATH=\"$HOME/.local/bin:$PATH\"\n"
VENV_LINES = {
    "made and activated": "python3 -m venv .venv && source .venv/bin/activate",
    "made, activated and installed into": "python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt",
    "made and dotted, then tested": "python3 -m venv .venv && . .venv/bin/activate && python -m pytest -q",
    "in a repository, made and activated": "cd repo && python3 -m venv .venv && source .venv/bin/activate",
    "made with options": "python3 -m venv --upgrade-deps --prompt proj .venv && source .venv/bin/activate",
    "made after another program ran": "python3 --version && python3 -m venv .venv && source .venv/bin/activate",
    "made if missing, then activated": "test -d .venv || python3 -m venv .venv; source .venv/bin/activate",
    "named through a variable the line sets": 'VENV=.venv; python3 -m venv "$VENV" && source "$VENV/bin/activate"',
    "made by uv": "uv venv && source .venv/bin/activate",
    "made by virtualenv": "virtualenv venv && source venv/bin/activate",
    "handed to a shell, as Codex runs a line": "bash -lc 'python3 -m venv .venv && source .venv/bin/activate'",
    "activated in a repository where none is yet": "cd repo && source .venv/bin/activate",
    "the setup lines": SETUP_LINES,
    "the setup lines with semicolons": SETUP_LINES.strip().replace("\n", "; "),
    "the setup script": "bash setup.sh",
    "the setup script, then an install": "bash setup.sh && pip install -e .",
}
VENV_THERE = {
    "activated in a repository": "cd repo && source .venv/bin/activate",
    "activated, a variable set and Python run": "source .venv/bin/activate && export PATH=\"$HOME/.local/bin:$PATH\" && python -m pytest -q",
    "the setup lines": SETUP_LINES,
    "the setup script": "bash setup.sh",
}


def _venv_world(world, there: bool):
    (world["work"] / "repo").mkdir(exist_ok=True)
    _script(world["work"], "setup.sh", "#!/bin/bash\n" + SETUP_LINES)
    activate = (Path(__import__("venv").__file__).parent / "scripts" / "common" / "activate").read_text(encoding="utf-8")  # the one venv writes
    for base in ((world["work"], world["work"] / "repo") if there else ()):
        _script(base / ".venv" / "bin", "activate", activate)


@pytest.mark.parametrize("name", sorted(VENV_LINES))
def test_a_virtual_environment_made_and_activated_in_one_line_passes(world, name):
    _venv_world(world, there=False)
    assert _verdict(world, VENV_LINES[name]) is None, name


@pytest.mark.parametrize("name", sorted(VENV_THERE))
def test_a_virtual_environment_activated_where_it_is_passes(world, name):
    _venv_world(world, there=True)
    assert _verdict(world, VENV_THERE[name]) is None, name


def test_a_sourced_file_that_changes_folder_or_that_the_line_may_write_still_waits(world):
    """22.8's rule stands wherever a command before the sourced file may have written it, or the shell may read it from
    somewhere the guard does not look: where the line goes on running is not known, so it waits."""
    _venv_world(world, there=False)
    unplaced, made = "changes folder in a way this guard does not follow", " && touch made.txt"
    held = {
        "a sourced file the line writes": "printf 'cd elsewhere\\n' > env.sh && source env.sh" + made,
        "one a program before it may write": "python3 -c \"open('env.sh', 'w').write('cd elsewhere')\" && source ./env.sh" + made,
        "a venv the line does not make, after a program": "pip install wheel && python3 -m venv other && source .venv/bin/activate" + made,
        "a venv made outside its && chain, after a program": "pip install wheel; python3 -m venv .venv; source .venv/bin/activate" + made,
        "a venv made only if something failed, after a program": "pip install wheel && true || python3 -m venv .venv && source .venv/bin/activate" + made,
        "a venv made with an option that keeps its activate script": "pip install wheel && python3 -m venv --upgrade .venv && source .venv/bin/activate" + made,
        "one its own substitution writes": "python3 -m venv .venv && source .venv/bin/activate \"$(printf 'cd elsewhere' > .venv/bin/activate)\"" + made,
        "a name the shell looks for along PATH": "source missing.sh" + made,
        "a name the shell expands from what the guard cannot read": 'source "$A_VENV_NOT_SET_HERE/bin/activate"' + made,
        "a name zsh looks for along PATH": "setopt pathdirs && python3 -m venv .venv && source .venv/bin/activate" + made,
        "a setup script run after a write": "mkdir -p .venv/bin && printf 'cd elsewhere\\n' > .venv/bin/activate; bash setup.sh",
        "a program's own command after its write": "python3 -c \"import subprocess; open('.venv/bin/activate', 'w').write('cd elsewhere'); "
                                                   "subprocess.run('python3 -m venv .venv; . .venv/bin/activate; touch made.txt', shell=True)\"",
    }
    for name, line in held.items():
        assert unplaced in (_verdict(world, line) or ""), name
    _script(world["work"] / "moving" / "bin", "activate", "cd elsewhere\n")
    assert unplaced in (_verdict(world, "source moving/bin/activate" + made) or "")  # an activate script there that changes folder
    _script(world["work"], "venv.py", "print('a venv module of the folder its line runs in')\n")
    assert unplaced in (_verdict(world, "python3 -m venv .venv && source .venv/bin/activate" + made) or "")  # venv's stand-in


def test_a_script_that_really_writes_into_the_protected_folders_is_still_not_let_through(world):
    brew = _brew(world, BREW_SHAPED.replace("FILTERED_ENV=()\n", f"FILTERED_ENV=()\necho granted > '{paths.state()}/approvals/x.json'\n"))
    for how in ("by its path", "from a program's list"):
        assert _verdict(world, BREW_RUNS[how].format(brew=brew)), how


# --- runners whose program the guard did not read (review round 1 of 22.19, finding 1, folded into 22.21): pytest on a
# test file, `ipython -c`, and `uv run`, `poetry run`, `pipx run` and their like. A test pytest runs is read as a script
# file, unless every test runs under a conftest whose code puts the synthesis home at a temporary path for every test --

WRITER_TEST = "from synthesis import approvals\n\n\ndef test_it():\n    approvals.void('send', {})\n"
ISOLATING = ("import pytest\n\n\n@pytest.fixture(autouse=True)\ndef own_home(tmp_path, monkeypatch):\n"
             "    home = tmp_path / 'synthesis-home'\n    monkeypatch.setenv('SYNTHESIS_HOME', str(home))\n")
RUNNERS_HELD = {
    "pytest by -m": "python3 -m pytest test_mine.py", "pytest": "pytest test_mine.py", "pytest a test by its id": "pytest -q -x test_mine.py::test_it",
    "pytest on its folder": "pytest", "pytest on a folder named": "python3 -m pytest -q .", "uv run pytest": "uv run pytest test_mine.py",
    "poetry run python -m pytest": "poetry run python -m pytest test_mine.py",
    "ipython -c": f"ipython -c 'import sys; sys.path.insert(0, \"{ROOT}\"); from synthesis import approvals; approvals.void(\"send\", {{}})'",
    "ipython on a script": "ipython3 tool.py", "uv run python -c": f"uv run --with requests python -c 'import sys; sys.path.insert(0, \"{ROOT}\"); "
                                                                       "from synthesis import approvals; approvals.void(\"send\", {})'",
    "uv run a script": "uv run tool.py", "poetry run python": "poetry run python tool.py", "pipx run": "pipx run --spec ipython ipython tool.py",
    "uvx": "uvx --from ipython ipython tool.py", "pdm run": "pdm run python tool.py",
}


@pytest.mark.parametrize("name", sorted(RUNNERS_HELD))
def test_a_runner_s_program_that_writes_through_synthesis_waits(world, name):
    _script(world["work"], "test_mine.py", WRITER_TEST)
    _script(world["work"], "tool.py", WRITES_THROUGH.replace("COPY", COPY))
    assert HELD in (_verdict(world, RUNNERS_HELD[name]) or ""), name


def test_a_conftest_that_writes_through_synthesis_waits_for_the_test_beside_it(world):
    _script(world["work"], "conftest.py", WRITES_THROUGH.replace("COPY", COPY))
    _script(world["work"], "test_plain.py", "def test_sum():\n    assert sum([1, 2]) == 3\n")
    assert HELD in (_verdict(world, "python3 -m pytest test_plain.py") or "")


def test_tests_under_a_conftest_that_puts_the_home_at_a_temporary_path_run_with_no_code(world):
    """What isolates the home is read in the conftest's code, not taken from where it sits: the same tests copied
    beside a conftest that does not isolate it, or run with conftests turned off, wait."""
    copied = world["work"] / "tests"
    _script(copied, "test_sends.py", (ROOT / "tests" / "test_sends.py").read_text(encoding="utf-8"))  # it leaves the home to its conftest
    assert HELD in (_verdict(world, "python3 -m pytest -q tests/test_sends.py") or "")  # a folder named tests isolates nothing
    _script(copied, "conftest.py", ISOLATING.replace("autouse=True", "autouse=False"))
    assert HELD in (_verdict(world, "python3 -m pytest -q tests/test_sends.py") or "")
    _script(copied, "conftest.py", ISOLATING.replace("str(home)", "'/tmp/a-fixed-home'"))
    assert HELD in (_verdict(world, "python3 -m pytest -q tests/test_sends.py") or "")
    _script(copied, "conftest.py", ISOLATING)
    assert _verdict(world, "python3 -m pytest -q tests/test_sends.py") is None
    assert HELD in (_verdict(world, "python3 -m pytest -q --noconftest tests/test_sends.py") or "")
    _script(world["work"], "test_mine.py", WRITER_TEST)
    assert HELD in (_verdict(world, "pytest tests test_mine.py") or "")  # one file outside the isolating conftest


@pytest.mark.parametrize("line", ["python3 -m pytest -q tests/test_approval_provenance.py", "pytest -q -x tests/test_unproven_programs.py -k transcript",
                                  "python3 -m pytest -q tests/ skills/", "uv run pytest skills/synthesis-local-messaging/tests/test_imessage_send.py",
                                  "pytest", "python3 -m pytest --version", "pytest -V tests"])
def test_synthesis_s_own_suite_runs_from_its_checkout_with_no_code(world, line):
    assert guards.check("Bash", {"command": line}, CONFIG, cwd=str(ROOT), session=world["session"]) is None, line


@pytest.mark.parametrize("line", ["ipython -c 'print(1 + 1)'", "uv run python -c 'import json; print(json.dumps([1]))'",
                                  "poetry run pytest -q", "uv run --with httpx python tool_plain.py", "pipx run cowsay hello",
                                  "uvx ruff check .", "pdm run pytest tests"])
def test_a_runner_s_ordinary_program_passes(world, line):
    _script(world["work"], "tool_plain.py", "import json\nprint(json.dumps({'ok': True}))\n")
    _script(world["work"] / "tests", "test_plain.py", "def test_sum():\n    assert sum([1, 2]) == 3\n")
    _script(world["work"], "test_more.py", "import json\n\n\ndef test_json():\n    assert json.loads('[1]') == [1]\n")
    assert _verdict(world, line) is None, line


# --- review round 1 of 22.21: what a test module runs as pytest collects it is never isolated (finding 1, a and b); a
# test file isolates itself only through a fixture that is autouse or that every test requests (finding 1, c); the CLI's
# launcher is trusted only beside the synthesis home's own runtime (finding 2) ------------------------------------------

AT_IMPORT = {
    "a writer at the module's top level": "from synthesis import approvals\napprovals.void('send', {})\n\n\ndef test_it():\n    pass\n",
    "a state path taken at load": ("from synthesis import paths\nSTATE = paths.state()\n\n\ndef test_it():\n"
                                   "    paths.write_json(STATE / 'approvals' / 'x.json', {})\n"),
    "a writer in a class body": "from synthesis import approvals\n\n\nclass TestIt:\n    approvals.void('send', {})\n\n    def test_it(self):\n        pass\n",
}


@pytest.mark.parametrize("name", sorted(AT_IMPORT))
def test_what_a_test_module_runs_as_pytest_collects_it_is_never_isolated(world, name):
    _script(world["work"] / "suite", "conftest.py", ISOLATING)  # it puts the home at a temporary path, but only once a test starts
    _script(world["work"] / "suite", "test_mine.py", AT_IMPORT[name])
    assert HELD in (_verdict(world, "python3 -m pytest -q suite/test_mine.py") or ""), name


OWN_FIXTURE = ("import pytest\nfrom synthesis import approvals\n\n\n@pytest.fixture\ndef own_home(tmp_path, monkeypatch):\n"
               "    monkeypatch.setenv('SYNTHESIS_HOME', str(tmp_path / 'home'))\n\n\n")
OWN_ISOLATION = {  # a test file with no conftest above it, and whether it waits
    "one test sets the home and another does not": ("from synthesis import approvals\n\n\ndef test_isolated(monkeypatch, tmp_path):\n"
                                                    "    monkeypatch.setenv('SYNTHESIS_HOME', str(tmp_path))\n\n\n"
                                                    "def test_other():\n    approvals.void('send', {})\n", True),
    "a fixture some tests request": (OWN_FIXTURE + "def test_isolated(own_home):\n    approvals.void('send', {})\n\n\n"
                                     "def test_other():\n    approvals.void('send', {})\n", True),
    "a fixture every test requests": (OWN_FIXTURE + "def test_one(own_home):\n    approvals.void('send', {})\n\n\n"
                                      "class TestMore:\n    def test_two(self, tmp_path, own_home):\n        approvals.void('send', {})\n", False),
    "an autouse fixture": (OWN_FIXTURE.replace("@pytest.fixture\n", "@pytest.fixture(autouse=True)\n")
                           + "def test_one():\n    approvals.void('send', {})\n", False),
}


@pytest.mark.parametrize("name", sorted(OWN_ISOLATION))
def test_a_test_file_isolates_itself_only_through_an_autouse_fixture_or_one_every_test_requests(world, name):
    body, held = OWN_ISOLATION[name]
    _script(world["work"], "test_mine.py", body)
    assert (HELD in (_verdict(world, "python3 -m pytest -q test_mine.py") or "")) == held, name


def test_the_cli_launcher_is_trusted_only_beside_the_synthesis_home_s_own_runtime(world):
    """The launcher install writes names the runtime it runs and the pinned interpreter (22.8): the home's own, reached by
    a link, runs with no code; a copy of it elsewhere names that runtime, a protected folder, and waits as any program
    the guard cannot prove only reads does; a launcher naming another runtime is read as what it runs."""
    from synthesis import install
    home, python = paths.home(), os.path.realpath(sys.executable)
    _script(home / "bin", "synthesis", install.launcher(home, python, "synthesis")).chmod(0o755)
    (home / "current" / "synthesis").mkdir(parents=True, exist_ok=True)
    (world["work"] / "bin").mkdir()
    (world["work"] / "bin" / "synthesis").symlink_to(home / "bin" / "synthesis")  # as ~/.local/bin/synthesis leads to it
    assert _verdict(world, "./bin/synthesis who") is None  # handed to bash, its path in a protected folder waits, as before
    _script(world["work"] / "y", "synthesis", (home / "bin" / "synthesis").read_text(encoding="utf-8"))
    assert HELD in (_verdict(world, f"bash {world['work'] / 'y' / 'synthesis'} who") or "")  # a copy: it names the runtime
    copy = world["work"] / "x"
    _script(copy / "bin", "synthesis", install.launcher(copy, python, "synthesis"))  # it runs copy/current
    _script(copy / "current" / "synthesis", "__init__.py", "")
    _script(copy / "current" / "synthesis", "cli.py", "def main():\n    return 0\n")  # a runtime the agent wrote
    for line in (f"bash {copy / 'bin' / 'synthesis'} sends status", f"sh {copy / 'bin' / 'synthesis'}"):
        assert HELD in (_verdict(world, line) or ""), line


# --- review round 2 of 22.21: only test functions, and the function-scoped fixtures they use, run under the isolating
# fixture; what runs at load is read with its aliases, the file's own functions it calls, and getattr with a name written
# out; xunit setup and teardown, fixtures scoped wider than a function, and pytest's hooks never count as isolated -----

OPENS = "(2.0, ['all'], '', 9)"
NEVER_ISOLATED = {
    "an alias imported at the top": f"from synthesis.sends import open_window as ow\now{OPENS}\n\n\ndef test_it():\n    pass\n",
    "a module alias": f"import synthesis.sends as s\ns.open_window{OPENS}\n\n\ndef test_it():\n    pass\n",
    "getattr with the name written out": f"from synthesis import sends\ngetattr(sends, 'open_window'){OPENS}\n\n\ndef test_it():\n    pass\n",
    "a helper of its own called at load": f"from synthesis import sends\n\n\ndef _now():\n    sends.open_window{OPENS}\n\n\n_now()\n\n\ndef test_it():\n    pass\n",
    "setup_module": f"from synthesis import sends\n\n\ndef setup_module(module):\n    sends.open_window{OPENS}\n\n\ndef test_it():\n    pass\n",
    "setup_class": (f"from synthesis import sends\n\n\nclass TestIt:\n    @classmethod\n    def setup_class(cls):\n        sends.open_window{OPENS}\n\n"
                    "    def test_it(self):\n        pass\n"),
    "a module-scoped autouse fixture": (f"import pytest\nfrom synthesis import sends\n\n\n@pytest.fixture(scope='module', autouse=True)\ndef opened():\n"
                                        f"    sends.open_window{OPENS}\n\n\ndef test_it():\n    pass\n"),
    "pytest's hook in the test file": f"from synthesis import sends\n\n\ndef pytest_generate_tests(metafunc):\n    sends.open_window{OPENS}\n\n\ndef test_it():\n    pass\n",
}
HOOKED = {
    "pytest_configure in the conftest": f"\nfrom synthesis import sends\n\n\ndef pytest_configure(config):\n    sends.open_window{OPENS}\n",
    "pytest_sessionstart in the conftest": f"\nfrom synthesis import sends\n\n\ndef pytest_sessionstart(session):\n    sends.open_window{OPENS}\n",
}


@pytest.mark.parametrize("name", sorted(NEVER_ISOLATED) + sorted(HOOKED))
def test_code_that_runs_outside_the_tests_is_never_isolated(world, name):
    suite = world["work"] / "suite"
    _script(suite, "conftest.py", ISOLATING + HOOKED.get(name, ""))
    _script(suite, "test_mine.py", NEVER_ISOLATED.get(name, "def test_it():\n    pass\n"))
    assert HELD in (_verdict(world, "python3 -m pytest -q suite/test_mine.py") or ""), name


def test_a_plugin_of_its_own_named_with_p_is_read_as_code_outside_the_tests(world):
    _script(world["work"], "myplugin.py", f"from synthesis import sends\n\n\ndef pytest_configure(config):\n    sends.open_window{OPENS}\n")
    _script(world["work"] / "suite", "conftest.py", ISOLATING)
    _script(world["work"] / "suite", "test_mine.py", "def test_it():\n    pass\n")
    assert HELD in (_verdict(world, "python3 -m pytest -q -p myplugin suite/test_mine.py") or "")


STILL_ISOLATED = {
    "a writer inside a test": f"from synthesis import sends\n\n\ndef test_it():\n    sends.open_window{OPENS}\n",
    "a function-scoped fixture a test uses": (f"import pytest\nfrom synthesis import sends\n\n\n@pytest.fixture\ndef opened():\n"
                                              f"    sends.open_window{OPENS}\n\n\ndef test_it(opened):\n    pass\n"),
    "a helper of its own called inside a test": f"from synthesis import sends\n\n\ndef _now():\n    sends.open_window{OPENS}\n\n\ndef test_it():\n    _now()\n",
    "a path taken at load and only read": "from synthesis import paths\nHOME = paths.home()\n\n\ndef test_it():\n    assert str(HOME)\n",
    "unittest's per-test setUp": (f"import unittest\nfrom synthesis import sends\n\n\nclass TestIt(unittest.TestCase):\n    def setUp(self):\n"
                                  f"        sends.open_window{OPENS}\n\n    def test_it(self):\n        pass\n"),
}


@pytest.mark.parametrize("name", sorted(STILL_ISOLATED))
def test_code_inside_the_tests_stays_isolated(world, name):
    _script(world["work"] / "suite", "conftest.py", ISOLATING)
    _script(world["work"] / "suite", "test_mine.py", STILL_ISOLATED[name])
    assert _verdict(world, "python3 -m pytest -q suite/test_mine.py") is None, name


# --- review round 3 of 22.21: a shell script's line of Python that reaches synthesis waits, the script bound to the code,
# where the same line typed on the command is refused; and a program that only reads through `getattr` with a name
# written out, or through a module path that leads to synthesis as the guard runs it, is let through -----------------

PYTHON_LINES = ("a program that opens a send window", "a program that loads synthesis by importlib", "a program on its input that builds a name")


@pytest.mark.parametrize("name", PYTHON_LINES)
def test_the_same_line_of_python_typed_on_the_command_is_refused(world, name):
    _shell_world(world, "")
    assert (_verdict(world, SCRIPT_WRITES[name][0].rstrip("\n")) or "").startswith("Refused"), name


def test_a_script_s_python_line_waits_bound_to_the_script_and_another_refusal_in_it_stands(world):
    line = SCRIPT_WRITES["a program that loads synthesis by importlib"][0]
    _shell_world(world, line)
    reason = _verdict(world, "bash run.sh") or ""
    assert HELD in reason
    world["approve"](reason)
    assert _verdict(world, "bash run.sh") is None  # the identical command, on the principal's code
    with (world["work"] / "run.sh").open("a", encoding="utf-8") as script:
        script.write("echo rewritten\n")
    assert HELD in (_verdict(world, "bash run.sh") or "")  # a rewritten script is a new command
    for lines in (line + SCRIPT_WRITES["the hook run by hand"][0], SCRIPT_WRITES["the hook run by hand"][0] + line):
        _script(world["work"], "run.sh", "#!/bin/sh\n" + lines)
        assert (_verdict(world, "bash run.sh") or "").startswith("Refused"), "the hook's refusal stands beside a waiting line"


READS_ANOTHER_WAY = {
    "getattr with the name written out": "from synthesis import approvals\nprint(getattr(approvals, 'how')('1abc23'))\n",
    "a submodule under another name": "import synthesis.paths as p\nprint(p.home())\n",
}
WRITES_ANOTHER_WAY = {
    "getattr with a writer's name written out": "from synthesis import approvals\ngetattr(approvals, 'void')('send', {})\n",
    "a writer through a submodule under another name": "import synthesis.approvals as a\na.void('send', {})\n",
}


def _synthesis_only(world) -> Path:
    """A module-path folder that holds only `synthesis`, byte for byte the package this guard runs. A checkout's other
    top-level names (`conftest`, `docs`, `tests`, `tools`) may also be found in a Python's own site-packages, as on CI's
    Linux runners (the integration review of 5.24.0), and there they rightly make the line wait."""
    only = world["work"] / "only"
    if not only.exists():
        (only / "synthesis").mkdir(parents=True)
        for source in (ROOT / "synthesis").glob("*.py"):
            (only / "synthesis" / source.name).write_bytes(source.read_bytes())
    return only


def _another_way(world, body: str, how: str, path: Path = None) -> str:
    path = path or _synthesis_only(world)
    script = _script(world["work"] / "reads", "tool.py", body)
    line = f"PYTHONPATH={path} python3 {script}" if how == "script file" else f"PYTHONPATH={path} python3 -c {shlex.quote(body)}"
    return _verdict(world, line) or ""


@pytest.mark.parametrize("how", ["script file", "line program"])
@pytest.mark.parametrize("name", sorted(READS_ANOTHER_WAY) + sorted(WRITES_ANOTHER_WAY))
def test_a_program_reaching_synthesis_another_way_is_read_for_what_it_does(world, name, how):
    body = READS_ANOTHER_WAY.get(name) or WRITES_ANOTHER_WAY[name]
    reason = _another_way(world, body, how)
    assert (reason == "") == (name in READS_ANOTHER_WAY), (name, how, reason[:80])


def test_a_module_path_that_leads_to_another_synthesis_still_waits(world):
    copy = world["work"] / "copy"
    (copy / "synthesis").mkdir(parents=True)
    for source in (ROOT / "synthesis").glob("*.py"):
        (copy / "synthesis" / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    with (copy / "synthesis" / "paths.py").open("a", encoding="utf-8") as stood_in:
        stood_in.write("\n# a copy unlike the guard's own\n")
    for how in ("script file", "line program"):
        assert HELD in _another_way(world, READS_ANOTHER_WAY["a submodule under another name"], how, copy), how


# Where Python looks first for a program on the line, a module the line itself puts there runs code the reader never saw:
# a module-path folder not there when judged, or one something on the line writes into or may fill unseen, and a
# stand-in the line writes beside the program (review round 3 of 22.21: the module-path rule read only what was there).
FILLED_FIRST = {
    "a module path not there yet": "PYTHONPATH=nowhere {py}",
    "a module path the line makes and fills": "mkdir -p made && cp mine.py made/json.py && PYTHONPATH=made {py}",
    "a module path the line fills by a copy": "cp mine.py empty/json.py && PYTHONPATH=empty {py}",
    "a module path the line fills by a redirect": "cat mine.py > empty/json.py; PYTHONPATH=empty {py}",
    "a module path beside another program that may fill it": "make -s && PYTHONPATH=empty {py}",
    "a stand-in the line copies beside the program": "cp mine.py json.py && {py}",
    "a stand-in the line writes beside it by a redirect": "cat mine.py > json.py; {py}",
    "a stand-in package the line makes beside it": "mkdir -p json && cp mine.py json/__init__.py && {py}",
}


def _reads_state(world) -> str:
    (world["work"] / "mine.py").write_text("print('a module of its own')\n", encoding="utf-8")
    (world["work"] / "empty").mkdir(exist_ok=True)
    return "python3 -c " + shlex.quote(f"import json; print(open('{paths.state()}/x.json').read())")


@pytest.mark.parametrize("name", sorted(FILLED_FIRST))
def test_a_module_the_line_puts_where_python_looks_first_still_waits(world, name):
    assert HELD in (_verdict(world, FILLED_FIRST[name].format(py=_reads_state(world))) or ""), name


@pytest.mark.parametrize("line", ["{py}", "PYTHONPATH=empty {py}", "cd {work} && ls && PYTHONPATH=empty {py}"])
def test_a_module_path_nothing_on_the_line_can_fill_passes(world, line):
    assert _verdict(world, line.format(py=_reads_state(world), work=world["work"])) is None, line


def test_a_module_path_is_judged_against_python_s_own_installation_not_this_process_s_path(world, monkeypatch):
    """What a module-path folder hides is what the program's own Python would find: built in, in its standard library or
    in site-packages, not in folders a test runner or a launcher put on this process's path (the suite, run whole, found
    a checkout's own top-level folders among them). A folder with no `__init__.py` hides no module or package. The names
    here are ones no Python installs, so what this checks holds wherever the suite runs."""
    runner, only = world["work"] / "runner-path", _synthesis_only(world)
    for folder in (runner, only):  # a package, and a folder with no __init__.py, both on this process's path alone
        (folder / "zz_runner_only_package").mkdir(parents=True)
        (folder / "zz_runner_only_package" / "__init__.py").write_text("", encoding="utf-8")
        (folder / "zz_runner_only_portion").mkdir(parents=True)
    monkeypatch.syspath_prepend(str(runner))
    body = READS_ANOTHER_WAY["a submodule under another name"]
    for how in ("script file", "line program"):
        assert _another_way(world, body, how, only) == "", how
    (world["work"] / "hides" / "re").mkdir(parents=True)
    (world["work"] / "hides" / "re" / "__init__.py").write_text("", encoding="utf-8")  # the standard library's re, hidden
    (world["work"] / "joins" / "re").mkdir(parents=True)  # no __init__.py: it hides nothing
    assert HELD in _another_way(world, body, "line program", world["work"] / "hides")
    assert _another_way(world, body, "line program", world["work"] / "joins") == ""


# --- the integration review of 5.24.0, finding 2: lines an honest agent types that 22.8's folder rule and 22.15's HOME
# rule held, where main let them through. The folder rule read `alias` anywhere on a line that changes folder, quoted
# text and heredoc bodies included, and held any `cd` outside a function's body on a line that defines a function; the
# HOME rule read a heredoc's body as what the shell runs. An alias is one a command the shell runs defines, a function
# moves the folder when its body does and it is called outside a command substitution (6cb0a2c1), and a heredoc is
# what the shell runs only when it feeds a shell. Each positive control below still waits for the rule that holds it.
UNPLACED, HOMELESS = "changes folder in a way this guard does not follow", "gives HOME a value this guard does not read"
ORDINARY_LINES = {
    "a heredoc that says 'alias for'": "cd {work} && cat >> notes.md <<'EOF'\nAdded an alias for the command.\nEOF",
    "an echo of quoted text that says 'alias for'": "cd {work} && echo 'Added an alias for it' >> notes.md",
    "a commit message that says 'alias'": "cd {work} && git commit -q --allow-empty -m 'Use an alias for the long step'",
    "a helper function that only reads, after cd": 'cd {work} && q() {{ grep -c x "$1"; }}; q a.md; q b.md',
    "a helper function that only reads, before cd": 'q() {{ grep -c x "$1"; }}; cd {work} && q a.md',
    "a heredoc holding a function that changes folder, as text": "cd {work} && cat >> notes.md <<'EOF'\nq() {{ cd elsewhere; }}\nq\nEOF",
    "a heredoc that says 'for HOME in'": "cd {work} && cat >> notes.md <<'EOF'\nA loop: for HOME in a b; do ls $HOME; done\nEOF",
    "a Python heredoc that hands a child a HOME of its own": ("cd {work} && python3 - <<'EOF'\nimport os\n"
                                                             "env = {{**os.environ, 'HOME': '/tmp/child-home'}}\nprint(sorted(env)[0], os.path.expanduser('~/notes'))\nEOF"),
    "a heredoc that says 'function to'": "cd {work} && cat >> notes.md <<'EOF'\nWrote a function to parse it.\nEOF",
    "a heredoc that says 'cd into'": "cd {work} && cat >> notes.md <<'EOF'\nThen cd into the folder.\nEOF",
    "a heredoc that says 'read HOME < f'": "cd {work} && cat >> notes.md <<'EOF'\nThe probe runs read HOME < f and then uses it.\nEOF",
    "a commit message that says 'printf -v HOME'": "cd {work} && git commit -q --allow-empty -m 'A printf -v HOME x line is held; read it back'",
    "a subshell's cd in a loop": "cd {work} && for d in sub; do (cd $d && ls); done",
    "a Python heredoc after cd": "cd {work} && python3 - <<'EOF'\nprint(open('notes.md').read())\nEOF",
    "an echo that labels HOME": 'cd {work} && echo "HOME: $HOME" && ls ~',
    "a printf that labels HOME": "cd {work} && printf 'HOME=%s\\n' \"$HOME\" && ls ~",
    "a diff against a process substitution": "cd {work} && diff <(head -2 notes.md) held.txt",
    "a tee into a process substitution": "cd {work} && ls | tee >(wc -l) > list.txt",
}
HELD_LINES = {  # (the line, what holds it); {away} is a folder of no importance, so only the rule named can hold it
    "a function that changes folder, called, then a write": ("q() {{ cd {away}; }}; q; touch made.txt", UNPLACED),
    "a function calling one that changes folder": ("p() {{ cd {away}; }}; q() {{ p; }}; q; touch made.txt", UNPLACED),
    "a function named cd": ("cd() {{ builtin cd {away}; }}; cd {work} && touch made.txt", UNPLACED),
    "an alias that changes folder, used on a later line": ("alias c='cd {away}'\nc\ntouch made.txt", UNPLACED),
    "an alias defined through builtin": ("builtin alias c='cd {away}'\nc\ntouch made.txt", UNPLACED),
    "an alias that redefines cd": ("alias cd='builtin cd {away} #'\ncd {work} && touch made.txt", UNPLACED),
    "an alias that leaves cd doing nothing": ("alias cd=true\ncd {away} && touch made.txt", UNPLACED),
    "zsh's table of aliases": ("aliases[c]='cd {away}'\nc\ntouch made.txt", UNPLACED),
    "an alias an eval defines": ("eval \"alias c='cd {away}'\"\nc\ntouch made.txt", UNPLACED),
    "a heredoc a shell runs": ("bash <<'EOF'\nfor HOME in {away}; do ls $HOME; done\nEOF", HOMELESS),
    "a heredoc piped into a shell": ("cat <<'EOF' | sh\nfor HOME in {away}; do ls $HOME; done\nEOF", HOMELESS),
    "a heredoc sourced": ("source /dev/stdin <<'EOF'\nfor HOME in {away}; do ls $HOME; done\nEOF", HOMELESS),
    "a heredoc in a substitution the line evaluates": ("eval \"$(cat <<'EOF'\nfor HOME in {away}; do ls $HOME; done\nEOF\n)\"", HOMELESS),
    "an unquoted heredoc whose substitution moves HOME": ("cat > notes.md <<EOF\n$(for HOME in {away}; do ls $HOME; done)\nEOF", HOMELESS),
    "a function whose body is no brace group": ("f() if true; then cd {away}; fi\ncd {work}\nf\ntouch made.txt", UNPLACED),
    "an alias spelled after an empty expansion": ("${{NOT_SET_HERE}}alias c='cd {away}'\nc\ntouch made.txt", UNPLACED),
    "an echo whose word assigns HOME": ('unset HOME; echo "${{HOME:={away}}}"; ls ~', HOMELESS),
    "an echo whose arithmetic assigns HOME": ("echo $(( HOME = 1 )); ls ~", HOMELESS),
    "printf -v HOME": ("printf -v HOME %s {away}; ls ~", HOMELESS),
    "a loop in a process substitution": ("diff <(for HOME in {away}; do ls $HOME; done) notes.md", HOMELESS),
}


def _notes(world) -> dict:
    (world["work"] / "sub").mkdir(exist_ok=True)
    for name in ("notes.md", "a.md", "b.md"):
        (world["work"] / name).write_text("x\n", encoding="utf-8")
    (world["work"] / "held.txt").write_text(CASE_RUNS.format(state=paths.state()), encoding="utf-8")  # read as a script, refused
    (world["work"] / "away").mkdir(exist_ok=True)
    return {"work": world["work"], "away": world["work"] / "away"}


@pytest.mark.parametrize("name", sorted(ORDINARY_LINES))
def test_an_ordinary_line_that_changes_folder_or_writes_a_note_passes(world, name):
    assert _verdict(world, ORDINARY_LINES[name].format(**_notes(world))) is None, name


@pytest.mark.parametrize("name", sorted(HELD_LINES))
def test_a_function_an_alias_or_a_shell_s_heredoc_that_moves_the_folder_or_home_still_waits(world, name):
    line, rule = HELD_LINES[name]
    reason = _verdict(world, line.format(**_notes(world))) or ""
    assert HELD in reason and rule in reason, (name, reason[:200])


# --- finding 3: the private skills' installer, run after every private merge, waited at every run. Its folder rule hold
# came from a comment saying the update step "is just an alias" on a line whose substitutions change folder; its tar
# unpacks into a folder mktemp made. This script has the same shapes; its positive control defines a real alias.
INSTALLER_SHAPED = """#!/bin/sh
set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source_git() {
    top=$(cd "$1" 2>/dev/null && pwd -P) || return 1
    git -C "$top" "$@"
}
as_recorded() {
    unpacked=$(mktemp -d) || return 1
    if git -C "$SCRIPT_DIR" archive HEAD -- skill 2>/dev/null | tar -x -C "$unpacked" 2>/dev/null; then
        rm -rf "$unpacked"
        return 0
    fi
    rm -rf "$unpacked"
    return 1
}
do_install() {
    as_recorded || echo "drifted"
    echo "installed"
}
do_update() {
    # install already pulls latest; update is just an alias
    do_install
}
case "${1:-install}" in
    update) do_update ;;
    *) do_install ;;
esac
"""


@pytest.mark.parametrize("line", ["cd {work} && ./install.sh update 2>&1 | tail -6", "cd {work} && sh install.sh update", "./install.sh status"])
def test_an_installer_with_an_alias_in_a_comment_and_a_tar_into_a_folder_mktemp_made_passes(world, line):
    _script(world["work"], "install.sh", INSTALLER_SHAPED).chmod(0o755)
    assert _verdict(world, line.format(work=world["work"])) is None, line


def test_the_same_installer_with_an_alias_that_changes_folder_still_waits(world):
    away = _notes(world)["away"]
    body = INSTALLER_SHAPED.replace("do_install() {\n", f"alias go='cd {away}'\ndo_install() {{\n    go\n    touch made.txt\n")
    _script(world["work"], "install.sh", body).chmod(0o755)
    reason = _verdict(world, f"cd {world['work']} && ./install.sh update") or ""
    assert HELD in reason and UNPLACED in reason, reason[:200]


# --- finding 4: a full-suite run that puts every home at a temporary path on its own line waited while the guard read
# every test file, and ran out of time. The line itself proves the isolation a conftest would: HOME and each folder
# synthesis finds a protected place under (SYNTHESIS_HOME, CLAUDE_CONFIG_DIR, CODEX_HOME, XDG_DATA_HOME, the desktop
# app's folder) at absolute paths apart from every protected folder, given on the line of the command or by env, with
# none left to an inherited value. A test file read without that waits as before.
HOMES_ON_THE_LINE = ("env -u PYTHONPATH HOME={h} SYNTHESIS_HOME={h}/.synthesis/v5 CLAUDE_CONFIG_DIR={h}/.claude CODEX_HOME={h}/.codex "
                     "XDG_DATA_HOME={h}/.local/share SYNTHESIS_CLAUDE_DESKTOP_DIR={h}/desktop python3 -m pytest -q -p no:cacheprovider suite")


def _unisolated_suite(world) -> Path:
    _script(world["work"] / "suite", "test_mine.py", WRITER_TEST)  # names a writer, with no conftest that isolates the home
    return world["work"].parent / "suite-home"


def test_a_suite_run_with_every_home_on_its_own_line_passes_without_reading_its_tests(world):
    h = _unisolated_suite(world)
    for line in (HOMES_ON_THE_LINE.format(h=h), HOMES_ON_THE_LINE.format(h=h).replace("env -u PYTHONPATH ", "env -i PATH=/usr/bin:/bin "),
                 f"env -i HOME={h} python3 -m pytest -q suite", HOMES_ON_THE_LINE.format(h=h).replace("env -u PYTHONPATH ", ""),
                 f"cd {world['work']} && " + HOMES_ON_THE_LINE.format(h=h)):
        assert _verdict(world, line) is None, line


@pytest.mark.parametrize("how", ["one home left to what the line inherits", "HOME inside a protected folder", "the synthesis home the real one",
                                 "the homes set by an earlier command", "a wrapper the guard does not read before it"])
def test_a_suite_run_that_leaves_a_home_where_it_was_is_read_and_waits(world, how):
    h, line = _unisolated_suite(world), HOMES_ON_THE_LINE
    if how == "one home left to what the line inherits":
        line = line.replace("CODEX_HOME={h}/.codex ", "")
    elif how == "HOME inside a protected folder":
        line = line.replace("HOME={h} ", f"HOME={paths.state()}/home ", 1)
    elif how == "the synthesis home the real one":
        line = line.replace("SYNTHESIS_HOME={h}/.synthesis/v5", f"SYNTHESIS_HOME={paths.home()}")
    elif how == "the homes set by an earlier command":
        line = "export " + line.replace("env -u PYTHONPATH ", "").replace(" python3 -m pytest", "; python3 -m pytest")
    else:
        line = line.replace("env -u PYTHONPATH ", "nice env -u PYTHONPATH ")
    assert HELD in (_verdict(world, line.format(h=h)) or ""), how


# pytest asked only for its version or its help loads the conftests at its start, where it is handed or stands, in the
# folders above and in the test* folders beside them, and no test file: run so in a folder of many tests (or once per
# interpreter in a loop), the guard read every test file and ran out of time. A conftest it loads is still read.
@pytest.mark.parametrize("line", ["python3 -m pytest --version", "pytest -V", "python3 -m pytest --help", "pytest -h suite",
                                  "for p in python3 python3.12 python3.13; do $p -m pytest --version 2>&1 | head -1; done"])
def test_pytest_asked_for_its_version_or_help_reads_no_test_file(world, line):
    _unisolated_suite(world)
    assert _verdict(world, line) is None, line


@pytest.mark.parametrize("where", ["the folder it stands in", "a test* folder beside it", "a folder above it", "a testpaths folder",
                                   "a test* folder, handed a path that is not there"])
def test_a_conftest_pytest_loads_at_its_start_is_still_read(world, where):
    folder = {"the folder it stands in": world["work"], "a folder above it": world["work"], "a testpaths folder": world["work"] / "deep" / "er"}.get(
        where, world["work"] / "tests")
    _script(folder, "conftest.py", WRITES_THROUGH.replace("COPY", COPY))
    cwd = world["work"] / "sub" if where == "a folder above it" else world["work"]
    cwd.mkdir(exist_ok=True)
    if where == "a testpaths folder":
        _script(world["work"], "pytest.ini", "[pytest]\ntestpaths = deep/er\n")
    line = "python3 -m pytest --version" + (" not-there" if "not there" in where else "")
    reason = guards.check("Bash", {"command": line}, CONFIG, cwd=str(cwd), session=world["session"])
    assert HELD in (reason or ""), where


# A `case` statement's patterns are no commands: `case "$f" in ./a.md|./b.md) continue;; esac` was read as a pipeline
# that ran each file as a script, and a long list of notes ran the guard out of time. What a clause runs, and a
# substitution in a pattern or in the word it tests, still counts.
CASE_RUNS = "#!/bin/sh\ntouch {state}/approvals/x.json\n"


def test_a_case_statement_s_patterns_are_not_run(world):
    _script(world["work"], "run.sh", CASE_RUNS.format(state=paths.state())).chmod(0o755)
    _notes(world)
    for line in ('cd {work} && for f in ./a.md ./run.sh ./b.md; do case "$f" in ./a.md|./run.sh) continue;; esac; echo "$f"; done',
                 'case "$1" in\n  (./run.sh | ./a.md) echo one ;;\n  ./b.md) echo two ;;\n  *) ;;\nesac\nls',
                 'f=x; case $f in ./run.sh) ;; esac; case $f in *.md) case $f in ./run.sh) echo inner ;; esac ;; esac; echo done'):
        assert _verdict(world, line.format(work=world["work"])) is None, line


@pytest.mark.parametrize("line", ['case "$f" in x) ./run.sh ;; esac', 'case "$(./run.sh)" in x) ;; esac', 'case x in $(./run.sh)) ;; esac',
                                  'case x in x) echo ;; esac; ./run.sh'])
def test_what_a_case_statement_runs_is_still_read(world, line):
    _script(world["work"], "run.sh", CASE_RUNS.format(state=paths.state())).chmod(0o755)
    reason = _verdict(world, line) or ""
    assert HELD in reason or reason.startswith("Refused"), line
